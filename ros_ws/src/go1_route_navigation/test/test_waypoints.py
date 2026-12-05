"""route_waypoints: order, orientation and merge of the last node with the goal point."""

import math

from go1_route_navigation.waypoints import (
    quaternion_from_yaw, route_waypoints, yaw_from_quaternion)
import pytest


def test_nodes_face_the_next_waypoint_and_goal_keeps_its_yaw():
    waypoints = route_waypoints([(0.0, 0.0), (2.0, 0.0)], (2.0, 3.0), 1.0, 0.3)
    assert [(x, y) for x, y, _ in waypoints] == [(0.0, 0.0), (2.0, 0.0), (2.0, 3.0)]
    assert waypoints[0][2] == pytest.approx(0.0)
    assert waypoints[1][2] == pytest.approx(math.pi / 2)
    assert waypoints[2][2] == pytest.approx(1.0)


def test_last_node_close_to_the_goal_is_dropped():
    waypoints = route_waypoints([(0.0, 0.0), (2.0, 0.0)], (2.1, 0.1), 0.5, 0.3)
    assert [(x, y) for x, y, _ in waypoints] == [(0.0, 0.0), (2.1, 0.1)]
    assert waypoints[0][2] == pytest.approx(math.atan2(0.1, 2.1))


def test_single_node_route():
    assert route_waypoints([(1.0, 1.0)], (1.0, 1.1), 0.2, 0.3) == [(1.0, 1.1, 0.2)]
    assert len(route_waypoints([(1.0, 1.0)], (3.0, 1.0), 0.2, 0.3)) == 2


@pytest.mark.parametrize('yaw', [-3.0, -1.0, 0.0, 0.5, 3.0])
def test_quaternion_round_trip(yaw):
    assert yaw_from_quaternion(*quaternion_from_yaw(yaw)) == pytest.approx(yaw)
