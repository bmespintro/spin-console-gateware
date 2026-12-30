"""Tests of the FIFO. It holds only 4 words of 8 bits here, so it is quickly full and empty."""

import random
from collections import deque

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

DEPTH = 4


async def start(dut):
    """Reset the FIFO. Nothing goes in or out."""
    dut.rx.value = 0
    dut.rx_valid.value = 0
    dut.tx_ready.value = 0
    dut.rst.value = 1
    Clock(dut.clk, 8, "ns").start()
    await ClockCycles(dut.clk, 3, FallingEdge)
    dut.rst.value = 0


async def push(dut, word):
    """Offer one word for one clock cycle."""
    dut.rx.value = word
    dut.rx_valid.value = 1
    await FallingEdge(dut.clk)
    dut.rx_valid.value = 0


async def pop(dut):
    """Take one word."""
    assert dut.tx_valid.value == 1, "the FIFO is empty"
    word = int(dut.tx.value)
    dut.tx_ready.value = 1
    await FallingEdge(dut.clk)
    dut.tx_ready.value = 0
    return word


@cocotb.test
async def reset_empties_it(dut):
    """After a reset there are no words, but space for new ones."""
    await start(dut)
    await push(dut, 0x11)
    await push(dut, 0x22)
    assert int(dut.level.value) == 2
    dut.rst.value = 1
    await FallingEdge(dut.clk)
    assert int(dut.level.value) == 0
    assert dut.tx_valid.value == 0
    assert dut.rx_ready.value == 1


@cocotb.test
async def keeps_the_order(dut):
    """The first word in is the first one out, also after the pointers wrap around."""
    await start(dut)
    for i in range(3 * DEPTH):
        await push(dut, 2 * i)
        await push(dut, 2 * i + 1)
        assert await pop(dut) == 2 * i
        assert await pop(dut) == 2 * i + 1


@cocotb.test
async def refuses_words_when_full(dut):
    """The 5th word is ignored and doesn't overwrite any of the others."""
    await start(dut)
    for i in range(DEPTH):
        assert dut.rx_ready.value == 1
        await push(dut, 0x10 + i)
    assert dut.rx_ready.value == 0
    await push(dut, 0xFF)
    assert int(dut.level.value) == DEPTH
    for i in range(DEPTH):
        assert await pop(dut) == 0x10 + i
    assert dut.tx_valid.value == 0


@cocotb.test
async def ignores_reads_when_empty(dut):
    """Waiting for a word with tx_ready high doesn't disturb the pointers."""
    await start(dut)
    dut.tx_ready.value = 1
    await ClockCycles(dut.clk, 5, FallingEdge)
    dut.tx_ready.value = 0
    assert int(dut.level.value) == 0
    await push(dut, 0x11)
    assert int(dut.level.value) == 1
    assert await pop(dut) == 0x11


@cocotb.test
async def in_and_out_in_the_same_cycle(dut):
    """One word goes in while another goes out, and the level stays the same."""
    await start(dut)
    await push(dut, 0)
    await push(dut, 1)
    dut.tx_ready.value = 1
    for i in range(3 * DEPTH):
        assert int(dut.tx.value) == i
        await push(dut, i + 2)
        assert int(dut.level.value) == 2


@cocotb.test
@cocotb.parametrize(writes=[0.2, 0.5, 0.8])
async def random_traffic(dut, writes):
    """Random reads and writes, compared with a Python queue on every cycle."""
    await start(dut)
    model = deque()
    for _ in range(2000):
        assert int(dut.level.value) == len(model)
        assert dut.rx_ready.value == (len(model) < DEPTH)
        assert dut.tx_valid.value == (len(model) > 0)
        if model:
            assert int(dut.tx.value) == model[0]

        # choose the inputs for the next clock edge, and do the same with the model
        word = random.randrange(256)
        rx_valid = random.random() < writes
        tx_ready = random.random() < 1 - writes
        dut.rx.value = word
        dut.rx_valid.value = rx_valid
        dut.tx_ready.value = tx_ready
        has_space = len(model) < DEPTH
        if tx_ready and model:
            model.popleft()
        if rx_valid and has_space:
            model.append(word)
        await FallingEdge(dut.clk)
