# Gazebo ROS I/O parity with isaac_ros_io at `3e34de5`

Gazebo keeps ROS in a separate container. Isaac runs its ROS bridge inside
the simulator. The table records design differences and current behavior
from source. For runtime comparisons, **Isaac data pending (paused)**.

The `/cmd_vel` stop timeout remains open in #39.

| Isaac capability | Status | Gazebo evidence or reason |
|---|---|---|
| Native ROS bridge in Isaac Sim | Separate sidecar | To keep the Gazebo simulator ROS-free, this repository runs all ROS 2 I/O in the [sidecar](../sidecar/ready.py). The [plugin](../layer/gz_ros_io.py) writes bridge rules, a joint map and run metadata. The sidecar reads them at startup. See `isaac_ros_io/README.md`. |
| Runtime packaging | Two images | To keep ROS dependencies out of the simulator image, the [simulator layer](../layer/Dockerfile) adds only the Python plugin. The [sidecar image](../sidecar/Dockerfile) packages the Jazzy bridge and joint adapter. |
| ROS 2 Humble | Jazzy | The [sidecar](../sidecar/Dockerfile) stays on Jazzy to keep the ROS distribution already used by the Gazebo bridge and joint adapter. `isaac_ros_io/README.md` lists Humble. |
| Plugin manifest and Kit arguments | Environment variable | The [Gazebo driver](../SOURCE.md) loads plugins directly through the generic `GZ_IO_PLUGIN` hook (`module:function`). The [layer](../layer/Dockerfile) supplies `gz_ros_io:plugin`, so the driver reads no plugin manifest. The extension arguments in `isaac_ros_io/plugin.toml` apply only to Kit. |
| Physics-step or playback-tick trigger | N/A | `isaac_ros_io/src/isaac_ros_io/core_graph.py` selects an OmniGraph trigger. The [sidecar](../sidecar/start.sh) runs a message bridge without a playback loop. |
| Core queue depth | Command exception | Isaac defaults to depth 1 in `isaac_ros_io/src/isaac_ros_io/core_graph.py`. Both the [standalone bridge](../sidecar/bridge.yaml) and [plugin](../layer/gz_ros_io.py) keep only the latest `/clock` and `/joint_states` samples. The [joint adapter](../sidecar/joint/src/main.rs) keeps 10 samples on `/joint_command` so a burst of commands for different joints can arrive between reads without overwriting earlier commands. |
| Joint commands on each graph trigger | Asynchronous | Because the [sidecar](../sidecar/start.sh) runs the [joint adapter](../sidecar/joint/src/main.rs) outside the simulation loop, the adapter processes incoming commands independently of simulation steps. Its 10 ms spin timeout gives no measure of command latency. |
| Position, velocity and effort arrays forwarded together | One field per joint | Each [mapped controller](../sidecar/joint/src/main.rs) receives one `gz.msgs.Double`. The [router](../sidecar/joint/src/lib.rs) selects the field for the configured drive mode. See `isaac_ros_io/src/isaac_ros_io/core_graph.py`. |
| Newton velocity-limit warning at attachment | N/A | `isaac_ros_io/src/isaac_ros_io/core_graph.py` warns when Newton ignores authored limits. The [Gazebo map](../layer/gz_ros_io.py) carries no limits. Only the [JointController velocity test](../test/integration/joints.py) checks clamping, expecting 1 rad/s for a 4 rad/s request with the [SDF limit](../test/integration/joints.sdf). |
| Sensor names | Aligned | The [plugin](../layer/gz_ros_io.py) maps the SDF name to a relative `<sensor>/<suffix>` following `isaac_ros_io/src/isaac_ros_io/sensors.py`. ROS resolves it under the namespace (empty by default). Cameras use `image_raw` and `camera_info`, IMUs use `data`. One Gazebo `gpu_lidar` publishes both `scan` and `points`. Isaac selects one per LiDAR kind. |
| Sensor `header.frame_id` | Aligned | Each [bridge rule](../sidecar/bridge.yaml) uses the sensor name without the model, link or ROS namespace. Paired outputs share a frame. Duplicate sensor names and resolved topic collisions fail startup. |
| Sensor overrides | Startup | The [sidecar](../sidecar/validate.py) splits `GZ_ROS_ARGS` with `shlex.split`. The first `__ns` scopes relative names. The last absolute `-p` per key wins before the first matching `-r`. Cameras and IMUs use `topics.<sensor>`. Camera calibration moves beside the image before remapping. Only LiDAR accepts sub-keys and requires one per override, `topics.<lidar>.scan` or `topics.<lidar>.points`. |
| Core remaps | Shared GZ_ROS_ARGS / MJ_ROS_ARGS contract | `__node` and `__name` name the bridge. The [launcher](../sidecar/start.sh) passes the resolved `/joint_command` remap to the adapter and applies transient local durability on the resolved `/tf_static`. Each sidecar’s internal topic names (`/_gz_joint_*`) are unstable. Do not subscribe to these topics directly. Startup reports both sources of any final collision, including `/clock`, `/joint_states`, `/joint_command`, `/cmd_vel`, `/tf` and `/tf_static` even when unused. The [live probe](../test/integration/layer_probe.py) checks the remapped endpoints and motion. |
| RGB-D | Separate sensors | Gazebo discovery omits `rgbd_camera` in v0.1.0. Use one `camera` and one `depth_camera` in [SDF](../test/integration/layer.sdf). v0.2 plans discovery support splitting `rgbd_camera` into `<name>_color` and `<name>_depth`. |
| Sensor publish rates | Simulation time | Isaac defaults cameras and IMUs to playback ticks. For requested rates, `isaac_ros_io/src/isaac_ros_io/sensor_io.py` selects per-sensor or per-kind settings and `isaac_ros_io/src/isaac_ros_io/sensors.py` uses `frameSkipCount` for cameras or gates IMUs on playback ticks or physics steps. It warns when the source rate is too low or estimated error exceeds 5%. RTX LiDAR owns its rate. The [Gazebo scene](../test/integration/world.sdf) sets each sensor’s `update_rate`. When discovery reports zero (including an omitted rate), the plugin calls the GPU LiDAR’s `<topic>/set_rate` service at 10 Hz before unpause. |
| ROS 2 example packages | In Gazebo | Isaac documents its examples in `isaac_ros_io/seed/example/README.md`. Gazebo keeps the clients with [their simulator CI](../SOURCE.md) so it can test them against pinned layer and sidecar images. |
| ROS domain selection | Separate fallback domain | `isaac_ros_io/script/entrypoint.sh` shows the `ROS_DOMAIN_ID` export only as a commented example. The [sidecar](../sidecar/ready.py) uses Gazebo’s domain and [falls back to 215](../sidecar/defaults.sh) only when all four network settings are unset. This keeps standalone runs isolated from the [MuJoCo fixture](../test/integration/bridge.compose.yaml) on domain 73. |
| ROS discovery range | Network namespace under `LOCALHOST` | `isaac_ros_io/script/entrypoint.sh` sets no discovery range and requires no client namespace change. Gazebo [defaults to LOCALHOST](../sidecar/defaults.sh) and isolates gz-transport on a Docker bridge because a relay can bypass loopback binding. Only a sidecar built from this source limits Fast DDS UDPv4 to loopback under `LOCALHOST`. `SUBNET` keeps the unrestricted profile. [Local clients](../README.md) must join the simulator’s network namespace. The [client probe](../test/integration/ros_client.py) received `/clock` and `/joint_states` there. Host and separate bridge clients saw neither publisher. With `SUBNET` and host networking the host client received both. The published rc2 sidecar predates the allowlist. ROS clients on the same Docker bridge or on the Docker host may therefore receive its topics with a static peer, but this has not been tested with rc2. The [two-host relay test](../test/integration/gz_relay.py) used the rc2 sidecar and counted 149 outside markers on each of Gazebo `/cmd_vel`, Gazebo `/clock` and ROS `/clock` with host networking in both modes. Under isolated `LOCALHOST` each outside count was zero, the simulator clock was live and each inside count was 149. |
| Fast DDS transport and IPC | Current behavior | Under `LOCALHOST`, Jazzy adds shared memory even with the [UDPv4 profile](../sidecar/fastdds.xml). The [run instructions](../README.md) require `--ipc=none` on all ROS containers to disable that transport. Under `LOCALHOST`, [ROS setup](../sidecar/ipc.sh) exits if the shared memory directory exists. |
| Mobile base commands | Current behavior | When the simulator declares a `cmd_vel` entry through its I/O interface, the [plugin](../layer/gz_ros_io.py) bridges ROS commands to Gazebo. A single base currently uses `/cmd_vel`. Gazebo keeps the [example publisher and drive test](../SOURCE.md). `isaac_ros_io/seed/example/README.md` describes an example publisher. The Isaac core graph in `isaac_ros_io/src/isaac_ros_io/core_graph.py` has no such subscriber. |
| Transform publication | Current behavior | For `tf` entries the simulator declares through its I/O interface, the [plugin](../layer/gz_ros_io.py) currently routes `Pose_V` to `/tf` or, for sources ending in `_static`, to `/tf_static`. The [sidecar](../sidecar/validate.py) sets transient local durability for static transforms. `mujoco_ros_io` plans both topics for v0.2. Neither `isaac_ros_io/src/isaac_ros_io/core_graph.py` nor `isaac_ros_io/src/isaac_ros_io/sensors.py` defines a TF publisher. |

