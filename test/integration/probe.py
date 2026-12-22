import math
import os
import struct
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, LaserScan, PointCloud2
from tf2_msgs.msg import TFMessage


def main():
    domain = int(os.environ["ROS_DOMAIN_ID"])
    rclpy.init()
    other = Context()
    other.init(domain_id=domain + 1)
    control = rclpy.create_node("control")
    isolated = rclpy.create_node("isolated", context=other)
    assert control.context.get_domain_id() == domain
    assert isolated.context.get_domain_id() == domain + 1
    positive = SingleThreadedExecutor()
    negative = SingleThreadedExecutor(context=other)
    positive.add_node(control)
    negative.add_node(isolated)
    seen = set()
    position = None
    clock = None

    def observe(topic, msg):
        nonlocal clock, position
        if topic == "/clock":
            clock = (msg.clock.sec, msg.clock.nanosec)
        elif topic == "/joint_states":
            assert "hinge" in msg.name and msg.position
        elif topic == "/tf":
            for transform in msg.transforms:
                if transform.child_frame_id == "robot":
                    position = transform.transform.translation.x
            if position is None:
                return
        elif topic == "/scan":
            assert msg.ranges
        elif topic == "/camera/camera_info":
            assert msg.width and msg.height
        elif topic == "/imu":
            assert msg.header.frame_id
        elif topic not in seen:
            endian = ">" if msg.is_bigendian else "<"
            if topic == "/camera/image":
                assert msg.encoding == "rgb8" and len(msg.data) == msg.height * msg.step
                assert len(set(msg.data)) > 2, set(msg.data)
                offset = msg.height // 2 * msg.step + msg.width // 2 * 3
                red, green, blue = msg.data[offset:offset + 3]
                assert red > max(green, blue), (red, green, blue)
            elif topic == "/depth":
                assert msg.encoding == "32FC1"
                offset = msg.height // 2 * msg.step + msg.width // 2 * 4
                depth = struct.unpack_from(endian + "f", msg.data, offset)[0]
                assert 3.8 < depth < 4.1, depth
            else:
                assert msg.width and len(msg.data) == msg.height * msg.row_step
                offsets = {field.name: field.offset for field in msg.fields}
                point = [struct.unpack_from(endian + "f", msg.data,
                                            msg.width // 2 * msg.point_step + offsets[axis])[0]
                         for axis in "xyz"]
                assert 3.8 < math.dist(point, (0, 0, 0)) < 4.1, point
        if topic not in seen:
            print("Received", topic, flush=True)
            seen.add(topic)

    def leaked(topic):
        raise AssertionError(f"{topic} reached domain {domain + 1}")

    topics = {"/clock": Clock, "/joint_states": JointState, "/tf": TFMessage,
              "/camera/image": Image, "/camera/camera_info": CameraInfo,
              "/depth": Image, "/points": PointCloud2, "/scan": LaserScan, "/imu": Imu}
    for topic, kind in topics.items():
        control.create_subscription(kind, topic, lambda msg, t=topic: observe(t, msg),
                                    qos_profile_sensor_data)
        isolated.create_subscription(kind, topic, lambda msg, t=topic: leaked(t),
                                     qos_profile_sensor_data)
    publisher = control.create_publisher(Twist, "/cmd_vel", 1)
    command = Twist()
    command.linear.x = 0.5
    deadline = time.monotonic() + 90
    start = None
    next_publish = 0
    while time.monotonic() < deadline:
        positive.spin_once(timeout_sec=0.02)
        negative.spin_once(timeout_sec=0.001)
        if seen != topics.keys() or not publisher.get_subscription_count():
            continue
        if start is None:
            start = time.monotonic()
            baseline = position
            initial_clock = clock
        if time.monotonic() >= next_publish:
            publisher.publish(command)
            next_publish = time.monotonic() + 0.05
        if time.monotonic() - start > 5 and position > baseline + 0.1 and clock > initial_clock:
            print(f"/cmd_vel moved robot from {baseline} to {position} m")
            print(f"/clock active on {domain}, silent on {domain + 1}")
            return
    raise AssertionError(f"Missing {topics.keys() - seen}, /cmd_vel readers "
                         f"{publisher.get_subscription_count()}, last x {position}")


if __name__ == "__main__":
    main()
