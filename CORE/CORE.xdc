## Commodore 64 for MEGA65 (C64MEGA65)
##
## MEGA65 port done by MJoergen and sy2002 in 2023 - 2026 and licensed under GPL v3

## hr_core_speed (CORE/vhdl/mega65.vhd) selects one of the four core clocks of clk.vhd:
##    00 = PAL original      31.527778 MHz  31.718 ns   i_clk_c64_orig
##    01 = PAL flicker-free  31.448993 MHz  31.798 ns   i_clk_c64_slow
##    10 = NTSC original     32.727273 MHz  30.556 ns   i_clk_c64_ntsc
##    11 = NTSC flicker-free 32.789700 MHz  30.497 ns   i_clk_c64_ntsc_ff
## We time the core only at the fastest one by forcing both select bits to 1. All four share the
## clock tree behind the mux, so this covers the slower ones as well. Keep the name main_clk, the
## constraints below and CORE/signoff_gates.tcl use it. signoff_gates.tcl checks the two pins,
## the source pin and the period.
## Details: doc/developers/clocks-and-resets.md, section "Timing constraints"
set_case_analysis 1 [get_pins CORE/hr_core_speed_reg[0]/Q]
set_case_analysis 1 [get_pins CORE/hr_core_speed_reg[1]/Q]

create_generated_clock -name main_clk [get_pins CORE/clk_gen/i_clk_c64_ntsc_ff/CLKOUT0]

## CDC in IEC drives, handled manually in the source code
set_false_path -from [get_pins -hier id1_reg[*]/C]
set_false_path -from [get_pins -hier id2_reg[*]/C]
## Name the 'busy' register of c1541_track with its full path: fdc1772.v of the 1581 has a
## 'busy' register, too, and its paths stay in one clock domain and need to be timed.
set_false_path -from [get_pins CORE/i_main/iec_drive_inst/c1541/drives[*].c1541_drv/c1541_track/busy_reg/C]
set_false_path -to   [get_pins CORE/i_main/iec_drive_inst/c1541/drives[*].c1541_drv/c1541_track/reset_sync/s1_reg[*]/D]
set_false_path -to   [get_pins CORE/i_main/iec_drive_inst/c1541/drives[*].c1541_drv/c1541_track/change_sync/s1_reg[*]/D]
set_false_path -to   [get_pins CORE/i_main/iec_drive_inst/c1541/drives[*].c1541_drv/c1541_track/save_sync/s1_reg[*]/D]
set_false_path -to   [get_pins CORE/i_main/iec_drive_inst/c1541/drives[*].c1541_drv/c1541_track/track_sync/s1_reg[*]/D]

## Disk type register that moves very slow (on each (re-)mount) and that is initialized with very stable signals
set_false_path -from [get_pins CORE/i_main/iec_drive_inst/dtype_reg[*][*]/C]
set_false_path -to   [get_pins CORE/i_main/iec_drive_inst/dtype_reg[*][*]/D]

## CDC in the simulated 1581 (D81), handled manually in fdc1772.v: the SD state machine runs on
## clk_sys (QNICE), the WD1772 on clkcpu (core). Request toggles, reset and done toggle cross here.
set_false_path -to [get_pins CORE/i_main/iec_drive_inst/c1581/drives[*].c1581_drv/fdc/sd_rdreq_sync/s1_reg[*]/D]
set_false_path -to [get_pins CORE/i_main/iec_drive_inst/c1581/drives[*].c1581_drv/fdc/sd_wrreq_sync/s1_reg[*]/D]
set_false_path -to [get_pins CORE/i_main/iec_drive_inst/c1581/drives[*].c1581_drv/fdc/sd_frst_sync/s1_reg[*]/D]
set_false_path -to [get_pins CORE/i_main/iec_drive_inst/c1581/drives[*].c1581_drv/fdc/sd_done_sync/s1_reg[*]/D]

## sd_lba is stable long before the request that makes clk_sys latch it
set_false_path -to [get_pins CORE/i_main/iec_drive_inst/c1581/drives[*].c1581_drv/fdc/sd_lba_reg[*]/D]

## qnice_clk and main_clk are asynchronous. Every crossing between them is synchronized in the
## source (two flip-flops, toggle handshakes, Gray-coded FIFO pointers in physical_1581_rdfifo),
## so we cut the pair in both directions, as M2M/common.xdc does for qnice_clk and hdmi_clk.
## This covers most of the exceptions above, too.
set_false_path -from [get_clocks qnice_clk] -to [get_clocks main_clk]
set_false_path -from [get_clocks main_clk]  -to [get_clocks qnice_clk]

## The four paddle values cross from qnice_clk to main_clk as one 32-bit bus through cdc_stable
## (i_qnice2main_paddles in framework.vhd). cdc_stable needs all bits within one main_clk period,
## and the false path above leaves them untimed (it wins over the set_max_delay in M2M/common.xdc),
## so we limit the skew. A false path does not override set_bus_skew. A violation shows only in
## report_bus_skew: signoff_gates.tcl checks it.
set_bus_skew -from [get_cells {i_framework/i_qnice2main_paddles/input_reg_gen.src_data_reg[*]}] -to [get_cells {i_framework/i_qnice2main_paddles/cdc_stable_gen.dst_data_d_reg[*]}] 10.000

