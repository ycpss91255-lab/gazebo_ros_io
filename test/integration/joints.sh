#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source ./run.sh
label=owner=gazebo_ros_io-3
require_sim_image "$label"
id="joint-$(cat /proc/sys/kernel/random/uuid)"
image="gazebo_ros_io-3:$id"
cleanup() {
    local status=$?
    set +e
    for name in "$id-invalid" "$id-probe" "$id-bridge" "$id"; do
        if docker container inspect "$name" >/dev/null 2>&1; then
            if ((status)); then docker logs --tail 25 "$name"; fi
            docker container rm -f "$name" || status=1
        fi
    done
    if docker image inspect "$image" >/dev/null 2>&1; then
        docker image rm "$image" || status=1
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
docker build --label "$label" --load -t "$image" ../../sidecar
run=(docker run --pull never --label "$label" --init)
if timeout 15 "${run[@]}" --name "$id-invalid" --network none --ipc=none \
    -e GZ_JOINT_MAP=/bridge/bridge.yaml "$image"; then
    exit 1
fi
docker logs "$id-invalid" 2>&1 | grep -E '^ros_io error: .*at line 1 column'
"${run[@]}" -d --name "$id" --network bridge -v "$PWD/joints.sdf:/fixtures/world.sdf:ro" \
    -e ROS_DOMAIN_ID=0 -e ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST \
    -e GZ_PARTITION=gazebo_ros_io -e GZ_IP=127.0.0.1 -e GZ_WORLD=/fixtures/world.sdf \
    -e GZ_RUN=1 "$GZ_IMAGE" gz-up headless
run+=(--network "container:$id" --ipc=none -e ROS_DOMAIN_ID=0)
"${run[@]}" -d --name "$id-bridge" -v "$PWD/joints.json:/map.json:ro" \
    -v "$PWD/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml \
    -e GZ_JOINT_MAP=/map.json "$image"
"${run[@]}" --name "$id-probe" -v "$PWD/joints.py:/probe.py:ro" "$image" python3 -u /probe.py
docker logs "$id-bridge" 2>&1 | grep -F 'Rejected /joint_command: missing Position for arm'
docker logs "$id-bridge" 2>&1 | grep -F 'Warning: ignoring position=-3 for wheel'
if docker logs "$id-bridge" 2>&1 | grep -F 'Warning: ignoring' | grep -vF 'position=-3 for wheel'; then
    exit 1
fi
BRIDGE_IMAGE="$image" bash joint_remap.sh
