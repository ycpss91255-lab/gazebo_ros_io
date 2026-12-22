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
    with open(sys.argv[2]) as commands:
        extra = yaml.safe_load(commands)
    topics = {rule["gz_topic_name"] for rule in extra}
    for rule in rules:
        if not isinstance(rule, dict):
            sys.exit("Expected a bridge rule mapping")
        ros = rule.get("ros_topic_name") or rule.get("topic_name") or rule.get("gz_topic_name")
        gz = rule.get("gz_topic_name") or rule.get("topic_name") or ros
        if not nonempty(ros) or not nonempty(gz):
            sys.exit("Invalid bridge topic")
        if ros.strip("/").split("/")[0] == "joint_command" or "/" + gz.lstrip("/") in topics:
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
    pair = rule["ros_type_name"], rule["gz_type_name"]
    if pair not in supported:
        sys.exit(f"Unsupported type pair in rule {index}: {pair}")

if len(sys.argv) == 3:
    yaml.safe_dump(rules, sys.stdout)
