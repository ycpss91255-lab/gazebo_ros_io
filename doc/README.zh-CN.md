# gazebo_ros_io

[English](../README.md) · [繁體中文](../doc/README.zh-TW.md) · [日本語](../doc/README.ja.md) · [与 MuJoCo 的差异（英文）](PARITY.md)

## 预构建镜像

`gazebo_ros_io` 与 `mujoco_ros_io` 一样，将仿真器和 I/O 插件打包在一起。它在固定版本、不含 ROS 的 Gazebo 上添加 GZ_IO 插件。请在单独的容器中运行 `gazebo_ros_io-sidecar`，提供 Jazzy 桥接器和关节适配器。将两个 `<tag>` 替换为同一[发行版本](https://github.com/ycpss91255-lab/gazebo_ros_io/releases)的标签。如需精确锁定镜像，请使用发行说明中包含 `tag@sha256` 的完整引用。

```bash
TAG='<tag>'
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io:$TAG"
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io-sidecar:$TAG"
```

## Jazzy / Gazebo Harmonic

Jazzy 边车容器运行 `ros_gz_bridge`，与 Gazebo Harmonic 通信。内置 YAML 对应集成测试场景。如需替换，请在启动前挂载完整的 YAML，并仅在边车容器中将 `GZ_BRIDGE_CONFIG` 设为容器内的路径。

以下发现行为适用于从本版源码构建的边车镜像，包括插件模式。已发布的 rc2 和 rc3 镜像仍沿用原有行为。空字符串视为未设置。域（0–232）与发现范围各自采用默认值。仅在 `GZ_PARTITION` 与 `GZ_IP` 都未设置时才使用 Gazebo 默认值，否则两者都必须提供。仿真器与客户端应使用相同设置。

在 `LOCALHOST` 模式下，使用 `--network bridge` 启动名为 `sim` 的仿真器，不发布任何端口。边车和所有 ROS 客户端都使用 `--network container:sim --ipc=none`。默认情况下（未指定静态对等端），仿真器网络命名空间外的 ROS 进程（包括主机上的进程）将不再发现话题。单靠 `GZ_IP=127.0.0.1` 无法阻止 Gazebo Transport 中继注入。仅在 `SUBNET` 模式下让两个容器使用 `--network host`，并在各端设置发现范围。此时中继可以注入消息。

```sh
ROS_DOMAIN_ID=0
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

`LOCALHOST` 使用 `/bridge/fastdds.xml` 将 UDPv4 限于回环接口。`SUBNET` 使用 `/bridge/fastdds-subnet.xml`，支持 ROS 原生的 `ROS_STATIC_PEERS`。其他发现范围或在 `LOCALHOST` 设置静态对等端都会导致启动失败。`FASTRTPS_DEFAULT_PROFILES_FILE` 若指定其他路径，必须指向可读的普通文件。边车会先警告用户需自行确保隔离，再将生效的范围、域和路径写入标准错误。所有客户端应使用相同的配置文件。请勿设置 `ROS_DISCOVERY_SERVER`、`ROS_LOCALHOST_ONLY` 或 `GZ_RELAY`。仅支持 `rmw_fastrtps_cpp`。

已发布的 rc2 边车早于回环接口白名单的引入，因此同一 Docker 网桥上或 Docker 主机上的 ROS 客户端指定静态对等端后可能接收到其话题，但尚未在 rc2 上实测。

所有 ROS 容器都使用镜像内的 UDPv4 配置文件和 `--ipc=none`。测试会确认 UDP 实际收到数据、模型移动，以及与显式指定另一个域的发布者之间的 `/clock` 和 `/joint_states` 双向隔离。 在 `LOCALHOST` 模式下，若存在 `/dev/shm`，ROS 初始化会中止。

### 本机 ROS 工具

确认域 0 空闲后，在仓库根目录的同一个 Bash 会话中运行以下命令。rc4 仿真器加载测试世界，从本版源码构建的边车运行独立网桥。客户端使用相同的设置和 UDPv4 配置文件，输出一条 `/clock` 消息。

```bash
SIM='ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d'
SIDE=localhost/gazebo-ros-io:sidecar
docker build -t "$SIDE" sidecar
settings=(-e ROS_DOMAIN_ID=0 -e ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
          -e GZ_PARTITION=gazebo_ros_io -e GZ_IP=127.0.0.1)
client=(--network container:sim --ipc=none "${settings[@]}"
        -e FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml)
docker run -d --rm --init --name sim --network bridge "${settings[@]}" \
  -v "$PWD/test/integration/world.sdf:/fixtures/world.sdf:ro" \
  -e GZ_WORLD=/fixtures/world.sdf -e GZ_RUN=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
  -e GZ_SIM_EXTRA_ARGS=--headless-rendering "$SIM" gz-up headless
docker run -d --rm --init --name sim-bridge "${client[@]}" "$SIDE"
docker run --rm "${client[@]}" "$SIDE" timeout 90 ros2 topic echo \
  /clock rosgraph_msgs/msg/Clock --once --qos-reliability best_effort
```

运行 `rviz2` 时，使用 Jazzy 桌面镜像并挂载仓库中相同的 UDPv4 配置文件。此示例需要本机 X11 显示器和 `xauth`。图形界面和显示设置未经验证。

```bash
cookie=$(mktemp)
xauth nlist "$DISPLAY" | sed 's/^..../ffff/' | xauth -f "$cookie" nmerge -
docker run --rm "${client[@]}" -e DISPLAY -e XAUTHORITY=/tmp/xauth \
  -v "$cookie:/tmp/xauth:ro" -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
  -e QT_X11_NO_MITSHM=1 -e LIBGL_ALWAYS_SOFTWARE=1 \
  -v "$PWD/sidecar/fastdds.xml:/bridge/fastdds.xml:ro" \
  osrf/ros:jazzy-desktop rviz2
rm -f "$cookie"
```

关闭客户端后停止两个容器。

```bash
docker stop sim-bridge sim
```

已发布的 rc2 镜像组合仍使用 rc3 仿真器。`cross_host.py` 使用这组镜像测试 ROS 发现及移动。测试中继时，将 `GZ_SOURCE` 设为含以下提交的 Gazebo Git 工作目录，在仿真端执行 `SIM_IMAGE="$SIM" bash layer/build.sh`，再用 `--layer` 指定构建出的本地镜像。测试会检查基础镜像层，可用 `--sidecar` 和 `--injector` 指定镜像。

```sh
SIM='ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d'
GZ_REVISION=9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298
git -C "$GAZEBO_SOURCE" rev-parse --verify "$GZ_REVISION^{commit}"
python3 test/integration/cross_host.py "$SIM_SSH" "$CLIENT_SSH"
GZ_SOURCE="$GAZEBO_SOURCE" python3 test/integration/gz_relay.py "$SIM_SSH" "$CLIENT_SSH" --layer localhost/gazebo-ros-io:layer
```

本地集成测试仅支持从 Gazebo `v0.1.0-rc4` 构建的无 ROS 的 OSRF Harmonic `headless` 镜像，不支持使用 Jazzy vendor 软件包的仿真器。按下文说明将本地镜像的完整摘要引用设为 `SIM`，在仓库根目录运行。以下本地测试不会下载仿真器镜像。

桥接和关节测试也可以将 `GZ_IMAGE` 设为本地镜像标签。两项测试都运行 `gz-up headless`，要求安装 `gz-harmonic`，并拒绝含有 `/opt/ros` 的镜像。仅在 Jazzy 侧车中设置 `GZ_BRIDGE_CONFIG` 和 `GZ_JOINT_MAP`。

```sh
GZ_IMAGE="$SIM" bash test/integration/run.sh
GZ_IMAGE="$SIM" bash test/integration/joints.sh
```

`run.sh` 和 `layer.sh` 默认为 `IT_RENDERER=software`（llvmpipe）。在提供 `/dev/dxg` 和 `/usr/lib/wsl` 的 WSL 环境中，可设置 `IT_RENDERER=d3d12` 启用硬件渲染。测试会输出 Gazebo 的 Ogre2 渲染器。选项无效、找不到渲染器名称或名称与设置不符时，测试会失败。

### 排查 Fast DDS 共享内存错误

同时使用 `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` 和 `--ipc=none` 时，每个 Jazzy 参与者都可能在标准输出中打印以下三行。段 ID 每次都不同，此处省略时间戳和颜色。

```text
[RTPS_TRANSPORT_SHM Error] Failed to create segment 406d2af65dbc5cfe: No such file or directory -> Function compute_per_allocation_extra_size
[RTPS_TRANSPORT_SHM Error] Failed to create Shared Memory Manager for domain fastrtps: No such file or directory -> Function create
[RTPS_PARTICIPANT Error] Unable to Register SHM Transport. SHM Transport is not supported in the current platform. -> Function RTPSParticipantImpl
```

即使 [UDPv4 配置文件](../sidecar/fastdds.xml) 禁用了内置传输，Jazzy 的 `rmw_fastrtps` 仍会在代码中添加共享内存（SHM）传输。由于没有 `/dev/shm`，Fast DDS 无法注册 SHM，但 UDPv4 仍能传送数据。如果能收到话题数据，单独出现这三行没有影响。如果收不到数据或出现其他错误，请检查各参与者的配置文件路径和域。

在相同条件下，自己使用的原版 Jazzy 容器只要采用 Fast DDS，也会显示这三行。设置 `FASTDDS_BUILTIN_TRANSPORTS=UDPv4` 或调整 UDPv4 配置文件选项（例如只允许回环接口）都无法阻止 SHM 注册尝试。关闭所有 Fast DDS 日志也会隐藏其他诊断信息。

## 场景驱动程序插件

准备本地不含 ROS 的 `headless` 镜像和对应的可读 Gazebo 源码（已测试 `v0.1.0-rc4`）。将 `SIM` 设为完整引用 `name[:tag]@sha256:<64 位十六进制数>`，通过 `SIM_IMAGE` 传给 `layer/build.sh`。脚本拒绝仅含标签的引用、本地不存在的镜像和不匹配的摘要。默认构建器使用临时 localhost 标签。设置 `BUILDX_BUILDER=gazebo_ws` 时，脚本将本地镜像导出为临时 OCI 布局，并将构建结果加载到 Docker。集成测试通过 `GZ_IMAGE` 接收同一引用，构建两个镜像，将源码挂载至 `/repo`，验证传感器数据、关节运动和到墙面的距离，并输出两个容器的库版本及各话题的消息接收数量和按实际时间计算的接收频率。退出时删除容器、数据卷和派生镜像。

插件根据场景中发现的传感器和关节命令自动生成 `bridge.yaml` 和 `joints.json`。测试使用 `gz_ros_io:plugin` 和本项目的边车。Gazebo rc3 已移除内置桥接器，并拒绝旧的插件设置。探针分别验证 PosePublisher 通过 `/robot/link.poses` 和 `/robot/link.poses_static` 传至 `/tf` 的 `robot/arm` 与传至 `/tf_static` 的 `robot/base`，并单独检查 DiffDrive 里程计。

将 `sim:local` 换成本地标签，从输出中复制一个完整引用并赋给 `SIM`。使用 Docker 经典镜像存储时，本地构建且从未推送的镜像可能没有仓库摘要。若输出为空，请使用本地已有仓库摘要的镜像。镜像 ID 不能代替仓库摘要。

```bash
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' sim:local
```

```sh
SIM_IMAGE="$SIM" bash layer/build.sh
GZ_IMAGE="$SIM" GZ_SOURCE="$GAZEBO_SOURCE" bash test/integration/layer.sh
```

也可在模拟器挂载 `$PWD/layer:/opt/gz-io:ro`，设置 `GZ_IO_PLUGIN_PATH=/opt/gz-io`、`GZ_IO_PLUGIN=gz_ros_io:plugin` 和上述四个网络变量，再运行场景驱动程序。两端使用相同数字 UID 共享专用的 `GZ_IO_DIR`，模拟器可写，边车只读。每次启动都为两端的 `GZ_IO_SESSION` 设置同一个全新 UUID。边车最多等待 `GZ_IO_TIMEOUT` 秒（默认 60 秒），两次核对运行 ID 后使用模拟器的网络设置和生成的文件。关节列表为空时只启动桥接器。

下表适用于从本版源码构建的仿真器层和边车，也适用于上面的独立网桥。已发布的 rc2、rc3 镜像仍使用旧名称。传感器话题为 `/<namespace>/<sensor>/<suffix>`，命名空间默认为空。SDF 传感器名称就是 `header.frame_id`，须符合 `[A-Za-z_][A-Za-z0-9_]*`。名称无效、坐标系或话题重复、与核心话题冲突时会拒绝启动。

v0.1.0 的 RGB-D 需在 SDF 中放一个 `camera`（rgb8）和一个 `depth_camera`（32FC1）。发现机制不支持 `rgbd_camera`，v0.2 计划将它拆成 `<name>_color` 和 `<name>_depth`。每个相机发布 `image_raw` 和 `camera_info`。一个 `gpu_lidar` 按 SDF 的 `update_rate` 同时发布 `scan` 和 `points`，省略时插件默认为仿真时间 10 Hz。IMU 发布 `data`。

将 `GZ_ROS_ARGS` 用引号括成一个字符串传给边车，由 `shlex.split` 解析。第一个 `__ns` 作用于相对名称。每个键以最后一个 `-p` 指定绝对话题。相机与 IMU 使用 `topics.<sensor>`，相机的 `camera_info` 跟随图像移到同一层。LiDAR 请分别使用 `topics.<lidar>.scan` 和 `topics.<lidar>.points`。省略 LiDAR 子键或对其他传感器使用子键都会导致启动失败。

应用参数后，每个话题按第一个匹配的 `-r` 重映射。使用 `-r __node:=x` 或 `-r __name:=x` 命名网桥节点。六个绝对核心话题 `/clock`、`/joint_states`、`/joint_command`、`/cmd_vel`、`/tf`、`/tf_static` 不受 `__ns` 影响，均可显式重映射。关节适配器跟随 `/joint_command` 的映射，静态 TF 保留 transient local 持久性。即使场景未使用，也会检查全部六个话题。最终名称冲突时会列出双方来源并停止启动。

在上面的本机示例停止容器前运行以下命令，可收到 `/cam/camera_info`。图像和 IMU 分别发往 `/cam/raw` 和 `/bot/gyro`。

```bash
docker stop sim-bridge
docker run -d --rm --init --name sim-bridge "${client[@]}" \
  -e GZ_ROS_ARGS='--ros-args -r __node:=x -r __ns:=/bot -r /clock:=/sim/clock -p topics.color:=/cam/raw -r imu/data:=gyro -p topics.lidar.scan:=/s -p topics.lidar.points:=/p' "$SIDE"
docker run --rm "${client[@]}" "$SIDE" timeout 90 ros2 topic echo \
  /cam/camera_info sensor_msgs/msg/CameraInfo --once
```

插件测试在启动前检查两个镜像，并在容器启动后再次核对固定版本。CI 拉取 `.github/workflows/main.yaml` 指定的发布镜像，比较仿真器与 Jazzy 边车的库版本，再使用软件渲染运行桥接、关节和插件层测试。可用 `GZ_IMAGE="$SIM" bash test/integration/versions.sh` 检查本地无 ROS 镜像。gz-transport 和 gz-msgs 在模拟器端固定为 `13.7.1 / 10.4.0`，边车端固定为 `13.7.1 / 10.4.0`。各端版本须完全符合指定值，每个库的主版本也须两端一致。

所有动态 `Pose_V` 来源共用 `/tf`。插件将以 `_static` 结尾的 TF 话题视为静态，转发到 `/tf_static`。`Sensor` 记录没有静态标记。自定义动态话题请避免以 `_static` 结尾，否则也会转发到 `/tf_static`。边车采用 transient local 持久性，晚加入且请求此设置的订阅者也能收到保留的变换。Jazzy 的 `ros_gz_bridge` 无法将单个 `Pose` 转换为 `TFMessage`。插件会发出警告，只跳过该来源。请在 PosePublisher 中设置 `<use_pose_vector_msg>true</use_pose_vector_msg>` 以启用 TF。

## 已验证的 ROS 话题

| 方向 | 话题或数据流 | 用途 |
| --- | --- | --- |
| 发布 | `/clock` | 仿真时间 |
| 发布 | `/joint_states` | 关节状态反馈 |
| 发布 | `/color/image_raw`, `/color/camera_info` | 图像与标定信息 |
| 发布 | `/depth/image_raw`, `/depth/camera_info`, `/lidar/scan`, `/lidar/points`, `/imu/data` | 场景中已有传感器的数据 |
| 发布 | TF (`/tf`, `/tf_static`) | 场景可提供的坐标系变换 |
| 订阅 | `/cmd_vel` | 移动底盘的速度指令 |
| 订阅 | `/joint_command` | 按名称指定关节，根据驱动模式发送位置、速度或力矩／力目标值。跳过被动关节。 |

## /joint_command

各边车的内部话题名称（`/_gz_joint_*`）可能随时变更。请勿直接订阅这些话题。

将 `GZ_JOINT_MAP` 设为挂载的 JSON 路径即可启动 Rust/r2r 订阅端，并在启动时为默认或 `GZ_BRIDGE_CONFIG` 指定的配置添加 `std_msgs/msg/Float64` → `gz.msgs.Double` 规则。未设置时只启动桥接器。使用非空的 `joint_command` 传感器字段数组，名称与 Gazebo 话题各自不可重复。话题不能为空或 `/`，UTF-8 编码最多 65,535 字节，不能包含半角空格、`~`、`//`、`@` 或 `:=`。保留 ROS 命名空间 `/joint_command`。世界中须配置对应控制器，ApplyJointForce 固定使用 `/model/<model>/joint/<joint>/cmd_force`。

Isaac 从 USD 读取驱动模式，将 `sensor_msgs/msg/JointState` 的所有数组原样交给关节控制器。这里根据 JSON 映射为每个关节选取一个字段。其他字段为零或 NaN 时直接忽略，为其他有限值时记录警告后忽略。选定字段的值仍会生效，包括零。选定值为 NaN 或省略关节时会保留先前指令。停止施力须发送零。

映射错误时停止启动。名称列表为空、关节名称为空、未知或重复、非空数组与 `name` 长度不同、任何值为无穷大，或缺少指定关节所需的模式数组时，节点会记录错误并拒绝整条消息。

映射不含速度上限，节点会原样转发速度，无法对超过 SDF 上限的指令发出警告。Gazebo JointController 测试发送 4 rad/s 时，SDF 设有 `<velocity>1</velocity>` 的关节由 Gazebo 物理引擎限制在 1 rad/s，未明确设置上限的关节则达到 4 rad/s。可从 `/joint_states` 确认实际运动。

```json
[
  {"name":"arm","mode":"position","topic":"/model/rig/joint/arm/0/cmd_pos"},
  {"name":"wheel","mode":"velocity","topic":"/model/rig/joint/wheel/cmd_vel"},
  {"name":"hub","mode":"effort","topic":"/model/rig/joint/hub/cmd_force"}
]
```

```sh
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network container:sim --ipc=none \
  -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json \
  -v "$PWD/test/integration/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml gazebo_ros_io:bridge
```

[迁移计划](../SOURCE.md) · [许可证 (Apache-2.0)](../LICENSE)
