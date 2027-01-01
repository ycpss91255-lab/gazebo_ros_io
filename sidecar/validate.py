import json
import os
import re
import reprlib
import shlex
import sys

import yaml

from ros_gz_bridge.mappings import MAPPINGS

from ros_log import log

supported = {
    (f"{package}/msg/{ros}", f"gz.msgs.{gz}")
    for package, mappings in MAPPINGS.items()
    for ros, gz in mappings
}


CORE = ("/clock", "/joint_states", "/joint_command", "/cmd_vel", "/tf", "/tf_static")
LIDAR = {"LaserScan": "scan", "PointCloud2": "points"}
NAME = r"[A-Za-z_][A-Za-z0-9_]*"
TOPIC = re.compile(rf"/?{NAME}(?:/{NAME})*")


@reprlib.recursive_repr()
def format_frame(value):
    if isinstance(value, str):
        return f"'{value}'"
    if isinstance(value, bytes):
        return f"b'{value.decode('latin-1')}'"
    if isinstance(value, list):
        return "[" + ", ".join(map(format_frame, value)) + "]"
    if isinstance(value, tuple):
        return "(" + ", ".join(map(format_frame, value)) + ")"
    if isinstance(value, set):
        return "{" + ", ".join(map(format_frame, value)) + "}" if value else "set()"
    if isinstance(value, dict):
        entries = (f"{format_frame(k)}: {format_frame(v)}" for k, v in value.items())
        return "{" + ", ".join(entries) + "}"
    return str(value)


def fail(message):
    log(f"error: {message}")
    sys.exit(1)


def configure(rules, value):
    try:
        args = shlex.split(value)
    except ValueError as error:
        fail(f"invalid GZ_ROS_ARGS: {error}")
    if args and (args[0] != "--ros-args" or len(args) % 2 != 1):
        fail("GZ_ROS_ARGS expects --ros-args followed by -r or -p assignments")
    namespace = None
    overrides = {}
    remaps = []
    node = None
    for option, assignment in zip(args[1::2], args[2::2]):
        key, _, target = assignment.partition(":=")
        absolute = target.startswith("/") and TOPIC.fullmatch(target)
        if option == "-r" and key == "__ns" and (absolute or target == "/"):
            if namespace is None:
                namespace = target.rstrip("/")
        elif option == "-r" and key in ("__node", "__name") and re.fullmatch(NAME, target):
            if node is None:
                node = assignment
        elif (option == "-r" and key not in ("__ns", "__node", "__name")
              and TOPIC.fullmatch(key) and TOPIC.fullmatch(target)):
            remaps.append((key, target))
        elif option == "-p" and key.startswith("topics.") and absolute:
            overrides[key.removeprefix("topics.")] = target
        else:
            fail(f"invalid GZ_ROS_ARGS assignment {option} {assignment}")

    def expand(topic):
        return topic if topic.startswith("/") else f"{namespace or ''}/{topic}"

    forwarded = [] if namespace is None else ["-r", "__ns:=" + (namespace or "/")]
    if node:
        forwarded.extend(["-r", node])
    targets = {}
    for key, target in remaps:
        source = expand(key)
        if source not in targets:
            targets[source] = expand(target)
            forwarded.extend(["-r", f"{key}:={target}"])

    def resolve(topic):
        name = expand(topic)
        return targets.get(name, name)

    occupied = {}

    def register(topic, source):
        resolved = resolve(topic)
        if resolved in occupied:
            fail(f"topic collision at {resolved} between {occupied[resolved]} and {source}")
        occupied[resolved] = source

    for source in CORE:
        register(source, source)

    bridge_topics = set(CORE)
    frames = {}
    used = set()
    for rule in rules:
        topic = rule.get("ros_topic_name") or rule.get("topic_name") or rule.get("gz_topic_name")
        frame = rule.get("frame_id")
        if frame is not None:
            if not isinstance(frame, str) or not re.fullmatch(NAME, frame):
                fail(f"invalid sensor frame {format_frame(frame)}")
            kinds = frames.setdefault(frame, set())
            kind = rule["ros_type_name"].split("/")[-1]
            if kind in kinds or (kinds and kinds | {kind} not in (
                    {"Image", "CameraInfo"}, {"LaserScan", "PointCloud2"})):
                fail(f"duplicate sensor frame {frame}")
            kinds.add(kind)
            key = frame
            if kind in LIDAR:
                if frame in overrides:
                    fail(f"use topics.{frame}.scan or topics.{frame}.points for LiDAR {frame}")
                key = f"{frame}.{LIDAR[kind]}"
            if key in overrides:
                used.add(key)
                topic = overrides[key]
                if kind == "CameraInfo":
                    topic = topic.rsplit("/", 1)[0] + "/camera_info"
                rule["ros_topic_name"] = topic
            register(topic, f"{key} ({kind})")
        elif expand(topic) not in bridge_topics:
            bridge_topics.add(expand(topic))
            register(topic, topic)
    unknown = overrides.keys() - used
    if unknown:
        names = ", ".join(f"'{key}'" for key in sorted(unknown))
        fail(f"unknown sensor overrides [{names}]")
    forwarded.extend(["-p", f"qos_overrides.{resolve('/tf_static')}.publisher.durability:=transient_local"])
    return resolve("/joint_command"), forwarded


