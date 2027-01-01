"""report.py - a short summary of the last build: timing, and how full the FPGA is.

    python3 scripts/report.py z7010 z7020

"make" shows it at the end of every build. The numbers come from the reports that Vivado wrote
into build/z7010/ and build/z7020/, which have all the details.
"""

import os
import re
import sys
from pathlib import Path

BUILD = Path(__file__).parent.parent / "build"

# Less slack than this is worth a look, because the next change can use it up
LITTLE_SLACK = 0.5  # ns
# From here on, the tools have a harder time to place everything close together
RATHER_FULL, ALMOST_FULL = 70, 90  # %

# What to show, and the name of that line in utilization.rpt
RESOURCES = {"LUTs": "Slice LUTs", "Block RAM": "Block RAM Tile", "DSPs": "DSPs"}

# No colors in a file or a pipe. NO_COLOR is a common way to turn them off in the terminal too.
COLORS = {"bold": 1, "green": 32, "yellow": 33, "red": 31}
use_colors = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def paint(text, color):
    return f"\033[{COLORS[color]}m{text}\033[0m" if use_colors else text


def timing(report):
    """Shows the setup slack, which slow logic uses up. Hold and pulse width only if they fail."""
    # The first line of numbers below this title has four for each of them:
    # the worst slack, the sum of all violations, the failing and the total endpoints
    table = report.split("Design Timing Summary", 1)[1]
    numbers = re.search(r"^ +-[ -]+\n(.+)$", table, re.MULTILINE)[1].split()
    slack = dict(zip(("setup", "hold", "pulse width"), map(float, numbers[::4]), strict=True))
    failing = dict(zip(slack, numbers[2::4], strict=True))

    # The same sentence decides in build.tcl if there is a bitstream
    if "All user specified timing constraints are met." not in report:
        problems = [
            f"{kind} {slack[kind]:.3f} ns ({failing[kind]} endpoints)"
            for kind in slack
            if slack[kind] < 0
        ]
        return f"NOT MET: {', '.join(problems) or 'see timing.rpt'}", "red"
    color = "yellow" if slack["setup"] < LITTLE_SLACK else "green"
    return f"met, {slack['setup']:.3f} ns of slack", color


def utilization(report, name):
    """One line of the utilization report, such as "8/60 used (13.3%)"."""
    # | Site Type | Used | Fixed | Prohibited | Available | Util% |
    row = re.search(rf"^\| {re.escape(name)} +\|(.+)\|$", report, re.MULTILINE)[1]
    used, _, _, available, _ = (field.strip() for field in row.split("|"))
    percent = 100 * float(used) / float(available)  # half a block RAM is possible
    color = "red" if percent >= ALMOST_FULL else "yellow" if percent >= RATHER_FULL else "green"
    return f"{used:>5}/{available:<5} used ({percent:.1f}%)", color


for chip in sys.argv[1:]:
    folder = BUILD / chip
    try:
        timing_report = (folder / "timing.rpt").read_text()
        utilization_report = (folder / "utilization.rpt").read_text()
    except FileNotFoundError:
        print(f"\n{paint(chip, 'bold')}   no reports, because it was not built or the build failed")
        continue

    rows = {"Timing": timing(timing_report)}
    for label, name in RESOURCES.items():
        rows[label] = utilization(utilization_report, name)
    # build.tcl counts them
    log = (folder / "vivado.log").read_text()
    criticals = re.search(r"^Critical warnings: (\d+)", log, re.MULTILINE)[1]
    rows["Critical warnings"] = criticals, "green" if criticals == "0" else "red"

    date = " ".join(re.search(r"^\| Date +: (.+)$", timing_report, re.MULTILINE)[1].split())
    print(f"\n{paint(chip, 'bold')}   {date}")
    for label, (text, color) in rows.items():
        print(f"  {label:18} {paint(text, color)}")
