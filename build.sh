#!/usr/bin/env bash
#Build an image based on the secrets file passwd.txt, if you want to change users password, please, edit passwd.txt
#(create it from passwd.txt.example). Extra arguments are passed to docker build (e.g. --no-cache).
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"

IMAGE_NAME="go1_navigation"
TAG="latest"

if [ ! -f passwd.txt ]; then
    echo "passwd.txt not found: cp passwd.txt.example passwd.txt and set the passwords" >&2
    exit 1
fi

echo "Build of $IMAGE_NAME:$TAG"

DOCKER_BUILDKIT=1 docker build \
    --secret id=passwd,src=passwd.txt \
    --build-arg USER_UID="$(id -u)" \
    --build-arg USER_GID="$(id -g)" \
    --tag "$IMAGE_NAME:$TAG" \
    "$@" \
    .

echo "Build completed, now it is possible to execute run.sh or docker compose up"
