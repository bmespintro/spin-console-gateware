"""Builds each module with Icarus and runs its cocotb tests. "make sim" starts it."""

from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

ROOT = Path(__file__).parent.parent
SOURCES = sorted(ROOT.glob("rtl/*.v")) + sorted(ROOT.glob("sim/models/*.v"))

# The small modules come before those that contain them. So if several fail, look at the first.
# For a new module, add its name here and write its tests in <module>_tests.py.
MODULES = [
    "device_dna",
    "registers",
    "fifo",
    "digitalio",
    "digital_channel",
    "program_memory",
    "decoder",
    "spin_console",
]

# Verilog parameters for the modules that need other values than the defaults
PARAMETERS = {
    "registers": {"GATEWARE_VERSION": 0x0001_0203, "RELEASE": 1},
    "fifo": {"WIDTH": 8, "ADDR_BITS": 2},
}


@pytest.mark.parametrize("module", MODULES)
def test_module(module, record_property):
    build_dir = ROOT / "build" / "sim" / module
    results = build_dir / "results.xml"
    results.unlink(missing_ok=True)
    # conftest.py uses these for the list of tests
    record_property("module", module)
    record_property("results", str(results))

    runner = get_runner("icarus")
    # Only this module and what it uses is built, so an unfinished top level breaks nothing else.
    # waves=True writes <module>.fst into the build folder. That needs Icarus' SystemVerilog
    # mode, so "make lint" is what keeps our sources plain Verilog.
    runner.build(
        sources=SOURCES,
        hdl_toplevel=module,
        build_args=["-Wall"],
        parameters=PARAMETERS.get(module, {}),
        build_dir=build_dir,
        always=True,
        waves=True,
    )
    runner.test(
        hdl_toplevel=module,
        test_module=f"{module}_tests",
        build_dir=build_dir,
        results_xml=str(results),
        waves=True,
    )
