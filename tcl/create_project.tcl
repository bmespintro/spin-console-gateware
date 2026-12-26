# create_project.tcl - generate the Vivado project from the sources in this repository.
#
#   vivado -source tcl/create_project.tcl -tclargs PART DIR VERSION RELEASE
#
# PART is the FPGA, DIR the folder for the project, VERSION the value of the VERSION
# register, and RELEASE the lowest bit of the ID register (1 for a release, otherwise 0).
# The Makefile calls this script; tcl/build.tcl runs it too.
#
# The project uses the files in rtl/, tb/ and xdc/ in place, without copying them. So
# editing them in Vivado changes the repository, but everything else lives only in DIR.

lassign $argv part dir version release
set root [file normalize [file join [file dirname [info script]] ..]]

if {![string match "2025.1*" [version -short]]} {
  puts "WARNING: this project was written for Vivado 2025.1, and this is [version -short]"
}

create_project -force spin_console $dir -part $part

add_files [glob $root/rtl/*.v]
add_files -fileset constrs_1 [glob $root/xdc/*.xdc]
add_files -fileset sim_1 [glob $root/tb/*.v]
set_property include_dirs $root/tb [get_filesets sim_1]
update_compile_order -fileset sources_1

source $root/tcl/block_design.tcl

# Vivado writes a Verilog wrapper around the block design, which becomes the top module
make_wrapper -files [get_files system.bd] -top
add_files -norecurse $dir/spin_console.gen/sources_1/bd/system/hdl/system_wrapper.v
set_property top system_wrapper [get_filesets sources_1]
set_property top tb_spin_console [get_filesets sim_1]
update_compile_order -fileset sources_1
