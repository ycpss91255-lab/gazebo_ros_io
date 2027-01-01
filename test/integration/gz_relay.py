import argparse
from contextlib import ExitStack
from functools import cache
from ipaddress import IPv4Address
import json
import os
from pathlib import Path
import random
from shlex import quote
import signal
import subprocess
import uuid

from cross_host import SIDECAR, networks


SIM = "ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d"
REVISION = "9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298"
OWNER = "gazebo_ros_io-35"
LABELS = f"--label ws=gazebo_ws --label owner={OWNER}"
PUBLISH = """
import sys
import time
from gz.transport13 import Node
from gz.msgs10.clock_pb2 import Clock
from gz.msgs10.twist_pb2 import Twist

node = Node()
velocity = node.advertise('/cmd_vel', Twist)
clock = node.advertise('/clock', Clock)
cmd = Twist()
cmd.linear.x = int(sys.argv[1])
stamp = Clock()
stamp.sim.sec = int(sys.argv[2])
for i in range(150):
    if not velocity.publish(cmd) or not clock.publish(stamp):
        raise RuntimeError('publish failed')
    time.sleep(0.1)
"""


class Host:
    def __init__(self, dest):
        self.prefix = ["ssh", "-o", "BatchMode=yes", dest] if dest else []

    def run(self, command, data=b"", private=False):
        args = [*self.prefix, command] if self.prefix else ["bash", "-ec", command]
        result = subprocess.run(args, input=data, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL if private else None)
        if result.returncode:
            if private:
                raise RuntimeError("Relay publisher failed")
            result.check_returncode()
        return result.stdout.decode().strip()

    @cache
    def address(self):
        value = self.run("""ip -4 route show default | awk 'NR==1 {
            for(i=1;i<NF;i++) if ($i=="src") print $(i+1)
        }'""")
        try:
            return IPv4Address(value)
        except ValueError:
            raise RuntimeError("Missing default IPv4 route source") from None


