# tb_hdmi_raw_wiring

Tests how `M2M/vhdl/av_pipeline/digital_pipeline.vhd` wires the genlock of the raw HDMI modes ([issue #184](https://github.com/MJoergen/C64MEGA65/issues/184)): the reference pulse, the instance of `hdmi_genlock.vhd` and the multiplexer in front of the `htotal` input of the scaler. Background: `doc/developers/hdmi-frame-sync.md`, section "The genlock".

```
CORE/vhdl/test/tb_hdmi_raw_wiring/run.sh          # all scenarios, 10 minutes with JOBS=2
CORE/vhdl/test/tb_hdmi_raw_wiring/run.sh C E      # some of them
CORE/vhdl/test/tb_hdmi_raw_wiring/run.sh mutants  # broken copies of digital_pipeline.vhd
```

`mutants` takes about 20 minutes. `JOBS` (default 2) sets the number of parallel simulations, `KEEP=1` keeps the build directory with the VCD files and the logs.

## What is real and what is a model

* Real: `digital_pipeline.vhd`, `hdmi_genlock.vhd` and `crop.vhd`, wired as in `av_pipeline.vhd`.
* `ascal_timing.vhd`: the entity of the real `ascal.vhd` with only its output timing generator inside, cycle exact.
* The core is a model of the syncs and the blanking of `video_sync.vhd` (PAL 504 x 312, NTSC 520 x 263 dots, one dot per four core clocks).
* `video_overlay`, `vga_to_hdmi` and the serializers are empty stand-ins.
* The clock periods are given in femtoseconds, so a C64 frame has as many pixel clocks of the raw mode as on the hardware.
* Scenario H replaces the genlock by `genlock_hostile.vhd`, whose `htotal_o` is always wrong.

The bench starts the core so that the genlock locks after 8 measurements; the long pull-in from any phase is the subject of `tb_hdmi_genlock`. Each run ends with `RESULT: PASS` or `RESULT: FAIL`.

## Scenarios

| | Core | Zoom-in | What happens |
|---|---|---|---|
| A | PAL | off | raw 16:9 until locked; raw 4:3 with a new clock (`hdmi_rst_i` pulse); 4:3; raw 4:3 again |
| B, C | PAL | on, off | raw 4:3, raw 5:4 until locked |
| D | NTSC | off | raw 16:9 until locked |
| E | NTSC | on | 4:3 without the core; raw 4:3 without a new clock until locked; back to 4:3 |
| F | NTSC | on | raw 5:4 until locked |
| G | PAL | off | the ten standard modes, and two raw codes that last one clock cycle between them |
| H | PAL | off | hostile genlock: the ten standard modes, then raw 16:9 for a few lines |

## What `check_wiring.py` checks in the VCD

* **Reference**: the register falls one core clock after the rising edge of the cropped vsync and rises one core clock after the first moment in which both cropped blanking signals are low. Each rise gives one `hdmi_ref` pulse of one HDMI clock, 1 to 3 HDMI clocks later. With zoom-in the cropped vblank falls in every line, the reference only once per frame.
* **Standard modes**: the scaler gets the line length of the record in every clock cycle, also in H, where only the multiplexer keeps it right.
* **Raw modes**: the scaler gets `htotal_o` of the genlock; the distance of each HDMI picture start from the reference agrees with the stretch; `locked_o` rises once and stays; after the lock the distance stays within `target - surplus - 2` and `target + 2`.
* **Mode changes**: into and out of a raw mode with and without a new clock; after a clock change the genlock has to lock again.
* **One-cycle raw codes** (G): in that clock cycle the scaler gets the `htotal` of the record of that code.
* The mode vector of the bench equals `VIDEO_MODE_VECTOR` of `framework.vhd`.

`run.sh mutants` must kill every mutant except M02 (genlock always enabled), which is harmless: in the standard modes the multiplexer feeds the scaler from the record. M18 (reference cleared at the end of the vsync instead of its start) gives the same pulses for the rasters of the C64, so only the check of the moment at which the register is cleared catches it. Not covered: pixels, sound and the real scaler (see `tb_hdmi_raw`).
