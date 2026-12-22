#!/usr/bin/env bash
set -eo pipefail

invalid() {
    printf 'Missing or invalid %s\n' "$1" >&2
    exit 1
}

if [[ ! -v ROS_DOMAIN_ID && ! -v ROS_AUTOMATIC_DISCOVERY_RANGE && ! -v GZ_PARTITION && ! -v GZ_IP ]]; then
    export ROS_DOMAIN_ID=73 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
    export GZ_PARTITION=gazebo_ros_io GZ_IP=127.0.0.1
fi

[[ $ROS_DOMAIN_ID =~ ^[1-9][0-9]{0,2}$ ]] && (( ROS_DOMAIN_ID <= 232 )) || invalid ROS_DOMAIN_ID
[[ $ROS_AUTOMATIC_DISCOVERY_RANGE == LOCALHOST || $ROS_AUTOMATIC_DISCOVERY_RANGE == SUBNET ]] || invalid ROS_AUTOMATIC_DISCOVERY_RANGE
[[ $GZ_IP == 127.0.0.1 ]] || invalid GZ_IP
[[ -n $GZ_PARTITION && $GZ_PARTITION != default && $GZ_PARTITION != / &&
   $GZ_PARTITION != *[[:space:]~@]* && $GZ_PARTITION != *//* &&
   $GZ_PARTITION != *:=* && ${#GZ_PARTITION} -le 65535 ]] || invalid GZ_PARTITION

if (( $# )); then
    exec /ros_entrypoint.sh "$@"
fi

config=${GZ_BRIDGE_CONFIG-/bridge/bridge.yaml}
[[ -f $config && -r $config && -s $config ]] || invalid GZ_BRIDGE_CONFIG
exec /ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=$config"
