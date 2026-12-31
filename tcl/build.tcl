# build.tcl - from the sources to a .bin file for the board, without the GUI.
#
#   vivado -mode batch -source tcl/build.tcl -tclargs PART DIR VERSION RELEASE OUTPUT.bin
#
# Any error stops the script, and Vivado then exits with an error code, so make stops too.

lassign $argv sc_part sc_dir sc_version sc_release sc_bin
set sc_reports [file dirname $sc_dir]

# Remove the old result first: after a failed build there must be no .bin to load
file delete -force $sc_bin

source [file join [file dirname [info script]] create_project.tcl]

launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1

# Each run has its own log, so collect the critical warnings before anything else fails
set infeasible {}
set criticals {}
foreach log [glob -nocomplain $sc_dir/spin_console.runs/*/runme.log] {
  set file [open $log]
  foreach line [split [read $file] "\n"] {
    if {[string match "CRITICAL WARNING*" $line]} { lappend criticals $line }
	# Vivado only warns if a memory with ram_style = "block" doesn't fit into a block RAM
    if {[string match "*Infeasible attribute ram_style*" $line]} { lappend infeasible $line }
  }
  close $file
}
puts "\nCritical warnings: [llength $criticals]"
foreach line $criticals { puts "  $line" }

if {[llength $infeasible]} {
  error "a memory with ram_style = \"block\" is not a block RAM:\n[join $infeasible \n]"
}
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {
  error "the build failed, see the logs in $sc_dir/spin_console.runs"
}

# Vivado writes a bitstream even if the logic is too slow for the clock. Such a design may
# seem to work and then fail now and then, so do not let it out.
open_run impl_1
report_utilization -file $sc_reports/utilization.rpt
report_timing_summary -max_paths 10 -file $sc_reports/timing.rpt

# A picture of the design on the chip. It also helps to see why a path is slow, so it comes
# before the timing check. If it fails, the build goes on without it.
source $sc_root/tcl/layout.tcl
if {[catch {sc_write_layout $sc_root/scripts/layout.html $sc_reports/layout.html}]} {
  puts "WARNING: could not write $sc_reports/layout.html\n$errorInfo"
  file delete $sc_reports/layout.html
}

set file [open $sc_reports/timing.rpt]
set timing [read $file]
close $file
if {![string match "*All user specified timing constraints are met.*" $timing]} {
  error "timing is not met, see $sc_reports/timing.rpt"
}

# The boards load a .bin: the .bit without its header, and with the bytes of every 32-bit
# word in reverse order
write_cfgmem -force -format BIN -interface SMAPx32 -disablebitswap \
  -loadbit "up 0x0 $sc_dir/spin_console.runs/impl_1/system_wrapper.bit" -file $sc_bin

puts "Timing met, [get_property SLACK [get_timing_paths]] ns to spare"
puts "Wrote $sc_bin"
