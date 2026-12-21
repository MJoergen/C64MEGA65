# C64MEGA65: guide for coding agents

Read this file before your first edit. It tells you what the project is, where
things are, which rules protect the core, which tests to run and where to look
when something goes wrong. It does not explain how the core works: that is the
job of the developer documentation, `doc/developers.md` and the chapters in
`doc/developers/`. Each topic is explained in one place only, so follow the
links instead of guessing.

## 1. What this project is

C64MEGA65 is the Commodore 64 core for the MEGA65. It is a port of the MiSTer
C64 core, built with the MiSTer2MEGA65 template, and it uses QNICE as a helper
CPU for the on-screen menu and the SD card.

* **Commodore 64**: home computer of 1982. 6510 CPU at about 1 MHz, 64 kB RAM,
  VIC-II video, SID sound, two CIAs.
* **MEGA65**: a modern computer in the spirit of the Commodore 65, with a Xilinx
  Artix-7 FPGA, a real keyboard, HDMI and VGA, two SD card slots, joystick
  ports, an Expansion Port for C64 cartridges, an internal 3.5" floppy drive,
  8 MB HyperRAM and, on R4 and newer, SDRAM. Board revisions: R3 (also R3A),
  R4, R5, R6 (also R6A).
* **MiSTer**: an FPGA platform on the DE10-Nano board with hundreds of cores.
  Its C64 core goes back to FPGA64 by Peter Wendrich. Our fork of it is the
  submodule `CORE/C64_MiSTerMEGA65`.
* **M2M (MiSTer2MEGA65)**: started as a framework for porting MiSTer cores to
  the MEGA65; C64MEGA65 was its first user.
* **QNICE**: a 16-bit CPU by sy2002. Its firmware here is called the Shell
  (menu, file browser, mounting, loading of ROMs and cartridges, the config
  file). The Monitor is the small operating system of QNICE.

**M2M is a template, and `M2M/` is our code.** MJoergen and sy2002 decided that
M2M is a template and not a framework with an API to protect: every core copies
it and changes it as it needs. So everything below `M2M/`, except the submodule
`M2M/QNICE`, belongs to this repository: change `M2M/vhdl`, `M2M/rom`,
`M2M/tools` or the XDC files whenever that gives the better C64 core. There is
no upstream compatibility to keep, nothing has to be ported back, and there is
no reason to wait for an M2M release. Do not merge a newer M2M release into
`M2M/`: it would undo many of our changes. If a fix is useful for other M2M
cores, mention it in your report; the maintainers carry it over by hand. The
split between `CORE/` and `M2M/` is a useful structure, not a rule: cross it
when the cleaner solution lives on the other side. The only real upstreams are
the two submodules.

**People.** MJoergen and sy2002 (port and framework, since 2022). Testers:
paich64 (R3A and R6, demos, the internal 1581), Kugelblitz360 (R6, cartridges,
the user documentation at https://c64.mega65.org), glbyers (R3 and R6,
self-built cartridges). License: GPL v3, also for every contribution.

**Which source is right.** The code of this branch first, then the chapters in
`doc/developers/`, then everything else. The wiki of the M2M template describes
an older framework and is background at best. If a chapter and the code
disagree, the code wins, and the chapter needs a fix in the same branch.

## 2. Where is what

```text
AGENTS.md, CLAUDE.md          this guide (CLAUDE.md only includes it)
README.md, FAQ.md, VERSIONS.md, ROADMAP.md, CONTRIBUTING.md
make_release.py               packages a release (CORE/release.toml)
CORE/                         the C64 core
  CORE-R3.xpr .. CORE-R6.xpr  Vivado projects, one per board
  CORE.xdc                    timing constraints of the core
  build_all.sh, build_bitstream.tcl, reroll_bitstream.tcl, signoff_gates.tcl
  vhdl/                       our VHDL: mega65.vhd, main.vhd, clk.vhd, config.vhd,
                              globals.vhd, keyboard.vhd, cartridge and REU files
  vhdl/physical_1581/         the internal floppy drive as a 1581
  vhdl/test/                  test benches (one folder each) and suites.py
  m2m-rom/                    firmware of the core: callbacks of the Shell, make_rom.sh
  C64_MiSTerMEGA65/           submodule: our fork of the MiSTer C64 core (rtl/)
M2M/                          our copy of the MiSTer2MEGA65 template
  vhdl/                       framework, board tops, video and audio pipeline,
                              memory, controllers, QNICE wrapper, joystick ports
  rom/                        the Shell (QNICE assembler)
  rom/tests/                  firmware tests; fullsystem/: the whole QNICE system
  tools/                      config file, string ROM, helpers
  MEGA65-R3.xdc .. MEGA65-R6.xdc, common.xdc   pins and timing of the boards
  QNICE/                      submodule: QNICE-FPGA (CPU, assembler, emulator, Monitor)
doc/developers.md             developer documentation: build, .cor, release, debug console
doc/developers/               the chapters (table below)
doc/*.md                      pages for users, and inofficial.md (alpha and beta builds)
tests/                        programs for hardware tests; README.md: test log per version
local/                        git-ignored: your working records (section 4)
```

Read the chapter before you touch its files. All chapters are in
`doc/developers/`.

