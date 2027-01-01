"""Tests of the decoder, with a program memory and a receiver made in Python.

The receiver collects the changes that the decoder sends, and the tests compare them with the
changes that the program should give.
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge

# Opcodes. They are not final, so everything else uses these names.
WAIT, DIG, SET, DJNZ, GOTO, END = 0x00, 0x01, 0x20, 0x23, 0xFE, 0xFF
UNKNOWN = 0x77

LEAD = 1024  # T_LEAD
IDLE = 0xA5A5


def wait(delta):
    return WAIT << 120 | delta << 64


def dig(delta, mask, value):
    return DIG << 120 | delta << 64 | mask << 16 | value


def goto(target, delta=0):
    return GOTO << 120 | delta << 64 | target


def set_register(register, value, delta=0):
    return SET << 120 | register << 112 | delta << 64 | value


def djnz(register, target, delta=0):
    return DJNZ << 120 | register << 112 | delta << 64 | target


def end(delta=0):
    return END << 120 | delta << 64


async def memory(dut, program):
    """The program memory: an instruction arrives one cycle after its address."""
    address = 0
    while True:
        dut.instr.value = program[address] if address < len(program) else 0
        address = int(dut.pc.value) if dut.pc.value.is_resolvable else 0
        await FallingEdge(dut.clk)


async def clock_time(dut):
    while True:
        await FallingEdge(dut.clk)
        dut.t_now.value = int(dut.t_now.value) + 1


async def start(dut, program):
    """Reset the decoder and load a program."""
    dut.start.value = 0
    dut.stop.value = 0
    dut.t_now.value = 5000
    dut.dig_idle.value = IDLE
    dut.dig_tx_ready.value = 1
    dut.rst.value = 1
    Clock(dut.clk, 8, "ns").start()
    await ClockCycles(dut.clk, 3, FallingEdge)
    dut.rst.value = 0
    cocotb.start_soon(memory(dut, program))
    cocotb.start_soon(clock_time(dut))
    await ClockCycles(dut.clk, 3, FallingEdge)


async def press_start(dut):
    """One cycle of START. Returns the time where the program begins."""
    dut.start.value = 1
    await RisingEdge(dut.clk)
    begin = int(dut.t_now.value) + LEAD
    await FallingEdge(dut.clk)
    dut.start.value = 0
    return begin


async def receive(dut, cycles, readiness=1.0):
    """Collect (deadline, state) for some cycles, being ready only part of the time."""
    changes = []
    for _ in range(cycles):
        ready = random.random() < readiness
        dut.dig_tx_ready.value = ready
        # the handshake happens at the rising edge, with the values from before it
        if ready and dut.dig_tx_valid.value:
            packet = int(dut.dig_tx.value)
            changes.append((packet >> 16, packet & 0xFFFF))
        await FallingEdge(dut.clk)
    return changes


@cocotb.test
async def program_becomes_changes(dut):
    """Each Δt counts from the instruction before, and a change keeps the bits outside its mask."""
    await start(dut, [dig(0, 0x000F, 0x0001), wait(100), dig(20, 0x00F0, 0x00F0), end(7)])
    begin = await press_start(dut)
    assert dut.running.value == 1
    assert await receive(dut, 50) == [
        (begin, 0xA5A1),
        (begin + 120, 0xA5F1),
        (begin + 127, IDLE),
    ]
    assert dut.running.value == 0


@cocotb.test
@cocotb.parametrize(readiness=[1.0, 0.5, 0.05])
async def long_program_loses_nothing(dut, readiness):
    """300 random instructions arrive completely and in order, even if the FIFO is often full."""
    program, expected, time, state = [], [], 0, IDLE
    for _ in range(300):
        delta = random.choice([0, 1, 50, 2**32 - 1])
        time += delta
        if random.random() < 0.3:
            program.append(wait(delta))
        else:
            mask, value = random.getrandbits(16), random.getrandbits(16)
            state = state & ~mask | value & mask
            program.append(dig(delta, mask, value))
            expected.append((time, state))
    await start(dut, [*program, end(5)])
    begin = await press_start(dut)
    changes = await receive(dut, int(1000 / readiness), readiness)
    assert changes == [(begin + t, s) for t, s in [*expected, (time + 5, IDLE)]]
    assert dut.running.value == 0


@cocotb.test
async def goto_makes_an_endless_loop(dut):
    """GOTO jumps back without adding time, and its own Δt counts too."""
    await start(dut, [wait(1000), dig(10, 0xFFFF, 1), dig(20, 0xFFFF, 2), goto(1, delta=5)])
    begin = await press_start(dut)
    changes = await receive(dut, 300)
    assert len(changes) > 40
    for i, change in enumerate(changes):
        assert change == (begin + 1010 + 35 * (i // 2) + 20 * (i % 2), 1 + i % 2)
    assert dut.running.value == 1


@cocotb.test
async def unknown_opcode_halts(dut):
    """An unknown opcode gives one pulse of bad_opcode, sends nothing, and pc stays on it."""
    await start(dut, [wait(1), wait(1), UNKNOWN << 120 | 0xFFFF_FFFF, dig(0, 0xFFFF, 1), end()])
    await press_start(dut)
    pulses = 0
    for _ in range(20):
        pulses += int(dut.bad_opcode.value)
        assert dut.dig_tx_valid.value == 0
        await FallingEdge(dut.clk)
    assert pulses == 1
    assert dut.running.value == 0
    assert int(dut.pc.value) == 2


@cocotb.test
@cocotb.parametrize(after=range(8), ready=[0, 1])
async def stop_halts_at_any_time(dut, after, ready):
    """STOP halts the decoder in the next cycle, and the program can start again from the top."""
    await start(dut, [dig(3, 0xFFFF, 1), wait(2), goto(0)])
    dut.dig_tx_ready.value = ready
    await press_start(dut)
    for _ in range(after):
        await FallingEdge(dut.clk)
    dut.stop.value = 1
    await FallingEdge(dut.clk)
    dut.stop.value = 0
    for _ in range(10):
        assert dut.running.value == 0
        assert dut.dig_tx_valid.value == 0
        await FallingEdge(dut.clk)
    begin = await press_start(dut)
    assert (await receive(dut, 20))[0] == (begin + 3, 1)


@cocotb.test
async def starts_from_the_current_idle_state(dut):
    """Each run begins with the idle state at START, not with an older one."""
    await start(dut, [dig(0, 0x000F, 0x0003), end(1)])
    for idle in (0x8000, 0x0100):
        dut.dig_idle.value = idle
        begin = await press_start(dut)
        assert await receive(dut, 20) == [(begin, idle | 3), (begin + 1, idle)]


@cocotb.test
async def second_start_changes_nothing(dut):
    """START is ignored while a program is running."""
    await start(dut, [dig(5, 0xFFFF, i) for i in range(20)] + [end(5)])
    begin = await press_start(dut)
    receiver = cocotb.start_soon(receive(dut, 100))
    await ClockCycles(dut.clk, 11, FallingEdge)
    await press_start(dut)
    changes = await receiver
    assert changes == [(begin + 5 + 5 * i, i) for i in range(20)] + [(begin + 105, IDLE)]


def expected_changes(program):
    """A model of the decoder: returns (time after the start, state) for every change."""
    registers, pc, time, state, changes = [0] * 16, 0, 0, IDLE, []
    while True:
        instruction = program[pc]
        opcode, register = instruction >> 120, instruction >> 112 & 0xF
        argument = instruction & 0xFFFF_FFFF
        time += instruction >> 64 & 0xFFFF_FFFF
        pc += 1
        if opcode == DIG:
            mask, value = argument >> 16, argument & 0xFFFF
            state = state & ~mask | value & mask
            changes.append((time, state))
        elif opcode == SET:
            registers[register] = argument if register else 0
        elif opcode == DJNZ:
            if registers[register] != 0:
                registers[register] -= 1
                pc = argument
        elif opcode == END:
            return [*changes, (time, IDLE)]


async def compare(dut, program, readiness=1.0):
    """Run a program to its end and compare the changes with the model."""
    await start(dut, program)
    expected = expected_changes(program)
    begin = await press_start(dut)
    changes = await receive(dut, int((12 * len(expected) + 5000) / readiness), readiness)
    assert [(time - begin, state) for time, state in changes] == expected
    assert dut.running.value == 0


@cocotb.test
@cocotb.parametrize(count=[0, 1, 2, 100])
async def djnz_repeats_a_block(dut, count):
    """DJNZ jumps count times, so the block plays once more. A jump adds only its own delta."""
    block = [dig(5, 1, 1), dig(10, 1, 0), djnz(1, 1, delta=7)]
    await compare(dut, [set_register(1, count), *block, end(3)])


@cocotb.test
async def every_register_can_count(dut):
    """R1 to R15 hold different counts at the same time."""
    program = [set_register(r, r) for r in range(1, 16)]
    for r in range(1, 16):
        program += [dig(1, 0xFF, r), djnz(r, len(program), delta=r)]
    await compare(dut, [*program, end()])


@cocotb.test
@cocotb.parametrize(seed=range(20))
async def random_loops(dut, seed):
    """Random programs with up to four loops inside each other."""
    rng = random.Random(seed)
    program = []

    def block(depth):
        for _ in range(rng.randint(1, 4)):
            kind = rng.random()
            if depth and kind < 0.4:
                register = 4 * depth - rng.randint(1, 3)  # each depth has its own registers
                program.append(set_register(register, rng.randint(0, 3), rng.choice([0, 3])))
                top = len(program)
                block(depth - 1)
                program.append(djnz(register, top, rng.choice([0, 1, 20])))
            elif kind < 0.5:
                program.append(wait(rng.randint(0, 50)))
            else:
                mask, value = rng.getrandbits(16), rng.getrandbits(16)
                program.append(dig(rng.randint(0, 30), mask, value))

    block(4)
    await compare(dut, [*program, end(5)], rng.choice([1.0, 0.3]))


@cocotb.test
async def djnz_stops_at_zero(dut):
    """A finished counter stays 0, so another DJNZ doesn't jump with it."""
    program = [set_register(3, 2), dig(1, 0xFFFF, 1), djnz(3, 1), djnz(3, 1), djnz(3, 1), end()]
    await compare(dut, program)


@cocotb.test
async def start_clears_the_registers(dut):
    """A count that the program before left behind is gone after START."""
    program = [set_register(2, 5), end()]
    await start(dut, program)
    await press_start(dut)
    await receive(dut, 30)
    # DJNZ would jump to the DIG if R2 were still 5
    program[:] = [djnz(2, 2), end(), dig(0, 0xFFFF, 0x1234), end()]
    begin = await press_start(dut)
    assert await receive(dut, 30) == [(begin, IDLE)]


@cocotb.test
async def r0_is_always_zero(dut):
    """SET doesn't change R0, so DJNZ never jumps with it."""
    program = [set_register(0, 5), djnz(0, 3), end(), dig(0, 0xFFFF, 0x1234), end()]
    await start(dut, program)
    begin = await press_start(dut)
    assert await receive(dut, 30) == [(begin, IDLE)]