def nonempty(value):
    return isinstance(value, str) and value.strip()


try:
    with open(sys.argv[1]) as config:
        rules = yaml.safe_load(config)

    if not isinstance(rules, list) or not rules:
        fail("Expected a nonempty list of bridge rules")

    if len(sys.argv) == 3:
        try:
            with open(sys.argv[2], encoding="utf-8") as commands:
                extra = json.load(commands)
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            fail(f"Invalid joint command JSON: {error}")
        if not isinstance(extra, list):
            fail("Expected a list of joint command bridge rules")
        command_names = {rule["ros_topic_name"].strip("/") for rule in extra}
        command_names.add("joint_command")
        topics = {rule["gz_topic_name"].strip("/") for rule in extra}
        for rule in rules:
            if not isinstance(rule, dict):
                fail("Expected a bridge rule mapping")
            ros = rule.get("ros_topic_name") or rule.get("topic_name") or rule.get("gz_topic_name")
            gz = rule.get("gz_topic_name") or rule.get("topic_name") or ros
            if not nonempty(ros) or not isinstance(gz, str) or not gz:
                fail("Invalid bridge topic")
            if ros.strip("/") in command_names or gz.strip("/") in topics:
                fail(f"Conflicting joint command bridge rule: {format_frame(rule)}")
        rules.extend(extra)

    for index, rule in enumerate(rules, 1):
        if not isinstance(rule, dict):
            fail(f"Expected a mapping for rule {index}")
        for field in ("ros_type_name", "gz_type_name"):
            if not nonempty(rule.get(field)):
                fail(f"Missing {field} in rule {index}")
        topic_fields = ("topic_name", "ros_topic_name", "gz_topic_name")
        if any(key in rule and not isinstance(rule[key], str) for key in topic_fields):
            fail("Invalid bridge topic")
        if not any(nonempty(rule.get(key)) for key in topic_fields):
            fail(f"Missing topic name in rule {index}")
        if "publisher_queue" in rule:
            depth = rule["publisher_queue"]
            if type(depth) is not int or depth <= 0:
                fail(f"Invalid publisher_queue in rule {index}")
        pair = rule["ros_type_name"], rule["gz_type_name"]
        if pair not in supported:
            fail(f"Unsupported type pair in rule {index}: {format_frame(pair)}")

    joint_topic, forwarded = configure(rules, os.getenv("GZ_ROS_ARGS", ""))
    if "GZ_BRIDGE_ARGS_FILE" in os.environ:
        with open(os.environ["GZ_BRIDGE_ARGS_FILE"], "w") as output:
            print(joint_topic, file=output)
            output.writelines(arg + "\n" for arg in forwarded)

    if len(sys.argv) == 3 or os.getenv("GZ_ROS_ARGS"):
        bridge = json.dumps(rules, ensure_ascii=False, indent=2)
        print(re.sub(r"[\x7f-\x9f\u2028\u2029\ufffe\uffff]", lambda m: f"\\u{ord(m[0]):04x}", bridge))
except Exception:
    fail("Missing or invalid GZ_BRIDGE_CONFIG")
