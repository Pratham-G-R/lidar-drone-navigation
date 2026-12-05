# airMOUSE build configuration

Use the existing Raspberry Pi 4 and RPLidar A1 to bring up the GPS-free mapping and mission preview on the bench. Use the existing Pixhawk 2.4.8 to read firmware and check telemetry. Confirm the exact board variant and firmware features before selecting it for indoor flight.

| Subsystem | Build candidate | Integration gate |
| --- | --- | --- |
| Companion | Raspberry Pi 4 and official 5.1 V / 3 A USB-C supply for bench | Run LiDAR and camera together and check compute load and undervoltage. |
| LiDAR | SLAMTEC RPLidar A1 with stock USB adapter | Measure mount transform and verify a clear horizontal sweep. |
| Flight controller | Holybro Pixhawk 6C Mini and analog PM02 V3, if replacement is needed | Confirm ArduPilot features, exact port pinouts, power monitor calibration and aggregate current margin. |
| Downward sensing | Holybro H-Flow for the documented DroneCAN configuration | Check floor-texture performance, range validity, CAN termination and mount orientation. |
| Forward RGB | Raspberry Pi Camera Module 3 Wide | Calibrate intrinsics and timestamps. Measure local video latency. |
| Pi flight supply | Separate regulated 5 V branch, Pololu D36V50F5 candidate | Measure voltage at the Pi at full load and fit suitable protection and a proper power harness. |
| Frame and guards | Team-built 250 mm diagonal X frame, 5-inch propellers, 145 mm guard OD target | Measure total mass, center of gravity, protected propeller area and landing clearance. |
| Propulsion | 4S bench candidate, with matched motors, propellers, ESC and battery | Release exact part numbers after thrust, current and weight measurements. |
| Forward depth | Candidate to be selected after perception bench tests | Prove off-plane obstacle coverage and depth accuracy on humans and dummies. |

Use the [board pinout](https://docs.holybro.com/autopilot/pixhawk-6c-mini/pixhawk-6c-mini-ports), [H-Flow setup guide](https://docs.holybro.com/peripherals/h-flow-dronecan/setup-guide), [SLAMTEC A1 specification](https://www.slamtec.com/en/lidar/a1spec) and [Pi 4 specification](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/specifications/) when making the harness. Bench the controller with the propellers removed. Signal UART needs common ground and the correct logic levels, with separate power for the companion.

The bench target is a time-synchronized GNSS-free scan and odometry run with local video. Vehicle integration follows verified power and telemetry, then sensor replay, then propeller-off fault tests. See [mission preview commands](airmouse.md#view-the-mission-paths-during-replay).
