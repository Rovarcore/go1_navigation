# syntax=docker/dockerfile:1
#
# go1_navigation: Nav2 (ROS 2 Humble) for the Unitree Go1 + Helios 16P, laptop side.
# Only upstream Humble binaries are installed; the workspace holds launch files only.
#
# Build with ./build.sh (passes passwd.txt as a BuildKit secret, never stored in a layer).

ARG ROS_DISTRO=humble
FROM ros:${ROS_DISTRO}-ros-base-jammy

ARG ROS_DISTRO
ARG USERNAME=admin
ARG USER_UID=1000
ARG USER_GID=1000

ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# Upstream Humble packages (packages.ros.org): Nav2 metapackage (includes nav2_collision_monitor,
# nav2_velocity_smoother, nav2_mppi_controller, nav2_rviz_plugins), RViz2, Cyclone DDS.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        "ros-${ROS_DISTRO}-navigation2" \
        "ros-${ROS_DISTRO}-rviz2" \
        "ros-${ROS_DISTRO}-rmw-cyclonedds-cpp" \
        iproute2 \
        sudo \
    && rm -rf /var/lib/apt/lists/*

