# Testing without hardware

You changed something and want to know whether you broke anything, and you
have neither Vivado nor a MEGA65 at hand. This chapter shows the tools you
need, the kinds of tests that we have (each with one example), a map of all
benches, and what a simulation cannot tell you. Most chapters of this
documentation have a section "How to test a change" that names the benches of
their subject; this chapter explains how they work. The tests of the firmware
have their own guide in `M2M/rom/tests/README.md`.

## Contents

* [The short answer](#the-short-answer)
* [The tools](#the-tools)
* [What a bench looks like from the outside](#what-a-bench-looks-like-from-the-outside)
* [An emulator test of the firmware](#an-emulator-test-of-the-firmware)
* [A bench of one entity](#a-bench-of-one-entity)
* [Benches cut out of main.vhd](#benches-cut-out-of-mainvhd)
* [Golden traces and reference versions](#golden-traces-and-reference-versions)
* [A wiring check without Vivado](#a-wiring-check-without-vivado)
* [The complete firmware on the real QNICE](#the-complete-firmware-on-the-real-qnice)
* [The genuine 1581 ROM](#the-genuine-1581-rom)
* [Mutation testing](#mutation-testing)
* [A map of the benches](#a-map-of-the-benches)
* [Many suites in one go](#many-suites-in-one-go)
* [What simulation cannot tell](#what-simulation-cannot-tell)
* [Test programs for the hardware](#test-programs-for-the-hardware)
* [Writing a new bench](#writing-a-new-bench)

## The short answer

Run what fits your change, and run the quick set first. Say you changed how
the drive LED blinks in `main.vhd`. The chapter [Disk drives and the IEC
bus](drives.md) tells you in its section "How to test a change" to run
`tb_drive_led`:

```bash
CORE/vhdl/test/tb_drive_led/run.sh
```

Twenty seconds later it ends with `RESULT: PASS`, and you are done. The other
benches test other subjects; that they also compile `main.vhd` does not make
them a test of your change. Some rules of thumb:

* **Quick first, complete once.** Many benches have a quick set (`quick`,
  `--quick`, `smoke`, a single part). Iterate with it, and run the complete
  set and the mutants once, when the change is finished.
* **A pass stays valid.** If a bench passed and your later commits do not touch
  its subject, there is no need to run it again.
* **A change that you cannot bound** (a shared building block, a file that many
  subjects use, a release candidate) deserves more: see [Many suites in one
  go](#many-suites-in-one-go).
* **The firmware group is cheap.** Before a commit that touches `.asm` files,
  run all of it (about a quarter of an hour).

## The tools

| Tool | What it is used for | Known to work |
|---|---|---|
| [GHDL](https://github.com/ghdl/ghdl) | most VHDL benches | 5.1.1 |
| [nvc](https://github.com/nickg/nvc) | benches that look into signals with VHDL-2008 external names (`tb_vic_timing`, `tb_turbo`), which GHDL cannot elaborate; big designs, where it is several times faster (`tb_cpuport`, whose runner knows only nvc, `tb_hdmi_raw`, `tb_actionreplay`, `tb_joyflip`, the full-system simulation of the firmware) | 1.21 |
| [Icarus Verilog](https://github.com/steveicarus/iverilog) | the benches of the WD1772 model `fdc1772.v` in the submodule; `tb_audio_out` (MiSTer's output stage, which is Verilog) | 13.0 and a 14.0 development version |
| Python 3 | every runner, generator, model and checker; only the standard library | 3.9 and newer |
| QNICE tool chain | assembler and emulator for the firmware tests, built from `M2M/QNICE` | the version of the submodule |
| [cc65](https://cc65.github.io) | the 6502 programs of a few benches and of `tests/` | 2.19 |
| [VICE](https://vice-emu.sourceforge.io) | `petcat` builds the BASIC programs of `tests/`; `x64sc` is the reference emulator | 3.10 |
| git | many benches take a reference version of a file from the history | |

You also need `bash`, `make`, a C compiler (`cc`) and `xxd`. GTKWave shows
the waves of the older benches. ModelSim or Questa is only needed for `tb_reu`.

GHDL comes as release archives for Linux, macOS and Windows. For nvc, look at
its release page and at the package manager of your system; if neither has
1.21 or newer, build it from its sources (it needs LLVM). Icarus Verilog is
part of the [OSS CAD
Suite](https://github.com/YosysHQ/oss-cad-suite-build). The packages of a
Linux distribution are often older: try them, and if a bench fails in a
strange way, suspect the version first. Most runners look for
`/usr/local/bin/ghdl` and `/usr/local/bin/nvc`. If yours are somewhere else,
tell them:

```bash
export GHDL=$(command -v ghdl) NVC=$(command -v nvc)
```

The binaries of QNICE are not in git, so every clone builds its own. If you
built the tool chain as [the developer documentation](../developers.md)
describes, you are done; `M2M/rom/tests/README.md` shows the four commands
that build only the parts that the tests need. The `asm` wrapper of QNICE and
`make_rom.sh` copy their output into the clipboard with `pbcopy` or `xclip`,
which fails on a machine without a desktop: put two scripts of these names
that do nothing into a folder first in your `PATH`.

## What a bench looks like from the outside

Each bench has a folder in `CORE/vhdl/test/`, and most of them look like this:

```text
CORE/vhdl/test/tb_drive_led/
    README.md                   what is real, what is a model, what is checked,
                                what is not covered
    run.sh                      the runner: builds, simulates, applies mutants, judges
    tb_c1581_error_led.vhd      a bench
    tb_drive_led_wiring.vhd.in  templates: run.sh copies code out of main.vhd
    tb_drive_led_inst.vhd.in    into them before every run
```

The runners follow a few conventions:

* You start them from anywhere in the repository, with the parts that you want
  as arguments: `run.sh [detect|wiring|all] [--keep]`. The header of each
  runner lists its parts and its environment variables.
* Without an argument most runners run everything. For a few that takes a
  quarter of an hour or more (`tb_hdmi_genlock`, `tb_cpuport`,
  `tb_amiga_mouse`): give them `quick` or a part while you work.
* They build in a temporary folder and leave the repository alone. `--keep` or
  `KEEP=1` keeps the folder and prints its path, so that you can look at the
  logs and waves.
* `JOBS` sets the number of simulations that run at the same time.
* The last line is `RESULT: PASS` (exit status 0) or `RESULT: FAIL` followed by
  what failed.

The firmware tests in `M2M/rom/tests/` follow the same idea with Python
runners. They assemble in their own folder with one fixed temporary file of
the assembler, so run them one after the other, not in parallel in one clone.

## An emulator test of the firmware

The Shell is QNICE assembly, and the QNICE emulator runs it on your computer.
`summary_test.py` checks `SUBMENU_SUMMARY`, the callback of the core that
writes lines like `Volume: 80% Wide` into the main menu:

```text
m2m-rom.asm   --cut: SUBMENU_SUMMARY --+
tools.asm     --cut: M2M$RPL_S --------+--> testbed --asm--> .out --qnice -b--> printed lines
menu_test.py  --the menu as fixtures --+                                              |
                                                                                      v
summary_test.py: expect() ------------------------------------> expected lines --> compare
```

The runner cuts the real routines out of the sources on every run, so the test
always checks the code of today. It sets a menu state, calls the routine for
one menu line and prints the result, and a model in Python computes on its own
what the line should be. Each of the 218 cases also checks that the routine
keeps the registers of its caller. With the argument `mutants` the runner
breaks copies of `m2m-rom.asm` on purpose, and every one of them has to fail:

```bash
python3 M2M/rom/tests/summary_test.py           # PASS: summary_test (1 s)
python3 M2M/rom/tests/summary_test.py mutants   # 6/6 rejected
```

The emulator has no devices of M2M, no video RAM and no menu register: a test
replaces them with variables, or it uses a simulation (see below). It also has
256 register banks where the hardware has 64, so only `bankdepth_test.py`
notices a call chain that nests too deep. And it does not know where the stack
of the Shell ends: `stack_room_test.py` checks the memory layout against the
deepest chains that we know. `M2M/rom/tests/README.md` lists all firmware
tests and shows how to write a new one.

## A bench of one entity

The 1581 DOS reports an error by toggling its power LED every 100 ms. The
MEGA65 has one drive LED, and `CORE/vhdl/c1581_error_led.vhd` lets it blink
from the third toggle on, until no toggle came for 200 ms. The bench
`tb_c1581_error_led.vhd` sees the entity only through its ports. To keep the
simulation short, it scales the window to 200 clock cycles and the blink to
100. It plays steady LEDs, single edges, short pulses, slow changes and real
blinks, and checks the output in every cycle against the rule:

```text
$ CORE/vhdl/test/tb_drive_led/run.sh detect
=== blink detector (tb_c1581_error_led)
    TB: RESULT PASS
  mutant 'two_toggles' rejected: TB_ERROR: blink after the second toggle (cycle 1)
  mutant 'four_toggles' rejected: TB_ERROR: the third toggle did not start the blink
  ...
RESULT: PASS
```

That takes two seconds. Most benches of one entity work like this: a model of
the world around it, a checker that knows the rule, and a handful of broken
copies of the entity that the checker has to reject. The benches of the mice,
the paddles, the genlock or the 1581 controller are bigger, but not different.

## Benches cut out of main.vhd

Much of what matters at the Expansion Port happens in processes of `main.vhd`,
next to the CPU, the VIC-II and the PLA of the MiSTer core. `main.vhd` cannot
be simulated as a whole: it contains Verilog and SystemVerilog (the CIAs, the
drives, the REU) and parts that need the Xilinx libraries. So the benches of
the port build their unit under test from the real text. Each of them has a
generator, `gen_tb.py`, that runs before every simulation:

```text
 CORE/vhdl/main.vhd                         generated bench, e.g. tb_recirq.vhd
 +------------------------------------+     +--------------------------------------+
 | signal ... (declarations)          |---->| the signals that the pieces use,     |
 |                                    |     | ties for the ones nothing drives     |
 | fpga64_sid_iec_inst : entity ...   |---->| fpga64_sid_iec_inst      (verbatim)  |
 | cpu_data_in_proc : process (all)   |---->| cpu_data_in_proc         (verbatim)  |
 | reu_mapper_inst ...    (not cut)   |     |                                      |
 | cart_dma_ba_proc : process (...)   |---->| cart_dma_ba_proc         (verbatim)  |
 | ...                                |     | + C64 RAM, port nets, a model of the |
 +------------------------------------+     |   cartridge, monitors                |
                                            +--------------------------------------+
 fpga64_sid_iec.vhd, the whole file  ------> real CPU, VIC-II, PLA, color RAM;
   (CIAs, SID: VHDL stand-ins)               GHDL workarounds marked in the copy
```

The generator works in four steps:

1. It finds each piece by its first and its last line, for example from
   `  cart_dma_ba_proc : process (clk_main_i)` to
   `  end process cart_dma_ba_proc;`, or from the instance line to
   `); -- fpga64_sid_iec_inst`. If a line is missing, it stops with
   `anchor not found`.
2. It collects every identifier that the pieces use and follows them to their
   declarations in `main.vhd`: signals, constants, types, ports. So a new
   register inside a piece needs no change of the generator.
3. A signal that the pieces read but do not drive gets a tie: a value from the
   table `TIE` of the generator (`pause_i => '0'`, `c64_exp_port_mode_i =>
   "0000"`, ...) or a default (`'1'` for a `std_logic`, zeros for a vector).
   The generator prints the list of ties.
4. It copies `fpga64_sid_iec.vhd` with stand-ins for the Verilog parts, gives
   registers without an initial value the power-up `'0'` of the FPGA, and
   writes the top with the models around it.

Not every generator keeps the real CPU: `tb_vicdma` and `tb_cartquiet` replace
it by a stand-in that plays a fixed program on the bus. `tb_cartport` is the
small one: it cuts three pieces of `main.vhd` and a few processes of
`fpga64_sid_iec.vhd` into two benches whose signals are declared by hand in
the generator. It has no steps 2 and 3, so a new signal in one of its pieces
has to be added to these declarations.

`tb_recirq`, for example, runs the "Interrupt Register" step of the CMD REU
test program on the real CPU, against a model of the MOS 8726 at the pins of
the port, at every position of the program relative to the raster:

```bash
CORE/vhdl/test/tb_recirq/run.sh smoke     # checks the bench itself, 10 s
CORE/vhdl/test/tb_recirq/run.sh           # one iteration per cycle position, about 1 min
```

**What this means when you change `main.vhd`.** Renaming a process or changing
one of its anchor lines breaks the generators loudly, and that is easy to fix.
The quiet trap is step 3. If you add a signal between the core and the port,
and the code that drives it is not one of the pieces, the bench ties it to a
default and tests a port that does not exist. Example: `exp_port_we`, the R/W
line of the port in turbo mode. Tied to its default `'1'`, it makes the bench
see R/W low in every tick. So after a change of the port, read the list of
ties that the generators print, and add the driver of a new signal to the
pieces (or a sensible value to `TIE`). `tb_actionreplay` refuses to tie most
signals of the cartridge and reset logic at all.

The generators are in `tb_cartport`, `tb_cartquiet` (`tb_cartsel` uses it),
`tb_vicdma`, `tb_recirq`, `tb_idun`, `tb_ef3reset` and `tb_actionreplay`.
`tb_drive_reset` has one for the reset processes and `vdrives_inst`, and it
cuts them out of two versions of `main.vhd`, the working tree and a base
commit, so that both run side by side.
Other benches copy a block of a source file, mostly of `main.vhd` or
`mega65.vhd`, into a template (`*.vhd.in`), or keep a marked copy and check it
against the source before every run: `tb_turbo`, `tb_stereo_mix`,
`tb_shortcuts`, `tb_drive_led`, `tb_capslock`, `tb_hdmi_raw_menu`, `tb_ntsc`,
`tb_joyflip`, `tb_joyports`. Some runners even search for comments in the
sources (the mutants of `tb_stereo_mix` look for the trailing comment
`-- Wide Stereo` in `main.vhd`): if a runner cannot find a text after you
edited comments, that is why. [Hardware cartridges on the Expansion
Port](expansion-port.md) describes the benches of the port.

## Golden traces and reference versions

Some behavior is too rich for a list of rules. Then a bench compares with
something that is known to be right.

**The VIC-II against VICE.** `tb_vic_timing` simulates
`video_vicII_656x.vhd` alone, in PAL and NTSC, and writes one line per C64
cycle: BA, the accesses of both halves of the cycle, row and video counter,
IRQ. `compare.py` checks every line against a model of the VIC-II of VICE,
driven by VICE's own cycle tables. What VICE has no opinion about (some
internal counters, every pixel of the picture) is guarded by the SHA-256
checksums in `golden.sha256`:

```text
$ CORE/vhdl/test/tb_vic_timing/run.sh
pal_m00     PASS  VICE diffs 0 (+0 accepted)  lines [63]  RC in [14, 58] ...
...
golden: all 60 traces and pixel dumps match golden.sha256
RESULT: PASS
```

It needs nvc and takes 10 s to a minute. `run.sh diff OTHER.vhd` compares
another VIC-II file with ours, cycle by cycle and pixel by pixel; that is how a
new upstream version is judged. After an intended change,
`run.sh --update-golden` writes new checksums, but only if the VICE checks
pass. [The VIC-II](vic-ii.md) describes the scenarios.

**The core against an older version of itself.** Many benches take a file of
an older commit from git and run both versions side by side. `tb_paddles`,
`tb_joyports`, `tb_amiga_mouse`, `tb_cartquiet` and `tb_hdmi_raw_menu` compare
the outputs with those of the old version, `tb_turbo` compares the trace of the
whole core with the turbo off, clock by clock, and
`tb_hdmi_raw_clock/old_modes_diff.sh` checks that the ten standard video modes
did not change. The rule is the same everywhere: where the new feature is off,
nothing may differ. These benches need a clone with history.

**Recordings of VICE.** `tb_actionreplay` compares the 408 writes of the
Action Replay to `$DE00-$DEFF` with the ones that VICE recorded for the same
key presses, and its folder `replay/` plays bus logs of VICE into the RTL.

## A wiring check without Vivado

GHDL cannot elaborate `main.vhd` or `mega65.vhd`, but it can analyze them:
with the packages of the design in the library, `ghdl -a --std=08 -frelaxed`
checks every signal, type and port map and only complains about the
sub-entities that it does not have (`unit "X" not found`). For a correct
change that list is the same before and after. So several runners analyze the
file of a base commit and the file of today in two identical libraries and
fail on any new diagnostic: the parts `wiring` of `tb_stereo_mix`,
`tb_shortcuts`, `tb_drive_led`, `tb_capslock` and `tb_joyports`, and
`CORE/vhdl/test/regression_1581/main_diff_check.sh`. Most of them also apply a
mutant (an input left open, a wrong formal) to show that they would notice.

To try it by hand on `main.vhd`, put `M2M/QNICE/vhdl/tools.vhd`,
`M2M/vhdl/av_pipeline/video_modes_pkg.vhd`, `CORE/vhdl/globals.vhd` and the
package `vdrives_pkg` of `M2M/vhdl/vdrives.vhd` into the work library first.
`mega65.vhd` also needs `M2M/vhdl/controllers/HDMI/types_pkg.vhd` and a
stand-in for the Xilinx library `xpm` (`CORE/vhdl/test/common/stubs/`), or the
analysis stops at the entity and proves nothing.

## The complete firmware on the real QNICE

The emulator tests see one routine at a time. `M2M/rom/tests/fullsystem/`
runs the real firmware ROM on the real QNICE system: `qnice_wrapper.vhd` with
the CPU, the string ROM and `config.vhd`, the video RAM of the menu, the CSR
and the parser of the simulated cartridges. A script presses keys, a model of
the SD card serves a FAT32 image, and everything that the firmware does is
logged: the text on the serial line, every screen of the menu, the menu bits,
every block written to the card, the deepest register bank and the lowest
stack pointer.

```bash
cd M2M/rom/tests/fullsystem
python3 make_sd2.py                                    # the SD card images
python3 sim.py run smoke NEW --sim nvc                 # boot for 30 ms, 15 s
python3 sim.py run r1 NEW --sim nvc --sd card_full     # menu, shortcuts, mount: 30 min
```

`NEW` is the firmware that `CORE/m2m-rom/make_rom.sh` built last. Any other
name is a folder with another firmware, so you can run a scenario with the old
and the new version and compare the two runs with `compare.py`. With nvc a
simulated second takes several minutes, so the cycle counter of QNICE counts
32 times faster than real time: a wait of one second in the firmware passes in
31 ms. This simulation measures the stack depth of the Shell ([The
Shell](firmware.md), section "The general stack": the scenarios `lfn_*` take
the deepest chains, and `stackcheck.py` compares the lowest stack pointer of a
run with the end of the file browser heap), tests the warning
windows while a drive has unsaved data, and runs the restore of the remembered
files with the real mount code (the scenarios `rmb_*`, see [The on-screen
menu](menu.md), section "Remembered files"). Its README lists the scenarios,
the SD cards and the tools that read a run.

## The genuine 1581 ROM

There is no logic analyzer on the floppy bus of the MEGA65, neither here nor
at the testers. So we let the genuine 1581 DOS ROM (318045-02) run on a small
6502 in Python (`cpu6502.py`) inside `machine.py`, a model of the drive in
which the WD1772 behaves like `fdc1772.v` in physical mode, and watch what the
DOS does with our hardware:

```bash
mkdir -p /tmp/rom_emu && cd /tmp/rom_emu
python3 -I -B <repo>/CORE/vhdl/test/rom_emu_1581/run_proofs.py   # 1 to 2 min
```

It ends with `RESULT: ALL PROOFS PASS`. The proofs show, for example, that a
CRC error alone makes the DOS retry, while a CRC error together with "record
not found" would be a silent success with stale data, and that a LOST DATA
status derails the DOS (a bug in the ROM), so our RTL must never report it.
`run_write_proofs.py` and `run_257_proofs.py` do the same for the write path,
READY and the read-ahead. `CORE/vhdl/test/rom_emu_1581/README.md` describes
them all, and [The 1581 Book](the-1581-book.md), section "Testing", says which
benches of the internal 1581 to run for which change.

## Mutation testing

A test that cannot fail is worth nothing, and you cannot see that from the
outside: a checker with a typo in its condition, a stimulus that never reaches
the interesting case, a signal compared with itself. Mutation testing finds
these. A mutant is a copy of the code under test with one small, typical
defect: a condition one tick too late, a flag that is never cleared, an input
left open. The bench runs against every mutant and has to fail. A mutant that
passes "survives": then either the bench has a gap, or the mutant does not
change the behavior.

```text
$ python3 CORE/vhdl/test/tb_cartport/mutants.py
nosense   killed by  23 checks, first: FAIL: S7 second cycle: transceiver released ...
ticks1    killed by  21 checks, first: FAIL: S7 second cycle: transceiver released ...
...
survivors: none
```

Most runners apply their mutants by themselves (`tb_drive_led`, `tb_paddles`,
`tb_crt_eject`, most firmware tests); bigger sets have a runner of their own
next to the bench, `mutants.py` or `mutants_*.py`. A mutant is a text
substitution. When a substitution does not find its text after your change,
the runner stops and needs an update. A mutant that cannot change the behavior
(a name removed from a sensitivity list) is listed as equivalent, with the
reason. Two relatives of the mutant help as well:

* **Negative controls** run the bench against code that is known to be wrong,
  an older version with the bug or a version broken on purpose, and the bench
  has to see the fault: `tb_actionreplay negative`, `tb_recirq a24x2`,
  `tb_ef3reset negative`, the run `neg` of `tb_vicdma`.
* **Starved runs** are too short on purpose. The coverage checks of the bench
  have to notice that the interesting cases did not happen (`tb_joyports`,
  `tb_amiga_mouse`).

Run the mutants once at the end of a change, and whenever you change a bench.

## A map of the benches

All folders are in `CORE/vhdl/test/` unless the path says otherwise. The times
are wall times on a fast machine; a busy machine takes two or three times as
long. `quick`, `all` and so on are arguments of the runner.

**The C64 itself**

| Bench | What it tests | Time |
|---|---|---|
| `tb_vic_timing/run.sh` | the VIC-II cycle by cycle against VICE, golden checksums; `mutants.py` | 10 s to 1 min; mutants 25 min |
| `tb_cpuport/run.sh [quick\|all]` | the RAM under the CPU port: the two test programs of VICE on the real core | 10 to 25 min |
| `tb_turbo/run.sh` | the turbo modes on the real core, the trace with the turbo off, the Smart detector | 2 to 4 min |
| `tb_ntsc/run.sh`, `run_w1.sh`, `run_w3.sh` | raster of PAL and NTSC and the clock dividers; the clocks and `hr_core_speed`; the reset of a PAL/NTSC switch | seconds |
| `tb_capslock/run.sh` | Caps Lock turbo: keyboard chain, decoder, wiring | 15 to 30 s |
| `tb_reset_manager/run.sh [quick\|all]` | the reset button: short and long press, a short press ignored while a drive holds unsaved data, the power-on reset, the wiring of `prevent_reset` | 3 to 20 s |
| `tb_drive_reset/run.sh [quick\|all]` | which reset unmounts the disk images: the reset processes of `main.vhd` with the real `vdrives.vhd`, the long press against the PRG loader, "Unmount on reset", unsaved data; `mutants.py` | 30 s; mutants 4 min |

**Video and HDMI**

| Bench | What it tests | Time |
|---|---|---|
| `tb_ntsc/run_w2.sh` | display modes, the window of the picture, crop, the place of the menu | 1 min |
| `tb_hdmi_raw_menu/run.sh` | the decoders of the menu "HDMI Frame Sync" | 10 s |
| `tb_hdmi_raw_clock/run.sh`, `old_modes_diff.sh` | the pixel clocks and the CTS of the raw modes; the standard modes unchanged | 30 s to 2 min |
| `tb_hdmi_genlock/run.sh [quick\|all]` | the genlock against a cycle-exact model of the scaler | 1 to 5 min; all 36 min |
| `tb_hdmi_raw_wiring/run.sh` | the genlock inside `digital_pipeline.vhd` | 1 to 10 min |
| `tb_hdmi_raw/run.sh [quick\|full]` | the real `ascal.vhd`: one C64 frame per HDMI frame, no tear | 20 s to 2 min; full 40 min |
| `tb_video_filters` | prints the ROM of the three polyphase filters of the core for a comparison by eye; the command is in its header | seconds |

**The Expansion Port** ([Hardware cartridges on the Expansion
Port](expansion-port.md), section "How to test a change", has the details)

| Bench | What it tests | Time |
|---|---|---|
| `tb_cartport/run.sh` | dot clock, grace cycles, BA recharge, the hand-over at the start of a DMA; `mutants.py` | seconds; mutants 1 min |
| `tb_cartsel/run.sh [default\|full]` | a select falls one tick after its address | 30 s to 2 min |
| `tb_idun/run.sh [default\|all]` | a model of the Idun cartridge on the real CPU, VIC-II and Kernal | 30 s to 2 min; all 2 to 6 min |
| `tb_cartquiet/run.sh` | the quiet port in reset, tick by tick against a reference version | 2 to 15 min |
| `tb_ef3reset/run.sh` | the EasyFlash 3 starts a slot, with the VHDL of its CPLD; needs a clone of the EasyFlash 3 core in `EF3_SRC` | 20 to 40 s |
| `tb_vicdma/run.sh` | a model of the MOS 8726 under badlines and sprites | 2 to 4 min |
| `tb_recirq/run.sh [smoke\|default\|turbo\|...]` | the interrupt step of the CMD REU test on the real CPU | 10 s to 2 min per mode |

**Simulated cartridges, REU, RR-Net**

| Bench | What it tests | Time |
|---|---|---|
| `tb_crt_cacher/run.sh` | the bank cache against a reference model, with the real HyperRAM controller | 1 to 4 min |
| `tb_crt_eject/run.sh` | unloading a `.crt`: the real wrapper and `cartridge.vhd` | 30 s to 1 min |
| `tb_actionreplay/run.sh [quick\|all]` | the Action Replay with its ROM on the real CPU, PLA and VIC-II; needs the `.crt` in `AR_CRT` (copyrighted, not in the repository) | 6 min; all 15 min |
| `tb_actionreplay/replay/` | bus logs of a `LOAD` from a 1541, recorded with a patched VICE, played into the RTL | 3 min per log |
| `tb_crt_parser`, `tb_sw_cartridge_wrapper` | the parser alone with built-in images; the wrapper and `cartridge.vhd` with a cartridge on a 65C02 (`make sim`, see below) | seconds |
| `tb_reu` | `reu.v` with `reu_mapper.vhd`; ModelSim only (`vsim.do`), because `reu.v` is Verilog | |
| `tb_rrnet` | a 65C02 runs the real driver of the CS8900A against our model (`make sim`, see below) | seconds |
| `tb_rrnet_v2`, `tb_rrnet_probe` | the CS8900A model alone, driven like the driver; with the Ethernet side wired as in `eth_wrapper.vhd` | seconds |
| `tb_rrnet_chain` | model, FIFOs and `eth_rmii.vhd` on the real clocks, frames looped back | seconds |
| `tb_wrapper_rrnet`, `tb_wrapper_overrun` | the real `eth_wrapper.vhd` with and without the model, frames that overrun its 4 kB | seconds |
| `M2M/vhdl/controllers/ethernet/tb_eth_rmii` | the MAC in loopback with a model of the PHY ([RR-Net](rr-net.md) describes all of them) | seconds |

**Keyboard, joysticks, mice, paddles, audio**

| Bench | What it tests | Time |
|---|---|---|
| `tb_shortcuts/run.sh` | F9 to F14, Freeze, the volume decoder | 20 s to 1 min |
| `tb_joyports/run.sh [--quick]` | the joystick lines in both directions, with device models | 1 to 3 min quick |
| `tb_joyflip/run.sh` | "Flip joystick ports" with mice, joysticks and paddles, from pin to CIA | 15 s |
| `tb_amiga_mouse/run.sh` | the Amiga mouse: decoder, buttons, port switcher | minutes per part; all 15 to 40 min |
| `tb_paddles/run.sh` | the measurement of the paddle pins, Atari CX30 | 3 to 9 min |
| `tb_stereo_mix/run.sh` | Stereo Mix and volume against a model of MiSTer | 15 to 30 s |
| `tb_audio_out/run.sh` | "Audio improvements": MiSTer's output stage delivers one clean sample for every sample that HDMI and the DAC take (Icarus Verilog); `mutants.py` | 40 s; mutants 2 to 6 min |

**Drives and the internal 1581**

| Bench | What it tests | Time |
|---|---|---|
| `tb_drive_led/run.sh` | drive LED and error blink | 20 s to 2 min |
| `tb_physical_1581_codec/` | MFM decoder and encoder, CRC, quantiser; `mutants_mfm_decoder.py` | under a minute to a few minutes; mutants 70 min |
| `tb_physical_1581_controller/` | the controller against a model of the mechanism: reads, writes, READY, read-ahead (`run_tb_*.sh`) | seconds to 45 min per bench |
| `tb_physical_1581_diag/` | the diagnostic device; `diag_dump_decode.py` decodes a dump from the hardware | seconds; mutants 10 min |
| `tb_physical_1581_flux/` | decoder and controller on flux recorded from real disks (`run_flux_benches.sh`) | 20 to 25 min |
| `tb_physical_1581_inputs/`, `tb_physical_1581_writer/` | conditioning of the inputs, read and write FIFO, the writer | minutes |
| `regression_1581/` | all benches of the internal 1581 as a queue of 30 jobs, on a clone | 7.5 core hours |
| `rom_emu_1581/` | the genuine 1581 ROM against our hardware | 1 to 6 min per runner |
| `CORE/C64_MiSTerMEGA65/rtl/iec_drive/tb_fdc1772_*.sv` | the WD1772 model in physical mode and the image path (Icarus Verilog) | 30 s to 17 min |

[The 1581 Book](the-1581-book.md), section "Testing", explains these.

**Firmware**

| Tests | What they test | Time |
|---|---|---|
| `M2M/rom/tests/*_test.py` | the Shell: menu, settings, shortcuts, mounting, string ROM, register banks, ... (`README.md` there) | seconds to minutes each; all of them about a quarter of an hour |
| `M2M/rom/tests/fullsystem/` | the complete firmware on the real QNICE | 15 s to half an hour and more per scenario |
| `M2M/QNICE/test_programs/fat32_*.py` | the FAT32 library of the Monitor against card images built in Python | seconds |

**The older benches with a Makefile.** `tb_crt_parser`, the RR-Net benches and
`tb_sw_cartridge_wrapper` run with `make sim` in their folder (`tb_eth_rmii`
with `make`), and `make show` opens the waves in GTKWave. They write their
build products into the folder. `tb_rrnet` and `tb_sw_cartridge_wrapper` need a
clone of [MJoergen/65c02](https://github.com/MJoergen/65c02) next to the
repository (`../65c02`) and `ca65` and `ld65` of cc65.
`tb_sw_cartridge_wrapper` also needs
[fransschreuder/xpm_vhdl](https://github.com/fransschreuder/xpm_vhdl), a VHDL
version of the Xilinx XPM library, two folders above the repository
(`../../fransschreuder/xpm_vhdl`). Not all of them judge by themselves: the
chapter of the subject says what to look for.

## Many suites in one go

`CORE/vhdl/test/suites.py` runs suites one after the other and prints one line
for each:

```text
$ python3 CORE/vhdl/test/suites.py check bankdepth tb_hdmi_raw_menu tb_cartport
bankdepth     PASS rc=0       2s  last: BANKDEPTH TEST OK: deepest register bank level 46 ...
tb_hdmi_raw_menu PASS rc=0       9s  last: RESULT: PASS
tb_cartport   PASS rc=0       2s  last: RESULT: PASS
STEP check: ALL GREEN
```

The first argument names the folder of the logs (`c64mega65-suites/check/` in
the temporary folder of the system). The others are suites or groups: `fw`
(the tests in `M2M/rom/tests/` and `make_rom.sh`), `tb` (the benches),
`hdmi_raw`, and `all`. `fw` takes about a quarter of an hour, `all` about an
hour on a fast machine. `JOBS=6` in front gives the suites that simulate in
parallel six processes. The script puts no-op clipboard tools into the `PATH`
by itself.

Most benches run there with their default set, `tb_amiga_mouse` included
(about a quarter of an hour). `tb_hdmi_genlock`, `tb_hdmi_raw` and
`tb_joyports` run their quick set, `tb_cartsel`, `tb_idun` and `tb_recirq`
their default mode. Not in `suites.py` at all: the other sets and modes of
these benches, the mutant runners, `menu_test.py mutate`, `tb_cpuport`,
`tb_ef3reset` and `tb_actionreplay` (the last two need files from outside), the
benches with a Makefile, `tb_video_filters`, the internal 1581, the FAT32 tests
of QNICE and the full-system simulation. A new suite needs one line in the
dictionary `SUITES`; the groups `fw`, `tb` and `all` pick it up by themselves
(a name that starts with `tb_` goes to `tb`, every other one to `fw`).

## What simulation cannot tell

A bench proves that the VHDL means what you think. It does not prove that
Vivado builds what the bench simulated, and it knows nothing about the world
behind the pins. These are the gaps that we fell into:

* **A SystemVerilog scalar that is declared below the generate block that uses
  it.** Quartus binds the name to the signal of the module, so MiSTer code can
  have this without anybody noticing, and Icarus Verilog refuses it. Vivado
  creates a new implicit net inside the generate block, which nothing drives
  and which reads 0, and it only warns:
  `[Synth 8-3848] Net fdd[0].fd_any does not have driver`. This was the cause
  of an error 74 with D81 images in `fdc1772.v`. When a MiSTer `.sv` file is
  right in the simulation and wrong on the hardware, search the synthesis log
  for `does not have driver` first; the fix is to declare the scalars above the
  generate block.
* **A big generic constant.** A generic whose default value spans a whole
  memory (`2**ADDR_WIDTH*DATA_WIDTH` bits) is elaborated for every instance,
  and Vivado ran out of memory during synthesis. The log has no `ERROR` line
  then: look for `Killed`, `tcmalloc`, `std::bad_alloc` or `FAILED synth_1`.
  Use an unconstrained generic with the default `""`, like `INIT_VAL` in
  `M2M/vhdl/tdp_ram.vhd`.
* **Memories.** A RAM that the simulator is happy with may not match a
  template of Vivado and end up in flip-flops. Check the RAM tables of the
  synthesis report and compare the utilization with the last build.
* **Constraints.** A constraint that names a renamed object constrains
  nothing, and Vivado only prints a critical warning. The sign-off gates check
  the important ones ([Timing closure and the re-roll](timing-closure.md)).
* **Timing.** No bench knows how long a path is. The timing summary of the
  build does.

So read the logs of a build after a change: the `RESULT` line, the critical
warnings (compare them with the last build), `does not have driver`,
multi-driven nets, latches, and the utilization.

The world outside of the FPGA is only in the benches as models that we wrote
ourselves: the nanoseconds between the FPGA and the connector, how fast a
released line rises on a given board, cartridges whose firmware is not public,
which HDMI modes a display accepts, the mechanism of a floppy drive, an SD
card that answers slowly. A simulation tells you "simulated", never "works".
Only the hardware tells you that.

## Test programs for the hardware

The folder `tests/` holds what the testers use on a real MEGA65:

| What | For |
|---|---|
| `README.md` | the regression record: one section per version, newest on top, with what was tested; the section of the version in development lists what still needs a test on the hardware |
| `demos.md`, `carts.md` | demos and cartridge releases with their state per version |
| `C64 Emulator Test Suite V2.15/` | a few hundred programs that check details of the CPU and the CIAs and stop at the first error (about 80 minutes) |
| `sidtests/` | SID detection, filters, stereo; `D420.d64` and `D500.d64` for the settings of the second SID |
| `Disk-Write-Test.d64` | writing to a disk image |
| `platest/` | the PLA test of Daniël Mantione; needs an EasyFlash 1CR |
| `cpu-port/` | the two VICE test programs for the RAM under the CPU port (also run by `tb_cpuport`) |
| `input-devices/` | `inputmon.prg` (what the C64 reads on both control ports), `joyecho.prg`, `joylow.prg` |
| `reu/` | a test disk for a genuine Commodore REU at the Expansion Port |

Most folders have a README with the expected results; `tests/README.md`
describes how to use the others. The BASIC programs are built with `petcat`
(`PETCAT=... tests/input-devices/build.sh`), the assembler parts with cc65. The
same programs on a real C64 or in VICE's `x64sc` give the reference.
`tests/README.md` grows at the top: add a section for a new version, and leave
the sections of versions that have shipped as they are. An alpha gets no
section: what it needs tested goes into the section of the next release.

## Writing a new bench

Look at a bench of a similar subject first and copy its structure. What makes
a bench useful later:

* A folder `CORE/vhdl/test/tb_<subject>/` with a `run.sh` that builds in a
  temporary folder and ends with `RESULT: PASS` or `RESULT: FAIL ...`, and a
  `README.md`: what is real, what is a model, what is checked, what is not
  covered.
* Test the real code. Cut it out of the source at run time, or keep a marked
  copy and let the runner check it against the source before every run. A copy
  that nobody checks drifts away.
* The checker knows the rule independently of the code: a model, a formula, a
  reference version, a recording of VICE. A bench that only prints values
  catches nothing.
* Make it fail on purpose: mutants, a negative control, a coverage check.
* Keep a quick set that runs in a minute or two.
* Add the bench to `CORE/vhdl/test/suites.py`, to the map above, and to the
  section "How to test a change" of its chapter.
