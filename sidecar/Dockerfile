FROM ros:jazzy-ros-base@sha256:72ddfbf080e5aa3f12270626523dbfd8f38a2becb494ef19d40850196bf33adb
RUN apt-get update && apt-get install -y --no-install-recommends ros-jazzy-ros-gz-bridge && rm -rf /var/lib/apt/lists/*
COPY bridge.yaml fastdds.xml defaults.sh ipc.sh start.sh validate.py /bridge/
RUN sed -i '1i. /bridge/defaults.sh\n. /bridge/ipc.sh' /opt/ros/jazzy/*setup.*sh
ENV FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml
ENTRYPOINT ["bash", "/bridge/start.sh"]
