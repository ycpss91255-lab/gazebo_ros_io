# Implementation differences from `mujoco_ros_io`

| Area | MuJoCo | Gazebo |
|---|---|---|
| ROS runtime | The simulator loads the ROS plugin in process. | The [plugin](../layer/gz_ros_io.py) writes bridge rules, joint mappings and run identity. A [separate sidecar](../sidecar/ready.py) reads a matching snapshot and starts ROS. |
| Joint commands | The plugin applies commands in the simulation loop. | The [adapter](../sidecar/joint/src/main.rs) spins independently and sends one scalar per mapped controller through the bridge. |
| `SUBNET` without a custom profile | Logs `profile=none`. | Applies [fastdds-subnet.xml](../sidecar/fastdds-subnet.xml) and logs its path. |
| `LOCALHOST` with the built-in profile | Switches the discovery range to `SYSTEM_DEFAULT`. | [Startup](../sidecar/defaults.sh) keeps `LOCALHOST`. |
| Fast DDS transport | The plugin shares the simulator process and its IPC namespace. | The [sidecar](../sidecar/ipc.sh) requires `--ipc=none` under `LOCALHOST` to disable shared memory. The [built-in profile](../sidecar/fastdds.xml) limits UDPv4 to loopback. |
| `GZ_RELAY` | No Gazebo Transport relay. | [Startup](../sidecar/defaults.sh) rejects a non-empty value. |
| `GZ_PARTITION` and `GZ_IP` | No Gazebo Transport partition or interface. | [Startup](../sidecar/defaults.sh) defaults to `gazebo_ros_io` and `127.0.0.1` only when both are unset or empty, independently of ROS domain and range. Otherwise both must be valid. |

Both implementations report only the first invalid setting, checking `ROS_AUTOMATIC_DISCOVERY_RANGE`, `ROS_STATIC_PEERS`, `ROS_DISCOVERY_SERVER`, `ROS_LOCALHOST_ONLY`, `RMW_IMPLEMENTATION`, `ROS_DOMAIN_ID`, and `FASTRTPS_DEFAULT_PROFILES_FILE` in that order. Gazebo then runs its own checks, including `GZ_RELAY`, `GZ_IP`, `GZ_PARTITION`, and `--ipc=none`. In plugin mode, the sidecar first waits for the simulator’s `GZ_IO` snapshot, so it reports a missing `GZ_IO_SESSION`, an invalid `GZ_IO_TIMEOUT` (default 60 seconds), a snapshot timeout, or a domain or range mismatch with the simulator before the seven common checks.

## Example robot sensor names

| Sensor | gazebo_ros_io (`warehouse_robot`) | mujoco_ros_io (example) |
| --- | --- | --- |
| Color camera | `/front_camera/image_raw`, `/front_camera/camera_info` | `/robot_camera_color/image_raw`, `/robot_camera_color/camera_info` |
| Depth camera | none | `/robot_camera_depth/image_raw`, `/robot_camera_depth/camera_info` |
| LiDAR | `/lidar/scan`, `/lidar/points` | `/robot_chassis/scan`, `/robot_chassis/points` |
| IMU | `/imu/data` | `/robot_imu/data` (MuJoCo v0.1.0-rc4 or later; orientation unknown, orientation_covariance[0] = -1) |

Both follow `/<namespace>/<sensor>/<suffix>`. The sensor names differ because each model names its sensors and MuJoCo adds a spawn prefix. v0.1.0 does not unify them.
