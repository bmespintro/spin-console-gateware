"""version.py - gateware version from the git tags, as text and for the registers.

    python3 scripts/version.py            # for example: 1.2.3 66051 1
    python3 scripts/version.py --dev      # never counts as a release: 1.2.3-dev 66051 0

The numbers are the value of the VERSION register (0, major, minor and patch, one byte
each) and the release bit of the ID register.

Releases are tagged like v1.2.3. A build counts as a release only if it is exactly the
tagged commit without changes. Everything else gets the version of the last tag, or 0.0.0
if there is no tag yet, and a release bit of 0.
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
    release = match[4] == "" and "--dev" not in sys.argv[1:]
elif not describe:
    major, minor, patch, release = 0, 0, 0, False
else:
    sys.exit(f"version.py: tag '{describe}' does not look like v1.2.3")

if max(major, minor, patch) > 255:
    sys.exit(f"version.py: {describe} does not fit into the VERSION register")

register = major << 16 | minor << 8 | patch
print(f"{major}.{minor}.{patch}{'' if release else '-dev'} {register} {int(release)}")
