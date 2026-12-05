"""Frame conversion and mission decisions shared by replay and ROS 2."""

from dataclasses import dataclass
from math import ceil, cos, floor, isfinite, sin

from .airmouse_planner import Cell, Plan, plan_grid


@dataclass(frozen=True)
class GridGeometry:
    resolution: float
    origin_x: float
    origin_y: float
    yaw: float

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.resolution, self.origin_x, self.origin_y, self.yaw)):
            raise ValueError('grid transform must be finite')
        if self.resolution <= 0:
            raise ValueError('map resolution must be positive')

    def cell(self, x: float, y: float) -> Cell:
        dx, dy = x - self.origin_x, y - self.origin_y
        cos_yaw, sin_yaw = cos(self.yaw), sin(self.yaw)
        return (floor((cos_yaw * dx + sin_yaw * dy) / self.resolution),
                floor((-sin_yaw * dx + cos_yaw * dy) / self.resolution))

    def center(self, cell: Cell) -> tuple[float, float]:
        x, y = ((coord + 0.5) * self.resolution for coord in cell)
        return transform_xy((x, y), (self.origin_x, self.origin_y, self.yaw))


def transform_xy(point, transform):
    x, y = point
    tx, ty, yaw = transform
    return (tx + cos(yaw) * x - sin(yaw) * y, ty + sin(yaw) * x + cos(yaw) * y)


def stamp_is_fresh(stamp: float, now: float, max_age: float, future_slack: float = 0.0) -> bool:
    return stamp > 0 and -future_slack <= now - stamp <= max_age


@dataclass
class MissionPreview:
    duration: float
    pace_mps: float
    clearance_m: float
    reserve: float
    home_odom: tuple[float, float] | None = None
    started_at: float | None = None
    returning: bool = False
    completed: bool = False
    latest_time: float | None = None

    def __post_init__(self):
        if not all(isfinite(v) for v in (self.duration, self.pace_mps, self.clearance_m, self.reserve)):
            raise ValueError('mission settings must be finite')
        if min(self.duration, self.pace_mps) <= 0 or min(self.reserve, self.clearance_m) < 0:
            raise ValueError('duration and pace must be positive, reserve and clearance nonnegative')

    def start(self, pose_odom, now):
        if not isfinite(now) or not all(isfinite(v) for v in pose_odom):
            raise ValueError('start requires a finite pose and clock')
        self.home_odom = pose_odom
        self.started_at = self.latest_time = now
        self.returning = self.completed = False

    def decide(self, rows, geometry, pose_odom, map_from_odom, now):
        if self.home_odom is None:
            return Plan('idle', 'awaiting_start')
        if not isfinite(now) or now < self.latest_time:
            self.home_odom = None
            return Plan('blocked', 'clock_reset')
        self.latest_time = now
        if self.completed:
            return Plan('complete', 'home_reached')

        remaining = max(0.0, self.duration - (now - self.started_at))
        step_time = geometry.resolution / self.pace_mps
        steps = floor(remaining / step_time)
        # Round up so the requested margin and reserve are never rounded away.
        clearance = ceil(self.clearance_m / geometry.resolution)
        reserve_steps = ceil(self.reserve / step_time)
        start = geometry.cell(*transform_xy(pose_odom, map_from_odom))
        home = geometry.cell(*transform_xy(self.home_odom, map_from_odom))
        plan = plan_grid(rows, start, home, steps, clearance_cells=clearance,
                         reserve_steps=reserve_steps, return_only=self.returning)
        if plan.mode == 'return':
            self.returning = True
        elif plan.mode == 'hold' and self.returning:
            self.completed = True
            return Plan('complete', 'home_reached', plan.path)
        return plan
