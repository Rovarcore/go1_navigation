# Workspace for out-of-the-box Go1 Navigation

This project aims to let a Go1 Unitree robot dog reach a goal set in Rviz through Navigation 2, avoiding static and dynamic obstacles within the limits of its sensors, on ROS 2 Humble.

§


---


# Content

This project borns as an applicative oriented project, here you will find a ready for building container workspace that runs on the **laptop**.
The dog runs the helios16p wrapper unchanged (LiDAR, Kiss-ICP odometry, /scan, cmd_vel to the dog), the two sides talk through the zenoh containers (zenoh_go1 router on the dog, zenoh_client on the laptop).

What it does:

- Localizes the dog in a map with AMCL, the initial pose is set in Rviz (2D Pose Estimate).

- Navigates to the goal set in Rviz (Nav2 Goal or 2D Goal Pose), replanning the global path at 1 Hz and avoiding with the MPPI controller what the LiDAR sees.

- Smooths the commands (velocity smoother) and passes them through a last safety layer (collision monitor) that slows down the dog and keeps a time margin before any contact seen on /scan.

- Stops when the goal is cancelled, when it cannot be reached, when /scan stops arriving or when a navigation node dies (see § Stop conditions and § Known issues for what happens next).

It uses **only upstream Navigation 2 Humble** components (apt ros-humble-* 1.1.20): the workspace holds launch files only, no custom nodes, plugins or behavior trees.

The container workspace contains:

- The ros2 humble go1_navigation_bringup package (launch files only)

- A passwd.txt for configuring your users passwords (create it from passwd.txt.example, line 1 root, line 2 admin)

- A build.sh script for building your container

- A run.sh script for running the container for debugging, it mounts config, maps and ros_ws/src

- An entrypoint.sh to let you tune the container's boot, it picks the network interface for Cyclone DDS and starts the main launch file

- An xml config file for Eclipse Cyclone DDS rmw, on the same interface used by zenoh_client

- The dockerfile needed for the build and a docker-compose.yaml file to spin the container using compose plugin

- A config folder with every configuration in use (nav2_params.yaml, go1_navigation.rviz), mounted into the container as /home/admin/config: edit and relaunch, without rebuilding

- A maps folder with the test map (maps/links, from go1_teach_repeat)

  **NOTE:* passwd.txt reaches the build as a BuildKit secret, it is not stored in any image layer. ROS_DOMAIN_ID is 7 and ROS_LOCALHOST_ONLY is 0, as zenoh_client.


---

# § Architecture 

```
 DOG (unchanged, domain 3)                          LAPTOP (this container, domain 7)
 pointcloud_to_laserscan -> /scan ──┐               map_server ── /map
 kiss_icp -> /kiss/odometry, TF ────┤  zenoh  ───►  amcl ──────── TF map->odom
            odom->base_link         │               planner_server (NavFn) -> /plan
 static TF base_link->rslidar ──────┘               controller_server (MPPI, Omni)
                                                        │ cmd_vel_nav  (behavior_server too)
                                                    velocity_smoother
                                                        │ cmd_vel_smoothed
 cmd_processor <- /cmd_vel  ◄────────────  zenoh  ◄── collision_monitor -> /cmd_vel
```

The Humble nav2_bringup does not remap behavior_server and does not start collision_monitor, so the launch files wire the chain above: also the recoveries (Spin, BackUp) go through the smoother and the collision monitor.

---


## § Workspace structure 

```
go1_navigation/
├── Dockerfile, build.sh, run.sh, docker-compose.yaml, entrypoint.sh
├── cyclonedds_config.xml, passwd.txt.example
├── config/        nav2_params.yaml, go1_navigation.rviz
├── maps/links/    map.yaml, map.pgm
└── ros_ws/src/go1_navigation_bringup/
    ├── launch/    go1_navigation_launch.py, localization_launch.py, navigation_launch.py
    └── test/      test_launch_descriptions.py
```

---


## § Launch file parameters 

go1_navigation_launch.py is the main launch file (localization + navigation + Rviz), the one started by the container. Its parameters:

- params_file:='<yaml file>' -> Nav2 parameters, by default /home/admin/config/nav2_params.yaml (GO1_NAV_PARAMS).

