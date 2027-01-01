#!/usr/bin/env bash
set -eo pipefail

if [[ -n ${GZ_IO_DIR:-} && $# == 0 ]]; then
    exec python3 /bridge/ready.py
fi
. "$(dirname "$0")/defaults.sh"
. "$(dirname "$0")/ipc.sh"

log_discovery() {
    python3 /bridge/ros_log.py discovery "$BRIDGE_PROFILE"
}

if (( $# )); then
    log_discovery
    exec /ros_entrypoint.sh "$@"
fi

config=${GZ_BRIDGE_CONFIG:-/bridge/bridge.yaml}
[[ -f $config && -r $config && -s $config ]] || bridge_invalid GZ_BRIDGE_CONFIG
work=$(mktemp -d)
commands=()
if [[ -n ${GZ_JOINT_MAP:-} ]]; then
    [[ -f $GZ_JOINT_MAP && -r $GZ_JOINT_MAP ]] || bridge_invalid GZ_JOINT_MAP
    cp -- "$GZ_JOINT_MAP" "$work/map.json"
    export GZ_JOINT_MAP="$work/map.json"
    read -r instance < /proc/sys/kernel/random/uuid
    export GZ_JOINT_PREFIX="/_gz_joint_${instance//-/}"
    /ros_entrypoint.sh joint-command --bridge > "$work/commands.json"
    commands=("$work/commands.json")
fi
export GZ_BRIDGE_ARGS_FILE="$work/args"
/ros_entrypoint.sh python3 "$(dirname "$0")/validate.py" "$config" "${commands[@]}" > "$work/merged.yaml"
{
    read -r joint_topic
    mapfile -t bridge_args
} < "$work/args"
if [[ -n ${GZ_JOINT_MAP:-} || -n ${GZ_ROS_ARGS:-} ]]; then
    config=$work/merged.yaml
fi
log_discovery
launch=(/ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args
        -p "config_file:=$config" "${bridge_args[@]}")
if [[ -n ${GZ_JOINT_MAP:-} ]]; then
    "${launch[@]}" &
    bridge=$!
    /ros_entrypoint.sh joint-command --ros-args -r "/joint_command:=$joint_topic" &
    node=$!
    trap 'kill "$bridge" "$node" 2>/dev/null || true' EXIT
    trap 'exit 143' TERM INT
    wait -n || true
    bridge_error "Unexpected joint node or bridge exit"
fi
exec "${launch[@]}"
