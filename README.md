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

## Interfaces used

From `helios16p_kiss-icp_cyclone` and the zenoh allow lists (`zenoh_go1/zenoh_config_router_demo.json`,
`zenoh_client/zenoh_config_demo.json`): the laptop receives `/scan`, `/tf`, `/tf_static`,
`/kiss/odometry` and publishes `/cmd_vel`. The point cloud does not reach the laptop.

| Interface | Source | Used by |
|---|---|---|
| `/scan` LaserScan, frame `rslidar`, 10 Hz, from the LiDAR plane up to +1 m, 0.35-8 m | pointcloud_to_laserscan on the Jetson | amcl, costmaps, collision_monitor |
| TF `odom -> base_link` | Kiss-ICP | everything |
| TF `base_link -> rslidar` (identity) | static publisher on the dog | everything |
| `/kiss/odometry` (pose only, twist always zero) | Kiss-ICP | bt_navigator, controller_server |
| `/cmd_vel` Twist (`linear.x`, `linear.y`, `angular.z`) | collision_monitor output | unitree_nav cmd_processor |
| TF `map -> odom` | amcl (the dog runs with `nomap:=True`) | |

Footprint `x in [-0.35, 0.25], y in [-0.15, 0.15]` in `base_link` (= LiDAR origin, 0.05 m ahead of
the trunk centre): Go1 body from `go1_description` (trunk 0.376 m, front sensors at +0.28 m, feet at
+-0.147 m laterally) with a margin for the leg swing. To be checked on the robot.

## Components (Nav2 Humble, verified on the `humble` branch, v1.1.20)

| Package / plugin | Role |
|---|---|
| `nav2_map_server`, `nav2_amcl` (OmniMotionModel) | map and localization (`map -> odom`) |
| `nav2_bt_navigator` | NavigateToPose, `/goal_pose` subscription, default tree `navigate_to_pose_w_replanning_and_recovery.xml` (replans at 1 Hz, ClearCostmap / Spin / Wait / BackUp, 6 retries, then abort) |
| `nav2_planner` + `nav2_navfn_planner/NavfnPlanner` | global path on the global costmap (static map + scan + inflation) |
| `nav2_controller` + `nav2_mppi_controller::MPPIController` (Omni) | local control on the 5x5 m local costmap (scan + inflation) |
| `nav2_behaviors` (Spin, BackUp, Wait) | recoveries |
| `nav2_velocity_smoother` | acceleration limits; zero after 0.5 s without input |
| `nav2_collision_monitor` | slowdown and approach (time to collision) on `/scan`, last block before `/cmd_vel` |
| `nav2_lifecycle_manager` | startup and bond (4 s): a dead node brings the stack down |
| `nav2_rviz_plugins` | Nav2 Goal tool, Navigation 2 panel, particle cloud |

## Stop conditions (as implemented by the upstream sources)

| Event | Behavior |
|---|---|
| Goal cancelled (RViz panel) | controller_server publishes zero; smoother decelerates |
| Goal unreachable | default tree runs the recoveries, then aborts: controller publishes zero |
| `/scan` older than 0.5 s | local costmap not current: controller_server stops publishing (waits) -> velocity_smoother decelerates to zero after 0.5 s; the goal stays active and the robot resumes by itself when the scan returns (see "Accepted behaviors") |
| Nav2 node down | bond lost after 4 s: all navigation nodes deactivated in reverse order, collision_monitor first (no more output); a crashed controller_server stops publishing and the smoother decelerates; before the bond expires the default tree may run a Spin recovery (see "Accepted behaviors" 3) |
| Laptop, container or Wi-Fi lost | no command reaches the dog: cmd_processor zeroes the velocity 250 ms after the last `/cmd_vel` |
| Obstacle on the commanded trajectory | MPPI avoids it if it is in the local costmap; collision_monitor slows down / scales the command to keep 1.2 s before contact |

## Limits

- **Dynamic obstacles**: avoidance is reactive only. Costmaps are updated by each scan (marking and
  raytrace clearing); no Humble component estimates or predicts the motion of obstacles. Slow moving
  obstacles are handled like static ones refreshed at 10 Hz; fast ones are not guaranteed.
