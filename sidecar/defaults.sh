#!/bin/sh
if [ -z "${ROS_DOMAIN_ID+x}${ROS_AUTOMATIC_DISCOVERY_RANGE+x}${GZ_PARTITION+x}${GZ_IP+x}" ]; then
    export ROS_DOMAIN_ID=215 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
    export GZ_PARTITION=gazebo_ros_io GZ_IP=127.0.0.1
fi

bridge_invalid() {
    printf 'Missing or invalid %s\n' "$1" >&2
    exit 1
}

[ -z "${ROS_STATIC_PEERS-}" ] || bridge_invalid ROS_STATIC_PEERS
[ -z "${GZ_RELAY-}" ] || bridge_invalid GZ_RELAY
[ -z "${ROS_DISCOVERY_SERVER-}" ] || bridge_invalid ROS_DISCOVERY_SERVER
[ -z "${ROS_LOCALHOST_ONLY+x}" ] || bridge_invalid ROS_LOCALHOST_ONLY
[ "${RMW_IMPLEMENTATION-rmw_fastrtps_cpp}" = rmw_fastrtps_cpp ] || bridge_invalid RMW_IMPLEMENTATION

case ${ROS_DOMAIN_ID-} in
    [1-9]|[1-9][0-9]|1[0-9][0-9]|2[0-2][0-9]|23[0-2]) ;;
    *) bridge_invalid ROS_DOMAIN_ID ;;
esac
case ${ROS_AUTOMATIC_DISCOVERY_RANGE-} in
    LOCALHOST) ;;
    SUBNET)
        if [ "${FASTRTPS_DEFAULT_PROFILES_FILE-}" = /bridge/fastdds.xml ]; then
            export FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds-subnet.xml
        fi
        ;;
    *) bridge_invalid ROS_AUTOMATIC_DISCOVERY_RANGE ;;
esac
[ "${GZ_IP-}" = 127.0.0.1 ] || bridge_invalid GZ_IP
case ${GZ_PARTITION-} in
    ''|default|/|*[[:space:]~@]*|*//*|*:=*) bridge_invalid GZ_PARTITION ;;
esac
[ "${#GZ_PARTITION}" -le 65535 ] || bridge_invalid GZ_PARTITION