- map:='<map yaml>' -> map for map_server, by default /home/admin/maps/links/map.yaml (GO1_NAV_MAP).

- rviz_config:='<rviz file>' -> Rviz session, by default /home/admin/config/go1_navigation.rviz (GO1_NAV_RVIZ).

- use_rviz:=True/False -> starts Rviz, by default True.

- use_localization:=True/False -> starts map_server and amcl, by default True.

- use_sim_time:=True/False -> simulation time, by default False.

- autostart:=True/False -> lifecycle managers bring the nodes up by themselves, by default True.

- use_respawn:=True/False -> respawns crashed Nav2 nodes, by default False.

- log_level:=<level> -> by default info.

localization_launch.py and navigation_launch.py can be started alone with the same parameters. GO1_NAV_IFACE (environment) forces the network interface of Cyclone DDS, by default the interface of the default route.

---


## § Configuration files 

nav2_params.yaml holds every node of the stack, each value that differs from the Humble defaults is commented in the file. The main choices:

parameter | value | why
----------|-------|----
footprint | x -0.35..0.25, y -0.15..0.15 m | Go1 body from go1_description (trunk 0.376 m, front sensors at +0.28 m, feet at +-0.147 m) around base_link, that is the LiDAR origin 0.05 m ahead of the trunk centre, plus leg swing; to be checked on the dog
controller | MPPI, motion_model Omni | cmd_processor forwards linear.y to the Go1
velocities | vx 0.4 / -0.2, vy 0.2, wz 0.8 | conservative indoor values
local costmap | 5x5 m rolling, scan only, expected_update_rate 0.5 s | /scan older than 0.5 s stops the controller
obstacle layer | min_obstacle_height -1.0, inf_is_valid False | scan points lie on the LiDAR plane (z about 0 in odom); a ray without a hit is not proof of free space
planner | NavFn, tolerance 0.0 | plans to the requested goal or fails (§ Known issues 1)
velocity smoother | OPEN_LOOP, velocity_timeout 0.5 s | Kiss-ICP odometry has no twist
collision monitor | slowdown (footprint +0.30 m), approach 1.2 s, stop (footprint +0.05 m) | stop polygon mostly inside the 0.35 m blind range, approach is the main protection
lifecycle | bond_timeout 4.0 s | a dead node brings the stack down

go1_navigation.rviz shows map, scan, costmaps, global plan, footprint, collision monitor zones, AMCL particles and the Navigation 2 panel (state and cancel).

---


## § Interfaces 

From helios16p_kiss-icp_cyclone and the zenoh allow lists (zenoh_go1/zenoh_config_router_demo.json, zenoh_client/zenoh_config_demo.json) the laptop receives /scan, /tf, /tf_static, /kiss/odometry and publishes /cmd_vel. The point cloud does not reach the laptop.

interface | source | used by
----------|--------|--------
/scan LaserScan, frame rslidar, 10 Hz, from the LiDAR plane up to +1 m, 0.35-8 m | pointcloud_to_laserscan on the Jetson | amcl, costmaps, collision_monitor
TF odom -> base_link | Kiss-ICP | everything
TF base_link -> rslidar (identity) | static publisher on the dog | everything
/kiss/odometry (pose only, twist always zero) | Kiss-ICP | bt_navigator, controller_server
/cmd_vel Twist (linear.x, linear.y, angular.z) | collision_monitor output | unitree_nav cmd_processor
TF map -> odom | amcl (the dog runs with nomap:=True) |

---


## § Components (Nav2 Humble, verified on the humble branch, v1.1.20)

package / plugin | role
-----------------|-----
nav2_map_server, nav2_amcl (OmniMotionModel) | map and localization (map -> odom)
nav2_bt_navigator | NavigateToPose, /goal_pose subscription, default tree navigate_to_pose_w_replanning_and_recovery.xml (replans at 1 Hz, ClearCostmap / Spin / Wait / BackUp, 6 retries, then abort)
nav2_planner + nav2_navfn_planner/NavfnPlanner | global path on the global costmap (static map + scan + inflation)
nav2_controller + nav2_mppi_controller::MPPIController (Omni) | local control on the 5x5 m local costmap (scan + inflation)
nav2_behaviors (Spin, BackUp, Wait) | recoveries
nav2_velocity_smoother | acceleration limits, zero after 0.5 s without input
nav2_collision_monitor | slowdown and approach (time to collision) on /scan, last block before /cmd_vel
nav2_lifecycle_manager | startup and bond (4 s), a dead node brings the stack down
nav2_rviz_plugins | Nav2 Goal tool, Navigation 2 panel, particle cloud

