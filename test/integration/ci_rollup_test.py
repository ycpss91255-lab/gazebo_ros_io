import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

from versions import check


class RollupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).resolve().parents[2]
        workflow = cls.root / ".github/workflows/main.yaml"
        cls.workflow = yaml.load(workflow.read_text(), Loader=yaml.BaseLoader)
        cls.jobs = cls.workflow["jobs"]

    def test_docker_build_does_not_suppress_command_failures(self):
        dockerfile = (self.root / "Dockerfile").read_text()
        instructions = [line for line in dockerfile.splitlines() if not line.lstrip().startswith("#")]
        self.assertNotRegex("\n".join(instructions), r"\|\|\s*(?:true|:)(?=\s|[;&|)]|$)")

    def test_rust_job(self):
        job = self.jobs["rust-test"]
        self.assertRegex(job["container"], r"^rust:1\.93\.1-slim-bookworm@sha256:[a-f0-9]{64}$")
        self.assertEqual(job["steps"][-1]["run"], "cargo test --locked --manifest-path sidecar/joint/Cargo.toml --lib")

    def test_layer_base(self):
        lines = (self.root / "layer/Dockerfile").read_text().splitlines()
        self.assertEqual([line for line in lines if line.startswith(("ARG ", "FROM "))], [
            "ARG SIM_IMAGE", "FROM localhost/gazebo-ros-io:${SIM_IMAGE:?SIM_IMAGE_is_required}"])

    def test_layer_local_digest(self):
        script = r"""
docker() {
    case "$1 $2" in
        "image inspect")
            if [[ ${!#} == "$SIM_IMAGE" ]]; then
                echo inspected >&2
                [[ $AVAILABLE == yes ]] || return 1
            fi
            if [[ $4 == *RepoDigests* ]]; then
                echo "$LOCAL_DIGEST"
            elif [[ $4 == *RootFS* ]]; then
                if [[ ${!#} == output ]]; then echo "$LAYERS"; else echo '[1]'; fi
            else
                printf 'sha256:%064d\n' 1
            fi ;;
        "save "*)
            [[ $2 == "$SIM_IMAGE" ]] || return 1
            tar -cf - -C layer Dockerfile ;;
        "build "*)
            echo "$*"
            if [[ $BUILDX_BUILDER == gazebo_ws ]]; then
                local layout="$*"
                layout=${layout#*sim=oci-layout://}
                [[ -f ${layout%% *}/Dockerfile ]] || return 1
                grep -Fxq 'FROM sim' || return 1
            fi ;;
        "pull "*) echo pull; return 1 ;;
        "tag "*) echo "${3##*:}" ;;
        "image rm") echo "removed $3" >&2 ;;
        *) return 1 ;;
    esac
}
export -f docker
unset GZ_IMAGE
bash layer/build.sh output
"""
        digest = "registry.example:5000/sim@sha256:" + "a" * 64
        tagged = digest.replace("sim@", "sim:v1.0.0-rc1@")
        for builder in ("", "default", "gazebo_ws"):
            for ref, available, local, error in [
                (digest, "yes", digest, ""),
                (tagged, "yes", digest, ""),
                ("", "no", digest, "name@sha256:"),
                ("sim:latest", "yes", digest, "name@sha256:"),
                (digest, "no", digest, "not available locally"),
                (digest, "yes", digest[:-1] + "b", "digest mismatch"),
            ]:
                with self.subTest(builder=builder, ref=ref, error=error), tempfile.TemporaryDirectory() as tmp:
                    env = dict(os.environ, SIM_IMAGE=ref, AVAILABLE=available, LOCAL_DIGEST=local,
                               BUILDX_BUILDER=builder, TMPDIR=tmp, LAYERS="[1,2]")

                    def run():
                        return subprocess.run(["bash", "-ec", script], cwd=self.root, capture_output=True,
                                              text=True, env=env, stdin=subprocess.DEVNULL)

                    result = run()
                    self.assertEqual(result.returncode == 0, not error, result.stderr)
                    self.assertIn(error, result.stderr)
                    self.assertEqual("inspected" in result.stderr, ref in (digest, tagged))
                    self.assertEqual(list(Path(tmp).iterdir()), [])
                    if error:
                        self.assertEqual(result.stdout, "")
                        continue
                    self.assertIn("--pull=false", result.stdout)
                    self.assertNotIn(ref, result.stdout)
                    if builder == "gazebo_ws":
                        build, = result.stdout.splitlines()
                        self.assertIn("--build-context sim=oci-layout://", build)
                        self.assertIn("--load", build)
                    else:
                        tag, build = result.stdout.splitlines()
                        self.assertIn(f"--build-arg SIM_IMAGE={tag} ", build)
                        self.assertNotIn("--build-context", build)
                        self.assertIn(f"removed localhost/gazebo-ros-io:{tag}", result.stderr)
                    env["LAYERS"] = "[3,2]"
                    self.assertNotEqual(run().returncode, 0)
                    self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_unsupported_sim(self):
        script = r"""
docker() {
    case "$*" in
        *" old-sim "*) bash -ec "${!#}" ;;
        *) echo "unexpected docker call $*" >&2; return 1 ;;
    esac
}
dpkg-query() { return 1; }
export -f docker dpkg-query
GZ_IMAGE=old-sim bash test/integration/versions.sh bridge
"""
        result = subprocess.run(["bash", "-c", script], cwd=self.root, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ROS-free OSRF Harmonic", result.stderr)

    def test_compose_versions(self):
        docker = r"""#!/usr/bin/env bash
set -eu
case "$1 $2" in
    "image inspect")
        case "${4:-}" in
            *RepoDigests*) echo "$SIM_IMAGE" ;;
            *RootFS*) if [[ $5 == "$LAYER_IMAGE" ]]; then echo '[1,2]'; else echo '[1]'; fi ;;
            *) printf 'sha256:%064d\n' 1 ;;
        esac ;;
    "tag "*|"build "*|"image rm") ;;
    "run "*)
        case "$*" in
            *"GZ_ROS_ARGS=--ros-args -r imu/data:=/tf $BRIDGE_IMAGE")
                echo "ros_io error: topic collision at /tf between /tf and imu (Imu)" >&2; exit 1 ;;
            *"GZ_ROS_ARGS=--ros-args -p topics.depth:=/color/image_raw $BRIDGE_IMAGE")
                echo "ros_io error: topic collision at /color/image_raw between color (Image) and depth (Image)" >&2; exit 1 ;;
            *"GZ_ROS_ARGS=--ros-args -r /cmd_vel:=/clock $BRIDGE_IMAGE")
                echo "ros_io error: topic collision at /clock between /clock and /cmd_vel" >&2; exit 1 ;;
            *"$LAYER_IMAGE"*) printf 'libgz-transport13.so.13.7.1\nlibgz-msgs10.so.10.4.0\n' ;;
            *"$BRIDGE_IMAGE"*) printf 'libgz-transport13.so.13.7.1\nlibgz-msgs10.so.10.4.0\n' ;;
        esac ;;
    "inspect "*) echo HOME=/tmp ;;
    "cp "*)
        [[ $2 == sim:/tmp/.gz/rendering/ogre2.log ]] || exit 1
        tar -cf - -C "$FIXTURE" ogre2.log ;;
    "compose "*)
        shift 5
        if [[ $1 == -f ]]; then
            echo "$2" >&2
            shift 2
        fi
        case "$1" in
            ps) echo sim ;;
            exec) find "$FIXTURE/$3" -type f -printf '%f\n' ;;
            up) if [[ $* == *"--exit-code-from probe"* ]]; then echo "$*"; exit "$PROBE_STATUS"; fi ;;
            run|down|logs) ;;
            *) exit 1 ;;
        esac ;;
    *) exit 1 ;;
esac
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            executable = root / "docker"
            executable.write_text(docker)
            executable.chmod(0o755)
            env = dict(os.environ, PATH=tmp + ":" + os.environ["PATH"], FIXTURE=tmp, BUILDX_BUILDER="",
                       GZ_IMAGE="local/sim@sha256:" + "b" * 64, GZ_SOURCE=tmp, SIM_IMAGE="")
            libraries = {}
            for service, versions in [("sim", ("13.7.1", "10.4.0")), ("bridge", ("13.7.1", "10.4.0"))]:
                (root / service).mkdir()
                role = "sim" if service == "sim" else "sidecar"
                for lib, version in zip(("gz-transport", "gz-msgs"), versions):
                    path = root / service / f"lib{lib}{version.split('.')[0]}.so.{version}"
                    path.touch()
                    libraries[f"{role} {lib}"] = (version, path)

            def run(probe_status=0, renderer="software", driver="llvmpipe"):
                (root / "ogre2.log").write_text(f"GL_RENDERER = {driver} (GPU)\n")
                return subprocess.run(["bash", "test/integration/layer.sh"], cwd=self.root,
                                      env=dict(env, IT_RENDERER=renderer, PROBE_STATUS=str(probe_status)), text=True,
                                      capture_output=True, timeout=10)

            result = run()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("ros_io error: topic collision at "), 3)
            self.assertIn("--no-recreate", result.stdout)
            self.assertNotIn("d3d12.compose.yaml", result.stderr)
            hardware = run(renderer="d3d12", driver="D3D12")
            self.assertEqual(hardware.returncode, 0, hardware.stderr)
            self.assertIn("layer.d3d12.compose.yaml", hardware.stderr)
            self.assertNotEqual(run(renderer="d3d12").returncode, 0)
            self.assertNotEqual(run(renderer="auto").returncode, 0)
            failed = run(probe_status=37)
            self.assertEqual(failed.returncode, 37, failed.stderr)
            for label, (version, path) in libraries.items():
                with self.subTest(label=label):
                    self.assertIn(f"{label}={version}", result.stdout.splitlines())
                    path.unlink()
                    failed = run()
                    path.touch()
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertIn(label.replace(" ", " requires "), failed.stderr)
                    self.assertNotIn("--exit-code-from probe", failed.stdout)

                    wrong = path.with_name(path.name + "1")
                    path.rename(wrong)
                    failed = run()
                    wrong.rename(path)
                    self.assertNotEqual(failed.returncode, 0)
                    self.assertNotIn("--exit-code-from probe", failed.stdout)

    def test_layer_suite_runs_in_ci(self):
        self.assertIn("python3 -B -m unittest discover -s test/unit -p layer_test.py -v",
                      [step.get("run") for step in self.jobs["workflow-test"]["steps"]])

    def test_version_drift(self):
        for role, transport, msgs in [("sim", "13.7.1", "10.4.0"),
                                      ("sidecar", "13.7.1", "10.4.0")]:
            libraries = f"libgz-transport13.so.{transport}\nlibgz-msgs10.so.{msgs}"
            with self.subTest(role=role):
                check(role, libraries)
                with self.assertRaises(ValueError):
                    check(role, libraries.replace("transport13", "transport14"))
                for version in (transport, msgs):
                    with self.subTest(version=version), self.assertRaises(ValueError):
                        check(role, libraries.replace(version, version + "1"))

    def test_versions_requires_sim_before_build(self):
        script = """
unset GZ_IMAGE
docker() { exit 99; }
export -f docker
bash test/integration/versions.sh
"""
        result = subprocess.run(["bash", "-c", script], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("GZ_IMAGE", result.stderr)

    def test_version_script(self):
        script = """
docker() {
    case "$*" in
        *sidecar-image*) printf '%s\n' "$SIDE" ;;
        *"--network none"*"sim-image"*) return "${IMAGE_STATUS:-0}" ;;
        *sim-image*) printf '%s\n' "$SIM" ;;
    esac
}
export -f docker
bash test/integration/versions.sh sidecar-image
"""
        sim = "libgz-transport13.so.13.7.1\nlibgz-msgs10.so.10.4.0"
        side = sim
        stale = "libgz-transport13.so.13.6.0\nlibgz-msgs10.so.10.4.0"
        for a, b, valid in [(sim, side, True), (sim, stale, False), (stale, side, False),
                            ("vendor\nlibgz-transport13.so.13.5.0\nlibgz-msgs10.so.10.3.2", side, False),
                            ("", side, False), (sim, "", False)]:
            with self.subTest(sim=a, side=b):
                result = subprocess.run(["bash", "-ec", script], cwd=self.root, capture_output=True,
                                        env=dict(os.environ, GZ_IMAGE="sim-image", SIM=a, SIDE=b))
                self.assertEqual(result.returncode == 0, valid, result.stderr)
        rejected = subprocess.run(["bash", "-ec", script], cwd=self.root, capture_output=True,
                                  env=dict(os.environ, GZ_IMAGE="sim-image", SIM=sim, SIDE=side, IMAGE_STATUS="42"))
        self.assertEqual(rejected.returncode, 42, rejected.stderr)
        layer = (self.root / "test/integration/layer.sh").read_text()
        self.assertIn('GZ_IMAGE="$LAYER_IMAGE" bash versions.sh "$BRIDGE_IMAGE"', layer)

    def test_sidecar_builds_load_local_images(self):
        for runner in ("versions", "layer", "run", "joints"):
            with self.subTest(runner=runner):
                script = (self.root / f"test/integration/{runner}.sh").read_text()
                build, = [line for line in script.splitlines() if line.endswith(" ../../sidecar")]
                self.assertIn("--load", build.split())

    def test_interop(self):
        job = self.jobs["interop"]
        self.assertEqual(job["runs-on"], "ubuntu-24.04")
        self.assertIn("pull_request", self.workflow["on"])
        self.assertNotIn("if", job)
        self.assertEqual(job["env"]["IT_RENDERER"], "software")
        self.assertNotIn("BUILDX_BUILDER", job["env"])
        checkout, source, *steps = job["steps"]
        self.assertRegex(checkout["uses"], r"^actions/checkout@[a-f0-9]{40}$")
        self.assertEqual(checkout["with"]["persist-credentials"], "false")
        self.assertEqual(source["uses"], checkout["uses"])
        self.assertEqual(source["with"]["repository"], "ycpss91255-lab/gazebo")
        self.assertRegex(source["with"]["ref"], r"^[0-9a-f]{40}$")
        self.assertEqual(job["env"]["GZ_IMAGE"],
                         "ghcr.io/ycpss91255-lab/gazebo-sim:v0.1.0-rc4@sha256:4ba23f9fa73006d25bec3d03e671fbd34eaf4c1c8263b7500a60d4225351d73d")
        self.assertEqual(source["with"]["ref"], "9b9ec54833f4ba69ac6c8f062d5ce4bec1ef2298")
        self.assertEqual(source["with"]["persist-credentials"], "false")
        self.assertEqual(job["env"]["GZ_SOURCE"], "${{ github.workspace }}/" + source["with"]["path"])
        self.assertEqual(steps, [
            {"run": 'docker pull "$GZ_IMAGE"'},
            *[{"run": f"bash test/integration/{runner}.sh"} for runner in ("versions", "run", "joints")],
            {"run": "bash test/integration/layer.sh --relay"},
            {"if": "github.event_name == 'pull_request'", "run": "bash script/publish-images.sh"},
        ])
        self.assertCountEqual(self.jobs["call-release"]["needs"],
                              ["workflow-test", "rust-test", "interop", "call-docker-build"])

    def test_sidecar_base_images(self):
        stages = [line.split()[1] for line in (self.root / "sidecar/Dockerfile").read_text().splitlines()
                  if line.startswith("FROM ")]
        for image in stages:
            if image != "bridge":
                self.assertRegex(image, r"@sha256:[a-f0-9]{64}$")

    def test_no_continue_on_error(self):
        for name, job in self.jobs.items():
            with self.subTest(job=name):
                self.assertNotIn("continue-on-error", job)
            for index, step in enumerate(job.get("steps", [])):
                with self.subTest(job=name, step=index):
                    self.assertNotIn("continue-on-error", step)

    def test_publish_gate(self):
        job = self.jobs["publish-image"]
        self.assertCountEqual(job["needs"], ["ci-rollup", "call-release"])
        self.assertEqual(job["if"], "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')")
        self.assertEqual(job["env"]["GZ_IMAGE"], self.jobs["interop"]["env"]["GZ_IMAGE"])
        self.assertEqual([name for name, spec in self.jobs.items()
                          if spec["permissions"].get("packages") == "write"], ["publish-image"])
        checkout, verify, pull, login, publish = job["steps"]
        self.assertEqual(checkout["with"]["fetch-depth"], "0")
        self.assertEqual(verify["run"], "bash .base/script/ci/verify-tag-on-main.sh")
        self.assertEqual(pull["run"], 'docker pull "$GZ_IMAGE"')
        self.assertTrue(login["uses"].startswith("docker/login-action@"))
        self.assertEqual(publish["run"], 'bash script/publish-images.sh "$GITHUB_REF_NAME"')
        self.assertIn("python3 test/unit/publish_test.py -v",
                      [step.get("run") for step in self.jobs["workflow-test"]["steps"]])

    def test_rollup_needs_all_checks_and_release(self):
        self.assertIn("ci-rollup", self.jobs)
        rollup = self.jobs["ci-rollup"]
        self.assertEqual(rollup["if"], "always()")
        self.assertCountEqual(rollup["needs"], self.jobs.keys() - {"ci-rollup", "publish-image"})

    def test_merge_queue_trigger(self):
        self.assertEqual(
            self.workflow["on"].get("merge_group"), {"types": ["checks_requested"]}
        )

    def test_integration_suite_runs_in_ci(self):
        job = self.jobs.get("workflow-test", {})
        self.assertIn(
            "python3 test/integration/ci_rollup_test.py -v",
            [step.get("run") for step in job.get("steps", [])],
        )

    def test_merge_queue_build_requires_trust(self):
        build = self.jobs["call-docker-build"]
        self.assertEqual(build.get("needs"), "workflow-test")
        self.assertEqual(
            build["with"].get("merge_group_same_repo"),
            "${{ needs.workflow-test.outputs.merge_group_same_repo }}",
        )
        test_job = self.jobs["workflow-test"]
        self.assertEqual(test_job["permissions"].get("pull-requests"), "read")
        self.assertEqual(
            test_job["outputs"]["merge_group_same_repo"], "${{ steps.trust.outputs.same_repo }}"
        )
        trust = next(step for step in test_job["steps"] if step.get("id") == "trust")
        self.assertEqual(trust["if"], "github.event_name == 'merge_group'")
        self.assertIn(".base/script/ci/merge_group_trust.sh", trust["run"])

    def test_unverified_merge_group_stops_before_build(self):
        steps = self.jobs.get("workflow-test", {}).get("steps", [])
        self.assertIn(
            {
                "if": "github.event_name == 'merge_group' && steps.trust.outputs.same_repo != 'true'",
                "run": "exit 1",
            },
            steps,
        )

    def test_rollup_checks_results(self):
        self.assertIn("ci-rollup", self.jobs)
        step = self.jobs["ci-rollup"]["steps"][0]
        self.assertEqual(step["env"]["NEEDS"], "${{ toJSON(needs) }}")
        cases = [
            ("refs/pull/1/merge", "success", "success", "skipped", 0),
            ("refs/pull/1/merge", "success", "success", "failure", 1),
            ("refs/pull/1/merge", "success", "success", "cancelled", 1),
            ("refs/tags/v1.0.0", "success", "success", "success", 0),
            ("refs/tags/v1.0.0", "success", "success", "skipped", 1),
            ("refs/tags/v1.0.0", "success", "success", "cancelled", 1),
        ]
        for result in ("failure", "cancelled", "skipped"):
            cases.append(("refs/pull/1/merge", result, "success", "skipped", 1))
            cases.append(("refs/pull/1/merge", "success", result, "skipped", 1))

        for ref, workflow, build, release, expected in cases:
            with self.subTest(ref=ref, workflow=workflow, build=build, release=release):
                needs = {
                    "call-docker-build": {"result": build},
                    "call-release": {"result": release},
                    "workflow-test": {"result": workflow},
                    "rust-test": {"result": "success"},
                    "interop": {"result": "success"},
                }
                result = subprocess.run(
                    ["bash", "-c", step["run"]],
                    env=dict(os.environ, GITHUB_REF=ref, NEEDS=json.dumps(needs)),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

        invalid_needs = [
            *[
                {
                    "call-docker-build": {"result": "success"},
                    "call-release": {"result": "skipped"},
                    "workflow-test": {"result": "success"},
                    "rust-test": {"result": result if job == "rust-test" else "success"},
                    "interop": {"result": result if job == "interop" else "success"},
                }
                for job in ("rust-test", "interop")
                for result in ("failure", "cancelled", "skipped")
            ],
            {},
            {"call-release": {"result": "skipped"}},
            {
                "call-docker-build": {"result": "success"},
                "call-release": {"result": "skipped"},
                "workflow-test": {"result": "failure"},
            },
        ]
        for needs in invalid_needs:
            with self.subTest(needs=needs):
                result = subprocess.run(
                    ["bash", "-c", step["run"]],
                    env=dict(os.environ, GITHUB_REF="refs/heads/main", NEEDS=json.dumps(needs)),
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
