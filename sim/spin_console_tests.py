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
CTRL = 0x1_0004
STATUS = 0x1_000C
ERRORS = 0x1_0010
IDLE_DIG = 0x1_0048
DIG_FIFO = 0x1_1008
DIG_T_LO = 0x1_100C
DIG_T_HI = 0x1_1010
DIG_STATE = 0x1_1014
DIG_COMMIT = 0x1_1018
PROGRAM = 0x2_0000

# bits of CTRL
START, STOP = 0b01, 0b10

# opcodes, not final
DIG, SET, DJNZ, GOTO, END = 0x01, 0x20, 0x23, 0xFE, 0xFF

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


async def load(dut, program):
    """Write instructions: (opcode, delta, mask, value), plus the register if it has one."""
    for i, (opcode, delta, mask, value, *register) in enumerate(program):
        top = opcode << 24 | sum(register) << 16
        for j, word in enumerate((mask << 16 | value, 0, delta, top)):
            await write(dut, PROGRAM + 16 * i + 4 * j, word)


async def record(dut, cycles):
    """Watch the pins and return [state, number of cycles] for every state."""
    states = []
    for _ in range(cycles):
        pins = int(dut.dio_o.value)
        if states and states[-1][0] == pins:
            states[-1][1] += 1
        else:
            states.append([pins, 1])
        await FallingEdge(dut.aclk)
    return states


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
    await write(dut, CTRL, STOP)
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


@cocotb.test(**LIMIT)
async def program_plays_on_the_pins(dut):
    """A program from the CPU plays with the right lengths, and a second time after that."""
    await start(dut)
    await write(dut, IDLE_DIG, 0x80)
    await load(dut, [(DIG, 0, 0x0F, 1), (DIG, 10, 0x0F, 2), (DIG, 5, 0x0F, 3), (END, 7, 0, 0)])
    for _ in range(2):
        await write(dut, CTRL, START)
        before, *states, after = await record(dut, 1200)
        assert before[0] == after[0] == 0x80
        assert states == [[0x81, 10], [0x82, 5], [0x83, 7]]
    assert await read(dut, STATUS) == 0
    assert await read(dut, ERRORS) == 0


@cocotb.test(**LIMIT)
async def stop_ends_an_endless_loop(dut):
    """STOP halts the decoder, drops its waiting changes and brings back the idle state."""
    await start(dut)
    await write(dut, IDLE_DIG, 0x80)
    await load(dut, [(DIG, 20, 0x0F, 1), (DIG, 20, 0x0F, 2), (GOTO, 0, 0, 0)])
    await write(dut, CTRL, START)
    assert len(await record(dut, 3000)) > 90
    await write(dut, CTRL, STOP)
    await ClockCycles(dut.aclk, 3, FallingEdge)
    assert await record(dut, 1500) == [[0x80, 1500]]
    assert await read(dut, STATUS) == 0
    assert await read(dut, ERRORS) == 0


@cocotb.test(**LIMIT)
async def start_waits_for_the_last_change(dut):
    """START is ignored until the last change of the program before has played."""
    await start(dut)
    await load(dut, [(DIG, 0, 0x0F, 1), (END, 3000, 0, 0)])
    await write(dut, CTRL, START)
    await ClockCycles(dut.aclk, 1500, FallingEdge)
    assert await read(dut, STATUS) == 0b0001  # the decoder is done, but the pins are not
    await write(dut, CTRL, START)
    assert [state for state, _ in await record(dut, 6000)] == [1, 0]
    assert await read(dut, ERRORS) == 0


@cocotb.test(**LIMIT)
async def unknown_opcode_switches_off(dut):
    """An unknown opcode drops all changes before it and sets its error flag."""
    await start(dut)
    await load(dut, [(DIG, 0, 0xFF, 1), (0x77, 10, 0, 0)])
    await write(dut, CTRL, START)
    assert await record(dut, 1500) == [[0, 1500]]
    assert await read(dut, ERRORS) == 0x10


@cocotb.test(**LIMIT)
async def repeats_have_no_gap(dut):
    """A block that DJNZ repeats has the same length every time, down to the cycle."""
    await start(dut)
    block = [(DIG, 4, 1, 1), (DIG, 3, 1, 0), (DJNZ, 3, 0, 1, 1)]
    await load(dut, [(SET, 0, 0, 99, 1), *block, (END, 5, 0, 0)])  # 99 jumps, 100 times
    await write(dut, CTRL, START)
    lengths = [cycles for _, cycles in await record(dut, 2500)]
    assert lengths[1:-1] == [3] + 99 * [7, 3]  # without the idle states around it
    assert await read(dut, ERRORS) == 0
