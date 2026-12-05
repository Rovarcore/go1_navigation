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
# nav2_velocity_smoother, nav2_mppi_controller, nav2_rviz_plugins), Rviz, Cyclone DDS.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        "ros-${ROS_DISTRO}-navigation2" \
        "ros-${ROS_DISTRO}-rviz2" \
        "ros-${ROS_DISTRO}-rmw-cyclonedds-cpp" \
        iproute2 \
        sudo \
    && rm -rf /var/lib/apt/lists/*

# Non-root user, same uid/gid as the host user (X11 access, files written in mounted folders).
RUN groupadd --gid "${USER_GID}" "${USERNAME}" \
    && useradd --uid "${USER_UID}" --gid "${USER_GID}" --create-home --shell /bin/bash "${USERNAME}" \
    && usermod -aG sudo "${USERNAME}"

# passwd.txt: line 1 root password, line 2 user password; text after '#' is ignored.
RUN --mount=type=secret,id=passwd,required=true \
    read_pw() { sed -n "${1}p" /run/secrets/passwd | sed 's/#.*//' | tr -d '[:space:]'; } \
    && root_pw="$(read_pw 1)" && user_pw="$(read_pw 2)" \
    && if [ -z "${root_pw}" ] || [ -z "${user_pw}" ]; then \
         echo "passwd.txt must hold the root password on line 1 and the user password on line 2" >&2; exit 1; \
       fi \
    && echo "root:${root_pw}" | chpasswd \
    && echo "${USERNAME}:${user_pw}" | chpasswd

ARG HOME_DIR=/home/${USERNAME}
WORKDIR ${HOME_DIR}/ros_ws

# Workspace dependencies through rosdep (package.xml is the single source of truth).
COPY --chown=${USER_UID}:${USER_GID} ros_ws/src ./src
RUN apt-get update \
    && rosdep update --rosdistro "${ROS_DISTRO}" \
    && rosdep install --from-paths src --ignore-src --rosdistro "${ROS_DISTRO}" -y \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /root/.ros/rosdep \
    && chown "${USER_UID}:${USER_GID}" "${HOME_DIR}/ros_ws"

USER ${USERNAME}
RUN source "/opt/ros/${ROS_DISTRO}/setup.bash" \
    && colcon build --event-handlers console_cohesion+ \
    && rm -rf build log

# Runtime configuration: also mounted read-only by run.sh / docker-compose.yaml, so it can be
# edited without rebuilding the image.
COPY --chown=${USER_UID}:${USER_GID} config ${HOME_DIR}/config
COPY --chown=${USER_UID}:${USER_GID} maps ${HOME_DIR}/maps
COPY --chown=${USER_UID}:${USER_GID} graphs ${HOME_DIR}/graphs
COPY --chown=${USER_UID}:${USER_GID} cyclonedds_config.xml ${HOME_DIR}/cyclonedds_config.xml
COPY --chmod=755 entrypoint.sh /entrypoint.sh

# Shell shortcut (interactive shells started through the entrypoint, see README "Route"):
# route_cancel stops the route in progress through the standard cancel service of the
# follow_waypoints action (Humble has no 'ros2 action cancel').
RUN echo "alias route_cancel='ros2 service call /follow_waypoints/_action/cancel_goal action_msgs/srv/CancelGoal \"{}\"'" \
        >> "${HOME_DIR}/.bashrc"

ENV ROS_DISTRO=${ROS_DISTRO} \
    ROS_DOMAIN_ID=7 \
    ROS_LOCALHOST_ONLY=0 \
    RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
    CYCLONEDDS_URI=file://${HOME_DIR}/cyclonedds_config.xml \
    GO1_NAV_PARAMS=${HOME_DIR}/config/nav2_params.yaml \
    GO1_NAV_MAP=${HOME_DIR}/maps/links/map.yaml \
    GO1_NAV_RVIZ=${HOME_DIR}/config/go1_navigation.rviz \
    GO1_NAV_GRAPH=${HOME_DIR}/graphs/links/graph.geojson \
    GO1_NAV_ROUTE_RVIZ=${HOME_DIR}/config/go1_route.rviz \
    QT_X11_NO_MITSHM=1

WORKDIR ${HOME_DIR}
ENTRYPOINT ["/entrypoint.sh"]
CMD ["ros2", "launch", "go1_navigation_bringup", "go1_navigation_launch.py"]
