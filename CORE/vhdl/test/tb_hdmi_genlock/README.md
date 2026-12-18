# tb_hdmi_genlock

Tests `M2M/vhdl/av_pipeline/hdmi_genlock.vhd`, which keeps the HDMI picture of a raw mode 2.0 ms behind the picture of the C64 by making 16 lines of the vertical back porch longer ([issue #184](https://github.com/MJoergen/C64MEGA65/issues/184)). Background: `doc/developers/hdmi-frame-sync.md`, section "The genlock".

```
CORE/vhdl/test/tb_hdmi_genlock/run.sh [PART] [--keep]
```

| Part | What it does | Time |
|---|---|---|
| `pal720` ... `ntsc480` | the complete simulation of one raw mode | 5 to 24 min |
| `modes` | all four | about 30 min |
| `quick` | the four modes with fewer starts and disturbances, and `synth`; for work on the entity | 5 min |
| `xcheck` | the stepped scaler model against one that is stepped at every clock edge | 3 min |
| `synth` | `ghdl --synth`: no latch (a copy with a latch must fail), prints the flip-flop count | seconds |
| `mutants` | 24 broken copies of `hdmi_genlock.vhd` (defined in `run.sh`), each must fail | 8 min |
| `all` (default) | everything above; run it once at the end of a change | 36 min |

Times of the 8-core development machine; two simulations run at the same time. Ends with `RESULT: PASS` or `RESULT: FAIL ...` with the parts that failed. A failed check prints `TB_ERROR <mode> inst <n> (<name of the instance>) frame <f>: ...`, and a simulation stops after 20 errors. `--keep` keeps the build directory with the logs and prints its path. Needs GHDL 5.1.1 (or `GHDL`) and python3.

## What is real and what is a model

* Real: `hdmi_genlock.vhd`, 35 instances side by side on the pixel clock of the mode.
* `tb_ascal_timing_pkg.vhd`: a cycle-exact copy of the output timing generator of `ascal.vhd`. Its `htotal` input is the `htotal_o` of the instance, so the stretch acts as on the real scaler. The bench steps it only at the clock edges where something can change, which makes the simulation about ten times faster; `xcheck` proves that this changes nothing.
* The reference: one pulse per C64 frame through a model of the two-flip-flop crossing, including its random one-cycle uncertainty. The pixel clock period is chosen in femtoseconds so that a C64 frame is a whole number of femtoseconds: the ratio of the two clocks is exact and does not drift.
* The four raw modes (`C_MODES` in `tb_hdmi_genlock_pkg.vhd`) with the totals of their records.

## Instances

20 start instances begin at phases all over the frame: far below the target, at the edges of the lock window, at the target, inside the band, at its end, just beyond it (the longest pull-in), in the middle of the frame, with the reference in the same cycle as the measurement and inside the aperture of the synchronizer. 15 disturbance instances lock first and then lose references, pause for 150 frames, jump, see `rst_i`, `enable_i` (also for single clock cycles), `htotal_i` and `target_i` change.

## Checks

* Every clock edge: `htotal_i <= htotal_o <= htotal_i + 256`; with `enable_i = '0'` or after `rst_i` the output equals the input; `stretch_o` and `locked_o` equal a model of the control law in the bench.
* Every line end: an undisturbed line is `htotal_i` long, except the 16 stretch lines, which share the stretch `k` of the frame.
* Every measurement: the first one is the start phase, `d` then moves by `k` minus the surplus of the mode, every lock comes within 8 s (PAL 720p), 6 s (NTSC 720p), 3 s (576p) or 2 s (480p), the lock is lost only through a disturbance, and in the steady state `k` and `d` stay within the uncertainty of the crossing.
* Over 300 locked frames the HDMI frames are as long as the C64 frames, within one pixel clock plus the aperture.

Not covered: the wiring in `digital_pipeline.vhd` (`tb_hdmi_raw_wiring`) and the real scaler with a picture (`tb_hdmi_raw`).
