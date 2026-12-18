# Build one C64MEGA65 board bitstream straight from its Vivado project.
#
# Everything about the build comes from the .xpr: file list, target part,
# strategies, XDC order and the synth_pre.tcl hook. This script only drives the
# runs, so it builds what the Vivado IDE builds. (A board that misses timing can
# be re-rolled afterwards by build_all.sh, see reroll_bitstream.tcl.)
#
# Normally called by build_all.sh, but usable standalone:
#
#   vivado -mode batch -source build_bitstream.tcl -tclargs <R3|R4|R5|R6> [jobs] [debug]
#
# Positional -tclargs:
#   1  board   R3 | R4 | R5 | R6                              (required)
#   2  jobs    number of parallel Vivado jobs                (default 4)
#   3  debug   "debug" -> insert ILA cores on mark_debug nets via debug.tcl;
#              omitted / anything else -> normal release build
#
# The bitstream is written to CORE-<board>.runs/impl_1/mega65_<board>.bit, where
# make_release.py and load_bitstream.sh look for it. A release build is checked
# against the sign-off gates of signoff_gates.tcl. The last line is
# "RESULT <board> ...", and the exit code is 0 (OK), 1 (build failed),
# 2 (timing failed) or 3 (sign-off failed).
# See doc/developers.md, section "Build from the command line".
#
# done by sy2002 in 2026 and licensed under GPL v3

# Shared with reroll_bitstream.tcl
source -notrace signoff_gates.tcl

# ---------------------------------------------------------------------------
# Arguments
# ---------------------------------------------------------------------------
set board [lindex $argv 0]
set jobs  [expr {[llength $argv] > 1 ? [lindex $argv 1] : 4}]
set debug [expr {[llength $argv] > 2 && [string match -nocase debug [lindex $argv 2]]}]

if {![regexp {^R[3456]$} $board]} {
    puts "RESULT ? FAILED bad board '$board' (expected R3|R4|R5|R6)"
    exit 1
}
set bit CORE-${board}.runs/impl_1/mega65_[string tolower $board].bit

open_project CORE-${board}.xpr

# ---------------------------------------------------------------------------
# Synthesis (project run -> uses the .xpr file list, part and synth strategy)
# ---------------------------------------------------------------------------
reset_run synth_1                       ;# force a clean rebuild; invalidates impl_1
launch_runs synth_1 -jobs $jobs
wait_on_run synth_1
if {[get_property PROGRESS [get_runs synth_1]] ne "100%"} {
    puts "RESULT $board FAILED synth_1: [get_property STATUS [get_runs synth_1]]"
    exit 1
}

# ---------------------------------------------------------------------------
# Debug build: insert ILA cores on the synthesized netlist.
#
# debug.tcl must run between synthesis and opt_design, so we implement the
# design here in this session. The impl strategy of the .xpr does not apply
# then, which is fine for a debug bitstream.
# ---------------------------------------------------------------------------
if {$debug} {
    open_run synth_1
    file delete -force debug_constraints.xdc   ;# debug.tcl save_constraints_as wont overwrite
    source debug.tcl                    ;# scans mark_debug nets; writes debug_nets.ltx
    opt_design
    place_design
    phys_opt_design
    route_design
    file mkdir [file dirname $bit]
    write_bitstream -force $bit
    write_debug_probes -force [file rootname $bit].ltx
    foreach g [signoff_gates] { puts "GATE $board: $g" }   ;# informational only for debug
    puts "RESULT $board OK-DEBUG bit=$bit probes=[file rootname $bit].ltx"
    close_project
    exit 0
}

# ---------------------------------------------------------------------------
# Release build: pure project mode, impl_1 applies the .xpr strategy
# ---------------------------------------------------------------------------
launch_runs impl_1 -to_step write_bitstream -jobs $jobs
wait_on_run impl_1
if {[get_property STATUS [get_runs impl_1]] ne "write_bitstream Complete!"} {
    puts "RESULT $board FAILED impl_1: [get_property STATUS [get_runs impl_1]]"
    exit 1
}

set wns [get_property STATS.WNS [get_runs impl_1]]
set whs [get_property STATS.WHS [get_runs impl_1]]
if {$wns eq "" || $whs eq "" || $wns < 0 || $whs < 0} {
    puts "RESULT $board TIMING-FAILED WNS=$wns WHS=$whs"
    exit 2
}

open_run impl_1
set gate [concat [signoff_gates] [signoff_bus_skew "BUS-SKEW $board:"]]
if {[llength $gate] > 0} {
    foreach g $gate { puts "GATE $board: $g" }
    puts "RESULT $board SIGNOFF-FAILED WNS=$wns WHS=$whs"
    exit 3
}

puts "RESULT $board OK WNS=$wns WHS=$whs bit=$bit"
close_project
