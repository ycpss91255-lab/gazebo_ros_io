#!/bin/sh
bridge_error() {
    python3 /bridge/ros_log.py error "$1"
    exit 1
}

bridge_invalid() {
    bridge_error "Missing or invalid $1"
}

if [ -n "${GZ_IO_DIR:-}" ]; then
    bridge_identity=$(python3 /bridge/ready.py --identity) || exit 1
    eval "$bridge_identity"
    unset bridge_identity
fi

bridge_default() {
    export "$1=$2"
    if [ -n "${GZ_IO_DIR:-}" ]; then
        export "GZ_IO_DEFAULT_$1=$2"
    fi
}

[ -n "${ROS_AUTOMATIC_DISCOVERY_RANGE:-}" ] || bridge_default ROS_AUTOMATIC_DISCOVERY_RANGE LOCALHOST
[ -n "${ROS_STATIC_PEERS:-}" ] || unset ROS_STATIC_PEERS
case $ROS_AUTOMATIC_DISCOVERY_RANGE in
    LOCALHOST)
        [ -z "${ROS_STATIC_PEERS:-}" ] ||
            bridge_error "ROS_STATIC_PEERS requires ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET"
        BRIDGE_PROFILE=/bridge/fastdds.xml
        ;;
    SUBNET) BRIDGE_PROFILE=/bridge/fastdds-subnet.xml ;;
    *) bridge_error "invalid ROS_AUTOMATIC_DISCOVERY_RANGE '$ROS_AUTOMATIC_DISCOVERY_RANGE'; use LOCALHOST or SUBNET" ;;
esac
[ -z "${ROS_DISCOVERY_SERVER:-}" ] || bridge_error "ROS_DISCOVERY_SERVER is not supported; unset it"
[ -z "${ROS_LOCALHOST_ONLY:-}" ] || bridge_error "ROS_LOCALHOST_ONLY is not supported; use ROS_AUTOMATIC_DISCOVERY_RANGE"
unset ROS_DISCOVERY_SERVER ROS_LOCALHOST_ONLY
export RMW_IMPLEMENTATION=${RMW_IMPLEMENTATION:-rmw_fastrtps_cpp}
[ "$RMW_IMPLEMENTATION" = rmw_fastrtps_cpp ] ||
    bridge_error "unsupported RMW_IMPLEMENTATION '$RMW_IMPLEMENTATION'; use rmw_fastrtps_cpp"
[ -n "${ROS_DOMAIN_ID:-}" ] || bridge_default ROS_DOMAIN_ID 0
case $ROS_DOMAIN_ID in
    [0-9]|[1-9][0-9]|1[0-9][0-9]|2[0-2][0-9]|23[0-2]) ;;
    *) bridge_error "invalid ROS_DOMAIN_ID '$ROS_DOMAIN_ID'; use an integer from 0 to 232" ;;
esac
export FASTRTPS_DEFAULT_PROFILES_FILE=${FASTRTPS_DEFAULT_PROFILES_FILE:-$BRIDGE_PROFILE}
[ -f "$FASTRTPS_DEFAULT_PROFILES_FILE" ] && [ -r "$FASTRTPS_DEFAULT_PROFILES_FILE" ] ||
    bridge_error "cannot read Fast DDS profile $FASTRTPS_DEFAULT_PROFILES_FILE"

[ -z "${GZ_RELAY:-}" ] || bridge_error "GZ_RELAY is not supported; unset it"
unset GZ_RELAY
if [ -z "${GZ_PARTITION:-}${GZ_IP:-}" ]; then
    bridge_default GZ_PARTITION gazebo_ros_io
    bridge_default GZ_IP 127.0.0.1
fi
[ "${GZ_IP-}" = 127.0.0.1 ] || bridge_invalid GZ_IP
case ${GZ_PARTITION-} in
    ''|default|/|*[[:space:]~@]*|*//*|*:=*) bridge_invalid GZ_PARTITION ;;
esac
[ "${#GZ_PARTITION}" -le 65535 ] || bridge_invalid GZ_PARTITION
