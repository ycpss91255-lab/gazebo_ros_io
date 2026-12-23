# gazebo_ros_io

[English](../README.md) · [繁體中文](../doc/README.zh-TW.md) · [日本語](../doc/README.ja.md)

Jazzy 边车容器通过主机网络运行 `ros_gz_bridge`，与 Gazebo Harmonic 通信。内置 YAML 对应集成测试场景。如需替换，请在启动前挂载完整的 YAML，并仅在边车容器中将 `GZ_BRIDGE_CONFIG` 设为容器内的路径。

请将 Gazebo 的四项设置原样传给各容器，包括为该工作目录保留的域。仅在四项均未设置时才使用以下默认值。每个仿真应使用不同的域（1–232）和分区。只有显式指定 `SUBNET` 才会扩大 ROS 发现范围，Gazebo 仍使用回环接口。

```sh
ROS_DOMAIN_ID=215
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

所有 ROS 容器都使用镜像内的 UDPv4 配置文件和 `--ipc=none`。Jazzy 在 `LOCALHOST` 模式下会添加共享内存，因此禁用 IPC 时 Fast DDS 会记录 SHM 注册错误。测试会确认 UDP 实际收到数据、模型移动，以及与使用 `mujoco_ros_io` 默认设置的发布者之间的 `/clock` 和 `/joint_states` 双向隔离。 在 `LOCALHOST` 模式下，若存在 `/dev/shm`，ROS 初始化会中止。

```sh
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network host --ipc=none gazebo_ros_io:bridge
```

在仓库根目录运行测试，将 `GZ_IMAGE` 设为不含 ROS 且支持 `gz-up headless` 的本地 OSRF Harmonic 镜像标签。测试不会下载仿真器镜像。

```sh
GZ_IMAGE=local/gazebo:headless bash test/integration/run.sh
```

默认为 `IT_RENDERER=software`（llvmpipe）。在提供 `/dev/dxg` 和 `/usr/lib/wsl` 的 WSL 环境中，可设置 `IT_RENDERER=d3d12` 启用硬件渲染。测试会输出 Gazebo 的 Ogre2 渲染器。选项无效、找不到渲染器名称或名称与设置不符时，测试会失败。

## 已验证的 ROS 话题

| 方向 | 话题或数据流 | 用途 |
| --- | --- | --- |
| 发布 | `/clock` | 仿真时间 |
| 发布 | `/joint_states` | 关节状态反馈 |
| 发布 | `/camera/image`, `/camera/camera_info` | 图像与标定信息 |
| 发布 | `/depth`, `/scan`, `/points`, `/imu` | 场景中已有传感器的数据 |
| 发布 | TF (`/tf`) | 场景可提供的坐标系变换 |
| 订阅 | `/cmd_vel` | 移动底盘的速度指令 |

## PLANNED

配置文件自动生成和 Rust/r2r 关节适配器仍在规划中。

| 方向 | 话题或数据流 | 用途 |
| --- | --- | --- |
| 订阅 | `/joint_command` | 按名称指定关节，根据驱动模式发送位置、速度或力矩／力目标值。跳过被动关节。 |

[迁移计划](../SOURCE.md) · [许可证 (Apache-2.0)](../LICENSE)
