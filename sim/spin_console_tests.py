"""Tests of the complete design through its registers.

The modules have their own tests, so these only have to show that everything is connected.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

# register addresses, relative to 0x4000_0000
ID = 0x0_0000
DNA_LO = 0x0_0004
DNA_HI = 0x0_0008
LED = 0x0_0030
ERRORS = 0x1_0010
IDLE_DIG = 0x1_0048
CTRL = 0x1_1000
DIG_FIFO = 0x1_1008
DIG_T_LO = 0x1_100C
DIG_T_HI = 0x1_1010
DIG_STATE = 0x1_1014
DIG_COMMIT = 0x1_1018
PROGRAM = 0x2_0000

# An AXI access without an answer would wait forever, so every test has a time limit.
LIMIT = {"timeout_time": 100, "timeout_unit": "us"}


async def start(dut):
    """Reset everything. The registers are 0 afterwards, and t_now starts from 0."""
    dut.s_axi_awvalid.value = 0
    dut.s_axi_wvalid.value = 0
    dut.s_axi_arvalid.value = 0
    dut.s_axi_bready.value = 1
    dut.s_axi_rready.value = 1
    dut.aresetn.value = 0
    Clock(dut.aclk, 8, "ns").start()
    for _ in range(3):
        await FallingEdge(dut.aclk)
    dut.aresetn.value = 1


async def write(dut, address, data):
    """One AXI write. When it returns, the register has its new value."""
    dut.s_axi_awaddr.value = address
    dut.s_axi_wdata.value = data
    dut.s_axi_wstrb.value = 0xF
    dut.s_axi_awvalid.value = 1
    dut.s_axi_wvalid.value = 1
    while not dut.s_axi_awready.value:
        await FallingEdge(dut.aclk)
    await FallingEdge(dut.aclk)  # the rising edge in between was the handshake
    dut.s_axi_awvalid.value = 0
    dut.s_axi_wvalid.value = 0
    await FallingEdge(dut.aclk)


async def read(dut, address):
    """One AXI read."""
    dut.s_axi_araddr.value = address
    dut.s_axi_arvalid.value = 1
    while not dut.s_axi_arready.value:
        await FallingEdge(dut.aclk)
    await FallingEdge(dut.aclk)
    dut.s_axi_arvalid.value = 0
    while not dut.s_axi_rvalid.value:
        await FallingEdge(dut.aclk)
    data = int(dut.s_axi_rdata.value)
    await FallingEdge(dut.aclk)
    return data


async def queue(dut, deadline, state):
    """Queue one change of the digital outputs."""
    await write(dut, DIG_T_LO, deadline & 0xFFFF_FFFF)
    await write(dut, DIG_T_HI, deadline >> 32)
    await write(dut, DIG_STATE, state)
    await write(dut, DIG_COMMIT, 1)


async def pins_at(dut, time):
    """Wait until the given time and return the pins."""
    assert int(dut.t_now.value) <= time, "this time is already over"
    while int(dut.t_now.value) < time:
        await FallingEdge(dut.aclk)
    return int(dut.dio_o.value)


@cocotb.test(**LIMIT)
async def identifies_itself(dut):
    """The ID register has the value of a development build."""
    await start(dut)
    assert await read(dut, ID) == 0x5350_4300


@cocotb.test(**LIMIT)
@cocotb.parametrize(pin=range(8))
async def idle_state_reaches_the_pins(dut, pin):
    """Each bit of the idle state sets its own pin and no other."""
    await start(dut)
    await write(dut, IDLE_DIG, 1 << pin)
    await FallingEdge(dut.aclk)  # the pin register follows one cycle later
    assert int(dut.dio_o.value) == 1 << pin


@cocotb.test(**LIMIT)
async def change_reaches_the_pins_on_time(dut):
    """A change from the registers is on the pins two cycles after its deadline."""
    await start(dut)
    await queue(dut, 500, 0x3C)
    assert await read(dut, DIG_FIFO) == 1
    assert await pins_at(dut, 501) == 0
    assert await pins_at(dut, 502) == 0x3C
    assert await read(dut, DIG_FIFO) == 0


@cocotb.test(**LIMIT)
async def stop_brings_back_the_idle_state(dut):
    """STOP drops the waiting change and brings back the idle state."""
    await start(dut)
    await write(dut, IDLE_DIG, 0xA5)
    await queue(dut, 200, 0x3C)
    await queue(dut, 1000, 0x55)
    assert await pins_at(dut, 300) == 0x3C
    await write(dut, CTRL, 1)
    assert await pins_at(dut, 400) == 0xA5
    assert await pins_at(dut, 1100) == 0xA5
    assert await read(dut, DIG_FIFO) == 0


@cocotb.test(**LIMIT)
async def leds_and_dna_are_connected(dut):
    """The LED register reaches the pins, and the DNA arrives in its registers."""
    await start(dut)
    await write(dut, LED, 0x5)
    assert int(dut.led_o.value) == 0x05
    await ClockCycles(dut.aclk, 57 * 16, FallingEdge)
    assert await read(dut, DNA_LO) == 0x89AB_CDEF
    assert await read(dut, DNA_HI) == 0x0123_4567


@cocotb.test(**LIMIT)
async def late_change_sets_the_error_flag(dut):
    """The late flag gets from the synthesiser to the ERRORS register."""
    await start(dut)
    await queue(dut, 0, 0x11)
    await ClockCycles(dut.aclk, 5, FallingEdge)  # it has to pass through the FIFO first
    assert await read(dut, ERRORS) == 0x01


@cocotb.test(**LIMIT)
async def program_memory_is_connected(dut):
    """The CPU can write and read the program memory without disturbing the registers."""
    await start(dut)
    await write(dut, LED, 0x5)
    for offset in (0x0, 0x4, 0x30, 0x7FFC):  # LED has offset 0x30 in its own block
        await write(dut, PROGRAM + offset, 0xABCD_0000 + offset)
    for offset in (0x0, 0x4, 0x30, 0x7FFC):
        assert await read(dut, PROGRAM + offset) == 0xABCD_0000 + offset
    assert await read(dut, LED) == 0x05
