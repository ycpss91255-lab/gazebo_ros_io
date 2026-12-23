# gazebo_ros_io

[繁體中文](doc/README.zh-TW.md) · [简体中文](doc/README.zh-CN.md) · [日本語](doc/README.ja.md)

The Jazzy sidecar runs `ros_gz_bridge` against Gazebo Harmonic over the host network. The bundled YAML matches the integration world. To replace it, mount a complete YAML file in the sidecar and set `GZ_BRIDGE_CONFIG` there to its container path.

Pass all four settings from Gazebo unchanged to each participant, including the domain reserved for the checkout. The defaults below apply only when all four are unset. Choose a distinct domain (1–232) and partition per simulation. Only explicit `SUBNET` enables wider ROS discovery. Gazebo stays on loopback.

```sh
ROS_DOMAIN_ID=215
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

Use the image’s UDPv4 profile and `--ipc=none` on all ROS containers. Jazzy adds shared memory under `LOCALHOST`, so Fast DDS logs SHM registration errors when IPC is disabled. The test checks actual UDP delivery, motion and bidirectional isolation of `/clock` and `/joint_states` from a publisher using the `mujoco_ros_io` defaults. In `LOCALHOST` mode, ROS setup exits if `/dev/shm` exists.

```sh
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network host --ipc=none gazebo_ros_io:bridge
```

From the repository root, set `GZ_IMAGE` to the tag of a local ROS-free OSRF Harmonic image with `gz-up headless`. Both tests require `gz-harmonic` and reject images containing `/opt/ros`. Neither pulls the simulator. Set `GZ_BRIDGE_CONFIG` and `GZ_JOINT_MAP` only in the Jazzy sidecar.

```sh
GZ_IMAGE=local/gazebo:headless bash test/integration/run.sh
GZ_IMAGE=local/gazebo:headless bash test/integration/joints.sh
```

For `run.sh`, the default is `IT_RENDERER=software` (llvmpipe). Set `IT_RENDERER=d3d12` for hardware rendering on WSL with `/dev/dxg` and `/usr/lib/wsl`. The test prints Gazebo’s Ogre2 renderer and fails on an invalid option, missing renderer or mismatch.

## Verified ROS topics

| Direction | Topic or stream | Purpose |
| --- | --- | --- |
| Publish | `/clock` | Simulation time |
| Publish | `/joint_states` | Joint feedback |
| Publish | `/camera/image`, `/camera/camera_info` | Image and calibration |
| Publish | `/depth`, `/scan`, `/points`, `/imu` | Data from sensors present in the scene |
| Publish | TF (`/tf`) | Frame transforms available in the scene |
| Subscribe | `/cmd_vel` | Velocity commands for a mobile base |
| Subscribe | `/joint_command` | Named joint targets by drive mode (position, velocity or effort). Skip passive joints. |

## /joint_command

Set `GZ_JOINT_MAP` to a mounted JSON file to start the Rust/r2r subscriber and merge `std_msgs/msg/Float64` → `gz.msgs.Double` rules into a temporary copy of the default or `GZ_BRIDGE_CONFIG` file. Leave it unset for bridge-only operation. Use a nonempty array of `joint_command` sensor fields with unique names and unique absolute Gazebo topics. Each path segment accepts letters (ASCII), digits, underscores and hyphens. Reserve the ROS namespace `/joint_command` for this adapter. Install matching controllers in the world. ApplyJointForce requires `/model/<model>/joint/<joint>/cmd_force`.

Isaac forwards all `sensor_msgs/msg/JointState` arrays to its articulation controller and reads drive modes from USD. Here the JSON map selects one field per joint. The node ignores other fields silently for zero or NaN and logs a warning for any other finite value. It still applies the selected value, including zero. A selected NaN or an omitted joint leaves the previous command in effect. Send zero to stop applying effort.

Invalid maps prevent startup. The node logs and rejects the entire message if the name list is empty, a name is empty, unknown or repeated, a nonempty array differs in length from `name`, any value is infinite, or a named joint lacks its mode array.

The map carries no velocity limits. The node forwards velocity unchanged and cannot warn about SDF limits. In the Gazebo JointController test, a 4 rad/s request produced 1 rad/s with an SDF `<velocity>1</velocity>` limit and 4 rad/s without an explicit limit. Gazebo physics clamps the speed. Check `/joint_states` for actual motion.

```json
[
  {"name":"arm","mode":"position","topic":"/model/rig/joint/arm/0/cmd_pos"},
  {"name":"wheel","mode":"velocity","topic":"/model/rig/joint/wheel/cmd_vel"},
  {"name":"hub","mode":"effort","topic":"/model/rig/joint/hub/cmd_force"}
]
```

```sh
docker run --rm --network host --ipc=none \
  -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json \
  -v "$PWD/test/integration/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml gazebo_ros_io:bridge
```

## PLANNED

Automatic generation of bridge YAML from scene sensors is planned.

[Migration plan](SOURCE.md) · [License (Apache-2.0)](LICENSE)
