import os
import statistics
import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.qos import DurabilityPolicy, qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, LaserScan, PointCloud2
from tf2_msgs.msg import TFMessage


topics = {"/clock": Clock, "/joint_states": JointState, "/tf": TFMessage, "/tf_static": TFMessage,
          "/color/image_raw": Image, "/color/camera_info": CameraInfo,
          "/depth/image_raw": Image, "/depth/camera_info": CameraInfo,
          "/lidar/points": PointCloud2, "/lidar/scan": LaserScan, "/imu/data": Imu}


def main(report_rates=True, aliases=None, legacy=False, bridge_name=None):
    aliases = aliases or {}
    rclpy.init()
    node = rclpy.create_node("layer_probe")
    expected = {("/tf", "robot/arm"), ("/tf_static", "robot/base"), ("/tf", "robot/odom_base")}
    frames = {}
    seen = {}
    counts = dict.fromkeys(topics, 0)
    stamps = {"/lidar/scan": [], "/lidar/points": []}
    window = 10
    window_end = None

    def receive(topic, msg):
        if not legacy and topic.count("/") == 2:
            assert msg.header.frame_id == topic.split("/")[1], (topic, msg.header.frame_id)
            if topic.endswith("/image_raw"):
                assert msg.encoding == ("rgb8" if topic.startswith("/color/") else "32FC1"), msg.encoding
        if window_end is not None and time.monotonic() <= window_end:
            counts[topic] += 1
            if not legacy and topic in stamps:
                stamp = msg.header.stamp
                stamps[topic].append(stamp.sec * 1_000_000_000 + stamp.nanosec)
        if topic in ("/tf", "/tf_static"):
            for transform in msg.transforms:
                key = topic, transform.child_frame_id
                if key not in frames:
                    print(f"{topic} child={transform.child_frame_id}")
                frames[key] = transform
        seen[topic] = msg

    for topic, kind in topics.items():
        node.create_subscription(kind, aliases.get(topic, topic), lambda msg, t=topic: receive(t, msg),
                                 qos_profile_sensor_data)
    arm = node.create_publisher(JointState, aliases.get("/joint_command", "/joint_command"), 1)
    base = node.create_publisher(Twist, aliases.get("/cmd_vel", "/cmd_vel"), 1)
    twist = Twist()
    twist.linear.x = 0.5
    initial = None
    deadline = time.monotonic() + 90
    while topics.keys() != seen.keys() or expected - frames.keys():
        if time.monotonic() >= deadline:
            raise AssertionError(f"Timed out waiting for {topics.keys() - seen.keys()}, transforms "
                                 f"{expected - frames.keys()}, received {list(frames)}")
        rclpy.spin_once(node, timeout_sec=0.05)

    if aliases and not legacy:
        clocks = node.get_publishers_info_by_topic(aliases.get("/clock", "/clock"))
        if bridge_name:
            assert clocks and all(info.node_name == bridge_name for info in clocks), clocks
        static = node.get_publishers_info_by_topic(aliases.get("/tf_static", "/tf_static"))
        assert static and all(info.qos_profile.durability == DurabilityPolicy.TRANSIENT_LOCAL
                              for info in static), static
    window_end = time.monotonic() + window
    moved = False
    while time.monotonic() < deadline:
        state = seen["/joint_states"]
        angle = state.position[state.name.index("hinge")]
        x = frames["/tf", "robot/odom_base"].transform.translation.x
        distance = min(seen["/lidar/scan"].ranges)
        if initial is None:
            initial = angle, x, distance
            next_send = 0
        if time.monotonic() >= next_send:
            arm.publish(JointState(name=["hinge"], velocity=[1.0]))
            base.publish(twist)
            next_send = time.monotonic() + 0.05
        if angle > initial[0] + 0.2 and x > initial[1] + 0.1 and 0 < distance < initial[2] - 0.08:
            print(f"hinge, odometry and wall range changed from {initial} to {(angle, x, distance)}")
            moved = True
            break
        rclpy.spin_once(node, timeout_sec=0.05)
    if not report_rates:
        assert moved, initial
        return
    while time.monotonic() < window_end:
        rclpy.spin_once(node, timeout_sec=0.05)
    for topic, count in counts.items():
        print(f"{aliases.get(topic, topic)} messages={count} rate={count / window:.2f} Hz over {window:.2f} s")
    for topic, times in stamps.items():
        assert len(times) >= 5, (topic, len(times))
        period = statistics.median(b - a for a, b in zip(times, times[1:]))
        print(f"{aliases.get(topic, topic)} median simulation delta {period} ns")
        assert abs(period - 100_000_000) <= 1_000_000, period
    if not moved:
        raise AssertionError(f"Missing {topics.keys() - seen.keys()}, initial {initial}")


if __name__ == "__main__":
    aliases = {}
    args = os.getenv("TEST_SENSOR_ARGS", "")
    if "__node:=x" in args:
        aliases = {"/cmd_vel": "/robot1/cmd_vel", "/joint_command": "/robot1/joint_command",
                   "/clock": "/sim/clock", "/joint_states": "/r1/joint_states",
                   "/tf": "/r1/tf", "/tf_static": "/r1/tf_static",
                   "/lidar/scan": "/s", "/lidar/points": "/p"}
    elif args:
        aliases = {t: "/bot" + t for t in topics if t.count("/") == 2}
        if "__name:=x" in args:
            aliases.update({"/color/image_raw": "/feed", "/color/camera_info": "/cam/camera_info",
                            "/imu/data": "/bot/gyro"})
    main(aliases=aliases, bridge_name="x" if ":=x" in args else None)
