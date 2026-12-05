"""Read-only airMOUSE ROS 2 mission preview for replay and propeller-off tests."""

import json
from math import atan2, hypot, isfinite

from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import OccupancyGrid, Path
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy, QoSProfile, qos_profile_sensor_data
from rclpy.time import Time
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from std_srvs.srv import Trigger
from tf2_ros import Buffer, TransformException, TransformListener

from .airmouse_planner import Plan
from .airmouse_preview_core import GridGeometry, MissionPreview, stamp_is_fresh
from .nodes import positive, run


def stamp_seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def planar_yaw(q):
    norm = hypot(q.x, q.y, q.z, q.w)
    if not isfinite(norm) or abs(norm - 1.0) > 0.05:
        raise ValueError('invalid orientation')
    x, y, z, w = (v / norm for v in (q.x, q.y, q.z, q.w))
    return atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


class MissionPreviewNode(Node):
    def __init__(self):
        super().__init__('airmouse_mission_preview')
        self.mission = MissionPreview(
            duration=positive(self, 'duration_s', 120.0),
            pace_mps=positive(self, 'preview_pace_mps', 0.25),
            clearance_m=positive(self, 'preview_clearance_m', 0.20),
            reserve=positive(self, 'reserve_s', 20.0),
        )
        self.scan_age = positive(self, 'max_scan_age_s', 0.5)
        self.odom_age = positive(self, 'max_odom_age_s', 0.5)
        self.map_age = positive(self, 'max_map_age_s', 10.0)
        self.scan_stamp = None
        self.map_snapshot = None
        self.buffer = Buffer(node=self)
        self.listener = TransformListener(self.buffer, self)
        self.create_subscription(LaserScan, '/scan', self.on_scan, qos_profile_sensor_data)
        map_qos = QoSProfile(depth=1, durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)
        self.create_subscription(OccupancyGrid, '/map', self.on_map, map_qos)
        self.path = self.create_publisher(Path, '/airmouse/mission_path', 10)
        self.return_path = self.create_publisher(Path, '/airmouse/return_path', 10)
        self.status = self.create_publisher(String, '/airmouse/mission_status', 10)
        self.create_service(Trigger, '/airmouse/preview_start', self.start_preview)
        self.create_service(Trigger, '/airmouse/preview_return', self.return_preview)
        self.create_timer(0.5, self.tick)

    def on_scan(self, scan):
        self.scan_stamp = None
        if scan.header.frame_id and scan.ranges and any(
            isfinite(r) and scan.range_min <= r <= scan.range_max for r in scan.ranges
        ):
            self.scan_stamp = stamp_seconds(scan.header.stamp)

    def on_map(self, msg):
        self.map_snapshot = None
        width, height = msg.info.width, msg.info.height
        if msg.header.frame_id != 'map' or width == 0 or height == 0:
            return
        if len(msg.data) != width * height or any(v < -1 or v > 100 for v in msg.data):
            return
        origin = msg.info.origin
        try:
            geometry = GridGeometry(msg.info.resolution, origin.position.x,
                                    origin.position.y, planar_yaw(origin.orientation))
        except ValueError:
            return
        rows = tuple(tuple(msg.data[i:i + width]) for i in range(0, len(msg.data), width))
        self.map_snapshot = (stamp_seconds(msg.header.stamp), geometry, rows)

    def snapshot(self, now):
        if self.scan_stamp is None or not stamp_is_fresh(self.scan_stamp, now, self.scan_age):
            raise ValueError('scan_missing_or_stale')
        if self.map_snapshot is None or not stamp_is_fresh(self.map_snapshot[0], now, self.map_age):
            raise ValueError('map_missing_or_stale')
        _, geometry, rows = self.map_snapshot
        try:
            odom = self.buffer.lookup_transform('odom', 'base_link', Time())
            map_odom = self.buffer.lookup_transform('map', 'odom', Time())
        except TransformException as exc:
            raise ValueError('transform_unavailable') from exc
        if not stamp_is_fresh(stamp_seconds(odom.header.stamp), now, self.odom_age):
            raise ValueError('odometry_stale')
        # SLAM Toolbox can stamp this edge ahead of the current clock.
        if not stamp_is_fresh(stamp_seconds(map_odom.header.stamp), now, self.map_age, 1.0):
            raise ValueError('map_transform_stale')
        base, mapper = odom.transform.translation, map_odom.transform.translation
        if not all(isfinite(v) for v in (base.x, base.y, mapper.x, mapper.y)):
            raise ValueError('invalid_transform')
        return geometry, rows, (base.x, base.y), (
            mapper.x, mapper.y, planar_yaw(map_odom.transform.rotation))

    def start_preview(self, _request, response):
        now = self.get_clock().now().nanoseconds * 1e-9
        try:
            _, _, pose, _ = self.snapshot(now)
        except ValueError as exc:
            response.message = str(exc)
            return response
        if self.mission.home_odom is not None and not self.mission.completed:
            response.message = 'preview_already_active'
            return response
        self.mission.start(pose, now)
        response.success = True
        response.message = 'home_recorded_in_odom'
        return response

    def return_preview(self, _request, response):
        response.success = self.mission.home_odom is not None and not self.mission.completed
        if response.success:
            self.mission.returning = True
        response.message = 'return_requested' if response.success else 'no_active_preview'
        return response

    def make_path(self, cells, geometry, stamp):
        msg = Path()
        msg.header.stamp, msg.header.frame_id = stamp, 'map'
        for cell in cells:
            pose = PoseStamped()
            pose.header = msg.header
            pose.pose.position.x, pose.pose.position.y = geometry.center(cell)
            pose.pose.orientation.w = 1.0
            msg.poses.append(pose)
        return msg

    def tick(self):
        clock = self.get_clock().now()
        now = clock.nanoseconds * 1e-9
        previous = self.mission.latest_time
        geometry = None
        if previous is not None and now < previous:
            # Invalidate a replay session even if the new loop has no data yet.
            self.mission.home_odom = self.mission.latest_time = None
            self.map_snapshot = self.scan_stamp = None
            plan = Plan('blocked', 'clock_reset')
        else:
            try:
                geometry, rows, pose, transform = self.snapshot(now)
                plan = self.mission.decide(rows, geometry, pose, transform, now)
            except ValueError as exc:
                plan = Plan('blocked', str(exc))

        stamp = clock.to_msg()
        self.path.publish(self.make_path(plan.path, geometry, stamp))
        self.return_path.publish(self.make_path(plan.return_path, geometry, stamp))
        self.status.publish(String(data=json.dumps({
            'mode': plan.mode, 'reason': plan.reason,
            'path_steps': max(0, len(plan.path) - 1),
            'return_steps': max(0, len(plan.return_path) - 1),
        })))


def main():
    run(MissionPreviewNode)
