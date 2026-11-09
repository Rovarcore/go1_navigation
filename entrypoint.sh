#!/bin/bash
# Container entrypoint: selects the DDS network interface, sources ROS 2 and the workspace,
# then runs the given command (default: the go1_navigation launch, see the Dockerfile CMD).
set -e

if [ "${ROS_LOCALHOST_ONLY:-0}" = "1" ]; then
    # Local tests on loopback: no multicast, so Cyclone DDS discovers participants by unicast
    # port index; the default limit (9 participants) is lower than the number of Nav2 nodes.
    export CYCLONEDDS_URI="<CycloneDDS><Domain><Discovery><ParticipantIndex>auto</ParticipantIndex><MaxAutoParticipantIndex>100</MaxAutoParticipantIndex></Discovery></Domain></CycloneDDS>"
elif [ -z "${GO1_NAV_IFACE:-}" ]; then
    # Interface of the default route (the Wi-Fi that reaches the dog through zenoh_client).
    GO1_NAV_IFACE="$(ip -o route show default 2>/dev/null \
        | awk '{for (i = 1; i < NF; i++) if ($i == "dev") { print $(i + 1); exit }}')"
    if [ -z "${GO1_NAV_IFACE}" ]; then
        echo "go1_navigation: no default route, set GO1_NAV_IFACE=<interface>" >&2
        exit 1
    fi
fi
export GO1_NAV_IFACE
[ -n "${GO1_NAV_IFACE:-}" ] && echo "go1_navigation: DDS interface ${GO1_NAV_IFACE}"

# setup.bash files reference unset variables: do not run them under 'set -u'.
# shellcheck disable=SC1090,SC1091
source "/opt/ros/${ROS_DISTRO}/setup.bash"
# shellcheck disable=SC1091
source "${HOME}/ros_ws/install/setup.bash"

exec "$@"
