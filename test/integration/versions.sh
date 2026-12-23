#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
image="localhost/gazebo-ros-io:versions-$(cat /proc/sys/kernel/random/uuid)"
label=owner=gazebo_ros_io-4
if (( $# )); then
    image=$1
else
    docker build --label "$label" --load -t "$image" ../../sidecar
    trap 'docker image rm "$image"' EXIT
    status=0
    output=$(docker run --rm --pull never --label "$label" --entrypoint timeout \
        -e GZ_IO_DIR=/io -e GZ_IO_SESSION=test -e GZ_IO_TIMEOUT=0.05 \
        "$image" 5 bash /bridge/start.sh 2>&1) || status=$?
    if [[ $status != 1 || $output != *"No complete matching GZ_IO run"* ]]; then
        echo "Expected sidecar readiness timeout, got status $status and output $output" >&2
        exit 1
    fi
fi
run=(docker run --rm --pull never --label "$label" --entrypoint bash)
if [[ -v GZ_IMAGE ]]; then
    source ./run.sh
    require_sim_image "$label"
    sim=$("${run[@]}" "$GZ_IMAGE" -ec '
        find /usr/lib -type f -name "libgz-*.so.*" -printf "%f\n"')
else
    echo "Checking OSRF Noble packages and the sidecar. Full CI integration awaits a published sim digest."
    sim=$("${run[@]}" "$image" -ec '
        cd /tmp
        curl -fsSL https://packages.osrfoundation.org/gazebo.gpg -o /usr/share/keyrings/gazebo.gpg
        echo "deb [signed-by=/usr/share/keyrings/gazebo.gpg] https://packages.osrfoundation.org/gazebo/ubuntu-stable noble main" >/tmp/gz.list
        apt=(-o Dir::Etc::sourcelist=/tmp/gz.list -o Dir::Etc::sourceparts=-)
        apt-get "${apt[@]}" update >&2
        apt-get "${apt[@]}" download libgz-transport13 libgz-msgs10 >&2
        for package in *.deb; do dpkg-deb -x "$package" /tmp/osrf; done
        find /tmp/osrf/usr/lib -type f -name "libgz-*.so.*" -printf "%f\n"')
fi
sidecar=$("${run[@]}" "$image" -ec 'find /opt/ros/jazzy/opt -type f -name "libgz-*.so.*" -printf "%f\n"')
python3 versions.py "$sim" "$sidecar"
