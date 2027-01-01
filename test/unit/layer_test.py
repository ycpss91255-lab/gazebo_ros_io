import io
import runpy
import sys
from contextlib import redirect_stdout
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import yaml

from layer.gz_ros_io import plugin
from sidecar.ready import main, snapshot


def sensor(kind, message, topic="/gz", name="front", mode=None):
    return SimpleNamespace(**locals())


class LayerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.env = dict(GZ_IO_SESSION="fresh", ROS_DOMAIN_ID="113", GZ_IP="127.0.0.1",
                        GZ_PARTITION="test", ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST")
        self.files = {}
        self.config = dict(api_version=1, directory=Path("scene"), env=self.env,
                           write_io_file=self.files.__setitem__,
                           mark_ready=lambda: self.files.update(ready='{"api_version":1,"run_id":"scene"}'))

    def publish(self, *sensors):
        plugin("world", "robot", dict(self.config, sensors=[sensor("clock", "Clock", "/clock"), *sensors]))
        self.assertEqual(list(self.files)[-1], "ready")
        for name, data in self.files.items():
            (self.root / name).write_text(data)
        return json.loads(self.files["bridge.yaml"])

    def test_contract(self):
        rules = self.publish(sensor("joint_command", "Double", "/arm", "arm", "effort"),
                             sensor("cmd_vel", "Twist"), sensor("lidar_2d", "LaserScan", "/ray"),
                             sensor("lidar_3d", "LaserScan", "/ray"))
        self.assertEqual([r["ros_topic_name"] for r in rules], ["/clock", "/cmd_vel", "front/scan", "front/points"])
        self.assertEqual(rules[1]["direction"], "ROS_TO_GZ")
        self.assertEqual(rules[-1]["gz_topic_name"], "/ray/points")
        self.assertEqual(rules[-1]["gz_type_name"], "gz.msgs.PointCloudPacked")
        self.assertEqual(json.loads(self.files["joints.json"]), [dict(name="arm", mode="effort", topic="/arm")])
        identity, bridge, joints = snapshot(self.root, "fresh", 1)
        self.assertEqual(identity["ROS_DOMAIN_ID"], "113")
        self.assertEqual(bridge, self.files["bridge.yaml"])
        self.assertEqual(joints, self.files["joints.json"])

    def test_multiple(self):
        rules = self.publish(sensor("rgb", "Image"), sensor("rgb", "Image", "/rear", "rear"))
        self.assertEqual([r["ros_topic_name"] for r in rules[1:]], ["front/image_raw", "rear/image_raw"])
        self.assertEqual(json.loads(self.files["joints.json"]), [])

    def test_camera_families(self):
        for names in [("front",), ("front", "rear")]:
            cameras = [sensor("rgb", "Image", "/" + name, name) for name in names]
            cameras.append(sensor("depth", "Image", "/range", "range"))
            infos = [sensor("camera_info", "CameraInfo", c.topic + "/info", c.name) for c in cameras]
            rules = self.publish(*cameras, *infos)
            self.assertEqual([r["ros_topic_name"] for r in rules[1:]],
                             [c.name + "/" + suffix for suffix in ("image_raw", "camera_info") for c in cameras])

    def test_sensor_frames(self):
        rules = self.publish(sensor("imu", "IMU", "/raw", "_gyro"),
                             sensor("rgb", "Image"), sensor("camera_info", "CameraInfo", "/info"),
                             sensor("lidar_2d", "LaserScan", "/ray", "top"),
                             sensor("lidar_3d", "LaserScan", "/ray", "top"))
        self.assertEqual([r.get("frame_id") for r in rules], [None, "_gyro", "front", "front", "top", "top"])
        self.assertEqual(rules[1]["ros_topic_name"], "_gyro/data")
        self.assertTrue(all(r["publisher_queue"] == 10 for r in rules[1:]))

    def test_invalid_single_name(self):
        for name in ("", "9eye", "a/b", "a-b", "眼", "joint_command"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.publish(sensor("imu", "IMU", name=name))

    def test_duplicate_frame(self):
        for other in ("imu", "depth"):
            with self.subTest(other=other), self.assertRaises(ValueError):
                self.publish(sensor("rgb", "Image"), sensor(other, "IMU" if other == "imu" else "Image", "/b"))

    def test_lidar_rate(self):
        for rate in (0, 17):
            ray = sensor("lidar_2d", "LaserScan", "/ray")
            ray.rate = rate
            with patch("subprocess.run", return_value=SimpleNamespace(stdout="", stderr="", returncode=0)) as run:
                self.publish(ray)
                if rate:
                    run.assert_not_called()
                else:
                    run.assert_called_once()
                    self.assertIn("/ray/set_rate", run.call_args.args[0])
                    self.assertIn("data: 10", run.call_args.args[0])

    def test_custom_pose_topics(self):
        for dynamic, static in [("/robot.v2/links", "/robot.v2/links_static"),
                                ("/links", "/links_static"), ("/links", "/links/_static")]:
            with self.subTest(dynamic=dynamic, static=static):
                rules = self.publish(sensor("tf", "Pose_V", dynamic), sensor("tf", "Pose_V", static))
                self.assertEqual([(r["gz_topic_name"], r["ros_topic_name"]) for r in rules[1:]],
                                 [(dynamic, "/tf"), (static, "/tf_static")])

    def test_gazebo_topics(self):
        for topic in ["", "/", "a b", "a~", "a//b", "a@", "a:=", "腕" * 21845 + "x"]:
            with self.subTest(topic=topic[:10]), self.assertRaisesRegex(ValueError, "Gazebo topic"):
                self.publish(sensor("imu", "IMU", topic))
        for topic in ["腕" * 21845, "imu!", "/trailing/"]:
            self.assertEqual(self.publish(sensor("imu", "IMU", topic))[1]["gz_topic_name"], topic)

    def test_custom_topics_through_sidecar(self):
        for command_topic in ["arm.v2", "arm\x85v2", "arm\x80v2"]:
            with self.subTest(command_topic=command_topic):
                self.check_custom_topics(command_topic)

    def check_custom_topics(self, command_topic):
        topic = '/腕.🤖\xa0\x85\u2028/"#:\\'
        rules = self.publish(sensor("tf", "Pose_V", topic), sensor("imu", "IMU", "\t"),
                             sensor("joint_command", "Double", command_topic, mode="velocity"))
        _, bridge, joints = snapshot(self.root, "fresh", 1)
        self.assertEqual(yaml.safe_load(bridge), rules)
        command = dict(ros_topic_name="/_gz_joint_test/j0", gz_topic_name=json.loads(joints)[0]["topic"],
                       ros_type_name="std_msgs/msg/Float64", gz_type_name="gz.msgs.Double")
        self.assertEqual(command["gz_topic_name"], command_topic)
        commands = self.root / "commands.json"
        commands.write_text(json.dumps([command], ensure_ascii=False), encoding="utf-8")
        mappings = dict(rosgraph_msgs=[("Clock", "Clock")], sensor_msgs=[("Imu", "IMU")],
                        tf2_msgs=[("TFMessage", "Pose_V")], std_msgs=[("Float64", "Double")])
        output = io.StringIO()
        with patch.dict(sys.modules, {"ros_gz_bridge.mappings": SimpleNamespace(MAPPINGS=mappings)}), \
                patch.object(sys, "argv", ["validate", self.root / "bridge.yaml", commands]), \
                redirect_stdout(output):
            with patch.object(sys, "path", ["sidecar", *sys.path]):
                runpy.run_path("sidecar/validate.py")
        self.assertEqual(yaml.safe_load(output.getvalue()), rules + [command])
        self.assertIn("\xa0", output.getvalue())
        self.assertIn(r"\u0085", output.getvalue())

    def test_tf_sources(self):
        rules = self.publish(sensor("tf", "Pose_V", "/robot/tf", "robot"),
                             sensor("tf", "Pose_V", "/robot/pose", "robot"),
                             sensor("tf", "Pose_V", "/robot/pose_static", "robot"),
                             sensor("tf", "Pose_V", "/other/tf", "other"),
                             sensor("tf", "Pose_V", "/other/pose_static", "other"))
        self.assertEqual([r["ros_topic_name"] for r in rules[1:]],
                         ["/tf", "/tf", "/tf_static", "/tf", "/tf_static"])
        self.assertTrue(all(r["ros_type_name"] == "tf2_msgs/msg/TFMessage" for r in rules[1:]))

    def test_scalar_tf_warns_without_changing_outputs(self):
        known = [sensor("tf", "Pose_V", "/robot/tf"),
                 sensor("joint_command", "Double", "/arm", mode="velocity")]
        self.publish(*known)
        expected = self.files.copy()
        self.files.clear()
        with self.assertLogs("layer.gz_ros_io", level="WARNING") as logs:
            self.publish(sensor("tf", "Pose", "/robot/pose"), *known)
        self.assertEqual(self.files, expected)
        self.assertIn("/robot/pose", logs.output[0])
        self.assertIn("use_pose_vector_msg", logs.output[0])

    def test_unknown_kind_warns_without_changing_outputs(self):
        known = [sensor("imu", "IMU"), sensor("joint_command", "Double", "/arm", mode="velocity")]
        self.publish(*known)
        expected = self.files.copy()
        self.files.clear()
        with self.assertLogs("layer.gz_ros_io", level="WARNING") as logs:
            self.publish(sensor("future_sensor", "Image"), *known)
        self.assertIn("future_sensor", logs.output[0])
        self.assertEqual(self.files, expected)

    def test_unknown_camera_skips_its_calibration(self):
        thermal = sensor("thermal", "Image", "/thermal", "t")
        info = sensor("camera_info", "CameraInfo", "/thermal/info", "t")
        rgb = sensor("rgb", "Image", "/rgb")
        calibration = sensor("camera_info", "CameraInfo", "/rgb/info")
        for cameras, infos in [([], []), ([rgb], [calibration])]:
            with self.subTest(cameras=cameras):
                self.files.clear()
                self.publish(*cameras, *infos)
                expected = self.files.copy()
                self.files.clear()
                with self.assertLogs("layer.gz_ros_io", level="WARNING") as logs:
                    self.publish(thermal, *cameras, info, *infos)
                self.assertIn("thermal", logs.output[0])
                self.assertEqual(self.files, expected)
        with self.assertRaisesRegex(ValueError, "Unmatched camera_info"):
            self.publish(info)

    def test_unknown_sensor_preserves_known_camera_info(self):
        rgb = sensor("rgb", "Image", "/rgb")
        info = sensor("camera_info", "CameraInfo", "/rgb/info")
        expected = self.publish(rgb, info)
        thermal = sensor("thermal", "Image", "/thermal", "t")
        calibration = sensor("camera_info", "CameraInfo", "/thermal/info", "t")
        radar = sensor("radar", "Radar", "/radar", "r")
        for sensors in [(rgb, thermal, info, calibration), (rgb, radar, info)]:
            with self.subTest(kind=sensors[1].kind), self.assertLogs("layer.gz_ros_io", level="WARNING"):
                self.files.clear()
                self.assertEqual(self.publish(*sensors), expected)

    def test_unknown_camera_cannot_hide_extra_camera_info(self):
        rgb = sensor("rgb", "Image", "/rgb")
        thermal = sensor("thermal", "Image", "/thermal")
        info = sensor("camera_info", "CameraInfo", "/rgb/info")
        extra = sensor("camera_info", "CameraInfo", "/thermal/info")
        for cameras in [(rgb, thermal), (thermal,)]:
            with self.subTest(cameras=cameras), self.assertLogs("layer.gz_ros_io", level="WARNING"):
                self.files.clear()
                with self.assertRaisesRegex(ValueError, "Unmatched camera_info"):
                    self.publish(*cameras, info, extra)
                self.assertFalse(self.files)

    def test_reject(self):
        joint = sensor("joint_command", "Double", mode="velocity")
        for entries in [[sensor("joint_command", "Double", mode="torque")],
                        [sensor("joint_command", "Double", name="a\x00", mode="effort")],
                        [sensor("imu", "IMU", "/invalid@")],
                        [sensor("imu", "IMU", name="1"), sensor("imu", "IMU", "/rear")],
                        [sensor("tf", "Pose_V"), sensor("tf", "Pose_V")],
                        [sensor("imu", "IMU", "clock")],
                        [sensor("imu", "IMU", "/clock/")],
                        [sensor("tf", "Unknown")],
                        [sensor("joint_command", "Actuators", mode="velocity")],
                        [joint, sensor("joint_command", "Double", name="b", mode="position")],
                        [joint, sensor("joint_command", "Double", "/b", mode="position")],
                        [sensor("imu", "IMU"), sensor("imu", "IMU", "/b")]]:
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.publish(*entries)
            self.assertFalse(self.files)
        self.config["api_version"] = 2
        with self.assertRaises(ValueError):
            self.publish()
        self.assertFalse(self.files)

    def test_stale(self):
        self.publish()
        with self.assertRaises(TimeoutError):
            snapshot(self.root, "different", 0.01)
        (self.root / "ready").write_text('{"api_version":1,"run_id":"other"}')
        with self.assertRaises(TimeoutError):
            snapshot(self.root, "fresh", 0.01)

    def test_marker_changes_during_read(self):
        self.publish()
        original = Path.read_text

        def replace_marker(path):
            if path.name == "joints.json":
                (self.root / "ready").write_text('{"api_version":1,"run_id":"next"}')
            return original(path)

        with patch.object(Path, "read_text", replace_marker), self.assertRaises(TimeoutError):
            snapshot(self.root, "fresh", 0.02)

    def test_bridge_only_replaces_old_overrides(self):
        self.publish()
        env = dict(GZ_IO_DIR=str(self.root), GZ_IO_SESSION="fresh", ROS_DOMAIN_ID="", GZ_JOINT_MAP="old",
                   GZ_BRIDGE_CONFIG="old")
        with patch.dict("os.environ", env, clear=True), patch("os.execve") as execute, \
                patch("tempfile.mkdtemp", return_value=str(self.root)):
            main()
        actual = execute.call_args.args[2]
        self.assertNotIn("GZ_JOINT_MAP", actual)
        self.assertNotIn("GZ_IO_DIR", actual)
        self.assertEqual(actual["ROS_DOMAIN_ID"], "113")
        self.assertEqual(Path(actual["GZ_BRIDGE_CONFIG"]).read_text(), self.files["bridge.yaml"])

    def test_empty_bridge(self):
        with self.assertRaisesRegex(ValueError, "Empty bridge"):
            plugin("world", "robot", dict(self.config, sensors=[]))
        self.assertFalse(self.files)

    def test_required_session(self):
        del self.env["GZ_IO_SESSION"]
        self.publish()
        with self.assertRaisesRegex(ValueError, "GZ_IO_SESSION"):
            snapshot(self.root, None, 1)

    def test_marker_version(self):
        self.publish()
        (self.root / "ready").write_text('{"api_version":2,"run_id":"scene"}')
        with self.assertRaises(TimeoutError):
            snapshot(self.root, "fresh", 0.01)

    def test_empty_timeout(self):
        self.publish()
        env = dict(GZ_IO_DIR=str(self.root), GZ_IO_SESSION="fresh", GZ_IO_TIMEOUT="")
        with patch.dict("os.environ", env, clear=True), redirect_stdout(io.StringIO()):
            main(identity_only=True)

    def test_timeout_bounds(self):
        self.publish()
        for timeout in [0, -1, float("nan"), float("inf")]:
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                snapshot(self.root, "fresh", timeout)

    def test_identity_conflict(self):
        self.publish()
        env = dict(GZ_IO_DIR=str(self.root), GZ_IO_SESSION="fresh", ROS_DOMAIN_ID="114")
        with patch.dict("os.environ", env, clear=True), patch("os.execve") as execute, \
                patch("tempfile.mkdtemp", return_value=str(self.root)):
            with self.assertRaisesRegex(ValueError, "ROS_DOMAIN_ID"):
                main()
            execute.assert_not_called()

    def test_sidecar_identity_missing_from_sim(self):
        self.env.clear()
        self.env["GZ_IO_SESSION"] = "fresh"
        self.publish()
        env = dict(GZ_IO_DIR=str(self.root), GZ_IO_SESSION="fresh")
        for key, value in (("ROS_DOMAIN_ID", "82"), ("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST"),
                           ("GZ_PARTITION", "other"), ("GZ_IP", "127.0.0.1")):
            with self.subTest(key=key), patch.dict("os.environ", {**env, key: value}, clear=True):
                with self.assertRaisesRegex(ValueError, f"Conflicting GZ_IO identity for {key}"):
                    main(identity_only=True)
        with patch.dict("os.environ", dict(env, GZ_PARTITION=""), clear=True), redirect_stdout(io.StringIO()) as out:
            main(identity_only=True)
        self.assertEqual(out.getvalue(), "")

    def test_joint_map_handoff(self):
        self.publish(sensor("joint_command", "Double", mode="position"))
        env = dict(GZ_IO_DIR=str(self.root), GZ_IO_SESSION="fresh", GZ_JOINT_MAP="old")
        target = self.root / "private"
        target.mkdir()
        with patch.dict("os.environ", env, clear=True), patch("os.execve") as execute, \
                patch("tempfile.mkdtemp", return_value=str(target)):
            main()
        actual = execute.call_args.args[2]
        self.assertEqual(Path(actual["GZ_JOINT_MAP"]).read_text(), self.files["joints.json"])


class ProbeTest(unittest.TestCase):
    def run_probe(self, moving, ready_at=5, missing=None, bad_encoding=None):
        ros = MagicMock()
        node = ros.create_node.return_value
        callbacks = {}

        def subscribe(kind, topic, callback, qos):
            callbacks[topic] = callback

        node.create_subscription.side_effect = subscribe
        seconds = 0

        def spin(node, timeout_sec):
            nonlocal seconds
            seconds += 1
            self.assertLessEqual(seconds, 120)
            delta = int(moving and seconds > ready_at)
            transform = SimpleNamespace(translation=SimpleNamespace(x=delta))
            arm = SimpleNamespace(child_frame_id="robot/arm")
            base = SimpleNamespace(child_frame_id="robot/base")
            odom = SimpleNamespace(child_frame_id="robot/odom_base", transform=transform)
            messages = {
                "/joint_states": SimpleNamespace(name=["hinge"], position=[delta]),
                "/tf": SimpleNamespace(transforms=[odom] if missing == "arm" else [arm, odom]),
                "/tf_static": SimpleNamespace(transforms=[] if missing == "base" else [base]),
                "/lidar/scan": SimpleNamespace(ranges=[3 - delta]),
            }
            for topic, callback in callbacks.items():
                if topic != "/imu/data" or seconds >= ready_at:
                    msg = messages.get(topic)
                    if topic.count("/") == 2:
                        msg = msg or SimpleNamespace()
                        stamp = SimpleNamespace(sec=0, nanosec=seconds * 100_000_000)
                        msg.header = SimpleNamespace(frame_id=topic.split("/")[1], stamp=stamp)
                        msg.encoding = "rgb8" if topic.startswith("/color/") else "32FC1"
                        if topic == bad_encoding:
                            msg.encoding = "mono8"
                    callback(msg)
            callbacks["/clock"](None)

        ros.spin_once.side_effect = spin
        modules = {name: MagicMock() for name in ("geometry_msgs.msg", "rclpy.qos", "rosgraph_msgs.msg",
                                                 "sensor_msgs.msg", "tf2_msgs.msg")}
        modules["rclpy"] = ros
        probe = Path(__file__).resolve().parents[1] / "integration/layer_probe.py"
        with patch.dict(sys.modules, modules), redirect_stdout(self.output):
            main = runpy.run_path(str(probe))["main"]
            with patch("time.monotonic", lambda: seconds):
                main()

    def setUp(self):
        self.output = io.StringIO()

    def assert_topic_stats(self):
        lines = self.output.getvalue().splitlines()
        self.assertIn("/clock messages=20 rate=2.00 Hz over 10.00 s", lines)
        for topic in ("/joint_states", "/tf", "/tf_static", "/color/image_raw", "/color/camera_info", "/depth/image_raw",
                      "/depth/camera_info", "/lidar/points", "/lidar/scan", "/imu/data"):
            self.assertIn(f"{topic} messages=10 rate=1.00 Hz over 10.00 s", lines)

    def test_encoding(self):
        for topic in ("/color/image_raw", "/depth/image_raw"):
            with self.subTest(topic=topic), self.assertRaisesRegex(AssertionError, "mono8"):
                self.run_probe(True, bad_encoding=topic)

    def test_topic_counts_and_rates(self):
        self.run_probe(True)
        self.assert_topic_stats()

    def test_stationary_robot_fails_with_all_topics(self):
        with self.assertRaisesRegex(AssertionError, "Missing set.*, initial"):
            self.run_probe(False)
        self.assert_topic_stats()

    def test_missing_pose_frames_fail_even_with_odometry(self):
        for frame in ("arm", "base"):
            with self.subTest(frame=frame), self.assertRaisesRegex(AssertionError, "robot/" + frame):
                self.run_probe(True, missing=frame)

    def test_missing_topic_times_out(self):
        with self.assertRaisesRegex(AssertionError, "Timed out.*/imu"):
            self.run_probe(False, ready_at=999)
