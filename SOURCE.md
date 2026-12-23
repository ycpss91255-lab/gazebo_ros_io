# Gazebo integration and migration

Gazebo PR #87 moved the simulator to Ubuntu 24.04 with ROS-free OSRF Harmonic. The driver and `gz-up` now reject `GZ_BRIDGE_CONFIG`. Set it only in the Jazzy sidecar.

Both integration runners require a local ROS-free OSRF Harmonic image in `GZ_IMAGE` with `gz-harmonic` installed and no `/opt/ros` directory. They start `gz-up headless` without pulling the simulator.
The joint test runs `test/integration/joints.sdf` in Gazebo. The Jazzy sidecar reads `joints.json` via `GZ_JOINT_MAP` and `joints.yaml` via `GZ_BRIDGE_CONFIG`. Its Rust/r2r adapter routes named `/joint_command` targets by drive mode. The probe checks position, velocity limits and acceleration under applied effort through `/joint_states`.

## Historical migration checklist

The migration checklist below records the original scope, including work already completed. All paths refer to [gazebo at de9ff0dccd2a0503165ae23f823edd250e8b4093](https://github.com/ycpss91255-lab/gazebo/tree/de9ff0dccd2a0503165ae23f823edd250e8b4093).
The [Claude evaluation](https://github.com/ycpss91255-lab/gazebo/blob/de9ff0dccd2a0503165ae23f823edd250e8b4093/doc/evaluation/ros-io-split-claude.md)
and [Codex evaluation from PR #59](https://github.com/ycpss91255-lab/gazebo/blob/de9ff0dccd2a0503165ae23f823edd250e8b4093/doc/evaluation/ros-io-split-codex.md)
tested earlier revisions. They support using Gazebo Transport between Harmonic and a separate Jazzy layer.

## Bridge cutover

**Keep `framework/gz_devkit/ros_bridge.py` in Gazebo until this repository publishes its I/O layer and Gazebo's documentation and just recipes point to that release.**
First verify the published layer against the ROS-free simulator, including launch, shutdown and both command and sensor traffic. Switch callers before deleting the module.

| Source | Required change in Gazebo before removal |
| --- | --- |
| `framework/gz_devkit/ros_bridge.py` | Move sensor-to-YAML mapping, topic directions, model joint remapping and supervision of the Jazzy parameter bridge here. Replace the documented `gz_devkit.ros_bridge:setup` selection and the explicit YAML path. Apply the publication gate above. |
| `framework/gz_devkit/driver.py` | Keep the generic `GZ_IO_PLUGIN` hook and process cleanup. Once the external launcher handles explicit configurations, retire the `GZ_BRIDGE_CONFIG` fallback import and child environment filtering together. Update `test/ci/test_driver.py` to cover native startup and plugin selection. |
| `script/gz-up.sh` | This launcher independently starts the bridge. Hand configuration, error reporting and shutdown to the new layer before removing `_start_bridge` and its call. Preserve native simulator and streaming startup. |
| `example/ros_gz_bridge/camera_bot.yaml`, `example/ros_gz_bridge/clock.yaml` | Publish and test both mappings here and redirect every launcher and documentation example before deleting the originals. |
| `example/ros2` | Move the entire tree with license, translated guides, C++ and Python clients, manifests and tests. Verify both packages build and pass colcon tests here before redirecting consumers and removing the tree. |
| `script/local/run/justfile.run`, `script/exec_scene.sh`, `script/run_scene.sh` | Update the `just run scene` recipe chain to point ROS users to the published layer. Verify native scene execution without sourcing Jazzy before removing the unconditional setup line. |

Keep discovery in `framework/gz_devkit/sensors.py` and the native topics in `example/models/camera_bot/model.sdf` and `example/models/warehouse_robot.sdf`.
Expose the required sensor topics and joint names, controller modes and targets to the layer.
The current mapping omits parts of the planned contract. Verify clock, camera calibration, depth, scans, clouds, IMU and available transforms separately.

## Simulator image and isolation

| Source | Prerequisite for cleanup in Gazebo |
| --- | --- |
| `Dockerfile` | Replace the Jazzy desktop base with Ubuntu 24.04 and OSRF Harmonic. Verify native CLI, libraries, rendering and gz-launch7 WebSocket support in headless, GUI and stream targets before dropping ros-gz, gz-launch-vendor and ROS directory setup. |
| `config/shell/bashrc.d/50-ros-gazebo.sh`, `script/gz-up.sh` | Confirm native gz works in interactive and noninteractive shells. Move ROS and workspace overlay sourcing here, then remove the ROS drop-in and replace `_source_ros` with a native CLI check and diagnostic. |
| `script/entrypoint.sh` | ROS setup and domain exports are commented examples only. No runtime removal is needed. Keep the generic entrypoint and place active Jazzy setup in the new layer. |
| `script/checkout_identity.sh`, `script/network_identity.sh` | Establish domain reservation, validation and local DDS discovery in the layer first. Coordinate existing environment overrides and release reservations before removing ROS checks. Retain Gazebo partition and network isolation and share the intended partition with the bridge. |
| `setup.gazebo_sample.toml`, `script/init_gazebo_dirs.sh`, `.gitignore`, `.dockerignore`, `setup.toml` | Provide ROS log storage in the layer before retiring the sample mount, directory creation and log exclusions. Update setup guidance and keep native log mounts. |

## Verification handoff

| Source | Required coverage before removing ROS checks |
| --- | --- |
| `script/ci/headless_smoke.sh`, `test/ci/test_parity_r3.py` | Replace the explicit ROS plugin launch and CLI wrapper with native startup. Move the joint-state discovery wait, camera frame check and velocity-to-motion test here with their assertions. Retain native model and shutdown checks. |
| `script/ci/ros_example.sh`, `test/ci/test_readme_headings.py` | Run package builds, tests, result checks and translated example heading checks here before dropping the example job and its references. |
| `.github/workflows/main.yaml`, `script/ci/scope_groups.py`, `test/ci/test_changed_groups.py`, `test/ci/test_workflow.py` | Once replacement jobs pass, remove the ROS example scope, outputs, job, rollup dependency and result together. Retarget upstream image account checks to Ubuntu. |
| `script/ci/network_isolation.sh`, `script/ci/cross_host_isolation.sh`, `test/ci/test_container_isolation.py` | Reproduce DDS discovery and payload isolation across checkouts and hosts here before separating out ROS publishers, observers and domain assertions. Keep Gazebo partition probes. |
| `script/ci/gui_runtime.sh`, `script/ci/stream_smoke.sh`, `script/ci/record_pendulum.sh`, `script/ci/scene_recipe_smoke.sh` | Verify GUI, stream, recording and scene recipes with native gz. Remove ROS sourcing where present and retire domain injection and reservation cleanup only after the identity handoff. |
| `test/bats/smoke/shared/gazebo_env.bats`, `test/bats/smoke/devel-test/parity_r1.bats` | Replace vendor path and shell assumptions with native gz checks. Cover bridge installation here and migrate ROS logs and reservation checks with their owners. |
| `script/ci/uid_matrix.sh`, `script/ci/track_upstream.py`, `config/upstream-versions.json`, `.github/workflows/bot-gazebo-upstream-version.yaml` | Verify Ubuntu account handling and OSRF package tracking first. Transfer Jazzy image and package monitoring here before removing those inputs. |
| `test/ci/test_track_upstream.py`, `test/fixtures/upstream-apt-packages.txt`, `test/fixtures/upstream-ros-tags.json` | Add passing native metadata fixtures and tests alongside the tracker change before retiring ROS samples. |

Update `README.md`, `doc/README.zh-TW.md`, `doc/README.zh-CN.md`, `doc/README.ja.md`, `doc/ARCHITECTURE.md`, `doc/ORG_SETUP.md`, `doc/PARITY.md`, `doc/docker-base-image.md` and `doc/test/TEST.md` before retiring old instructions.
Record the changed boundary in `doc/adr/0003-python-output.md` or a successor. Preserve historical changelogs, evaluations and verification evidence.

Generic template examples in `config/.gitkeep`, registry names in `script/ci/privacy_check.py` and `test/ci/test_privacy_check.py`, and the native Python probe in `test/integration/camera_output_driver.py` have no ROS runtime to migrate.

## Sidecar transport profile

`sidecar/fastdds.xml` copies the Isaac UDPv4 profile from
`doc/evaluation/evidence/ros-io-split-claude/scripts/fastdds.xml` at the Gazebo revision above.
The XML comment was removed. The original credits the
[Isaac Sim 6.2 ROS installation guide](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/installation/install_ros.html).
