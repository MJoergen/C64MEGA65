set cur_dir [exec pwd]
# ../../CORE/CORE-R3.runs/synth_1/

cd ../../../CORE/m2m-rom/
exec ./make_rom.sh <@stdin >@stdout 2>@stderr
cd $cur_dir

# ============================================================================
# Commodore 64 for MEGA65: Vivado runs this before every synthesis
#
# It builds the firmware of QNICE (make_rom.sh, above) and hides warnings that
# we looked at and found to be harmless. set_msg_config only changes what the
# log shows, never the netlist. Each rule is scoped with -string, so the same
# message IDs stay visible for the rest of the design. Delete a rule to see
# its messages again.
#
# done by MJoergen and sy2002 in 2022 - 2026 and licensed under GPL v3
# ============================================================================

# [Synth 8-7129] Unconnected ports inside the XPM FIFO macro of Xilinx
# (xpm_memory_base in xpm_fifo_axis, used by M2M/vhdl/memory/axi_fifo.vhd):
# the macro ties off the features that it does not use.
set_msg_config -id {Synth 8-7129} -string {{xpm_memory_base}} -suppress

# Coding style of the MiSTer core (the submodule), legal SystemVerilog and
# VHDL: 8-6901/8-8895 used before declared (declared later, same width),
# 8-10180 no static/automatic (static is meant), 8-9661 parameter without
# default (every instance sets it), 8-9400 stray ';' after endcase
# (mos6526.v), 8-4747 shared variable as BRAM (dprom, spram). Comment the block
# out to check the log after taking over changes from upstream.
foreach id {{Synth 8-6901} {Synth 8-10180} {Synth 8-8895} {Synth 8-9661} {Synth 8-9400} {Synth 8-4747}} {
    set_msg_config -id $id -string {{C64_MiSTerMEGA65}} -suppress
}

# [Synth 8-6014] 'unused sequential element removed' in the M2M av_pipeline
# (vga_osm.vhd, video_overlay.vhd, audio_out.v): the stages copy whole records
# every clock, and synthesis removes the fields that nobody reads.
set_msg_config -id {Synth 8-6014} -string {av_pipeline} -suppress

# [Constraints 18-4570] The 11 OE, CS and RESET registers of the HyperRAM have
# IOB=TRUE (M2M/common.xdc) and are inside pblock_hr (M2M/MEGA65-R*.xdc). The
# IOB wins, which is what we want: a fixed clock-to-out (hyperram_tx.vhd).
set_msg_config -id {Constraints 18-4570} -string {i_hyperram} -suppress

# [Designutils 20-1567] Synthesis does no hold fixing and ignores the
# set_multicycle_path -hold of the QNICE EAE in common.xdc. Implementation
# reads and applies it.
set_msg_config -id {Designutils 20-1567} -string {common.xdc} -suppress
