#!/usr/bin/env bash
# Builds the go1_navigation:latest image. Needs passwd.txt (copy passwd.txt.example and edit it).
# Extra arguments are passed to 'docker build' (e.g. --no-cache).
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

IMAGE="${GO1_NAV_IMAGE:-go1_navigation:latest}"

if [ ! -f passwd.txt ]; then
    echo "passwd.txt not found: cp passwd.txt.example passwd.txt and set the passwords" >&2
    exit 1
fi

DOCKER_BUILDKIT=1 docker build \
    --secret id=passwd,src=passwd.txt \
    --build-arg USER_UID="$(id -u)" \
    --build-arg USER_GID="$(id -g)" \
    --tag "${IMAGE}" \
    "$@" \
    .
