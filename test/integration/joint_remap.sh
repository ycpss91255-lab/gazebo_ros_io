#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
prefix=gzws-gazebo_ros_io-38-$(cut -c1-12 /proc/sys/kernel/random/uuid)
run=(docker run --init --pull never --label ws=gazebo_ws --label owner=gazebo_ros_io-38
     -v "$PWD:/fixture:ro" -e ROS_DOMAIN_ID=215 -e ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
     -e GZ_IP=127.0.0.1)
containers=()
cleanup() {
    local status=$?
    set +e
    for id in "${containers[@]}"; do
        if ((status)); then docker logs --tail 15 "$id"; fi
        docker rm -f "$id" || status=1
    done
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
network=bridge
for robot in r1 r2; do
    partition="$prefix-$robot"
    sim=$("${run[@]}" -d --name "$partition" --network "$network" -e GZ_PARTITION="$partition" \
        -e GZ_WORLD=/fixture/joints.sdf -e GZ_RUN=1 "$GZ_IMAGE" gz-up headless)
    network="container:$prefix-r1"
    containers=("$sim" "${containers[@]}")
    args="--ros-args -r __ns:=/$robot"
    for topic in clock joint_states joint_command cmd_vel tf tf_static; do
        args+=" -r /$topic:=/$robot/$topic"
    done
    bridge=$("${run[@]}" -d --name "$partition-bridge" --network "$network" --ipc=none \
        -e GZ_PARTITION="$partition" -e GZ_ROS_ARGS="$args" -e GZ_JOINT_MAP=/fixture/joints.json \
        -e GZ_BRIDGE_CONFIG=/fixture/joints.yaml "$BRIDGE_IMAGE")
    containers=("$bridge" "${containers[@]}")
done
"${run[@]}" --rm --name "$prefix-probe" --network "$network" --ipc=none \
    -e GZ_PARTITION="$prefix" "$BRIDGE_IMAGE" python3 -u /fixture/joint_remap.py
