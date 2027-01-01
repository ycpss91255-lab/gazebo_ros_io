import re
import unittest
from pathlib import Path


LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
ROOT = Path(__file__).resolve().parents[2]
PARITY = ROOT / "doc/PARITY.md"


class ParityTest(unittest.TestCase):
    def test_evidence_paths(self):
        self.assertTrue(PARITY.is_file(), "Missing doc/PARITY.md")
        document = PARITY.read_text(encoding="utf-8")
        rows = [line for line in document.split("## Example robot sensor names")[0].splitlines() if line.startswith("|")][2:]
        self.assertTrue(rows, "Missing parity table")
        for row in rows:
            self.assertRegex(row.split("|")[-2], LINK)
        links = LINK.findall(document)
        for target in links:
            with self.subTest(target=target):
                path = (PARITY.parent / target).resolve()
                self.assertTrue(path.is_relative_to(ROOT) and path.is_file(), target)
        self.assertIn("mujoco_ros_io", document)
        for key in ("GZ_RELAY", "GZ_PARTITION", "GZ_IP"):
            self.assertEqual(sum(key in row for row in rows), 1)

    def test_readme_links(self):
        for name in ("README.md", "doc/README.zh-TW.md", "doc/README.zh-CN.md", "doc/README.ja.md"):
            with self.subTest(readme=name):
                readme = ROOT / name
                links = LINK.findall(readme.read_text(encoding="utf-8"))
                self.assertTrue(any((readme.parent / link).resolve() == PARITY for link in links),
                                f"Missing parity link in {name}")


if __name__ == "__main__":
    unittest.main()
