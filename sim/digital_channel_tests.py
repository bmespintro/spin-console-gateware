"""Tests of digital_channel. Each one starts from a reset, so their order doesn't matter."""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge

IDLE = 0x12A5


async def count(dut):
    """The 48-bit clock, which spin_console.v provides in the real design."""
    while True:
        await RisingEdge(dut.clk)
        dut.t_now.value = (int(dut.t_now.value) + 1) % 2**48


async def start(dut, t_now=0):
    """Reset everything: nothing is queued and the outputs are idle."""
    dut.t_now.value = t_now
    dut.idle.value = IDLE
    dut.stop.value = 0
    dut.rx.value = 0
    dut.rx_valid.value = 0
    dut.rst.value = 1
    Clock(dut.clk, 8, "ns").start()
    for _ in range(3):
        await FallingEdge(dut.clk)
    dut.rst.value = 0
    cocotb.start_soon(count(dut))


async def queue(dut, deadline, state):
    """Offer one change for one clock cycle."""
    dut.rx.value = deadline << 16 | state
    dut.rx_valid.value = 1
    await FallingEdge(dut.clk)
    dut.rx_valid.value = 0


async def out_at(dut, time):
    """Wait until the given time and return the outputs."""
    assert int(dut.t_now.value) <= time, "this time is already over"
    while int(dut.t_now.value) < time:
        await FallingEdge(dut.clk)
    return int(dut.out.value)


@cocotb.test
async def plays_on_time(dut):
    """A single change appears one cycle after its deadline."""
    await start(dut)
    await queue(dut, 100, 0x3C)
    assert int(dut.level.value) == 1
    assert await out_at(dut, 100) == IDLE
    assert await out_at(dut, 101) == 0x3C
    assert int(dut.level.value) == 0


@cocotb.test
async def plays_on_consecutive_cycles(dut):
    """Ten changes, each one cycle after the last, all play on time."""
    await start(dut)
    for i in range(10):
        await queue(dut, 100 + i, 0x40 + i)
    for i in range(10):
        assert await out_at(dut, 101 + i) == 0x40 + i


@cocotb.test
async def refuses_the_18th_change(dut):
    """16 changes fit into the FIFO and one into the synthesiser, the next is ignored."""
    await start(dut)
    for i in range(18):
        await queue(dut, 100 + i, 0x40 + i)
    assert int(dut.level.value) == 17
    assert int(dut.rx_ready.value) == 0
    assert await out_at(dut, 200) == 0x40 + 16


@cocotb.test
async def stop_drops_everything(dut):
    """STOP empties the FIFO and the synthesiser, and the outputs go idle."""
    await start(dut)
    for i in range(5):
        await queue(dut, 100 + i, 0x40 + i)
    dut.stop.value = 1
    await FallingEdge(dut.clk)
    dut.stop.value = 0
    assert int(dut.level.value) == 0
    assert await out_at(dut, 200) == IDLE


@cocotb.test
async def deadline_in_past_plays_now(dut):
    """A deadline that has already passed will be played immediately"""
    await start(dut, 1000)
    await queue(dut, 10, 0xAA)
    assert await out_at(dut, 1002) == IDLE
    assert await out_at(dut, 1003) == 0xAA


@cocotb.test
async def deadline_in_past_flags_late(dut):
    """A deadline that has already passed will raise the late flag"""
    await start(dut, 1000)
    assert int(dut.late.value) == 0  # Nothing late yet
    await queue(dut, 10, 0xAA)
    assert int(dut.late.value) == 0  # The new deadline didn't propagate yet
    assert await out_at(dut, 1002) == IDLE  # Wait until 1002
    # At 1003, the new deadline has propagated and is due
    assert int(dut.late.value) == 1


@cocotb.test
@cocotb.parametrize(boundary=[2**32, 2**40])
async def waits_across_a_boundary(dut, boundary):
    """A change waits while the time crosses a power of two."""
    await start(dut, t_now=boundary - 20)
    await queue(dut, boundary + 20, 0x3C)
    assert await out_at(dut, boundary + 20) == IDLE
    assert await out_at(dut, boundary + 21) == 0x3C