- **Blind zones**: nothing closer than 0.35 m to the LiDAR (driver `min_distance`), nothing below the
  LiDAR plane (pointcloud_to_laserscan `min_height: 0.0` in `rslidar`). Most of the stop polygon lies
  in the blind range: the approach polygon (predictive) is the main protection.
- **collision_monitor (Humble)** ignores a source older than `source_timeout` or never received: it
  does not stop by itself on missing data (the stop comes from the costmap / smoother chain above).
  It also processes only when a command arrives.
- **Clocks**: data freshness uses header stamps (collision_monitor `source_timeout`, TF lookups).
  The dog uses the LiDAR clock (`use_lidar_clock: true`). Laptop and dog clocks are assumed
  synchronized; with unsynchronized clocks the stack is not reliable.
- **Odometry without twist**: Kiss-ICP publishes pose only, so the smoother runs open loop and MPPI
  starts every rollout from zero velocity.
- **Rays without a hit do not clear** (`inf_is_valid: false`): an obstacle that left in front of open
  space may stay in the costmap until a ClearCostmap recovery.

- **Recoveries with a stale scan**: Spin / BackUp check collisions on the local costmap, which is no
  longer updated when `/scan` stops; the collision monitor ignores the stale source. A recovery that
  starts with a stale scan runs to its end (BackUp 0.30 m at 0.05 m/s, Spin 1.57 rad).

## Tests

`colcon test` runs flake8, xmllint and a pytest that loads every launch file.

Container smoke test (2026-12-04, `--memory=512m`, `ROS_LOCALHOST_ONLY=1`, static TF and a test
LaserScan publisher in place of the dog, robot not moving):

| Check | Result |
|---|---|
| all lifecycle nodes active, `map -> odom` from amcl after the initial pose | ok |
| goal then cancel | `CANCELED`, `/cmd_vel` zero 0.07 s after the cancel |
| goal then `/scan` stopped | controller silent after 0.54 s, `/cmd_vel` zero 1.39 s after the last scan |
| fixed 0.3 m/s on `cmd_vel_smoothed`, object 0.6 m / 0.45 m ahead | `/cmd_vel` 0.25 / 0.125 m/s (approach) |
| same, `/scan` stopped | `/cmd_vel` stays 0.3 m/s (Humble collision_monitor ignores the source) |

Kinematic test (2026-12-04, 3 runs per case): a test-only stand-in for the dog, kept outside this
repository in `HELIOS_PROJECT/go1_navigation_testbench`
integrates `/cmd_vel` (250 ms hold like cmd_processor, first-order lag 0.15 s), publishes
`odom -> base_link`, pose-only `/kiss/odometry` and a `/scan` ray-cast on the links map plus
cylinders (r 0.25 m), LiDAR blind range occluding. Perfect odometry, no Wi-Fi latency, synced clocks.
Corridor goal 8.6 m from (-3.1, 4.12) to (5.4, 5.37).

| Case | Result (3/3 unless noted) |
|---|---|
| free corridor | SUCCEEDED, 25 s, final error 0.10-0.12 m |
| static obstacle on the path | SUCCEEDED, min clearance 0.30-0.31 m |
| obstacle crossing at 0.4 m/s | SUCCEEDED, min clearance 0.28-0.35 m |
| obstacle head-on at 0.3 m/s | SUCCEEDED, min clearance 0.13-0.21 m |
| corridor closed by a wall of obstacles | inconsistent: 1 SUCCEEDED by a 37 m detour, 1 ABORTED after 34 s, 1 still running at 240 s; in the aborted run the rear corner touched a single map cell (5 cm) inside the blind range |
| goal inside a wall | SUCCEEDED 0.43-0.46 m from the requested goal (before fix 1, now ABORTED: see "Fixed issues") |
| cancel at 0.37 m/s | stopped in 0.52-0.69 s, 0.07-0.09 m |
| `/scan` lost at 0.37 m/s | stopped in 1.40-1.45 s, 0.40-0.42 m; the goal stays active, no abort |
| `/scan` lost for 5 s then back | robot resumes by itself 0.4 s after the scan comes back |
| controller_server killed at 0.38 m/s | translation stopped in 1.0-2.9 s, 0.11-0.26 m; the tree then runs a Spin recovery (0.8 rad/s) until the lifecycle manager brings the stack down (bond 4 s) |

