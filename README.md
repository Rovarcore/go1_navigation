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

- Stops when the goal is cancelled, when it cannot be reached, when /scan stops arriving or when the link with the laptop is lost.

- Optionally (second launch file, see Route) follows a route on a graph: a point clicked in Rviz is reached through the graph nodes, one node at a time as a Nav2 goal.

It uses **only upstream Navigation 2 Humble** components (apt ros-humble-* 1.1.20): no custom plugins or behavior trees. go1_navigation_bringup holds launch files only; go1_route_navigation adds one small node (route_goal) that passes the route of the upstream route server to the upstream waypoint follower.

The container workspace contains:

- The ros2 humble go1_navigation_bringup package (launch files only)

- The ros2 humble go1_route_navigation package (route launch file and the route_goal node)

- A passwd.txt for configuring your users passwords (create it from passwd.txt.example, line 1 root, line 2 admin)

- A build.sh script for building your container

- A run.sh script for running the container for debugging, it mounts config, maps and ros_ws/src

- An entrypoint.sh to let you tune the container's boot, it picks the network interface for Cyclone DDS and starts the main launch file

- An xml config file for Eclipse Cyclone DDS rmw, on the same interface used by zenoh_client

- The dockerfile needed for the build and a docker-compose.yaml file to spin the container using compose plugin

- A config folder with every configuration in use (nav2_params.yaml, go1_navigation.rviz), mounted into the container as /home/admin/config: edit and relaunch, without rebuilding

- A maps folder with the test map (maps/links, from go1_teach_repeat)

- A graphs folder with the route graphs (graphs/links/graph.geojson, placeholder nodes), mounted into the container as /home/admin/graphs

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
├── config/        nav2_params.yaml, go1_navigation.rviz, go1_route.rviz
├── maps/links/    map.yaml, map.pgm
├── graphs/links/  graph.geojson
└── ros_ws/src/
    ├── go1_navigation_bringup/
    │   ├── launch/    go1_navigation_launch.py, localization_launch.py, navigation_launch.py
    │   └── test/      test_launch_descriptions.py
    └── go1_route_navigation/
        ├── launch/    go1_route_launch.py
        ├── go1_route_navigation/  route_goal.py, waypoints.py
        └── test/      test_launch_description.py, test_waypoints.py, test_flake8.py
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

localization_launch.py and navigation_launch.py can be started alone with the same parameters.

go1_route_launch.py (package go1_route_navigation) starts everything above plus the route (see Route). It takes the same parameters and:

- graph:='<geojson file>' -> route graph, by default /home/admin/graphs/links/graph.geojson (GO1_NAV_GRAPH).

- rviz_config:='<rviz file>' -> by default /home/admin/config/go1_route.rviz (GO1_NAV_ROUTE_RVIZ). GO1_NAV_IFACE (environment) forces the network interface of Cyclone DDS, by default the interface of the default route.

---


## § Configuration files 

nav2_params.yaml holds every node of the stack, each value that differs from the Humble defaults is commented in the file. The main choices:

parameter | value | why
----------|-------|----
footprint | x -0.35..0.25, y -0.15..0.15 m | Go1 body from go1_description (trunk 0.376 m, front sensors at +0.28 m, feet at +-0.147 m) around base_link, that is the LiDAR origin 0.05 m ahead of the trunk centre, plus leg swing
controller | MPPI, motion_model Omni | cmd_processor forwards linear.y to the Go1
velocities | vx 0.4 / -0.2, vy 0.2, wz 0.8 | conservative indoor values
local costmap | 5x5 m rolling, scan only, expected_update_rate 0.5 s | /scan older than 0.5 s stops the controller
obstacle layer | min_obstacle_height -1.0, inf_is_valid False | scan points lie on the LiDAR plane (z about 0 in odom); a ray without a hit is not proof of free space
planner | NavFn, tolerance 0.0 | plans to the requested goal or fails, a goal inside a wall or on an obstacle is refused
velocity smoother | OPEN_LOOP, velocity_timeout 0.5 s | Kiss-ICP odometry has no twist
collision monitor | slowdown (footprint +0.30 m), approach 1.2 s, stop (footprint +0.05 m) | stop polygon mostly inside the 0.35 m blind range, approach is the main protection
amcl | OmniMotionModel, laser range 0.35-8 m, Humble defaults for the sensor model | Helios 16P range of the LiDAR configuration in use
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


