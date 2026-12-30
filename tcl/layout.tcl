# layout.tcl - write the finished design into a web page that shows it on the chip.
#
#   sc_write_layout TEMPLATE OUTPUT
#
# Vivado shows this in its Device window, but has no command that exports that window. So this
# asks Vivado for everything the window draws: the tiles of the chip, the place of every cell,
# and the wires and switches of every net. TEMPLATE is scripts/layout.html, a page that draws
# these lists, and OUTPUT is a copy of it with the lists inside.
#
# build.tcl calls this with the routed design open. It also works by hand in the Tcl Console, for
# example with a checkpoint from an earlier build. Everything is in a procedure, because Vivado's
# own scripts share the global variables with ours.
proc sc_write_layout {template output} {
  # The lists replace the word @LAYOUT@ in the page: one item per line, with tabs between the
  # values. Items refer to each other by number, counted from 0 for each kind of item.
  set file [open $template]
  set page [read $file]
  close $file
  set mark [string first "@LAYOUT@" $page]
  set file [open $output w]
  puts -nonewline $file [string range $page 0 $mark-1]
  puts $file "part\t[get_property PART [current_design]]\t[clock format [clock seconds] -format {%Y-%m-%d %H:%M}]"

  # ---------------- the chip ----------------
  # A chip is a grid of tiles, for example one with two slices (CLB) or one with only switches
  # (INT). get_property on many objects returns a list of values, much faster than a loop.
  set tiles [get_tiles]
  set count 0
  foreach name [get_property NAME $tiles] type [get_property TYPE $tiles] \
      x [get_property GRID_POINT_X $tiles] y [get_property GRID_POINT_Y $tiles] {
    if {$type eq "NULL"} { continue }
    puts $file "tile\t$name\t$type\t$x\t$y"
    set tile_number($name) $count
    incr count
  }

  # ---------------- cells ----------------
  # LUTs, flip-flops and so on, with their site (such as SLICE_X4Y47) and the element in it
  # (such as SLICEL.A6LUT). A LUT RAM is a macro: only the cells inside it have a place, but
  # nets can end at the macro. So the number of a macro is the list of its cells.
  set cells [get_cells -hierarchical -filter {IS_PRIMITIVE && PRIMITIVE_LEVEL != MACRO && BEL != ""}]
  set count 0
  foreach name [get_property NAME $cells] type [get_property REF_NAME $cells] \
      site [get_property LOC $cells] bel [get_property BEL $cells] \
      level [get_property PRIMITIVE_LEVEL $cells] {
    if {![info exists site_tile($site)]} {
      set site_tile($site) $tile_number([get_property NAME [get_tiles -of_objects [get_sites $site]]])
    }
    puts $file "cell\t$name\t$type\t$site\t$bel\t$site_tile($site)"
    lappend cell_numbers($name) $count
    if {$level eq "INTERNAL"} { lappend cell_numbers([file dirname $name]) $count }
    incr count
  }

  # ---------------- nets ----------------
  # A net can have a different name on every level of the hierarchy, and this takes the topmost
  # one. Constants are left out: every switch tile has its own source for them.
  #
  # Vivado describes a route with three kinds of objects. A node is a piece of metal, which can
  # cross several tiles. A wire is the part of a node in one tile, and has its own name there. A
  # pip is a switch between two nodes. INT_L_X2Y37/INT_L.WW2END0->>IMUX_L9 is the one in the tile
  # INT_L_X2Y37 that connects the wires WW2END0 and IMUX_L9.
  set nets [get_nets -hierarchical -top_net_of_hierarchical_group -filter \
    {TYPE != POWER && TYPE != GROUND && (ROUTE_STATUS == ROUTED || ROUTE_STATUS == INTRASITE)}]
  foreach net $nets {
    # the cells at both ends
    set line "net\t[get_property NAME $net]\t[get_property TYPE $net]"
    foreach direction {OUT IN} {
      set ends {}
      foreach pin [get_pins -quiet -leaf -of_objects $net -filter "DIRECTION == $direction"] {
        set cell [file dirname [get_property NAME $pin]]
        if {[info exists cell_numbers($cell)]} { lappend ends {*}$cell_numbers($cell) }
      }
      append line "\t[lsort -integer -unique $ends]"
    }
    puts $file $line

    # the nodes, each with the tiles it crosses
    array unset node_number
    set count 0
    foreach node [get_nodes -quiet -of_objects $net] {
      set crossed {}
      foreach wire [get_property NAME [get_wires -of_objects $node]] {
        set node_number($wire) $count
        lappend crossed $tile_number([file dirname $wire])
      }
      puts $file "node\t[get_property NAME $node]\t$crossed"
      incr count
    }

    # the pips, each with the two nodes it connects. Some arrows point both ways.
    foreach name [get_property -quiet NAME [get_pips -quiet -of_objects $net]] {
      set tile [file dirname $name]
      lassign [string map {. " " <<->> " " ->> " " -> " "} [file tail $name]] type from to
      if {[info exists node_number($tile/$from)] && [info exists node_number($tile/$to)]} {
        puts $file "pip\t$tile_number($tile)\t$node_number($tile/$from)\t$node_number($tile/$to)"
      }
    }
  }

  # ---------------- slowest paths ----------------
  foreach path [get_timing_paths -max_paths 10] {
    set line "path"
    foreach property {SLACK DATAPATH_DELAY DATAPATH_LOGIC_DELAY STARTPOINT_PIN ENDPOINT_PIN} {
      append line "\t[get_property $property $path]"
    }
    set on_path {}
    foreach cell [get_property NAME [get_cells -of_objects $path]] {
      if {[info exists cell_numbers($cell)]} { lappend on_path {*}$cell_numbers($cell) }
    }
    puts $file "$line\t$on_path"
  }

  puts -nonewline $file [string range $page $mark+8 end]
  close $file
}
