"""The route launch file builds a LaunchDescription and declares the expected arguments."""

import importlib.util
import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument

LAUNCH_FILE = os.path.join(os.path.dirname(__file__), '..', 'launch', 'go1_route_launch.py')


def load():
    spec = importlib.util.spec_from_file_location('go1_route_launch', LAUNCH_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_launch_description():
    description = load().generate_launch_description()
    assert isinstance(description, LaunchDescription)
    declared = {
        entity.name for entity in description.entities
        if isinstance(entity, DeclareLaunchArgument)}
    assert {'graph', 'params_file', 'map', 'rviz_config', 'use_rviz'} <= declared


def test_lifecycle_list():
    assert load().LIFECYCLE_NODES == ['route_server', 'waypoint_follower']
