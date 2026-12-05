import math
import unittest

from lidar_drone.airmouse_preview_core import GridGeometry, MissionPreview, stamp_is_fresh


class MissionPreviewTests(unittest.TestCase):
    def setUp(self):
        self.grid = [
            [100, 100, 100, 100, 100, 100, 100, 100],
            [100,   0,   0,   0,   0,   0,   0, 100],
            [100,   0,   0,   0,   0,   0,  -1, 100],
            [100,   0,   0,   0,   0,   0,   0, 100],
            [100, 100, 100, 100, 100, 100, 100, 100],
        ]
        self.geometry = GridGeometry(0.25, 0.0, 0.0, 0.0)
        self.home = self.geometry.center((2, 2))
        self.waypoint = self.geometry.center((4, 2))
        self.mission = MissionPreview(20, 0.25, 0.20, 4)
        self.identity = (0.0, 0.0, 0.0)

    def decide(self, pose, now, transform=None):
        return self.mission.decide(self.grid, self.geometry, pose,
                                   transform or self.identity, now)

    def test_requires_explicit_start(self):
        self.assertEqual(self.decide(self.home, 1).mode, 'idle')

    def test_start_explore_return_and_complete(self):
        self.mission.start(self.home, 1)
        outbound = self.decide(self.home, 2)
        self.assertEqual(outbound.mode, 'explore')
        self.assertEqual(outbound.path, ((2, 2), (3, 2), (4, 2)))
        self.assertEqual(outbound.return_path[-1], (2, 2))
        self.mission.returning = True
        inbound = self.decide(self.waypoint, 5)
        self.assertEqual(inbound.mode, 'return')
        self.assertEqual(inbound.path, outbound.return_path)
        self.assertEqual(self.decide(self.home, 7).mode, 'complete')
        self.assertEqual(self.decide(self.home, 8).mode, 'complete')

    def test_return_latches_as_reserve_is_reached(self):
        self.mission.start(self.home, 1)
        current = self.geometry.center((3, 2))
        self.assertEqual(self.decide(current, 17).mode, 'return')
        self.assertTrue(self.mission.returning)

    def test_home_is_reprojected_after_slam_correction(self):
        self.mission.start(self.home, 1)
        self.mission.returning = True
        plan = self.decide(self.waypoint, 2, (-0.25, 0.0, 0.0))
        self.assertEqual(plan.path, ())
        self.assertEqual(plan.reason, 'start_or_home_lacks_clearance')
        plan = self.decide(self.geometry.center((3, 2)), 3, (0.25, 0.0, 0.0))
        self.assertEqual(plan.path, ((4, 2), (3, 2)))

    def test_clock_rewind_clears_home(self):
        self.mission.start(self.home, 10)
        self.assertEqual(self.decide(self.home, 1).reason, 'clock_reset')
        self.assertEqual(self.decide(self.home, 2).mode, 'idle')

    def test_rotated_map_origin_returns_correct_row_and_column(self):
        geometry = GridGeometry(0.1, 4.0, -1.0, math.pi / 2)
        self.assertEqual(geometry.cell(*geometry.center((12, 4))), (12, 4))
        self.assertEqual(geometry.cell(*geometry.center((-1, 1))), (-1, 1))

    def test_timestamp_requires_recent_nonzero_stamp(self):
        self.assertTrue(stamp_is_fresh(5, 5.25, 0.25))
        self.assertFalse(stamp_is_fresh(5, 5.26, 0.25))
        self.assertFalse(stamp_is_fresh(0, 0, 0.5))
        self.assertFalse(stamp_is_fresh(5.1, 5, 0.5))
        self.assertTrue(stamp_is_fresh(5.1, 5, 0.5, future_slack=0.2))
