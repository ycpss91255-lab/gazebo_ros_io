#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${GZ_IMAGE:?Set GZ_IMAGE to a local sim name@sha256:... reference}"
: "${GZ_SOURCE:?Set GZ_SOURCE to the matching readable absolute archive directory}"
GZ_IO_SESSION="io4-$(cat /proc/sys/kernel/random/uuid)"
export GZ_IO_SESSION
export LAYER_IMAGE="localhost/$GZ_IO_SESSION:layer" BRIDGE_IMAGE="localhost/$GZ_IO_SESSION:bridge"
source ./run.sh
source ./renderer.sh
require_sim_image owner=gazebo_ros_io-4
compose=(docker compose -f layer.compose.yaml -p "$GZ_IO_SESSION")
if [[ $IT_RENDERER == d3d12 ]]; then compose+=(-f layer.d3d12.compose.yaml); fi
cleanup() {
    local status=$?
    set +e
    if ((status)); then "${compose[@]}" logs --tail 20; fi
    "${compose[@]}" down -v || status=1
    for image in "$BRIDGE_IMAGE" "$LAYER_IMAGE"; do
        if docker image inspect "$image" >/dev/null 2>&1; then
            docker image rm "$image" || status=1
        fi
    done
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
SIM_IMAGE="$GZ_IMAGE" bash ../../layer/build.sh "$LAYER_IMAGE"
docker build --label owner=gazebo_ros_io-4 --load -t "$BRIDGE_IMAGE" ../../sidecar
GZ_IMAGE="$LAYER_IMAGE" bash versions.sh "$BRIDGE_IMAGE"
if [[ ${1:-} == --relay ]]; then
    python3 -B gz_relay.py --local --layer "$LAYER_IMAGE" --sidecar "$BRIDGE_IMAGE" --injector "$GZ_IMAGE"
fi
libraries() {
    "${compose[@]}" exec -T "$1" find "$2" -type f -name 'libgz-*.so.*' -printf '%f\n'
}
run_scene() {
    local sim sidecar
    GZ_IO_SESSION="io4-$(cat /proc/sys/kernel/random/uuid)"
    export TEST_SENSOR_ARGS="$1"
    "${compose[@]}" run --rm --no-deps --user 0 --entrypoint chown sim 1000:1000 /io
    "${compose[@]}" up -d --pull never --no-build sim bridge
    sim=$(libraries sim /usr/lib)
    sidecar=$(libraries bridge /opt/ros/jazzy/opt)
    python3 versions.py "$sim" "$sidecar"
    timeout 140 "${compose[@]}" up --pull never --no-build --no-recreate --exit-code-from probe
    check_sim_renderer "$("${compose[@]}" ps -aq sim)"
    "${compose[@]}" down -v
}
reject_collision() {
    local log status=0
    log=$(timeout 15 docker run --rm --network none --ipc=none --label owner=gazebo_ros_io-4 \
        -e "GZ_ROS_ARGS=--ros-args $1" "$BRIDGE_IMAGE" 2>&1) || status=$?
    echo "$log"
    [[ $status == 1 && $log == *"$2"* && $log == *"$3"* ]]
}
reject_collision "-r imu/data:=/tf" imu /tf
reject_collision "-p topics.depth:=/color/image_raw" depth color
reject_collision "-r /cmd_vel:=/clock" /cmd_vel /clock
run_scene ""
run_scene "--ros-args -r __ns:=/bot"
run_scene "--ros-args -r __name:=x -r __ns:=/bot -p 'topics.color:=/cam/raw' -r /cam/raw:=/feed -r imu/data:=gyro"
run_scene "--ros-args -r __node:=x -r /cmd_vel:=/robot1/cmd_vel -r /joint_command:=/robot1/joint_command \
-r /clock:=/sim/clock -r /joint_states:=/r1/joint_states -r /tf:=/r1/tf -r /tf_static:=/r1/tf_static \
-p topics.lidar.scan:=/s -p topics.lidar.points:=/p"
