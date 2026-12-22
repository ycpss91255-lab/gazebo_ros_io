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
