import sys
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import JointState


def main(visible):
    rclpy.init()
    node = rclpy.create_node("namespace_client")
    topics = {"/clock": Clock, "/joint_states": JointState}
    received = set()
    for topic, kind in topics.items():
        node.create_subscription(kind, topic, lambda msg, t=topic: received.add(t),
                                 qos_profile_sensor_data)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=0.1)
        if visible:
            if received == topics.keys():
                break
        elif received or any(node.count_publishers(t) for t in topics):
            raise RuntimeError("Host discovered a simulator publisher or received data")
    else:
        if visible:
            raise TimeoutError(f"Missing samples on {topics.keys() - received}")
    rclpy.shutdown()


if __name__ == "__main__":
    main(sys.argv[1] == "visible")
