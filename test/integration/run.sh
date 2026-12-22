#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${GZ_IMAGE:?Set GZ_IMAGE to a locally available simulator image}"
docker image inspect "$GZ_IMAGE" >/dev/null
export COMPOSE_PROJECT_NAME
COMPOSE_PROJECT_NAME="gz-io-$(cat /proc/sys/kernel/random/uuid)"
export BRIDGE_IMAGE="gazebo_ros_io-2:$COMPOSE_PROJECT_NAME"
export TEST_DOMAIN=$((1 + RANDOM % 100))
compose() {
    docker compose -f bridge.compose.yaml "$@"
}
cleanup() {
    local status=$?
    set +e
    if ((status)); then compose logs --tail 60; fi
    compose down --timeout 5 || status=1
    if [[ $(docker image inspect --format '{{.Config.Labels.owner}}' "$BRIDGE_IMAGE" 2>/dev/null) == gazebo_ros_io-2 ]]; then
        docker image rm "$BRIDGE_IMAGE" || status=1
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
docker build --label owner=gazebo_ros_io-2 -t "$BRIDGE_IMAGE" ../../sidecar
defaults=$(docker run --rm --label owner=gazebo_ros_io-2 --network none "$BRIDGE_IMAGE" env)
setup_defaults=$(docker run --rm --label owner=gazebo_ros_io-2 --network none --entrypoint /ros_entrypoint.sh "$BRIDGE_IMAGE" env)
for expected in ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=73 GZ_PARTITION=gazebo_ros_io GZ_IP=127.0.0.1 FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml; do
    grep -Fx "$expected" <<< "$defaults"
    grep -Fx "$expected" <<< "$setup_defaults" || { echo "ROS setup missing $expected" >&2; exit 1; }
done
compose up --pull never --exit-code-from probe --timeout 5
