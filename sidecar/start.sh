#!/usr/bin/env bash
set -eo pipefail

if [[ -v GZ_IO_DIR && $# == 0 ]]; then
    exec python3 /bridge/ready.py
fi
. "$(dirname "$0")/defaults.sh"
profile=$FASTRTPS_DEFAULT_PROFILES_FILE
[[ -f $profile && -r $profile ]] || bridge_invalid FASTRTPS_DEFAULT_PROFILES_FILE
digest=$(sha256sum < "$profile") || bridge_invalid FASTRTPS_DEFAULT_PROFILES_FILE
if [[ $ROS_AUTOMATIC_DISCOVERY_RANGE == LOCALHOST ]]; then
    expected=92b65fc36d3615498f8c8a230871f66efc402fe3bb786535c6bcc591ad6acfda
else
    expected=9c3a3dafbc00d59785bfce74e117b0c60f3715237561ba6f2e7bceb64aaee525
fi
[[ ${digest%% *} == "$expected" ]] || bridge_invalid FASTRTPS_DEFAULT_PROFILES_FILE

if (( $# )); then
    exec /ros_entrypoint.sh "$@"
fi

config=${GZ_BRIDGE_CONFIG-/bridge/bridge.yaml}
[[ -f $config && -r $config && -s $config ]] || bridge_invalid GZ_BRIDGE_CONFIG
tf_qos=(-p qos_overrides./tf_static.publisher.durability:=transient_local)
if [[ -v GZ_JOINT_MAP ]]; then
    [[ -f $GZ_JOINT_MAP && -r $GZ_JOINT_MAP ]] || bridge_invalid GZ_JOINT_MAP
    work=$(mktemp -d)
    cp -- "$GZ_JOINT_MAP" "$work/map.json"
    export GZ_JOINT_MAP="$work/map.json"
    /ros_entrypoint.sh joint-command --bridge > "$work/commands.json"
    /ros_entrypoint.sh python3 /bridge/validate.py "$config" "$work/commands.json" > "$work/merged.yaml"
    /ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=$work/merged.yaml" "${tf_qos[@]}" &
    bridge=$!
    /ros_entrypoint.sh joint-command &
    node=$!
    trap 'kill "$bridge" "$node" 2>/dev/null || true' EXIT
    trap 'exit 143' TERM INT
    wait -n || true
    echo "Unexpected joint node or bridge exit" >&2
    exit 1
fi
/ros_entrypoint.sh python3 "$(dirname "$0")/validate.py" "$config" || bridge_invalid GZ_BRIDGE_CONFIG
exec /ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args -p "config_file:=$config" "${tf_qos[@]}"
