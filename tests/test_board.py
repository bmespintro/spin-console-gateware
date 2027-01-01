"""Tests of the gateware on a real board.

The simulation already covers the details. These show that the build, the clock and the
connection to the CPU work, which only the real FPGA can tell.

All states here only use bits 15:8, the outputs without a pin. So the tests can run while an
experiment is connected, because the pins stay low.
"""

import os
import random
import time

SECOND = 125_000_000  # clock cycles

# bits of CTRL
START, STOP = 0b01, 0b10

# opcodes, not final
DIG, SET, DJNZ, GOTO, END = 0x01, 0x20, 0x23, 0xFE, 0xFF


def test_version(board):
    """ID and VERSION belong to the bitstream that was just built."""
    _, version, release = os.environ["VERSION"].split()
    assert board.read("ID") == 0x5350_4300 | int(release)
    assert board.read("VERSION") == int(version)


def test_dna(board):
    """The chip has a DNA, and reading it twice gives the same number."""
    dna = board.read("DNA_HI") << 32 | board.read("DNA_LO")
    print(f"DNA {dna:#x}")
    assert 0 < dna < 2**57 - 1
    assert board.read("DNA_HI") << 32 | board.read("DNA_LO") == dna


def test_clock(board):
    """T_NOW counts 125 million cycles per second, within 1 % because of the network."""
    start, first = time.monotonic(), board.now()
    time.sleep(2)
    stop, last = time.monotonic(), board.now()
    assert abs((last - first) / (stop - start) / SECOND - 1) < 0.01


def test_leds(board):
    """The CPU controls LEDs 3:0 but not the status LEDs."""
    board.write("LED", 0x75)
    assert board.read("LED") & 0x7F == 0x05  # without LED 7, because it blinks


def test_unused_address(board):
    """An address without a register reads 0 and doesn't freeze the CPU."""
    assert board.read(0x7_FFFC) == 0


def test_idle_state(board):
    """The idle state reaches the outputs."""
    board.write("IDLE_DIG", 0xA500)
    assert board.read("OUT_STATE") == 0xA500


def test_change_on_time(board):
    """A change waits for its deadline, half a second ahead, and then plays."""
    deadline = board.now() + SECOND // 2
    board.queue(deadline, 0x3C00)
    assert board.read("DIG_FIFO") == 1
    assert board.read("OUT_STATE") == 0
    assert board.now() < deadline, "the connection is too slow for this test"
    board.wait_until(deadline)
    assert board.read("OUT_STATE") == 0x3C00
    assert board.read("DIG_FIFO") == 0
    assert board.read("ERRORS") == 0


def test_late_change(board):
    """A change with a deadline in the past plays at once and sets the late flag."""
    board.queue(0, 0x3C00)
    assert board.read("OUT_STATE") == 0x3C00
    assert board.read("ERRORS") == 0x01


def test_full_fifo(board):
    """17 changes fit and play in order, the 18th is ignored and sets the refused flag."""
    deadline = board.now() + SECOND
    for i in range(18):
        board.queue(deadline + i * SECOND // 10, (i + 1) << 8)
    assert board.read("DIG_FIFO") == 17
    assert board.read("ERRORS") == 0x80
    assert board.now() < deadline, "the connection is too slow for this test"
    assert board.watch(3.5) == [i << 8 for i in range(18)]


def test_stop(board):
    """STOP drops all waiting changes and brings back the idle state."""
    board.queue(0, 0x3C00)
    for i in range(5):
        board.queue(board.now() + 60 * SECOND + i, 0xFF00)
    assert board.read("DIG_FIFO") == 5
    assert board.read("OUT_STATE") == 0x3C00
    board.write("CTRL", STOP)
    assert board.read("DIG_FIFO") == 0
    assert board.read("OUT_STATE") == 0


def test_program_memory(board):
    """Words in the program memory read back, including the first and the last one."""
    offsets = [0x2_0000, 0x2_7FFC, *random.sample(range(0x2_0004, 0x2_7FFC, 4), 100)]
    words = {offset: random.getrandbits(32) for offset in offsets}
    for offset, word in words.items():
        board.write(offset, word)
    for offset, word in words.items():
        assert board.read(offset) == word


def test_program(board):
    """A program plays all its states once, and everything is off afterwards."""
    half = SECOND // 2
    board.load([(DIG, half, 0x0F00, 0x0100), (DIG, half, 0xF000, 0x2000), (END, half, 0, 0)])
    board.write("CTRL", START)
    assert board.watch(2) == [0, 0x0100, 0x2100, 0]
    assert board.read("STATUS") == 0
    assert board.read("ERRORS") == 0


def test_endless_program(board):
    """A loop goes on until STOP, which halts the decoder and the outputs."""
    step = SECOND // 10
    board.load([(DIG, step, 0xFF00, 0x0100), (DIG, step, 0xFF00, 0x0200), (GOTO, 0, 0, 0)])
    board.write("CTRL", START)
    assert len(board.watch(3)) > 25
    assert board.read("STATUS") == 0b0011  # decoding and running
    board.write("CTRL", STOP)
    assert board.watch(1) == [0]
    assert board.read("STATUS") == 0
    assert board.read("ERRORS") == 0


def test_loops(board):
    """DJNZ plays a loop inside a loop the right number of times."""
    step = SECOND // 10
    inner = [(DIG, step, 0xFF00, 0x0200), (DIG, step, 0xFF00, 0x0300), (DJNZ, 0, 0, 3, 15)]
    # R1 jumps twice and R15 once, so the loops play three times and twice
    program = [(SET, 0, 0, 2, 1), (DIG, step, 0xFF00, 0x0100), (SET, 0, 0, 1, 15), *inner]
    board.load([*program, (DJNZ, 0, 0, 1, 1), (END, step, 0, 0)])
    board.write("CTRL", START)
    assert board.watch(2.5) == [0, *3 * [0x0100, 0x0200, 0x0300, 0x0200, 0x0300], 0]
    assert board.read("STATUS") == 0
    assert board.read("ERRORS") == 0


def test_unknown_opcode(board):
    """An unknown opcode drops everything before it and sets its error flag."""
    board.load([(DIG, SECOND // 2, 0xFF00, 0x0100), (0x77, 0, 0, 0)])
    board.write("CTRL", START)
    assert board.watch(1) == [0]
    assert board.read("ERRORS") == 0x10