| Topic | Chapter | Main files |
|---|---|---|
| Layers, clock domains, QNICE devices, HyperRAM map, the four boards, our M2M changes, submodules | [architecture.md](doc/developers/architecture.md) | `mega65.vhd`, `main.vhd`, `M2M/vhdl/framework.vhd`, `M2M/vhdl/top_mega65-r*.vhd`, `globals.vhd` |
| What differs from the MiSTer core, taking over upstream changes | [mister-core.md](doc/developers/mister-core.md) | `CORE/C64_MiSTerMEGA65/rtl/` |
| Core clocks, PAL and NTSC, resets, CBM80, `prevent_reset` | [clocks-and-resets.md](doc/developers/clocks-and-resets.md) | `clk.vhd`, `hr_core_speed` in `mega65.vhd`, `hard_reset_proc` and `mode_change_reset_proc` in `main.vhd` |
| VIC-II timing, BA, sprites, NTSC | [vic-ii.md](doc/developers/vic-ii.md) | `video_vicII_656x.vhd`, clock enables in `fpga64_sid_iec.vhd` |
| PLA, memory map, RAM under the CPU port | [pla.md](doc/developers/pla.md) | `fpga64_buslogic.vhd`, `fpga64_sid_iec.vhd` |
| Turbo modes | [turbo.md](doc/developers/turbo.md) | `fpga64_sid_iec.vhd` (`cpu_cyc`), `turbo_smart_iec_detector_proc` in `main.vhd` |
| Video to HDMI and VGA, display modes, filters, menu overlay | [video.md](doc/developers/video.md) | `M2M/vhdl/av_pipeline/`, `video_modes_pkg.vhd` |
| HDMI frame rates: Off, Flicker-free, Raw, genlock | [hdmi-frame-sync.md](doc/developers/hdmi-frame-sync.md) | `hdmi_flicker_free.vhd`, `hdmi_genlock.vhd`, `video_out_clock.vhd` |
| Audio, stereo mix, volume | [audio.md](doc/developers/audio.md) | `audio_*_proc` in `main.vhd`, decoders in `mega65.vhd` |
| Hardware cartridges, DMA, genuine REUs, EF3 reset | [expansion-port.md](doc/developers/expansion-port.md) | `cart_*_proc` and `handle_hardware_expansion_proc` in `main.vhd`, `cartridge_heuristics.vhd` |
| Simulated cartridges (`.crt`), loading a `.prg` | [simulated-cartridges.md](doc/developers/simulated-cartridges.md) | `sw_cartridge_wrapper.vhd`, `crt_*.vhd`, `cartridge.vhd`, `prg_loader.vhd` |
| Simulated REU | [simulated-reu.md](doc/developers/simulated-reu.md) | `reu.v`, `reu_mapper.vhd` |
| RR-Net | [rr-net.md](doc/developers/rr-net.md) | `rrnet.vhd`, `M2M/vhdl/controllers/ethernet/` |
| Disk drives, mounting, write-back, IEC port, drive LED | [drives.md](doc/developers/drives.md) | `M2M/vhdl/vdrives.vhd`, `M2M/rom/vdrives.asm`, `rtl/iec_drive/` |
| The internal 1581 | [the-1581-book.md](doc/developers/the-1581-book.md), [1581-diagnostics.md](doc/developers/1581-diagnostics.md) | `CORE/vhdl/physical_1581/`, `phys_mode` parts of `fdc1772.v` |
| Keyboard, joysticks, paddles, mice | [keyboard-and-joysticks.md](doc/developers/keyboard-and-joysticks.md) | `keyboard.vhd`, `m2m_keyb.vhd`, `debouncer.vhd`, `amiga_mouse.vhd`, `mouse_input.vhdl` |
| The Shell: QNICE, build, string ROM, budgets, file browser | [firmware.md](doc/developers/firmware.md) | `M2M/rom/`, `CORE/m2m-rom/` |
| Menu, config file, invisible settings, warning windows, shortcuts | [menu.md](doc/developers/menu.md) | `config.vhd`, `C_MENU_*` in `mega65.vhd`, `options.asm`, `warnings.asm`, `warnings_c64.asm` |
| Timing closure, re-roll, sign-off gates | [timing-closure.md](doc/developers/timing-closure.md) | `CORE.xdc`, `signoff_gates.tcl`, `build_all.sh` |
| Benches, emulator tests, full-system simulation, mutants | [testing.md](doc/developers/testing.md) | `CORE/vhdl/test/`, `M2M/rom/tests/` |
| Ideas that are not built, known limits | [ideas.md](doc/developers/ideas.md) | |
| Build from source, `.cor` file, config file, release, debug console | [doc/developers.md](doc/developers.md) | `make_release.py`, `M2M/tools/make_config.sh` |

## 3. Rules

Each of these has cost days, broken a cartridge or lost data. None of them is
obvious from the code.

1. **Resets in `main.vhd`.** Never use `reset_soft_i` or `reset_hard_i`
   directly; use `reset_core_n`, which knows about unsaved disk data. The
   exceptions are `hard_reset_proc`, `handle_cartridge_triggered_resets_proc`
   and the GEOS clock. `drive_hard_reset_i` is read by `drive_hard_reset_proc`
   only. `hard_reset_n` has its three users and no more
   (`drive_hard_reset_proc` is part of the third, the drives). A new source of
   `reset_soft_i` or `reset_hard_i` holds it for at least 32 ticks. A new reset
   that must not get lost while a drive saves waits for `prevent_reset = '0'`
   itself. Chapter: clocks-and-resets.md, "Rules for changes".
2. **The /RESET pin of the Expansion Port** is driven from `reset_core_int_n`,
   never from `reset_core_n`: on R5 and R6 the core would hold itself in reset
   for ever. Chapter: expansion-port.md, "Reset in both directions".
3. **QNICE works on the falling edge** of its clock. Every memory or device that
   QNICE accesses without a wait state uses the falling edge on its QNICE port
   (`FALLING_B => true`). Chapter: architecture.md, "Rules you have to know".
4. **Clock domain crossings.** `CORE.xdc` makes all paths between the QNICE clock
   and the core clock false paths, so a crossing that does not use one of the
   four known ways passes every timing report and fails on the hardware now and
   then. Decoders of a radio group of the menu see moments with no bit or two
   bits set, because the Shell writes the bits one at a time: decode so that
   this does no harm. Chapter: architecture.md, "Clock domains".
5. **Time is counted with `clk_main_speed_i`**, never with a flicker-free speed,
   so that the C64, its drives and the TOD clock keep the ratio of a real
   machine. Chapter: clocks-and-resets.md, "Counters that need the clock
   speed".
6. **`cart_en_o` is always `'1'`.** With the cartridge port disabled, joystick
   port B of R5 and R6 does not work. And /GAME, /EXROM, /NMI and /IRQ are
   inputs on all boards. Chapter: expansion-port.md, "Between the FPGA and the
   slot".
7. **/ROML, /ROMH, /IO1 and /IO2 fall one tick after the address**
   (`cart_pin_*_n_q` in `cart_output_pipeline_proc`). Never move a select back
   onto the edge of its address (the Idun fails), and never delay the selects
   any further (the Kung Fu Flash has no margin left). Chapter:
   expansion-port.md, "Address before select".
8. **The port is quiet in reset**: address `$0000`, selects and R/W high, data
   bus released. Do not hold the last address instead (a 1541 Ultimate with
   Kernal replacement would answer). Chapter: expansion-port.md, "Quiet port in
   reset".
9. **`video_vicII_656x.vhd` stays identical to Videodr0me's file** (his "Fix 1").
   Report findings to him instead of changing it. Chapter: vic-ii.md, "Fix 1 of
   Videodr0me".
10. **The submodule `CORE/C64_MiSTerMEGA65`.** Change the MiSTer files only where
    the MEGA65 needs it, and keep their style. Its branches `master`,
    `C64MEGA65` and `develop` are never deleted, even when fully merged. Commit
    and push inside the submodule first, then commit the new pointer here.
    Chapter: mister-core.md, "Taking over changes from upstream".
11. **A menu line is a bit.** The bit of an item is its line index in
    `OPTM_ITEMS`. A new line moves every `C_MENU_*` constant behind it in
    `mega65.vhd` and every name that `make_rom.sh` exports to the firmware.
    `M2M/rom/tests/menu_test.py` holds the model of the menu: change it first,
    let it compute the constants, then run `menu_test.py verify` and `run`.
    Chapter: menu.md, "How to add a menu item".
12. **HDMI mode and machine standard go together.** The video pipeline learns
    PAL or NTSC only from the HDMI mode (`*_5994` and `*_5994_RAW` if and only
    if NTSC). Chapter: architecture.md, "Rules you have to know".
