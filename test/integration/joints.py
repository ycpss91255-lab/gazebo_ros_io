import math
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState


rclpy.init()
node = rclpy.create_node("joint_probe")
publisher = node.create_publisher(JointState, "/joint_command", 1)
samples = []


def measure(msg):
    arm, wheel, hub = (msg.name.index(key) for key in ("arm", "wheel", "hub"))
    samples.append((msg.position[arm], msg.velocity[wheel], msg.velocity[hub]))


node.create_subscription(JointState, "/joint_states", measure, qos_profile_sensor_data)


def wait(description, predicate, command=None):
    deadline = time.monotonic() + 45
    next_send = 0
    samples.clear()
    while time.monotonic() < deadline:
        if command and time.monotonic() >= next_send:
            publisher.publish(command)
            next_send = time.monotonic() + 0.05
        rclpy.spin_once(node, timeout_sec=0.1)
        if samples and predicate(*samples[-1]):
            print(description, samples[-1])
            return samples[-1]
    raise RuntimeError(f"{description} timed out, last samples {samples[-3:]}")


wait("initial rest", lambda *v: all(abs(x) < 0.001 for x in v))
wait("velocity only", lambda p, v, w: abs(v + 2) < 0.05,
     JointState(name=["wheel"], velocity=[-2.0]))
publisher.publish(JointState(name=["arm"], velocity=[1.0]))
n = math.nan
mixed = JointState(name=["hub", "arm", "wheel"], position=[n, 0.75, n],
                   velocity=[n, n, 1.5], effort=[2.0, n, n])
_, _, start = wait("positive torque", lambda p, v, w: w > 0.1, mixed)
wait("target, speed and acceleration",
     lambda p, v, w: abs(p - 0.75) < 0.002 and abs(v - 1.5) < 0.05 and w > start + 0.5, mixed)
rclpy.shutdown()
