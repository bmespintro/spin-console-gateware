# Register map

Software controls the gateware through 32-bit registers, which the board's CPU sees as memory addresses. This page lists all registers that exist in this version of the code. For the registers of a release, open this file at the tag of that release.

## Rules for all registers

- **Read `ID` first.** Other bitstreams have different registers here. If a bitstream has nothing at these addresses, a read can freeze the whole board.
- **Always access 32 bits** at an address that is divisible by 4. Shorter writes are ignored, and shorter reads can return 0.
- **Unlisted bits and addresses** read 0 and ignore writes. Write 0 to them, because later versions may use them.
- **The reset values** apply after the bitstream was loaded.

## Address ranges

| Start | Size | Contents |
| --- | --- | --- |
| `0x4000_0000` | 64 KB | [housekeeping](#housekeeping): identification and LEDs |
| `0x4001_0000` | 4 KB | [sequencer](#sequencer): time and digital outputs |
| `0x4001_1000` | 4 KB | [digital output](#digital-output): direct digital synth control for debugging |
| `0x4002_0000` | 32 KB | [program memory](#program-memory): sequencer instructios |

## Housekeeping

These registers are at the same addresses as in v0.94, Red Pitaya's stock bitstream. There are two differences: `VERSION` does not exist in v0.94, and there, software controls all eight LEDs.

| Address | Name | Access | Reset | Contents |
| --- | --- | --- | --- | --- |
| `0x4000_0000` | [ID](#id) | R | fixed | marks this gateware, and whether it is a release |
| `0x4000_0004` | [DNA_LO](#dna_lo-and-dna_hi) | R | fixed | number of the FPGA chip, bits 31:0 |
| `0x4000_0008` | [DNA_HI](#dna_lo-and-dna_hi) | R | fixed | number of the FPGA chip, bits 56:32 |
| `0x4000_0030` | [LED](#led) | R/W | 0 | state of the LEDs |
| `0x4000_006C` | [VERSION](#version) | R | fixed | gateware version |

`ID` and `VERSION` keep their addresses in all future versions, starting from the v1 release. Software needs them to find out whether it knows the other registers.

### `ID`

| Bits | Contents |
| --- | --- |
| 31:8 | `0x535043`, which is "SPC" in ASCII |
| 7:4 | 0 |
| 3:0 | 1 for a release, 0 for any other build |

So a release reads `0x5350_4301` and any other build `0x5350_4300`. To recognise this gateware, compare bits 31:4 only. In the stock bitstream, they are 0.

### `DNA_LO` and `DNA_HI`

A 57-bit number that was programmed into the FPGA in the factory ("device DNA"). It tells boards apart, but it is not guaranteed to be unique: up to 32 chips can share a number. The stock bitstream shows the same number. Both registers read 0 during the first 7.3 µs after reset.

### `LED`

A 1 means that the LED is on. All bits can be read, but only bits 3:0 can be written.

| Bits | Access | Contents |
| --- | --- | --- |
| 7 | R | blinks about once per second while the 125 MHz clock runs |
| 6:4 | R | 0, reserved for status |
| 3:0 | R/W | LEDs 3 to 0, free for software |

### `VERSION`

| Bits | Contents |
| --- | --- |
| 31:24 | 0 |
| 23:16 | major version |
| 15:8 | minor version |
| 7:0 | patch version |

Version 1.2.3 reads `0x0001_0203`. A build that is not a release shows the last release before it, or 0 if there was none, so check bit 0 of [`ID`](#id) too.

### Reserved addresses

v0.94 has more registers than this gateware. To avoid confusion, their offsets stay unused here: `0x00C` to `0x034` (except `LED`), `0x040` to `0x068`, `0x080`, `0x100`, `0x104` and `0x1000`.

## Sequencer

| Address | Name | Access | Reset | Contents |
| --- | --- | --- | --- | --- |
| `0x4001_0004` | [CTRL](#sequencer) | W | 0 | control register, bits 0 (start), 1 (stop), 3 (clear errors)|
| `0x4001_000C` | [STATUS](#sequencer) | R | 0 | status flags, bits 0 (running), 1 (decoding), and 3 (any error) |
| `0x4001_0010` | [ERRORS](#sequencer) | R | 0 | error flags, bits 0 (late), 4 (unknown opcode) and 7 (FIFO refused) |
| `0x4001_0014` | [PC](#sequencer) | R | 0 | program counter of the decoder, bits 10:0 |
| `0x4001_0020` | [T_NOW_LO](#t_now_lo-and-t_now_hi) | R | 0 | current time, bits 31:0 |
| `0x4001_0024` | [T_NOW_HI](#t_now_lo-and-t_now_hi) | R | 0 | current time, bits 47:32 |
| `0x4001_0048` | [IDLE_DIG](#idle_dig-and-out_state) | R/W | 0 | state of the digital outputs while no sequence runs |
| `0x4001_0054` | [OUT_STATE](#idle_dig-and-out_state) | R | 0 | current state of the digital outputs |

### `PC`

Program counter of the decoder state machine. This is stepped before opcode decoding, so it usually points to the next insrtuction. I case of an unknown opcode, it is frozen on the offending instruction.

### `T_NOW_LO` and `T_NOW_HI`

The time since reset in clock cycles of 8 ns. It has 48 bits and starts again from 0 after 26 days.

**Read `T_NOW_LO` first, then `T_NOW_HI`.** The clock runs on between the two reads, so reading `T_NOW_LO` also stores the upper bits of the same moment, and `T_NOW_HI` returns this stored value. If two programs read the time at once, they can get each other's upper bits.

### `IDLE_DIG` and `OUT_STATE`

One bit per digital channel, in bits 15:0. `OUT_STATE` shows the idle state until a [change](#digital-output) plays, and again after a stop. Bits 7:0 are connected to output pins `DIO0_N` to `DIO7_N`, while bits 15:8 are internal only.

## Digital output

Send one state and deadline into the digital synth FIFO. Used for debugging.
Only available while the decoder is idle, otherwise the write will be refused.

| Address | Name | Access | Reset | Contents |
| --- | --- | --- | --- | --- |
| `0x4001_1004` | [DIG_READY](#digital-output) | R | 1 | bit 0: 1 if there is space for another change |
| `0x4001_1008` | [DIG_FIFO](#digital-output) | R | 0 | number of waiting changes, bits 9:0 |
| `0x4001_100C` | [DIG_T_LO](#digital-output) | R/W | 0 | deadline in clock cycles, bits 31:0 |
| `0x4001_1010` | [DIG_T_HI](#digital-output) | R/W | 0 | deadline in clock cycles, bits 47:32 |
| `0x4001_1014` | [DIG_STATE](#digital-output) | R/W | 0 | new state of the digital outputs, bits 15:0 |
| `0x4001_1018` | [DIG_COMMIT](#digital-output) | W | – | bit 0: 1 queues the change |

To queue a change, wait until `DIG_READY` is 1, write the deadline and the state, then write 1 to `DIG_COMMIT`. Up to 17 changes can wait, and they play in the order in which they were queued. The pins change 2 cycles after `T_NOW` reaches the deadline, or right away if it has already passed. They keep the new state until the next change or a stop, which also drops all waiting changes. A commit is ignored while `DIG_READY` is 0.

## Program memory

This range holds the program memory. A total of 8192 words are exposed. Each instruction is 4 words (128 bits).

Only accessible while the sequence decoder is not running. Sinkholes writes and all reads are 0 if it is.

## Example

This Python script shows the version, the device DNA and the time, and switches on LEDs 0 and 2. Run it as root on the board, after loading the gateware:

```python
import mmap
import os

fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
window = mmap.mmap(fd, 0x8_0000, offset=0x4000_0000)
regs = memoryview(window).cast("I")  # 32-bit words, so the index is the offset / 4

if regs[0x000 // 4] >> 4 != 0x5350430:
    raise SystemExit("this is not the spin-console gateware")

release = regs[0x000 // 4] & 1
version = regs[0x06C // 4]
print(
    f"version {version >> 16}.{version >> 8 & 0xFF}.{version & 0xFF}",
    "" if release else "(not a release)",
)

dna = regs[0x004 // 4]
dna |= regs[0x008 // 4] << 32
print(f"DNA     {dna:#x}")

time = regs[0x1_0020 // 4]  # the lower half has to be first
time |= regs[0x1_0024 // 4] << 32
print(f"time    {time * 8e-9:.6f} s since reset")

regs[0x030 // 4] = 0b0101  # LEDs 0 and 2 on
print(f"LEDs    {regs[0x030 // 4]:08b}")
```


## Changing registers

This page is written by hand. When you change `rtl/registers.v`, change it in the same commit. `make lint` compares the names, addresses and access types with the Verilog, but it cannot check the descriptions.
