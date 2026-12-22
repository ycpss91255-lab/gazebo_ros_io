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

From the repository root, set `GZ_IMAGE` to the tag of a local ROS-free OSRF Harmonic image with `gz-up headless`. The test never pulls the simulator.

```sh
GZ_IMAGE=local/gazebo:headless bash test/integration/run.sh
```

The default is `IT_RENDERER=software` (llvmpipe). Set `IT_RENDERER=d3d12` for hardware rendering on WSL with `/dev/dxg` and `/usr/lib/wsl`. The test prints Gazebo’s Ogre2 renderer and fails on an invalid option, missing renderer or mismatch.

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

Send `sensor_msgs/msg/JointState` with unique names. Each array is empty or as long as `name`. Supply only the mapped field for each joint. Use NaN for unused slots in mixed arrays. NaN or an omitted joint leaves its target unchanged. Invalid maps stop startup. Invalid messages are logged and rejected as a whole. The driver owns limits. Controllers retain commands, including effort, so send zero explicitly to stop applying torque.

```json
[
  {"name":"arm","mode":"position","topic":"/model/rig/joint/arm/0/cmd_pos"},
  {"name":"wheel","mode":"velocity","topic":"/model/rig/joint/wheel/cmd_vel"},
  {"name":"hub","mode":"effort","topic":"/model/rig/joint/hub/cmd_force"}
]
```

```sh
docker run --rm --network host --ipc=none -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json gazebo_ros_io:bridge
GZ_IMAGE=local/gazebo-de9ff0dc:stream bash test/integration/joints.sh
```

## PLANNED

Automatic generation of bridge YAML from scene sensors is planned.

[Migration plan](SOURCE.md) · [License (Apache-2.0)](LICENSE)
