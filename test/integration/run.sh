#!/usr/bin/env bash
set -euo pipefail
require_sim_image() {
    : "${GZ_IMAGE:?Set GZ_IMAGE to a local ROS-free OSRF Harmonic simulator image}"
    docker run --rm --pull never --label "$1" --network none --entrypoint bash "$GZ_IMAGE" -ec '
        if [[ -d /opt/ros ]] || ! dpkg-query -W -f="\${Status}" gz-harmonic 2>/dev/null | grep -Fxq "install ok installed"; then
            echo "GZ_IMAGE must be a ROS-free OSRF Harmonic simulator image with gz-harmonic installed." >&2
            exit 1
        fi'
}

if [[ ${BASH_SOURCE[0]} != "$0" ]]; then return; fi

cd "$(dirname "$0")"
source ./renderer.sh
files=(-f bridge.compose.yaml)
if [[ $IT_RENDERER == d3d12 ]]; then files+=(-f d3d12.compose.yaml); fi
require_sim_image owner=gazebo_ros_io-2
export COMPOSE_PROJECT_NAME
COMPOSE_PROJECT_NAME="gz-io-$(cat /proc/sys/kernel/random/uuid)"
export BRIDGE_IMAGE="gazebo_ros_io-2:$COMPOSE_PROJECT_NAME"
export TEST_DOMAIN=0
compose() {
    docker compose "${files[@]}" "$@"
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
docker build --label owner=gazebo_ros_io-2 --load -t "$BRIDGE_IMAGE" ../../sidecar
defaults=$(docker run --rm --label owner=gazebo_ros_io-2 --network none --ipc=none "$BRIDGE_IMAGE" env)
setup_defaults=$(docker run --rm --label owner=gazebo_ros_io-2 --network none --ipc=none --entrypoint /ros_entrypoint.sh "$BRIDGE_IMAGE" env)
for expected in ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=$TEST_DOMAIN GZ_PARTITION=gazebo_ros_io GZ_IP=127.0.0.1 FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml; do
    grep -Fx "$expected" <<< "$defaults"
    grep -Fx "$expected" <<< "$setup_defaults" || { echo "ROS setup missing $expected" >&2; exit 1; }
done
check_shell() {
    docker run --rm --label owner=gazebo_ros_io-2 --network none --entrypoint bash "$@" "$BRIDGE_IMAGE" -c '. /opt/ros/jazzy/setup.bash; echo continued'
}
check_shell --ipc=none -e ROS_DOMAIN_ID=5
check_shell -e ROS_DOMAIN_ID=81 -e ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
for setting in GZ_PARTITION=test GZ_IP=127.0.0.1; do
    if check_shell --ipc=none -e "$setting"; then
        echo "Accepted partial identity $setting" >&2
        exit 1
    fi
done
if check_shell; then
    echo "LOCALHOST accepted shared memory" >&2
    exit 1
fi
docker run --rm --label owner=gazebo_ros_io-2 --network none \
    -e ROS_DOMAIN_ID=81 -e ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET \
    -e GZ_PARTITION=gazebo_ros_io -e GZ_IP=127.0.0.1 "$BRIDGE_IMAGE" python3 -c '
import glob
import os
import rclpy
rclpy.init()
node = rclpy.create_node("transport")
segments = glob.glob("/dev/shm/fastrtps_*")
assert os.path.isdir("/dev/shm") and not segments, segments
'
bash isolation.sh
status=0
compose up --pull never --exit-code-from probe --timeout 5 || status=$?
sim=$(compose ps -aq sim)
check_sim_renderer "$sim"
for service in bridge mujoco-publisher probe; do
    compose logs --no-color --no-log-prefix "$service" 2>&1 | python3 shm_log.py "$service"
done
exit "$status"
