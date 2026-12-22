# gazebo_ros_io

[繁體中文](doc/README.zh-TW.md) · [简体中文](doc/README.zh-CN.md) · [日本語](doc/README.ja.md)

This repository is a scaffold for Gazebo’s ROS 2 Jazzy I/O layer. No bridge or custom nodes are available yet.

The plan is to keep the Gazebo Harmonic simulator image ROS-free (Ubuntu 24.04 with OSRF packages). A separate Jazzy-only layer will use Gazebo Transport and `ros_gz_bridge`. Custom nodes will use Rust and `r2r`.

## Topic contract — PLANNED

| Direction | Topic or stream | Purpose |
| --- | --- | --- |
| Publish | `/clock` | Simulation time |
| Publish | `/joint_states` | Joint feedback |
| Publish | Camera image and `camera_info` | Image and calibration |
| Publish | Depth image, laser scan, point cloud, IMU | Data from sensors present in the scene |
| Publish | TF (`/tf`) | Frame transforms available in the scene |
| Subscribe | `/cmd_vel` | Velocity commands for a mobile base |
| Subscribe | `/joint_command` | Named joint targets by drive mode (position, velocity or effort). Skip passive joints. |

[Migration plan](SOURCE.md) · [License (Apache-2.0)](LICENSE)
