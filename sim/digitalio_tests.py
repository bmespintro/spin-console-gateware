"""Tests of the digital synthesiser, without the FIFO in front of it."""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

IDLE = 0x12A5


async def count(dut):
    """The 48-bit clock, which spin_console.v provides in the real design."""
    while True:
        await RisingEdge(dut.clk)
        dut.t_now.value = (int(dut.t_now.value) + 1) % 2**48


async def start(dut, t_now=0):
    """Reset the synthesiser. No change is waiting, and the outputs are idle."""
    dut.t_now.value = t_now
    dut.state_idle.value = IDLE
    dut.stop.value = 0
    dut.rx.value = 0
    dut.rx_valid.value = 0
    dut.rst.value = 1
    Clock(dut.clk, 8, "ns").start()
    await ClockCycles(dut.clk, 3, FallingEdge)
    dut.rst.value = 0
    cocotb.start_soon(count(dut))


async def offer(dut, deadline, state):
    """Offer one change for one clock cycle."""
    dut.rx.value = deadline << 16 | state
    dut.rx_valid.value = 1
    await FallingEdge(dut.clk)
    dut.rx_valid.value = 0


async def wait_until(dut, time):
    assert int(dut.t_now.value) <= time, "this time is already over"
    while int(dut.t_now.value) < time:
        await FallingEdge(dut.clk)


@cocotb.test
async def follows_the_idle_state(dut):
    """Before the first change, the outputs show the idle state, even if it changes."""
    await start(dut)
    assert int(dut.out.value) == IDLE
    dut.state_idle.value = 0xFFFF
    await FallingEdge(dut.clk)
    assert int(dut.out.value) == 0xFFFF


@cocotb.test
async def plays_and_holds_a_change(dut):
    """A change appears one cycle after its deadline and stays."""
    await start(dut)
    await offer(dut, 100, 0x3C)
    await wait_until(dut, 100)
    assert int(dut.out.value) == IDLE
    await wait_until(dut, 101)
    assert int(dut.out.value) == 0x3C
    await wait_until(dut, 200)
    assert int(dut.out.value) == 0x3C


@cocotb.test
async def is_ready_again_at_the_deadline(dut):
    """rx_ready is low while a change waits, and high from the cycle in which it is due."""
    await start(dut)
    assert dut.rx_ready.value == 1
    await offer(dut, 100, 0x3C)
    assert dut.rx_ready.value == 0
    await wait_until(dut, 99)
    assert dut.rx_ready.value == 0
    await wait_until(dut, 100)
    assert dut.rx_ready.value == 1
    await wait_until(dut, 101)
    assert dut.rx_ready.value == 1


@cocotb.test
async def takes_the_next_change_while_playing(dut):
    """A change that is taken at the deadline of the previous one can play right after it."""
    await start(dut)
    await offer(dut, 100, 0x11)
    await wait_until(dut, 100)
    await offer(dut, 101, 0x22)
    assert int(dut.out.value) == 0x11
    await FallingEdge(dut.clk)
    assert int(dut.out.value) == 0x22


@cocotb.test
async def ignores_offers_while_waiting(dut):
    """An offer while rx_ready is low doesn't replace the waiting change."""
    await start(dut)
    await offer(dut, 100, 0x11)
    await offer(dut, 50, 0x22)
    await wait_until(dut, 100)
    assert int(dut.out.value) == IDLE
    await wait_until(dut, 101)
    assert int(dut.out.value) == 0x11
    await wait_until(dut, 200)
    assert int(dut.out.value) == 0x11


@cocotb.test
async def plays_late_changes_at_once(dut):
    """If the deadline has already passed, the change appears two cycles after the offer."""
    await start(dut, t_now=1000)
    await offer(dut, 100, 0x3C)
    assert int(dut.out.value) == IDLE
    await FallingEdge(dut.clk)
    assert int(dut.out.value) == 0x3C


@cocotb.test
async def late_changes_raise_late(dut):
    """If the deadline has already passed, raise the late flag only when due"""
    await start(dut, t_now=1000)
    assert int(dut.late.value) == 0
    await offer(dut, 100, 0x3C)
    assert int(dut.late.value) == 1
    await FallingEdge(dut.clk)
    assert int(dut.late.value) == 0

    # on time, it stays low
    await offer(dut, 1100, 0x55)
    await wait_until(dut, 1100)
    assert int(dut.late.value) == 0


@cocotb.test
async def stop_drops_the_waiting_change(dut):
    """STOP brings back the idle state, and the waiting change never plays."""
    await start(dut)
    await offer(dut, 50, 0x11)
    await wait_until(dut, 60)
    await offer(dut, 100, 0x22)
    assert int(dut.out.value) == 0x11
    dut.stop.value = 1
    await FallingEdge(dut.clk)
    dut.stop.value = 0
    assert int(dut.out.value) == IDLE
    assert dut.rx_ready.value == 1
    await wait_until(dut, 200)
    assert int(dut.out.value) == IDLE


@cocotb.test
@cocotb.parametrize(bit=[8, 16, 31, 32, 47])
async def compares_all_bits_of_the_time(dut, bit):
    """A change doesn't play early when the time is about to reach a power of two."""
    await start(dut, t_now=2**bit - 20)
    await offer(dut, 2**bit + 20, 0x3C)
    await wait_until(dut, 2**bit + 20)
    assert int(dut.out.value) == IDLE
    await wait_until(dut, 2**bit + 21)
    assert int(dut.out.value) == 0x3C


@cocotb.test
async def random_changes(dut):
    """Random deadlines, some of them late, compared with a model on every cycle."""
    await start(dut, t_now=1000)
    expected = IDLE
    waiting = None  # the deadline and state in the synthesiser
    deadline = 1000
    for _ in range(5000):
        now = int(dut.t_now.value)
        due = waiting is not None and now >= waiting[0]
        assert int(dut.out.value) == expected
        assert dut.rx_ready.value == (waiting is None or due)

        # choose the inputs for the next clock edge, and do the same with the model
        next_deadline = deadline + random.randrange(1, 5)
        state = random.randrange(2**16)
        rx_valid = random.random() < 0.7
        dut.rx.value = next_deadline << 16 | state
        dut.rx_valid.value = rx_valid
        if due:
            expected = waiting[1]
            waiting = None
        if rx_valid and waiting is None:
            waiting = (next_deadline, state)
            deadline = next_deadline
        await FallingEdge(dut.clk)