## Publish rates in the interop scene

The [fixture](../test/integration/world.sdf) sets a 1 ms physics step.
`/clock` and `/joint_states` follow every step (1000 Hz in simulation time).
The [bridge](../sidecar/bridge.yaml) forwards sensor outputs at the rates
authored in the scene.

Measured with software rendering and Jazzy ros_gz_bridge 1.0.25. The
[interop probe](../test/integration/probe.py) measured simulation intervals
with explicit rates. The [layer probe](../test/integration/layer_probe.py)
counted deliveries over 10 wall-clock seconds in a separate [scene](../test/integration/layer.sdf)
with no LiDAR rate. The layer scene combines odometry and link poses on `/tf`.

| ROS topic | Interop simulation interval | Layer messages | Layer wall Hz |
| --- | ---: | ---: | ---: |
| `/clock` | 1 ms | 9866 | 986.6 |
| `/joint_states` | 1 ms | 9866 | 986.6 |
| `/color/image_raw` | 100 ms | 99 | 9.9 |
| `/color/camera_info` | 100 ms | 99 | 9.9 |
| `/depth/image_raw` | 100 ms | 99 | 9.9 |
| `/depth/camera_info` | 100 ms | 99 | 9.9 |
| `/lidar/scan` | 100 ms | 99 | 9.9 |
| `/lidar/points` | 100 ms | 99 | 9.9 |
| `/imu/data` | 33 ms | 296 | 29.6 |
| `/tf` | — | 783 | 78.3 |
| `/tf_static` | — | 19 | 1.9 |