## § Components (Nav2 Humble, humble branch v1.1.20)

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
nav2_route, nav2_waypoint_follower | route on a graph and waypoint following (go1_route_launch.py only)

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

---


## § Usage 

- Start zenoh_client on the laptop and the helios16p container on the dog, then docker compose up (or run.sh).

- In Rviz set the initial pose with 2D Pose Estimate, the AMCL particles converge on the map.

- Set the goal with Nav2 Goal (or 2D Goal Pose, topic /goal_pose), the Navigation 2 panel shows the state of the navigation.

- Cancel from the Navigation 2 panel to stop the dog.

---


## § Route 

Second main launch file, for routes on a graph. go1_navigation_launch.py stays the one for simple demos (click a goal, the dog goes there).

```bash
./run.sh ros2 launch go1_route_navigation go1_route_launch.py
```

What it adds, all upstream Nav2 Humble except route_goal:

node | role
-----|-----
route_server (nav2_route) | loads the graph, publishes it on /route_graph (Rviz "Route Graph"), computes the route from the node nearest the dog to the node nearest the requested point; its dense path is remapped to /route_plan (Rviz "Route Plan")
waypoint_follower (nav2_waypoint_follower) | sends the waypoints one at a time as NavigateToPose goals to bt_navigator, the next one when the current one succeeds; stop_on_failure: the route stops at the first waypoint that fails
lifecycle_manager_route | brings up the two servers above; if one goes down, navigation stays up
route_goal (go1_route_navigation) | /route_goal -> compute_route -> route nodes + the clicked point -> follow_waypoints

Usage:

- Set the initial pose (2D Pose Estimate), as for the simple demo.

- Click the point P with **2D Goal Pose** (topic /route_goal in go1_route.rviz): the dog walks to the graph node nearest to it, follows the route nodes up to the node nearest P, then goes to P with the orientation of the arrow. Each node is a normal Nav2 goal (NavFn replanning, MPPI avoidance, recoveries) facing the next waypoint. A last node closer than 0.3 m to P is skipped (route_goal merge_distance).

- A new click replaces the route in progress. A point without a route on the graph is refused (route_goal log), the route in progress goes on.

- **Nav2 Goal** still sends a goal straight to bt_navigator: do not use it during a route, it replaces the current waypoint goal and the route stops.

- Stop the route, navigation stays up: in a container shell opened through the entrypoint (`docker exec -it go1_navigation_container /entrypoint.sh bash`, or a run.sh shell) run `route_cancel`, alias of `ros2 service call /follow_waypoints/_action/cancel_goal action_msgs/srv/CancelGoal "{}"` (standard cancel service of the action; Humble has no `ros2 action cancel`). The Cancel button of the Navigation 2 panel cancels only the goals sent by the panel itself.

Graph file (nav2_route GeoJSON format, coordinates in meters in the map frame): nodes are Point features with a unique `id`, edges are LineString / MultiLineString features with a unique `id`, `startid` and `endid`. Edges are directed: a chain walkable both ways has two edges per pair of nodes. graphs/links/graph.geojson is a **placeholder** chain of 6 nodes (ids 1-6, edges 101-110) put in free space of maps/links: replace the coordinates with the real route (e.g. read them with Rviz "Publish Point" on /clicked_point).

Known limits:

- The dog stops at each node (every node is a full NavigateToPose goal, goal checker 0.25 m / 0.25 rad).

- On a single chain there is no alternative route: when a node cannot be reached the route stops. Rerouting around closed edges (DynamicEdgesScorer) needs a graph with branches.

- nav2_route is a recent addition to Humble (1.1.20), Humble ships no route behavior trees, Rviz tools or simple commander functions for it.