Still to verify on the real Go1: localization on the map, avoidance while moving, footprint, stop
distances, Wi-Fi loss (cmd_processor 250 ms timeout), CPU load of MPPI on the laptop.

## Fixed issues

### 1. Goal inside a wall reported as reached (2026-12-04)

**Problem.** A goal on a wall cell (1.5, 6.72) of the links map ended SUCCEEDED with the robot
0.45-0.49 m away; a goal on an obstacle not in the map was never completed (robot circling it for
240 s, 25-33 m travelled, timeout).

**Root cause.** `nav2_navfn_planner` (Humble `navfn_planner.cpp`, `makePlan`) with `tolerance > 0`
replaces a goal whose cell is lethal or inscribed (cost >= 253, i.e. the 0.30 m wide footprint would
overlap the obstacle) with the nearest reachable cell inside a +-tolerance square, without failing.
`controller_server` checks arrival against the last pose of the path (`end_pose_ = path.poses.back()`),
so the goal checker (0.25 m) was satisfied around the substitute goal. The measured plan end was
0.25 m from the requested goal. Discarded: goal checker too loose (valid goals end 0.18-0.23 m away,
inside its 0.25 m); localization (amcl error 0.01-0.18 m adds to the final error but does not move
the goal).

**Fix.** `planner_server.GridBased.tolerance: 0.0` (was 0.25): the planner plans to the requested
goal or fails. Goals on free or inflated cells (cost < 253) are planned exactly as before.

**Verification** (3 runs each, labels `p1_before` / `p1_after` in the testbench, effective parameters
recorded with `ros2 param get` in every run):

| Case | Before (tolerance 0.25) | After (tolerance 0.0) |
|---|---|---|
| goal in a wall (1.5, 6.72) | SUCCEEDED x3, final 0.49 / 0.45 / 0.45 m | ABORTED x3 after 20.9 s, robot moved 0.32 m (recoveries), no contact |
| goal 0.125 m from a wall, inside the inscribed radius (0.0, 6.45) | SUCCEEDED x3, final 0.29 / 0.35 / 0.31 m | ABORTED x3 after 20.8-20.9 s, moved 0.31-0.32 m |
| valid goal near a wall, footprint clearance 0.11 m (0.2, 6.15) | SUCCEEDED x3, final 0.19 / 0.21 / 0.23 m | SUCCEEDED x3, final 0.21 / 0.18 / 0.20 m |
| goal on an obstacle not in the map (r 0.25 m) | no end x3 (timeout 240 s, 25-33 m travelled) | ABORTED x3 after 48-51 s, min clearance 0.15 / 0.21 / 0.21 m, no contact |
| regression free | | SUCCEEDED x3, final 0.14 / 0.10 / 0.10 m |
| regression static obstacle | | SUCCEEDED x3, min clearance 0.31 / 0.31 / 0.30 m |
| regression crossing obstacle | | SUCCEEDED x3, min clearance 0.33 / 0.31 / 0.33 m |
| regression head-on obstacle | | SUCCEEDED x3, min clearance 0.17 / 0.15 / 0.20 m |

**Residual limits.** Before aborting an impossible goal the default tree runs its recoveries (Spin,
Wait, BackUp 0.30 m), so the robot still moves about 0.3 m (see issue 3, recoveries). A goal on a
cell that a person or object occupies at that moment is now refused instead of replaced. The final
error of reached goals still includes the amcl error (0.04-0.24 m in these runs).

