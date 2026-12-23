import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
IMAGE = "ghcr.io/ycpss91255-lab/gazebo_ros_io"
BASE = "ghcr.io/ycpss91255-lab/gazebo-sim:v1@sha256:" + "a" * 64
TAG = "v1.0.0-rc1"
MOCK = r"""
docker() {
    echo "$*" >> "$LOG"
    case "$1 $2" in
        "image inspect")
            case "$4" in
                *RepoDigests*) echo "$GZ_IMAGE" ;;
                *RootFS*) if [[ $5 == sha256:* ]]; then echo '[1]'; else echo '[1,2]'; fi ;;
                *) printf 'sha256:%064d\n' 1 ;;
            esac ;;
        "tag "*|"image rm"|"build "*) ;;
        "push "*)
            local digest=$LAYER
            if [[ $2 == *-sidecar:* ]]; then digest=$SIDE; fi
            echo "${2##*:}: digest: $digest size: 1234"
            return "$STATUS" ;;
        *) return 1 ;;
    esac
}
gh() {
    echo "$*" >> "$LOG"
    case "$1 $2" in
        "release view") echo "Existing notes" ;;
        "release edit") cat "${!#}" >> "$LOG" ;;
        *) return 1 ;;
    esac
}
export -f docker gh
bash script/publish-images.sh "$@"
"""


class PublishTest(unittest.TestCase):
    def invoke(self, *args, base=BASE, layer="sha256:" + "b" * 64, side="sha256:" + "c" * 64,
               status=0, ok=True):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "calls"
            log.touch()
            result = subprocess.run(["bash", "-c", MOCK, "test", *args], cwd=ROOT,
                                    env=dict(os.environ, LOG=str(log), GZ_IMAGE=base, BUILDX_BUILDER="",
                                             GITHUB_SHA="d" * 40, LAYER=layer, SIDE=side, STATUS=str(status)),
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, ok, result.stderr)
            return log.read_text()

    def test_tag(self):
        calls = self.invoke(TAG)
        builds = [line for line in calls.splitlines() if line.startswith("build ")]
        self.assertEqual(len(builds), 2)
        self.assertIn("org.opencontainers.image.base.name=" + BASE, builds[0])
        self.assertIn("org.opencontainers.image.base.digest=" + BASE.split("@")[1], builds[0])
        self.assertNotIn("owner=gazebo_ros_io-4", builds[0])
        for build, suffix, digit in zip(builds, ("", "-sidecar"), "bc"):
            image = IMAGE + suffix + ":" + TAG
            self.assertIn("-t " + image, build)
            self.assertIn("org.opencontainers.image.source=https://github.com/ycpss91255-lab/gazebo_ros_io", build)
            self.assertIn("org.opencontainers.image.version=" + TAG, build)
            self.assertIn("org.opencontainers.image.revision=" + "d" * 40, build)
            self.assertIn("push " + image, calls.splitlines())
            self.assertIn(image + "@sha256:" + digit * 64, calls)
        self.assertIn("release edit " + TAG, calls)
        self.assertIn("Existing notes", calls)
        self.assertIn(BASE, calls)

    def test_no_tag(self):
        calls = self.invoke()
        self.assertEqual(sum(line.startswith("build ") for line in calls.splitlines()), 2)
        self.assertNotRegex(calls, r"login|push|release |--output")

    def test_failed_push_with_digest(self):
        calls = self.invoke(TAG, status=1, ok=False)
        self.assertNotIn("release edit", calls)

    def test_bad_digests(self):
        for key in ("base", "layer", "side"):
            for value in ("", "sha256:" + "z" * 64):
                with self.subTest(key=key, value=value):
                    if key == "base":
                        value = BASE.split("@")[0] + "@" + value
                    calls = self.invoke(TAG, ok=False, **{key: value})
                    self.assertNotIn("release edit", calls)
                    if key == "base":
                        self.assertNotIn("push ", calls)


if __name__ == "__main__":
    unittest.main()
