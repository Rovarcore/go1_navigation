"""
route_goal: a point clicked in Rviz -> route on the graph -> waypoints, one goal at a time.

    /route_goal (PoseStamped, Rviz "Route Goal" tool)
      -> compute_route (nav2_route route_server): from the graph node nearest the robot to the
         node nearest the point
      -> follow_waypoints (nav2_waypoint_follower): every node, then the point itself, each one
         sent as a NavigateToPose goal to bt_navigator (NavFn replanning + MPPI, as for a goal
         set with "Nav2 Goal")

A new point replaces the route in progress (the waypoint follower preempts its goal). A point
that has no route on the graph is refused and the route in progress, if any, goes on.
Stop the route: ros2 service call /follow_waypoints/_action/cancel_goal
action_msgs/srv/CancelGoal "{}" (alias route_cancel in the container).
"""

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped
from go1_route_navigation.waypoints import (
    quaternion_from_yaw, route_waypoints, yaw_from_quaternion)
from nav2_msgs.action import ComputeRoute, FollowWaypoints
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node


class RouteGoal(Node):

    def __init__(self):
        super().__init__('route_goal')
        # Same order of magnitude as the goal checker xy_goal_tolerance (0.25 m).
        self.merge_distance = self.declare_parameter('merge_distance', 0.3).value

        self.route_client = ActionClient(self, ComputeRoute, 'compute_route')
        self.follow_client = ActionClient(self, FollowWaypoints, 'follow_waypoints')
        self.create_subscription(PoseStamped, 'route_goal', self.on_goal, 1)

        self.request = 0          # id of the latest clicked point: older answers are ignored
        self.route = 0            # id of the latest route sent to the waypoint follower
        self.current_waypoint = None
        self.waypoint_count = 0
        self.get_logger().info('Waiting for a point on /route_goal (Rviz "Route Goal" tool)')

    # ------------------------------------ route ------------------------------------

    def on_goal(self, goal):
        self.request += 1
        request = self.request
        if not self.route_client.server_is_ready():
            self.get_logger().error('route_server is not active: point ignored')
            return

        route_goal = ComputeRoute.Goal()
        route_goal.goal = goal
        route_goal.use_poses = True     # nearest nodes to the robot (TF) and to the point
        route_goal.use_start = False
        self.get_logger().info(
            f'Point ({goal.pose.position.x:.2f}, {goal.pose.position.y:.2f}): computing route')
        future = self.route_client.send_goal_async(route_goal)
        future.add_done_callback(lambda f: self.on_route_accepted(f, goal, request))

    def on_route_accepted(self, future, goal, request):
        handle = future.result()
        if not handle.accepted:
            self.get_logger().error('compute_route refused the request')
            return
        handle.get_result_async().add_done_callback(
            lambda f: self.on_route(f, goal, request))

    def on_route(self, future, goal, request):
        if request != self.request:
            return                       # a newer point arrived meanwhile
        answer = future.result()
        if answer.status != GoalStatus.STATUS_SUCCEEDED:
            self.get_logger().error(
                'No route on the graph to this point (route_server log has the reason)')
            return

        nodes = answer.result.route.nodes
        q = goal.pose.orientation
        waypoints = route_waypoints(
            [(n.position.x, n.position.y) for n in nodes],
            (goal.pose.position.x, goal.pose.position.y),
            yaw_from_quaternion(q.x, q.y, q.z, q.w),
            self.merge_distance)
        self.get_logger().info(
            f'Route: nodes {[n.nodeid for n in nodes]} + point, {len(waypoints)} waypoints')
        self.follow(waypoints, goal.header.frame_id or 'map')

    # ---------------------------------- waypoints ----------------------------------

    def follow(self, waypoints, frame_id):
        if not self.follow_client.server_is_ready():
            self.get_logger().error('waypoint_follower is not active: route not started')
            return
        follow_goal = FollowWaypoints.Goal()
        for x, y, yaw in waypoints:
            pose = PoseStamped()
            pose.header.frame_id = frame_id
            pose.header.stamp = self.get_clock().now().to_msg()
            pose.pose.position.x = x
            pose.pose.position.y = y
            o = pose.pose.orientation
            o.x, o.y, o.z, o.w = quaternion_from_yaw(yaw)
            follow_goal.poses.append(pose)

        self.route += 1
        route = self.route
        self.current_waypoint = None
        self.waypoint_count = len(waypoints)
        future = self.follow_client.send_goal_async(follow_goal, self.on_feedback)
        future.add_done_callback(lambda f: self.on_follow_accepted(f, route))

    def on_feedback(self, feedback):
        index = feedback.feedback.current_waypoint
        if index != self.current_waypoint:
            self.current_waypoint = index
            self.get_logger().info(f'Waypoint {index + 1}/{self.waypoint_count}')

    def on_follow_accepted(self, future, route):
        handle = future.result()
        if not handle.accepted:
            self.get_logger().error('waypoint_follower refused the route')
            return
        handle.get_result_async().add_done_callback(lambda f: self.on_follow_result(f, route))

    def on_follow_result(self, future, route):
        if route != self.route:
            # The waypoint follower ends a preempted goal as aborted: not a failure.
            self.get_logger().info('Route replaced by a new point')
            return
        answer = future.result()
        missed = list(answer.result.missed_waypoints)
        if answer.status == GoalStatus.STATUS_SUCCEEDED and not missed:
            self.get_logger().info('Route completed')
        elif answer.status == GoalStatus.STATUS_CANCELED:
            self.get_logger().info('Route cancelled or replaced')
        else:
            # stop_on_failure: true -> the route stops at the first waypoint that fails.
            where = f'waypoint {missed[0] + 1}' if missed else 'unknown waypoint'
            self.get_logger().warn(f'Route stopped: {where} not reached')


def main(args=None):
    rclpy.init(args=args)
    node = RouteGoal()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
