import json
import os
from pathlib import Path
import subprocess
import unittest

import yaml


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

    def test_sidecar_build(self):
        job = self.jobs["sidecar-build"]
        self.assertEqual(job["runs-on"], "ubuntu-24.04")
        checkout, build = job["steps"]
        self.assertRegex(checkout["uses"], r"^actions/checkout@[a-f0-9]{40}$")
        self.assertEqual(checkout["with"]["persist-credentials"], "false")
        self.assertEqual(build, {"run": "docker build sidecar"})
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

    def test_rollup_needs_every_other_job(self):
        self.assertIn("ci-rollup", self.jobs)
        rollup = self.jobs["ci-rollup"]
        self.assertEqual(rollup["if"], "always()")
        self.assertCountEqual(rollup["needs"], self.jobs.keys() - {"ci-rollup"})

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
                    "sidecar-build": {"result": "success"},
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
                    "sidecar-build": {"result": result if job == "sidecar-build" else "success"},
                }
                for job in ("rust-test", "sidecar-build")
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
