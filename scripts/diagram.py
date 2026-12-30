"""diagram.py - turns the sources into an interactive block diagram, a single web page.

    python3 scripts/diagram.py OUTPUT.html

Yosys reads the Verilog. Its netlist has far too many parts for a readable picture, so this
draws only what has a name in the source: modules, registers, memories, and wires with logic
behind them. Everything between two of these becomes an arrow. The level above our logic comes
from tcl/block_design.tcl. scripts/diagram.html is the page that draws the result.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

root = Path(__file__).resolve().parent.parent
output = Path(sys.argv[1]).resolve()
output.parent.mkdir(parents=True, exist_ok=True)

# ---------------- let Yosys read the Verilog ----------------
rtl = [str(path.relative_to(root)) for path in sorted(root.glob("rtl/*.v"))]
models = [str(path.relative_to(root)) for path in sorted(root.glob("sim/models/*.v"))]
# (the folder for the netlist is next to the output, because Yosys from pip has its own /tmp)
with tempfile.TemporaryDirectory(dir=output.parent) as folder:
    netlist_file = Path(folder, "netlist.json")
    commands = [
        f"read_verilog {' '.join(rtl)}",
        f"read_verilog -lib {' '.join(models)}",
        "hierarchy -top spin_console",
        "proc -norom",  # always blocks become registers and multiplexers
        "opt_clean",
        "memory_collect",
        "opt_clean",
        f"write_json {netlist_file}",
    ]
    yosys = shutil.which("yosys") or "yowasp-yosys"  # the second one comes with pip
    subprocess.run([yosys, "-q", "-p", "; ".join(commands)], cwd=root, check=True)
    netlist = json.loads(netlist_file.read_text())["modules"]
sources = {name: (root / name).read_text() for name in [*rtl, "tcl/block_design.tcl"]}


def position(src):
    """Splits a position like "rtl/fifo.v:41.21-41.36" into file, line numbers and text."""
    file, *numbers = re.fullmatch(r"(.+):(\d+)\.(\d+)-(\d+)\.(\d+)", src).groups()
    line1, column1, line2, column2 = map(int, numbers)
    text = sources[file].split("\n")[line1 - 1 : line2]
    text[-1] = text[-1][: column2 - 1]
    text[0] = text[0][column1 - 1 :]
    return file, list(range(line1, line2 + 1)), " ".join(" ".join(text).split())


def pins(cell, direction):
    """All pins of a cell with this direction, as pairs of name and bits."""
    directions = cell["port_directions"]
    return [
        (pin, bits) for pin, bits in cell["connections"].items() if directions[pin] == direction
    ]


def read_module(key, module):
    """Finds the blocks of a module and the arrows between them.

    Both ends of an arrow are a pair of block and port. The module itself is the block "", and
    only blocks that are modules have ports. For the others, the port is "".
    """
    title = module["attributes"].get("hdlname", key).lstrip("\\")  # Yosys renames some modules
    file, lines, _ = position(module["attributes"]["src"])
    blocks = {}
    signals = {}  # name -> bits, for everything that an arrow can start from
    driver = {}  # bit -> block, port and signal that it comes from
    logic = {}  # bit -> operation that it comes from, before it has a block
    inputs = []  # block, port and bits, for everything that an arrow can lead to

    # Several names can stand for the same bits, for example after "assign dio_o = dig_phys".
    # The name of a port comes last, because the other one says more.
    names = {name: net["bits"] for name, net in module["netnames"].items() if not net["hide_name"]}
    names = dict(sorted(names.items(), key=lambda item: item[0] in module["ports"]))

    def add_output(block, port, signal, bits):
        signals[signal] = bits
        for bit in bits:
            driver.setdefault(bit, (block, port, signal))

    # ---------------- ports, modules, registers and memories ----------------
    for name, port in module["ports"].items():
        if port["direction"] == "input":
            add_output("", name, name, port["bits"])
        else:
            inputs.append(("", name, port["bits"]))
    for name, cell in module["cells"].items():
        kind = cell["type"]
        if kind in netlist:
            where, block_lines, _ = position(cell["attributes"]["src"])
            blocks[name] = {"kind": "module", "module": kind, "file": where, "lines": block_lines}
            blocks[name]["ports"] = [
                {"name": pin, "direction": direction}
                for direction in ("input", "output")
                for pin, _ in pins(cell, direction)
            ]
            inputs += [(name, pin, bits) for pin, bits in pins(cell, "input")]
            for pin, bits in pins(cell, "output"):
                add_output(name, pin, f"{name}.{pin}", bits)
        elif re.match(r"\$(dff|sdff|adff|aldff|dlatch|mem)", kind):
            if kind.startswith("$mem"):
                bits = cell["connections"]["RD_DATA"]
                name = cell["parameters"]["MEMID"].lstrip("\\")
                words, width = (int(cell["parameters"][key], 2) for key in ("SIZE", "WIDTH"))
                blocks[name] = {"kind": "memory", "words": words, "bits": width}
            else:
                bits = cell["connections"]["Q"]
                options = [name for name in names if bits[0] in names[name]]
                name = next((name for name in options if names[name] == bits), options[0])
                blocks[name] = {"kind": "register", "bits": len(names[name])}
                bits = names[name]
            # point to the lines that change it, such as "deadline <= rx_deadline;"
            change = re.compile(rf"\b{re.escape(name.split('.')[-1])}\s*(\[.*\]\s*)?<=")
            code = sources[file].split("\n")
            changes = [number for number in lines if change.search(code[number - 1])]
            declaration = position(cell["attributes"]["src"])[1][:1]  # nothing changes a ROM
            blocks[name] |= {"file": file, "lines": changes or declaration}
            add_output(name, "", name, bits)
            inputs += [(name, "", bits) for pin, bits in pins(cell, "input") if "CLK" not in pin]
        else:
            for _, bits in pins(cell, "output"):
                logic |= dict.fromkeys(bits, cell)

    # ---------------- logic ----------------
    # Logic gets a block if its result has a name. The position of the last operation covers
    # the whole expression, such as "busy && (t_now >= deadline)".
    for name, bits in names.items():
        operations = {
            id(logic[bit]): logic[bit] for bit in bits if bit in logic and bit not in driver
        }
        if not operations:
            continue
        places = [
            position(cell["attributes"]["src"].split("|")[-1]) for cell in operations.values()
        ]
        blocks[name] = {
            "kind": "logic",
            "bits": len(bits),
            "file": file,
            "lines": sorted({number for _, numbers, _ in places for number in numbers}),
            "text": places[0][2] if len(places) == 1 else "",
        }
        add_output(name, "", name, bits)
        inputs += [
            (name, "", bits) for cell in operations.values() for _, bits in pins(cell, "input")
        ]

    # ---------------- arrows ----------------
    # Follow every input back to something with a block, through the logic without one
    arrows = defaultdict(lambda: defaultdict(set))  # both ends -> signal -> bits
    for block, port, bits in inputs:
        todo, seen = list(bits), set()
        while todo:
            bit = todo.pop()
            if bit in seen or isinstance(bit, str):  # constants are strings
                continue
            seen.add(bit)
            if bit in driver:
                start_block, start_port, signal = driver[bit]
                arrows[(start_block, start_port), (block, port)][signal].add(bit)
            elif bit in logic:
                todo += [bit for _, bits in pins(logic[bit], "input") for bit in bits]

    def label(signal, bits):
        """The name of a signal, with the numbers of the bits if these are not all of them."""
        if len(bits) == len(signals[signal]) or blocks.get(signal, {}).get("kind") == "memory":
            return signal
        numbers = sorted((signals[signal].index(bit) for bit in bits), reverse=True)
        if len(numbers) > 1 and numbers[0] - numbers[-1] == len(numbers) - 1:
            return f"{signal}[{numbers[0]}:{numbers[-1]}]"
        return f"{signal}[{','.join(map(str, numbers))}]"

    return {
        "name": title,
        "file": file,
        "lines": lines,
        "ports": [
            {
                "name": name,
                "direction": port["direction"],
                "lines": position(module["netnames"][name]["attributes"]["src"])[1],
            }
            for name, port in module["ports"].items()
        ],
        "blocks": blocks,
        "arrows": [
            {
                "from": start,
                "to": end,
                "signals": [label(signal, bits) for signal, bits in content.items()],
                "wide": any(len(bits) > 1 for bits in content.values()),
            }
            for (start, end), content in arrows.items()
            if start != end  # a register that keeps its value
        ],
    }


def bundle(module, bus):
    """Draws all signals that start with the name of a bus as one port and one arrow."""

    def rename(name):
        return bus if name.startswith(bus + "_") else name

    for owner in [module, *module["blocks"].values()]:
        ports = owner.get("ports", [])
        members = [port for port in ports if rename(port["name"]) == bus]
        if members:
            lines = [number for port in members for number in port.get("lines", [])]
            others = [port for port in ports if port not in members]
            owner["ports"] = [{"name": bus, "direction": "bus", "lines": lines}, *others]
    arrows = {}
    for arrow in module["arrows"]:
        start, end = ((block, rename(port)) for block, port in (arrow["from"], arrow["to"]))
        arrow |= {"from": start, "to": end}
        known = arrows.get((start, end))
        if not known and bus in (start[1], end[1]) and (known := arrows.get((end, start))):
            known["both"] = True  # requests and answers share a line
        if known:
            known["signals"] += arrow["signals"]
            known["wide"] |= arrow["wide"]
        else:
            arrows[start, end] = arrow
    module["arrows"] = list(arrows.values())


modules = {}
for name, module in netlist.items():
    if "blackbox" not in module["attributes"]:
        modules[name] = read_module(name, module)
        bundle(modules[name], "s_axi")

# ---------------- the block design ----------------
# Only the commands that create cells and ports and connect them matter here. The first pin of
# a connection has to be the one that drives it.
tcl_file = "tcl/block_design.tcl"
tcl = sources[tcl_file].replace("\\\n", " ")
system = {
    "name": "block design",
    "file": tcl_file,
    "lines": [],
    "ports": [],
    "blocks": {},
    "arrows": [],
}
for number, line in enumerate(sources[tcl_file].split("\n"), 1):
    if match := re.match(r"create_bd_port -dir ([IO]) .*?(\w+)$", line):
        direction = "input" if match[1] == "I" else "output"
        system["ports"].append({"name": match[2], "direction": direction, "lines": [number]})
for kind, name in re.findall(r"^create_bd_cell -type \w+ -\w+ (\S+) (\w+)", tcl, re.MULTILINE):
    mentioned = re.compile(rf"[ /]{name}(/|\]|$)")
    system["blocks"][name] = {
        "kind": "module",
        "module": kind.split(":")[2] if ":" in kind else kind,  # xilinx.com:ip:clk_wiz:6.0
        "file": tcl_file,
        "lines": [
            n for n, line in enumerate(sources[tcl_file].split("\n"), 1) if mentioned.search(line)
        ],
        "ports": [],
    }
for interface, connected in re.findall(r"^connect_bd(_intf)?_net (.*)", tcl, re.MULTILINE):
    ends = re.findall(r"\[get_bd_(?:intf_)?(?:pins|ports) (?:(\w+)/)?(\w+)\]", connected)
    for number, (block, port) in enumerate(ends):
        if block:
            direction = "bus" if interface else "input" if number else "output"
            system["blocks"][block]["ports"].append({"name": port, "direction": direction})
        if number:
            arrow = {
                "from": ends[0],
                "to": (block, port),
                "signals": ["/".join(filter(None, ends[0]))],
            }
            system["arrows"].append(arrow | {"wide": bool(interface), "both": bool(interface)})
modules["system"] = system

# ---------------- the page ----------------
page = (root / "scripts/diagram.html").read_text()
data = json.dumps({"modules": modules, "sources": sources}).replace("</", "<\\/")
output.write_text(page.replace("@DIAGRAM@", data))
print(f"Wrote {output}")
