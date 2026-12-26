"""check_registers.py - compares docs/registers.md with rtl/registers.v.

    python3 scripts/check_registers.py

The register map is written by hand, so it can get out of step with the Verilog. This
compares the address and the access type (R, W or R/W) of every register.
"""

import re
import sys
from pathlib import Path

BASE = 0x4000_0000
root = Path(__file__).parent.parent
verilog = (root / "rtl/registers.v").read_text()
page = (root / "docs/registers.md").read_text()

# Verilog, addresses: "HOUSEKEEPING = 19'h0_0000" is the start of a block, and
# "LED = HOUSEKEEPING + 19'h030" a register in it
blocks = dict(re.findall(r"(\w+)\s*=\s*19'h(\w+)", verilog))
addresses = re.findall(r"(\w+)\s*=\s*(\w+)\s*\+\s*19'h(\w+)", verilog)

# Verilog, access types: a register is readable or writable if it has a line like
# "LED: ..." in the case statement for reads or writes
reads = re.search(r"case \(rd_addr\)(.*?)endcase", verilog, re.DOTALL)[1]
writes = re.search(r"case \(wr_addr\)(.*?)endcase", verilog, re.DOTALL)[1]
readable = re.findall(r"^\s*(\w+):", reads, re.MULTILINE)
writable = re.findall(r"^\s*(\w+):", writes, re.MULTILINE)

in_verilog = {}
for name, block, offset in addresses:
    address = BASE + int(blocks[block], 16) + int(offset, 16)
    access = "/".join("R" * (name in readable) + "W" * (name in writable))
    in_verilog[name] = f"0x{address:_X} {access}"

# Page: "| `0x4000_0030` | [LED](#led) | R/W | ..."
rows = re.findall(r"^\| `(0x\w+)` \| \[(\w+)\]\(.*?\) \| (\S+) \|", page, re.MULTILINE)
in_page = {name: f"{address} {access}" for address, name, access in rows}

errors = 0
for name in sorted(in_verilog.keys() | in_page.keys()):
    if in_verilog.get(name) != in_page.get(name):
        errors += 1
        print(
            f"{name}: {in_verilog.get(name, 'missing')} in rtl/registers.v, "
            f"but {in_page.get(name, 'missing')} in docs/registers.md"
        )

if errors or not in_verilog:
    sys.exit("check_registers.py: the register map does not match the Verilog")
print(f"check_registers.py: {len(in_verilog)} registers match")
