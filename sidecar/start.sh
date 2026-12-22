#!/usr/bin/env bash
set -eo pipefail

invalid() {
    printf 'Missing or invalid %s\n' "$1" >&2
    exit 1
}

. "$(dirname "$0")/defaults.sh"
[[ -z $ROS_STATIC_PEERS ]] || invalid ROS_STATIC_PEERS
[[ -z $GZ_RELAY ]] || invalid GZ_RELAY

[[ $ROS_DOMAIN_ID =~ ^[1-9][0-9]{0,2}$ ]] && (( ROS_DOMAIN_ID <= 232 )) || invalid ROS_DOMAIN_ID
[[ $ROS_AUTOMATIC_DISCOVERY_RANGE == LOCALHOST || $ROS_AUTOMATIC_DISCOVERY_RANGE == SUBNET ]] || invalid ROS_AUTOMATIC_DISCOVERY_RANGE
[[ $GZ_IP == 127.0.0.1 ]] || invalid GZ_IP
[[ -n $GZ_PARTITION && $GZ_PARTITION != default && $GZ_PARTITION != / &&
   $GZ_PARTITION != *[[:space:]~@]* && $GZ_PARTITION != *//* &&
   $GZ_PARTITION != *:=* && ${#GZ_PARTITION} -le 65535 ]] || invalid GZ_PARTITION

profile=$FASTRTPS_DEFAULT_PROFILES_FILE
[[ -f $profile && -r $profile ]] || invalid FASTRTPS_DEFAULT_PROFILES_FILE
digest=$(sha256sum < "$profile") || invalid FASTRTPS_DEFAULT_PROFILES_FILE
[[ ${digest%% *} == 9c3a3dafbc00d59785bfce74e117b0c60f3715237561ba6f2e7bceb64aaee525 ]] || invalid FASTRTPS_DEFAULT_PROFILES_FILE

if (( $# )); then
    exec /ros_entrypoint.sh "$@"
fi

config=${GZ_BRIDGE_CONFIG-/bridge/bridge.yaml}
[[ -f $config && -r $config && -s $config ]] || invalid GZ_BRIDGE_CONFIG
python3 "$(dirname "$0")/validate.py" "$config" || invalid GZ_BRIDGE_CONFIG
exec /ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=$config"
