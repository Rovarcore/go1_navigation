"""Every launch file builds a LaunchDescription and declares the expected arguments."""

import importlib.util
import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
import pytest

LAUNCH_DIR = os.environ.get(
    'LAUNCH_DIR', os.path.join(os.path.dirname(__file__), '..', 'launch'))

EXPECTED_ARGS = {
    'localization_launch.py': {'params_file', 'map', 'use_localization'},
    'navigation_launch.py': {'params_file', 'use_respawn'},
    'go1_navigation_launch.py': {'params_file', 'map', 'rviz_config', 'use_rviz'},
}


def load(file_name):
    spec = importlib.util.spec_from_file_location(
        file_name[:-3], os.path.join(LAUNCH_DIR, file_name))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('file_name', sorted(EXPECTED_ARGS))
def test_launch_description(file_name):
    description = load(file_name).generate_launch_description()
    assert isinstance(description, LaunchDescription)
    declared = {
        entity.name for entity in description.entities
        if isinstance(entity, DeclareLaunchArgument)}
    assert EXPECTED_ARGS[file_name] <= declared


def test_lifecycle_lists_match_params():
    """The lifecycle managers handle every server started by the launch files."""
    assert load('localization_launch.py').LIFECYCLE_NODES == ['map_server', 'amcl']
    assert set(load('navigation_launch.py').LIFECYCLE_NODES) == {
        'controller_server', 'planner_server', 'behavior_server', 'bt_navigator',
        'velocity_smoother', 'collision_monitor'}
