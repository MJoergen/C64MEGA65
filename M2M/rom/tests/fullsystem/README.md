# Full-system simulation of the Shell

The real firmware runs on the real QNICE system, and a script presses the keys.
`tb/qsys_tb.vhd` contains the unmodified `M2M/vhdl/qnice_wrapper.vhd` (CPU,
firmware ROM, string ROM, `config.vhd`), the video RAM of the on-screen menu,
`sw_cartridge_csr.vhd` and `crt_parser.vhd`. Keyboard, UART, HyperRAM, the
virtual drives and the SD card (`tb/sdcard_model_arch.vhd`) are models, and
everything the firmware does is logged. Use it for what the emulator tests in
the folder above cannot see: the whole menu of `config.vhd`, the SD card, the
stack and the 64 register banks of the real CPU, times of `IO$CYC_MID`.

```text
scenarios/r2.stim -> sim.py -> nvc: qsys_tb.vhd -> $QSYS_WORK/runs/r2/NEW_nvc/
                                    ^
make_sd2.py -> $QSYS_WORK/sd/card_full.blk  (sparse image of the SD card)
```

It is slow: with nvc a simulated second takes six to seven minutes, the boot
is 0.6 s. So the cycle counter of QNICE counts 32 per clock cycle, and a wait
of one second in the firmware takes 31 ms (`cycspeed 1` switches to real time).
`main` runs 6 min, `b1` 5, `wf_jiffy` 12, `e1` 22 and `r2` 27 min.

## Running a scenario

You need nvc, python3 and the firmware built by `CORE/m2m-rom/make_rom.sh`.

```bash
cd M2M/rom/tests/fullsystem
export QSYS_WORK=$HOME/qsys        # optional, default: temp folder of Python
python3 make_sd2.py                # card_full
python3 sim.py run r1 NEW --sim nvc --sd card_full
python3 sim.py run wc_crtcfg NEW --sim nvc --sd card_reucrt --board R3 --tag r3
```

The first lines of a scenario say what it does and usually which card it needs.
Without a word about the card it is `card_full`, except for `main`, `probe0`,
`probe1`, `smoke` and `fatal` (no card) and `e1` (`card_long120`, see
`gen_e1.py`). `make_sd2.py` builds `card_full`, with `--bad` `card_bad`, with
`--name jd --jd` `card_jd`, with `--name reu --on C64_OSM_SIM_REU` `card_reu`,
and `card_reucrt` is that plus `--on C64_OSM_SIM_CRT --off C64_OSM_EXP_PORT_HW`
(name `reucrt`); `card_simcrt` is the same without the REU (name `simcrt`). `make_sd.py` builds `card_files` and `card_empty`,
`make_sd_long.py N` builds `card_longN`. Build the cards again when the menu or
`CORE_VERSION` changes.

`NEW` is the firmware in `CORE/m2m-rom`. Any other name is a folder
`$QSYS_WORK/roms/<name>` with `m2m-rom.rom`, `m2m-strings.rom` and
`m2m-rom.lis`, so two firmwares can run the same scenario. `--cfg` takes a
patched design (`fatal_size`, `fatal_sub`, `bank32`, `bank32mod`; the header
of `sim.py` lists every patch). `QSYS_WATCH=LABEL1,LABEL2` counts how often the
CPU reaches two labels. GHDL works after `sim.py build --sim ghdl`, without
the CPU spy. `i2.stim` and `e1.stim` are made by `gen_i2.py` and `gen_e1.py`.

## Writing a scenario

One command per line, a line that starts with `#` is a comment; the header of
`tb/qsys_tb.vhd` lists the commands. Keys are the `M2M$KEY_*` masks of
`M2M/rom/sysdef.asm` (Help `0080`, F11 `0800`). `sim.py` replaces `{LABEL}`
everywhere, also in comments, by the address of the label in the firmware.
Copy the pattern of `r2.stim`: hold every key 3 ms (`press 0080 3`), then
`wait_quiet 20000 500`, and `dump` a screen when it matters. Traps: after
`press_until` a redraw that still runs can lose the next key. `wait_uart`
misses text that comes while a key is held. The file browser starts on `<..>`.
After `vddirty` the menu redraws itself: `wait_ms 30`, then `wait_quiet`.

## Looking at the result

A run ends up in `$QSYS_WORK/runs/<scenario>[-<tag>]/NEW_nvc/`: `uart.log`,
`vram_<tag>.txt` per `dump`, `events.log` (a `TIMEOUT` line: a wait did not
see what it waited for), `sd.log`, `spy.log`, `run_info.txt` and more.

```text
python3 runtext.py uart <run>        UART output as text
python3 runtext.py bits <run>        changes of the 512 menu bits, with names
python3 runtext.py peaks <run>       per dump: deepest bank, lowest SP
python3 osmtext.py --summary <run>   every menu screen as one line
python3 evalsteps.py <run>           menu bits and config file writes per step
python3 mapstack.py <run>            call chains at the peaks of the banks
python3 steps.py <run>               key repeat: the steps while a key is held
python3 compare.py <run A> <run B>   two runs of one scenario
```

`r2` and `r4` measure the stack depth of the Shell. `blkapply.py` writes what a
run saved onto its card, for a scenario that goes on (`wl_box2` after `wa_reu`).
