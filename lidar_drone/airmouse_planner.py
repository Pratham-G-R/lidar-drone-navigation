"""Offline frontier selection and return routing on a 2D occupancy snapshot."""

import argparse
from collections import deque
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Sequence


Cell = tuple[int, int]
STEPS = ((1, 0), (0, 1), (-1, 0), (0, -1))
SURROUNDING = tuple(
    (dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy
)


@dataclass(frozen=True)
class Plan:
    mode: str
    reason: str
    path: tuple[Cell, ...] = ()
    return_path: tuple[Cell, ...] = ()


def _reachable(walkable, origin):
    """Return distances and predecessors for four-connected, unit-cost moves."""
    distance = {origin: 0}
    parent = {}
    queue = deque([origin])
    while queue:
        x, y = cell = queue.popleft()
        for dx, dy in STEPS:
            neighbor = (x + dx, y + dy)
            if neighbor in walkable and neighbor not in distance:
                distance[neighbor] = distance[cell] + 1
                parent[neighbor] = cell
                queue.append(neighbor)
    return distance, parent


def _backtrack(cell, parent):
    path = [cell]
    while cell in parent:
        cell = parent[cell]
        path.append(cell)
    return tuple(path)


def _sees_unknown(cell, free, unknown, view_steps):
    x, y = cell
    for dx, dy in STEPS:
        for step in range(1, view_steps + 1):
            sample = (x + dx * step, y + dy * step)
            if sample in unknown:
                return True
            if sample not in free:
                break
    return False


def _cell(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError('cell coordinates require [x, y]')
    if any(type(component) is not int for component in value):
        raise ValueError('cell coordinates must be integers')
    return tuple(value)


def plan_grid(
    grid: Sequence[Sequence[int]],
    start: Cell,
    home: Cell,
    remaining_steps: int,
    *,
    clearance_cells: int = 0,
    reserve_steps: int = 0,
    return_only: bool = False,
) -> Plan:
    """Plan on rows in occupancy-grid order. Zero is free, -1 is unknown.

    Path budgets count grid moves on this snapshot. Paths include their endpoints.
    An exploration return_path starts at the selected frontier and ends at home.
    """
    start, home = _cell(start), _cell(home)
    if type(return_only) is not bool:
        raise ValueError('return_only must be a boolean')
    for name, value in (
        ('remaining_steps', remaining_steps),
        ('clearance_cells', clearance_cells),
        ('reserve_steps', reserve_steps),
    ):
        if type(value) is not int or value < 0:
            raise ValueError(f'{name} must be a nonnegative integer')
    if not grid or not grid[0] or any(len(row) != len(grid[0]) for row in grid):
        raise ValueError('grid must be a nonempty rectangle')
    if any(type(value) is not int or not -1 <= value <= 100
           for row in grid for value in row):
        raise ValueError('grid cells must be integers from -1 to 100')

    free = set()
    unknown = set()
    for y, row in enumerate(grid):
        for x, value in enumerate(row):
            if value == 0:
                free.add((x, y))
            elif value == -1:
                unknown.add((x, y))

    walkable = free
    for _ in range(clearance_cells):
        if not walkable:
            break
        walkable = {
            (x, y) for x, y in walkable
            if all((x + dx, y + dy) in walkable for dx, dy in SURROUNDING)
        }
    if start not in walkable or home not in walkable:
        return Plan('blocked', 'start_or_home_lacks_clearance')

    home_distance, home_parent = _reachable(walkable, home)
    if start not in home_distance:
        return Plan('blocked', 'no_known_return_route')
    if home_distance[start] > remaining_steps:
        return Plan('blocked', 'return_exceeds_budget')

    if return_only:
        if start == home:
            return Plan('hold', 'already_at_home', (home,))
        return Plan('return', 'return_requested', _backtrack(start, home_parent))

    distance, parent = _reachable(walkable, start)
    candidates = (
        cell for cell, cost in distance.items()
        if cell != start
        and cost + home_distance[cell] + reserve_steps <= remaining_steps
        and _sees_unknown(cell, free, unknown, clearance_cells + 1)
    )
    frontier = min(
        candidates,
        key=lambda cell: (distance[cell], home_distance[cell], cell),
        default=None,
    )
    if frontier is not None:
        return Plan('explore', 'reachable_frontier',
                    _backtrack(frontier, parent)[::-1],
                    _backtrack(frontier, home_parent))
    if start == home:
        return Plan('hold', 'no_frontier_within_budget', (home,))
    return Plan('return', 'no_frontier_within_budget', _backtrack(start, home_parent))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scenario', type=Path, help='Path to a JSON occupancy snapshot')
    args = parser.parse_args()
    try:
        scenario = json.loads(args.scenario.read_text(encoding='utf-8'))
        plan = plan_grid(**scenario)
    except (OSError, TypeError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(asdict(plan), indent=2))


if __name__ == '__main__':
    main()
