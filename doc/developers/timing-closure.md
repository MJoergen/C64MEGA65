# Timing closure and the re-roll

Now and then a board misses timing although nothing is wrong with the design:
one hold check in the HyperRAM read path misses by a few tens of picoseconds.
This chapter explains that path, why neither Vivado nor a change of the design
repairs it, how `CORE/build_all.sh` re-rolls such a board, and what the
sign-off gates check. How to start a build: [developers.md](../developers.md).

## The failing path

The HyperRAM sends its data together with a strobe, RWDS, and both change at
the same moment. The FPGA delays the strobe, first in an IDELAY and then on
its way through the fabric, so that its edges fall into the valid window of
the data, and clocks the input flip-flops of the eight data lines with it
(`M2M/vhdl/controllers/hyperram/hyperram_rx.vhd`):

```text
hr_d_io[n]  --> IBUF ----------------------------------------> IDDR D  (hard-wired)
hr_rwds_io  --> IBUF --> IDELAYE2 (FIXED, 20 taps) --> fabric --> IDDR C
                                                       route   \-> receive FIFO
```

Everything in this picture is fixed silicon on fixed sites, the same on R3,
R4, R5 and R6, except one thing: the fabric route from the IDELAY to each
IDDR. The strobe runs on general routing (`CLOCK_BUFFER_TYPE NONE` in
`M2M/common.xdc` keeps Vivado from putting a global clock buffer into it), so
its route depends on where the placer puts the receive FIFO and the other
loads. It changes by a few tenths of a nanosecond from build to build.

```text
                0 ns                    5 ns                    10 ns
RWDS (pin)      /~~~~~~~~~~~~~~~~~~~~~~~\_______________________/~~~~
DQ (pin)     ---X=========== word 0 ====X=========== word 1 ====X====
                    |<--- valid --->|       |<--- valid --->|
strobe at IDDR  ___________________/~~~~~~~~~~~~~~~~~~~~~~~\_________
                |<-IDELAY + route->^ samples word 0        ^ samples word 1
```

