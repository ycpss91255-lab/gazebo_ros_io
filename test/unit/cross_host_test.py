import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


class CrossHostTest(unittest.TestCase):
    def run_case(self, fault=""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for host in ("first", "second"):
                (root / host).mkdir()
            (root / "ssh").write_text("""#!/bin/bash
set -eu
[[ $1 == -o && $2 == BatchMode=yes ]]
export HOME="$TMP/$3"
exec bash -ec "$4"
""")
            (root / "docker").write_text("""#!/bin/bash
set -eu
echo "${HOME##*/} $*" >> "$TMP/log"
if [[ $1 == ps ]]; then echo owned; fi
if [[ $1 != run ]]; then exit 0; fi
[[ " $* " == *" --label ws=gazebo_ws "* && " $* " == *" --label owner=gazebo_ros_io-29 "* ]]
mode=${!#}
case "$mode" in
    vacant) [[ $FAULT != busy ]] || exit 9; echo vacant ;;
    positive) [[ $FAULT == empty ]] || echo moved ;;
    localhost|different)
        echo "middleware startup diagnostic"
        echo listening
        read -r stop
        [[ $stop == stop ]]
        if [[ $FAULT == "$mode" ]]; then echo /imu; else echo quiet; fi
        [[ $FAULT != error ]] || exit 7 ;;
    witness) [[ $FAULT == dead ]] || echo live ;;
    *) echo started ;;
esac
""")
            for name in ("ssh", "docker"):
                (root / name).chmod(0o755)
            env = dict(os.environ, TMP=tmp, PATH=f"{tmp}:{os.environ['PATH']}",
                       GZ_SOURCE=str(root / "source"), FAULT=fault)
            for name in ("framework", "script"):
                (root / "source" / name).mkdir(parents=True)
            result = subprocess.run(["python3", "test/integration/cross_host.py", "first", "second"],
                                    env=env, capture_output=True, text=True, timeout=10)
            self.assertTrue((root / "log").exists(), result.stderr)
            log = (root / "log").read_text()
            self.assertEqual(result.returncode == 0, not fault, result.stderr)
            for host in ("first", "second"):
                self.assertIn(f"{host} rm -f owned", log)
                self.assertFalse(list((root / host / "gazebo_ws_jobs/gazebo_ros_io-29").iterdir()))
            return log

    def test_success(self):
        log = self.run_case()
        local = [line for line in log.splitlines() if "DISCOVERY_RANGE=LOCALHOST" in line]
        name = re.search(r"--name (sim-\w+)", local[0]).group(1)
        self.assertIn("--network bridge ", local[0])
        self.assertNotRegex(local[0], r" (--publish|-p|-P)\b")
        for line in (local[1], local[3]):
            self.assertIn(f"--network container:{name} --ipc=none", line)
        self.assertIn("second run", local[2])
        for line in log.splitlines():
            if "DISCOVERY_RANGE=SUBNET" in line:
                self.assertIn("--network host ", line)
        probes = re.findall(r"(first|second) run .*ROS_DOMAIN_ID=(\d+) .*DISCOVERY_RANGE=(\w+) "
                            r".*cross_probe.py (\w+)", log)
        domain, other = probes[0][1], probes[2][1]
        self.assertNotEqual(domain, other)
        self.assertEqual(probes, [
            (host, candidate, "SUBNET", "vacant")
            for candidate in (domain, other) for host in ("first", "second")
        ] + [
            ("second", domain, "LOCALHOST", "localhost"),
            ("first", domain, "LOCALHOST", "witness"),
            ("second", other, "SUBNET", "different"),
            ("first", domain, "SUBNET", "witness"),
            ("second", domain, "SUBNET", "positive"),
        ])

    def test_missing_positive(self):
        self.assertIn(" positive\n", self.run_case("empty"))

    def test_leak(self):
        for mode in ("localhost", "different"):
            with self.subTest(mode=mode):
                self.assertIn(f" {mode}\n", self.run_case(mode))

    def test_step_error(self):
        self.assertIn(" localhost\n", self.run_case("error"))

    def test_no_local_publisher(self):
        self.assertIn(" witness\n", self.run_case("dead"))

    def test_busy_domain(self):
        self.assertNotIn(" positive\n", self.run_case("busy"))


if __name__ == "__main__":
    unittest.main()
