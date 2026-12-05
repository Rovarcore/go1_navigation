"""Waypoints from a route: pure functions, no ROS imports (tested without a ROS graph)."""

import math


def route_waypoints(nodes, goal, goal_yaw, merge_distance):
    """
    Return the (x, y, yaw) waypoints that lead along the route nodes to the goal point.

    nodes: [(x, y), ...] route nodes in order, from the node nearest the robot to the node
        nearest the goal (as returned by the route server).
    goal: (x, y) point requested by the operator, reached last with goal_yaw.
    merge_distance: a last node closer than this to the goal is dropped, so the robot does not
        stop twice at almost the same place.

    Every node faces the next waypoint, so the robot does not turn on the spot at each node.
    """
    points = [tuple(p) for p in nodes]
    if points and math.dist(points[-1], goal) < merge_distance:
        points.pop()
    points.append(tuple(goal))

    waypoints = []
    for (x, y), (nx, ny) in zip(points, points[1:]):
        waypoints.append((x, y, math.atan2(ny - y, nx - x)))
    waypoints.append((goal[0], goal[1], goal_yaw))
    return waypoints


def yaw_from_quaternion(x, y, z, w):
    return math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))


def quaternion_from_yaw(yaw):
    """(x, y, z, w) of a rotation of yaw around Z."""
    return 0.0, 0.0, math.sin(yaw / 2.0), math.cos(yaw / 2.0)
