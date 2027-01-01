from collections import Counter
import json
import logging
import re
import subprocess


TOPICS = {
    "clock": ("Clock", "/clock", "rosgraph_msgs/msg/Clock"),
    "joint_state": ("Model", "/joint_states", "sensor_msgs/msg/JointState"),
    "rgb": ("Image", "image_raw", "sensor_msgs/msg/Image"),
    "depth": ("Image", "image_raw", "sensor_msgs/msg/Image"),
    "camera_info": ("CameraInfo", "camera_info", "sensor_msgs/msg/CameraInfo"),
    "imu": ("IMU", "data", "sensor_msgs/msg/Imu"),
    "lidar_2d": ("LaserScan", "scan", "sensor_msgs/msg/LaserScan"),
    "lidar_3d": ("LaserScan", "points", "sensor_msgs/msg/PointCloud2"),
    "tf": ("Pose_V", "/tf", "tf2_msgs/msg/TFMessage"),
    "cmd_vel": ("Twist", "/cmd_vel", "geometry_msgs/msg/Twist"),
}
IDENTITY = ("ROS_DOMAIN_ID", "ROS_AUTOMATIC_DISCOVERY_RANGE", "GZ_IP", "GZ_PARTITION")


def set_lidar_rate(topic, env):
    service = topic.rstrip("/") + "/set_rate"
    result = subprocess.run(
        ["gz", "service", "-s", service, "--reqtype", "gz.msgs.Double", "--reptype", "gz.msgs.Empty",
         "--timeout", "10000", "--req", "data: 10"],
        env=env, capture_output=True, text=True, timeout=15, check=True)
    if result.stdout.strip() or result.stderr.strip():
        raise RuntimeError(f"{service}: {result.stdout} {result.stderr}")


def plugin(world, model_name, config):
    version = config["api_version"]
    if type(version) is not int or version != 1:
        raise ValueError(f"Unsupported GZ_IO api_version {version!r}")
    sensors = config["sensors"]
    counts = Counter(s.kind for s in sensors)
    cameras = [s for s in sensors if s.kind in ("rgb", "depth")]
    camera_names = {s.name for s in cameras}
    frames = {}
    default_lidars = []
    skipped = Counter()
    cameras = iter(cameras)
    rules, joints = [], []
    names, topics, ros_names = set(), set(), set()
    for s in sensors:
        if s.kind != "joint_command" and s.kind not in TOPICS:
            logging.getLogger(__name__).warning("Skipping unknown sensor kind %r", s.kind)
            if s.name not in camera_names:
                skipped[s.name] += 1
            continue
        if s.kind == "camera_info" and skipped[s.name]:
            skipped[s.name] -= 1
            continue
        topic = s.topic
        if s.kind == "lidar_3d":
            topic += "/points"
        if (topic in ("", "/") or len(topic.encode("utf-8")) > 65535
                or any(token in topic for token in (" ", "~", "//", "@", ":="))
                or topic.strip("/") in topics):
            raise ValueError(f"Duplicate or invalid Gazebo topic {topic!r}")
        topics.add(topic.strip("/"))
        if s.kind == "joint_command":
            if s.message != "Double" or s.mode not in ("position", "velocity", "effort"):
                raise ValueError(f"Unsupported joint_command {s!r}")
            if not s.name or s.name in names or not s.name.isprintable() or re.search(r"\s", s.name):
                raise ValueError(f"Duplicate or invalid joint {s.name!r}")
            names.add(s.name)
            joints.append(dict(name=s.name, mode=s.mode, topic=topic))
            continue
        if s.kind == "tf" and s.message == "Pose":
            logging.getLogger(__name__).warning(
                "Skipping TF on %s: Pose cannot produce TFMessage. Set use_pose_vector_msg=true on PosePublisher.",
                topic)
            continue
        if s.message != TOPICS[s.kind][0]:
            raise ValueError(f"Unsupported sensor {s.kind} ({s.message})")
        message, ros, ros_type = TOPICS[s.kind]
        if s.kind == "lidar_3d":
            message = "PointCloudPacked"
        sensor = not ros.startswith("/")
        if sensor:
            if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", s.name) or s.name == "joint_command":
                raise ValueError(f"Invalid sensor name {s.name!r}")
            if s.kind == "camera_info":
                camera = next(cameras, None)
                if camera is None or camera.name != s.name:
                    raise ValueError(f"Unmatched camera_info {s.name!r}")
            elif s.name in frames:
                previous = frames[s.name]
                if ({previous.kind, s.kind} != {"lidar_2d", "lidar_3d"} or previous.topic != s.topic):
                    raise ValueError(f"Duplicate frame_id {s.name}")
            else:
                frames[s.name] = s
            if s.kind == "lidar_2d" and getattr(s, "rate", None) == 0:
                default_lidars.append(topic)
            ros = f"{s.name}/{ros}"
        elif s.kind == "tf":
            if topic.endswith("_static"):
                ros = "/tf_static"
        elif counts[s.kind] > 1:
            if not re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", s.name) or s.name == "joint_command":
                raise ValueError(f"Invalid ROS namespace {s.name!r}")
            ros = "/" + s.name + ros
        if s.kind != "tf" and ros in ros_names:
            raise ValueError(f"Duplicate ROS topic {ros}")
        ros_names.add(ros)
        rule = dict(ros_topic_name=ros, gz_topic_name=topic, ros_type_name=ros_type,
                    gz_type_name="gz.msgs." + message,
                    direction="ROS_TO_GZ" if s.kind == "cmd_vel" else "GZ_TO_ROS")
        if sensor:
            rule.update(frame_id=s.name, publisher_queue=10)
        if s.kind in ("clock", "joint_state"):
            rule["publisher_queue"] = 1
        rules.append(rule)
    if not rules:
        raise ValueError("Empty bridge")
    env = config["env"]
    for topic in default_lidars:
        set_lidar_rate(topic, env)
    manifest = dict(run_id=config["directory"].name, session=env.get("GZ_IO_SESSION"),
                    identity={key: env[key] for key in IDENTITY if key in env})
    write = config["write_io_file"]
    bridge = json.dumps(rules, indent=2, ensure_ascii=False)
    bridge = re.sub(r"[\x7f-\x9f\u2028\u2029\ufffe\uffff]", lambda m: f"\\u{ord(m[0]):04x}", bridge)
    write("bridge.yaml", bridge)
    write("joints.json", json.dumps(joints))
    write("run.json", json.dumps(manifest))
    config["mark_ready"]()
