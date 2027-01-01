import json
import os
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET

import yaml


ROOT = Path(__file__).resolve().parents[2]
SIDE = ROOT / "sidecar"
IDENTITY = dict(ROS_DOMAIN_ID="81", ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST",
                GZ_PARTITION="test-run", GZ_IP="127.0.0.1")


class JointLockfileTest(unittest.TestCase):
    def test_r2r_versions(self):
        with (SIDE / "joint/Cargo.lock").open("rb") as lock:
            packages = tomllib.load(lock)["package"]
        names = ["r2r", "r2r_actions", "r2r_common", "r2r_macros", "r2r_msg_gen", "r2r_rcl"]
        actual = [(p["name"], p["version"]) for p in packages if p["name"].startswith("r2r")]
        self.assertCountEqual(actual, [(name, "0.9.5") for name in names])


class SidecarBuildTest(unittest.TestCase):
    def test_runners_load_sidecar_image(self):
        script = r"""
docker() {
    if [[ $1 == run ]]; then return 0; fi
    trap - EXIT
    [[ $1 == build && ${!#} == ../../sidecar ]] || exit 1
    printf '%s\n' "$@"
    exit 0
}
export -f docker
bash "$1"
"""
        for runner in ("run.sh", "joints.sh"):
            with self.subTest(runner=runner):
                result = subprocess.run(
                    ["bash", "-c", script, "test", runner],
                    cwd=ROOT / "test/integration", text=True, capture_output=True,
                    env=dict(os.environ, GZ_IMAGE="local/sim:test", IT_RENDERER="software"))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("--load", result.stdout.splitlines())


