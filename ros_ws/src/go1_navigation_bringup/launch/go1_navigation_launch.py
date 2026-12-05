"""
go1_navigation: localization + navigation + Rviz (goal from "Nav2 Goal" / "2D Goal Pose").

Default files come from the container environment (GO1_NAV_PARAMS, GO1_NAV_MAP, GO1_NAV_RVIZ).
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import EnvironmentVariable, LaunchConfiguration
from launch_ros.actions import Node

FORWARDED_ARGS = ['params_file', 'use_sim_time', 'autostart', 'use_respawn', 'log_level']


def generate_launch_description():
    launch_dir = os.path.join(get_package_share_directory('go1_navigation_bringup'), 'launch')

    def include(file_name, extra_args=()):
        args = {name: LaunchConfiguration(name) for name in [*FORWARDED_ARGS, *extra_args]}
        return IncludeLaunchDescription(
            PythonLaunchDescriptionSource(os.path.join(launch_dir, file_name)),
            launch_arguments=args.items())

    return LaunchDescription([

        # ------------------------------- Launch arguments -------------------------------

        DeclareLaunchArgument(
            'params_file', default_value=EnvironmentVariable('GO1_NAV_PARAMS', default_value=''),
            description='Nav2 parameters file'),
        DeclareLaunchArgument(
            'map', default_value=EnvironmentVariable('GO1_NAV_MAP', default_value=''),
            description='Map yaml file (nav2_map_server format)'),
        DeclareLaunchArgument(
            'rviz_config', default_value=EnvironmentVariable('GO1_NAV_RVIZ', default_value=''),
            description='Rviz configuration file'),
        DeclareLaunchArgument('use_rviz', default_value='true'),
        DeclareLaunchArgument('use_localization', default_value='true'),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('autostart', default_value='true'),
        DeclareLaunchArgument(
            'use_respawn', default_value='false',
            description='Respawn crashed Nav2 nodes (the lifecycle manager reconnects them)'),
        DeclareLaunchArgument('log_level', default_value='info'),

        # ---------------------- Localization, navigation and Rviz ----------------------

        include('localization_launch.py', ['map', 'use_localization']),
        include('navigation_launch.py'),

        Node(
            package='rviz2', executable='rviz2', name='rviz2',
            arguments=['-d', LaunchConfiguration('rviz_config')],
            parameters=[{'use_sim_time': LaunchConfiguration('use_sim_time')}],
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_rviz'))),
    ])