---


## § Stop conditions (as implemented by the upstream sources)

event | behavior
------|---------
Goal cancelled (Rviz panel) | controller_server publishes zero, smoother decelerates
Goal unreachable | default tree runs the recoveries, then aborts, controller publishes zero
/scan older than 0.5 s | local costmap not current: controller_server stops publishing (waits), velocity_smoother decelerates to zero after 0.5 s; the goal stays active and the dog resumes by itself when the scan returns (§ Known issues 2)
Nav2 node down | bond lost after 4 s: navigation nodes deactivated in reverse order, collision_monitor first (no more output); a crashed controller_server stops publishing and the smoother decelerates; before the bond expires the default tree may run a Spin recovery (§ Known issues 3)
Laptop, container or Wi-Fi lost | no command reaches the dog, cmd_processor zeroes the velocity 250 ms after the last /cmd_vel
Obstacle on the commanded trajectory | MPPI avoids it if it is in the local costmap, collision_monitor slows down / scales the command to keep 1.2 s before contact

---


## § Building 

```bash
cd go1_navigation
cp passwd.txt.example passwd.txt     # set the passwords
./build.sh
xhost +SI:localuser:$(id -un)        # Rviz in the container
docker compose up                    # or ./run.sh ros2 launch go1_navigation_bringup go1_navigation_launch.py
```

zenoh_client must be running, it brings the dog topics into ROS_DOMAIN_ID 7.

Inside Rviz: 2D Pose Estimate for the initial pose, then Nav2 Goal (or 2D Goal Pose, topic /goal_pose); the Navigation 2 panel shows the state and cancels the goal.

---


## § Limits 

- Dynamic obstacles: avoidance is reactive only. Costmaps are updated by each scan (marking and raytrace clearing), no Humble component estimates or predicts the motion of obstacles. Slow moving obstacles are handled like static ones refreshed at 10 Hz, fast ones are not guaranteed.

- Blind zones: nothing closer than 0.35 m to the LiDAR (driver min_distance), nothing below the LiDAR plane (pointcloud_to_laserscan min_height 0.0 in rslidar). Most of the stop polygon lies in the blind range, the approach polygon (predictive) is the main protection.

- collision_monitor (Humble) ignores a source older than source_timeout or never received: it does not stop by itself on missing data (the stop comes from the costmap / smoother chain). It also processes only when a command arrives.

- Clocks: data freshness uses header stamps (collision_monitor source_timeout, TF lookups). The dog uses the LiDAR clock (use_lidar_clock: true). Laptop and dog clocks are assumed synchronized, with unsynchronized clocks the stack is not reliable.

- Odometry without twist: Kiss-ICP publishes pose only, so the smoother runs open loop and MPPI starts every rollout from zero velocity.

- Rays without a hit do not clear (inf_is_valid: false): an obstacle that left in front of open space may stay in the costmap until a ClearCostmap recovery.

- Recoveries with a stale scan: Spin / BackUp check collisions on the local costmap, which is no longer updated when /scan stops; the collision monitor ignores the stale source. A recovery that starts with a stale scan runs to its end (BackUp 0.30 m at 0.05 m/s, Spin 1.57 rad).

---


## § Tests 

colcon test runs flake8, xmllint and a pytest that loads every launch file.

Container smoke test (2026-12-04, --memory=512m, ROS_LOCALHOST_ONLY=1, static TF and a test LaserScan publisher in place of the dog, dog not moving):

check | result
------|-------
all lifecycle nodes active, map -> odom from amcl after the initial pose | ok
goal then cancel | CANCELED, /cmd_vel zero 0.07 s after the cancel
goal then /scan stopped | controller silent after 0.54 s, /cmd_vel zero 1.39 s after the last scan
fixed 0.3 m/s on cmd_vel_smoothed, object 0.6 m / 0.45 m ahead | /cmd_vel 0.25 / 0.125 m/s (approach)
same, /scan stopped | /cmd_vel stays 0.3 m/s (Humble collision_monitor ignores the source)

