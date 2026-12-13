# pad_skew.tcl -- clock-to-pad arrival times of the Expansion Port outputs of a routed R6 checkpoint
#
# Use on the checkpoint that wrote the bitstream (with Performance_ExplorePostRoutePhysOpt that is
# mega65_r6_postroute_physopt.dcp, after a re-roll the re-roll winner's checkpoint; with
# Performance_ExtraTimingOpt (A9X2, A9X3, A16X1) mega65_r6_routed.dcp):
#
#   vivado -mode batch -source pad_skew.tcl -tclargs <checkpoint.dcp>
#
# Writes <checkpoint>_pad_skew.txt next to the current directory. Nothing is saved into the
# checkpoint: the output delay below exists only in memory.
#
# Method: a temporary set_output_delay of 0 ns against main_clk on every port gives each path a
# slack. For all ports the same launch edge, period and uncertainty apply, so
#   setup (max, slow corner):  arrival = const - slack   -> difference of arrivals = -(difference of slacks)
#   hold  (min, fast corner):  arrival = const + slack   -> difference of arrivals = +(difference of slacks)
# The script prints the arrival relative to the earliest port of the same corner, computed that way,
# and the startpoint of each path, so that paths from the static mode-select register (which also
# feeds the LUT in front of every pad) can be told apart from the data register of the pin.

set dcp [lindex $argv 0]
open_checkpoint $dcp

set names {cart_phi2_o cart_dotclock_o cart_roml_io cart_romh_io cart_io1_io cart_io2_io cart_rw_io
           cart_ba_io cart_a_io[*] cart_d_io[*] cart_data_dir_o cart_laddr_dir_o cart_haddr_dir_o
           cart_ctrl_dir_o cart_roml_oe_n_o cart_romh_oe_n_o}
set ports [get_ports -quiet $names]
set_output_delay -clock [get_clocks main_clk] 0.0 $ports

set fh [open "[file rootname [file tail $dcp]]_pad_skew.txt" w]
puts $fh "checkpoint: $dcp"
puts $fh "columns: port  edge-at-pad  analysis  slack(ns)  datapath(ns)  levels  startpoint"
puts $fh "(analysis setup = slow corner max delay, hold = fast corner min delay)"

foreach p [lsort -dictionary [get_object_name $ports]] {
  foreach edge {rise fall} {
    foreach an {setup hold} {
      if {$an eq "setup"} { set dt max } else { set dt min }
      # all paths into this pad with this edge; the mode register paths are listed too
      set tps [get_timing_paths -quiet -${edge}_to [get_ports $p] -delay_type $dt \
                 -max_paths 8 -nworst 8]
      foreach tp $tps {
        puts $fh [format "%-18s %-4s %-5s %9.3f %9.3f %3s  %s" $p $edge $an \
                   [get_property SLACK $tp] [get_property DATAPATH_DELAY $tp] \
                   [get_property LOGIC_LEVELS $tp] [get_property STARTPOINT_PIN $tp]]
      }
    }
  }
}
close $fh

# Full text of the three paths that decide the Idun race, both corners, for the record
foreach {p e} {cart_a_io[8] fall cart_roml_io fall cart_phi2_o rise} {
  report_timing -${e}_to [get_ports $p] -delay_type min_max -max_paths 4 -nworst 4 \
    -input_pins -file "[file rootname [file tail $dcp]]_path_[string map {[ _ ] _} $p]_$e.txt"
}
# Placement of the cells between register and pad
foreach p {cart_a_io[8] cart_roml_io cart_phi2_o} {
  set drv [get_cells -quiet -of [get_pins -quiet -leaf -filter {DIRECTION == OUT} \
             -of [get_nets -quiet -of [get_pins -quiet -of [get_cells -quiet -of [get_ports $p]] -filter {REF_PIN_NAME == I}]]]]
  puts "$p: driver of the OBUF input: [get_object_name $drv] at [get_property LOC $drv]"
}
