import argparse
from contextlib import ExitStack
import os
from pathlib import Path
import random
import signal
import socket
import subprocess
import uuid


LAYER = "ghcr.io/ycpss91255-lab/gazebo_ros_io:v0.1.0-rc2@sha256:8b0216da55c3bd8966ba2e3c76660303b4ec7928a30004a5c12c4c79564dffb2"
SIDECAR = "ghcr.io/ycpss91255-lab/gazebo_ros_io-sidecar:v0.1.0-rc2@sha256:862ef93eab1828bdb4c2986dc7725366b1477e5924071ed429e9aa0ce0e1e0a4"
SOURCE = "https://codeload.github.com/ycpss91255-lab/gazebo/tar.gz/9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298"
HERE = Path(__file__).resolve().parent


def networks(discovery, name):
    if discovery == "SUBNET":
        return "host", "host"
    return "bridge", f"container:{name}"


class Host:
    def __init__(self, dest, session, stack):
        self.ssh = ["ssh", "-o", "BatchMode=yes", dest]
        self.directory = f"~/gazebo_ws_jobs/gazebo_ros_io-29/{session}"
        self.label = f"session={session}"
        subprocess.run([*self.ssh, f"mkdir -p -m 700 {self.directory}"], check=True)
        stack.callback(self.cleanup)
        self.run("mkdir fixture && tar xf - -C fixture", archive(HERE, "layer_probe.py", "cross_probe.py", "layer.sdf"))

    def command(self, cmd):
        return [*self.ssh, f"cd {self.directory} && {cmd}"]

    def run(self, cmd, data=b""):
        return subprocess.run(self.command(cmd), input=data, check=True, stdout=subprocess.PIPE).stdout

    def stop(self):
        self.run(f'ids=$(docker ps -aq --filter label={self.label}) && '
                 '{ test -z "$ids" || docker rm -f $ids; }')

    def cleanup(self):
        self.stop()
        self.run(f"rm -rf {self.directory}")

    def docker(self, domain, discovery, session, network):
        return (f"docker run --rm --init --network {network} --ipc=none --label ws=gazebo_ws "
                f"--label owner=gazebo_ros_io-29 --label {self.label} "
                f"-e ROS_DOMAIN_ID={domain} -e ROS_AUTOMATIC_DISCOVERY_RANGE={discovery} "
                f"-e GZ_IP={socket.gethostbyname('localhost')} -e GZ_PARTITION={session} "
                '-v "$PWD/fixture:/fixture:ro" ')

    def probe(self, domain, discovery, session, mode):
        network = networks(discovery, f"sim-{session}")[1] if mode == "witness" else "host"
        return self.docker(domain, discovery, session, network) + f"-i {SIDECAR} python3 -u /fixture/cross_probe.py {mode}"


def archive(path, *files):
    return subprocess.check_output(["tar", "cf", "-", "-C", path, *files])


def expect(output, marker):
    if output.splitlines()[-1:] != [marker.encode()]:
        raise RuntimeError(f"Missing probe result {marker}")


def isolation(sim, client, domain, other, discovery, session, mode):
    print(f"Checking {mode}", flush=True)
    cmd = client.probe(other, discovery, session, mode)
    with subprocess.Popen(client.command(cmd), stdin=subprocess.PIPE, stdout=subprocess.PIPE) as listener:
        for line in listener.stdout:
            if line.strip() == b"listening":
                break
        else:
            raise RuntimeError("Listener did not start")
        expect(sim.run(sim.probe(domain, discovery, session, "witness")), "live")
        output, _ = listener.communicate(b"stop\n", timeout=20)
        if listener.returncode:
            raise RuntimeError("Remote listener failed")
        expect(output, "quiet")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("sim")
    parser.add_argument("client")
    args = parser.parse_args()
    if args.sim == args.client:
        parser.error("Provide two distinct SSH destinations")
    domain, other = random.sample(range(1, 102), 2)
    with ExitStack() as stack:
        run = uuid.uuid4().hex
        sim = Host(args.sim, run, stack)
        client = Host(args.client, run, stack)
        if "GZ_SOURCE" in os.environ:
            sim.run("tar xf - -C fixture", archive(os.environ["GZ_SOURCE"], "framework", "script"))
        else:
            sim.run(f"curl -fsSL {SOURCE} -o source.tar.gz && tar xzf source.tar.gz -C fixture --strip-components=1")
        for candidate in (domain, other):
            print(f"Checking domain {candidate}", flush=True)
            for host in (sim, client):
                expect(host.run(host.probe(candidate, "SUBNET", run, "vacant")), "vacant")
        for discovery in ("LOCALHOST", "SUBNET"):
            session = uuid.uuid4().hex
            sim.run(f"mkdir -m 777 {session}")
            name = f"sim-{session}"
            network, shared = networks(discovery, name)
            common = f' -d -e GZ_IO_SESSION={session} -e GZ_IO_DIR=/io -v "$PWD/{session}:/io"'
            sim.run(sim.docker(domain, discovery, session, network) + common +
                    f' --name {name} -e LIBGL_ALWAYS_SOFTWARE=1 {LAYER} bash /fixture/script/run_scene.sh /fixture/layer.sdf')
            sim.run(sim.docker(domain, discovery, session, shared) + common +
                    f':ro --user 1000:1000 -e HOME=/tmp {SIDECAR}')
            if discovery == "LOCALHOST":
                isolation(sim, client, domain, domain, discovery, session, "localhost")
            else:
                isolation(sim, client, domain, other, discovery, session, "different")
                print("Checking SUBNET topics and motion", flush=True)
                expect(client.run(client.probe(domain, discovery, session, "positive")), "moved")
            sim.stop()
    print("Cross-host checks passed")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    main()
