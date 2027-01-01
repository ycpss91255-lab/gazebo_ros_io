import os
import socket
import subprocess
import sys
import time

from geometry_msgs.msg import Twist, Vector3
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from std_msgs.msg import Float64


mode = sys.argv[1]
outside = sys.argv[2] == "outside"
if outside:
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    os.environ["ROS_STATIC_PEERS"] = sys.argv[3]
else:
    echo = subprocess.Popen(["ros2", "run", "ros_gz_bridge", "parameter_bridge",
                             "/cmd_vel@geometry_msgs/msg/Twist[gz.msgs.Twist",
                             "--ros-args", "-r", "/cmd_vel:=/echo"])

rclpy.init()
node = rclpy.create_node("outside" if outside else "local")
drive = node.create_publisher(Twist, "/cmd_vel", 10)
joint = node.create_publisher(JointState, "/joint_command", 10)
velocity = set()
position = set()
node.create_subscription(Twist, "/echo", lambda msg: velocity.add(msg.linear.x), qos_profile_sensor_data)


def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.02)


def send(value):
    drive.publish(Twist(linear=Vector3(x=value)))
    joint.publish(JointState(name=["arm"], position=[value]))
    spin(0.1)


def synchronize():
    if outside:
        with socket.create_server(("", 5000)) as server:
            server.settimeout(30)
            conn, _ = server.accept()
            conn.close()
    else:
        deadline = time.monotonic() + 30
        while True:
            try:
                with socket.create_connection((sys.argv[3], 5000), timeout=5):
                    return
            except ConnectionRefusedError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)


synchronize()
spin(4)
for topic, types in node.get_topic_names_and_types():
    if topic.startswith("/_gz_joint_") and topic.endswith("/j0") and "std_msgs/msg/Float64" in types:
        node.create_subscription(Float64, topic, lambda msg: position.add(msg.data), 100)
spin(1)
for sequence in range(1, 51):
    send(float(-sequence if outside else sequence))
spin(3)
rclpy.shutdown()
if not outside:
    echo.terminate()
    echo.wait(timeout=5)
passed = True
for topic, seen in (("/cmd_vel", velocity), ("/joint_command", position)):
    local = len({x for x in seen if x > 0})
    remote = len({x for x in seen if x < 0})
    print(mode, "outside" if outside else "inside", topic,
          f"local={local}/50 external={remote}/50")
    if mode == "LOCALHOST":
        passed &= remote == 0 and (local == 0 if outside else local == 50)
    else:
        passed &= local > 0 and remote > 0
if not passed:
    raise RuntimeError("Unexpected delivery")
