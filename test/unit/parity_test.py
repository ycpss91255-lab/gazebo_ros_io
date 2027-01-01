import re
import unittest
from pathlib import Path


LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
ROOT = Path(__file__).resolve().parents[2]
PARITY = ROOT / "doc/PARITY.md"
ISAAC_3E34DE5 = {
    "README.md",
    "config/fastdds.xml",
    "seed/config/fastdds.xml",
    "plugin.toml",
    "script/entrypoint.sh",
    "seed/example/README.md",
    "src/isaac_ros_io/core_graph.py",
    "src/isaac_ros_io/sensor_io.py",
    "src/isaac_ros_io/sensors.py",
}


class ParityTest(unittest.TestCase):
    def test_evidence_paths(self):
        self.assertTrue(PARITY.is_file(), "Missing doc/PARITY.md")
        document = PARITY.read_text(encoding="utf-8")
        rows = [line for line in document.split("## Publish rates")[0].splitlines() if line.startswith("|")][2:]
        self.assertTrue(rows, "Missing parity table")
        for row in rows:
            self.assertRegex(row.split("|")[-2], LINK)
        links = LINK.findall(document)
        for target in links:
            with self.subTest(target=target):
                path = (PARITY.parent / target).resolve()
                self.assertTrue(path.is_relative_to(ROOT) and path.is_file(), target)
        references = re.findall(r"`isaac_ros_io/([^`]+)`", document)
        self.assertTrue(references, "Missing Isaac evidence")
        for target in references:
            self.assertIn(target, ISAAC_3E34DE5)

    def test_readme_links(self):
        for name in ("README.md", "doc/README.zh-TW.md", "doc/README.zh-CN.md", "doc/README.ja.md"):
            with self.subTest(readme=name):
                readme = ROOT / name
                links = LINK.findall(readme.read_text(encoding="utf-8"))
                self.assertTrue(any((readme.parent / link).resolve() == PARITY for link in links),
                                f"Missing parity link in {name}")


if __name__ == "__main__":
    unittest.main()
