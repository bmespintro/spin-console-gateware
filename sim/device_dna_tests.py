"""Tests of device_dna, together with the model of the DNA_PORT primitive in sim/models/."""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge


@cocotb.test
async def reads_the_whole_number(dut):
    """The DNA appears after 57 slow clocks of 16 cycles each, and is 0 until then."""
    dut.rst.value = 1
    Clock(dut.clk, 8, "ns").start()
    await ClockCycles(dut.clk, 3, FallingEdge)
    dut.rst.value = 0

    await ClockCycles(dut.clk, 57 * 16 - 1, FallingEdge)
    assert int(dut.dna.value) == 0
    await FallingEdge(dut.clk)
    assert int(dut.dna.value) == int(dut.SIM_DNA.value)
