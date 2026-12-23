#!/bin/sh
if [ "$ROS_AUTOMATIC_DISCOVERY_RANGE" = LOCALHOST ] && [ -d /dev/shm ]; then
    echo 'LOCALHOST requires --ipc=none to disable Fast DDS shared memory' >&2
    exit 1
fi
