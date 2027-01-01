# gazebo_ros_io

[繁體中文](doc/README.zh-TW.md) · [简体中文](doc/README.zh-CN.md) · [日本語](doc/README.ja.md) · [Differences from MuJoCo](doc/PARITY.md)

## Prebuilt images

Like `mujoco_ros_io`, `gazebo_ros_io` bundles the simulator and its I/O plugin. It adds the GZ_IO plugin to the pinned ROS-free Gazebo simulator. Run `gazebo_ros_io-sidecar` alongside it in a separate container for the Jazzy bridge and joint adapter. Replace `<tag>` with the same [release](https://github.com/ycpss91255-lab/gazebo_ros_io/releases) tag for both images. For reproducible pulls, use the full `tag@sha256` references from the release notes.

```bash
TAG='<tag>'
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io:$TAG"
docker pull "ghcr.io/ycpss91255-lab/gazebo_ros_io-sidecar:$TAG"
```

## Jazzy / Gazebo Harmonic

The Jazzy sidecar runs `ros_gz_bridge` against Gazebo Harmonic. The bundled YAML matches the integration world. To replace it, mount a complete YAML file in the sidecar and set `GZ_BRIDGE_CONFIG` there to its container path.

This discovery behavior applies to sidecar images built from this checkout, including plugin mode. Published rc2 and rc3 images retain their previous behavior. Empty values count as unset. The domain (0–232) and discovery range default independently. Gazebo defaults apply only when both `GZ_PARTITION` and `GZ_IP` are unset. Otherwise supply both. Pass matching settings to the simulator and clients.

Under `LOCALHOST`, start the simulator as `sim` with `--network bridge` and no published ports. Give the sidecar and every ROS client `--network container:sim --ipc=none`. By default (without static peers), ROS processes outside the simulator’s network namespace, including those on the host, no longer discover the topics. `GZ_IP=127.0.0.1` alone cannot block a Gazebo Transport relay. Only for `SUBNET`, use `--network host` on both containers and set the discovery range on all participants. This exposes Gazebo to relay injection.

```sh
ROS_DOMAIN_ID=0
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
GZ_PARTITION=gazebo_ros_io
GZ_IP=127.0.0.1
```

`LOCALHOST` uses `/bridge/fastdds.xml` to restrict UDPv4 to loopback. `SUBNET` uses `/bridge/fastdds-subnet.xml` and allows native `ROS_STATIC_PEERS`. Other ranges and static peers under `LOCALHOST` stop startup. A different `FASTRTPS_DEFAULT_PROFILES_FILE` path must point to a readable regular file. The sidecar warns that you are responsible for isolation, then logs the effective range, domain and path on stderr. Use the same profile on every client. Leave `ROS_DISCOVERY_SERVER`, `ROS_LOCALHOST_ONLY` and `GZ_RELAY` unset. Only `rmw_fastrtps_cpp` is supported.

The published rc2 sidecar predates the loopback allowlist. ROS clients on the same Docker bridge or on the Docker host may therefore receive its topics with a static peer, but this has not been tested with rc2.

Use the image’s UDPv4 profile and `--ipc=none` on all ROS containers. The test checks actual UDP delivery, motion and bidirectional isolation of `/clock` and `/joint_states` from a publisher on a separate, explicitly assigned domain. In `LOCALHOST` mode, ROS setup exits if `/dev/shm` exists.

### Local ROS tools

From the repository root, run these commands in one Bash session with domain 0 free. This starts the rc4 simulator with the test world and a standalone bridge built from this checkout. The client uses the same settings and UDPv4 profile to print one `/clock` sample.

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

For `rviz2`, use the Jazzy desktop image with the same UDPv4 profile from this checkout. This example requires a local X11 display and `xauth`. The GUI and display setup were not verified.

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

Stop both containers after closing the clients.

```bash
docker stop sim-bridge sim
```

The published rc2 pair still uses an rc3 simulator. `cross_host.py` checks ROS discovery and motion with that pair. For the relay test, set `GZ_SOURCE` to a Gazebo Git checkout containing the commit below and build the layer on the simulator host with `SIM_IMAGE="$SIM" bash layer/build.sh`. Pass its local image name as `--layer`. The test checks the base layers and accepts `--sidecar` and `--injector` image overrides.

```sh
SIM='ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d'
GZ_REVISION=9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298
git -C "$GAZEBO_SOURCE" rev-parse --verify "$GZ_REVISION^{commit}"
python3 test/integration/cross_host.py "$SIM_SSH" "$CLIENT_SSH"
GZ_SOURCE="$GAZEBO_SOURCE" python3 test/integration/gz_relay.py "$SIM_SSH" "$CLIENT_SSH" --layer localhost/gazebo-ros-io:layer
```

Local integration tests support only the ROS-free OSRF Harmonic `headless` image built from Gazebo `v0.1.0-rc4`. The Jazzy-vendor simulator is unsupported. From the repository root, use the local image digest in `SIM` as shown below. The local tests below never pull the simulator.

The bridge and joint tests also accept a local tag in `GZ_IMAGE`. Both run `gz-up headless`, require `gz-harmonic` and reject images containing `/opt/ros`. Set `GZ_BRIDGE_CONFIG` and `GZ_JOINT_MAP` only in the Jazzy sidecar.

```sh
GZ_IMAGE="$SIM" bash test/integration/run.sh
GZ_IMAGE="$SIM" bash test/integration/joints.sh
```

For `run.sh` and `layer.sh`, the default is `IT_RENDERER=software` (llvmpipe). Set `IT_RENDERER=d3d12` for hardware rendering on WSL with `/dev/dxg` and `/usr/lib/wsl`. The test prints Gazebo’s Ogre2 renderer and fails on an invalid option, missing renderer or mismatch.

### Troubleshooting Fast DDS shared memory errors

With `ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST` and `--ipc=none`, each Jazzy participant can print these three lines to stdout. The segment ID varies. Timestamps and colors are omitted.

```text
[RTPS_TRANSPORT_SHM Error] Failed to create segment 406d2af65dbc5cfe: No such file or directory -> Function compute_per_allocation_extra_size
[RTPS_TRANSPORT_SHM Error] Failed to create Shared Memory Manager for domain fastrtps: No such file or directory -> Function create
[RTPS_PARTICIPANT Error] Unable to Register SHM Transport. SHM Transport is not supported in the current platform. -> Function RTPSParticipantImpl
```

Jazzy’s `rmw_fastrtps` adds a shared memory (SHM) transport in code even when the [UDPv4 profile](sidecar/fastdds.xml) disables built-in transports. With no `/dev/shm`, Fast DDS cannot register SHM. UDPv4 stays active. These three lines alone are harmless when topics arrive. If data is missing or other errors appear, check the profile path and domain on every participant.

The same messages appear in your own stock Jazzy containers using Fast DDS under these conditions. Neither `FASTDDS_BUILTIN_TRANSPORTS=UDPv4` nor UDPv4 profile options such as a loopback allowlist prevent the SHM registration attempt. Disabling all Fast DDS logging would also hide unrelated diagnostics.

## Scene driver plugin

Use a local ROS-free `headless` image and matching readable Gazebo source (tested at `v0.1.0-rc4`). Set `SIM` to the full local reference `name[:tag]@sha256:<64 hex digits>`. Pass it to `layer/build.sh` as `SIM_IMAGE`. The script rejects tag-only references, missing images and digest mismatches. The default builder uses a temporary localhost tag. With `BUILDX_BUILDER=gazebo_ws`, the script exports the local image as a temporary OCI layout and loads the result into Docker. The integration test takes the same digest via `GZ_IMAGE`, builds both images, mounts the source at `/repo` and checks sensor delivery, hinge motion and wall distance. It reports both containers’ library versions and each topic’s message count and wall-clock rate, then removes the containers, volume and derived images.

The plugin generates `bridge.yaml` and `joints.json` from the sensors and joint commands discovered in the scene. The test selects `gz_ros_io:plugin` and this repository’s sidecar. Gazebo rc3 removed the bundled bridge and rejects the old plugin selection. The probe checks `robot/arm` on `/tf` and `robot/base` on `/tf_static` from the PosePublisher topics `/robot/link.poses` and `/robot/link.poses_static` separately from DiffDrive odometry.

Replace `sim:local` with your local tag and copy one complete reference from the output into `SIM`. Docker’s classic image store may list no digest for a locally built image that has never been pushed. If the list is empty, use an image with a local repository digest. An image ID cannot substitute for it.

```bash
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' sim:local
```

```sh
SIM_IMAGE="$SIM" bash layer/build.sh
GZ_IMAGE="$SIM" GZ_SOURCE="$GAZEBO_SOURCE" bash test/integration/layer.sh
```

For a mount instead, bind `$PWD/layer:/opt/gz-io:ro` and set `GZ_IO_PLUGIN_PATH=/opt/gz-io` and `GZ_IO_PLUGIN=gz_ros_io:plugin` in the simulator. Run the scene driver. Set the four network variables above in the sim. Share a dedicated `GZ_IO_DIR` writable by the sim and read-only for the sidecar under the same numeric UID. Give both a fresh matching `GZ_IO_SESSION` UUID for every launch. The sidecar waits up to `GZ_IO_TIMEOUT` seconds (default 60), checks the run ID twice and uses the sim identity and generated files in place of manual overrides. An empty joint list starts only the bridge.

These names apply to the layer and sidecar built from this checkout and the standalone bridge built above. Published rc2 and rc3 images retain the old names. Sensor topics resolve to `/<namespace>/<sensor>/<suffix>` with an empty namespace by default. The SDF sensor name is also `header.frame_id`. Use unique names matching `[A-Za-z_][A-Za-z0-9_]*`. Invalid names, duplicate frames or topics and core topic collisions stop startup.

For RGB-D in v0.1.0, use one `camera` (rgb8) and one `depth_camera` (32FC1) in SDF. Discovery skips `rgbd_camera`. v0.2 plans to split it into `<name>_color` and `<name>_depth`. Each camera publishes `image_raw` and `camera_info`. A `gpu_lidar` publishes both `scan` and `points` at its SDF `update_rate` (default 10 Hz in simulation time with the plugin). An IMU publishes `data`.

Pass `GZ_ROS_ARGS` to the sidecar as one quoted string. The sidecar uses `shlex.split`. The first `__ns` scopes relative names. The last `-p` for each key sets an absolute topic. Use `topics.<sensor>` for cameras and IMUs. A camera’s `camera_info` moves beside its image. For LiDAR, use `topics.<lidar>.scan` and `topics.<lidar>.points` independently. A bare LiDAR key or a sub-key on any other sensor fails startup.

The first matching `-r` applies to each topic after parameter overrides. Use `-r __node:=x` or `-r __name:=x` to name the bridge. The six absolute core topics `/clock`, `/joint_states`, `/joint_command`, `/cmd_vel`, `/tf`, and `/tf_static` ignore `__ns` and accept explicit remaps. The joint adapter follows `/joint_command`, and static TF retains transient local durability. Startup reports both sources if final names collide, counting all six even when absent from the scene.

Before cleanup in the local example, run this to receive `/cam/camera_info`. The image goes to `/cam/raw` and the IMU to `/bot/gyro`.

```bash
docker stop sim-bridge
docker run -d --rm --init --name sim-bridge "${client[@]}" \
  -e GZ_ROS_ARGS='--ros-args -r __node:=x -r __ns:=/bot -r /clock:=/sim/clock -p topics.color:=/cam/raw -r imu/data:=gyro -p topics.lidar.scan:=/s -p topics.lidar.points:=/p' "$SIDE"
docker run --rm "${client[@]}" "$SIDE" timeout 90 ros2 topic echo \
  /cam/camera_info sensor_msgs/msg/CameraInfo --once
```

The plugin test checks both images before startup and verifies the pins again in the running containers. CI pulls the release pinned in `.github/workflows/main.yaml`, compares the simulator and Jazzy sidecar libraries, then runs the bridge, joint and layer tests with software rendering. Run `GZ_IMAGE="$SIM" bash test/integration/versions.sh` to check a local ROS-free image. The gz-transport and gz-msgs pins are `13.7.1 / 10.4.0` for the sim and `13.7.1 / 10.4.0` for the sidecar. Each version must match its pin and both sides must share each library’s major version.

All dynamic `Pose_V` sources share `/tf`. The plugin treats TF topics ending in `_static` as static and routes them to `/tf_static`. The `Sensor` record has no static flag. Avoid custom dynamic topics ending in `_static` because they also route to `/tf_static`. The sidecar uses transient local durability so late subscribers requesting it receive retained transforms. Jazzy’s `ros_gz_bridge` cannot convert a single `Pose` to `TFMessage`. The plugin warns and skips only that source. Set `<use_pose_vector_msg>true</use_pose_vector_msg>` on PosePublisher to enable TF.

## Verified ROS topics

| Direction | Topic or stream | Purpose |
| --- | --- | --- |
| Publish | `/clock` | Simulation time |
| Publish | `/joint_states` | Joint feedback |
| Publish | `/color/image_raw`, `/color/camera_info` | Image and calibration |
| Publish | `/depth/image_raw`, `/depth/camera_info`, `/lidar/scan`, `/lidar/points`, `/imu/data` | Data from sensors present in the scene |
| Publish | TF (`/tf`, `/tf_static`) | Frame transforms available in the scene |
| Subscribe | `/cmd_vel` | Velocity commands for a mobile base |
| Subscribe | `/joint_command` | Named joint targets by drive mode (position, velocity or effort). Skip passive joints. |

## /joint_command

Each sidecar’s internal topic names (`/_gz_joint_*`) are unstable. Do not subscribe to these topics directly.

Set `GZ_JOINT_MAP` to a mounted JSON file to start the Rust/r2r subscriber and merge `std_msgs/msg/Float64` → `gz.msgs.Double` rules into a temporary copy of the default or `GZ_BRIDGE_CONFIG` file. Leave it unset for bridge-only operation. Use a nonempty array of `joint_command` sensor fields with unique names and unique Gazebo topics. Topics must be nonempty, at most 65,535 UTF-8 bytes, and different from `/`. Spaces, `~`, `//`, `@` and `:=` are forbidden. Reserve the ROS namespace `/joint_command` for this adapter. Install matching controllers in the world. ApplyJointForce requires `/model/<model>/joint/<joint>/cmd_force`.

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
docker build -t gazebo_ros_io:bridge sidecar
docker run --rm --network container:sim --ipc=none \
  -v "$PWD/test/integration/joints.json:/map.json:ro" -e GZ_JOINT_MAP=/map.json \
  -v "$PWD/test/integration/joints.yaml:/rules.yaml:ro" -e GZ_BRIDGE_CONFIG=/rules.yaml gazebo_ros_io:bridge
```

[Migration plan](SOURCE.md) · [License (Apache-2.0)](LICENSE)