class SimulatorImageTest(unittest.TestCase):
    def test_released_sim_pin(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/main.yaml").read_text())
        image = workflow["jobs"]["interop"]["env"]["GZ_IMAGE"]
        self.assertRegex(image, r"^ghcr\.io/ycpss91255-lab/gazebo-sim:v\d+\.\d+\.\d+(?:-rc\d+)?@sha256:[0-9a-f]{64}\Z")

    def test_rejects_unsupported_sim_before_build(self):
        script = r"""
docker() {
    [[ $1 == run && " $* " == *" --pull never "* && " $* " == *" $GZ_IMAGE "* ]] || exit 99
    local check=${!#}
    bash -ec "${check//\/opt\/ros/$ROS_DIR}"
}
dpkg-query() {
    [[ ${!#} == gz-harmonic && $HARMONIC == installed ]] && echo "install ok installed"
}
export -f docker dpkg-query
bash "$1"
"""
        for runner in ("run.sh", "joints.sh", "layer.sh"):
            for ros_dir, harmonic in [("/", "installed"), ("/dev/null", "missing")]:
                with self.subTest(runner=runner, ros_dir=ros_dir, harmonic=harmonic):
                    result = subprocess.run(
                        ["bash", "-c", script, "test", runner],
                        cwd=ROOT / "test/integration", text=True, capture_output=True,
                        env=dict(os.environ, GZ_IMAGE="local/sim@sha256:" + "a" * 64, GZ_SOURCE="/", ROS_DIR=ros_dir,
                                 HARMONIC=harmonic, IT_RENDERER="software"))
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("ROS-free OSRF Harmonic", result.stderr)


class RendererTest(unittest.TestCase):
    def check_log(self, request, log):
        env = os.environ.copy()
        env.pop("IT_RENDERER", None)
        if request is not None:
            env["IT_RENDERER"] = request
        return subprocess.run(
            ["bash", "-ec", "source ./renderer.sh; check_renderer"],
            cwd=ROOT / "test/integration", env=env, text=True,
            input=log, capture_output=True)

    def test_renderer_matches_request(self):
        software = "llvmpipe (LLVM 20.1.2, 256 bits)"
        hardware = "D3D12 (GPU)"
        for request, actual, success in [
            (None, software, True), ("software", software, True),
            ("d3d12", hardware, True), (None, hardware, False),
            ("d3d12", "D3D12 (Microsoft Basic Render Driver)", False),
            ("d3d12", software, False), ("d3d12", "Mesa D3D12 (GPU)", False),
            ("d3d12", "D3D12 GPU", False), ("software", "softpipe", False),
        ]:
            with self.subTest(request=request, actual=actual):
                result = self.check_log(request, f"10:57:50: GL_RENDERER = {actual}\n")
                self.assertIn(actual, result.stdout)
                self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_missing_or_conflicting_renderer(self):
        for log in ["", "GL_VENDOR = D3D12 (GPU)\n", "GL_RENDERER = \n",
                    "GL_RENDERER = D3D12 (GPU)\nGL_RENDERER = llvmpipe (LLVM)\n"]:
            with self.subTest(log=log):
                result = self.check_log("d3d12", log)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("GL_RENDERER", result.stderr)

    def test_invalid_selection(self):
        for request in ["", "auto", "D3D12"]:
            with self.subTest(request=request):
                result = self.check_log(request, "GL_RENDERER = llvmpipe (LLVM)\n")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("IT_RENDERER", result.stderr)


class SidecarTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.modules = directory.name
        package = Path(self.modules) / "ros_gz_bridge"
        package.mkdir()
        (package / "__init__.py").touch()
        rules = yaml.safe_load((SIDE / "bridge.yaml").read_text())
        mappings = {}
        for rule in rules:
            package_name, _, ros = rule["ros_type_name"].split("/")
            gz = rule["gz_type_name"].split(".")[-1]
            mappings.setdefault(package_name, []).append((ros, gz))
        (package / "mappings.py").write_text(f"MAPPINGS = {mappings!r}")

    def invoke(self, **env):
        script = SIDE / "start.sh"
        self.assertTrue(script.is_file())
        harness = '/ros_entrypoint.sh() { "$@"; }; exec() { echo "$@"; env; exit 0; }; source "$0"'
        return subprocess.run(
            ["bash", "-c", harness, script], capture_output=True, text=True,
            env={"PATH": os.defpath, "PYTHONPATH": self.modules, "GZ_BRIDGE_CONFIG": str(SIDE / "bridge.yaml"),
                 "FASTRTPS_DEFAULT_PROFILES_FILE": str(SIDE / "fastdds.xml"), **env},
        )

    def test_namespace_and_remap(self):
        for arg in ("__ns:=/robot", "imu/data:=gyro"):
            with self.subTest(arg=arg):
                result = self.invoke(GZ_ROS_ARGS=f'--ros-args -r "{arg}"')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("-r " + arg, result.stdout.splitlines()[0])

    def test_first_namespace_and_first_resolved_remap(self):
        result = self.invoke(GZ_ROS_ARGS="--ros-args -r imu/data:=first -r __ns:=/bot "
                             "-r __ns:=/ignored -r /bot/imu/data:=second")
        self.assertEqual(result.returncode, 0, result.stderr)
        launch = result.stdout.splitlines()[0]
        self.assertIn("-r __ns:=/bot -r imu/data:=first", launch)
        self.assertNotIn("ignored", launch)
        self.assertNotIn("second", launch)

    def test_parameter_before_remap(self):
        result = self.invoke(GZ_ROS_ARGS="--ros-args -p topics.color:=/old -p 'topics.color:=/cam/raw' "
                             "-r /cam/raw:=/feed", TMPDIR=self.modules)
        self.assertEqual(result.returncode, 0, result.stderr)
        config = result.stdout.split("config_file:=")[1].split()[0]
        topics = [r["ros_topic_name"] for r in yaml.safe_load(Path(config).read_text())]
        self.assertIn("/cam/raw", topics)
        self.assertIn("/cam/camera_info", topics)
        self.assertIn("-r /cam/raw:=/feed", result.stdout.splitlines()[0])

    def test_bridge_remaps(self):
        for args in ("-r __node:=x", "-r __name:=x", "-r /cmd_vel:=/robot1/cmd_vel",
                     "-r /joint_command:=/robot1/joint_command",
                     "-r /clock:=/sim/clock -r /joint_states:=/r1/joint_states "
                     "-r /tf:=/r1/tf -r /tf_static:=/r1/tf_static"):
            with self.subTest(args=args):
                result = self.invoke(GZ_ROS_ARGS="--ros-args " + args)
                self.assertEqual(result.returncode, 0, result.stderr)
                launch = result.stdout.splitlines()[0]
                self.assertIn(args, launch)
                if "/tf_static" in args:
                    self.assertIn("qos_overrides./r1/tf_static.publisher.durability:=transient_local", launch)

    def assert_ros_error(self, args, message, **env):
        result = self.invoke(GZ_ROS_ARGS=args, TMPDIR=self.modules, **env)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, f"ros_io error: {message}\n")

    def test_ros_args_quoting(self):
        self.assert_ros_error("--ros-args -r '", "invalid GZ_ROS_ARGS: No closing quotation")

    def test_ros_args_escape_parser_error(self):
        (Path(self.modules) / "sitecustomize.py").write_text(
            "import shlex\n"
            "def split(value):\n"
            "    raise ValueError('bad\\nquote\\\\end')\n"
            "shlex.split = split\n")
        self.assert_ros_error("--ros-args -r '", r"invalid GZ_ROS_ARGS: bad\nquote\\end")

    def test_ros_args_escape_assignment(self):
        self.assert_ros_error(
            "--ros-args '-x\n\\n' 'bad\t\r\x01\x0b\x1f\x7f\x80\x85\x9f\u2028\u2029\u00a0測試'",
            r"invalid GZ_ROS_ARGS assignment -x\n\\n bad\t\r\x01\x0b\x1f\x7f\x80\x85\x9f\u2028\u2029"
            "\u00a0測試")

    def test_ros_args_escape_override_names(self):
        self.assert_ros_error("--ros-args -p \"topics.a'b\n\\n:=/x\" -p topics.z:=/y",
                              r"unknown sensor overrides ['a'b\n\\n', 'z']")

    def test_ros_args_escape_frame(self):
        config = Path(self.modules) / "config.yaml"
        rule = yaml.safe_load((SIDE / "bridge.yaml").read_text())[0]
        config.write_text(yaml.safe_dump([dict(rule, frame_id="a'b\n\\n\u00a0")]))
        self.assert_ros_error("", "invalid sensor frame 'a'b\\n\\\\n\u00a0'", GZ_BRIDGE_CONFIG=str(config))

    def test_ros_args_escape_frame_containers(self):
        config = Path(self.modules) / "config.yaml"
        rule = yaml.safe_load((SIDE / "bridge.yaml").read_text())[0]
        for frame, expected in (
            (["a\nb", r"a\nb"], r"['a\nb', 'a\\nb']"),
            ({"k": r"a\b"}, r"{'k': 'a\\b'}"),
            ({"a\tb": ["a\u00a0b"]}, "{'a\\tb': ['a\u00a0b']}"),
        ):
            with self.subTest(frame=frame):
                config.write_text(yaml.safe_dump([dict(rule, frame_id=frame)]))
                self.assert_ros_error("", f"invalid sensor frame {expected}", GZ_BRIDGE_CONFIG=str(config))

    def test_ros_args_escape_tagged_frames(self):
        config = Path(self.modules) / "config.yaml"
        rule = yaml.safe_load((SIDE / "bridge.yaml").read_text())[0]
        for frame, expected in (
            (r'!!set {"a\nb": null}', r"{'a\nb'}"),
            (r'!!pairs [{k: "a\nb"}]', r"[('k', 'a\nb')]"),
            (r'!!omap [{"a\nb": "a\\nb"}]', r"[('a\nb', 'a\\nb')]"),
            ("!!binary YQpiXG4=", r"b'a\nb\\n'"),
        ):
            with self.subTest(frame=frame):
                config.write_text(yaml.safe_dump([rule]) + f"  frame_id: {frame}\n")
                self.assert_ros_error("", f"invalid sensor frame {expected}", GZ_BRIDGE_CONFIG=str(config))

    def test_ros_args_escape_collision(self):
        config = Path(self.modules) / "config.yaml"
        rules = yaml.safe_load((SIDE / "bridge.yaml").read_text())
        imu = next(rule for rule in rules if rule.get("frame_id") == "imu")
        topic = "/bad\n\\n"
        config.write_text(yaml.safe_dump([dict(rules[0], ros_topic_name=topic), dict(imu, ros_topic_name=topic)]))
        self.assert_ros_error("--ros-args", r"topic collision at /bad\n\\n between /bad\n\\n and imu (Imu)",
                              GZ_BRIDGE_CONFIG=str(config))

    def test_ros_args_syntax(self):
        self.assert_ros_error("--ros-args -r", "GZ_ROS_ARGS expects --ros-args followed by -r or -p assignments")

    def test_ros_args_assignment(self):
        for assignment in ("-r __ns:=bad", "-p topics.color:=relative"):
            with self.subTest(assignment=assignment):
                self.assert_ros_error(f"--ros-args {assignment} -r invalid",
                                      f"invalid GZ_ROS_ARGS assignment {assignment}")

    def test_ros_args_collision(self):
        for args, collision in [
            ("-r imu/data:=/tf", "/tf between /tf and imu (Imu)"),
            ("-p topics.depth:=/color/image_raw", "/color/image_raw between color (Image) and depth (Image)"),
            ("-p topics.color:=/depth/other", "/depth/camera_info between color (CameraInfo) and depth (CameraInfo)"),
            ("-r /cmd_vel:=/clock", "/clock between /clock and /cmd_vel"),
            ("-r /tf_static:=/joint_command", "/joint_command between /joint_command and /tf_static"),
            ("-r /clock:=/new -p topics.imu:=/new", "/new between /clock and imu (Imu)"),
            ("-p topics.lidar.scan:=/x -p topics.lidar.points:=/x",
             "/x between lidar.scan (LaserScan) and lidar.points (PointCloud2)"),
        ]:
            with self.subTest(args=args):
                self.assert_ros_error("--ros-args " + args, "topic collision at " + collision)

    def test_ros_args_lidar(self):
        self.assert_ros_error("--ros-args -p topics.lidar:=/x",
                              "use topics.lidar.scan or topics.lidar.points for LiDAR lidar")

    def test_ros_args_unknown_overrides(self):
        self.assert_ros_error("--ros-args -p topics.nosuch:=/x -p topics.imu.scan:=/x -p topics.color.points:=/x",
                              "unknown sensor overrides ['color.points', 'imu.scan', 'nosuch']")

    def test_ros_args_invalid_frame(self):
        config = Path(self.modules) / "config.yaml"
        rule = yaml.safe_load((SIDE / "bridge.yaml").read_text())[0]
        config.write_text(yaml.safe_dump([dict(rule, frame_id="bad-name")]))
        self.assert_ros_error("", "invalid sensor frame 'bad-name'", GZ_BRIDGE_CONFIG=str(config))

    def test_ros_args_duplicate_frame(self):
        config = Path(self.modules) / "config.yaml"
        rules = yaml.safe_load((SIDE / "bridge.yaml").read_text())
        imu = next(rule for rule in rules if rule.get("frame_id") == "imu")
        config.write_text(yaml.safe_dump([imu, imu]))
        self.assert_ros_error("", "duplicate sensor frame imu", GZ_BRIDGE_CONFIG=str(config))

    def test_sensor_parameters(self):
        for args, expected in [
            ("-p topics.lidar.scan:=/s -p topics.lidar.points:=/p", ["/s", "/p"]),
            ("-p topics.lidar.points:=/cloud", ["lidar/scan", "/cloud"]),
            ("-p topics.color:=/cam/raw", ["/cam/raw", "/cam/camera_info"]),
            ("-p topics.color:=/a/raw -p topics.color:=/b/raw", ["/b/raw", "/b/camera_info"]),
            ("-r /clock:=/new -r imu/data:=/clock", ["imu/data"]),
        ]:
            with self.subTest(args=args):
                result = self.invoke(GZ_ROS_ARGS="--ros-args " + args, TMPDIR=self.modules)
                self.assertEqual(result.returncode, 0, result.stderr)
                config = result.stdout.split("config_file:=")[1].split()[0]
                topics = [r["ros_topic_name"] for r in yaml.safe_load(Path(config).read_text())]
                for topic in expected:
                    self.assertIn(topic, topics)

    def test_joint_subtopics_are_public_names(self):
        for arg in ("-r /joint_command/j0:=/q", "-r imu/data:=/joint_command/j0",
                    "-p topics.imu:=/joint_command/j0"):
            with self.subTest(arg=arg):
                result = self.invoke(GZ_ROS_ARGS="--ros-args " + arg)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_custom_fan_in_and_remap_collision(self):
        config = Path(self.modules) / "config.yaml"
        rule = yaml.safe_load((SIDE / "bridge.yaml").read_text())[1]
        rules = [dict(rule, ros_topic_name="/odom", gz_topic_name=source)
                 for source in ("/front", "/rear")]
        config.write_text(yaml.safe_dump(rules))
        result = self.invoke(GZ_BRIDGE_CONFIG=str(config))
        self.assertEqual(result.returncode, 0, result.stderr)
        rules.append(dict(rule, ros_topic_name="/pose", gz_topic_name="/other"))
        config.write_text(yaml.safe_dump(rules))
        result = self.invoke(GZ_BRIDGE_CONFIG=str(config), GZ_ROS_ARGS="--ros-args -r /pose:=/odom")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("/pose", result.stderr)
        self.assertIn("/odom", result.stderr)

    def test_bad_sensor_args(self):
        for args in ("-r __node:=/bad", "-r __name:=1bad", "-r __ns:=bad", "-r invalid", "-r '", "-p topics.imu:=relative",
                     "-p topics.missing:=/foo", "-p topics.imu:=/bad//path", "-p topics.imu:=/tf_static",
                     "-r imu/data:=/clock", "-r __ns:=/bot -r imu/data:=/bot/lidar/points",
                     "-p topics.color:=/depth/other"):
            with self.subTest(args=args):
                self.assertNotEqual(self.invoke(GZ_ROS_ARGS="--ros-args " + args).returncode, 0)

    def test_failed_child_reports_exit(self):
        harness = """
        /ros_entrypoint.sh() {
            if [[ $1 == python3 ]]; then echo /joint_command > "$GZ_BRIDGE_ARGS_FILE"; fi
            if [[ $1 == joint-command && $2 == --ros-args ]]; then return 42; fi
            if [[ $1 == ros2 ]]; then sleep 0.5; fi
            return 0
        }
        source "$0"
        """
        result = subprocess.run(
            ["bash", "-c", harness, SIDE / "start.sh"], capture_output=True, text=True,
            env={"PATH": os.defpath, "TMPDIR": self.modules,
                 "GZ_JOINT_MAP": str(ROOT / "test/integration/joints.json"),
                 "GZ_BRIDGE_CONFIG": str(SIDE / "bridge.yaml"),
                 "FASTRTPS_DEFAULT_PROFILES_FILE": str(SIDE / "fastdds.xml")})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unexpected joint node or bridge exit", result.stderr)

    def test_conflicting_command_rules(self):
        rule = yaml.safe_load((SIDE / "bridge.yaml").read_text())[0]
        commands = Path(self.modules) / "commands.json"
        config = Path(self.modules) / "config.yaml"
        for topic, override in [("motor", dict(ros_topic_name="/_gz_joint_test/j0")),
                                ("motor", dict(gz_topic_name="/motor")),
                                ("/motor", dict(gz_topic_name="motor")),
                                ("/motor", dict(gz_topic_name="/motor/")),
                                ("/motor/", dict(gz_topic_name="/motor"))]:
            with self.subTest(topic=topic, override=override):
                command = dict(rule, ros_topic_name="/_gz_joint_test/j0", gz_topic_name=topic)
                commands.write_text(json.dumps([command], ensure_ascii=False), encoding="utf-8")
                config.write_text(yaml.safe_dump([dict(rule, **override)]))
                result = subprocess.run(
                    ["python3", SIDE / "validate.py", config, commands],
                    env=dict(os.environ, PYTHONPATH=self.modules), capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Conflicting joint command bridge rule", result.stderr)

    def test_relative_core_topics(self):
        config = Path(self.modules) / "config.yaml"
        for rule in (
            dict(ros_topic_name="cmd_vel", gz_topic_name="/cmd_vel",
                 ros_type_name="geometry_msgs/msg/Twist", gz_type_name="gz.msgs.Twist"),
            dict(topic_name="clock", ros_type_name="rosgraph_msgs/msg/Clock", gz_type_name="gz.msgs.Clock"),
        ):
            with self.subTest(rule=rule):
                config.write_text(yaml.safe_dump([rule]))
                result = self.invoke(GZ_BRIDGE_CONFIG=str(config))
                self.assertEqual(result.returncode, 0, result.stderr)

                topic = rule.get("ros_topic_name") or rule["topic_name"]
                result = self.invoke(GZ_BRIDGE_CONFIG=str(config),
                                     GZ_ROS_ARGS=f"--ros-args -r __ns:=/bot -r {topic}:=/tf")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stderr, f"ros_io error: topic collision at /tf between /tf and {topic}\n")

    def test_defaults_and_override(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-p qos_overrides./tf_static.publisher.durability:=transient_local", result.stdout)
        for key, value in dict(IDENTITY, ROS_DOMAIN_ID="215", GZ_PARTITION="gazebo_ros_io").items():
            self.assertIn(f"{key}={value}", result.stdout.splitlines())
        with tempfile.NamedTemporaryFile() as config:
            config.write(b"- topic_name: /other\n  ros_type_name: rosgraph_msgs/msg/Clock\n  gz_type_name: gz.msgs.Clock\n")
            config.flush()
            result = self.invoke(**dict(IDENTITY, ROS_AUTOMATIC_DISCOVERY_RANGE="SUBNET"),
                                 FASTRTPS_DEFAULT_PROFILES_FILE=str(SIDE / "fastdds-subnet.xml"),
                                 GZ_BRIDGE_CONFIG=config.name)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET", result.stdout)
            self.assertIn("/ros_entrypoint.sh ros2 run ros_gz_bridge parameter_bridge --ros-args -p config_file:=" + config.name,
                          result.stdout)

    def test_checkout_identity(self):
        for domain in ("1", "73", "101"):
            identity = dict(IDENTITY, ROS_DOMAIN_ID=domain, GZ_PARTITION="gazebo-" + "a" * 24)
            result = self.invoke(**identity)
            self.assertEqual(result.returncode, 0, result.stderr)
            for key, value in identity.items():
                self.assertIn(f"{key}={value}", result.stdout.splitlines())

    def test_fail_closed(self):
        for key, values in {
            "ROS_DOMAIN_ID": ["", "0", "01", "-1", "233", "abc"],
            "GZ_PARTITION": ["", "/", "a//b", "a b", "a~", "@", "a:=b", "default"],
            "GZ_IP": ["", "invalid"],
            "ROS_AUTOMATIC_DISCOVERY_RANGE": ["", "SYSTEM_DEFAULT", "OFF", "subnet"],
            "GZ_BRIDGE_CONFIG": ["", "/missing"],
        }.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    result = self.invoke(**dict(IDENTITY, **{key: value}))
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(key, result.stderr)
        for key in IDENTITY:
            partial = IDENTITY.copy()
            del partial[key]
            self.assertNotEqual(self.invoke(**partial).returncode, 0)

    def test_discovery_overrides(self):
        for key in ("ROS_STATIC_PEERS", "GZ_RELAY", "ROS_DISCOVERY_SERVER", "RMW_IMPLEMENTATION", "ROS_LOCALHOST_ONLY"):
            for identity in ({}, IDENTITY):
                with self.subTest(key=key, identity=identity):
                    result = self.invoke(**identity, **{key: "127.0.0.1"})
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(key, result.stderr)

    def test_shell_setup(self):
        for key, value in IDENTITY.items():
            for shell in ("bash", "sh"):
                with self.subTest(key=key, shell=shell):
                    result = subprocess.run(
                        [shell, "-c", '. "$0"; echo continued', SIDE / "defaults.sh"],
                        env={key: value}, capture_output=True, text=True)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("continued", result.stdout)

    def test_private_network(self):
        compose = yaml.safe_load((ROOT / "test/integration/bridge.compose.yaml").read_text())
        services = compose["services"]
        self.assertNotIn("network_mode", services["sim"])
        for name in ("bridge", "probe"):
            self.assertEqual(services[name]["network_mode"], "service:sim")
        network = compose["networks"]["default"]
        self.assertTrue(network["internal"])
        self.assertEqual(network["labels"]["owner"], "gazebo_ros_io-2")

    def test_profile_range(self):
        for discovery, wrong in (("LOCALHOST", "fastdds-subnet.xml"), ("SUBNET", "fastdds.xml")):
            result = self.invoke(**dict(IDENTITY, ROS_AUTOMATIC_DISCOVERY_RANGE=discovery),
                                 FASTRTPS_DEFAULT_PROFILES_FILE=str(SIDE / wrong))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("FASTRTPS_DEFAULT_PROFILES_FILE", result.stderr)

    def test_profile_required(self):
        with tempfile.NamedTemporaryFile() as profile:
            xml = (SIDE / "fastdds.xml").read_bytes()
            profile.write(xml.replace(b"false", b"true"))
            profile.flush()
            for path in ("", "/missing", profile.name):
                with self.subTest(path=path):
                    result = self.invoke(FASTRTPS_DEFAULT_PROFILES_FILE=path)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("FASTRTPS_DEFAULT_PROFILES_FILE", result.stderr)

    def test_invalid_rules(self):
        valid = yaml.safe_load((SIDE / "bridge.yaml").read_text())[0]
        for rules in ([], {}, [valid, {"topic_name": "/other"}],
                      [dict(valid, publisher_queue=0)], [dict(valid, publisher_queue=True)],
                      [dict(valid, ros_type_name=" ")], [dict(valid, gz_type_name=None)],
                      [dict(valid, gz_type_name="gz.msgs.Image")],
                      [dict(valid, ros_type_name="unknown/msg/Unknown")]):
            with self.subTest(rules=rules), tempfile.NamedTemporaryFile(mode="w") as config:
                yaml.safe_dump(rules, config)
                config.flush()
                result = self.invoke(GZ_BRIDGE_CONFIG=config.name)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("GZ_BRIDGE_CONFIG", result.stderr)

    def test_image(self):
        dockerfile = SIDE / "Dockerfile"
        self.assertTrue(dockerfile.exists())
        source = dockerfile.read_text()
        self.assertNotIn("owner=gazebo_ros_io-2", source)
        runner = (ROOT / "test/integration/run.sh").read_text()
        self.assertIn("docker build --label owner=gazebo_ros_io-2", runner)
        self.assertRegex(source, r"^FROM ros:jazzy-ros-base@sha256:[a-f0-9]{64} AS bridge\n")
        self.assertIn("ros-jazzy-ros-gz-bridge", source)
        self.assertIn('ENTRYPOINT ["bash", "/bridge/start.sh"]', source)
        self.assertIn("FASTRTPS_DEFAULT_PROFILES_FILE=/bridge/fastdds.xml", source)
        for name, addresses in (("fastdds.xml", ["127.0.0.1"]),
                                ("fastdds-subnet.xml", [])):
            profile = ET.parse(SIDE / name)
            self.assertEqual([t.text for t in profile.findall(".//{*}type")], ["UDPv4"])
            self.assertEqual(profile.findtext(".//{*}useBuiltinTransports"), "false")
            allowed = profile.findall(".//{*}interfaceWhiteList/{*}address")
            self.assertEqual([a.text for a in allowed], addresses)
            self.assertIsNone(profile.find("./{*}log"))

    def test_contract(self):
        path = SIDE / "bridge.yaml"
        self.assertTrue(path.exists())
        rules = yaml.safe_load(path.read_text())
        self.assertCountEqual([r["ros_topic_name"] for r in rules], [
            "/clock", "/joint_states", "color/image_raw", "color/camera_info",
            "depth/image_raw", "depth/camera_info", "lidar/scan", "lidar/points", "imu/data", "/tf", "/cmd_vel"])
        for rule in rules:
            self.assertEqual(rule["direction"], "ROS_TO_GZ" if rule["ros_topic_name"] == "/cmd_vel"
                             else "GZ_TO_ROS")


if __name__ == "__main__":
    unittest.main()
