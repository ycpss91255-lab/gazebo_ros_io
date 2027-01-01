import re
import sys


EXPECTED = (
    r"\[RTPS_TRANSPORT_SHM Error\] Failed to create segment [0-9a-f]+: "
    r"No such file or directory -> Function compute_per_allocation_extra_size",
    r"\[RTPS_TRANSPORT_SHM Error\] Failed to create Shared Memory Manager for domain "
    r"fastrtps: No such file or directory -> Function create",
    r"\[RTPS_PARTICIPANT Error\] Unable to Register SHM Transport\. SHM Transport is "
    r"not supported in the current platform\. -> Function RTPSParticipantImpl",
)

service = sys.argv[1]
participants = {"bridge": 1, "mujoco-publisher": 1, "probe": 2}[service]
counts = [0] * len(EXPECTED)
delivered = False
for raw in sys.stdin:
    line = re.sub(r"\x1b\[[0-9;]*m", "", raw).strip()
    if line.startswith("/cmd_vel moved robot from "):
        delivered = True
    if not re.search(r"shm|shared[ _-]?memory|Failed to create segment|xml.*error|error.*xml", line, re.I):
        continue
    line = re.sub(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+ ", "", line)
    for index, pattern in enumerate(EXPECTED):
        if re.fullmatch(pattern, line):
            counts[index] += 1
            break
    else:
        sys.exit(f"{service} unexpected SHM or XML diagnostic: {line}")

if counts != [participants] * len(EXPECTED):
    sys.exit(f"{service} expected {participants} of each SHM diagnostic, got {counts}")
if service == "probe" and not delivered:
    sys.exit("probe did not confirm topic delivery and motion")
print(f"{service} verified SHM diagnostics for {participants} participant(s)")
