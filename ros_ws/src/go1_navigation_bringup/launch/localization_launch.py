"""Localization on a known map: nav2_map_server + nav2_amcl (map -> odom)."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import EnvironmentVariable, LaunchConfiguration
from launch_ros.actions import Node, SetParameter

LIFECYCLE_NODES = ['map_server', 'amcl']


def generate_launch_description():
    params_file = LaunchConfiguration('params_file')
    map_yaml = LaunchConfiguration('map')
    use_sim_time = LaunchConfiguration('use_sim_time')
    autostart = LaunchConfiguration('autostart')
    use_respawn = LaunchConfiguration('use_respawn')
    log_level = LaunchConfiguration('log_level')

    common = {
        'output': 'screen',
        'respawn': use_respawn,
        'respawn_delay': 2.0,
        'arguments': ['--ros-args', '--log-level', log_level],
    }

    return LaunchDescription([

        # ------------------------------- Launch arguments -------------------------------

        DeclareLaunchArgument(
            'params_file', default_value=EnvironmentVariable('GO1_NAV_PARAMS', default_value=''),
            description='Nav2 parameters file'),
        DeclareLaunchArgument(
            'map', default_value=EnvironmentVariable('GO1_NAV_MAP', default_value=''),
            description='Map yaml file (nav2_map_server format)'),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('autostart', default_value='true'),
        DeclareLaunchArgument('use_respawn', default_value='false'),
        DeclareLaunchArgument('log_level', default_value='info'),
        DeclareLaunchArgument(
            'use_localization', default_value='true',
            description='Start map_server and amcl'),

        SetParameter('use_sim_time', use_sim_time),

        # ------------------------------------ Nodes ------------------------------------

        Node(
            package='nav2_map_server', executable='map_server', name='map_server',
            parameters=[params_file, {'yaml_filename': map_yaml}],
            condition=IfCondition(LaunchConfiguration('use_localization')),
            **common),
        Node(
            package='nav2_amcl', executable='amcl', name='amcl',
            parameters=[params_file],
            condition=IfCondition(LaunchConfiguration('use_localization')),
            **common),
        Node(
            package='nav2_lifecycle_manager', executable='lifecycle_manager',
            name='lifecycle_manager_localization',
            output='screen',
            arguments=['--ros-args', '--log-level', log_level],
            parameters=[params_file, {'autostart': autostart, 'node_names': LIFECYCLE_NODES}],
            condition=IfCondition(LaunchConfiguration('use_localization'))),
    ])
