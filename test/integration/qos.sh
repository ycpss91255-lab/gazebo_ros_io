#!/usr/bin/env bash
set -eo pipefail
includes=(/opt/ros/jazzy/include/*)
gcc -shared -fPIC "${includes[@]/#/-I}" /test/qos.c -o /tmp/qos.so -ldl
topics=(/clock /joint_states)
if [[ $1 == multi ]]; then
    topics=(/clock/clock /backup/clock /states/joint_states /base/joint_states)
fi
if [[ $1 != standalone ]]; then
    export GZ_IO_SESSION=qos GZ_IO_DIR=/tmp/io
    python3 -B - "$1" <<'PY'
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from gz_ros_io import plugin

root = Path(os.environ["GZ_IO_DIR"])
root.mkdir()
sensors = [
    SimpleNamespace(kind="clock", topic="/clock", message="Clock", name="clock"),
    SimpleNamespace(kind="joint_state", topic="/states", message="Model", name="states"),
    SimpleNamespace(kind="joint_command", topic="/arm", message="Double", name="arm", mode="effort"),
]
if sys.argv[1] == "multi":
    sensors.extend([
        SimpleNamespace(kind="clock", topic="/backup", message="Clock", name="backup"),
        SimpleNamespace(kind="joint_state", topic="/base", message="Model", name="base"),
    ])
plugin(None, "robot", dict(api_version=1, directory=root, env=os.environ, sensors=sensors,
    write_io_file=lambda name, data: (root / name).write_text(data),
    mark_ready=lambda: (root / "ready").write_text('{"api_version":1,"run_id":"io"}')))
PY
fi
LD_PRELOAD=/tmp/qos.so bash /bridge/start.sh >/tmp/log 2>&1 &
pid=$!
trap 'cat /tmp/log' EXIT
check_depths() {
    local topic
    for topic in "${topics[@]}"; do
        grep -Fxq "publisher $topic keep_last 1" /tmp/log || return 1
    done
    if [[ $1 == standalone ]]; then
        for topic in /{color,depth}/{image_raw,camera_info} /lidar/{scan,points} /imu/data; do
            grep -Fxq "publisher $topic reliable keep_last 10 volatile" /tmp/log || return 1
        done
        return 0
    fi
    grep -Fxq 'subscription /joint_command keep_last 10' /tmp/log
}
for _ in {1..150}; do
    kill -0 "$pid"
    if check_depths "$1"; then
        exit 0
    fi
    sleep 0.1
done
exit 1
