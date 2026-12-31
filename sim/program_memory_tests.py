"""Tests of the program memory module"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge

PMEM_ADDR = 0x2_0000


async def start(dut):
    """Reset the registers, with 0 at all inputs."""
    for port in ("wr_en", "wr_addr", "wr_data", "wr_strb", "rd_addr", "rd_data"):
        getattr(dut, port).value = 0
    for port in ("running", "pc", "instruction"):
        getattr(dut, port).value = 0
    Clock(dut.clk, 8, "ns").start()
    await ClockCycles(dut.clk, 3, FallingEdge)


async def write(dut, address, data, strobe=0xF):
    dut.wr_addr.value = address
    dut.wr_data.value = data
    dut.wr_strb.value = strobe
    dut.wr_en.value = 1
    await FallingEdge(dut.clk)
    dut.wr_en.value = 0


async def read(dut, address):
    dut.rd_addr.value = address
    await FallingEdge(dut.clk)
    return int(dut.rd_data.value)


async def rw(dut, address, data, strobe=0xF) -> bool:
    """Read and write an address, check if it stuck"""
    await write(dut, address, data, strobe)
    return (await read(dut, address)) == data


def randword():
    return random.randrange(0, 1 << 32)


@cocotb.test
async def single_write_reads_back(dut):
    """A write goes through and can be read back."""
    await start(dut)
    for _ in range(2000):
        word = random.randrange(0, 1 << 32)
        assert await rw(dut, PMEM_ADDR, word)


@cocotb.test
async def sequential_write_reads_back(dut):
    """The full memory can be written and read sequenctially."""
    await start(dut)
    # Fill up the test array. Would be easier with numpy,
    # but I'm not pulling it in just for this.
    n = 8192
    data = []
    for _ in range(n):
        data.append(random.randrange(0, 1 << 32))

    # Write all the data
    for i in range(n):
        await write(dut, PMEM_ADDR + 4 * i, data[i])

    # Read it all back
    for i in range(n):
        assert await read(dut, PMEM_ADDR + 4 * i) == data[i]


@cocotb.test
async def random_write_reads_back(dut):
    """The full memory can be written and read in a random order."""
    await start(dut)

    n = 8192
    data = []
    for _ in range(n):
        data.append(random.randrange(0, 1 << 32))

    # Generate random order
    order = list(range(8192))
    random.shuffle(order)

    # Write all the data
    for i in order:
        await write(dut, PMEM_ADDR + 4 * i, data[i])

    # Read it all back
    for i in order:
        assert await read(dut, PMEM_ADDR + 4 * i) == data[i]


@cocotb.test
async def running_reads_ignored(dut):
    """Reads while the decoder is running return 0"""
    await start(dut)
    for _ in range(200):
        # test a random address
        addr = PMEM_ADDR + 4 * random.randrange(0, 8192)
        value = randword()
        # Disable running so the write goes through
        dut.running.value = 0
        await write(dut, addr, value)
        # Set running to lock the memory
        dut.running.value = 1
        assert await read(dut, addr) == 0


@cocotb.test
async def running_writes_ignored(dut):
    """Writes while the decoder is running return 0"""
    await start(dut)
    for _ in range(200):
        # test a random address
        addr = PMEM_ADDR + 4 * random.randrange(0, 8192)
        value1, value2 = randword(), randword()
        # Prepare the value
        dut.running.value = 0
        await write(dut, addr, value1)
        # Write other value while running
        dut.running.value = 1
        await write(dut, addr, value2)
        # Check if the velue is the first
        dut.running.value = 0
        assert await read(dut, addr) == value1


@cocotb.test
async def decoder_reads_whole_instructions(dut):
    """While running, each pc gives its instruction one cycle later, with word 0 at the bottom."""
    await start(dut)
    program = {index: random.getrandbits(128) for index in (0, 1, 2, 1000, 2046, 2047)}
    for index, instruction in program.items():
        for word in range(4):
            data = instruction >> 32 * word & 0xFFFF_FFFF
            await write(dut, PMEM_ADDR + 16 * index + 4 * word, data)
    dut.running.value = 1
    for index, instruction in program.items():
        dut.pc.value = index
        await FallingEdge(dut.clk)
        assert int(dut.instruction.value) == instruction


@cocotb.test
async def out_of_bounds_lower_ignored(dut):
    """No access below the mapped registers"""
    await start(dut)
    for i in range(-100, 100):
        addr = PMEM_ADDR + 4 * i
        value = randword()
        expected = value if (i >= 0) else 0
        await write(dut, addr, value)
        assert await read(dut, addr) == expected


@cocotb.test
async def out_of_bounds_upper_ignored(dut):
    """No access above the mapped registers"""
    await start(dut)
    for i in range(8192 - 100, 8192 + 100):
        addr = PMEM_ADDR + 4 * i
        value = randword()
        expected = value if (i < 8192) else 0
        await write(dut, addr, value)
        assert await read(dut, addr) == expected


@cocotb.test
async def short_writes_ignores(dut):
    """Only 4 byte writes are accepted"""
    await start(dut)
    for strobe in range(1, 0xF + 1):
        # Prepare register
        await write(dut, PMEM_ADDR + 0x10, 0x4D13_B881, 0xF)
        # Write the test word
        await write(dut, PMEM_ADDR + 0x10, 0x7D54_3816, strobe)

        # We only expect the write to go through with strobe=0xF
        expected = 0x7D54_3816 if strobe == 0xF else 0x4D13_B881
        assert await read(dut, PMEM_ADDR + 0x10) == expected


@cocotb.test
async def only_word_boundary_reads(dut):
    """Only reads on word boundaries are accepted"""
    await start(dut)
    # Prefill it with all ones, so any substring is the same and distinct from 0
    for i in range(8192):
        await write(dut, PMEM_ADDR + 4 * i, 0xFFFF_FFFF)

    for i in range(1000):
        expected = 0xFFFF_FFFF if (i % 4 == 0) else 0
        assert await read(dut, PMEM_ADDR + i) == expected


@cocotb.test
async def only_word_boundary_writes(dut):
    """Only writes on word boundaries are accepted"""
    await start(dut)
    for i in range(4):
        # prepare test region with all ones
        for j in [0, 1]:
            await write(dut, PMEM_ADDR + 4 * j, 0xFFFF_FFFF)

        # write the test register
        await write(dut, PMEM_ADDR + i, 0x0)
        # First word should be 0 if i == 0, second word is never 0
        assert await read(dut, PMEM_ADDR) == (0 if i == 0 else 0xFFFF_FFFF)
        assert await read(dut, PMEM_ADDR + 4) == 0xFFFF_FFFF
