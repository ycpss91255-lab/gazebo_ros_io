import select
import sys
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data

import layer_probe


LEGACY = {"/color/image_raw": "/camera/image", "/color/camera_info": "/camera/camera_info",
          "/depth/image_raw": "/depth", "/lidar/points": "/points", "/lidar/scan": "/scan", "/imu/data": "/imu"}


def vacant(node):
    end = time.monotonic() + 5
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
        names = {name for name, _ in node.get_topic_names_and_types()}
        if names - {"/rosout", "/parameter_events"} or len(node.get_node_names()) > 1:
            raise RuntimeError("Domain in use")
    print("vacant")


def observe(node, witness):
    seen = set()
    for topic, kind in layer_probe.topics.items():
        node.create_subscription(kind, LEGACY.get(topic, topic), lambda msg, t=topic: seen.add(t),
                                 qos_profile_sensor_data)
    if not witness:
        print("listening")
    start = time.monotonic()
    while time.monotonic() - start < 100:
        rclpy.spin_once(node, timeout_sec=0.05)
        if witness:
            if seen == layer_probe.topics.keys() and time.monotonic() - start >= 8:
                print("live")
                return
        elif seen:
            raise RuntimeError(f"Isolation failed on {seen}")
        elif select.select([sys.stdin], [], [], 0)[0]:
            if sys.stdin.readline() != "stop\n":
                raise RuntimeError("Lost controller")
            print("quiet")
            return
    raise TimeoutError(f"Observation incomplete, received {seen}")


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "positive":
        layer_probe.main(report_rates=False, aliases=LEGACY, legacy=True)
        print("moved")
    else:
        rclpy.init()
        probe = rclpy.create_node("cross_probe")
        if mode == "vacant":
            vacant(probe)
        elif mode in ("witness", "localhost", "different"):
            observe(probe, mode == "witness")
        else:
            raise ValueError(mode)
        rclpy.shutdown()