**Reproduce.** From `HELIOS_PROJECT/go1_navigation_testbench` (image `go1_navigation:latest`, this
repository's `config/` is mounted):
`./bench.sh <label> 3 goal_in_wall goal_inscribed goal_near_wall_valid goal_on_obstacle free static crossing headon`
then `python3 analyze.py results/<label>`.

## Accepted behaviors

### 2. Scan loss: the goal stays active and the robot resumes by itself (2026-12-04, accepted)

**Behavior.** When `/scan` stops, the robot stops (1.29-1.38 s, 0.35-0.39 m at 0.37 m/s), but the
NavigateToPose goal never ends; when the scan returns the robot continues the navigation without any
operator action.

**Root cause** (launch logs and Humble sources). Without scans amcl stops updating `map -> odom`;
FollowPath fails on the TF lookup and the default tree starts its recoveries. Then
`controller_server` waits for a current local costmap in an unbounded loop that does not check for
cancel (`while (!costmap_ros_->isCurrent())`, Humble `controller_server.cpp`) and the planner stops
returning too (after about 10 s). No action returns a result, so the 6 retries of the tree are never
used up. Jazzy bounds this wait with `costmap_update_timeout`; Humble and Iron do not have it.

**Decision.** Accepted as is (owner, 2026-12-04): no custom watchdog, no backport, no tree change.
Considered and rejected: A, a scan watchdog node cancelling the goal (custom code); B, backport of the
Jazzy `costmap_update_timeout` (patched Nav2); D, the official Humble tree without recoveries
`navigate_w_replanning_time.xml` (not tested, drops every recovery).

**Measurements** (testbench label `p2_before`, 3 runs each, goal 8.6 m along the corridor, scan lost
10 s after the goal):

| Case | Result |
|---|---|
| scan lost for 60 s | stopped after 1.29 / 1.36 / 1.38 s; goal still active after 60 s, no motion during the outage |
| scan lost for 5 s, then back | robot moving again 0.41-0.48 s after the scan returns; in run 1 on the old path (new path at +0.79 s) |
| scan lost for 30 s, then back | SUCCEEDED 3/3 (final 0.13 / 0.19 / 0.16 m, no contact); new path at +0.55 / +0.46 / +0.06 s, first command at +0.61 / +0.53 / +0.66 s; FollowPath fails twice in the first 0.6 s (TF, empty path) in every run, and in run 1 this started a Spin recovery (1.57 rad, +0.63 to +3.03 s) before driving on |
| cancel 3 s into the outage | CANCELED after 0.03-0.04 s, no motion when the scan returns |
| cancel 20 s into the outage | CANCELED after 0.50 / 0.57 / 0.63 s, no motion when the scan returns |

**Consequences for the operator.**
- After a scan or Wi-Fi outage of any length the robot resumes the goal without confirmation, and it
  may first run a recovery (Spin 1.57 rad) as soon as the data returns.
- During the outage the goal is shown as running; only the logs report the stale scan. To stop the
  mission, cancel the goal (RViz "Navigation 2" panel): the cancel is applied during the outage and
  the robot does not move when the data returns.
- On the real robot the most likely cause is a Wi-Fi drop, which also stops `/cmd_vel` and the
  odometry: the dog stops by itself 250 ms after the last command (cmd_processor).

**Reproduce.** From `HELIOS_PROJECT/go1_navigation_testbench`:
`./bench.sh <label> 3 scan_off_long scan_blip scan_blip30 scan_cancel scan_cancel_late`
then `python3 analyze.py results/<label>` and `python3 analyze_scan_events.py results/<label>`.

### 3. Controller crash: Spin recovery before the stack shuts down (2026-12-05, accepted)

**Behavior.** After `controller_server` dies while the robot moves, translation stops, then the robot
turns in place by about 90 degrees at 0.8 rad/s before the lifecycle manager shuts navigation down.

**Sequence** (launch logs, identical in the 3 runs): the next FollowPath goal is not acknowledged within
`default_server_timeout` and the BT node returns FAILURE; the local ClearCostmap service times out (the
costmap lived in the dead process); the default tree runs its Spin recovery (1.57 rad, about 2.4 s),
retries FollowPath (fails again) and starts Wait; about 4 s after the crash the lifecycle manager detects
the lost bond and deactivates the navigation nodes in reverse order, collision_monitor first (output
stops), then one node every 1.1 s; the goal ends ABORTED.

**Root cause.** Humble action results carry no error code (`nav2_msgs/action/FollowPath` result is
`std_msgs/Empty`; error codes exist only in later distributions), so the default tree cannot tell a
dead server from a blocked path and runs the same recoveries. During the Spin, behavior_server checks
collisions on the last `local_costmap/costmap_raw` published by the dead process (frozen); the only live
protection is collision_monitor on `/scan` (blind range 0.35 m). After a cancel no recovery runs (the
tree is halted; 6/6 cancel runs of issue 2).

**Decision.** Accepted as is (owner, 2026-12-05), to stay on the official default tree: later Nav2
distributions add error codes and trees that skip recoveries a controller error cannot fix, which this
keeps directly adoptable. Considered and rejected: E, `bond_timeout` 4.0 -> about 1.0 s (shorter, not
avoided, risk of false alarms under load); D, official tree without recoveries (any failure aborts at
once); F, copy of the default tree without Spin and BackUp (diverges from upstream, loses BackUp where
MPPI finds no valid trajectory).

**Measurements** (testbench label `p3_before`, `kill -9` of controller_server 10 s after the goal, robot at
0.36-0.39 m/s):

| Run | Translation stopped | Spin | Distance after the crash | Result |
|---|---|---|---|---|
| 1 | 0.81 s | +0.30 to +3.01 s, 1.74 rad | 0.18 m | ABORTED |
| 2 | 0.82 s | +0.23 to +3.02 s, 1.76 rad | 0.17 m | ABORTED |
| 3 | 1.00 s | +1.12 to +3.82 s, 1.75 rad | 0.27 m | ABORTED |

Across all testbench runs Spin / BackUp ran only after failures or impossible goals (blocked corridor,
goal in a wall / inscribed / on an obstacle, scan loss, controller crash), never in nominal navigation.

**Reproduce.** From `HELIOS_PROJECT/go1_navigation_testbench`: `./bench.sh <label> 3 kill_ctrl` then
`python3 analyze.py results/<label>`; the BT sequence is in each run's `launch.log`.

### 4. Blocked corridor and contact inside the LiDAR blind range (2026-12-05, accepted, open)

**Behavior.** With the corridor closed by a wall of obstacles the outcome is not repeatable
(SUCCEEDED after a 38-59 m detour, or ABORTED after 230-250 s), and in some runs the footprint
touches map cells at the same cluttered spot (-7.8, 0.55).

**Findings.**
- *Contact inside the blind range.* The LiDAR returns nothing within 0.35 m, so a mapped obstacle that
  enters that range is no longer marked by the scan and the local costmap (scan only) loses it.
  Reproduced deterministically (case `turn_near_speckle`: start with a 5 cm map cell 0.29 m from the
  LiDAR, footprint clearance 0.04 m, turn towards it): contact 3/3, 1.45 s each. A long wall inside
  the blind range does not cause contact (case `turn_near_wall`, 0/3): its farther part is seen and
  inflated.
- *Detours.* Every detour of the closed corridor passes through cells the map marks unknown (up to
  30-82 % of a run's samples) and through cluttered unmapped areas, where amcl was 0.30-0.53 m off at
  the contacts.

**Changes tested and not adopted.**
- Static layer in the local costmap (cycle 1): contact in `turn_near_speckle` 3/3 -> 0/3 (two batches),
  regression 42/42 unchanged; MPPI found no valid trajectory at the start of that case (recoveries,
  24-34 s instead of 13 s). The closed corridor still had contacts (2/3) where amcl was 0.34 m off.
  Not adopted (owner, 2026-12-05): it couples local control to map age and localization (mapped
  obstacles that moved, or a map shifted by a localization error, would appear near the robot) to
  prevent a contact that needs a mapped obstacle inside the blind range.
- `allow_unknown: false` for the planner (cycle 2): no measurable effect in the testbench, whose world
  treats unknown map cells as empty and transparent (the scan clears them); reverted because it cannot
  be verified there.

**Open.** The closed corridor stays open. The amcl errors quoted above come from the last
`/amcl_pose` message, which is stale between amcl updates; measured on the current TF estimate the
error in that cluttered area is 0.14-0.17 m median and up to 0.5 m (see issue 5). The local costmap
is in `odom` and uses only the scan, so these contacts do not depend on amcl.

**Measurements** (3 runs each; testbench labels `p4_before`, `p4_after` = static layer,
`p4_after2` = static layer + `allow_unknown: false`):

| Case | p4_before | p4_after | p4_after2 |
|---|---|---|---|
| closed corridor | SUCCEEDED, SUCCEEDED, ABORTED; contacts 0/3 | SUCCEEDED, ABORTED, ABORTED; contacts 2/3 (394, 922 samples) | SUCCEEDED, ABORTED, ABORTED; contacts 1/3 (96 samples) |
| `turn_near_speckle` | SUCCEEDED 3/3, contact 3/3 (29 samples each) | SUCCEEDED 3/3, contact 0/3 | SUCCEEDED 3/3, contact 0/3 |
| `turn_near_wall` | SUCCEEDED 3/3, contact 0/3 | SUCCEEDED 3/3, contact 0/3 | SUCCEEDED 3/3, contact 0/3 |

Trajectory plots: `results/blocked_p4_*.png` in the testbench (`plot_runs.py`).

**Reproduce.** From `HELIOS_PROJECT/go1_navigation_testbench`:
`./bench.sh <label> 3 blocked turn_near_speckle turn_near_wall` then `python3 analyze.py results/<label>`.


### 5. Localization accuracy (2026-12-05, accepted)

**Measurement fix.** Issues 1 and 4 compared the true pose with the last `/amcl_pose`; amcl
publishes it only after an update (every `update_min_d` 0.2 m / `update_min_a` 0.2 rad of motion,
Humble `amcl_node.cpp`), so those values were partly stale. The testbench now records the current
estimate, TF `map -> base_link`, at 20 Hz.

**Measurements** (testbench label `p5_before`, 3 runs each, perfect simulated odometry, 1 cm scan noise):

| Scenario | Median error | p95 | Max | Max yaw error |
|---|---|---|---|---|
| free corridor | 0.069 / 0.045 / 0.046 m | 0.18 / 0.21 / 0.20 m | 0.18 / 0.21 / 0.21 m (at the goal, mostly across the corridor) | 0.04 rad |
| static obstacle | 0.053 / 0.058 / 0.115 m | 0.19 / 0.19 / 0.17 m | 0.21 / 0.19 / 0.19 m | 0.05 rad |
| closed corridor (cluttered, partly unmapped area) | 0.143 / 0.143 / 0.166 m | 0.41 / 0.37 / 0.34 m | 0.51 / 0.50 / 0.49 m | 0.13-0.15 rad |

**Impact.** Obstacle avoidance does not depend on amcl (local costmap in `odom`, scan only). amcl sets
the final accuracy at the goal (0.12-0.16 m in these runs, inside the 0.25 m tolerance) and where the
global path lies; in cluttered or unmapped areas the path can be shifted by up to about 0.5 m.

**Decision.** Accepted as is (owner, 2026-12-05): amcl keeps the Humble defaults (`sigma_hit` 0.2,
`z_rand` 0.5, `alpha1-5` 0.2; `max_beams` 60 set in `nav2_params.yaml`). Tuning them in the
testbench would fit its idealized odometry, sensor and world (identical to the map) and could be worse
on the robot, where Kiss-ICP diverges on some trajectories. Recommended later: tune on real bags with
Vicon ground truth (the recordings mentioned in the `wss` README) and a map of the same environment.

**Reproduce.** From `HELIOS_PROJECT/go1_navigation_testbench`: `./bench.sh <label> 3 free static blocked`
then `python3 analyze.py results/<label>` (`loc_err_m`, `loc_yaw_err_rad`).
