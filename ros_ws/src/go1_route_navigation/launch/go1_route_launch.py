"""
go1_navigation with a route graph: everything go1_navigation_launch.py starts, plus

    route_server (nav2_route)                  route on the graph file, /route_graph, /route_plan
    waypoint_follower (nav2_waypoint_follower)  one NavigateToPose goal per waypoint
    lifecycle_manager_route                     the two servers above
    route_goal                                  /route_goal (Rviz "Route Goal") -> waypoints

go1_navigation_launch.py and its nodes are included unchanged. The route servers have their own
lifecycle manager: if one of them goes down, navigation stays up.

Default files come from the container environment (GO1_NAV_GRAPH, GO1_NAV_ROUTE_RVIZ).
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import EnvironmentVariable, LaunchConfiguration
from launch_ros.actions import Node, SetParameter

LIFECYCLE_NODES = ['route_server', 'waypoint_follower']

FORWARDED_ARGS = [
    'params_file', 'map', 'use_rviz', 'use_localization', 'use_sim_time', 'autostart',
    'use_respawn', 'log_level']


def generate_launch_description():
    bringup_launch = os.path.join(
        get_package_share_directory('go1_navigation_bringup'), 'launch',
        'go1_navigation_launch.py')

    params_file = LaunchConfiguration('params_file')
    log_level = LaunchConfiguration('log_level')

    common = {
        'output': 'screen',
        'respawn': LaunchConfiguration('use_respawn'),
        'respawn_delay': 2.0,
        'arguments': ['--ros-args', '--log-level', log_level],
    }

    navigation_args = {name: LaunchConfiguration(name) for name in FORWARDED_ARGS}
    navigation_args['rviz_config'] = LaunchConfiguration('rviz_config')

    return LaunchDescription([

        # ------------------------------- Launch arguments -------------------------------

        DeclareLaunchArgument(
            'graph', default_value=EnvironmentVariable('GO1_NAV_GRAPH', default_value=''),
            description='Route graph file (nav2_route GeoJSON format, map frame)'),
        DeclareLaunchArgument(
            'params_file', default_value=EnvironmentVariable('GO1_NAV_PARAMS', default_value=''),
            description='Nav2 parameters file'),
        DeclareLaunchArgument(
            'map', default_value=EnvironmentVariable('GO1_NAV_MAP', default_value=''),
            description='Map yaml file (nav2_map_server format)'),
        DeclareLaunchArgument(
            'rviz_config',
            default_value=EnvironmentVariable('GO1_NAV_ROUTE_RVIZ', default_value=''),
            description='Rviz configuration file (with the route displays and tool)'),
        DeclareLaunchArgument('use_rviz', default_value='true'),
        DeclareLaunchArgument('use_localization', default_value='true'),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('autostart', default_value='true'),
        DeclareLaunchArgument('use_respawn', default_value='false'),
        DeclareLaunchArgument('log_level', default_value='info'),

        # ------------------- Localization, navigation and Rviz (unchanged) -------------------

        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(bringup_launch),
            launch_arguments=navigation_args.items()),

        # ------------------------------------ Route ------------------------------------

        SetParameter('use_sim_time', LaunchConfiguration('use_sim_time')),

        # graph_filepath comes from the launch argument 'graph': do not set it in the params
        # file (a node section of that file has priority over the launch parameters).
        # route_server publishes its dense path on 'plan', the planner_server topic: remapped.
        Node(
            package='nav2_route', executable='route_server', name='route_server',
            parameters=[params_file, {'graph_filepath': LaunchConfiguration('graph')}],
            remappings=[('plan', 'route_plan')],
            **common),
        Node(
            package='nav2_waypoint_follower', executable='waypoint_follower',
            name='waypoint_follower', parameters=[params_file], **common),
        Node(
            package='nav2_lifecycle_manager', executable='lifecycle_manager',
            name='lifecycle_manager_route',
            output='screen',
            arguments=['--ros-args', '--log-level', log_level],
            parameters=[params_file, {
                'autostart': LaunchConfiguration('autostart'),
                'node_names': LIFECYCLE_NODES}]),
        Node(
            package='go1_route_navigation', executable='route_goal', name='route_goal',
            parameters=[params_file], output='screen',
            arguments=['--ros-args', '--log-level', log_level]),
    ])
