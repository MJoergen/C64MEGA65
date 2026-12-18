# Audio

This chapter follows the sound from the SID to HDMI and to the 3.5 mm jack:
the SID settings, the Stereo Mix, the volume and "Audio improvements". It is
short, because most of the work is done by the SID of the MiSTer core and by
the AV pipeline of M2M. [Architecture](architecture.md) explains the layers
and the clock domains that this chapter mentions.

## From the SID to the speaker

```
 fpga64_sid_iec.vhd   two SIDs: left and right, 18 bit signed, core clock
        |
        v
 main.vhd             audio_processing_proc   bits 17 to 2, clamped      -> 16 bit
                      audio_stereo_mix_proc   Stereo Mix, register       -> 16 bit
                      audio_volume_proc       x C_VOL_LUT, register      -> 16 bit
        |
        v
 framework.vhd        i_main2audio (cdc_stable): core clock -> audio clock, 12.288 MHz
        |
        v
 av_pipeline.vhd      select_or_mute_audio: raw, or audio_out.v ("Audio improvements")
        |
        +--> digital_pipeline.vhd   HDMI: 16 bit PCM at 48 kHz (no sound in DVI mode)
        |
        +--> board file             R3: pcm_to_pdm.vhdl, PDM on pwm_l_o and pwm_r_o
                                    R4 to R6: audio.vhd, AK4432 DAC at 48 kHz
```

Everything up to the volume runs in the core clock domain. HDMI and the jack
get the same samples (after "Audio improvements", if it is on), so the Stereo
Mix and the volume act on both outputs in the same way.

## The SID settings

The submenu "SID" selects the models and the address of the second SID.
`mega65.vhd` decodes it into `sid_setup` (the model per SID, low bit = left
SID, 0 = 6581, 1 = 8580) and `sid_port`, and `main.vhd` passes both to
`fpga64_sid_iec.vhd` as `sid_ver` and `sid_mode`.

The MiSTer core always has two SIDs, one per channel. What changes is which
of them answers a write:

| Setting | Left SID answers at | Right SID answers at |
|---|---|---|
| Mono SID, 6581 or 8580 (default: 6581) | `$D400` and its mirrors | the same writes: both channels play the same |
| Right SID port D420 (default for stereo) | `$D400` area where A5 = 0 | where A5 = 1, so `$D420` |
| D500 | `$D400` area where A8 = 0 | where A8 = 1, so `$D500` |
| DE00, DF00 | `$D400` and its mirrors | I/O 1 or I/O 2 of the Expansion Port |
| Same as left SID port | `$D400` and its mirrors | the same writes |

"Same as left SID port" with two different models is the "pseudo-stereo" of
the help screen: one tune, played by a 6581 on the left and an 8580 on the
right. A second SID at DE00 or DF00 shares its address with cartridges, so
the menu warns before it is switched on, see [The on-screen menu](menu.md).

Both filters are on (`sid_filter => "11"`), and both SIDs use the default
filter curves (`sid_cfg => "0000"`). The MiSTer core can load custom filter
curves through `sid_ld_*`; we tie these inputs off.

## From 18 to 16 bits

The SID delivers 18 bits per channel, and `audio_processing_proc` takes bits
17 to 2. It is the mixer of MiSTer's `c64.sv` without the sources that we do
not have (Sound Expander, DigiMax, the noise of the tape drive), so its clamp
to 16 bits never acts.

## Stereo Mix

A stereo SID tune plays one SID hard left and the other hard right, which
is tiring on headphones. The submenu "Stereo" inside "Volume" blends the two
channels (GitHub issue #247). `audio_stereo_mix_proc` does the arithmetic of
`aud_mix_top` in MiSTer's `sys/audio_out.v` (M2M has a copy in
`M2M/vhdl/av_pipeline/audio_out.v`):

| Setting | `audio_stereo_mix_i` | MiSTer | Own side | Other side |
|---|---|---|---|---|
| Full Stereo (default) | `00` | None | 100% | 0% |
| Wide Stereo | `01` | 25% | 87.5% | 12.5% |
| Narrow Stereo | `10` | 50% | 75% | 25% |
| Mono | `11` | 100% | 50% | 50% |

