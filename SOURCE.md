# Gazebo integration and migration

Gazebo [PR #87](https://github.com/ycpss91255-lab/gazebo/pull/87) moved the simulator to Ubuntu 24.04 with ROS-free OSRF Harmonic. Gazebo rc3 removed the bundled bridge module and the camera and clock YAML examples.
The driver and `gz-up` reject both `GZ_IO_PLUGIN=gz_devkit.ros_bridge:setup` and a nonempty `GZ_BRIDGE_CONFIG`.
Set manual bridge configuration only in the Jazzy sidecar. Run one plugin and one sidecar per simulation.

The bridge and joint integration runners require a local ROS-free OSRF Harmonic image in `GZ_IMAGE` with `gz-harmonic` installed and no `/opt/ros` directory. They start `gz-up headless` without pulling the simulator.
The joint test runs `test/integration/joints.sdf` in Gazebo. The Jazzy sidecar reads `joints.json` via `GZ_JOINT_MAP` and `joints.yaml` via `GZ_BRIDGE_CONFIG`. Its Rust/r2r adapter routes named `/joint_command` targets by drive mode. The probe checks position, velocity limits and acceleration under applied effort through `/joint_states`.

The local bridge, joint, layer and relay tests target the ROS-free `headless` image built from [Gazebo `v0.1.0-rc4`](https://github.com/ycpss91255-lab/gazebo/tree/9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298).
The pinned image is `ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d`.
[Gazebo #112](https://github.com/ycpss91255-lab/gazebo/pull/112) changes how containers launch. Updating the base image alone leaves a host-network simulator reachable by a Gazebo Transport relay.
With `LOCALHOST`, use a Docker bridge without published ports and join the simulator’s network namespace for the sidecar and ROS clients with `--ipc=none`. With `SUBNET`, use host networking.
The `headless` target runs as UID/GID 1000 by default with Python 3.12.3 and gz-sim 8.16.0.
The thin layer inherits its entrypoint and user. Compose replaces the idle command with
`bash /repo/script/run_scene.sh /layer.sdf` using a read-only mount of the matching archive.

## Driver and sidecar

Gazebo validates the network identity in `script/network_identity.sh`.
The driver loads `gz_ros_io:plugin` from `GZ_IO_PLUGIN_PATH` before unpausing.
The API v1 plugin uses the driver’s atomic writer for `bridge.yaml`, `joints.json` and `run.json`,
then calls `mark_ready()`. The driver supplies the run directory name as the run ID and removes the files on cleanup.
The sidecar verifies the run ID and launcher-provided session, takes the network identity from the manifest
and starts the Jazzy bridge and, for a nonempty map, the Rust joint adapter.

Gazebo [#90](https://github.com/ycpss91255-lab/gazebo/pull/90) added custom PosePublisher topics to
`framework/gz_devkit/sensors.py`. Static topics have an `_static` suffix.
The test checks both link transforms and the independent DiffDrive odometry while driving the robot and hinge.

## Historical migration inventory at `3e5b0a7`

The first column lists paths in the [inventory revision](https://github.com/ycpss91255-lab/gazebo/tree/3e5b0a738979151dd212567e685ce9316b70671c). Replacement paths refer to this repository.
The tables record the migration plan at that revision, including prerequisites that have since been met.
Gazebo rc4 retains the ROS 2 clients and their CI. Its [drive test](https://github.com/ycpss91255-lab/gazebo/blob/v0.1.0-rc4/script/ci/ros_drive.sh) uses the external plugin and sidecar.

### Bridge and launch

| Gazebo source | Replacement or work here | Gazebo change before removal |
| --- | --- | --- |
| `framework/gz_devkit/ros_bridge.py` | `layer/gz_ros_io.py` replaces mapping and readiness and adds joint routing and session metadata. | Replace `gz_devkit.ros_bridge:setup` and its `ros-bridge.yaml` consumer together. |
| `framework/gz_devkit/driver.py`, `framework/gz_devkit/sensors.py`, `script/gz-up.sh` | Only the standalone sidecar accepts `GZ_BRIDGE_CONFIG`. | Keep native startup, discovery, plugin API, cleanup and rejection of the retired override. |
| `script/local/run/justfile.run`, `script/exec_scene.sh`, `script/run_scene.sh` | The layer uses the native scene runner. | Keep native recipes and document how to attach the release. |
| `script/ci/ros/Dockerfile`, `script/ci/ros/fastdds.xml`, `script/ci/ros_image.sh` | `sidecar/Dockerfile`, `sidecar/fastdds.xml` and `sidecar/start.sh` provide the bridge runtime. | Redirect drive and isolation jobs. Keep the example job in Gazebo and use the pinned images below. Preserve CLI and build dependencies in test images. |
| `script/ci/ros_drive.sh` | `test/integration/layer.sh`, `test/integration/run.sh` and `test/integration/joints.sh` cover generated and manual mappings. | Verify the release with the camera client, joint states and drive assertions before retiring the launcher. |
| `example/ros_gz_bridge/clock.yaml` | `sidecar/bridge.yaml` includes the clock. | Redirect clock examples and check simulated time. |
| `example/ros_gz_bridge/camera_bot.yaml` | Port the exact camera and velocity mapping. The default image topic differs. | Verify both clients and redirect users. |
| `example/models/camera_bot/model.sdf`, `example/models/warehouse_robot.sdf` | The plugin consumes native topics. | Keep both models and preserve client topics. |
| `test/ci/test_io_plugin.py`, `test/ci/test_ros_free.py` | `test/unit/layer_test.py` covers the new mapping. | Replace reference exporter imports and assertions. Keep generic API, atomic publication and ROS-free checks. |
| `test/ci/test_driver.py`, `test/ci/test_stream_shutdown.py`, `test/ci/test_parity_r3.py` | Native tests stay upstream. | Retarget the drive assertion and preserve invalid mode, identity and shutdown coverage. |

### ROS 2 examples

[Gazebo #99](https://github.com/ycpss91255-lab/gazebo/issues/99) keeps the entire `example/ros2` tree and its CI in Gazebo.
Gazebo rc4’s [CI script](https://github.com/ycpss91255-lab/gazebo/blob/v0.1.0-rc4/script/ci/ros_io.sh) pins the same rc2 pair listed below.
For the examples, use the following published `v0.1.0-rc2` images together. The layer is based on `gazebo-sim:v0.1.0-rc3`. The ROS compatibility test `cross_host.py` still uses that published pair. The relay regression requires a locally built rc4 layer and verifies its base layers before launch.

- Layer (simulator plus plugin) — `ghcr.io/ycpss91255-lab/gazebo_ros_io:v0.1.0-rc2@sha256:8b0216da55c3bd8966ba2e3c76660303b4ec7928a30004a5c12c4c79564dffb2`
- Sidecar — `ghcr.io/ycpss91255-lab/gazebo_ros_io-sidecar:v0.1.0-rc2@sha256:862ef93eab1828bdb4c2986dc7725366b1477e5924071ed429e9aa0ce0e1e0a4`

| Gazebo source | What to keep in Gazebo |
| --- | --- |
| `example/ros2/LICENSE`, `example/ros2/README.ja.md`, `example/ros2/README.md`, `example/ros2/README.zh-CN.md`, `example/ros2/README.zh-TW.md` | Keep the license, all four guides and translated links together. |
| `example/ros2/src/example_app_cpp/CMakeLists.txt`, `example/ros2/src/example_app_cpp/package.xml`, `example/ros2/src/example_app_cpp/src/camera_subscriber.cpp`, `example/ros2/src/example_app_cpp/src/cmd_vel_publisher.cpp` | Build and test the C++ subscriber and publisher with ament and colcon. |
| `example/ros2/src/example_app_py/example_app_py/__init__.py`, `example/ros2/src/example_app_py/example_app_py/camera_subscriber.py`, `example/ros2/src/example_app_py/example_app_py/cmd_vel_publisher.py` | Keep the Python clients and the drive probe’s import path. |
| `example/ros2/src/example_app_py/package.xml`, `example/ros2/src/example_app_py/resource/example_app_py`, `example/ros2/src/example_app_py/setup.cfg`, `example/ros2/src/example_app_py/setup.py` | Verify package discovery and installed console entry points. |
| `example/ros2/src/example_app_py/test/test_copyright.py`, `example/ros2/src/example_app_py/test/test_flake8.py`, `example/ros2/src/example_app_py/test/test_helpers.py`, `example/ros2/src/example_app_py/test/test_pep257.py` | Run lint and helper tests under colcon. |
| `script/ci/ros_example.sh`, `test/ci/test_readme_headings.py` | Build both packages, run colcon tests, require nonempty results and check translated guide headings. Preserve the isolation invocation. |
| `.github/workflows/main.yaml`, `script/ci/scope_groups.py`, `test/ci/test_changed_groups.py`, `test/ci/test_workflow.py` | Keep example selection, outputs, the example job, rollup dependencies and result checks. Keep the ROS-free release gate. |

### Identity, storage and isolation

| Gazebo source | Replacement or work here | Gazebo change before removal |
| --- | --- | --- |
| `script/checkout_identity.sh`, `script/network_identity.sh`, `test/ci/test_container_isolation.py` | The sidecar consumes the resolved identity. Checkout reservations remain upstream. | Keep validation and allocation until a handoff covers persistence, conflicts, overrides and release. Retain Gazebo partitions. |
| `script/ci/ros_isolation.sh`, `script/ci/isolation_pair.sh`, `script/ci/cross_host_isolation.sh`, `script/ci/network_isolation.sh` | Local domain isolation is covered. Port paired checkout and two-host DDS discovery and payload checks. | Switch ROS publishers and observers, then split shared setup and cleanup. Keep native transport probes. |
| `script/ci/headless_smoke.sh`, `script/ci/io_plugin_smoke.sh`, `script/ci/stream_smoke.sh`, `script/ci/record_pendulum.sh`, `script/ci/scene_recipe_smoke.sh` | Native smoke tests stay upstream. | Keep domain injection and reservation cleanup while the launcher requires them. |
| `Dockerfile`, `setup.toml`, `setup.gazebo_sample.toml`, `script/init_gazebo_dirs.sh`, `.gitignore`, `.dockerignore` | Provide writable persistent ROS logs for sidecar users. | Then retire simulator ROS cache parent creation, log mounts, directory setup and exclusions together. |
| `test/bats/smoke/shared/gazebo_env.bats`, `test/bats/smoke/devel-test/parity_r1.bats` | Cover writable logs and reservations with their new owner. | Update mount and identity assertions with the handoff. Keep checks for absence of ROS. |

### Tracking and documentation

| Gazebo source | Replacement or work here | Gazebo change before removal |
| --- | --- | --- |
| `script/ci/track_upstream.py`, `config/upstream-versions.json`, `.github/workflows/bot-gazebo-upstream-version.yaml` | The pins below check compatibility. Move Jazzy image and package monitoring here. | Retire desktop tag and vendor comparison inputs after monitoring is live. Keep OSRF tracking. |
| `test/ci/test_track_upstream.py`, `test/fixtures/upstream-apt-packages.txt`, `test/fixtures/upstream-ros-tags.json` | Add sidecar metadata fixtures and tests. | Split package fixtures and retire ROS tag cases with the tracker. |
| `README.md`, `doc/README.ja.md`, `doc/README.zh-CN.md`, `doc/README.zh-TW.md`, `doc/io-plugin.md` | Publish matching usage guides. | Link the release, explain the new mapping and link to Gazebo’s ROS 2 examples. |
| `doc/ARCHITECTURE.md`, `doc/docker-base-image.md`, `doc/ORG_SETUP.md` | Document Jazzy dependencies here. | Correct the obsolete in-sim ROS and desktop base descriptions and review repository topics. |
| `doc/PARITY.md`, `doc/test/TEST.md`, `doc/adr/0003-python-output.md` | Link replacement coverage. | Update parity and test references and record the boundary in a successor decision. |
| `script/ci/privacy_check.py`, `test/ci/test_privacy_check.py`, `test/integration/camera_output_driver.py` | No runtime migration. | Keep registry checks and the native camera probe. |
| `doc/changelog/CHANGELOG.md`, `doc/evaluation/ros-io-split-claude.md`, `doc/evaluation/ros-io-split-codex.md`, `doc/evaluation/evidence`, `doc/verification` | Historical records only. | Preserve reports, logs and evidence in place. |

## Version checks

| Measured image | gz-transport | gz-msgs |
| --- | --- | --- |
| ROS-free headless | 13.7.1 | 10.4.0 |
| Jazzy sidecar | 13.7.1 | 10.4.0 |

`test/integration/versions.py` requires exact versions per image and matching library majors.
The former Jazzy simulator used different vendor packages and is outside this OSRF simulator contract.
The [workflow](.github/workflows/main.yaml) pins the released simulator by tag and digest and checks out the matching Gazebo commit for the layer mount.
The interop job pulls the simulator explicitly, checks both images’ installed libraries and runs the bridge, joint and layer tests with software rendering. The layer step also runs `gz_relay.py --local` with the injector in the host namespace. Run the two-host variant manually as described in [the README](README.md).
Both `ci-rollup` and tag releases require interop to pass.

## Published images

On pull requests, interop runs `script/publish-images.sh` without a tag to build both images locally.
On a `v*` tag push, publishing requires a successful rollup, a successful GitHub release and a tagged commit on main.
The script uses `layer/build.sh` to add the GZ_IO plugin to the same simulator digest that interop tested.
The resulting `gazebo_ros_io` image corresponds to `mujoco_ros_io` (simulator plus plugin).
The separate `gazebo_ros_io-sidecar` image comes from `sidecar/Dockerfile` and contains the Jazzy bridge and joint adapter.
The release notes record both GHCR references with their push digests and the underlying Gazebo simulator reference.

## Historical migration checklist

The migration checklist below records the original scope, including work already completed. All paths refer to [gazebo at de9ff0dccd2a0503165ae23f823edd250e8b4093](https://github.com/ycpss91255-lab/gazebo/tree/de9ff0dccd2a0503165ae23f823edd250e8b4093).
The [Claude evaluation](https://github.com/ycpss91255-lab/gazebo/blob/de9ff0dccd2a0503165ae23f823edd250e8b4093/doc/evaluation/ros-io-split-claude.md)
and [Codex evaluation from PR #59](https://github.com/ycpss91255-lab/gazebo/blob/de9ff0dccd2a0503165ae23f823edd250e8b4093/doc/evaluation/ros-io-split-codex.md)
tested earlier revisions. They support using Gazebo Transport between Harmonic and a separate Jazzy layer.

### Bridge cutover

The original plan required verifying launch, shutdown, commands and sensors with the published layer and switching callers before removing the interim bridge. Gazebo completed the cutover in rc3.

| Source | Required change in Gazebo before removal |
| --- | --- |
| `framework/gz_devkit/ros_bridge.py` | Move sensor-to-YAML mapping, topic directions, model joint remapping and supervision of the Jazzy parameter bridge here. Replace the documented `gz_devkit.ros_bridge:setup` selection and the explicit YAML path. Apply the cutover requirements above. |
| `framework/gz_devkit/driver.py` | Keep the generic `GZ_IO_PLUGIN` hook and process cleanup. Once the external launcher handles explicit configurations, retire the `GZ_BRIDGE_CONFIG` fallback import and child environment filtering together. Update `test/ci/test_driver.py` to cover native startup and plugin selection. |
| `script/gz-up.sh` | At this revision the launcher independently started the bridge. Hand configuration, error reporting and shutdown to the new layer before removing `_start_bridge` and its call. Preserve native simulator and streaming startup. |
| `example/ros_gz_bridge/camera_bot.yaml`, `example/ros_gz_bridge/clock.yaml` | Publish and test both mappings here and redirect every launcher and documentation example before deleting the originals. |
| `example/ros2` | Keep the entire tree in Gazebo. Run the examples against the [pinned layer and sidecar](#ros-2-examples) before removing the interim bridge. |
| `script/local/run/justfile.run`, `script/exec_scene.sh`, `script/run_scene.sh` | Update the `just run scene` recipe chain to point ROS users to the published layer. Verify native scene execution without sourcing Jazzy before removing the unconditional setup line. |

Keep discovery in `framework/gz_devkit/sensors.py` and the native topics in `example/models/camera_bot/model.sdf` and `example/models/warehouse_robot.sdf`.
Expose the required sensor topics and joint names, controller modes and targets to the layer.
The mapping at that revision omitted parts of the planned contract. Verify clock, camera calibration, depth, scans, clouds, IMU and available transforms separately.

### Simulator image and isolation

| Source | Prerequisite for cleanup in Gazebo |
| --- | --- |
| `Dockerfile` | Replace the Jazzy desktop base with Ubuntu 24.04 and OSRF Harmonic. Verify native CLI, libraries, rendering and gz-launch7 WebSocket support in headless, GUI and stream targets before dropping ros-gz, gz-launch-vendor and ROS directory setup. |
| `config/shell/bashrc.d/50-ros-gazebo.sh`, `script/gz-up.sh` | Confirm native gz works in interactive and noninteractive shells. Move ROS and workspace overlay sourcing here, then remove the ROS drop-in and replace `_source_ros` with a native CLI check and diagnostic. |
| `script/entrypoint.sh` | ROS setup and domain exports are commented examples only. No runtime removal is needed. Keep the generic entrypoint and place active Jazzy setup in the new layer. |
| `script/checkout_identity.sh`, `script/network_identity.sh` | Establish domain reservation, validation and local DDS discovery in the layer first. Coordinate existing environment overrides and release reservations before removing ROS checks. Retain Gazebo partition and network isolation and share the intended partition with the bridge. |
| `setup.gazebo_sample.toml`, `script/init_gazebo_dirs.sh`, `.gitignore`, `.dockerignore`, `setup.toml` | Provide ROS log storage in the layer before retiring the sample mount, directory creation and log exclusions. Update setup guidance and keep native log mounts. |

### Verification handoff

| Source | Required coverage before removing ROS checks |
| --- | --- |
| `script/ci/headless_smoke.sh`, `test/ci/test_parity_r3.py` | Replace the explicit ROS plugin launch and CLI wrapper with native startup. Move the joint-state discovery wait, camera frame check and velocity-to-motion test here with their assertions. Retain native model and shutdown checks. |
| `script/ci/ros_example.sh`, `test/ci/test_readme_headings.py` | Keep package builds, tests, nonempty result checks and translated guide heading checks in Gazebo. Use the [pinned images](#ros-2-examples) for example runs. |
| `.github/workflows/main.yaml`, `script/ci/scope_groups.py`, `test/ci/test_changed_groups.py`, `test/ci/test_workflow.py` | Keep the ROS example scope, outputs, job, rollup dependency and result in Gazebo. Retarget upstream image account checks to Ubuntu. |
| `script/ci/network_isolation.sh`, `script/ci/cross_host_isolation.sh`, `test/ci/test_container_isolation.py` | Reproduce DDS discovery and payload isolation across checkouts and hosts here before separating out ROS publishers, observers and domain assertions. Keep Gazebo partition probes. |
| `script/ci/gui_runtime.sh`, `script/ci/stream_smoke.sh`, `script/ci/record_pendulum.sh`, `script/ci/scene_recipe_smoke.sh` | Verify GUI, stream, recording and scene recipes with native gz. Remove ROS sourcing where present and retire domain injection and reservation cleanup only after the identity handoff. |
| `test/bats/smoke/shared/gazebo_env.bats`, `test/bats/smoke/devel-test/parity_r1.bats` | Replace vendor path and shell assumptions with native gz checks. Cover bridge installation here and migrate ROS logs and reservation checks with their owners. |
| `script/ci/uid_matrix.sh`, `script/ci/track_upstream.py`, `config/upstream-versions.json`, `.github/workflows/bot-gazebo-upstream-version.yaml` | Verify Ubuntu account handling and OSRF package tracking first. Transfer Jazzy image and package monitoring here before removing those inputs. |
| `test/ci/test_track_upstream.py`, `test/fixtures/upstream-apt-packages.txt`, `test/fixtures/upstream-ros-tags.json` | Add passing native metadata fixtures and tests alongside the tracker change before retiring ROS samples. |

Update `README.md`, `doc/README.zh-TW.md`, `doc/README.zh-CN.md`, `doc/README.ja.md`, `doc/ARCHITECTURE.md`, `doc/ORG_SETUP.md`, `doc/PARITY.md`, `doc/docker-base-image.md` and `doc/test/TEST.md` before retiring old instructions.
Record the changed boundary in `doc/adr/0003-python-output.md` or a successor. Preserve historical changelogs, evaluations and verification evidence.

Generic template examples in `config/.gitkeep`, registry names in `script/ci/privacy_check.py` and `test/ci/test_privacy_check.py`, and the native Python probe in `test/integration/camera_output_driver.py` have no ROS runtime to migrate.

## Sidecar transport profile

`sidecar/fastdds-subnet.xml` copies the Isaac UDPv4 profile from
`doc/evaluation/evidence/ros-io-split-claude/scripts/fastdds.xml` at [the original Gazebo revision](https://github.com/ycpss91255-lab/gazebo/tree/de9ff0dccd2a0503165ae23f823edd250e8b4093).
The XML comment was removed. The original credits the
[Isaac Sim 6.2 ROS installation guide](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/install_ros.html).

`sidecar/fastdds.xml` derives from that copy by adding only the UDPv4
`interfaceWhiteList` entry for `127.0.0.1`. The sidecar selects this file for
`LOCALHOST` and the original copy for `SUBNET`. A readable regular file at
another path overrides the selected profile and triggers a warning.