`M2M/common.xdc` describes the chip: a data word is valid from 0.8 ns after a
strobe edge until 0.8 ns before the next one (`tDSSmax`, `tDSHmin`). The
IDELAY delays the strobe by about 2.5 ns, a quarter of the period, and the
route adds 1.3 to 1.6 ns. So in the slow corner the sampling edge sits close to
the end of the window, as in the picture, and the longer the route, the closer
it comes. That end is the hold check: the hold slack of a data bit is about
1.5 ns minus its route. Two R3 builds show the range: with about 1.60 ns to the
IDDR of DQ4 the check missed by 0.055 ns
([issue #224](https://github.com/MJoergen/C64MEGA65/issues/224)), with
1.306 ns it passed with 0.237 ns to spare.

## How to recognize it

The summary of `build_all.sh` shows a board with a positive WNS and a slightly
negative WHS, for example `RESULT R3 TIMING-FAILED WNS=0.345 WHS=-0.055`. In
the timing summary of the run (in `CORE/CORE-R3.runs/impl_1`) the failing path
is a hold path from the port `hr_d_io[n]` to the D input of
`hyperram_rx_inst/iddr_dq_gen[n].iddr_dq_inst`, clocked by `hr_rwds`. Its
requirement of 0.000 ns is normal for a hold check (launch and capture are the
same strobe edge), and the input delay of 4.2 ns (5.0 ns minus 0.8 ns) belongs
to the arrival time. Neither of them points to a wrong constraint. Any other
failing path is a different story, see the last section.

## Why the tools cannot fix it

The router repairs a hold violation by making the data path longer. Here the
data path is the hard-wired connection from the pad to the IDDR, so there is
nothing to make longer, and the router does not shorten the strobe route.
`phys_opt_design` after routing only works on setup. And Vivado is
deterministic: the build of issue #224 was run again and missed by the same
0.055 ns. There is no seed for the placer; another placer or router directive
is the closest thing to one.

## Why we do not touch the delay

The IDELAY value 20 (`IDELAY_VALUE` in `hyperram_rx.vhd`) is the result of a
long process in the field: single MEGA65 machines (serial numbers, not board
revisions) differ a little in their HyperRAM timing, and 20 works on all of
them that we know of. Another tap value moves the sampling point of every
MEGA65 away from that proven setting, which needs a new field test and not a
build fix. Forcing the route of the strobe (fixed routing, delay targets)
moves the sampling point in the same way. Looser input delays in `common.xdc`
would only hide the missing margin. A new placement changes none of this: it
gives the strobe a route from the same distribution that every shipped
bitstream was drawn from.

## How the re-roll works

`build_all.sh` first builds all boards that you asked for. Then it re-rolls a
board if its last `RESULT` line says `TIMING-FAILED`, if neither WNS nor WHS
is below `-REROLL_MAX_MISS` (0.3 ns by default), and if the checkpoints of the
build are newer than the journal of its Vivado session. A failed synthesis or
implementation, a failed sign-off gate, a debug build and a bigger miss are
never re-rolled, and `--no-reroll` switches the re-roll off.

`CORE/reroll_bitstream.tcl` starts every attempt from a checkpoint of the
failed build, so the netlist and the constraints stay the same:

```text
checkpoint of the build              what an attempt does
mega65_r3_opt.dcp                --> place_design <directive>, phys_opt, route, phys_opt
mega65_r3_physopt.dcp            --> route_design <directive>, phys_opt
mega65_r3_postroute_physopt.dcp  --> phys_opt_design AggressiveExplore
```

After a hold miss it tries 10 new placements first, because the placement
decides the route of the strobe, and then 5 new routings of the old placement.
After a setup miss alone the order is the harder `phys_opt_design`, the
routings, the placements. An attempt that meets hold but misses setup gets one
more pass of `phys_opt_design -directive AggressiveExplore`. The directives of
the project strategy are left out, because the failed build used them
already. All four `.xpr` use `Performance_ExplorePostRoutePhysOpt`; keep it
like this, the re-roll needs its checkpoint after the post-route
`phys_opt_design`.

An attempt with a new placement takes about as long as the implementation part
of a normal build, one that keeps the placement less. Before the first attempt
the script checks the sign-off gates once on the checkpoint, because no
placement can repair a gate. The first attempt that meets setup and hold wins.
If it fails a gate, the re-roll ends with `SIGNOFF-FAILED` and tries no other
attempt.

The bitstream and the `.mmi` of the winner replace `mega65_r3.bit` and
`mega65_r3.mmi` in `CORE/CORE-R3.runs/impl_1`, where `make_release.py` and `m65`
expect them. `mega65_r3_reroll.txt` next to them records the winner. All other
reports in that folder belong to the failed first pass, except the ones with
`_reroll` in their name. The log is `CORE/build_R3_reroll.log`, and the summary
of `build_all.sh` lists every attempt:

```text
RESULT R3 OK after re-roll 2/15 (place_design ExtraTimingOpt, ...) WNS=0.312 WHS=0.036 bit=...
    first pass: TIMING-FAILED WNS=0.345 WHS=-0.055
    REROLL R3 1/15 place_design ExtraPostPlacementOpt, ...: fail WNS=0.301 WHS=-0.012 (10 min)
    REROLL R3 2/15 place_design ExtraTimingOpt, ...: PASS WNS=0.312 WHS=0.036 (10 min)
```

## Why a re-rolled bitstream is as good as any other

Only placement, routing and physical optimization are new. The result goes
through the same checks as a first pass: the full timing analysis, the
design-rule check of `write_bitstream` and the gates of
`CORE/signoff_gates.tcl`, which `build_bitstream.tcl` and
`reroll_bitstream.tcl` share. It is reproducible, too: the same checkpoint and
the directives in `mega65_r3_reroll.txt` give the same bitstream again. It is
the one case in which the command line gives another bitstream than *Run
Implementation* in the IDE.

## After a build in the IDE

Running the implementation in the IDE again changes nothing. But its
checkpoints are the ones that the re-roll needs, so start it by hand from the
folder `CORE`, with the board, the number of jobs (Vivado uses at most 8), and
WNS and WHS of the failed build:

```bash
vivado -mode batch -source reroll_bitstream.tcl -tclargs R3 4 0.345 -0.055
```

The IDE does not run the sign-off gates. To check a bitstream that met timing
there, open the implemented design and type in the Tcl console:

```text
cd <your clone>/CORE
source signoff_gates.tcl
signoff_gates
signoff_bus_skew BUS-SKEW
```

Each of the two commands returns a list of problems, and the second one also
prints the numbers of the paddle crossing. Two empty results mean that all
gates passed.

## The sign-off gates

A constraint that names a renamed object constrains nothing, and Vivado only
warns about it somewhere in a long log. The design builds, meets timing and
fails on the hardware, maybe only now and then. So `CORE/signoff_gates.tcl`
checks the important lines of `CORE/CORE.xdc` on the open design. A failed
gate ends the build with `SIGNOFF-FAILED` (a debug build only prints it).

| Gate | Why |
|---|---|
| the pins `CORE/hr_core_speed_reg[0]/Q` and `[1]/Q` of `set_case_analysis` exist | they force the clock multiplexer to the fastest core clock; without them the core is timed against several clocks or none ([Clocks and resets](clocks-and-resets.md), section "Timing constraints") |
| `main_clk` exists, comes from `CORE/clk_gen/i_clk_c64_ntsc_ff/CLKOUT0` and has about 30.497 ns | the next slower core clock has 30.556 ns, so a wrong leg is easy to miss |
| `qnice_clk` exists | `CORE.xdc` cuts the paths between it and `main_clk` |
| the false paths inside `iec_drive` hit their pins (`busy_reg` of `c1541_track`, `dtype_reg`, `sd_rdreq_sync` of the 1581) | they break first when `iec_drive` changes, and a broken one is a metastability problem that only shows on the hardware |
| the `set_bus_skew` of the paddle crossing finds 32 source and 32 destination flip-flops | otherwise a part of the bus is not checked ([Keyboard, joysticks, paddles and mice](keyboard-and-joysticks.md)) |
| `report_bus_skew` of the routed design: no constraint violated (the XPM FIFOs included), the paddle crossing once, with 32 endpoints and 10 ns | a bus skew violation shows neither in WNS nor in WHS |

If you rename an instance or a signal that `CORE.xdc` names, change
`CORE.xdc` and `signoff_gates.tcl` in the same commit.

## When a board misses timing for another reason

The re-roll also takes a small setup miss, because one more `phys_opt_design`
or another placement often closes it. But a miss of more than 0.3 ns, a hold
miss outside of `hyperram_rx`, or a setup miss that comes back with every
build is not placement luck. A re-roll might hide it once, and the next change
brings it back, so do not raise `REROLL_MAX_MISS`. Look at the failing path:

* **Between two unrelated clocks**, with a huge negative slack: a clock domain
  crossing without a synchronizer or without its constraint. Add the
  synchronizer, then constrain the path like its neighbors in the two `.xdc`
  files (`set_false_path`, or `set_max_delay -datapath_only` for Gray-coded
  FIFO pointers). Vivado's `report_cdc` lists all crossings.
* **Inside `main_clk`:** the core is timed at 30.5 ns, the NTSC flicker-free
  clock. The report shows the logic levels; a new condition at the end of a
  long decoder is the usual suspect. Break the chain with a register where the
  timing of the C64 allows it, and run the benches of the subject afterwards.

Read the critical warnings of the synthesis log, too: [Testing without
hardware](testing.md), section "What simulation cannot tell".

## Where to find it in the code

| File | What |
|---|---|
| `CORE/build_all.sh` | builds the boards, decides about the re-roll, prints the summary |
| `CORE/build_bitstream.tcl` | builds one board from its `.xpr`, checks timing and gates, prints `RESULT` |
| `CORE/reroll_bitstream.tcl` | the attempts of the re-roll, replaces the bitstream |
| `CORE/signoff_gates.tcl` | `signoff_gates` and `signoff_bus_skew` |
| `CORE/CORE.xdc` | clock selector, `main_clk`, crossings, bus skew of the paddles |
| `M2M/common.xdc` | clocks of the framework, HyperRAM, QNICE, scaler, Ethernet |
| `M2M/vhdl/controllers/hyperram/hyperram_rx.vhd` | the IDELAY of the strobe and the IDDRs |