The runs held the performance lock. The 1/5/15-minute load averages on
eight CPUs were 1.72/1.60/1.09 before interop and 1.77/1.61/1.10 after,
and 1.64/1.56/1.06 before the layer run and 1.87/1.63/1.10 after.
With namespace, parameter and remap overrides, both LiDAR streams had
a median simulation interval of 100 ms (load 2.18/1.76/1.17 before,
2.60/1.89/1.23 after). The [RMW check](../test/integration/qos.sh) observed reliable, keep last 10,
volatile on all seven sensor publishers.

The [hosted interop probe](../test/integration/probe.py) requires at least
five samples per topic. It compares consecutive simulation timestamps from
`Clock.clock` or `header.stamp`. The probe polls the isolation domain without
waiting between callbacks so it can keep up with the two core streams.
For each core topic, the minimum interval must be exactly one physics step.
This tolerates missed messages as long as at least one adjacent pair arrives.
If every pair has a gap, the probe cannot distinguish subscriber loss from
a slower publisher. For sensors, the median interval must be within one
physics step of the expected period to allow for step rounding. The probe
sets no threshold on wall-clock Hz.

## Static peers across network namespaces

At `3e34de5`, `isaac_ros_io/config/fastdds.xml` and `isaac_ros_io/seed/config/fastdds.xml`
disable built-in transports and specify UDPv4 without an interface allowlist.
The entrypoint leaves the discovery range unset. With `LOCALHOST` explicitly
selected, two stock Jazzy rclpy participants using the first profile and
`--ipc=none` reproduced the gap. A listener in another Docker network
namespace pointing a static peer at the publisher received 50/50 samples.
This measures the UDP profile only, on Jazzy. Isaac Sim, Humble and the TCP
profiles were not tested. **Isaac data pending (paused)**.

This repository is stricter under `LOCALHOST`. In the [integration test](../test/integration/isolation.py),
the outside listener received 50/50 local samples on each return path before
the allowlist and 0/50 after it. The local listener received 50/50 throughout.
Outside commands reaching the Gazebo velocity echo and the joint adapter output
also fell from 50/50 to 0/50 each. With `SUBNET`, both directions delivered
50/50 on each path. All measurements used separate network namespaces on one host.

## Example robot sensor names

| Sensor | gazebo_ros_io (`warehouse_robot`) | mujoco_ros_io (example) |
| --- | --- | --- |
| Color camera | `/front_camera/image_raw`, `/front_camera/camera_info` | `/robot_camera_color/image_raw`, `/robot_camera_color/camera_info` |
| Depth camera | none | `/robot_camera_depth/image_raw`, `/robot_camera_depth/camera_info` |
| LiDAR | `/lidar/scan`, `/lidar/points` | `/robot_chassis/scan`, `/robot_chassis/points` |
| IMU | `/imu/data` | `/robot_imu/data` |

Both follow `/<namespace>/<sensor>/<suffix>`. The sensor names differ because each model names its sensors and MuJoCo adds a spawn prefix. v0.1.0 does not unify them.