Kinematic test (2026-12-04, 3 runs per case): a test-only stand-in for the dog, kept outside this repository in HELIOS_PROJECT/go1_navigation_testbench. It integrates /cmd_vel (250 ms hold like cmd_processor, first-order lag 0.15 s), publishes odom -> base_link, pose-only /kiss/odometry and a /scan ray-cast on the links map plus cylinders (r 0.25 m), LiDAR blind range occluding. Perfect odometry, no Wi-Fi latency, synced clocks. Corridor goal 8.6 m from (-3.1, 4.12) to (5.4, 5.37).

case | result (3/3 unless noted)
-----|--------------------------
free corridor | SUCCEEDED, 25 s, final error 0.10-0.12 m
static obstacle on the path | SUCCEEDED, min clearance 0.30-0.31 m
obstacle crossing at 0.4 m/s | SUCCEEDED, min clearance 0.28-0.35 m
obstacle head-on at 0.3 m/s | SUCCEEDED, min clearance 0.13-0.21 m
corridor closed by a wall of obstacles | inconsistent: 1 SUCCEEDED by a 37 m detour, 1 ABORTED after 34 s, 1 still running at 240 s; in the aborted run the rear corner touched a single map cell (5 cm) inside the blind range (§ Known issues 4)
goal inside a wall | SUCCEEDED 0.43-0.46 m from the requested goal before the fix, now ABORTED (§ Known issues 1)
cancel at 0.37 m/s | stopped in 0.52-0.69 s, 0.07-0.09 m
/scan lost at 0.37 m/s | stopped in 1.40-1.45 s, 0.40-0.42 m; the goal stays active, no abort
/scan lost for 5 s then back | dog resumes by itself 0.4 s after the scan comes back
controller_server killed at 0.38 m/s | translation stopped in 1.0-2.9 s, 0.11-0.26 m; the tree then runs a Spin recovery (0.8 rad/s) until the lifecycle manager brings the stack down (bond 4 s)

Still to verify on the real Go1: localization on the map, avoidance while moving, footprint, stop distances, Wi-Fi loss (cmd_processor 250 ms timeout), CPU load of MPPI on the laptop.

---


# § Known issues 

