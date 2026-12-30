"""Builds each module with Icarus and runs its cocotb tests. "make test" starts it."""

from pathlib import Path

import pytest
from cocotb_tools.runner import get_runner

ROOT = Path(__file__).parent.parent
SOURCES = sorted(ROOT.glob("rtl/*.v")) + sorted(ROOT.glob("tb/models/*.v"))


# For a new module, add its name here and write its tests in <module>_tests.py.
@pytest.mark.parametrize("module", ["digital_channel", "spin_console"])
def test_module(module, record_property):
    build_dir = ROOT / "build" / "tests" / module
    results = build_dir / "results.xml"
    results.unlink(missing_ok=True)
    # conftest.py uses these for the list of tests
    record_property("module", module)
    record_property("results", str(results))

    runner = get_runner("icarus")
    # Only this module and what it uses is built, so an unfinished top level breaks nothing else.
    # waves=True writes <module>.fst into the build folder. That needs Icarus' SystemVerilog
    # mode, so "make lint" and "make sim" are the ones that keep our sources plain Verilog.
    runner.build(
        sources=SOURCES,
        hdl_toplevel=module,
        build_args=["-Wall"],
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
