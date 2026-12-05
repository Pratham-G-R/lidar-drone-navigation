# NIDAR airMOUSE phase 1

This branch adds a GPS-denied mapping entry point and an offline planner for the NIDAR indoor search and rescue mission. Current flight validation is pending.

## Try the planner

Run these from the repository root.

```bash
python3 -m lidar_drone.airmouse_planner data/airmouse/bench_grid.json
python3 -m unittest discover -s tests -v
```

The JSON input contains an occupancy grid in row-major map order and integer `[x, y]` cells for the current and home positions. Values are `0` for free, `-1` for unknown and `1` to `100` for blocked. Paths use four-connected moves through known free cells. Set `clearance_cells` to exclude a square buffer around blocked cells, unknown cells and the map edge. The sample uses one cell. Budget counts grid moves, with one move per edge. The planner chooses a reachable viewpoint near unmapped space only when the outbound and return paths fit with the configured reserve. It reports `explore`, `return`, `hold` at home or `blocked` with the reason. The input home cell needs to be on the same map as the vehicle.

The output is a grid plan for offline evaluation. A live mission adapter still needs to associate current and home positions with the latest map, convert the cell budget to tested time and energy limits, replan on map updates, and manage attempted or rejected viewpoints. The launch-site pose must be tracked through SLAM loop closures. Use the finer navigation grid for planning and build the separate one-metre scoring overlay from the organiser's reference origin and axes.

## Replay GPS-denied mapping on ROS 2 Jazzy

Build the repo with the existing [setup instructions](setup.md). Supply a rosbag or bench publisher that produces a GPS-independent `nav_msgs/msg/Odometry` on `/airmouse/odom` and a time-aligned `/scan`. The odometry producer must publish continuous local `odom` to `base_link` poses, including yaw. Publish the measured `base_link` to laser extrinsics separately, or use the recorded static TF. In a replay bag, select topics that avoid replaying any duplicate `map → odom` or `odom → base_link` transforms.

```bash
ros2 launch lidar_drone airmouse_mapping.launch.py use_sim_time:=true
```

Start the bag with `--clock` after the launch is up. Use `use_sim_time:=false` for live bench input and `odom_topic:=/your/odom` if the provider uses another topic. The launcher starts the existing odometry broadcaster and asynchronous SLAM Toolbox. The default mapper YAML establishes frame names and an initial 5 cm resolution. Measure scan stability under roll and pitch before relying on the resulting map. Run the legacy support launch and this mapping profile in separate sessions for initial verification to avoid competing TF publishers.

Check that `odom → base_link` has exactly one owner, `map → odom` appears after valid scans arrive, and an out-and-back path produces a consistent map. Log timestamped odometry, scans, TF and maps for review. GPS-free odometry estimation, survivor tracking, live ground-station integration and flight control are subsequent work. The existing all-angle 1 m bench stop distance needs a corridor-specific design and measured clearance validation.

Competition requirements and scoring are in the [NIDAR rulebook v2.2](https://www.nidar.org.in/NIDAR-26-27-Rulebook-Ver_2_2.pdf), especially PS2 and Annexures 2 and 5.
