import time

import rclpy
from geometry_msgs.msg import Twist
from rclpy.qos import qos_profile_sensor_data
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import CameraInfo, Image, Imu, JointState, LaserScan, PointCloud2
from tf2_msgs.msg import TFMessage


topics = {"/clock": Clock, "/joint_states": JointState, "/tf": TFMessage, "/tf_static": TFMessage,
          "/camera/image": Image, "/camera/camera_info": CameraInfo,
          "/depth": Image, "/depth/camera_info": CameraInfo,
          "/points": PointCloud2, "/scan": LaserScan, "/imu": Imu}


def main(report_rates=True):
    rclpy.init()
    node = rclpy.create_node("layer_probe")
    expected = {("/tf", "robot/arm"), ("/tf_static", "robot/base"), ("/tf", "robot/odom_base")}
    frames = {}
    seen = {}
    counts = dict.fromkeys(topics, 0)
    window = 10
    window_end = None

    def receive(topic, msg):
        if window_end is not None and time.monotonic() <= window_end:
            counts[topic] += 1
        if topic in ("/tf", "/tf_static"):
            for transform in msg.transforms:
                key = topic, transform.child_frame_id
                if key not in frames:
                    print(f"{topic} child={transform.child_frame_id}")
                frames[key] = transform
        seen[topic] = msg

    for topic, kind in topics.items():
        node.create_subscription(kind, topic, lambda msg, t=topic: receive(t, msg),
                                 qos_profile_sensor_data)
    arm = node.create_publisher(JointState, "/joint_command", 1)
    base = node.create_publisher(Twist, "/cmd_vel", 1)
    twist = Twist()
    twist.linear.x = 0.5
    initial = None
    deadline = time.monotonic() + 90
    while topics.keys() != seen.keys() or expected - frames.keys():
        if time.monotonic() >= deadline:
            raise AssertionError(f"Timed out waiting for {topics.keys() - seen.keys()}, transforms "
                                 f"{expected - frames.keys()}, received {list(frames)}")
        rclpy.spin_once(node, timeout_sec=0.05)

    window_end = time.monotonic() + window
    moved = False
    while time.monotonic() < deadline:
        state = seen["/joint_states"]
        angle = state.position[state.name.index("hinge")]
        x = frames["/tf", "robot/odom_base"].transform.translation.x
        distance = min(seen["/scan"].ranges)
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
    if moved and not report_rates:
        return
    while time.monotonic() < window_end:
        rclpy.spin_once(node, timeout_sec=0.05)
    for topic, count in counts.items():
        print(f"{topic} messages={count} rate={count / window:.2f} Hz over {window:.2f} s")
    if not moved:
        raise AssertionError(f"Missing {topics.keys() - seen.keys()}, initial {initial}")


if __name__ == "__main__":
    main()