Each issue was analyzed with a PDCA cycle on the testbench (3 runs per case, evidence in go1_navigation_testbench/results/<label>). To reproduce, from HELIOS_PROJECT/go1_navigation_testbench run ./bench.sh <label> 3 <cases> and then python3 analyze.py results/<label> (image go1_navigation:latest, this repository's config folder is mounted).

## § 1. Goal inside a wall reported as reached (2026-12-04, fixed)

Problem: a goal on a wall cell (1.5, 6.72) of the links map ended SUCCEEDED with the dog 0.45-0.49 m away; a goal on an obstacle not in the map was never completed (dog circling it for 240 s, 25-33 m travelled, timeout).

Root cause: nav2_navfn_planner (Humble navfn_planner.cpp, makePlan) with tolerance > 0 replaces a goal whose cell is lethal or inscribed (cost >= 253, that is the 0.30 m wide footprint would overlap the obstacle) with the nearest reachable cell inside a +-tolerance square, without failing. controller_server checks arrival against the last pose of the path (end_pose_ = path.poses.back()), so the goal checker (0.25 m) was satisfied around the substitute goal. The measured plan end was 0.25 m from the requested goal. Discarded: goal checker too loose (valid goals end 0.18-0.23 m away, inside its 0.25 m); localization (it adds to the final error but does not move the goal, § Known issues 5).

Fix: planner_server GridBased.tolerance 0.0 (was 0.25), the planner plans to the requested goal or fails. Goals on free or inflated cells (cost < 253) are planned exactly as before.

Verification (labels p1_before / p1_after, effective parameters recorded with ros2 param get in every run):

case | before (tolerance 0.25) | after (tolerance 0.0)
-----|-------------------------|----------------------
goal in a wall (1.5, 6.72) | SUCCEEDED x3, final 0.49 / 0.45 / 0.45 m | ABORTED x3 after 20.9 s, dog moved 0.32 m (recoveries), no contact
goal 0.125 m from a wall, inside the inscribed radius (0.0, 6.45) | SUCCEEDED x3, final 0.29 / 0.35 / 0.31 m | ABORTED x3 after 20.8-20.9 s, moved 0.31-0.32 m
valid goal near a wall, footprint clearance 0.11 m (0.2, 6.15) | SUCCEEDED x3, final 0.19 / 0.21 / 0.23 m | SUCCEEDED x3, final 0.21 / 0.18 / 0.20 m
goal on an obstacle not in the map (r 0.25 m) | no end x3 (timeout 240 s, 25-33 m travelled) | ABORTED x3 after 48-51 s, min clearance 0.15 / 0.21 / 0.21 m, no contact
regression free | | SUCCEEDED x3, final 0.14 / 0.10 / 0.10 m
regression static obstacle | | SUCCEEDED x3, min clearance 0.31 / 0.31 / 0.30 m
regression crossing obstacle | | SUCCEEDED x3, min clearance 0.33 / 0.31 / 0.33 m
regression head-on obstacle | | SUCCEEDED x3, min clearance 0.17 / 0.15 / 0.20 m

Residual limits: before aborting an impossible goal the default tree runs its recoveries (Spin, Wait, BackUp 0.30 m), so the dog still moves about 0.3 m (§ Known issues 3). A goal on a cell that a person or object occupies at that moment is now refused instead of replaced. The final error of reached goals still includes the localization error.

Cases: goal_in_wall goal_inscribed goal_near_wall_valid goal_on_obstacle free static crossing headon.

## § 2. Scan loss: the goal stays active and the dog resumes by itself (2026-12-04, accepted)

Behavior: when /scan stops the dog stops (1.29-1.38 s, 0.35-0.39 m at 0.37 m/s), but the NavigateToPose goal never ends; when the scan returns the dog continues the navigation without any operator action.

Root cause (launch logs and Humble sources): without scans amcl stops updating map -> odom, FollowPath fails on the TF lookup and the default tree starts its recoveries. Then controller_server waits for a current local costmap in an unbounded loop that does not check for cancel (while (!costmap_ros_->isCurrent()), Humble controller_server.cpp) and the planner stops returning too (after about 10 s). No action returns a result, so the 6 retries of the tree are never used up. Jazzy bounds this wait with costmap_update_timeout, Humble and Iron do not have it.

Decision: accepted as is (owner, 2026-12-04), no custom watchdog, no backport, no tree change. Considered and rejected: a scan watchdog node cancelling the goal (custom code); backport of the Jazzy costmap_update_timeout (patched Nav2); the official Humble tree without recoveries navigate_w_replanning_time.xml (not tested, drops every recovery).

Measurements (label p2_before, goal 8.6 m along the corridor, scan lost 10 s after the goal):

case | result
-----|-------
scan lost for 60 s | stopped after 1.29 / 1.36 / 1.38 s; goal still active after 60 s, no motion during the outage
scan lost for 5 s, then back | dog moving again 0.41-0.48 s after the scan returns; in run 1 on the old path (new path at +0.79 s)
scan lost for 30 s, then back | SUCCEEDED 3/3 (final 0.13 / 0.19 / 0.16 m, no contact); new path at +0.55 / +0.46 / +0.06 s, first command at +0.61 / +0.53 / +0.66 s; FollowPath fails twice in the first 0.6 s (TF, empty path) in every run, and in run 1 this started a Spin recovery (1.57 rad, +0.63 to +3.03 s) before driving on
cancel 3 s into the outage | CANCELED after 0.03-0.04 s, no motion when the scan returns
cancel 20 s into the outage | CANCELED after 0.50 / 0.57 / 0.63 s, no motion when the scan returns

For the operator:

- After a scan or Wi-Fi outage of any length the dog resumes the goal without confirmation, and it may first run a recovery (Spin 1.57 rad) as soon as the data return.

- During the outage the goal is shown as running, only the logs report the stale scan. To stop the mission cancel the goal (Rviz Navigation 2 panel): the cancel is applied during the outage and the dog does not move when the data return.

- On the real dog the most likely cause is a Wi-Fi drop, which also stops /cmd_vel and the odometry: the dog stops by itself 250 ms after the last command (cmd_processor).

Cases: scan_off_long scan_blip scan_blip30 scan_cancel scan_cancel_late, timings with python3 analyze_scan_events.py results/<label>.

## § 3. Controller crash: Spin recovery before the stack shuts down (2026-12-05, accepted)

Behavior: after controller_server dies while the dog moves, translation stops, then the dog turns in place by about 90 degrees at 0.8 rad/s before the lifecycle manager shuts navigation down.

Sequence (launch logs, identical in the 3 runs): the next FollowPath goal is not acknowledged within default_server_timeout and the BT node returns FAILURE; the local ClearCostmap service times out (the costmap lived in the dead process); the default tree runs its Spin recovery (1.57 rad, about 2.4 s), retries FollowPath (fails again) and starts Wait; about 4 s after the crash the lifecycle manager detects the lost bond and deactivates the navigation nodes in reverse order, collision_monitor first (output stops), then one node every 1.1 s; the goal ends ABORTED.

Root cause: Humble action results carry no error code (nav2_msgs/action/FollowPath result is std_msgs/Empty, error codes exist only in later distributions), so the default tree cannot tell a dead server from a blocked path and runs the same recoveries. During the Spin, behavior_server checks collisions on the last local_costmap/costmap_raw published by the dead process (frozen), the only live protection is collision_monitor on /scan (blind range 0.35 m). After a cancel no recovery runs (the tree is halted, 6/6 cancel runs of § Known issues 2).

Decision: accepted as is (owner, 2026-12-05), to stay on the official default tree: later Nav2 distributions add error codes and trees that skip recoveries a controller error cannot fix, which this keeps directly adoptable. Considered and rejected: bond_timeout 4.0 -> about 1.0 s (shorter, not avoided, risk of false alarms under load); official tree without recoveries (any failure aborts at once); copy of the default tree without Spin and BackUp (diverges from upstream, loses BackUp where MPPI finds no valid trajectory).

Measurements (label p3_before, kill -9 of controller_server 10 s after the goal, dog at 0.36-0.39 m/s):

run | translation stopped | Spin | distance after the crash | result
----|---------------------|------|--------------------------|-------
1 | 0.81 s | +0.30 to +3.01 s, 1.74 rad | 0.18 m | ABORTED
2 | 0.82 s | +0.23 to +3.02 s, 1.76 rad | 0.17 m | ABORTED
3 | 1.00 s | +1.12 to +3.82 s, 1.75 rad | 0.27 m | ABORTED

Across all testbench runs Spin / BackUp ran only after failures or impossible goals (blocked corridor, goal in a wall / inscribed / on an obstacle, scan loss, controller crash), never in nominal navigation.

Cases: kill_ctrl, the BT sequence is in each run's launch.log.

## § 4. Blocked corridor and contact inside the LiDAR blind range (2026-12-05, accepted, open)

Behavior: with the corridor closed by a wall of obstacles the outcome is not repeatable (SUCCEEDED after a 38-59 m detour, or ABORTED after 230-250 s), and in some runs the footprint touches map cells at the same cluttered spot (-7.8, 0.55).

Findings:

- Contact inside the blind range: the LiDAR returns nothing within 0.35 m, so a mapped obstacle that enters that range is no longer marked by the scan and the local costmap (scan only) loses it. Reproduced deterministically (case turn_near_speckle: start with a 5 cm map cell 0.29 m from the LiDAR, footprint clearance 0.04 m, turn towards it): contact 3/3, 1.45 s each. A long wall inside the blind range does not cause contact (case turn_near_wall, 0/3), its farther part is seen and inflated.

- Detours: every detour of the closed corridor passes through cells the map marks unknown (up to 30-82 % of a run's samples) and through cluttered unmapped areas, where the localization error is the largest (§ Known issues 5). The local costmap is in odom and uses only the scan, so these contacts do not depend on amcl.

Changes tested and not adopted:

- Static layer in the local costmap (cycle 1): contact in turn_near_speckle 3/3 -> 0/3 (two batches), regression 42/42 unchanged; MPPI found no valid trajectory at the start of that case (recoveries, 24-34 s instead of 13 s). The closed corridor still had contacts (2/3). Not adopted (owner, 2026-12-05): it couples local control to map age and localization (mapped obstacles that moved, or a map shifted by a localization error, would appear near the dog) to prevent a contact that needs a mapped obstacle inside the blind range.

- allow_unknown false for the planner (cycle 2): no measurable effect in the testbench, whose world treats unknown map cells as empty and transparent (the scan clears them); reverted because it cannot be verified there.

The closed corridor stays open.

Measurements (labels p4_before, p4_after = static layer, p4_after2 = static layer + allow_unknown false):

case | p4_before | p4_after | p4_after2
-----|-----------|----------|----------
closed corridor | SUCCEEDED, SUCCEEDED, ABORTED; contacts 0/3 | SUCCEEDED, ABORTED, ABORTED; contacts 2/3 (394, 922 samples) | SUCCEEDED, ABORTED, ABORTED; contacts 1/3 (96 samples)
turn_near_speckle | SUCCEEDED 3/3, contact 3/3 (29 samples each) | SUCCEEDED 3/3, contact 0/3 | SUCCEEDED 3/3, contact 0/3
turn_near_wall | SUCCEEDED 3/3, contact 0/3 | SUCCEEDED 3/3, contact 0/3 | SUCCEEDED 3/3, contact 0/3

Trajectory plots: results/blocked_p4_*.png in the testbench (plot_runs.py). Cases: blocked turn_near_speckle turn_near_wall.

## § 5. Localization accuracy (2026-12-05, accepted)

Measurement fix: the first analyses compared the true pose with the last /amcl_pose, which amcl publishes only after an update (every update_min_d 0.2 m / update_min_a 0.2 rad of motion, Humble amcl_node.cpp), so those values were partly stale. The testbench now records the current estimate, TF map -> base_link, at 20 Hz.

Measurements (label p5_before, perfect simulated odometry, 1 cm scan noise):

scenario | median error | p95 | max | max yaw error
---------|--------------|-----|-----|--------------
free corridor | 0.069 / 0.045 / 0.046 m | 0.18 / 0.21 / 0.20 m | 0.18 / 0.21 / 0.21 m (at the goal, mostly across the corridor) | 0.04 rad
static obstacle | 0.053 / 0.058 / 0.115 m | 0.19 / 0.19 / 0.17 m | 0.21 / 0.19 / 0.19 m | 0.05 rad
closed corridor (cluttered, partly unmapped area) | 0.143 / 0.143 / 0.166 m | 0.41 / 0.37 / 0.34 m | 0.51 / 0.50 / 0.49 m | 0.13-0.15 rad

Impact: obstacle avoidance does not depend on amcl (local costmap in odom, scan only). amcl sets the final accuracy at the goal (0.12-0.16 m in these runs, inside the 0.25 m tolerance) and where the global path lies, in cluttered or unmapped areas the path can be shifted by up to about 0.5 m.

Decision: accepted as is (owner, 2026-12-05), amcl keeps the Humble defaults (sigma_hit 0.2, z_rand 0.5, alpha1-5 0.2; max_beams 60 set in nav2_params.yaml). Tuning them in the testbench would fit its idealized odometry, sensor and world (identical to the map) and could be worse on the dog, where Kiss-ICP diverges on some trajectories. Recommended later: tune on real bags with Vicon ground truth (the recordings mentioned in the wss README) and a map of the same environment.

Cases: free static blocked (loc_err_m and loc_yaw_err_rad in the analyze.py output).

---


## § Next steps 

- Tests on the real Go1: localization on the map, avoidance while moving, footprint, stop distances, Wi-Fi loss, CPU load of MPPI on the laptop.

- AMCL tuning on real bags with Vicon ground truth (§ Known issues 5).

- Unsynchronized clocks between dog and laptop (header stamps used by the collision monitor and the TF lookups).

- Move to a later Nav2 distribution when possible: costmap_update_timeout and error codes address § Known issues 2 and 3 upstream.

---


## § Infos on the project 

This project is currently a cooperational project led by Links Foundation and ITS Meccatronica e Aerospazio Piemonte (MAP).
