#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
prefix=gzws-gazebo_ros_io-32-$(cut -c1-12 /proc/sys/kernel/random/uuid)
labels=(--label ws=gazebo_ws --label owner=gazebo_ros_io-32)
network=$(docker network create --internal "${labels[@]}" "$prefix")
cleanup() {
    local status=$?
    set +e
    for id in "${containers[@]}"; do
        if ((status)); then docker logs --tail 20 "$id"; fi
        docker rm -f "$id" || status=1
    done
    docker network rm "$network" || status=1
    exit "$status"
}
containers=()
trap cleanup EXIT
trap 'exit 130' INT TERM
run=(docker run --init --ipc=none --pull never "${labels[@]}" -v "$PWD:/fixture:ro"
     -e ROS_DOMAIN_ID=81 -e GZ_PARTITION="$prefix" -e GZ_IP=127.0.0.1)
for mode in LOCALHOST SUBNET; do
    name="$prefix-$mode"
    identity=(-e ROS_AUTOMATIC_DISCOVERY_RANGE="$mode")
    bridge=$("${run[@]}" -d --network "$network" --name "$name" "${identity[@]}" \
        -e GZ_JOINT_MAP=/fixture/joints.json "$BRIDGE_IMAGE")
    containers+=("$bridge")
    peer=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$bridge")
    outside=$("${run[@]}" -d --network "$network" --name "$name-outside" \
        -e ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET "$BRIDGE_IMAGE" python3 -u /fixture/isolation.py "$mode" outside "${peer:?}")
    containers+=("$outside")
    "${run[@]}" --rm --network "container:$bridge" --name "$name-local" "${identity[@]}" \
        "$BRIDGE_IMAGE" python3 -u /fixture/isolation.py "$mode" local "$name-outside"
    result=$(docker wait "$outside")
    docker logs "$outside"
    test "$result" = 0
done
