# spin-console-gateware
FPGA gateware for [spin-console](https://github.com/bmespintro/spin-console), a sequence generator and lock-in amplifier built on the Red Pitaya platform. Work in progress: so far, it only contains the time base and a few registers.

| Board | FPGA | Bitstream |
| --- | --- | --- |
| STEMlab 125-14 | xc7z010clg400-1 | `spin-console-z7010.bin` |
| STEMlab 125-14 PRO Z7020 Gen 2 | xc7z020clg400-1 | `spin-console-z7020.bin` |

**OUT1 and OUT2 are not driven yet.** They can hold any DC voltage while this gateware is loaded, so disconnect anything that could be damaged by up to ±1 V (±2 V on the Gen 2 without a 50 Ω load).

## Building
You need Vivado 2025.1 (the free edition is enough), GNU make, git and Python 3. If `vivado` is not in your `PATH`, run `source <Vivado folder>/settings64.sh` first, or add `VIVADO=<path>` to the commands.

```bash
make                                    # both bitstreams, into build/
make z7010                              # only one of them
make load HOST=rp-xxxxxx.local          # load it onto a board (CHIP=z7020 for the PRO Z7020 Gen 2)
make test HOST=rp-xxxxxx.local          # the same, and then test it there
make test                               # test all of your boards
make report                             # show the summary of the last builds again
make sim lint                           # checks without Vivado (Icarus Verilog, cocotb, Verilator)
```

At the end, `make` shows a summary for each chip:

```
z7010   Fri Jan 1 12:45:57 2027
  Timing             met, 0.902 ns of slack
  LUTs                 987/17600 used (5.6%)
  Block RAM              8/60    used (13.3%)
  DSPs                   0/80    used (0.0%)
  Critical warnings  0
```

The build stops with an error if the timing is not met. There should be no critical warnings. If there are any, `build/z7010/vivado.log` (or `z7020`) has a list of them near the end. Vivado's full reports are in the same folder.

### Your boards
`make load` and `make test` without `HOST` use all boards that are listed in `local.mk`, a file for your own settings, which git ignores. Each entry is a host name and a chip:

```make
BOARDS = rp-xxxxxx.local:z7010 rp-yyyyyy.local:z7020
```

If one board fails or is switched off, the others still get their turn. For a board in this list, `HOST` alone is enough, because its chip is known.

### Building on another machine
Vivado can run on a different machine than the one you edit on, such as a VM or a lab PC. That machine needs an SSH server, Vivado, GNU make, Python 3 and rsync, but not this repository. Add this to `local.mk` here:

```make
BUILD_HOST = user@build-machine
VIVADO     = ~/Xilinx/2025.1/Vivado/bin/vivado   # where it is on that machine
```

All commands stay the same. `make` then copies the sources to `~/spin-console-gateware-build` on that machine, builds there, and copies the bitstream and the reports back into `build/`. Use `make BUILD_HOST=` to build locally anyway.

For the GUI, run `make sync` here and `make project` in that folder on the other machine. Edit the sources only here, because the next build overwrites them there.

## Working in the Vivado GUI
`make project` generates a normal Vivado project and opens it. It uses the source files of this repository directly, so your changes to them are changes in git. The project itself is not in git and can be deleted at any time:

- **New source files** belong in `rtl/` or `xdc/`. Then run `rm -r build/gui-*` and `make project` again.
- **Changes to the block design** in the GUI are lost with the project. Copy the commands from the Tcl Console into `tcl/block_design.tcl`.

## Diagrams
**Block diagram:** `make diagram` writes `build/diagram.html`, a page that shows the modules, registers and logic in `rtl/` and how they are connected. Click on a block to see its source code. The command needs [Yosys](https://github.com/YosysHQ/yosys) but not Vivado, and the page needs an internet connection, because it loads [elkjs](https://github.com/kieler/elkjs) to arrange the blocks. The diagram for `main` is also [on the website](https://bmespintro.github.io/spin-console-gateware/diagram.html).

**The design on the chip:** every build writes `build/z7010/layout.html` (or `z7020`), a page that shows where every LUT and flip-flop ended up, the wires between them, and the slowest paths. Vivado has no command that exports its own view of this, so `tcl/layout.tcl` saves everything that the page needs to draw it again. To see it in Vivado, open the checkpoint `build/z7010/project/spin_console.runs/impl_1/system_wrapper_routed.dcp`.

## Layout
| Path | Contents |
| --- | --- |
| `rtl/spin_console.v` | top module of our logic |
| `rtl/registers.v` | registers that the CPU can access |
| `rtl/device_dna.v` | reads the device DNA, a number that identifies the FPGA |
| `rtl/axil_bridge.v` | turns the AXI4-Lite protocol into simple read and write pulses |
| `sim/` | simulated tests in Python with [cocotb](https://www.cocotb.org/), one `<module>_tests.py` file for each module, and models of Xilinx primitives in `sim/models/` |
| `tests/` | tests on a real board, which use the registers over SSH |
| `xdc/` | pins and timing constraints |
| `tcl/block_design.tcl` | processor, clock, reset and AXI around our logic |
| `tcl/create_project.tcl`, `tcl/build.tcl` | generate the project, build the bitstream |
| `tcl/layout.tcl`, `scripts/layout.html` | show the finished design on the chip |
| `scripts/diagram.py`, `scripts/diagram.html` | draw the block diagram |
| `scripts/report.py` | shows the summary after a build |
| `scripts/version.py` | version number from the git tags |
| `scripts/check_registers.py` | compares the register map with the Verilog |
| `docs/` | documentation |
| `board/red_pitaya.xml` | processor settings for the Red Pitaya |

## Documentation
The [register map](docs/registers.md) lists everything that software can read and write. It is written by hand, and `make lint` checks it against `rtl/registers.v`.

The pages in `docs/` are also published as [a website](https://bmespintro.github.io/spin-console-gateware/) after every push to `main`. To build it yourself:

```bash
python3 -m venv ~/.venvs/docs && source ~/.venvs/docs/bin/activate
pip install -r docs/requirements.txt
make docs                               # then open build/docs/index.html
```

## Versions and releases
The gateware has its own version number, separate from the driver's. It follows semantic versioning:

- **major:** existing software would break, because a register moved, disappeared or changed its meaning
- **minor:** something was added and existing software keeps working
- **patch:** only bugs were fixed

Before 1.0.0, minor versions may break software too. The version comes from the last git tag and can be read from the `VERSION` register, for example `0x00010203` for 1.2.3. Bit 0 of the `ID` register is 1 for a release, and 0 if the build was anything but a clean, tagged commit. To make a release:

```bash
git tag v0.1.0
make
git push origin v0.1.0
gh release create v0.1.0 build/spin-console-z7010.bin build/spin-console-z7020.bin
```

## License
MIT, see [LICENSE](LICENSE). `board/red_pitaya.xml` comes from Pavel Demin's [red-pitaya-notes](https://github.com/pavel-demin/red-pitaya-notes), also under the MIT license, see [board/LICENSE](board/LICENSE).
