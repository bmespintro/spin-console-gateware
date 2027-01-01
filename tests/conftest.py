"""Connects the tests in this folder to a board.

The tests run on the PC and use the registers through a small Python script on the board, over
SSH. "make test" loads the gateware first. That matters, because reading an address that the
FPGA doesn't answer freezes the board.
"""

import os
import re
import select
import shlex
import subprocess
import time
from pathlib import Path

import pytest

# The register names and their addresses, from the documentation
PAGE = (Path(__file__).parent.parent / "docs" / "registers.md").read_text()
ROWS = re.findall(r"^\| `(0x\w+)` \| \[(\w+)\]", PAGE, re.MULTILINE)
REGISTERS = {name: int(address, 16) - 0x4000_0000 for address, name in ROWS}

PROGRAM = 0x2_0000  # offset of the program memory

# bits of CTRL
START, STOP, CLEAR_ERRORS = 0b0001, 0b0010, 0b1000

# This part runs on the board. A line with an offset reads that register, and a line with an
# offset and a value writes it. Only reads get an answer, so many writes can follow each other
# without waiting for the network.
AGENT = """
import mmap, os, sys
fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
regs = memoryview(mmap.mmap(fd, 0x80000, offset=0x40000000)).cast("I")
for line in sys.stdin:
    offset, *value = map(int, line.split())
    if value:
        regs[offset // 4] = value[0]
    else:
        print(regs[offset // 4], flush=True)
"""


class Board:
    def __init__(self, host):
        self.ssh = subprocess.Popen(
            ["ssh", f"root@{host}", f"python3 -u -c {shlex.quote(AGENT)}"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            bufsize=1,
        )

    def write(self, name, value):
        """Write a register by its name, or by its offset from 0x4000_0000."""
        self.ssh.stdin.write(f"{REGISTERS.get(name, name)} {value}\n")

    def read(self, name, timeout=5):
        """Read a register by its name, or by its offset from 0x4000_0000."""
        offset = REGISTERS.get(name, name)
        self.ssh.stdin.write(f"{offset}\n")
        if not select.select([self.ssh.stdout], [], [], timeout)[0]:
            self.ssh.kill()
            pytest.exit(f"no answer from {offset:#x}. If the board is frozen, power-cycle it.")
        answer = self.ssh.stdout.readline()
        if not answer:
            pytest.exit("the connection to the board has ended")
        return int(answer)

    def now(self):
        low = self.read("T_NOW_LO")  # the lower half has to be first
        return self.read("T_NOW_HI") << 32 | low

    def queue(self, deadline, state):
        """Queue one change of the digital outputs."""
        self.write("DIG_T_LO", deadline & 0xFFFF_FFFF)
        self.write("DIG_T_HI", deadline >> 32)
        self.write("DIG_STATE", state)
        self.write("DIG_COMMIT", 1)

    def load(self, program):
        """Write instructions: (opcode, delta, mask, value), plus the register if it has one."""
        for i, (opcode, delta, mask, value, *register) in enumerate(program):
            top = opcode << 24 | sum(register) << 16
            for j, word in enumerate((mask << 16 | value, 0, delta, top)):
                self.write(PROGRAM + 16 * i + 4 * j, word)

    def watch(self, seconds):
        """Return the states that the outputs go through."""
        states = [self.read("OUT_STATE")]
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            state = self.read("OUT_STATE")
            if state != states[-1]:
                states.append(state)
        return states

    def reset(self):
        self.write("IDLE_DIG", 0)
        self.write("CTRL", STOP)
        self.write("LED", 0)
        self.write("CTRL", CLEAR_ERRORS)

    def wait_until(self, deadline):
        while self.now() < deadline:
            time.sleep(0.01)


@pytest.fixture(scope="session")
def connection():
    board = Board(os.environ["HOST"])
    # the first answer takes longer, and SSH may ask for the password
    if board.read("ID", timeout=60) >> 4 != 0x5350430:
        pytest.exit("this is not the spin-console gateware")
    yield board
    board.ssh.kill()


@pytest.fixture
def board(connection, request, record_property):
    """The board in a known state: nothing is queued, and all outputs, LEDs and errors are off."""
    record_property("description", (request.function.__doc__ or "").split("\n")[0])
    connection.reset()
    yield connection
    connection.reset()


def pytest_terminal_summary(terminalreporter):
    """List all tests with their descriptions, like in the simulation."""
    out = terminalreporter
    out.write_line("")
    out.write_line(os.environ["HOST"], bold=True)
    for report in out.getreports("passed") + out.getreports("failed"):
        if report.passed:
            out.write("  PASS", green=True)
        else:
            out.write("  FAIL", red=True)
        name = report.nodeid.split("::")[1].removeprefix("test_")
        out.write_line(f"  {name:30}  {dict(report.user_properties)['description']}")
