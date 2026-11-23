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