---


## § Behaviour 

# Stop conditions*

event | behaviour
------|----------
Goal cancelled (Rviz panel) | controller_server publishes zero, the smoother decelerates, the dog stops in about 0.5-0.7 s
Goal unreachable (inside a wall, on an obstacle, no path) | the default tree runs its recoveries (Spin, Wait, BackUp 0.30 m), then aborts and the dog stops
/scan older than 0.5 s | local costmap not current: controller_server stops publishing, velocity_smoother decelerates to zero; the goal stays active and the dog resumes by itself when the scan returns (see Known limits)
Nav2 node down | bond lost after 4 s: navigation nodes deactivated in reverse order, collision_monitor first (no more output)
Laptop, container or Wi-Fi lost | no command reaches the dog, cmd_processor zeroes the velocity 250 ms after the last /cmd_vel
Obstacle on the commanded trajectory | MPPI goes around it if it is in the local costmap, collision_monitor slows down / scales the command to keep 1.2 s before contact

# Known limits*

- Dynamic obstacles: avoidance is reactive only. Costmaps are updated by each scan (marking and raytrace clearing), no Humble component estimates or predicts the motion of obstacles. Slow moving obstacles are handled like static ones refreshed at 10 Hz, fast ones are not guaranteed.

- Blind zones: nothing closer than 0.35 m to the LiDAR (driver min_distance), nothing below the LiDAR plane (pointcloud_to_laserscan min_height 0.0 in rslidar). The local costmap uses only the scan, so an obstacle that gets inside the blind range is no longer seen; most of the stop polygon lies in that range, the approach polygon (predictive) is the main protection.

- Lost /scan: the dog stops, but the goal stays active and the navigation resumes by itself when the scan returns, possibly after a recovery (Spin). In Humble controller_server waits for a current costmap without a time limit (costmap_update_timeout exists only from Jazzy). To end the mission during an outage cancel the goal, the dog does not move when the data return.

- Controller crash: Humble actions have no error codes, so the default tree runs its recoveries (a Spin of 1.57 rad) before the lifecycle manager brings the stack down after 4 s.

- collision_monitor (Humble) ignores a source older than source_timeout or never received: it does not stop by itself on missing data (the stop comes from the costmap / smoother chain). It also processes only when a command arrives.

- Clocks: data freshness uses header stamps (collision_monitor source_timeout, TF lookups). The dog uses the LiDAR clock (use_lidar_clock: true). Laptop and dog clocks are assumed synchronized, with unsynchronized clocks the stack is not reliable.

- Odometry without twist: Kiss-ICP publishes pose only, so the smoother runs open loop and MPPI starts every rollout from zero velocity.

- Localization: AMCL uses the Humble defaults for the sensor model; in cluttered or unmapped areas its error grows and the global path can be shifted, the local avoidance does not depend on it (local costmap in odom).

- Unknown map cells: the planner may route through cells the map marks unknown (allow_unknown), they are treated as free until the scan sees something there.

---


## § Tests 

colcon test runs flake8, xmllint and a pytest that loads every launch file (go1_route_navigation: flake8, the launch file and the waypoint construction):

```bash
./run.sh bash -c "cd ~/ros_ws && colcon build && colcon test && colcon test-result --verbose"
```

The stack was checked in simulation (stop on cancel, on lost /scan, on unreachable goals, avoidance of static and moving obstacles, collision monitor slowdown); it still has to be validated on the real Go1.

---


## § Next steps 

- Tests on the real Go1: localization on the map, avoidance while moving, footprint, stop distances, Wi-Fi loss, CPU load of MPPI on the laptop.

- AMCL tuning on real bags with Vicon ground truth.

- Unsynchronized clocks between dog and laptop (header stamps used by the collision monitor and the TF lookups).

- Move to a later Nav2 distribution when possible: costmap_update_timeout and the action error codes remove the limits on lost /scan and controller crash.

---


## § Infos on the project 

This project is currently a cooperational project led by Links Foundation and ITS Meccatronica e Aerospazio Piemonte (MAP).
