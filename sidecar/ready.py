import json
import math
import os
from pathlib import Path
import tempfile
import time


def snapshot(root, session, timeout):
    if not session or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("Require a fresh GZ_IO_SESSION and positive finite GZ_IO_TIMEOUT")
    deadline = time.monotonic() + timeout
    marker = root / "ready"
    while time.monotonic() < deadline:
        try:
            before = marker.read_bytes()
            ready = json.loads(before)
            run = json.loads((root / "run.json").read_text())
            if (run["session"] == session and ready["api_version"] == 1
                    and ready["run_id"] and ready["run_id"] == run["run_id"]):
                bridge = (root / "bridge.yaml").read_text()
                joints = (root / "joints.json").read_text()
                if marker.read_bytes() == before:
                    return run["identity"], bridge, joints
        except FileNotFoundError:
            pass
        time.sleep(0.05)
    raise TimeoutError(f"No complete matching GZ_IO run in {root} after {timeout}s")


def main():
    env = os.environ.copy()
    root = Path(env.pop("GZ_IO_DIR"))
    identity, bridge, joints = snapshot(root, env.get("GZ_IO_SESSION"), float(env.get("GZ_IO_TIMEOUT", 60)))
    for key in ("ROS_DOMAIN_ID", "ROS_AUTOMATIC_DISCOVERY_RANGE", "GZ_IP", "GZ_PARTITION"):
        if key in env and env[key] != identity.get(key):
            raise ValueError(f"Conflicting GZ_IO identity for {key}")
        if key in identity:
            env[key] = identity[key]
    directory = Path(tempfile.mkdtemp())
    config = directory / "bridge.yaml"
    config.write_text(bridge)
    env["GZ_BRIDGE_CONFIG"] = str(config)
    env.pop("GZ_JOINT_MAP", None)
    if json.loads(joints) != []:
        path = directory / "joints.json"
        path.write_text(joints)
        env["GZ_JOINT_MAP"] = str(path)
    os.execve("/bin/bash", ["bash", "/bridge/start.sh"], env)


if __name__ == "__main__":
    main()
