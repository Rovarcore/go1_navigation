#!/usr/bin/env bash
#Run the container for debugging: interactive shell by default, or the given command
#(e.g. ./run.sh ros2 launch go1_navigation_bringup go1_navigation_launch.py).
#config, maps and graphs are mounted read-only, ros_ws/src is mounted to rebuild the launch package.
set -euo pipefail

SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"
IMAGE_NAME="go1_navigation"
TAG="latest"
HOME_DIR=/home/admin

if [ "$#" -eq 0 ]; then
    set -- bash
fi

# Rviz needs the host X server: allow only the local user (same uid as the container user)
x11_args=()
if [ -n "${DISPLAY:-}" ]; then
    if command -v xhost >/dev/null 2>&1; then
        xhost "+SI:localuser:$(id -un)" >/dev/null
    fi
    x11_args=(-e DISPLAY -v /tmp/.X11-unix:/tmp/.X11-unix:rw)
fi

echo "Starting $IMAGE_NAME:$TAG"

docker run --rm -it \
    --name go1_navigation_debug \
    --network host \
    -e ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-7}" \
    -e ROS_LOCALHOST_ONLY="${ROS_LOCALHOST_ONLY:-0}" \
    ${GO1_NAV_IFACE:+-e GO1_NAV_IFACE="${GO1_NAV_IFACE}"} \
    "${x11_args[@]}" \
    -v "${SCRIPT_DIR}/config:${HOME_DIR}/config:ro" \
    -v "${SCRIPT_DIR}/maps:${HOME_DIR}/maps:ro" \
    -v "${SCRIPT_DIR}/graphs:${HOME_DIR}/graphs:ro" \
    -v "${SCRIPT_DIR}/ros_ws/src:${HOME_DIR}/ros_ws/src" \
    "$IMAGE_NAME:$TAG" \
    "$@"
