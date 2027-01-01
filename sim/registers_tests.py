"""Tests of the registers, without the AXI bridge and the modules behind them."""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

# register addresses, relative to 0x4000_0000
ID = 0x0_0000
DNA_LO = 0x0_0004
DNA_HI = 0x0_0008
LED = 0x0_0030
VERSION = 0x0_006C
CTRL = 0x1_0004
STATUS = 0x1_000C
ERRORS = 0x1_0010
PC = 0x1_0014
T_NOW_LO = 0x1_0020
T_NOW_HI = 0x1_0024
IDLE_DIG = 0x1_0048
OUT_STATE = 0x1_0054
DIG_COMMIT = 0x1_1018

# bits of CTRL
START, STOP, CLEAR_ERRORS = 0b0001, 0b0010, 0b1000


async def start(dut):
    """Reset the registers, with 0 at all inputs."""
    for port in ("wr_en", "wr_addr", "wr_data", "wr_strb", "rd_en", "rd_addr"):
        getattr(dut, port).value = 0
    for port in ("dna", "led_status", "t_now", "dig_state", "dig_ready", "dig_late", "dig_level"):
        getattr(dut, port).value = 0
    for port in ("dec_running", "dec_pc", "dec_bad_opcode"):
        getattr(dut, port).value = 0
    dut.rst.value = 1
    Clock(dut.clk, 8, "ns").start()
    await ClockCycles(dut.clk, 3, FallingEdge)
    dut.rst.value = 0


async def write(dut, address, data, strobe=0xF):
    dut.wr_addr.value = address
    dut.wr_data.value = data
    dut.wr_strb.value = strobe
    dut.wr_en.value = 1
    await FallingEdge(dut.clk)
    dut.wr_en.value = 0


async def read(dut, address):
    dut.rd_addr.value = address
    dut.rd_en.value = 1
    await FallingEdge(dut.clk)
    dut.rd_en.value = 0
    return int(dut.rd_data.value)


@cocotb.test
async def id_and_version_are_read_only(dut):
    """ID and VERSION have the values from the build, and writing changes nothing."""
    await start(dut)
    for _ in range(2):
        assert await read(dut, ID) == 0x5350_4301
        assert await read(dut, VERSION) == 0x0001_0203
        await write(dut, ID, 0xFFFF_FFFF)
        await write(dut, VERSION, 0xFFFF_FFFF)


@cocotb.test
async def dna_comes_in_two_halves(dut):
    """DNA_LO has the lower 32 bits and DNA_HI the other 25."""
    await start(dut)
    dut.dna.value = 0x123_4567_89AB_CDEF
    assert await read(dut, DNA_LO) == 0x89AB_CDEF
    assert await read(dut, DNA_HI) == 0x0123_4567


@cocotb.test
async def leds_are_half_write_protected(dut):
    """The CPU controls LEDs 3:0, and can only read the status LEDs 7:4."""
    await start(dut)
    dut.led_status.value = 0b1000
    await write(dut, LED, 0xFFFF_FF75)
    assert int(dut.led_user.value) == 0x5
    assert await read(dut, LED) == 0x85


@cocotb.test
async def time_halves_belong_together(dut):
    """T_NOW_HI comes from the cycle of the last T_NOW_LO read, even if the time moved on."""
    await start(dut)
    dut.t_now.value = 0x0007_FFFF_FFFF
    assert await read(dut, T_NOW_LO) == 0xFFFF_FFFF
    dut.t_now.value = 0x0008_0000_0000
    assert await read(dut, T_NOW_HI) == 0x7


@cocotb.test
async def idle_and_output_state(dut):
    """IDLE_DIG can be read back, and OUT_STATE shows the outputs instead."""
    await start(dut)
    dut.dig_state.value = 0x1234
    await write(dut, IDLE_DIG, 0xDEAD_12A5)
    assert int(dut.dig_idle.value) == 0x12A5
    assert await read(dut, IDLE_DIG) == 0x12A5
    assert await read(dut, OUT_STATE) == 0x1234


@cocotb.test
@cocotb.parametrize(strobe=[0x1, 0x3, 0x7, 0xE])
async def ignores_partial_writes(dut, strobe):
    """Only full 32-bit writes count."""
    await start(dut)
    await write(dut, IDLE_DIG, 0x12A5)
    await write(dut, IDLE_DIG, 0xFFFF, strobe)
    assert await read(dut, IDLE_DIG) == 0x12A5


