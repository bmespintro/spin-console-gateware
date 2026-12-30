# spin-console gateware
#
#   make                    build the bitstreams for both boards (needs Vivado 2025.1)
#   make z7010              build only one of them (z7010 or z7020)
#   make project            open the project in the Vivado GUI (CHIP=z7020 for the other board)
#   make load HOST=...      build if needed, then load it onto a board over SSH
#   make test HOST=...      load it onto a board, then test it there (needs pytest)
#   make sync               copy the sources to BUILD_HOST, see "building on another machine"
#   make sim                test the Verilog in a simulation (needs Icarus Verilog, cocotb, pytest)
#   make lint               check the Verilog (needs Icarus, Verilator) and docs/registers.md
#   make diagram            draw the Verilog as an interactive block diagram (needs Yosys)
#   make docs               build the documentation (needs what is in docs/requirements.txt)
#   make clean              delete everything that was generated

# Settings for this computer go into local.mk, which git ignores, for example:
#   BUILD_HOST = user@build-machine
#   VIVADO     = ~/Xilinx/2025.1/Vivado/bin/vivado
-include local.mk

VIVADO ?= vivado
CHIP   ?= z7010

CHIPS      := z7010 z7020
PART_z7010 := xc7z010clg400-1
PART_z7020 := xc7z020clg400-1

RTL     := $(wildcard rtl/*.v)
SOURCES := $(RTL) $(wildcard xdc/*.xdc tcl/*.tcl board/*.xml)
MODELS  := $(wildcard sim/models/*.v)

# "1.2.3 66051 1": the version as text, the VERSION register and the release bit in ID
VERSION := $(shell python3 scripts/version.py)
ifeq ($(VERSION),)
$(error scripts/version.py failed)
endif

.PHONY: all $(CHIPS) sync project load test sim lint diagram docs clean FORCE

all: $(CHIPS)
$(CHIPS): %: build/spin-console-%.bin

# ---------------- bitstreams ----------------
# build/z7010/ gets the Vivado project, the log, the timing and utilization reports, and
# layout.html, a page that shows the finished design on the chip
build/spin-console-%.bin: $(SOURCES) build/version
	@mkdir -p build/$*
ifeq ($(BUILD_HOST),)
	$(VIVADO) -mode batch -notrace -log build/$*/vivado.log -journal build/$*/vivado.jou \
	  -source tcl/build.tcl \
	  -tclargs $(PART_$*) $(abspath build/$*/project) $(wordlist 2,3,$(VERSION)) $(abspath $@)
else
	$(SYNC)
	ssh -t $(BUILD_HOST) 'make -C $(BUILD_DIR) $@ VIVADO="$(VIVADO)" VERSION="$(VERSION)"'; \
	  result=$$?; \
	  rsync -a --include='*.rpt' --include='*.html' --include='vivado.*' --exclude='*' \
	    $(BUILD_HOST):$(BUILD_DIR)/build/$*/ build/$*/; \
	  exit $$result
	rsync $(BUILD_HOST):$(BUILD_DIR)/$@ $@
endif

# Only changes when the version does. Without this, tagging a commit after building it would
# leave the old version in the bitstream, because no source file has changed.
build/version: FORCE
	@mkdir -p build
	@echo "$(VERSION)" | cmp -s - $@ || echo "$(VERSION)" > $@

# ---------------- building on another machine ----------------
# If BUILD_HOST is set, the bitstreams are built there over SSH, for example in a VM. The
# rule above copies the sources to BUILD_DIR, runs the same make command there, and gets the
# reports and the bitstream back. That machine needs Vivado, make, Python 3 and rsync.
#
# The version is passed along, so the copy does not need the git history. The sources only go
# in one direction: changes to them in BUILD_DIR are overwritten.
BUILD_DIR ?= spin-console-gateware-build
SYNC = rsync -a --delete Makefile board rtl scripts tcl xdc $(BUILD_HOST):$(BUILD_DIR)/

sync:
	@test -n "$(BUILD_HOST)" || { echo "sync: BUILD_HOST is not set, see the Makefile"; exit 1; }
	$(SYNC)

# ---------------- GUI ----------------
# Opens the project if it is complete, otherwise generates it. After changes in tcl/, or to add
# new source files, delete build/gui-* to generate it again.
# On Wayland, the Java in Vivado 2025.1 can freeze when it opens a menu. Without
# WAYLAND_DISPLAY it draws its menus through X11 instead.
GUI := build/gui-$(CHIP)
project:
	@test -z "$(BUILD_HOST)" || { echo "project: run \"make sync\" here, and then" \
	  "\"make project\" in $(BUILD_DIR) on $(BUILD_HOST)"; exit 1; }
	@mkdir -p $(GUI)
	cd $(GUI) && env -u WAYLAND_DISPLAY $(VIVADO) $(if $(wildcard $(GUI)/project/complete),\
	  project/spin_console.xpr,\
	  -source $(abspath tcl/create_project.tcl) -tclargs $(PART_$(CHIP)) $(abspath $(GUI)/project) \
	  $(wordlist 2,3,$(shell python3 scripts/version.py --dev)))

# ---------------- board ----------------
# One SSH connection does everything: store the file, detach the stock image's Linux drivers
# from the FPGA, load the file and check the result, because fpgautil reports success even
# if it fails. Close the Red Pitaya web apps first.
load: build/spin-console-$(CHIP).bin
	@test -n "$(HOST)" || { echo "usage: make load HOST=rp-xxxxxx.local [CHIP=z7020]"; exit 1; }
	ssh root@$(HOST) 'cat > /root/spin-console.bin && \
	  { /opt/redpitaya/sbin/rmoverlay.sh; /opt/redpitaya/bin/fpgautil -b /root/spin-console.bin; \
	    state=$$(cat /sys/class/fpga_manager/fpga0/state); echo "FPGA state: $$state"; \
	    [ "$$state" = operating ]; }' < $<

# Loading it first makes sure that the tests see this version, and that the FPGA answers. They
# don't change any pins, but the board loses whatever ran on it before.
test:
	@test -n "$(HOST)" || { echo "usage: make test HOST=rp-xxxxxx.local [CHIP=z7020]"; \
	  echo "(or \"make sim\" for the simulation)"; exit 1; }
	$(MAKE) load
	HOST="$(HOST)" VERSION="$(VERSION)" python3 -m pytest -p no:cacheprovider tests $(ARGS)

# ---------------- checks without Vivado ----------------
# Add ARGS=-s for the full simulator output. COCOTB_TEST_FILTER=stop runs only those with "stop"
# in their name.
sim:
	python3 -m pytest -p no:cacheprovider sim $(ARGS)

# Icarus makes sure that the sources are plain Verilog, because Verilator and cocotb also
# accept SystemVerilog.
lint:
	iverilog -g2005 -Wall -t null -s spin_console $(RTL) $(MODELS)
	verilator --lint-only -Wall --top-module spin_console $(RTL) $(MODELS)
	python3 scripts/check_registers.py

# ---------------- block diagram ----------------
# A web page with the modules, registers and logic, and the source code behind each of them
diagram:
	python3 scripts/diagram.py build/diagram.html

# ---------------- documentation ----------------
# GitHub does the same after every push to main, see .github/workflows/docs.yml
docs:
	python3 scripts/check_registers.py
	python3 -m sphinx -W -b html docs build/docs
	python3 scripts/diagram.py build/docs/diagram.html

clean:
	rm -rf build .Xil
