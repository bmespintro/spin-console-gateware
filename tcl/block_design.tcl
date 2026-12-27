# block_design.tcl - the parts around our logic: processor, clock, reset and AXI.
#
# Called by create_project.tcl, which sets $sc_root, $sc_version and $sc_release.
#
#   adc_clk pins -> PLL -> 125 MHz for everything below
#   ARM (M_AXI_GP0, AXI3) -> protocol converter -> spin_console (AXI4-Lite)
#
# To change the block design, edit this file. You can try things out in the GUI first:
# Vivado prints the command for every click in the Tcl Console.

create_bd_design system

# ---------------- processor ----------------
# The preset holds Red Pitaya's settings for memory and pins. Linux is already running when
# our bitstream is loaded, so only the ports towards the FPGA matter here.
create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:5.5 ps
set_property CONFIG.PCW_IMPORT_BOARD_PRESET $sc_root/board/red_pitaya.xml [get_bd_cells ps]
apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 \
  -config {make_external "FIXED_IO, DDR" Master "Disable" Slave "Disable"} [get_bd_cells ps]

# ---------------- clock: 125 MHz from the ADC, cleaned up by a PLL ----------------
create_bd_port -dir I adc_clk_p_i
create_bd_port -dir I adc_clk_n_i
create_bd_cell -type ip -vlnv xilinx.com:ip:clk_wiz:6.0 pll
set_property -dict [list \
  CONFIG.PRIMITIVE PLL \
  CONFIG.PRIM_IN_FREQ.VALUE_SRC USER \
  CONFIG.PRIM_IN_FREQ 125.000 \
  CONFIG.PRIM_SOURCE Differential_clock_capable_pin \
  CONFIG.CLKOUT1_REQUESTED_OUT_FREQ 125 \
  CONFIG.USE_RESET false \
] [get_bd_cells pll]
connect_bd_net [get_bd_ports adc_clk_p_i] [get_bd_pins pll/clk_in1_p]
connect_bd_net [get_bd_ports adc_clk_n_i] [get_bd_pins pll/clk_in1_n]

# ---------------- reset: until Linux has loaded the bitstream and the PLL is stable ----------------
create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:5.0 reset
connect_bd_net [get_bd_pins ps/FCLK_RESET0_N] [get_bd_pins reset/ext_reset_in]
connect_bd_net [get_bd_pins pll/locked]       [get_bd_pins reset/dcm_locked]

# ---------------- our logic ----------------
create_bd_port -dir O -from 7 -to 0 led_o
create_bd_cell -type module -reference spin_console spin_console_0
set_property -dict [list CONFIG.GATEWARE_VERSION $sc_version CONFIG.RELEASE $sc_release] \
  [get_bd_cells spin_console_0]
connect_bd_net [get_bd_pins spin_console_0/led_o] [get_bd_ports led_o]

# Digital outputs
create_bd_port -dir O -from 7 -to 0 dio_o
connect_bd_net [get_bd_pins spin_console_0/dio_o] [get_bd_ports dio_o]

# ---------------- AXI ----------------
# The converter does not look at addresses, so spin_console gets every access to GP0
# (0x4000_0000 to 0x7FFF_FFFF) and answers it. The 512 KB window repeats over that range.
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_protocol_converter:2.1 axi
connect_bd_intf_net [get_bd_intf_pins ps/M_AXI_GP0] [get_bd_intf_pins axi/S_AXI]
connect_bd_intf_net [get_bd_intf_pins axi/M_AXI]    [get_bd_intf_pins spin_console_0/s_axi]

connect_bd_net [get_bd_pins pll/clk_out1] \
  [get_bd_pins ps/M_AXI_GP0_ACLK] [get_bd_pins axi/aclk] \
  [get_bd_pins spin_console_0/aclk] [get_bd_pins reset/slowest_sync_clk]
connect_bd_net [get_bd_pins reset/interconnect_aresetn] [get_bd_pins axi/aresetn]
connect_bd_net [get_bd_pins reset/peripheral_aresetn]   [get_bd_pins spin_console_0/aresetn]

assign_bd_address -offset 0x40000000 -range 512K \
  -target_address_space [get_bd_addr_spaces ps/Data] \
  [get_bd_addr_segs spin_console_0/s_axi/reg0] -force

regenerate_bd_layout
validate_bd_design
save_bd_design
