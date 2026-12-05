import json
from pathlib import Path
import subprocess
import sys
import unittest

from lidar_drone.airmouse_planner import plan_grid


class AirMousePlannerTests(unittest.TestCase):
    def setUp(self):
        self.grid = [[100, 100, 100, 100, 100],
                     [100,   0,   0,   0,  -1],
                     [100,   0, 100, 100, 100],
                     [100,   0,   0,   0,   0]]
        self.home = (1, 3)
        self.start = (1, 2)

    def test_explores_and_finds_return_through_known_free_cells(self):
        plan = plan_grid(self.grid, self.start, self.home, 8, reserve_steps=1)
        self.assertEqual(plan.mode, 'explore')
        self.assertEqual(plan.path, ((1, 2), (1, 1), (2, 1), (3, 1)))
        self.assertEqual(plan.return_path, ((3, 1), (2, 1), (1, 1), (1, 2), (1, 3)))

    def test_budget_accounts_for_both_legs_and_reserve(self):
        plan = plan_grid(self.grid, self.start, self.home, 7, reserve_steps=1)
        self.assertEqual((plan.mode, plan.path), ('return', ((1, 2), (1, 3))))

    def test_unreachable_frontier_does_not_cross_unknown(self):
        plan = plan_grid([[0, -1, 0, -1]], (0, 0), (0, 0), 10)
        self.assertEqual(plan.mode, 'hold')

    def test_disconnected_home_blocks_exploration(self):
        plan = plan_grid([[0, 100, 0, -1]], (2, 0), (0, 0), 10)
        self.assertEqual(plan.reason, 'no_known_return_route')
        self.assertEqual(plan.path, ())

    def test_return_over_budget_is_explicit(self):
        plan = plan_grid(self.grid, self.start, self.home, 0)
        self.assertEqual(plan.reason, 'return_exceeds_budget')

    def test_clearance_excludes_diagonally_adjacent_obstacles(self):
        grid = [[0] * 5 for _ in range(5)]
        grid[3][3] = 100
        plan = plan_grid(grid, (2, 2), (1, 1), 20, clearance_cells=1)
        self.assertEqual(plan.reason, 'start_or_home_lacks_clearance')

    def test_invalid_grid_coordinates_and_budget_are_rejected(self):
        for grid, start, steps in (([[0], [0, 0]], self.start, 4),
                                   ([[101]], self.start, 4),
                                   (self.grid, (1.0, 2), 4),
                                   (self.grid, self.start, -1)):
            with self.subTest(grid=grid, start=start, steps=steps):
                with self.assertRaises(ValueError):
                    plan_grid(grid, start, self.home, steps)

    def test_cli_can_reach_a_frontier_with_clearance(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, '-m', 'lidar_drone.airmouse_planner',
             'data/airmouse/bench_grid.json'],
            cwd=root, check=True, capture_output=True, text=True,
        )
        plan = json.loads(result.stdout)
        self.assertEqual(plan['mode'], 'explore')
        self.assertEqual(plan['path'][-1], [4, 2])
        self.assertEqual(plan['return_path'][-1], [2, 2])
