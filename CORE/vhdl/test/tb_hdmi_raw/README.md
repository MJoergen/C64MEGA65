# tb_hdmi_raw: the raw HDMI modes with the real scaler

Tests the "Raw" HDMI modes ([issue #184](https://github.com/MJoergen/C64MEGA65/issues/184)) end to end: every HDMI frame has to show exactly one C64 frame, in order and without a tear line, and a standard mode must not change. Background: `doc/developers/hdmi-frame-sync.md`, sections "Raw: the HDMI picture follows the C64" and "Why 2.0 ms".

```
CORE/vhdl/test/tb_hdmi_raw/run.sh [quick|full|extra] [--keep]
```

On the 8-core development machine with nvc and `JOBS=3`: `quick` (3 simulations) about 2 minutes, `full` about 40 minutes, `extra` about 5 minutes. GHDL is about ten times slower (`SIM=ghdl`); `run.sh` takes nvc when it finds it (in the path, or `NVC`). Without an argument it runs `quick`. `JOBS` (default 3) sets the number of parallel simulations, `GENLOCK` another file for the genlock entity, `--keep` keeps the build directory with the logs. The runner prints one result line per simulation, the measured distances and the comparisons between simulations, and ends with `RESULT: PASS` or `RESULT: FAIL ...`. Needs GHDL 5.1.1 and python3, nvc 1.21 if present.

## What is real and what is a model

* Real: `ascal.vhd` (configured as in `digital_pipeline.vhd`, direct mode, nearest neighbor, so every output pixel tells where it comes from), `crop.vhd`, `hdmi_genlock.vhd`.
* The bench repeats the reference register, the synchronizer and the `htotal` multiplexer of `digital_pipeline.vhd`; it does not instantiate that file.
* The picture of the C64 follows `video_sync.vhd`. Every pixel carries its frame number (red), line (green) and column (blue), modulo 256.
* All clocks are exact fractions of the 100 MHz oscillator, without drift.
* The memory is a model of the R3 path (HyperRAM behind `avm_decrease` and the arbiter), optionally with random extra latency ("slowmem") for the other users of the HyperRAM.
* `run.sh` patches two expressions of a copy of `ascal.vhd` that are negative for a moment after the start. The hardware wraps them, the simulators stop with a bound check failure.
* The bench prepares the start of the scaler (a vsync before the first picture, a short first pass of the HDMI timing), so that the first HDMI picture can be checked. In PAL and with zoom-in the first picture after the start of the scaler is wrong anyway and is skipped.

## What is checked

1. Raw modes: each HDMI frame shows one C64 frame, the next one in order, no tear, the right geometry, the same picture signature as the standard mode.
2. Distance between the C64 writing a line and the scaler fetching it, per line; from it the range of start phases without a tear. Start phases inside the band of the genlock.
3. Zoom-in on, and switched off and on while locked.
4. Pull-in from below the target and from inside the tear zone.
5. A standard mode gives the same hash over all scaler outputs with and without genlock.
6. Setups that must fail: target 0.1 ms, pixel clock 10 % too fast, reference from the cropped vblank.

`quick` runs raw NTSC 480p with and without zoom-in and the 0.1 ms setup. `full` runs all six raw modes and all of the above, and with nvc one configuration with both simulators (equal hash). `extra` confirms the computed upper end of the tear-free range in PAL 576p and shows `Flicker-free` in standard NTSC 480p at its two thresholds (see "Known limits" of the chapter).

## Not covered

The OSM overlay and the HDMI encoder, the real HyperRAM controller, interpolators other than nearest neighbor (they fetch the same lines at the same moments), and long runs: the pull-in from above the band, a missing reference and a paused core are tested by `tb_hdmi_genlock`.