13. **Constraints name instances.** `CORE.xdc` names registers and instances
    (`hr_core_speed`, `i_clk_c64_ntsc_ff`, instances in the drives). A renamed
    instance makes the constraint match nothing, and Vivado only warns.
    `signoff_gates.tcl` checks the important ones after a command line build
    (`SIGNOFF-FAILED`); update it together with `CORE.xdc`. Chapter:
    timing-closure.md, "The sign-off gates".
14. **The four `.xpr` files stay in sync.** A new source file goes into all four
    in the same commit, and all four keep the strategy
    `Performance_ExplorePostRoutePhysOpt`, which the re-roll needs. Chapter:
    architecture.md, "The four boards".
15. **Do not touch the IDELAY tap of the HyperRAM** (`IDELAY_VALUE` in
    `hyperram_rx.vhd`). The value works on every MEGA65 that we know of; another
    one needs a field test. A build that misses hold on `hr_d_io` is a case for
    the re-roll. Chapter: timing-closure.md, "Why we do not touch the delay".
16. **SystemVerilog of the drives in Vivado.** A scalar that a generate block
    uses and that is declared below it becomes an undriven net (reads 0), with
    only a warning: declare it above, and grep the synthesis log for `does not
    have driver`. The unpacked arrays of `iec_drive.sv` bind in reverse order to
    a VHDL `downto` array. Chapter: drives.md, "Things that break easily".
17. **Generated files of `make_rom.sh`** (`osm_const.asm`, `globals.asm`,
    `shell_fhandles.asm`, `shell_fh_ptrs.asm`, `video_filters.rom`, the `.rom`,
    `.out` and `.lis` files) are git-ignored. Do not edit them; change the VHDL
    that they come from. When a change must not touch the firmware (only
    comments of `.asm` files changed, for example), prove it: build with
    `make_rom.sh` before and after and compare `m2m-rom.rom` and
    `m2m-strings.rom` with `cmp`. Chapter: firmware.md, "How the firmware is
    built".
18. **The Shell ROM contains the Monitor libraries** (FAT32, SD card, I/O). A
    change in `M2M/QNICE/monitor/` or `M2M/rom/monitor/` changes the bitstream
    and the ROM budget. Changes inside the submodule `M2M/QNICE` are pushed there
    first. Chapter: firmware.md, "SD card and FAT32".
19. **String ROM.** A string that is only printed goes between `;STRROM_BEGIN`
    and `;STRROM_END`, and its label is a handle, not a pointer. A string that
    code reads with `@Rx`, compares or copies stays outside. A handle that
    reaches code that needs a pointer assembles fine and prints garbage.
    Chapter: firmware.md, "The string ROM".
20. **Firmware budgets.** Shell ROM 28,672 words and string ROM 16,384
    characters (`make_rom.sh` stops when one is full); 64 register banks,
    checked only by `bankdepth_test.py`, which fails when fewer than 8 are left;
    the menu heap (`menu_test.py verify` prints the headroom; do not raise
    `MENU_HEAP_SIZE` unless it fails, every word comes from the file browser);
    the general stack and the stack of the file browser, which nothing checks
    while the Shell runs: `stack_room_test.py` fails when the layout does not
    leave them their words or fewer than 64 are left above the deepest chains
    that we know (a file or folder name of 255 characters). Chapter:
    firmware.md, "Memory: what can run full".
21. **`HANDLE_IO` must keep running.** Shell code that loops for a long time
    without calling it starves the virtual drives. Two exceptions, both in
    `HANDLE_MOUNTING`: no call of it between the wait and the reset of a `.prg`
    or `.crt` load (`LOAD_IMAGE`, `PREP_LOAD_IMAGE`, `HANDLE_CRTROM_M`), or a
    drive gets unsaved data again and the reset is dropped or loses it. And
    none between the copy of a disk image and `VD_STROBE_IM`, or the drive works
    on the wrong image. Chapter: drives.md, "Things that break easily".
22. **Benches cut code out of the sources.** The benches of the Expansion Port
    build their unit from named processes of `main.vhd` and
    `fpga64_sid_iec.vhd` and tie everything else to a default. A new signal
    between the core and the port goes into the lists of their generators, or
    they test a port that does not exist. The generators find a piece by its
    first and last line, so renaming a process or an end line like
    `); -- cartridge_inst` breaks them. `tb_drive_reset` cuts the reset
    processes, `iec_drv_reset_gen` and `vdrives_inst` in the same way.
    `tb_turbo` and `tb_ntsc` keep copies of blocks of `main.vhd` and fail when
    the code differs. Chapter: testing.md, "Benches cut out of main.vhd".
23. **Some comments are code.** Leave these as they are: tool directives
    (`synthesis translate_off`, attributes, `pragma`), the `;STRROM_*` markers,
    the "DO NOT TOUCH" banners, markers like `-- [turbo_smart_iec_detector begin]`
    and the end comments of instances, comment lines that a firmware test uses
    to cut a routine out of an `.asm` file, and everything inside a heredoc.
24. **Things that look wrong and are right.** Do not "fix" them: the EF3 Kernal
    mode `$02` is not supported (the EF3 would drive A14 against the C64); no
    debouncer on a joystick socket in C64 mode (a real C64 has none);
    `clk_main_speed_i` keeps the original clock in flicker-free mode; the VIC-II
    variant is hard-coded to old HMOS; soft resets are ignored while a drive
    saves; the power-on pattern of the C64 RAM (`CORE/ram_init.hex`). When a
    chapter calls something intended, ask before you change it.

## 4. Conventions

**Code**

* VHDL for our code. Verilog and SystemVerilog only where upstream is Verilog
  (`reu.v`, `mos6526.v`, the drives); do not rewrite upstream files without a
  reason.
* Match the style of the file you edit: indentation, alignment, comment width
  (most VHDL files up to 110 columns, assembler up to 78). Do not re-indent or
  re-align code that you do not change.
* Names: `lower_snake_case`; suffixes `_i` input, `_o` output, `_io`
  bidirectional, `_n` active low, `_oe` output enable. Processes usually end in
  `_proc`, constants start with `C_`, generics with `G_`.
