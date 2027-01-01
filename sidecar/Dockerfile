FROM ros:jazzy-ros-base@sha256:72ddfbf080e5aa3f12270626523dbfd8f38a2becb494ef19d40850196bf33adb AS bridge
RUN apt-get update && apt-get install -y --no-install-recommends ros-jazzy-ros-gz-bridge && rm -rf /var/lib/apt/lists/*
FROM rust:1.93.1-slim-bookworm@sha256:5b9332190bb3b9ece73b810cd1f1e9f06343b294ce184bcb067f0747d7d333ea AS rust
FROM bridge AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential clang ca-certificates
COPY --from=rust /usr/local/cargo /usr/local/cargo
COPY --from=rust /usr/local/rustup /usr/local/rustup
ENV CARGO_HOME=/usr/local/cargo RUSTUP_HOME=/usr/local/rustup PATH="/usr/local/cargo/bin:${PATH}"
ENV IDL_PACKAGE_FILTER=geometry_msgs;sensor_msgs;std_msgs;builtin_interfaces;action_msgs;unique_identifier_msgs;rcl_interfaces
WORKDIR /build
COPY joint/Cargo.* ./
RUN cargo fetch --locked
COPY joint/src src
RUN /ros_entrypoint.sh cargo build --release --locked --features ros

FROM bridge
COPY --from=builder /build/target/release/joint-command /usr/local/bin/
COPY bridge.yaml fastdds.xml fastdds-subnet.xml defaults.sh ipc.sh start.sh ready.py validate.py /bridge/
RUN sed -i '1i. /bridge/defaults.sh\n. /bridge/ipc.sh' /opt/ros/jazzy/*setup.*sh
ENV FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml
ENTRYPOINT ["bash", "/bridge/start.sh"]
