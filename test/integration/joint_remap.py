import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState


rclpy.init()
node = rclpy.create_node("joint_remap_probe")
positions = {}
publishers = {}
for robot in ("r1", "r2"):
    publishers[robot] = node.create_publisher(JointState, f"/{robot}/joint_command", 1)

    def measure(msg, name=robot):
        positions[name] = msg.position[msg.name.index("arm")]

    node.create_subscription(JointState, f"/{robot}/joint_states", measure, qos_profile_sensor_data)


def move(active, target, other, expected):
    deadline = time.monotonic() + 45
    next_send = 0
    settled = None
    positions.clear()
    while time.monotonic() < deadline:
        if time.monotonic() >= next_send:
            publishers[active].publish(JointState(name=["arm"], position=[target]))
            next_send = time.monotonic() + 0.05
        rclpy.spin_once(node, timeout_sec=0.05)
        if other in positions and abs(positions[other] - expected) > 0.01:
            raise RuntimeError(f"{active} command moved {other}: {positions}")
        if len(positions) == 2 and abs(positions[active] - target) < 0.002:
            if settled is None:
                settled = time.monotonic()
            elif time.monotonic() - settled >= 1:
                print(active, positions)
                return
        else:
            settled = None
    raise RuntimeError(f"{active} timed out: {positions}")


move("r1", 0.75, "r2", 0.0)
move("r2", -0.75, "r1", 0.75)
rclpy.shutdown()
