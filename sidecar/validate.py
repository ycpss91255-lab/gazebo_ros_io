import json
import re
import sys

import yaml

from ros_gz_bridge.mappings import MAPPINGS

supported = {
    (f"{package}/msg/{ros}", f"gz.msgs.{gz}")
    for package, mappings in MAPPINGS.items()
    for ros, gz in mappings
}


def nonempty(value):
    return isinstance(value, str) and value.strip()


with open(sys.argv[1]) as config:
    rules = yaml.safe_load(config)

if not isinstance(rules, list) or not rules:
    sys.exit("Expected a nonempty list of bridge rules")

if len(sys.argv) == 3:
    try:
        with open(sys.argv[2], encoding="utf-8") as commands:
            extra = json.load(commands)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        sys.exit(f"Invalid joint command JSON: {error}")
    if not isinstance(extra, list):
        sys.exit("Expected a list of joint command bridge rules")
    topics = {rule["gz_topic_name"].strip("/") for rule in extra}
    for rule in rules:
        if not isinstance(rule, dict):
            sys.exit("Expected a bridge rule mapping")
        ros = rule.get("ros_topic_name") or rule.get("topic_name") or rule.get("gz_topic_name")
        gz = rule.get("gz_topic_name") or rule.get("topic_name") or ros
        if not nonempty(ros) or not isinstance(gz, str) or not gz:
            sys.exit("Invalid bridge topic")
        if ros.strip("/").split("/")[0] == "joint_command" or gz.strip("/") in topics:
            sys.exit(f"Conflicting joint command bridge rule: {rule}")
    rules.extend(extra)

for index, rule in enumerate(rules, 1):
    if not isinstance(rule, dict):
        sys.exit(f"Expected a mapping for rule {index}")
    for field in ("ros_type_name", "gz_type_name"):
        if not nonempty(rule.get(field)):
            sys.exit(f"Missing {field} in rule {index}")
    if not any(nonempty(rule.get(key)) for key in ("topic_name", "ros_topic_name", "gz_topic_name")):
        sys.exit(f"Missing topic name in rule {index}")
    if "publisher_queue" in rule:
        depth = rule["publisher_queue"]
        if type(depth) is not int or depth <= 0:
            sys.exit(f"Invalid publisher_queue in rule {index}")
    pair = rule["ros_type_name"], rule["gz_type_name"]
    if pair not in supported:
        sys.exit(f"Unsupported type pair in rule {index}: {pair}")

if len(sys.argv) == 3:
    bridge = json.dumps(rules, ensure_ascii=False, indent=2)
    print(re.sub(r"[\x7f-\x9f\u2028\u2029\ufffe\uffff]", lambda m: f"\\u{ord(m[0]):04x}", bridge))
