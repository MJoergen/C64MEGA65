# Stereo Mix benches (issue #247)

The submenu `Volume` > `Stereo: %s` blends the two channels of a stereo SID setup: `Full Stereo`, `Wide Stereo` (87.5% own side, 12.5% opposite side), `Narrow Stereo` (75% / 25%) and `Mono` (50% / 50%), the same blends as the "Stereo Mix" of MiSTer's C64 core. `mega65.vhd` decodes the menu bits in `stereo_mix_decode_proc`, and `main.vhd` mixes in `audio_stereo_mix_proc`, one register in front of the master volume (`audio_volume_proc`). How the audio path works: `doc/developers/audio.md`.

## How to run

```
CORE/vhdl/test/tb_stereo_mix/run.sh [mix|decode|wiring|all] [--keep]
```

Needs GHDL (`/usr/local/bin/ghdl` or `$GHDL`), python3 and git. About 30 seconds. The runner ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`. `--keep` keeps the build directory.

## What the parts cover

* `mix`: `run.sh` copies the volume table `C_VOL_LUT`, `audio_stereo_mix_proc` and `audio_volume_proc` out of `main.vhd` into `tb_stereo_mix.vhd.in`. The bench compares both channels bit by bit with `golden.py`, which transcribes MiSTer's `aud_mix_top` (`sys/audio_out.v`) with Verilog bit slices and adds the master volume. Phase 1: 9192 vectors (corner samples in all four modes, identical channels as from a mono SID, random samples, every volume step). Phase 2: a stream of one sample per clock cycle, each must appear exactly two clock cycles later. `golden.py lut` also checks `C_VOL_LUT` against its formula. Six mutants must fail.
* `decode`: `run.sh` copies the four `C_MENU_STEREO_MIX_*` constants, the declaration of `main_stereo_mix` and `stereo_mix_decode_proc` out of `mega65.vhd` into `tb_stereo_mix_decode.vhd.in`. The decoder is a register that holds its value while no bit of the group is set, because the Shell writes the menu bits one at a time. The bench checks the power-up value, every item, the hold, all 12 transitions through "no bit set" and through "both bits set", and that there is exactly one register on the rising edge. A lint refuses any other driver of `main_stereo_mix`. Eleven mutants and one lint mutant must fail.
* `wiring`: differential GHDL analysis of the complete `main.vhd` and `mega65.vhd` against the base commit `1470473`, each `mega65.vhd` against the entity of `main` of its own tree. No new diagnostic is allowed. Two mutants must be caught.

MiSTer takes the opposite channel from the previous sample, `main.vhd` and the model take it from the same sample. The arithmetic is the same.

## What it does not cover

The menu line `Volume: 80% Wide` of the Shell (`M2M/rom/tests/summary_test.py` tests it), and everything after `main.vhd`: the AV pipeline, HDMI and the 3.5 mm jack. The mutants of `run.sh` search for text in `main.vhd` and `mega65.vhd`, including the trailing comments `-- Wide Stereo`, `-- Narrow Stereo` and `-- OSM "Stereo Mix"`. If one of them changes, the runner fails with "mutant pattern found 0 times".

## Files

| File | Content |
|---|---|
| `run.sh` | runner: generates, builds and runs the benches, mutants, differential analysis |
| `golden.py` | golden model and vector generator |
| `tb_stereo_mix.vhd.in` | template of the audio path bench |
| `tb_stereo_mix_decode.vhd.in` | template of the decoder bench |
