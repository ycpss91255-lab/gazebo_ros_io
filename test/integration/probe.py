import math
import os
import statistics
import struct
import sys
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.context import Context
from rclpy.executors import SingleThreadedExecutor
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, LaserScan, PointCloud2
from tf2_msgs.msg import TFMessage


PHYSICS_STEP_NS = 1_000_000
EXPECTED_PERIOD_NS = {
    "/clock": PHYSICS_STEP_NS,
    "/joint_states": PHYSICS_STEP_NS,
    "/color/image_raw": 1e9 / 10,
    "/color/camera_info": 1e9 / 10,
    "/depth/camera_info": 1e9 / 10,
    "/depth/image_raw": 1e9 / 10,
    "/lidar/scan": 1e9 / 10,
    "/lidar/points": 1e9 / 10,
    "/imu/data": 1e9 / 30,
}
MIN_SAMPLES = 5


def check_rate(topic, stamps):
    assert len(stamps) >= MIN_SAMPLES, f"{topic}: got {len(stamps)} stamps, need {MIN_SAMPLES}"
    deltas = [b - a for a, b in zip(stamps, stamps[1:])]
    expected = EXPECTED_PERIOD_NS[topic]
    core = topic in ("/clock", "/joint_states")
    measure = min if core else statistics.median
    tolerance = 0 if core else PHYSICS_STEP_NS
    period = measure(deltas)
    print(f"{topic}: {len(stamps)} stamps, {measure.__name__} simulation delta {period} ns, "
          f"expected {expected:g} ± {tolerance} ns")
    assert abs(period - expected) <= tolerance, f"{topic}: unexpected simulation period {period} ns"


def publish_mujoco():
    rclpy.init()
    node = rclpy.create_node("mujoco_fixture")
    clocks = node.create_publisher(Clock, "/clock", 1)
    joints = node.create_publisher(JointState, "/joint_states", 1)
    clock = Clock()
    clock.clock.sec = -1
    while rclpy.ok():
        clocks.publish(clock)
        joints.publish(JointState(name=["mujoco_fixture"], position=[0.0]))
        time.sleep(0.1)


def main():
    peer = int(os.environ["MUJOCO_DOMAIN"])
    peer_seen = set()
    domain = int(os.environ["ROS_DOMAIN_ID"])
    rclpy.init()
    other = Context()
    other.init(domain_id=peer)
    control = rclpy.create_node("control")
    isolated = rclpy.create_node("isolated", context=other)
    assert control.context.get_domain_id() == domain
    assert isolated.context.get_domain_id() == peer
    positive = SingleThreadedExecutor()
    negative = SingleThreadedExecutor(context=other)
    positive.add_node(control)
    negative.add_node(isolated)
    stamps = {topic: [] for topic in EXPECTED_PERIOD_NS}
    seen = set()
    position = None
    clock = None

    def observe(topic, msg):
        nonlocal clock, position
        if topic in stamps and topic not in ("/clock", "/joint_states"):
            assert msg.header.frame_id == topic.split("/")[1], (topic, msg.header.frame_id)
        if topic == "/clock":
            assert msg.clock.sec >= 0, "MuJoCo clock reached Gazebo"
            clock = (msg.clock.sec, msg.clock.nanosec)
        elif topic == "/joint_states":
            assert "hinge" in msg.name and msg.position
        elif topic == "/tf":
            for transform in msg.transforms:
                if transform.child_frame_id == "robot":
                    position = transform.transform.translation.x
            if position is None:
                return
        elif topic == "/lidar/scan":
            assert msg.ranges
        elif topic.endswith("/camera_info"):
            assert msg.width and msg.height
        elif topic == "/imu/data":
            assert msg.header.frame_id
        elif topic not in seen:
            endian = ">" if msg.is_bigendian else "<"
            if topic == "/color/image_raw":
                assert msg.encoding == "rgb8" and len(msg.data) == msg.height * msg.step
                assert len(set(msg.data)) > 2, set(msg.data)
                offset = msg.height // 2 * msg.step + msg.width // 2 * 3
                red, green, blue = msg.data[offset:offset + 3]
                assert red > max(green, blue), (red, green, blue)
            elif topic == "/depth/image_raw":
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
        if topic in stamps:
            stamp = msg.clock if topic == "/clock" else msg.header.stamp
            stamps[topic].append(stamp.sec * 1_000_000_000 + stamp.nanosec)
        if topic not in seen:
            print("Received", topic, flush=True)
            seen.add(topic)

    def observe_peer(topic, msg):
        if topic == "/clock" and msg.clock.sec == -1:
            peer_seen.add(topic)
        elif topic == "/joint_states" and msg.name == ["mujoco_fixture"]:
            peer_seen.add(topic)
        else:
            raise AssertionError(f"Gazebo {topic} reached MuJoCo domain {peer}")

    topics = {"/clock": Clock, "/joint_states": JointState, "/tf": TFMessage,
              "/color/image_raw": Image, "/color/camera_info": CameraInfo,
              "/depth/image_raw": Image, "/depth/camera_info": CameraInfo,
              "/lidar/points": PointCloud2, "/lidar/scan": LaserScan, "/imu/data": Imu}
    for topic, kind in topics.items():
        control.create_subscription(kind, topic, lambda msg, t=topic: observe(t, msg),
                                    qos_profile_sensor_data)
        isolated.create_subscription(kind, topic, lambda msg, t=topic: observe_peer(t, msg),
                                     qos_profile_sensor_data)
    publisher = control.create_publisher(Twist, "/cmd_vel", 1)
    command = Twist()
    command.linear.x = 0.5
    deadline = time.monotonic() + 90
    start = None
    next_publish = 0
    while time.monotonic() < deadline:
        positive.spin_once(timeout_sec=0.02)
        negative.spin_once(timeout_sec=0.0)
        if len(peer_seen) != 2 or seen != topics.keys() or not publisher.get_subscription_count():
            continue
        if start is None:
            start = time.monotonic()
            baseline = position
            initial_clock = clock
        if time.monotonic() >= next_publish:
            publisher.publish(command)
            next_publish = time.monotonic() + 0.05
        if time.monotonic() - start > 5 and position > baseline + 0.1 and clock > initial_clock:
            if any(len(samples) < MIN_SAMPLES for samples in stamps.values()):
                continue
            for topic, samples in stamps.items():
                check_rate(topic, samples)
            print(f"/cmd_vel moved robot from {baseline} to {position} m")
            print(f"/clock and /joint_states isolated between {domain} and {peer}")
            return
    for topic, samples in stamps.items():
        if len(samples) < MIN_SAMPLES:
            check_rate(topic, samples)
    raise AssertionError(f"MuJoCo received {peer_seen}. Missing {topics.keys() - seen}, /cmd_vel readers "
                         f"{publisher.get_subscription_count()}, last x {position}")


if __name__ == "__main__":
    if sys.argv[1:] == ["publish"]:
        publish_mujoco()
    else:
        main()
