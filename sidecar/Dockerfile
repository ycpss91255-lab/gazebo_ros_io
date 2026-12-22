FROM ros:jazzy-ros-base@sha256:72ddfbf080e5aa3f12270626523dbfd8f38a2becb494ef19d40850196bf33adb
LABEL owner=gazebo_ros_io-2
RUN apt-get update && apt-get install -y --no-install-recommends ros-jazzy-ros-gz-bridge && rm -rf /var/lib/apt/lists/*
COPY bridge.yaml fastdds.xml start.sh /bridge/
ENV FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml
ENTRYPOINT ["bash", "/bridge/start.sh"]
