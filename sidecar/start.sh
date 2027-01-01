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
work=$(mktemp -d)
commands=()
if [[ -v GZ_JOINT_MAP ]]; then
    [[ -f $GZ_JOINT_MAP && -r $GZ_JOINT_MAP ]] || bridge_invalid GZ_JOINT_MAP
    cp -- "$GZ_JOINT_MAP" "$work/map.json"
    export GZ_JOINT_MAP="$work/map.json"
    read -r instance < /proc/sys/kernel/random/uuid
    export GZ_JOINT_PREFIX="/_gz_joint_${instance//-/}"
    /ros_entrypoint.sh joint-command --bridge > "$work/commands.json"
    commands=("$work/commands.json")
fi
export GZ_BRIDGE_ARGS_FILE="$work/args"
/ros_entrypoint.sh python3 "$(dirname "$0")/validate.py" "$config" "${commands[@]}" > "$work/merged.yaml" || {
    [[ $? == 64 ]] && exit 1
    bridge_invalid GZ_BRIDGE_CONFIG
}
{
    read -r joint_topic
    mapfile -t bridge_args
} < "$work/args"
if [[ -v GZ_JOINT_MAP || -n ${GZ_ROS_ARGS:-} ]]; then
    config=$work/merged.yaml
fi
launch=(/ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args
        -p "config_file:=$config" "${bridge_args[@]}")
if [[ -v GZ_JOINT_MAP ]]; then
    "${launch[@]}" &
    bridge=$!
    /ros_entrypoint.sh joint-command --ros-args -r "/joint_command:=$joint_topic" &
    node=$!
    trap 'kill "$bridge" "$node" 2>/dev/null || true' EXIT
    trap 'exit 143' TERM INT
    wait -n || true
    echo "Unexpected joint node or bridge exit" >&2
    exit 1
fi
exec "${launch[@]}"
