"""
Navigation: upstream Nav2 Humble servers wired for the Go1.

Velocity chain (the Humble nav2_bringup does not remap behavior_server and does not start
collision_monitor, so recoveries would bypass smoothing and collision checks):

    controller_server, behavior_server -> cmd_vel_nav -> velocity_smoother
    -> cmd_vel_smoothed -> collision_monitor -> cmd_vel (zenoh_client -> dog)
"""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import EnvironmentVariable, LaunchConfiguration
from launch_ros.actions import Node, SetParameter

LIFECYCLE_NODES = [
    'controller_server',
    'planner_server',
    'behavior_server',
    'bt_navigator',
    'velocity_smoother',
    'collision_monitor',
]


def generate_launch_description():
    params_file = LaunchConfiguration('params_file')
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

    def server(package, executable, remappings=()):
        return Node(
            package=package, executable=executable, name=executable,
            parameters=[params_file], remappings=list(remappings), **common)

    return LaunchDescription([

        # ------------------------------- Launch arguments -------------------------------

        DeclareLaunchArgument(
            'params_file', default_value=EnvironmentVariable('GO1_NAV_PARAMS', default_value=''),
            description='Nav2 parameters file'),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument('autostart', default_value='true'),
        DeclareLaunchArgument('use_respawn', default_value='false'),
        DeclareLaunchArgument('log_level', default_value='info'),

        SetParameter('use_sim_time', use_sim_time),

        # --------------- Nodes (cmd_vel chain, see the module docstring) ---------------

        server('nav2_controller', 'controller_server', [('cmd_vel', 'cmd_vel_nav')]),
        server('nav2_planner', 'planner_server'),
        server('nav2_behaviors', 'behavior_server', [('cmd_vel', 'cmd_vel_nav')]),
        server('nav2_bt_navigator', 'bt_navigator'),
        server('nav2_velocity_smoother', 'velocity_smoother',
               [('cmd_vel', 'cmd_vel_nav'), ('cmd_vel_smoothed', 'cmd_vel_smoothed')]),
        server('nav2_collision_monitor', 'collision_monitor'),
        Node(
            package='nav2_lifecycle_manager', executable='lifecycle_manager',
            name='lifecycle_manager_navigation',
            output='screen',
            arguments=['--ros-args', '--log-level', log_level],
            parameters=[params_file, {'autostart': autostart, 'node_names': LIFECYCLE_NODES}]),
    ])
