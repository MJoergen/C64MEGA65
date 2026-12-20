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
`make_sd_long.py N` builds `card_longN`, `make_sd_rmb.py` and `make_sd_lfn.py`
the cards of the sections below. Build the cards again when the menu or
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
python3 runtext.py cfg <run> [card]  config file writes against sd/<card>.cfg.bin
python3 runtext.py peaks <run>       per dump: deepest bank, lowest SP
python3 osmtext.py --summary <run>   every menu screen as one line
python3 evalsteps.py <run> [--card C] menu bits and config file writes per step
python3 mapstack.py <run>            call chains at the peaks of the banks
python3 steps.py <run>               key repeat: the steps while a key is held
python3 compare.py <run A> <run B>   two runs of one scenario
python3 stackcheck.py <run>          lowest stack pointers against the layout
```

The scenarios `lfn_*` (below), `r2` and `r4` measure the stack depth of the
Shell. `blkapply.py` writes what a run saved onto its card, for a scenario that
goes on (`wl_box2` after `wa_reu`).

The config file has three blocks on the card: the bytes of the menu lines and the
invisible settings, then the records of the remembered files (issue #32).
`make_sd2.py` writes `sd/<card>.cfg.bin` (the file) and `sd/<card>.cfg.lba` (its
first block), and `runtext.py cfg` and `evalsteps.py` use them to show which bytes
of the file a written block holds.

## Remembered files

The scenarios `rmb_*` show the remembered files of issue #32 with the real
`HANDLE_MOUNTING`: the restore at the start (one invisible menu session with one
`SC$PRESS_IN` per file), its window when a file is missing, and the save of a
mount. Their cards come from `make_sd_rmb.py`, and `rmbcheck.py` judges a run:

```bash
python3 make_sd_rmb.py                       # card_rmb1 .. card_rmb4
python3 sim.py run rmb_ok NEW --sim nvc --sd card_rmb1
python3 rmbcheck.py rmb_ok $QSYS_WORK/runs/rmb_ok/NEW_nvc
```

| Scenario | Card | What it shows |
|---|---|---|
| `rmb_ok` | `card_rmb1` | the restore loads `GOOD.CRT`, then mounts `Test Disk.d64` of a nested folder (drive 8 has "Unmount on reset" on, so it comes behind the `.crt`); no window although the REU is on; "Next disk" right after it mounts the next image of that folder and saves the new record |
| `rmb_stop` | `card_rmb1` | Run/Stop held from the reset on: one line on the UART, nothing restored |
| `rmb_miss` | `card_rmb2` | the window of a missing file; "Try again" shows it again; "Forget this file" saves an empty record, the switch stays on |
| `rmb_notnow` | `card_rmb2` | the same window; "Not now": nothing is saved |
| `rmb_user` | `card_rmb3` | a mount in the file browser (into `/c64/games/sub`), Help: the save writes the record |
| `rmb_reboot` | `card_rmb3b` | the card of `rmb_user` with its writes (`make_sd_rmb.py --reboot <run of rmb_user>`): the restore mounts the image |
| `rmb_long` | `card_rmb4` | a mount of an image whose path has 271 characters: after the mount, the window that it cannot be remembered |

The model of the virtual drives keeps a mount during a reset of the C64, which
`vdrives.vhd` drops, and a reset does not unmount anything there: the order of
the restore shows up in `uart.log` only. `rmb_ok` and `rmb_user` mount a whole
D64 and take a simulated second more than the others.

## Long file names and the stack

The FAT32 library of the Monitor puts the name of a file that it opens on the
stack twice, and a name can have 255 characters. Below `OPTM_RUN`, which
reserves one word per menu line, these are the deepest chains of the general
stack, and a folder with such a name is the deepest chain of the stack of the
file browser (`doc/developers/firmware.md`, sections "The general stack" and
"The stack of the file browser").
`make_sd_lfn.py` builds the cards, and `stackcheck.py` compares the lowest
stack pointer of a run with the end of the file browser heap and the lowest
stack pointer of the file browser with the end of its stack, both from the
listing of the firmware of the run, and it checks that the Shell did not start
again:

```bash
python3 make_sd_lfn.py                       # card_lfn, card_lfnr, card_lfnp
python3 sim.py run lfn_key NEW --sim nvc --sd card_lfn
python3 stackcheck.py $QSYS_WORK/runs/lfn_key/NEW_nvc
```

| Scenario | Card | What it shows |
|---|---|---|
| `lfn_key` | `card_lfn` | the keyboard shortcut Load CRT loads a `.crt` whose name has 255 characters: the deepest chain |
| `lfn_menu` | `card_lfn` | a disk image with such a name, mounted from the visible menu; "Next disk" mounts the next one |
| `lfn_rmb` | `card_lfnr`, `card_lfnp` | the restore at the start: a `.crt` and a disk image with names of 254 characters, or a disk image 124 folders deep |
| `lfn_dir` | `card_lfn` | the file browser changes into a folder whose name has 255 characters and mounts a disk image from it: the deepest chain of the stack of the file browser |

The spy (`G_SPY`) finds the stack of the file browser by the jump of the stack
pointer in `SELECT_FILE`: `sim.py` takes its lowest word from the listing
(`VAR$STACK_START` - 2 - `B_STACK_SIZE`), and `bsp_min` in `spy.log` is the
lowest stack pointer of the browser. A run folder of an older `qsys_tb.vhd`
does not count: its `sp_min` misses the first part of the run or the browser.
`stackcheck.py` rejects it; run the scenario again.