def check(sim, client, args, directory, discovery):
    session = uuid.uuid4().hex
    name = f"{OWNER}-{session}"
    bridge = name + "-bridge"
    network, shared = networks(discovery, name)
    identity = (f"-e GZ_PARTITION={session} -e GZ_IP=127.0.0.1 "
                f"-e ROS_DOMAIN_ID={random.randrange(1, 102)} -e ROS_AUTOMATIC_DISCOVERY_RANGE={discovery}")
    run = f"docker run --rm --init {LABELS} --label session={session}"
    common = f"{run} -d {identity} -e GZ_IO_DIR=/io -e GZ_IO_SESSION={session}"
    io = f"{directory}/{session}"
    print(f"Checking {discovery}", flush=True)
    with ExitStack() as stack:
        sim.run(f"mkdir -m 777 {io}")
        cleanup = (f'ids=$(docker ps -aq --filter label=owner={OWNER} --filter label=session={session}) && '
                   '{ test -z "$ids" || docker rm -f $ids; }')
        stack.callback(sim.run, cleanup)
        if not args.local:
            stack.callback(client.run, cleanup)
        sim.run(f'{common} --name {name} --network {network} -e LIBGL_ALWAYS_SOFTWARE=1 '
                f'-v "{io}:/io" -v "{directory}:/fixture:ro" {quote(args.layer)} '
                'bash /fixture/script/run_scene.sh /fixture/layer.sdf')
        sim.run(f'{common} --name {bridge} --network {shared} --ipc=none --user 1000:1000 '
                f'-e HOME=/tmp -v "{io}:/io:ro" {quote(args.sidecar)}')
        sim.run(f"""docker exec -d {name} bash -ec 'exec gz topic -e -t /clock >/tmp/clock' &&
docker exec -d {name} bash -ec 'exec gz topic -e -t /cmd_vel >/tmp/cmd' &&
docker exec -d {bridge} bash -ec '. /opt/ros/jazzy/setup.bash
exec ros2 topic echo /clock rosgraph_msgs/msg/Clock --field clock.sec --qos-reliability best_effort >/tmp/ros' &&
docker exec {bridge} timeout 90 bash -ec 'until test -s /tmp/ros && grep -Eq "^[0-9]{{1,6}}$" /tmp/ros; do sleep 1; done' &&
docker exec {name} timeout 30 bash -ec 'until grep -q "sim {{" /tmp/clock; do sleep 1; done'""")
        if args.local:
            probe = Path(__file__).with_name("ros_client.py").read_bytes()
            clients = [("host", "visible")] if discovery == "SUBNET" else [
                ("host", "isolated"), ("bridge", "isolated"), (shared, "visible")]
            for index, (net, expected) in enumerate(clients):
                print(f"{discovery} ROS client network={net} expected={expected}", flush=True)
                sim.run(f"{run} --name {name}-client-{index} -i {identity} --network {net} "
                        f"--ipc=none {quote(args.sidecar)} python3 - {expected}", probe)
        outside = (f'import os\nos.environ.update(GZ_IP="{client.address()}", '
                   f'GZ_RELAY="{sim.address()}")\n' + PUBLISH)
        client.run(f"{run} --name {name}-outside -i --network host --log-driver none "
                   f"-e GZ_PARTITION={session} {quote(args.injector)} python3 - 111 111111111",
                   outside.encode(), private=True)
        sim.run(f"docker exec -i {name} python3 - 222 222222222", PUBLISH.encode())
        for marker in (222, 111):
            stamp = str(marker) * 3
            counts = sim.run(f"""docker exec {name} awk '$1=="x:" && $2=={marker} {{n++}} END {{print n+0}}' /tmp/cmd &&
docker exec {name} awk '$1=="sec:" && $2=={stamp} {{n++}} END {{print n+0}}' /tmp/clock &&
docker exec {bridge} awk '$1=={stamp} {{n++}} END {{print n+0}}' /tmp/ros""")
            cmd, clock, ros = map(int, counts.split())
            print(f"{discovery} {marker=} gz_cmd={cmd} gz_clock={clock} ros_clock={ros}", flush=True)
            positive = marker == 222 or discovery == "SUBNET"
            if any((count > 0) != positive for count in (cmd, clock, ros)):
                raise RuntimeError(f"Unexpected {discovery} delivery for {marker}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sim", nargs="?")
    parser.add_argument("client", nargs="?")
    parser.add_argument("--local", action="store_true")
    parser.add_argument("--sim-image", default=os.getenv("GZ_IMAGE", SIM))
    parser.add_argument("--layer", required=True, help="Local rc4 layer image on the simulator host")
    parser.add_argument("--sidecar", default=SIDECAR)
    parser.add_argument("--injector", default=SIM)
    args = parser.parse_args()
    if args.local:
        if args.sim or args.client:
            parser.error("--local takes no SSH destinations")
    elif not args.client or args.sim == args.client:
        parser.error("Provide two distinct SSH destinations")
    if not os.getenv("GZ_SOURCE"):
        parser.error("Set GZ_SOURCE to a Git checkout containing the pinned rc4 commit")
    sim, client = Host(args.sim), Host(args.client)
    if not args.local and sim.address() == client.address():
        parser.error("Hosts must have distinct default route addresses")
    if args.sim_image.partition("@")[2] != SIM.partition("@")[2]:
        parser.error("Expected the pinned rc4 simulator digest")
    base = quote(args.sim_image)
    layers = sim.run(f"docker image inspect --format '{{{{json .RootFS.Layers}}}}' {base} 2>/dev/null || "
                     f"docker buildx imagetools inspect --format '{{{{json .Image.RootFS.DiffIDs}}}}' {base}")
    actual = sim.run(f"docker image inspect --format '{{{{json .RootFS.Layers}}}}' {quote(args.layer)}")
    expected = json.loads(layers)
    if not expected or json.loads(actual)[:-1] != expected:
        parser.error("Layer must be built on the pinned rc4 simulator")
    with ExitStack() as stack:
        directory = f'$HOME/gazebo_ws_jobs/{OWNER}/{uuid.uuid4().hex}'
        sim.run(f'mkdir -pm 755 "{directory}"')
        stack.callback(sim.run, f'rm -rf "{directory}"')
        source = os.environ["GZ_SOURCE"]
        for repo, revision, paths, strip in (
            (source, REVISION, ["framework", "script"], 0),
            (Path(__file__).resolve().parents[2], "HEAD", ["test/integration/layer.sdf"], 2),
        ):
            data = subprocess.check_output(["git", "-C", repo, "archive", revision, *paths])
            sim.run(f'tar xf - -C "{directory}" --strip-components={strip}', data)
        for discovery in ("SUBNET", "LOCALHOST"):
            check(sim, client, args, directory, discovery)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    main()
