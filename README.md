# gazebo_ros_io

[繁體中文](doc/README.zh-TW.md) · [简体中文](doc/README.zh-CN.md) · [日本語](doc/README.ja.md)

The Jazzy sidecar runs `ros_gz_bridge` against Gazebo Harmonic over the host network. The bundled YAML matches the integration world. To replace it, mount a complete YAML file and set `GZ_BRIDGE_CONFIG` to its container path before startup.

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

Run from the repository root with a local simulator image providing `gz-up headless`. The test never pulls the simulator.

```sh
GZ_IMAGE=local/gazebo-de9ff0dc:stream bash test/integration/run.sh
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

## PLANNED

The ROS-free simulator image, generated configuration and Rust/r2r joint adapter are planned.

| Direction | Topic or stream | Purpose |
| --- | --- | --- |
| Subscribe | `/joint_command` | Named joint targets by drive mode (position, velocity or effort). Skip passive joints. |

[Migration plan](SOURCE.md) · [License (Apache-2.0)](LICENSE)