@cocotb.test
@cocotb.parametrize(address=[0x0_0048, 0x1_1048, 0x5_0048])
async def ignores_unused_addresses(dut, address):
    """The offset of IDLE_DIG in a different block reads 0 and doesn't reach IDLE_DIG."""
    await start(dut)
    await write(dut, IDLE_DIG, 0x12A5)
    await write(dut, address, 0xFFFF)
    assert await read(dut, address) == 0
    assert await read(dut, IDLE_DIG) == 0x12A5


@cocotb.test
async def late_stays_until_cleared(dut):
    """One cycle of dig_late sets bit 0 of ERRORS, and only CLEAR_ERRORS clears it."""
    await start(dut)
    assert await read(dut, ERRORS) == 0
    dut.dig_late.value = 1
    await FallingEdge(dut.clk)
    dut.dig_late.value = 0
    await ClockCycles(dut.clk, 5, FallingEdge)
    assert await read(dut, ERRORS) == 0x01
    await write(dut, CTRL, CLEAR_ERRORS)
    await FallingEdge(dut.clk)
    assert await read(dut, ERRORS) == 0


@cocotb.test
async def refused_only_without_space(dut):
    """A commit sets bit 7 of ERRORS only if the FIFO isn't ready."""
    await start(dut)
    dut.dig_ready.value = 1
    await write(dut, DIG_COMMIT, 1)
    await FallingEdge(dut.clk)
    assert await read(dut, ERRORS) == 0
    dut.dig_ready.value = 0
    await write(dut, DIG_COMMIT, 1)
    await FallingEdge(dut.clk)
    assert await read(dut, ERRORS) == 0x80


@cocotb.test
async def new_error_survives_clearing(dut):
    """An error in the same cycle as the clear is not lost."""
    await start(dut)
    await write(dut, CTRL, CLEAR_ERRORS)
    dut.dig_late.value = 1
    await FallingEdge(dut.clk)
    dut.dig_late.value = 0
    assert await read(dut, ERRORS) == 0x01


@cocotb.test
async def unknown_opcode_sets_its_flag(dut):
    """One cycle of dec_bad_opcode sets bit 4 of ERRORS."""
    await start(dut)
    dut.dec_bad_opcode.value = 1
    await FallingEdge(dut.clk)
    dut.dec_bad_opcode.value = 0
    await FallingEdge(dut.clk)
    assert await read(dut, ERRORS) == 0x10


@cocotb.test
async def start_and_stop_are_single_pulses(dut):
    """START and STOP reach the decoder for exactly one cycle, and only their own output."""
    await start(dut)
    for bits, expected in ((START, (1, 0)), (STOP, (0, 1)), (CLEAR_ERRORS, (0, 0))):
        await write(dut, CTRL, bits)
        seen = [0, 0]
        for _ in range(5):
            seen[0] += int(dut.dec_start.value)
            seen[1] += int(dut.dec_stop.value)
            await FallingEdge(dut.clk)
        assert tuple(seen) == expected


@cocotb.test
async def status_shows_decoding_and_running(dut):
    """DECODING is the decoder alone, RUNNING lasts until the last change has played."""
    await start(dut)
    for decoding, changes, expected in ((0, 0, 0b00), (1, 0, 0b11), (1, 5, 0b11), (0, 1, 0b01)):
        dut.dec_running.value = decoding
        dut.dig_level.value = changes
        await ClockCycles(dut.clk, 2, FallingEdge)
        assert await read(dut, STATUS) == expected


@cocotb.test
async def status_shows_any_error(dut):
    """Bit 3 of STATUS is 1 as long as there is an error."""
    await start(dut)
    dut.dig_late.value = 1
    await FallingEdge(dut.clk)
    dut.dig_late.value = 0
    await FallingEdge(dut.clk)
    assert await read(dut, STATUS) == 0b1000


@cocotb.test
async def program_counter_can_be_read(dut):
    """PC has all 11 bits."""
    await start(dut)
    dut.dec_pc.value = 0x5A5
    assert await read(dut, PC) == 0x5A5