The weights of each blend add up to one, so the result cannot clip; the
17-bit intermediate and `clamp16` (MiSTer's output clamp) are only a guard. A
mono SID setup drives both channels with the same signal, which Full, Wide
and Narrow pass unchanged and Mono changes by one LSB at most. So the setting
is only audible with a stereo SID, and the menu line "Volume: 80% Wide" shows
the tag only then (`SUBMENU_SUMMARY` in `CORE/m2m-rom/m2m-rom.asm`). One
small difference to MiSTer: it mixes in the other channel of the previous
sample, we take both channels of the same sample.

## Volume

The slider has 21 steps from 100% down to 0%. The steps follow the loudness
that the ear hears, not the amplitude: 50% sounds half as loud as 100%, which
is -10 dB, and 25% a quarter, -20 dB. The gain of a step with p percent is

    gain = (p / 100) ^ (log2(10) / 2) = (p / 100) ^ 1.661

stored in `C_VOL_LUT` of `main.vhd` as unsigned Q15: `x"8000"` is 1.0.

| Step | 100% | 75% | 50% | 25% | 5% | 0% |
|---|---|---|---|---|---|---|
| `C_VOL_LUT` | `x"8000"` | `x"4F60"` | `x"287A"` | `x"0CCD"` | `x"00E2"` | `x"0000"` |
| Gain | 1.0 (0 dB) | 0.62 (-4.2 dB) | 0.32 (-10 dB) | 0.10 (-20 dB) | 0.007 (-43 dB) | mute |

`audio_volume_proc` multiplies the 16-bit sample with the 17-bit gain (a
signed number with a 0 on top) and keeps bits 30 to 15 of the product. At
100% this is bit-transparent, and as the gain never exceeds 1.0, the volume
cannot clip. The process is registered, so Vivado maps the two products into
DSP48 slices.

The volume models the knob of the amplifier, not a part of the C64. The SID
and its own volume register are not touched.

## Why the decoders are registers

`volume_decode_proc` in `mega65.vhd` turns the radio group of the slider into
`main_volume` (0 to 20), `stereo_mix_decode_proc` turns the four Stereo Mix
items into `main_stereo_mix`. The Shell writes the menu bits one at a time
(also when the keyboard shortcuts "Volume down" and "Volume up" move the
slider), and the framework moves every bit of the menu into the core clock
domain on its own. So while the selection moves from one item to the next,
the core can see no bit or two bits set for a moment.

Both decoders are registers that hold their value while no bit is set, and
the volume decoder takes the lower volume when two are set. So only the old
and the new value are ever applied. A decoder that falls back to 100% on "no
bit" would let a loud sample through, and you would hear a click.

## Audio improvements

M2M carries MiSTer's output stage, `M2M/vhdl/av_pipeline/audio_out.v`, with
the IIR filter of `M2M/vhdl/controllers/MiSTer/iir_filter.v`. It is a
low-pass filter, followed by a DC blocker and MiSTer's own mixer
(`aud_mix_top`). The coefficients are the `audio_*` constants in
`CORE/vhdl/globals.vhd`, taken from the defaults of MiSTer's `sys_top.v`
(with one difference, see [Known limits](#known-limits)).

"Audio improvements" in the submenu "SID" (on by default) selects this
filtered signal, off selects the raw one (`qnice_audio_filter_o`,
`select_or_mute_audio` in `av_pipeline.vhd`). The mute input exists but is
always off (`qnice_audio_mute_o`).

`audio_mix` in `globals.vhd` has to stay `"00"`. Our Stereo Mix is done in
`main.vhd`, because the output of `audio_out.v` is only heard while "Audio
improvements" is on. Setting `audio_mix` as well would mix the channels
twice.

## HDMI and the 3.5 mm jack

`framework.vhd` moves the two 16-bit samples from the core clock into the
audio clock of 12.288 MHz (`i_main2audio`, a `cdc_stable` for 32 bits) and
feeds them into the AV pipeline.

* **HDMI.** `digital_pipeline.vhd` sends 16-bit PCM at 48 kHz. The Audio
  Clock Regeneration uses N = 6144, and CTS is the pixel clock in kHz; the
  Raw modes alternate between two CTS values, see
  [HDMI frame rates](hdmi-frame-sync.md). In DVI mode (`qnice_dvi_o`) the
  HDMI output carries no sound.
* **3.5 mm jack on R3.** `pcm_to_pdm.vhdl` (from the MEGA65 core) turns the
  samples into a pulse density modulated bit stream at 12.288 MHz on two FPGA
  pins, `pwm_l_o` and `pwm_r_o`, which reach the jack through the analog
  circuit of the board. The R3 board also has a DAC (SSM2518); the core does
  not use it.
* **3.5 mm jack on R4 to R6.** `M2M/vhdl/controllers/M65/audio.vhd` drives
  the AK4432 DAC: a master clock of 12.288 MHz, a bit clock of 3.072 MHz and
  48 kHz per channel, each 16-bit sample at the top of a 32-bit slot.

## Where to find it in the code

| File | What is there |
|---|---|
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` | the SID instance, the address decode of both SIDs (`sid_sel_l`, `sid_sel_r`) |
| `CORE/C64_MiSTerMEGA65/rtl/sid/` | the SIDs of the MiSTer core |
| `CORE/vhdl/main.vhd` | `audio_processing_proc`, `audio_stereo_mix_proc`, `C_VOL_LUT`, `audio_volume_proc` |
| `CORE/vhdl/mega65.vhd` | `sid_setup`, `sid_port`, `volume_decode_proc`, `stereo_mix_decode_proc`, `qnice_audio_filter_o` |
| `CORE/vhdl/globals.vhd` | the coefficients of the output filter, `audio_mix` |
| `M2M/vhdl/framework.vhd` | `i_main2audio` |
| `M2M/vhdl/av_pipeline/av_pipeline.vhd`, `audio_out.v` | "Audio improvements", `select_or_mute_audio` |
| `M2M/vhdl/av_pipeline/digital_pipeline.vhd` | audio over HDMI |
| `M2M/vhdl/controllers/M65/pcm_to_pdm.vhdl`, `audio.vhd` | the jack on R3 and on R4 to R6 |

## How to test a change

* `CORE/vhdl/test/tb_stereo_mix/run.sh` (about 30 seconds) copies the volume
  table, `audio_stereo_mix_proc` and `audio_volume_proc` out of `main.vhd` and
  compares them bit by bit with `golden.py`, an independent model of
  `aud_mix_top` and of the volume. It also checks `C_VOL_LUT` against its
  formula, the latency of two registers, and the decoder of the Stereo Mix
  with torn menu updates.
* `CORE/vhdl/test/tb_shortcuts/run.sh decode` checks `volume_decode_proc`
  with torn menu updates.
* `M2M/rom/tests/summary_test.py` checks the menu line "Volume: 80% Wide".
* `M2M/rom/tests/menu_test.py` for a change of the menu items, see
  [The on-screen menu](menu.md).

There is no bench for `audio_out.v`, for the samples on HDMI and for the jack
(`tb_hdmi_raw_clock` checks only the CTS values of the audio clock
regeneration). Listen on the hardware, on both outputs.

## Known limits

* `audio_out.v` was written for MiSTer's audio clock of 24.576 MHz. Its
  `sample_ce` divides the clock by 512 and ignores `CLK_RATE`, so on the
  12.288 MHz of M2M it delivers only 24,000 samples per second. HDMI and the
  jack take 48,000, so every sample goes out twice. You hear it as mirror
  tones: a tone above 12 kHz comes back below 12 kHz (15 kHz also gives a
  9 kHz tone, louder than itself), and a tone below 12 kHz gets an image
  above it (5 kHz: 19 kHz, about 9 dB quieter). The filter wants 2 x 7.056
  million clock enables per second, more than the clock has, so it runs at
  almost every clock (6.14 instead of 7.056 MHz per channel), and the corner
  of its low-pass drops from about 20.6 to about 18 kHz. This is the sound
  with "Audio improvements" on, the default.
* `audio_cx1` in `globals.vhd` is 2, while MiSTer's `sys_top.v` has 3 as
  its default. With 2, the filter is about 0.4 dB quieter.
* With "Audio improvements" off, HDMI and the DAC of R4 to R6 take every
  48 kHz sample straight from the SID output, without a low-pass in front.
