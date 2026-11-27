# go1_navigation

Laptop side navigation for the Unitree Go1 with the Robosense Helios 16P (ROS 2 Humble, Docker).
The operator sets the initial pose and a goal from RViz2; Nav2 plans on the map, follows the path
avoiding the obstacles the LiDAR sees, and stops when data are missing, the goal cannot be reached
or the goal is cancelled.

Only **upstream Nav2 Humble** components (apt `ros-humble-*` 1.1.x) are used. The workspace contains
launch files only: no custom nodes, plugins or behavior trees.

```
 dog (helios16p_kiss-icp_cyclone, domain 3)        laptop (domain 7)
  /scan, /tf, /tf_static, /kiss/odometry ── zenoh ──► zenoh_client ──► go1_navigation
  /cmd_vel ◄──────────────────────────────── zenoh ◄── zenoh_client ◄──┘
```

## Contents

| File | What |
|---|---|
| `Dockerfile` | `ros:humble-ros-base-jammy` + `ros-humble-navigation2`, `ros-humble-rviz2`, Cyclone DDS; builds `ros_ws` |
| `build.sh` | builds `go1_navigation:latest` (needs `passwd.txt`) |
| `run.sh` | debug container: shell or a given command, X11, mounts `config/`, `maps/`, `ros_ws/src` |
| `docker-compose.yaml` | runs the full stack with RViz2 |
| `entrypoint.sh` | picks the DDS interface, sources ROS, runs the command |
| `cyclonedds_config.xml` | Cyclone DDS on the interface used by zenoh_client |
| `passwd.txt.example` | template of `passwd.txt` (line 1 root, line 2 admin; gitignored) |
| `config/nav2_params.yaml` | all Nav2 parameters (documented inline) |
| `config/go1_navigation.rviz` | RViz2 session (map, scan, costmaps, plan, footprint, monitor zones, Nav2 panel) |
| `maps/links/` | test map (copied from go1_teach_repeat `maps/links`) |
| `ros_ws/src/go1_navigation_bringup` | launch files (`go1_navigation_launch.py`, `localization_launch.py`, `navigation_launch.py`) |

## Build and run

```bash
cp passwd.txt.example passwd.txt   # set the passwords
./build.sh
# zenoh_client must be running (dog topics in ROS_DOMAIN_ID 7)
xhost +SI:localuser:$(id -un)
docker compose up                  # or: ./run.sh ros2 launch go1_navigation_bringup go1_navigation_launch.py
```

`passwd.txt` reaches the build as a BuildKit secret: it is not stored in any image layer.
`config/` and `maps/` are mounted read-only, so parameters can be changed without rebuilding.

Launch arguments (`ros2 launch go1_navigation_bringup go1_navigation_launch.py --show-args`):
`params_file`, `map`, `rviz_config` (defaults from `GO1_NAV_PARAMS`, `GO1_NAV_MAP`, `GO1_NAV_RVIZ`),
`use_rviz`, `use_localization`, `use_sim_time`, `autostart`, `use_respawn`, `log_level`.
`GO1_NAV_IFACE` forces the DDS network interface (default: interface of the default route).

Operator workflow in RViz2: "2D Pose Estimate" for the initial pose, then "Nav2 Goal" (or
"2D Goal Pose", topic `/goal_pose`); the "Navigation 2" panel shows the state and cancels the goal.

