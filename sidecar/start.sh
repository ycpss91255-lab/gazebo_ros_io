#!/usr/bin/env bash
set -eo pipefail

. "$(dirname "$0")/defaults.sh"
profile=$FASTRTPS_DEFAULT_PROFILES_FILE
[[ -f $profile && -r $profile ]] || bridge_invalid FASTRTPS_DEFAULT_PROFILES_FILE
digest=$(sha256sum < "$profile") || bridge_invalid FASTRTPS_DEFAULT_PROFILES_FILE
[[ ${digest%% *} == 9c3a3dafbc00d59785bfce74e117b0c60f3715237561ba6f2e7bceb64aaee525 ]] || bridge_invalid FASTRTPS_DEFAULT_PROFILES_FILE

if (( $# )); then
    exec /ros_entrypoint.sh "$@"
fi

config=${GZ_BRIDGE_CONFIG-/bridge/bridge.yaml}
[[ -f $config && -r $config && -s $config ]] || bridge_invalid GZ_BRIDGE_CONFIG
/ros_entrypoint.sh python3 "$(dirname "$0")/validate.py" "$config" || bridge_invalid GZ_BRIDGE_CONFIG
exec /ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=$config"