* American English everywhere: color, behavior, synchronize.
* QNICE assembler: no apostrophe and no unpaired double quote in a comment,
  because the `asm` wrapper runs the C preprocessor over the source ("the stack
  of the caller", not "the caller's stack"). The assembler resolves labels in
  several passes, so the order of `#include` lines does not matter. R8 to R12
  are the interface of a routine, everything else stays unchanged. More in
  firmware.md, "Rules for QNICE code".
* Every file of our own has an author line in its header, for example
  `done by MJoergen and sy2002 in 2022 - 2026 and licensed under GPL v3`. When
  you change a file, its year range ends with the current year. Copyright lines
  of other people are never changed.

**Comments and documentation: plain and human**

The maintainers want comments and documentation that sound like a colleague at
the whiteboard, not like a language model. Short sentences, simple English
(many readers are no native speakers), "we" for the project, and the reason
behind the code rather than a description of it.

* A comment says what the code cannot say: the reason, the hardware fact, the
  trap for the next person, the meaning of bits. Above a process or routine 1 to
  6 lines, inside code 1 to 3, a file header 5 to 15. If it needs more, explain
  it in the chapter and link to it: `-- Details:
  doc/developers/expansion-port.md, section "Address before
  select"`. In the submodule: `-- Details: C64MEGA65 repo,
  doc/developers/turbo.md, section "..."`. The section has to exist. A GitHub
  issue number is a good short reference: `(GitHub issue #259)`.
* No history in comments or chapters: no "before the fix", "used to", "turned
  out", "found by", "verified by", "measured on", alpha version numbers, test
  counts or review results. Describe how it is today; git has the history. A
  design decision with its reason is welcome ("We do not use X, because Y").
* Do not write em or en dashes (ASCII only in source files), "not X but Y",
  rhetorical questions, groups of three for the rhythm, a closing sentence that
  repeats the paragraph, chains of clauses with semicolons, or bullets that all
  start with a bold phrase. Do not use: crucial, robust, seamless, leverage,
  comprehensive, delve, elegant, powerful, holistic, "it is worth noting",
  "importantly", "the key insight", "at its core", "in essence", "under the
  hood", "out of the box", "by construction", "load-bearing", "source of
  truth". Use "exactly", "simply", "deliberately" and "actually" only if the
  sentence is wrong without them.
* The comments of the maintainers up to the release V5.1 (2024) are the model;
  keep them while they are true. Look at them with
  `git show V5.1:CORE/vhdl/main.vhd` (or any other file). Comments of upstream
  authors are never touched.
* Before you hand in, read every comment and paragraph that you wrote once more
  and ask: would a tired developer say this to a colleague? Delete what only
  repeats the code, tells history or sells something.

A good comment (`main.vhd`, above `crt_ar_ram`):

```vhdl
  -- Action Replay (cartridge type 1): The cartridge decodes its 8 kB of RAM (cartridge_ram in
  -- sw_cartridge_wrapper.vhd) by itself and does not ask the PLA. As soon as the RAM is switched on via
  -- $DE00, it is visible at $8000-$9FFF and the last page of it additionally at $DF00-$DFFF. And it takes
  -- every write to these areas, no matter which mode the cartridge is in, so we cannot use core_roml as the
  -- condition. The fastloader of the cartridge depends on all of this (GitHub issue #69).
  -- Details: doc/developers/simulated-cartridges.md, section "Action Replay"
```

A bad comment: 100 lines above a process like `cart_dotclk_shape_proc` that
tell how the problem was found ("turned out to depend on", "which is why they
worked before", "used to"), describe every signal of the code once more, list
the benches that proved it and repeat what the chapter says. Ten lines and a
link do the job.

**Documentation**

* Whoever changes how something works updates the chapter in the same branch.
  A chapter describes the core of today: no history, no test logs, no version
  numbers. Check every fact against the code. No line numbers of source files:
  name the process or routine instead.
* The maintainers read Markdown in Marked 2 with MathJax: put addresses in code
  spans or escape the dollar sign (`\$D020`), never write two equal signs next
  to each other outside of code, and put placeholders in angle brackets into
  code spans. A code fence gets a language only if all of its content is that
  language.
* `doc/developers.md`, section "Keep the documentation alive", has the same
  rules for human contributors.

**Where files go**

* Working records (`STATUS.md`, specifications, logs, notes, one-off scripts)
  go into the git-ignored folder `local/` at the top of the repository, for
  example `local/<topic>/STATUS.md`. Never into `doc/`. What a developer needs
  later goes into a chapter, in the voice described above.
* A script that a bench or test needs lives in the folder of that bench
  (`CORE/vhdl/test/tb_<name>/`, `M2M/rom/tests/`). Programs for hardware tests
  go into `tests/`.

**Branches, versions, changelogs**

* Pull requests target `develop`. `master` is the latest release. Feature work
  goes on a branch of its own (for example `dev-<topic>`), which may be broken.
* Alpha and beta builds are named `WIP-V6-A<n>` and `WIP-V6-B<n>` in
  `CORE_VERSION` (`config.vhd`); each gets a row in `doc/inofficial.md`
  (`make_release.py` refuses without it).
* `VERSIONS.md` and `doc/inofficial.md` are terse change lists: one to four
  lines per entry in `VERSIONS.md`, one phrase with the issue number per change
  in `doc/inofficial.md`. How-to and background go into `FAQ.md`, a chapter or
  the user documentation.
* `tests/README.md` is an append-only log, one section per version, newest on
  top (header `Version X - <date>` underlined with `-----`). A section records
  what was tested for that version, in the words of that time. Never edit an
  older section, even when a menu item was renamed since: that would falsify
  the record. For the version in development, add a section
  `Version X.Y - TBD` at the top with `@TODO` bullets; when it ships, `TBD`
  becomes the date. `M2M/video_filters/README.md` follows the same rule.
* The section of the next release (now `Version 6 - TBD`) is the test list
  for that release, in the short style of Version 5.2. A change that users
  can notice gets one or two lines there (what to do, what to see), in the
  same branch as the change, instead of a test plan of its own. An alpha or a
  beta has no section in `tests/README.md`: `doc/inofficial.md` says what it
  changed.

## 5. Build and tools

**QNICE binaries.** `qasm`, `qasm2rom`, the emulator and `monitor.out` are not
in git, so every clone builds its own (seconds; the Monitor before the
emulator). After copying a clone to another machine, check
`file M2M/QNICE/assembler/qasm`.

```bash
cd M2M/QNICE
cc assembler/qasm.c -o assembler/qasm
cc assembler/qasm2rom.c -o assembler/qasm2rom -std=c99
( cd monitor && ./compile_and_distribute.sh )
( cd emulator && bash make.bash )
```

`M2M/QNICE/tools/make-toolchain.sh` builds all of this, plus a C compiler that
the core does not need.

**Firmware.** `cd CORE/m2m-rom && ./make_rom.sh` builds `m2m-rom.rom` (read by
`qnice.vhd` at synthesis) and `m2m-strings.rom` (read by `qnice_wrapper.vhd`).
Vivado runs it at every synthesis (`synth_pre.tcl`), but run it after every
change of an `.asm` file or of a VHDL constant that it exports. Its last lines
are the budget: `String ROM: N/16384 characters in M strings.` and
`Shell ROM: N/28672 words.` The `asm` wrapper and `make_rom.sh` copy their
output to the clipboard (`pbcopy`, `xclip`); without a desktop, put no-op
scripts of these names first in `PATH` (`suites.py` does this by itself).

**The QNICE emulator** runs firmware code headless:

```bash
( cd M2M/rom/tests && ../../QNICE/assembler/asm llist_test.asm )
M2M/QNICE/emulator/qnice -b 0x8000 \
    M2M/QNICE/monitor/monitor.out M2M/rom/tests/llist_test.out < /dev/null
```

* `-b` loads the files, sets the stack pointer like the Monitor, starts at the
  hex address and runs until `HALT`, an error or the end of stdin (exit codes
  0, 1, 130). Code with `SYSCALL` needs `monitor.out`. `-a` with a file name
  attaches an SD card image.
* A program that runs away never ends: call the emulator with a timeout (macOS
  has no `timeout`; use `subprocess.run(..., timeout=...)` in Python).
* The emulator has 256 register banks, the hardware 64, and it has none of the
  M2M devices. It cannot see a bank overflow.
* In the interactive `Q>` shell, `RUN` does not set the stack pointer
  (`SET R13 0xFEEB` first), and numbers without `0x` are decimal.
* The tests in `M2M/rom/tests/` assemble in that folder through one fixed
  temporary file: never run two of them at the same time in one clone. Without
  GHDL the simulating ones print `SKIP` and still exit with 0, so read the
  output. Write new testbeds as `M2M/rom/tests/README.md`, "Writing a new
  test", describes: the module under test, fixed data, the output checked by a
  Python model, mutants.

**Simulators.** The VHDL benches use GHDL 5.1 (`GHDL`, default
`/usr/local/bin/ghdl`) and nvc 1.21 (`NVC`) where speed matters:
`tb_vic_timing`, `tb_turbo`, `tb_cpuport` and `tb_drive_reset` need nvc,
`tb_hdmi_raw`, `tb_actionreplay` and the full-system simulation of the Shell use
it when it is there. The WD1772 benches in `rtl/iec_drive/` and `tb_audio_out`
run with Icarus Verilog. Some benches need more: `tb_rrnet` and
`tb_sw_cartridge_wrapper` the clone of `MJoergen/65c02` next to the repository
and cc65 (the second also the xpm library of `fransschreuder/xpm_vhdl`);
`tb_actionreplay` the cartridge image (`AR_CRT`); `tb_ef3reset` the EasyFlash 3
sources (`EF3_SRC`). Many benches take a base commit or a reference text from
git (`tb_cartquiet`, `tb_idun`, `tb_turbo`, `tb_paddles`, `tb_joyports`,
`tb_amiga_mouse`, `tb_hdmi_raw_menu`, `tb_hdmi_raw_clock`, `tb_reset_manager`,
`tb_drive_reset`, `load_wait_test.py`, `config_file_test.py`, the `wiring`
parts) and need a clone with history.

**What needs Vivado or hardware.** GHDL is VHDL only and cannot elaborate the
mixed-language design. `ghdl -a --std=08 -frelaxed` of one file checks its
signals, and `CORE/vhdl/test/regression_1581/main_diff_check.sh` does that for
`main.vhd` against a base commit. A clean GHDL run proves nothing about
synthesis: a generic constant that spans a whole memory can make Vivado run
out of memory (grep the log for `Killed` or `bad_alloc`, not only for
`ERROR`). Timing, the MMCMs and the pins need a Vivado build (`CORE/build_all.sh`,
see `doc/developers.md`); the behavior with real displays, cartridges and drives
needs the hardware and its testers. In a report, say "simulated", "not
synthesized" or "not tested on hardware" when that is the case.

## 6. Which tests to run

The repository has dozens of suites, and all of them together take hours. Pick
them by the scope of the change (second table) and by cost (first table). Run
more when you cannot bound the reach of a change or for a release candidate,
and say in your report what you ran, what you skipped and why. How the benches,
the emulator tests and the full-system simulation work is explained in
[testing.md](doc/developers/testing.md).

`python3 CORE/vhdl/test/suites.py <step> <suite> ...` runs suites one after the
other with one line per suite (`fw`, `tb`, `hdmi_raw` and `all` are groups;
`fw` takes about a quarter of an hour). Benches print `RESULT: PASS` or
`RESULT: FAIL ...` at the end. Some runners start their complete set without
an argument: give `tb_hdmi_genlock` and `tb_cpuport` the argument `quick`, and
`tb_amiga_mouse` a part, while you work.

**Cost tiers** (wall times on a fast machine; a laptop needs two to three times
as long):

| Tier | Time | Suites | Rule |
|---|---|---|---|
| 1 | up to 2 min | `make_rom.sh`, `bankdepth_test.py`, every test in `M2M/rom/tests/` except the three in tier 2; `M2M/QNICE/test_programs/fat32_*.py`; `tb_capslock`, `tb_reset_manager`, `tb_drive_reset`, `tb_stereo_mix`, `tb_audio_out`, `tb_shortcuts`, `tb_drive_led`, `tb_crt_eject`, `tb_crt_cacher`, `tb_hdmi_raw_menu`, `tb_hdmi_raw_clock` with `old_modes_diff.sh` and `mmcm_tables.py check`, `tb_hdmi_raw_wiring`, `tb_hdmi_genlock quick`, `tb_hdmi_raw quick`, `tb_ntsc` (`run.sh`, `run_w1.sh`, `run_w2.sh`, `run_w3.sh`), `tb_vic_timing`, `tb_cartport`, `tb_cartsel`, `tb_idun` (`default`), `tb_cartquiet`, `tb_recirq` (`default`), `tb_ef3reset`, `tb_joyflip`, `tb_joyports --quick --no-mutants`, the `make sim` benches (`tb_crt_parser`, `tb_rrnet*`, `tb_wrapper_*`); 1581: `tb_physical_1581_mfm_decoder`, the CRC and encoder benches, `tb_physical_1581_diag`, `tb_fdc1772_physical.sv +only26` | run freely when the scope matches |
| 2 | 2 to 20 min | `remember_test.py` (5 min), `browser_scroll_test.py` (6 min), `menu_test.py mutate` (18 min); `tb_turbo` (3 min), `tb_paddles` (3 min), `tb_vicdma` (2 min, again with `EXTRA=-gNTSC=1`), the other modes of `tb_recirq` (`controls`, `release`, `turbo`, `variants`, `a24x2`), `tb_idun all`, `tb_joyports --quick` and complete, `tb_amiga_mouse all` (13 min), `tb_cpuport quick` (10 min) and `all`, `tb_actionreplay` (`quick` 6 min, `all` 15 min, `negative`) and its `replay/` (3 min per log), the mutant runners `tb_cartport/mutants.py`, `tb_cartquiet/mutants.py`, `tb_cartsel/mutants.py` (1, 6 and 15 min), `tb_drive_reset/mutants.py` (4 min), `tb_audio_out/mutants.py` (2 to 6 min); 1581: single jobs of `regression_1581`, the quantiser, inputs and writer benches, `tb_physical_1581_diag/mutants.py` (10 min), `run_tb_rdahead_ctl.sh` (13 min), `tb_fdc1772_physical.sv +only25` (11 min), `tb_fdc1772_image_golden.sv`, the genuine-ROM proofs `run_proofs.py`, `run_write_proofs.py`, `run_257_proofs.py` in `rom_emu_1581/` | only when the change is in the scope of the suite |
| 3 | more than 20 min | `tb_vic_timing/mutants.py` (25 min), `tb_hdmi_genlock all` (40 min), `tb_hdmi_raw full` (40 min), `tb_hdmi_raw_wiring mutants`, the full-system simulation in `M2M/rom/tests/fullsystem/` (a simulated second takes about seven minutes); 1581: the whole regression `regression_1581` (about 7.5 core hours), `run_tb_media_contract.sh` (40 min), `run_tb_write.sh` and the long controller benches (10 to 45 min each), `run_flux_benches.sh` (20 to 25 min), `tb_physical_1581_codec/mutants_mfm_decoder.py` (70 min), `mutants_fdc1772.py` (47 min), `tb_fdc1772_physical.sv` complete (17 min, with `+long` more than an hour), `rom_emu_1581/ready_matrix/run_matrix.sh` (1.2 core hours) | once, at the end of a change to the subject of the suite; iterate with the quick set or single jobs; tell the user before you start one |

Where they are: the benches in `CORE/vhdl/test/<name>/` (`run.sh`, or
`make sim` in the folder), the firmware tests in `M2M/rom/tests/` (`python3`),
the 1581 benches in `CORE/vhdl/test/tb_physical_1581_*/`, the regression in
`CORE/vhdl/test/regression_1581/` (its `README.md`), the WD1772 benches and
`mutants_fdc1772.py` in `CORE/C64_MiSTerMEGA65/rtl/iec_drive/`.

**Scope:**

| You changed | Run |
|---|---|
| any `.asm` of the Shell, of the core or of the Monitor | `make_rom.sh`, `bankdepth_test.py`, `strrom_test.py`, plus the tests of the area (firmware.md, "How to test a change"). The whole firmware group (`suites.py <step> fw`) is cheap enough before a commit |
| menu definition (`OPTM_*` in `config.vhd`, `C_MENU_*` in `mega65.vhd`) | `menu_test.py verify` and `run`, `tb_hdmi_raw_menu`, `help_test.py`, `stack_room_test.py`; `warnings_test.py` if a warning window looks at the setting |
| remembered files (`remember.asm`, `remember_c64.asm`, the records in `options.asm`, `RMB$CD_PATH` in `selectfile.asm`, the hooks in `HANDLE_MOUNTING` and `VD_NEXT_DISK`) | `remember_test.py`, `remember_path_test.py`, `config_file_test.py`, `mount_reject_test.py`, `crt_unload_test.py`, `bankdepth_test.py`; `menu_test.py verify` for `RMB_FILES` and `RMB_PATH_SIZE`; the scenarios `rmb_*` of the full-system simulation once at the end |
| help pages (`HELP_*` in `config.vhd`, `_WHS_TITLE` in `whs.asm`) | `help_test.py` |
| `strrom.asm`, `asm_strrom.sh`, the string ROM in `qnice_wrapper.vhd`, `IO$PUTS`, `LOG_STR`, `SCR$PRINTSTR` | `strrom_tool_test.py`, `strrom_sim_test.py`; for `SCR$PRINTSTR` also `help_test.py` |
| FAT32 or SD card library of the Monitor, `M2M/QNICE/emulator/sd.c` | `M2M/QNICE/test_programs/fat32_chain.py`, `fat32_lba.py`, `fat32_multiwrite.py`, and the firmware group |
| simulated cartridges (`crt_*.vhd`, `sw_cartridge_*.vhd`, `cartridge.vhd`) | `tb_crt_cacher`, `tb_crt_eject`, `tb_crt_parser`; for the Action Replay and for `cpu_data_in_proc`, `crt_we_o`, `crt_ar_ram` in `main.vhd`: `tb_actionreplay`, and the benches of the Expansion Port, which splice `cpu_data_in_proc` |
| hardware cartridge port (`cart_*_proc`, `handle_hardware_expansion_proc`, `exp_port_we` in `main.vhd`; `dma_grace`, `cpu_deferred` in `fpga64_sid_iec.vhd`) | `tb_cartport`, `tb_cartsel`, `tb_idun`; `tb_cartquiet`, `tb_ef3reset` for anything in reset; `tb_vicdma`, `tb_recirq` for DMA; `tb_turbo`, `tb_recirq turbo` and `tb_vicdma` with `EXTRA="-gTURBO_MODE=2 -gTURBO_SPEED=2 -gCPU_LOOP=1"` for turbo; the three mutant runners once at the end |
| clocks, NTSC, mode-change reset (`clk.vhd`, `video_modes_pkg.vhd`, `hr_core_speed`, `mode_change_reset_proc`) | `tb_ntsc`: `run.sh` (raster, dividers), `run_w1.sh` (clocks, `hr_core_speed`), `run_w2.sh` (mode records, display windows, crop, menu), `run_w3.sh` (mode-change reset) |
| reset button and its rails (`reset_manager.vhd`, `i_main2sys` and `i_reset_manager` in `framework.vhd`, `prevent_reset_o` of `main.vhd`) | `tb_reset_manager`; `tb_capslock` (`wiring`) for new ports of `framework` or `MEGA65_Core` |
| resets of `main.vhd` and what they do to the disk images (`hard_reset_proc`, `drive_hard_reset_proc`, `combined_reset_proc`, `prevent_reset`, `vdrives_inst`, the resets of `vdrives.vhd`) | `tb_drive_reset` and once its `mutants.py`, `tb_ntsc/run_w3.sh` |
| loading a `.prg` or a `.crt` in the Shell (`HANDLE_MOUNTING`, `LOAD_IMAGE`, `PREP_LOAD_IMAGE`, `HANDLE_CRTROM_M` and what they call, `WARN$WAIT`) | `load_wait_test.py`, `mount_reject_test.py`, `crt_unload_test.py`, `warnings_test.py` |
| VIC-II | `tb_vic_timing` (`run.sh diff` with the new file for an upstream version), `tb_ntsc` |
| RAM writes and the CPU port (`ramDout`, `lastVicDi`, `cpu_6510.vhd`) | `tb_cpuport`, `tb_turbo` |
| HDMI pipeline, genlock, raw modes, display windows | `tb_hdmi_raw_menu`, `tb_hdmi_raw_clock`, `tb_hdmi_raw_wiring`, `tb_hdmi_genlock`, `tb_hdmi_raw` (complete sets only for the genlock or the scaler), `tb_ntsc/run_w2.sh`, `old_modes_diff.sh` |
| turbo (`cpu_cyc`, `cs_turbo_eligible_o`, `turbo_smart_iec_detector_proc`) | `tb_turbo`; Caps Lock: `tb_capslock`; `cpu_deferred`, `exp_port_we`: also the port benches |
| audio (`audio_*_proc`, `stereo_mix_decode_proc`, `volume_decode_proc`) | `tb_stereo_mix`, `tb_shortcuts decode`, `summary_test.py` |
| "Audio improvements" (`audio_out.v`, `iir_filter.v`, `i_audio_out` in `av_pipeline.vhd`, the `audio_*` constants of `globals.vhd`, the audio clock and who takes samples from it: `G_AUDIO_CLOCK_RATE`, `HDMI_PCM_SAMPLING`, `audio.vhd`) | `tb_audio_out` and once its `mutants.py`; for `av_pipeline.vhd` also `tb_ntsc/run_w2.sh`, which elaborates it |
| keyboard and shortcuts in VHDL (`keyboard.vhd`, `m2m_keyb.vhd`) | `tb_shortcuts`, `tb_capslock` |
| joystick ports (`debouncer.vhd`, `amiga_mouse.vhd`, `mega_key_n_o`, the joystick outputs of `keyboard.vhd`) | `tb_joyports`, `tb_amiga_mouse` (single parts while you work), `tb_joyflip` |
| paddles (`mouse_input.vhdl`, the paddle path in `qnice_wrapper.vhd` and `framework.vhd`) | `tb_paddles` |
| drive LED (`c1581_error_led.vhd`, `drive_led_*` in `main.vhd`) | `tb_drive_led` |
| image path of `fdc1772.v` | `tb_fdc1772_image_golden.sv`, `mutants_fdc1772.py` once |
| internal 1581 (`physical_1581/`, `phys_mode` parts of `fdc1772.v`) | the benches of the unit, as the-1581-book.md, "Testing" lists them; the whole regression once at the end |
| RR-Net (`rrnet.vhd`, `controllers/ethernet/`) | `tb_rrnet_v2`, `tb_rrnet_probe`, `tb_rrnet_chain`, `tb_wrapper_rrnet`, `tb_wrapper_overrun`, `tb_rrnet` |
| comments or documentation only | nothing, unless a script reads the comment (rules 22 and 23); for code files, compare the files with their comments stripped; for `.asm` comments, `make_rom.sh` and `cmp` of the ROMs (rule 17) |

Notes:

* **Compiling is not testing.** `main.vhd`, `mega65.vhd` and `framework.vhd` are
  compiled by many benches, but each bench checks its own subject. A change in
  one of these files needs the bench of its subject plus one cheap bench that
  shows that the file still elaborates (for example `tb_capslock`).
* **A pass stays valid.** If a suite passed on an earlier commit and the diff
  since then does not touch its scope, do not run it again, also not for a
  review or a merge.
* **Quick first, complete once.** Iterate with the quick set, a single scenario
  or a single job; run the complete set and the mutants once at the end.
* The machine is shared with the user and with other simulations: keep the
  number of parallel jobs (`JOBS`) modest unless you were told otherwise.

## 7. Debugging: where to look first

The chapters are in `doc/developers/`. Start with the files and names in the
middle column.

| Symptom | Look at | Chapter, section |
|---|---|---|
| HDMI: tear line, jumps or stutter with Flicker-free or Off | `hdmi_flicker_free.vhd`, `hr_core_speed` in `mega65.vhd`, `clk.vhd`, `ascal.vhd` | hdmi-frame-sync.md, "Flicker-free: the C64 follows the HDMI picture", "Off: the tear line" |
| HDMI Raw: no picture on one display, a tear line that comes back, sound dropouts | `hdmi_genlock.vhd` (`locked_o`), `digital_pipeline.vhd`, `*_RAW` records in `video_modes_pkg.vhd`, `video_out_clock.vhd`; the running pixel clock is in `M2M$SYS_HDMI` | hdmi-frame-sync.md, "The genlock", "What a display may dislike" |
| Picture rectangle, crop, zoom-in or menu position wrong in a display mode | `av_pipeline.vhd`, `crop.vhd`, `video_modes_pkg.vhd`, `video_overlay.vhd` | video.md, "Display modes", "Zoom-in" |
| VGA, scandoubler, 15 kHz, CSYNC | `analog_pipeline.vhd`, `vga_controller.vhd` | video.md, "The analog path: VGA and 15 kHz" |
| On-screen menu drawn wrongly | `vga_osm.vhd`, `video_overlay.vhd`, `vga_recover_counters.vhd` | video.md, "The on-screen menu in both outputs" |
| PAL/NTSC switch | `clk.vhd`, `mode_change_reset_proc`, `qnice_video_mode_o`, `video_modes_pkg.vhd` | clocks-and-resets.md, "Switching between PAL and NTSC"; vic-ii.md, "What changes when you select NTSC" |
| Raster split or sprite multiplexer glitches, a status bar jumps, the CPU stops a cycle early or late | `video_vicII_656x.vhd`, clock enables and `ba_dma` in `fpga64_sid_iec.vhd` | vic-ii.md, "Who has the bus when", "Why BA falls three cycles early" |
| CIA TOD clock or drive timing drifts | `clk_main_speed_i`, `clk32_speed` | clocks-and-resets.md, "Counters that need the clock speed" |
| A program that checks for a real C64 refuses to start (Emu-Fuxx0r), odd bytes in `$0000`/`$0001` | `ramDout`, `lastVicDi` in `fpga64_sid_iec.vhd`; `tests/cpu-port/` | pla.md, "The RAM under the CPU port" |
| A cartridge almost works, wrong map mode, Ultimax holes (IDE64) | `fpga64_buslogic.vhd` | pla.md, "How the core does it" |
| Turbo too slow or too fast, a device fails in turbo | `cpu_cyc` in `fpga64_sid_iec.vhd`, `cs_turbo_eligible_o`, `turbo_smart_iec_detector_proc`, Caps Lock in `mega65.vhd` | turbo.md, "What always runs at 1 MHz", "Smart mode" |
| Volume, stereo mix, "Audio improvements" | `audio_processing_proc`, `audio_stereo_mix_proc`, `audio_volume_proc`, `volume_decode_proc`, `stereo_mix_decode_proc`; keep `audio_mix` at `"00"` | audio.md |
| Sound with "Audio improvements" on is dull or has false tones on bright sounds (a 15 kHz tone also at 9 kHz), off is fine | `sample_rate` and `CLK_RATE` of `i_audio_out` in `av_pipeline.vhd`, `sample_ce` in `audio_out.v`; `tb_audio_out` | audio.md, "Audio improvements" |
| Menu item: wrong text, wrong bit, a setting does nothing | `OPTM_ITEMS`, `OPTM_GROUPS` in `config.vhd`, `C_MENU_*` in `mega65.vhd`, `menu_test.py verify` | menu.md, "One line, one index, one bit, one byte" |
| Settings are not saved or not loaded, `Corrupt config file` | size `OPTM_SIZE + OPTM_FLAGS` plus the records of the remembered files, `options.asm` | menu.md, "The config file", "Invisible settings" |
| A remembered disk image or `.crt` does not come back at the start | the switch, `RMB_SLOT` (device there?), the record in the config file (`RMB$READ`), `RMB$RESTORE`; the serial log | menu.md, "Remembered files" |
| A window "Cannot mount ..." or "Cannot load ...", or a fatal error, at every start after a file was remembered | hold <kbd>Run/Stop</kbd> while the core starts: no restore; then "Forget this file" or Space on the menu line | menu.md, "Remembered files" |
| A warning window appears without reason, does not appear, comes back, or a setting changes although the user left the window | `WARN_PRE`, `_WRN_STATE` in `warnings_c64.asm`, `OPTM_CB_SEL`, `OPTM_FLAG_*` | menu.md, "Warning windows" |
| After a shortcut: the menu shows an old state, the key reaches the C64, a shortcut reacts late | `_OPTM_GK_MNT`, `HM_KEYREAD`, `_HLP_DIRECT` | menu.md, "Keyboard shortcuts run the menu invisibly" |
| The menu line of a drive is wrong after `<Saving>` | `OPTM_CB_SHOW` in `options.asm` | menu.md, "Submenus and the summary in %s" |
| Key repeat too slow, too fast or uneven | `KEYB_REP_STD`, `KEYB_REP_ACC` in `keyboard.asm` | firmware.md, "The file browser" |
| File browser shows wrong or doubled rows after scrolling, VGA and HDMI differ | `_SCROLL_1LN` in `selectfile.asm`, `SCR$SCROLLINNER` in `screen.asm` | firmware.md, "The file browser" |
| Shell misbehaves only on hardware, after a deep call chain | `bankdepth_test.py --report`, the general stack (`stack_room_test.py`, the scenarios `lfn_*` with `stackcheck.py`) | firmware.md, "Memory: what can run full" |
| Firmware message garbled or missing | handles in `strrom.asm`, `m2m-strings.lis` | firmware.md, "The string ROM" |
| Drive 8 does not mount | `vdrives.asm`, `vdrives.vhd`, `i_iec_drive` in `main.vhd`, `rtl/iec_drive/` | drives.md, "Drive 8 does not mount", "Mounting a disk image" |
| A save fails, lands in the wrong file, data is lost | `HANDLE_MOUNTING`, `LOAD_IMAGE`, `HNDL_VD_FILES`, `prevent_reset` | drives.md, "A save fails", "Following a SAVE: the write-back cache" |
| Drive LED | `drive_led_*` in `main.vhd`, `c1581_error_led.vhd` | drives.md, "The drive LED" |
| JiffyDOS or another ROM is not loaded | `C_CRTROMS_AUTO` in `globals.vhd`, `crts-and-roms.asm` | drives.md, "Custom DOS ROMs" |
| Internal 1581: any report from the hardware | ask for the dump of the diagnostic device | 1581-diagnostics.md, "Making a dump" |
| Internal 1581: `74, DRIVE NOT READY` with a disk in the drive | `media_ready` in `physical_1581_controller.vhd` | the-1581-book.md, "READY and its traps" |
| Internal 1581: the head misses its cylinder, seeks sound too fast | `phys_rate_cnt` in `fdc1772.v` | the-1581-book.md, "The step rate" |
| Internal 1581: a sector header is not found, a format stops with error 20 | `physical_1581_mfm_decoder.vhd` | the-1581-book.md, "One weak sync byte" |
| Internal 1581 reads slowly | `physical_1581_rdahead.vhd` | the-1581-book.md, "The read-ahead buffer" |
| `.crt` does not load | `crt_parser.vhd`, `PREP_LOAD_IMAGE` | simulated-cartridges.md, "The parser" |
| Cartridge type unsupported, bank switching broken | `cartridge.vhd`, `crt_cacher.vhd` | simulated-cartridges.md, "Cartridge types", "Adding a cartridge type" |
| `.crt` game flickers at raster splits or stalls | `C_CACHE_SIZE` in `sw_cartridge_wrapper.vhd`, `bank_wait_o` | simulated-cartridges.md, "Cache misses and raster effects" |
| Action Replay: freezer menu without a freeze, hang after Restore | `crt_ar_ram`, `cartridge_ram`, case 1 of `cartridge.vhd` | simulated-cartridges.md, "Action Replay" |
| Cartridge does not autostart, cannot be left with a reset, or comes back after unloading | `cpu_data_in_proc`, `cold_start_done`, `UNLOAD_CRTROM` | clocks-and-resets.md, "The CBM80 trick"; simulated-cartridges.md, "Unloading with Space" |
| Hardware cartridge reads wrongly at the start of an access, or works with one build and fails with the next (Idun: BASIC starts instead of the cartridge) | `cart_pin_*_n_q` in `cart_output_pipeline_proc` | expansion-port.md, "Address before select" |
| Kung Fu Flash 2 does not start on R5/R6 (LED blinks, screen dark) | `cart_quiet_proc` | expansion-port.md, "Quiet port in reset" |
| Genuine 1700/1764/1750 loses bytes, verify reports FAULT, swap stores a wrong byte | `cart_dma_ba_proc`, DMA branch of `handle_hardware_expansion_proc`, `dma_grace` | expansion-port.md, "DMA cartridges and the VIC-II", "The start of a DMA" |
| EasyFlash 3 menu does not reset the C64 on R3, R3A, R4 | `cartridge_heuristics.vhd`, `handle_cartridge_triggered_resets_proc` | expansion-port.md, "EasyFlash 3 on boards that cannot sense /RESET" |
| Simulated REU | `reu_mapper.vhd`, `reu.v`, `C_HMAP_REU` | simulated-reu.md |
| RR-Net | `rrnet.vhd`, `eth_wrapper.vhd` | rr-net.md |
| Keyboard | `keyboard.vhd`, `m2m_keyb.vhd` | keyboard-and-joysticks.md, "From the MEGA65 keyboard to the matrix" |
| A device that the C64 drives through a joystick port fails, a line reads pressed that nobody pressed, a line stays low | `joy_*_n_o` in `keyboard.vhd`, `handle_pull` and `handle_inputs` in `debouncer.vhd`; `tests/input-devices/` | keyboard-and-joysticks.md, "Joystick lines in both directions", "Our own echo and the guard time" |
| Amiga mouse, right click with the MEGA key, settings that follow the wrong port | `amiga_mouse.vhd`, `debouncer.vhd`, `main_mouse_amiga_o` | keyboard-and-joysticks.md, "The Amiga mouse as a 1351", "Flip joystick ports and the settings per socket" |
| Paddles, Atari CX30, a 1351 that jumps | `mouse_input.vhdl`, `qnice_wrapper.vhd` | keyboard-and-joysticks.md, "Paddles", "Atari CX30 paddles" |
| A reset is ignored | `prevent_reset`, the `RESET SEMANTICS` comment in `main.vhd`; for the reset button also `hold_core_reset_i` of `reset_manager.vhd` | clocks-and-resets.md, "Unsaved disk data blocks the reset" |
| Build misses hold on `hr_d_io` | `build_all.sh` re-rolls it | timing-closure.md, "The failing path" |
| Build ends with `SIGNOFF-FAILED` | `signoff_gates.tcl`, `CORE.xdc` | timing-closure.md, "The sign-off gates" |
| A MiSTer `.sv` block is right in simulation and wrong in hardware | the synthesis log: `does not have driver` | drives.md, "Things that break easily" |

## 8. Pointers

* User documentation: https://c64.mega65.org
* Issues: https://github.com/MJoergen/C64MEGA65/issues (mention `@MJoergen`,
  `@sy2002` and `@paich64` for big changes)
* QNICE: https://github.com/sy2002/QNICE-FPGA; the CPU in short:
  `M2M/QNICE/doc/intro/qnice_intro.tex`. The functions of the Monitor are in
  `M2M/QNICE/doc/monitor/doc.pdf`; read it only if you need it, it is large.
* MiSTer C64 core: https://github.com/MiSTer-devel/C64_MiSTer
* MiSTer2MEGA65 template: https://github.com/sy2002/MiSTer2MEGA65
* MEGA65: https://mega65.org
