"""version.py - gateware version from the git tags, as text and as the VERSION register.

    python3 scripts/version.py            # for example: 1.2.3 16909056
    python3 scripts/version.py --dev      # always marks a development build

Releases are tagged like v1.2.3. A build counts as a release only if it is exactly the
tagged commit without changes. Everything else gets the version of the last tag plus the
development bit, or 0.0.0 if there is no tag yet.

VERSION register: bits 31:24 major, 23:16 minor, 15:8 patch, bit 0 development build.
"""

import re
import subprocess
import sys

# Without changes, this prints just the tag. Otherwise something follows, for example
# v1.2.3-4-gabc1234 (four commits later) or v1.2.3-dirty (uncommitted changes).
describe = subprocess.run(
    ["git", "describe", "--tags", "--match", "v[0-9]*", "--dirty"],
    capture_output=True,
    text=True,
    check=False,  # fails if there is no tag yet, which is fine
).stdout.strip()

if match := re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)(.*)", describe):
    major, minor, patch = (int(number) for number in match.groups()[:3])
    dev = match[4] != ""
elif not describe:
    major, minor, patch, dev = 0, 0, 0, True
else:
    sys.exit(f"version.py: tag '{describe}' does not look like v1.2.3")

# Vivado takes the number as a signed integer, which leaves 7 bits for the major version
if major > 127 or minor > 255 or patch > 255:
    sys.exit(f"version.py: {describe} does not fit into the VERSION register")

dev = dev or "--dev" in sys.argv[1:]
register = major << 24 | minor << 16 | patch << 8 | dev
print(f"{major}.{minor}.{patch}{'-dev' if dev else ''} {register}")
