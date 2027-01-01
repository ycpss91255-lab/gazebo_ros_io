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

    def test_failed_child_reports_exit(self):
        harness = """
        /ros_entrypoint.sh() {
            if [[ $1 == joint-command && $# == 1 ]]; then return 42; fi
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
        for topic, override in [("motor", dict(ros_topic_name="/joint_command/j0")),
                                ("motor", dict(gz_topic_name="/motor")),
                                ("/motor", dict(gz_topic_name="motor")),
                                ("/motor", dict(gz_topic_name="/motor/")),
                                ("/motor/", dict(gz_topic_name="/motor"))]:
            with self.subTest(topic=topic, override=override):
                command = dict(rule, ros_topic_name="/joint_command/j0", gz_topic_name=topic)
                commands.write_text(json.dumps([command], ensure_ascii=False), encoding="utf-8")
                config.write_text(yaml.safe_dump([dict(rule, **override)]))
                result = subprocess.run(
                    ["python3", SIDE / "validate.py", config, commands],
                    env=dict(os.environ, PYTHONPATH=self.modules), capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Conflicting joint command bridge rule", result.stderr)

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
            "/clock", "/joint_states", "/camera/image", "/camera/camera_info",
            "/depth", "/scan", "/points", "/imu", "/tf", "/cmd_vel"])
        for rule in rules:
            self.assertEqual(rule["direction"], "ROS_TO_GZ" if rule["ros_topic_name"] == "/cmd_vel"
                             else "GZ_TO_ROS")


if __name__ == "__main__":
    unittest.main()
