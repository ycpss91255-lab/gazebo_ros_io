# gazebo_ros_io

[English](../README.md) · [繁體中文](../doc/README.zh-TW.md) · [日本語](../doc/README.ja.md)

本仓库是 Gazebo 的 ROS 2 Jazzy I/O 层项目骨架，目前尚未提供桥接器或自定义节点。

计划中的 Gazebo Harmonic 模拟器镜像将采用 Ubuntu 24.04 和 OSRF 软件包，不含 ROS。独立的 I/O 层将仅支持 Jazzy，使用 Gazebo Transport 和 `ros_gz_bridge`。自定义节点将使用 Rust 和 `r2r`。

## 话题契约（计划中） — PLANNED

| 方向 | 话题或数据流 | 用途 |
| --- | --- | --- |
| 发布 | `/clock` | 仿真时间 |
| 发布 | `/joint_states` | 关节状态反馈 |
| 发布 | 相机图像与 `camera_info` | 图像与标定信息 |
| 发布 | 深度图像、激光扫描、点云、IMU | 场景中已有传感器的数据 |
| 发布 | TF (`/tf`) | 场景可提供的坐标系变换 |
| 订阅 | `/cmd_vel` | 移动底盘的速度指令 |
| 订阅 | `/joint_command` | 按名称指定关节，根据驱动模式发送位置、速度或力矩／力目标值。跳过被动关节。 |

[迁移计划](../SOURCE.md) · [许可证 (Apache-2.0)](../LICENSE)
