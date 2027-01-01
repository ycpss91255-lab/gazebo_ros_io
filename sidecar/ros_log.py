import os
import sys

ESCAPES = {code: f"\\x{code:02x}" for code in (*range(32), *range(0x7f, 0xa0))}
ESCAPES.update(str.maketrans({
    "\\": r"\\", "\n": r"\n", "\t": r"\t", "\r": r"\r",
    "\u2028": r"\u2028", "\u2029": r"\u2029",
}))


def log(message):
    print(f"ros_io {message.translate(ESCAPES)}", file=sys.stderr)


def discovery(builtin):
    profile = os.environ["FASTRTPS_DEFAULT_PROFILES_FILE"]
    if profile != builtin:
        log(f"warning: custom Fast DDS profile {profile}; isolation is the user's responsibility")
    mode = os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"]
    domain = os.environ["ROS_DOMAIN_ID"]
    log(f"discovery: range={mode} domain={domain} profile={profile}")


if __name__ == "__main__":
    if sys.argv[1] == "error":
        log(f"error: {sys.argv[2]}")
    else:
        discovery(sys.argv[2])
