#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
image="localhost/gazebo-ros-io:versions-$(cat /proc/sys/kernel/random/uuid)"
label=owner=gazebo_ros_io-4
source ./run.sh
require_sim_image "$label"
if (( $# )); then
    image=$1
else
    docker build --label "$label" --load -t "$image" ../../sidecar
    trap 'docker image rm "$image"' EXIT
    for mode in standalone plugin multi; do
        docker run --rm --pull never --label "$label" --network none --ipc=none \
            -v "$PWD:/test:ro" -v "$PWD/../../layer:/layer:ro" -w /layer "$image" bash /test/qos.sh "$mode"
    done
    status=0
    output=$(docker run --rm --pull never --label "$label" --entrypoint timeout \
        -e GZ_IO_DIR=/io -e GZ_IO_SESSION=test -e GZ_IO_TIMEOUT=0.05 \
        "$image" 5 bash /bridge/start.sh 2>&1) || status=$?
    if [[ $status != 1 || $output != "ros_io error: No complete matching GZ_IO run"* ]]; then
        echo "Expected sidecar readiness timeout, got status $status and output $output" >&2
        exit 1
    fi
fi
run=(docker run --rm --pull never --label "$label" --entrypoint bash)
sim=$("${run[@]}" "$GZ_IMAGE" -ec '
    find /usr/lib -type f -name "libgz-*.so.*" -printf "%f\n"')
sidecar=$("${run[@]}" "$image" -ec 'find /opt/ros/jazzy/opt -type f -name "libgz-*.so.*" -printf "%f\n"')
python3 versions.py "$sim" "$sidecar"
