import re
import sys


PINS = {
    "sim": {"transport": "13.7.1", "msgs": "10.4.0"},
    "sidecar": {"transport": "13.7.1", "msgs": "10.4.0"},
}


def check(role, libraries):
    for library, version in PINS[role].items():
        found = re.findall(rf"^libgz-{library}(\d+)\.so\.(\d+\.\d+\.\d+)$", libraries, re.M)
        major = PINS["sim"][library].split(".")[0]
        if found != [(major, version)] or version.split(".")[0] != major:
            raise ValueError(f"{role} requires gz-{library} ABI {major}, version {version}, got {found}")
        print(f"{role} gz-{library}={version}")


if __name__ == "__main__":
    check("sim", sys.argv[1])
    check("sidecar", sys.argv[2])
