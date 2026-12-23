ARG SIM_IMAGE
FROM localhost/gazebo-ros-io:${SIM_IMAGE:?SIM_IMAGE_is_required}
COPY gz_ros_io.py /opt/gz-io/
ENV GZ_IO_PLUGIN_PATH=/opt/gz-io GZ_IO_PLUGIN=gz_ros_io:plugin
