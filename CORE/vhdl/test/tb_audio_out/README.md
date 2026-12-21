# The output stage of "Audio improvements" (issue #276)

With "Audio improvements" on, the sound of the SID passes MiSTer's output stage `M2M/vhdl/av_pipeline/audio_out.v` before HDMI and the DAC take their 48,000 samples per second. The stage makes its own sample rate from its clock with a fixed divider, and M2M runs it on another clock than MiSTer does. If it delivers 24,000 or 96,000 samples per second, no tool complains: the build is fine and you only hear it, as mirror tones and a loss of treble. This bench checks that the stage, as `av_pipeline.vhd` instantiates it, delivers one clean sample for every sample that the consumers take. How the stage works: `doc/developers/audio.md`, section "Audio improvements".

## How to run

```
CORE/vhdl/test/tb_audio_out/run.sh [--keep]
python3 CORE/vhdl/test/tb_audio_out/mutants.py [--keep] [<mutant> ...]
```

Both need Icarus Verilog (`iverilog` and `vvp` in the `PATH`, or `$IVERILOG` and `$VVP`) and python3. `run.sh` takes about 40 seconds and ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL` followed by the names of the failed checks. `--keep` keeps the build directory with the samples, the logs and the parameters that were read from the sources.

`mutants.py` runs the bench on 20 changed copies of the sources and on one unchanged copy, `JOBS` of them at the same time (default 2). That takes about seven minutes with two jobs and two minutes with eight. Run it once at the end of a change.

## What is real and what is a model

* Real: `audio_out.v` and `M2M/vhdl/controllers/MiSTer/iir_filter.v`. `stage.py` reads the generic and the inputs of the instance `i_audio_out` from the sources before every run: `sample_rate`, `is_signed` and the wiring of the clock, the reset and the samples from `av_pipeline.vhd`, `G_AUDIO_CLOCK_RATE` from `framework.vhd` and the `audio_*` coefficients from `CORE/vhdl/globals.vhd`. It writes them into `tb_audio_out_params.vh` for `tb_audio_out.v`.
* Model of the SID: a source that puts out a new value 985,248 times per second. On the left two tones of 1 kHz and 11 kHz on an offset of 7680 (the offset of the SID at volume 15), on the right one tone of 15 kHz on an offset of -7680. After the tones both offsets make a step, in opposite directions.
* Model of the consumers: one sample every 256 clocks. `stage.py` computes the 256 from `HDMI_PCM_SAMPLING` in `digital_pipeline.vhd` and the audio clock, as `clk_synthetic_enable.vhd` does for HDMI, and compares it with the frame of `fs_counter` in `M2M/vhdl/controllers/M65/audio.vhd`, the driver of the AK4432.
* The bench sets the registers of the stage that have no reset to 0, as the FPGA does when it starts. A simulator would start them at X.

## What is checked

The names are the ones that `RESULT: FAIL` prints.

| Check | What it means |
|---|---|
| `consumers` | HDMI and the DAC take their samples at the same rate |
| `rate` | while the consumer takes 4800 samples, the output of the stage changes at least 4752 times (two equal samples in a row are possible), each time a multiple of 256 clocks after the change before. So no sample goes out twice and none is lost, whatever the phase between the stage and a consumer is |
| `mute` | the output is silent for the first 0.34 seconds after the reset |
| `formula` | the level of each tone is within 0.05 dB of a formula of the stage (`stage_gain` in `stage.py`: the transfer functions of the low-pass and of the DC blocker, computed from the coefficients) |
| `response` | the level of each tone is within 0.1 dB of the numbers in `doc/developers/audio.md`: -0.62 dB at 1 kHz, -0.67 dB at 11 kHz, -1.75 dB at 15 kHz. A change of the coefficients changes the sound, so it has to change these numbers, too |
| `mirror` | no tone at 24 kHz minus the frequency of a tone. Such a mirror tone is the mark of a stage that runs at half the sample rate |
| `rest` | everything in the output that is not one of the tones is at least 40 dB below them |
| `dc` | the offset is gone, on each channel |
| `crosstalk` | the tones of one channel do not appear in the other one |
| `blocker` | after a step of the offset the output of each channel falls to 1/e within 1024 samples, which is a corner of 7.5 Hz |
| `setup` | the sources look as `stage.py` expects them, and the simulation ran to its end |

## What it does not cover

* The switch itself: `select_or_mute_audio` in `av_pipeline.vhd`, which passes the raw samples while "Audio improvements" is off.
* Everything around the stage: the clock domain crossing in front of it, the audio packets of HDMI, the driver of the DAC and `pcm_to_pdm.vhdl` of the R3.
* The clamps of the stage: the tones stay below two thirds of the full scale.
* Synthesis, and how it sounds. Listen on the hardware, on HDMI and on the jack.

`stage.py` finds the instance by its first line `i_audio_out : audio_out` and its last line `); -- i_audio_out`, and the mutants search for text in the seven source files. If one of these texts changes, the runner fails with "found 0 times".

## Files

| File | Content |
|---|---|
| `run.sh` | the runner |
| `stage.py` | reads the sources, builds and runs the simulation, judges the samples |
| `tb_audio_out.v` | the bench: the stage, the model of the SID, the consumer |
| `mutants.py` | 20 mutants and a control |
