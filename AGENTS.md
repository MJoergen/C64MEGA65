# C64MEGA65 — Project Guide for Coding Agents

This file is the cold-start brief for coding agents. Read it first; it covers what this project *is*, what its conventions look like, and where to find things — so you can spend context on the task instead of rediscovering the layout.

---

## 1. What is this project?

**C64MEGA65** is a port of the **MiSTer C64 core** (a Commodore 64
re-implementation in HDL) to the **MEGA65** computer, using the
**MiSTer2MEGA65 (M2M)** porting framework and **QNICE-FPGA** as the on-board
helper CPU.

### Background concepts (brief)

- **Commodore 64 (C64)**: 8-bit home computer (1982), MOS 6510 @ ~1 MHz, 64 KB
  RAM, VIC-II video, SID audio. Best-selling personal computer ever.
- **MEGA65**: Modern open-source recreation/successor of the unreleased
  Commodore 65, built around a Xilinx Artix-7 FPGA, with native MEGA65 keyboard,
  HDMI + analog VGA, two SD slots, joystick & expansion (cartridge) ports,
  HyperRAM, optional SDRAM on newer revisions. Ships as a real product.
- **MiSTer**: Open-source FPGA platform on the Intel-based Terasic DE10-Nano
  board. Hosts hundreds of "cores" that recreate retro systems. Cores are
  written in Verilog/VHDL and follow MiSTer conventions (clk_sys, ioctl_*,
  sd_lba, HPS communication, etc.).
- **MiSTer C64 core**: The reference C64 implementation maintained by the
  MiSTer community (origin: Peter Wendrich's FPGA64). Highly compatible.
- **MiSTer2MEGA65 (M2M)** — https://github.com/sy2002/MiSTer2MEGA65
  — originally a framework that adapts MiSTer cores to the MEGA65's Xilinx
  FPGA, hardware, and conventions; since October 2026 a **template** (see
  below). C64MEGA65 was its reference implementation.

### M2M is a template, not a framework — this repo owns its `M2M/` copy

Decision by MJoergen and sy2002, October 2026: M2M no longer evolves as a
framework whose API, architecture, and compatibility must be preserved. It is
an AI-first template that every core copies and then changes however that
core needs. Consequences for work in this repo:

- **Everything under `M2M/` (except the `M2M/QNICE` submodule) is our code.**
  Change `M2M/vhdl`, `M2M/rom`, `M2M/tools`, the XDCs, anything, whenever that
  gives the best result for the C64 core. There is no upstream compatibility
  to protect, no "keep M2M generic" workaround to build, no obligation to
  port a change back, and no reason to wait for an M2M release.
- The layering of `CORE/` versus `M2M/` (section 3.1) is a useful structure
  we inherited, not a rule. Cross it when a cleaner solution lives on the
  other side.
- Upstream M2M, its wiki, and other M2M-based cores are reference material
  only. If a fix here is obviously useful to the other cores (for example a
  bug in a shared VHDL file), mention it in the report so the maintainers can
  carry it over by hand; that is optional, never a blocker.
- The only true upstreams left are the two submodules: `CORE/C64_MiSTerMEGA65`
  (our fork of the MiSTer C64 core) and `M2M/QNICE` (QNICE-FPGA).

### Authorship

- MJoergen and sy2002 (port + framework, since 2022).
- paich64 (Amokphaze101) — testing / QA.
- Kugelblitz360 — user docs at https://c64.mega65.org.
- License: GPL v3.

### Source authority

Several MiSTer2MEGA65 wiki sub-pages have historically been marked WIP/@TODO,
and since M2M became a template (see above) the wiki no longer describes this
repo's `M2M/` copy anyway. For QNICE, virtual drives, OSM, video, and
MiSTer-core integration, the actual source code in this repo and this project
guide are the authority; upstream wiki text is background at best.

---

## 2. Repository layout

```
/
├── README.md, FAQ.md, ROADMAP.md, VERSIONS.md, AUTHORS, CONTRIBUTING.md
├── CORE/                  ← This core: C64-specific RTL, project files, QNICE ROM
│   ├── CORE-R{3,4,5,6}.xpr  Vivado project files, one per MEGA65 board revision
│   ├── CORE-R{3,4,5,6}.{cache,hw,runs,sim,tcl}  Vivado runtime / generated dirs
│   ├── CORE.xdc           core-specific timing/pin constraints
│   ├── build_all.sh, build_bitstream.tcl   headless builds straight from the .xpr
│   ├── reroll_bitstream.tcl, signoff_gates.tcl   timing re-roll, shared sign-off gates
│   ├── load_bitstream.sh, debug.tcl
│   ├── ram_init.{hex,py}  initial RAM contents helper
│   ├── vhdl/              ← C64-side VHDL (top of port, NOT the MiSTer core itself)
│   │   ├── mega65.vhd     TOP "MEGA65_Core" entity glue: clocks, QNICE devices,
│   │   │                  CDC, REU/CRT HyperRAM paths, OSM bit decoding
│   │   ├── main.vhd       Main-clock-domain wrapper around the MiSTer core
│   │   │                  (instantiates fpga64_sid_iec, REU, drives, etc.)
│   │   ├── clk.vhd        MMCM clock generation: four core clocks (PAL/NTSC x
│   │   │                  original/HDMI flicker-free), glitch-free BUFGCTRL tree
│   │   ├── config.vhd     OSM/help/welcome text + OPTM_GROUPS menu structure
│   │   ├── globals.vhd    Constants: clock speeds, device IDs, vdrives, ROMs
│   │   ├── keyboard.vhd   MEGA65 keyboard → C64 CIA matrix (replaces MiSTer PS/2);
│   │   │                  joystick lines into CIA 1, lines that the C64 pulls low
│   │   ├── cartridge*.vhd, crt_loader/parser/cacher.vhd, sw_cartridge_*.vhd
│   │   │                  Software cartridge (.crt) handling — MEGA65-specific
│   │   │                  bank cache in BRAM (HyperRAM is too slow for direct exec)
│   │   ├── reu_mapper.vhd REU → HyperRAM Avalon bridge
│   │   ├── prg_loader.vhd .prg autostart logic
│   │   ├── c1581_error_led.vhd  error blink of a 1581 (its power LED) for the drive LED
│   │   └── physical_1581/ the MEGA65's internal 3.5" drive as a 1581 ("Internal 1581"):
│   │                      controller (mechanics, media state, read and write engines),
│   │                      MFM decoder, read-ahead buffer, MFM encoder and writer, FIFOs,
│   │                      diagnostic device; see doc/the_1581_book.md
│   ├── m2m-rom/           ← QNICE assembly: the "Shell" firmware (on-screen menu,
│   │   │                    file browser, mounting, ROM/cartridge loading)
│   │   ├── m2m-rom.asm    entry; pulls in M2M/rom/main.asm + shell.asm + callbacks
│   │   │                  (FILTER_FILES, SUBMENU_SUMMARY, etc.)
│   │   ├── globals.asm, osm_const.asm, shell_fhandles.asm, shell_fh_ptrs.asm
│   │   ├── make_rom.sh    builds m2m-rom.rom (consumed by qnice.vhd) and
│   │   │                  m2m-strings.rom (string ROM, see section 7)
│   │   └── synth_pre.tcl  Vivado pre-synthesis hook
│   └── C64_MiSTerMEGA65/  ← UNMODIFIED-ish MiSTer C64 core (git submodule-ish drop)
│       ├── c64.sv         original MiSTer top (we don't use it as top here)
│       └── rtl/           the actual MiSTer core RTL:
│                          fpga64_sid_iec.vhd (THE C64), fpga64_buslogic.vhd
│                          (PLA+ROMs+memmap), fpga64_keyboard.vhd, cpu_6510.vhd,
│                          mos6526.v (CIA), video_vicII_656x.vhd (VIC-II),
│                          sid/, t65/, iec_drive/, reu.v, cartridge.v, opl3/,
│                          rtcF83.sv, sdram.v, c1351.v (mouse), c1530.vhd (tape)
├── M2M/                   ← our copy of the MiSTer2MEGA65 template (board-side; ours to change, see §1)
│   ├── MEGA65-R{3,4,5,6}.xdc   per-board pin constraints
│   ├── common.xdc          timing constraints
│   ├── vhdl/
│   │   ├── top_mega65-r{3,4,5,6}.vhd   FPGA top entities, board-specific I/O;
│   │   │                  instantiates framework.vhd AND CORE/vhdl/mega65.vhd
│   │   ├── framework.vhd   HAL: instantiates QNICE, AV pipeline, controllers,
│   │   │                  resets
│   │   ├── reset_manager.vhd, clk_m2m.vhd, ram_init.vhd, m2m_keyb.vhd
│   │   ├── qnice_wrapper.vhd, qnice_arbit.vhd, qnice_csr.vhd
│   │   │                    QNICE bus glue, MMIO arbitration, status registers
│   │   ├── qnice2hyperram.vhd  let QNICE access HyperRAM
│   │   ├── vdrives.vhd     virtual disk drive / mount engine (RAM-cached image,
│   │   │                  talks to MiSTer-style sd_lba/sd_buff/img_mounted iface)
│   │   ├── tdp_ram.vhd, 2port2clk_ram*.vhd  shared dual-port RAM building blocks
│   │   ├── cdc_*.vhd, debounce.vhd, hdmi_flicker_free.vhd, axi_fifo*.vhd
│   │   ├── debouncer.vhd   conditioning of the two joystick ports in both
│   │   │                  directions: synchronizer of the lines, the pin
│   │   │                  outputs of the lines that the C64 pulls low and the
│   │   │                  mask of that pull-down, Amiga mice (with the right
│   │   │                  click by MEGA key + left button), port switcher,
│   │   │                  on/off (section 3.9)
│   │   ├── amiga_mouse.vhd Amiga mouse of one socket as a 1351: quadrature
│   │   │                  decoder on the raw pins (section 3.9)
│   │   ├── av_pipeline/   ← video pipeline (read this dir for any video issue):
│   │   │                  ascal.vhd (the MiSTer scaler — input → HyperRAM →
│   │   │                  HDMI), analog_pipeline.vhd, digital_pipeline.vhd,
│   │   │                  vga_controller.vhd, vga_osm.vhd, video_overlay.vhd,
│   │   │                  video_modes_pkg.vhd, frame_buffer.vhd, crop.vhd,
│   │   │                  hdmi_genlock.vhd (locks the HDMI output to the C64's
│   │   │                  picture in the HDMI Raw modes, section 3.5)
│   │   ├── memory/        Avalon arbiters, caches, FIFOs (avm_*.vhd)
│   │   ├── controllers/   HDMI/, M65/ (keyboard etc.; mouse_input.vhdl is the
│   │   │                  paddle measurement), MiSTer/, SDRAM/, hyperram/
│   │   ├── i2c/, democore/, QNICE/ (qnice.vhd, qnice_mmio.vhd, sdmux.vhd)
│   ├── QNICE/             ← QNICE-FPGA submodule (https://github.com/sy2002/QNICE-FPGA)
│   │   ├── monitor/       QNICE OS "Monitor" sources + monitor.rom
│   │   ├── assembler/     qasm + linker
│   │   ├── tools/make-toolchain.sh   builds the QNICE toolchain
│   │   ├── vhdl/          QNICE CPU + peripherals VHDL (we synthesize a subset)
│   │   ├── c/, emulator/, dist_kit/, doc/, demos/, test_programs/, qbin/, hw/
│   ├── rom/               ← M2M Shell sources (QNICE assembly), included by
│   │                        CORE/m2m-rom/m2m-rom.asm:
│   │                      main.asm, shell.asm, menu.asm, options.asm,
│   │                      selectfile.asm, dirbrowse.asm, vdrives.asm,
│   │                      keyboard.asm, screen.asm, whs.asm, warnings.asm,
│   │                      filters.asm, gencfg.asm, llist.asm, tools.asm,
│   │                      coreinfo.asm, crts-and-roms.asm, sysdef.asm, strings.asm,
│   │                      strrom.asm (string ROM, see section 7)
│   ├── tools/             make_config.sh, optm_heap.py, bin2qnice.py, mover.sh,
│   │                      asm_strrom.sh (assembles the firmware and the string ROM)
│   ├── font/, video_filters/
├── doc/                   ← Internal developer notes (NOT the user's guide)
│   ├── developer.md       BUILD INSTRUCTIONS — start here for build flow
│   ├── clock_reset.md     clock domains and reset semantics
│   ├── ntsc.md            NTSC support: clocks, HDMI modes, OSM, mode-change reset
│   ├── PLA.md             PLA logic fixes vs. MiSTer
│   ├── cartridges.md, hdmi.md, retrotubes.md, jiffy.md, RTC.md,
│   ├── speed.md, graphics.md, models.md, inofficial.md
│   └── GEOS_WITH_THE_C64_CORE.pdf, c64.jpg, demopics/
├── tests/                 demos.md, carts.md, sidtests/, platest/, V2.15 suite
└── bin/                   pre-built .cor / .bit per release
```

---

## 3. Architecture

### 3.1 Layered view

```
        ┌────────────────────────────────────────────────────────────┐
        │  M2M/vhdl/top_mega65-rX.vhd     (one per board revision)    │
        │  Pin I/O, board-specific glue; instantiates BOTH:           │
        │                                                             │
        │   ├── M2M/vhdl/framework.vhd    (HAL: QNICE, AV pipeline,   │
        │   │     ├── qnice + shell ROM     reset mgr, controllers,   │
        │   │     ├── av_pipeline (ascal,   keyboard, joys, SD, etc.) │
        │   │     │   analog/digital)                                 │
        │   │     ├── reset_manager                                   │
        │   │     └── HyperRAM / SDRAM ctrl                           │
        │   │                                                         │
        │   └── CORE/vhdl/mega65.vhd  (entity MEGA65_Core)            │
        │        ├── clk.vhd (MMCMs for core+video)                   │
        │        ├── config.vhd (menu/help text → ROM)                │
        │        ├── sw_cartridge_wrapper / crt_loader/cacher         │
        │        ├── prg_loader                                       │
        │        └── main.vhd  (entity main; main_clk domain)         │
        │             ├── keyboard.vhd (MEGA65 → CIA matrix)          │
        │             ├── reu_mapper                                  │
        │             ├── fpga64_sid_iec  ← THE C64 (MiSTer)          │
        │             ├── reu (Verilog), rtcF83, opl3, ...            │
        │             ├── iec_drive (simulated 1541)                  │
        │             └── cartridge.vhd (.crt logic)                  │
        └────────────────────────────────────────────────────────────┘
```

**Key separation (inherited from M2M; a convention, not a rule — see the
template note in section 1):**
- `CORE/` is core-dependent and **board-independent**.
- `M2M/` is board-dependent and was core-independent; today it is simply the
  part of our code that sits between the board and the C64, and it may know
  about the C64 whenever that is the cleaner solution.
- The contract between them is the entity `MEGA65_Core` declared in
  `CORE/vhdl/mega65.vhd`.

### 3.2 mega65.vhd — the top of the port

Entity `MEGA65_Core` (CORE/vhdl/mega65.vhd). It exposes ports grouped by clock
domain (heavy commenting in the file marks each section):

- **QNICE clock domain** — connects to QNICE's MMIO bus. Outputs OSM/video
  config (DVI/HDMI, scandoubler, ascal_mode, retro15kHz, csync, etc.) and
  receives `qnice_osm_control_i` (the 512-bit menu state) and
  `qnice_gp_reg_i`. Also exposes `qnice_dev_*` for core-specific devices
  (RAM, CRT cache, mount buffer, kernel ROMs — see `globals.vhd` `C_DEV_*`
  constants).
- **HyperRAM clock domain (`hr_clk`)** — Avalon master for SIMCRT (cartridge
  bank cache backing store) and SIMREU. `hr_high_i / hr_low_i` from M2M tell
  us whether the core's picture is too far ahead of the HDMI picture or not
  far enough (drives the dynamic flicker-free clock-switching, see §3.5).
- **Video clock domain** — RGB + HS/VS/blanks, plus `video_ce_o` (core pixel
  clock-enable) and `video_ce_ovl_o` (post-scandoubler CE for overlay).
- **Core (main) clock domain** — keyboard, joys/paddles, audio, drive LED,
  IEC, expansion port (a *very* large pin list — bidirectional with `_oe_o`
  enables and separate `_i`/`_o` directions), RTC.

`mega65.vhd` is mostly **glue**: it instantiates `clk`, `main`, the CRT loader
chain, `prg_loader`, and a bunch of dual-port BRAMs that
QNICE writes from one side and the C64 reads from the other (C64 RAM, mount
buffer, kernel ROMs, c1541 ROM, CRT cache). The OSM-bit constants
(`C_MENU_*`) live here — they map menu group IDs to bits of
`main_osm_control_i`.

### 3.3 main.vhd — the C64 in its own clock domain

Entity `main` (CORE/vhdl/main.vhd). Runs entirely on `clk_main_i`. Wraps the
MiSTer core (`fpga64_sid_iec`) and supplies all peripherals that need C64-clock
timing: keyboard adapter, REU instance, IEC simulated drives, hardware-port
cartridge logic, audio post-processing, video CE divider, and reset
sequencing.

**Critical conventions in main.vhd (read the giant RESET SEMANTICS comment at
~line 325):**
- `reset_soft_i` must be ≥32 cycles wide — caller's responsibility.
- **Never use `reset_soft_i` / `reset_hard_i` directly.** Use `reset_core_n`
  (soft) and `hard_reset_n` (hard); the protected versions hold off resets
  while a virtual disk is mid-write to prevent SD-card corruption.
- A hard reset escapes "reset-protected" cartridges/games and exits simulated
  cartridges; a soft reset doesn't.
- The expansion-port outputs go through a registration pipeline
  (`cart_output_pipeline_proc`) for timing — don't bypass.

### 3.4 QNICE — the on-board helper CPU

QNICE-FPGA is a 16-bit CPU + minimal SoC by sy2002. In M2M it runs the
**Shell**: the on-screen menu, the file/directory browser, mounting of disk
images, loading of ROMs and `.crt`/`.prg` files, and saving menu settings to
the SD card.

- CPU & monitor live under `M2M/QNICE/`. `monitor.rom` is built once via
  `M2M/QNICE/tools/make-toolchain.sh`.
- Shell (M2M) sources are `M2M/rom/*.asm`. The C64 core's entry is
  `CORE/m2m-rom/m2m-rom.asm`, which `#include`s the M2M sources and
  implements **callbacks** (e.g. `FILTER_FILES`, `SUBMENU_SUMMARY`).
  `make_rom.sh` builds `m2m-rom.rom`.
- Switch between release/debug firmware in `CORE/vhdl/globals.vhd`:
  `QNICE_FIRMWARE_M2M` (release) vs `QNICE_FIRMWARE_MONITOR` (debug; lets
  you M/L code into RAM via the JTAG serial console).
- Talks to the rest of the FPGA via an MMIO bus (`qnice_mmio.vhd`,
  `qnice_csr.vhd`, `qnice_arbit.vhd`). Devices are addressed by a 16-bit
  device ID + 28-bit address (see `C_DEV_*` in `globals.vhd`).
- QNICE is also the bridge to FAT32 SD cards (it has the SDMux + filesystem),
  to HyperRAM (`qnice2hyperram.vhd`), and to the keyboard at OSM time.
- The firmware ROM ends at `0x7000`, where the 4k device window starts, so only
  28672 words are usable. Most message strings are therefore stored in a
  separate block RAM, the string ROM (device `M2M$STRROM` = `0x0007`), and the
  firmware addresses them through handles: see "Message strings live in the
  string ROM" in section 7.
- The QNICE of this core has 64 register banks (`SHADOW_REGFILE_SIZE` in
  `M2M/vhdl/QNICE/qnice_globals.vhd`; a standard QNICE and the emulator have
  256). `SYSCALL(enter, 1)` costs two bank levels, `INCRB` one, and the deepest
  call chain of the Shell reaches level 41: a keyboard shortcut that opens the
  file browser while the SD card is read (the on-screen menu alone reaches
  27). A level beyond the last bank does not stop anything on the hardware:
  the bank number wraps around and the registers of the outermost routines
  are overwritten. See "Register bank depth" in section 7.
- The general stack of the Shell has 768 words (`STACK_SIZE` minus
  `B_STACK_SIZE` in `CORE/m2m-rom/m2m-rom.asm`), and nothing checks its depth.
  `OPTM_RUN` and `OPTM_SHOW` each reserve one stack word per menu line (333),
  and the deepest call chain uses 717 words (49 words left): a CRT or PRG load
  in the visible menu (the menu is redrawn while `OPTM_RUN` is on the stack).
  The opening of a file in a keyboard shortcut session (FAT32 code of the
  Monitor on top of `OPTM_RUN`) comes next with 673 words (its FAT32 part
  depends on the directory of the card). Both are measured
  with the full-system simulation of `doc/dev-a22x3/sim/` (scenarios `r2` and
  `r4`, lowest stack pointer in `spy.log`; the method is in
  `doc/dev-input/STATUS.md`, section 4). Every further menu line costs two
  words in the first chain and one in the second; `doc/dev-a22x3/STATUS.md`,
  section 5.4, has the call chains. Going on in a warning window (section 3.7)
  needs the same 717 words, because the menu is redrawn there in the same way.
- A held cursor up or cursor down key repeats in the menus and in the file
  browser. The repeat is measured in real time with `IO$CYC_MID` (1.31 ms per
  count), so its speed does not depend on the loop that calls the scanner
  (`M2M/rom/keyboard.asm`, issue #273): `KEYB$SCAN` (menus and all other
  callers) does the first repeat after 0.3 s and then 20 steps per second;
  `KEYB$SCAN_ACC` (file browser only) starts in the same way and accelerates
  from 1.5 s on to 76 steps per second, reached after 2.9 s. The numbers are
  data: the repeat profiles `KEYB_REP_STD` and `KEYB_REP_ACC` in
  `keyboard.asm`, tables of intervals. The file browser scrolls by one line
  by moving the characters of the page in the video RAM (`SCR$SCROLLINNER` in
  `M2M/rom/screen.asm`, the only code that reads the video RAM through QNICE;
  QNICE writes the video RAMs of the VGA and of the HDMI output and reads the
  one of the VGA output) and by printing the one entry that appears; every
  other scroll clears and redraws the page. `doc/dev-scroll/SPEC.md` is the
  specification and `doc/dev-scroll/STATUS.md` the record.
- QNICE assembly is explained in this LaTex document
  `M2M/QNICE/doc/intro/qnice_intro.tex` and remember that the monitor acts
  as kind of the "operating system". Here is an overview of the
  relevant "operating system" functions `M2M/QNICE/doc/monitor/doc.pdf` but
  *ONLY read this if you really NEED TO* since this is a PDF and it will cost
  a lot of context window space.

### 3.5 Video pipeline

Core outputs RGB + HS/VS/blanks at the C64 native pixel rate (clock-enabled
on `main_clk`). M2M splits it:

- **Analog VGA (`analog_pipeline.vhd`)**: optional scandoubler (15 kHz → 30+
  kHz), optional composite sync. "Pure retro" output, no CRT emulation. The
  core puts out 720x576 @ 50.125 Hz in PAL and 808x500 (31.47 kHz) or 404x250
  (15.73 kHz) @ 59.826 Hz in NTSC.
- **Digital HDMI (`digital_pipeline.vhd`)**: feeds `ascal.vhd` (MiSTer's
  poly-phase scaler). Ascal writes input frames into its frame buffer
  (HyperRAM on R3, SDRAM on the newer boards) and reads them out at the
  chosen HDMI mode (PAL: 720p50/576p50, NTSC: 720p59.94/480p59.94). The
  default is 1280x720@50 with the 4:3 picture pillarboxed: 960x720 in the
  middle of the frame, black bars on the left and right. The names of the
  display modes say which shape of display a mode is made for: in the `4:3`
  modes of 576p and 480p the picture fills the frame, in the `5:4` modes it
  is letterboxed (720x541, 720x451), and `Zoom-in` crops the picture to
  348x208 and scales that to the whole frame in every mode. A display that
  shows the 720p frame in a 4:3 area shows the picture square; the mode for
  such a display is `4:3 576p`, in NTSC `4:3 480p` (issue #263). CRT
  emulation, zoom, polyphase filters live here. The pipeline learns the
  machine standard only from the HDMI mode (`video_mode_is_ntsc`: a `*_5994`
  or `*_5994_RAW` mode if and only if the machine is NTSC).
- **Flicker-free (HDMI)** (menu `HDMI Frame Sync` > `Flicker-free`, the
  default): the C64 native frame rate is 50.124 Hz (PAL) or
  59.826 Hz (NTSC); HDMI is exactly 50.000 Hz or 59.94 Hz. A fixed PLL can't
  hit the exact clock that would match, so `M2M/vhdl/hdmi_flicker_free.vhd`
  watches the scaler's accesses to its frame buffer: at the start of every
  HDMI frame (the scaler reads address 0) it takes the address that the core
  side wrote last, which is the lead of the core's picture over the HDMI
  picture. It asserts `hr_low_i` while the lead is below its lower threshold
  (the core is too slow) and `hr_high_i` while it is above the upper one (too
  fast; both are generics set in `av_pipeline.vhd`). The `hr_core_speed`
  process of mega65.vhd switches between the original and the flicker-free
  clock of the active standard via a glitch-free clock mux: PAL 50.124 Hz /
  49.999 Hz, NTSC 59.826 Hz / 59.940 Hz. The polarity is inverted in NTSC
  (there the flicker-free clock is the *faster* one). Average → HDMI rate
  exactly. Not for VGA/CRT (it can flicker analog displays; `Off` or `Raw`
  there). With `Off` the core stays on the original clock against the
  standard HDMI rate: ascal runs with a single frame buffer (direct mode), so
  the read position overtakes the write position every 8 to 9 s and a tear
  line wanders through the picture; whole frames are not dropped or repeated.
  See `doc/ntsc.md`.
- **Raw modes (HDMI at the C64's frame rate, issue #184)**: menu
  `HDMI Frame Sync` > `Raw 50.1 Hz` (PAL) / `Raw 59.8 Hz` (NTSC). The core
  stays on the original clock (`main_hdmi_ff` = bit of `Flicker-free` AND NOT
  bit of `Raw`), and `qnice_video_mode_o` selects the raw twin of the display
  mode: six `*_RAW` members of `video_mode_type` (codes `"1010"` to `"1111"`,
  `video_mode_is_raw`) with the records `C_HDMI_*_RAW` in
  `video_modes_pkg.vhd`. 720p keeps the CTA totals at 74.444 MHz (PAL) or
  74.0625 MHz (NTSC); 576p and 480p take the timing of the Ultimate 64
  (576 + 4 + 5 + 39 = 624 lines at 27.024 MHz, 480 + 9 + 6 + 31 = 526 lines
  at 27.000 MHz; the MEGA65's own core uses the same line counts). The pixel
  clock tables `"1000"` to `"1010"` are in
  `M2M/vhdl/controllers/HDMI/video_out_clock.vhd` (`sel` is 4 bits; generator
  and checker `doc/dev-hdmi-raw/tools/mmcm_tables.py`). `M2M/common.xdc` sets
  `set_clock_uncertainty -setup 0.100` on `hdmi_clk`, because Vivado times the
  domain at the 74.25 MHz of the MMCM's static attributes. The genlock
  `M2M/vhdl/av_pipeline/hdmi_genlock.vhd` (HDMI clock domain) lengthens 16
  lines of the vertical back porch through ascal's `htotal` input until the
  HDMI picture starts 2.0 ms after the core's picture (reference pulse from
  `digital_pipeline.vhd`: the first visible pixel after the core's vsync);
  in 720p it also adds the 197 (PAL) or 463 (NTSC) pixel clocks per frame
  that the HDMI frame is short. No stretch while the HDMI picture starts up
  to 2.5 ms later than the target (`band = target + target / 4`), so switching
  zoom-in off needs no new search; while locked, a missing reference (a core
  held in reset, or the pause input of the framework, which this core does
  not use) keeps the stretch of the last frame. Pull-in from the worst
  phase: 6.9 s (PAL 720p), 5.0 s (NTSC 720p), 2.5 s (576p), 1.7 s (480p),
  with a tear line during less than a second of it. The CTS of the audio
  clock regeneration alternates between two values (`CTS_FRAC_N` /
  `CTS_FRAC_D` of the record). Benches: `tb_hdmi_genlock` (the entity
  against a cycle-exact model of the scaler's timing, all four raw timings,
  mutants), `tb_hdmi_raw` (the real `ascal.vhd` with crop and genlock: no
  tear, one core frame per HDMI frame, distances; uses nvc if installed),
  `tb_hdmi_raw_wiring` (the real `digital_pipeline` with the real genlock:
  reference pulse, multiplexer, mode changes), `tb_hdmi_raw_clock` (DRP
  sequences of `video_out_clock`, CTS), `tb_hdmi_raw_menu` (truth table of
  the two decoders in `mega65.vhd`), all in `CORE/vhdl/test/`; tools in
  `doc/dev-hdmi-raw/tools/`: `mmcm_tables.py`, `old_modes_diff.sh` (the ten
  standard modes unchanged), `loop_model.py` (frame-level model of the
  control law), `clock_search.py` (HDMI MMCM settings for the core clocks).
  See `doc/hdmi.md` and
  `doc/dev-hdmi-raw/SPEC.md`.

### 3.6 Memory

- **C64 RAM (64 KB)**: a BRAM block in mega65.vhd, dual-port: C64 side at
  `main_clk`, QNICE side at `qnice_clk` (see device `C_DEV_C64_RAM`). QNICE
  writes it during PRG loading.
- **HyperRAM**: shared between M2M (ascal frame buffer + QNICE), the SIMCRT
  bank cache, and SIMREU. Layout in `globals.vhd`:
  `C_HMAP_M2M=0x0000`, `C_HMAP_CRT=0x0200`, `C_HMAP_REU=0x03BF` (units of
  4 kW = 8 kB). The final 8 kB of HyperRAM is kept as a guard for SIMREU
  bursts.
- **SDRAM (R4+)**: ascal frame buffer lives here on newer boards; frees
  HyperRAM contention.
- `.crt` files: **NOT** executed in place from HyperRAM (latency up to ~1500
  ns vs. 500 ns budget). Instead a BRAM bank cache (`crt_cacher.vhd`) holds
  32 ROML and 32 ROMH banks; on a switch (`$DExx/$DFxx` write) to a bank that
  is not in the cache the CPU is paused via DMA while the bank is fetched
  (about 90 PHI2 cycles for both 8 kB halves).

### 3.7 OSM / On-Screen Menu

- Defined as text in `CORE/vhdl/config.vhd` (constant `OPTM_ITEMS`). `%s` in
  a header line means "show the current sub-selection here" (handled by the
  `SUBMENU_SUMMARY` QNICE callback).
- Each visual line gets a **group ID** in the parallel `OPTM_GROUPS` array,
  OR'd with flags (`OPTM_G_HEADLINE`, `OPTM_G_LINE`, `OPTM_G_STDSEL`,
  `OPTM_G_SINGLESEL`, `OPTM_G_SUBMENU`, `OPTM_G_CLOSE`, `OPTM_G_HELP`,
  `OPTM_G_MOUNT_DRV`, `OPTM_G_LOAD_ROM`, `OPTM_G_START`, `OPTM_G_TEXT`).
  Group IDs are referenced both in VHDL (`C_MENU_*` bit positions in
  mega65.vhd) and QNICE asm (e.g. `C64_OPTM_G_LOAD_PRG` in
  `CORE/m2m-rom/m2m-rom.asm`).
- The current state of the menu is exposed as `qnice_osm_control_i(511 downto
  0)` (and the CDC'd `main_osm_control_i`) — one bit per item, so a menu can
  have up to 512 items minus the invisible settings described below (the
  Shell rejects an `OPTM_SIZE` outside 1..512 - `OPTM_FLAGS` at
  startup). QNICE writes it in 32 banks of 16 bits (`M2M$CFM_ADDR` 0..31,
  `M2M$CFM_DATA`); `M2M/rom/tests/cfm_test.py` checks the register, the bank
  math of `M2M$GET_SETTING`/`M2M$SET_SETTING` and the change detection of the
  settings saving end to end in a ghdl simulation of the real QNICE.
- **Invisible settings ("flags", `OPTM_FLAG_*` in `config.vhd`)** are saved in
  the config file but have no menu line. Flag `n` follows the menu items: bit
  `OPTM_SIZE + n` of the menu state, byte `OPTM_SIZE + n` of the config file,
  which therefore has `OPTM_SIZE + OPTM_FLAGS` bytes. The firmware accesses
  them like a menu item (`M2M$GET_SETTING`, `M2M$SET_SETTING` with the index
  `@OPTM_ICOUNT + n`); they cost neither menu heap nor stack. Today all of them
  are the "Do not show this warning again" of the warning windows.
- **Warning windows (issue #213):** before a setting with side effects is
  applied (simulated REU, REU together with a simulated cartridge, RR-Net,
  JiffyDOS, second SID at DE00 or DF00, HDMI Raw, IEC hardware port), a
  full-screen window explains them, and the user needs to press Cursor left,
  right, up and down to go on. `WARN_PRE` (`CORE/m2m-rom/warnings_c64.asm`,
  called at the start of `OSM_SEL_PRE`) decides by comparing the state of the
  settings before and after the selection; the window itself is
  `M2M/rom/warnings.asm`. If the user leaves it, `OSM_SEL_PRE` returns
  `OSM_SEL_CANCEL` and `OPTM_CB_SEL` undoes the selection. The same code makes
  sure that a setting that resets the C64 really gets its reset: while a
  virtual drive holds unsaved data, `main.vhd` ignores resets, so a window
  waits until the data is saved. `doc/dev-warnings/SPEC.md` is the
  specification.
- Screens (Welcome, Help) are also in `config.vhd`, in the `WHS` array
  (record of pages of strings). Their text does not touch the frame. The line
  of a page that contains `==` is its title, and the Shell shows it in the
  title color (`_WHS_TITLE` in `M2M/rom/whs.asm`). The first help page shows
  the version of the core and the name of the config file. Both are built from
  `CORE_VERSION`, so they follow every alpha, beta and release without an
  edit: never write them into a page as fixed text. The help pages also
  mention menu items, default shortcut keys and file names: run
  `M2M/rom/tests/help_test.py` after a change of a page, of the menu or of
  `_WHS_TITLE`.
- The framework's address-decoding process at the bottom of `config.vhd`
  (after the **DO NOT TOUCH** banner) maps QNICE reads to all of this.

### 3.8 Virtual drives

`M2M/vhdl/vdrives.vhd` simulates the MiSTer-style mount interface
(`img_mounted`, `img_size`, `sd_lba`, `sd_rd/wr/ack`, `sd_buff_*`) for the
core, but backs storage with an in-FPGA RAM disk-image cache (device
`C_DEV_C64_MOUNT`) that QNICE pre-fills from FAT32. Number of drives:
`C_VDNUM` in `globals.vhd`. Anti-thrashing delay and write-back of dirty
caches to SD are handled by the Shell.

### 3.9 Joystick ports: joysticks, paddles, mice

`doc/dev-input/SPEC.md` (mice and paddles) and `doc/dev-joyports/SPEC.md` (the
digital lines in both directions) are the descriptions; this is the map.

- **Digital lines, in** (up, down, left, right, fire of both ports): raw pins
  into `M2M/vhdl/debouncer.vhd` in the core clock domain: for a socket in C64
  mode a synchronizer of two flip-flops and no filter, as on a real C64 (the
  left button of a socket in Amiga mode keeps a 1 ms debouncer); then the port
  switcher ("Flip joystick ports") and the on/off switches of the Shell, and
  `keyboard.vhd` merges them into the ports of CIA 1.
- **Digital lines, out** (issue #98): the C64 pulls a line low exactly while
  its bit of CIA 1 is an output with a 0, as a real C64 does (C64 port 1 is
  port B, C64 port 2 is port A). `keyboard.vhd` delivers bits 0 to 4 of
  `pb_out` and `pa_out` (`'1'` until the CIA has shown all ten bits high once
  after power-up; a reset needs no guard: it clears the registers of the CIA,
  and the outputs follow at most 65 clock cycles after its start);
  `debouncer.vhd` registers them through the port switcher into the output
  enables of the open-drain drivers of the board (`fa_*_n_o`, `fb_*_n_o` in the
  board files of R4 to R6; R3 has no drivers and leaves them open), released
  for a socket in Amiga mode, for a port that the Shell switched off and while
  its `reset_n` is active (`not main_rst_i` of `framework.vhd`: the reset of the
  core clock domain, active until the clocks of the core are locked; not the
  reset of the C64).
  The board reads its own pull-down back: `debouncer.vhd` masks a line while it
  pulls it and for `G_GUARD` (96) clock cycles after the release and shows the
  value from before, which no program at 1 MHz can see. No setting, always on.
- **Paddle pins** (pins 9 and 5 of both ports): the board has a capacitor, a
  discharge transistor and a comparator per pin. `mouse_input.vhdl`
  (QNICE clock, instantiated in `qnice_wrapper.vhd`) measures the charge time
  with a tick of 1 µs, as the SID does: this serves paddles and the 1351. The
  four results are inverted and port-switched in `qnice_wrapper.vhd`, cross
  into the core clock domain through `cdc_stable` (`i_qnice2main_paddles` in
  `framework.vhd`), pass `debouncer.vhd` and are inverted again in
  `fpga64_sid_iec.vhd`, where bits 6 and 7 of CIA 1 port A select the port.
- **Settings per socket** (submenus "Mouse" and "Paddles" of "Advanced
  Settings", `main_mouse_amiga_o` and `qnice_paddle_atari_o` of
  `MEGA65_Core`; index 0 is the MEGA65's port 1, before the port switcher):
  "Amiga" lets `amiga_mouse.vhd` (two instances in `debouncer.vhd`) decode the
  quadrature of the raw pins and deliver the position as the two paddle
  values of a 1351, hides the direction lines from the C64 and derives the
  right and middle button from the measured paddle values. "Atari CX30" lets
  `mouse_input.vhdl` count twice as long and halve the result.
- **Right click with the MEGA key** (the switches "#1: MEGA+left = right" and
  "#2: MEGA+left = right" of the submenu "Mouse", shown while the port is set
  to "Amiga"; `main_mouse_rclick_o` of `MEGA65_Core`): `m2m_keyb.vhd` delivers
  the state of the MEGA key (`mega_key_n_o`), and `debouncer.vhd` reports a
  press of the left button that begins while the key is held as the right
  button (the up line) instead of the left one, with one flip-flop per socket
  that holds the decision for the whole press (section 5.1 of the
  specification). The C64 still sees the MEGA key as its Commodore key.
- The board can only tell a paddle pin that is pulled up from one that is
  not: buttons that ground a paddle pin (Amiga right and middle button) are
  invisible unless the device holds the pin high while released.

### 3.10 Inside the MiSTer C64 core (CORE/C64_MiSTerMEGA65/rtl)

This is the actual C64 emulation. Originally Peter Wendrich's FPGA64,
heavily modified by Dar (2014), Alexey Melnikov (2021), and **patched by
sy2002/MJoergen** for the MEGA65 port. Don't refactor without reason —
match upstream conventions wherever possible.

#### 3.10.1 `fpga64_sid_iec.vhd` — the C64 top

The whole machine in one file. Runs on a **32 MHz `clk32`** (in our port
fed by `clk_main_i` ≈ 31.527778 MHz). Around it everything is generated
via clock-enable strobes — there is **only one rising edge** for the whole
chip.

- **Master state machine `sysCycle`** (16+16 cycles per "phi" cycle):
  - First 16 cycles → VIC-II accesses (refresh, sprite fetch, char fetch).
  - Last 16 cycles → CPU access. Effective CPU clock ≈ 1 MHz.
  - Generates `enableCpu`, `enableVic`, `enablePixel`, `enableSid`,
    `phi0_cpu`, `aec`, plus the M2M-added `dotclk` and `phi2`.
- **Components instantiated:**
  - `cpu_6510` (T65 + 6510 I/O port) — the CPU.
  - `video_vicii_656x` — VIC-II.
  - `sid_top` (in `sid/`) — dual SID with filter/version/mode config.
  - Two `mos6526` instances — CIA1 (keyboard/joys/timer) and CIA2 (RS-232,
    user port, NMI, VIC bank).
  - `fpga64_buslogic` — PLA + ROMs + bank decoding.
  - Color RAM, Refresh, DMA engine (Melnikov), Turbo logic.
- **MEGA65 port deltas (read the comment block at the top of the file):**
  - PS/2 keyboard component **removed**; CIA1 ports `cia1_pa_i/o`,
    `cia1_pb_i/o` are exposed and driven by `CORE/vhdl/keyboard.vhd`.
  - `bios` input (custom/standard/GS/Japan) selects which Kernal ROM and
    enables a custom-Kernal write port (used by JiffyDOS / GEOS RTC).
  - `clk32_speed : in natural` — exact integer clock speed; the time-of-
    day clock (CIA TOD) divides by it, so feeding the wrong value gives
    "wall-clock drift" symptoms.
  - `dotclk`, `phi2`, `UMAXnomap` outputs, plus `ramCE` fix that respects
    `romL`/`romH`/`UMAXromH`/`UMAXnomap` for hardware-cartridge accuracy.
  - `cpu_deferred` output (issue #87): `'1'` while a turbo-mode CPU access
    waits for its clean 1 MHz cycle; `main.vhd` derives `exp_port_we` from
    it, so a waiting write shows R/W high and the data bus of a read at the
    Expansion Port. Constantly `'0'` with turbo off.
  - `dma_grace` input (issue #259): grants the CPU half of a BA-low cycle to
    an active DMA master, like `ba_dma`. `cart_dma_ba_proc` in `main.vhd`
    raises it for at most three cycles after a served cartridge access, the
    cycles before the VIC-II takes the bus.
  - A CPU write to `$0000`/`$0001` stores the VIC-II's byte in the RAM cell
    underneath, not the CPU's byte (issue #272): a 6510 does not drive the
    data bus when it writes its port, so the cell gets what the bus still
    holds from the first half of the cycle. For such a write `ramDout` is
    `lastVicDi`, the byte of the VIC-II's fetch of that cycle (the register
    that also is the value of the open bus); a DMA write stores the byte of
    its master. `main.vhd` shows `ramDout` on the data lines of the hardware
    cartridge port in write cycles, so the VIC-II's byte appears there, too:
    the byte that the undriven data bus of a real C64 holds in such a cycle.
    The same line is pull request 241 of upstream MiSTer.
    Bench `CORE/vhdl/test/tb_cpuport/`, record `doc/dev-cpuport/STATUS.md`.

#### 3.10.2 `fpga64_buslogic.vhd` — PLA + ROMs + memmap

Pure combinational decoder (with a clocked ROM data register). Inputs:

- `bankSwitch(2:0)` = CHAREN, HIRAM, LORAM (from CPU port at \$0001).
- `game`, `exrom` (cartridge config).
- `cpuAddr`, `cpuWe`, `aec`, `cpuHasBus`.
- I/O contributions: `vicData`, `sidData`, `colorData`, `cia1Data`,
  `cia2Data`, `io_data` (from cartridge IOE/IOF).

Outputs:

- Chip-selects: `cs_vic`, `cs_sid`, `cs_color`, `cs_cia1`, `cs_cia2`,
  `cs_ram`, `cs_ioE`, `cs_ioF`, `cs_romL`, `cs_romH`, `cs_UMAXromH`,
  `cs_UMAXnomap`.
- `dataToCpu`, `dataToVic` muxes.
- Includes BASIC, Char, and Kernal ROMs (multiple variants: standard, GS,
  Japanese, plus a *custom* Kernal RAM written from QNICE → JiffyDOS).

**MEGA65 PLA fixes (sy2002, see file header):** matched to "The C64 PLA
Dissected" by skoe — ultimax mode `$E000-$FFFF` writes hit `cs_romH`;
non-ultimax never writes to cart space; correct AEC dependencies; ramCE
fix; Ultimax unmapped-region (`$1000-$7FFF`, `$C000-$CFFF`) handling for
IDE64 (issue #176). If a cartridge "almost works", the bug is usually
here.

#### 3.10.3 `cpu_6510.vhd` — the CPU

Thin wrapper around the **T65** core (`rtl/t65/`). Adds the 6510-specific
**8-bit I/O port at `$0000/$0001`**: data direction at \$00, data at \$01.
Bits 0..2 of \$01 are LORAM/HIRAM/CHAREN (drive `bankSwitch` in
`fpga64_buslogic`); bit 3 is the cassette write line; bits 4..5 cassette
sense / motor. The wrapper also handles tri-state via `ioDir` and a
sensible reset value (`"00111111"`) so the KERNAL boots correctly.

T65 itself is the well-known generic 65xx core (modes 6502/65C02/6510 via
`Mode`). Note the comment about renamed `din`/`dout` ports — be aware if
you ever update T65 from upstream.

#### 3.10.4 `video_vicii_656x.vhd` — VIC-II

Cycle-accurate VIC-II covering multiple variants:

- `mode6569` — PAL 63 cycles × 312 lines.
- `mode6567old`, `mode6567R8` — old / new NTSC.
- `mode6572` — PAL-N.
- `variant(1:0)` — NMOS / HMOS / old HMOS color matrix.

Driven by `phi` (0=VIC, 1=CPU) and clock enables `enaPixel`/`enaData`.
Internal state machine cycles through `cycleRefresh1..5`, `cycleIdle1/2`,
`cycleChar`, `cycleCalcSprites`, `cycleSpriteBa1..3`, `cycleSpriteA/B`.
Drives `ba` (BA line — pulled low to halt CPU during bad lines / sprite
fetches), produces 14-bit `vicAddr`, 4-bit `colorIndex`, `hSync`/`vSync`,
and the raster IRQ. **`PIX_DELAY = 6`** pixels of pipeline latency.

The file is upstream MiSTer plus the upstream author's "Fix 1" (Videodr0me,
`10063c5` of his fork, WIP-V6-A29, issue #260): in NTSC the sprite fetches,
their BA windows and the RC update sit in the cycles of a real 6567R8, and
in both standards BA also falls for a sprite 0 whose DMA starts at the
second DMA check. Keep it identical to the upstream author's file and report
further findings upstream. `CORE/vhdl/test/tb_vic_timing/` is the regression
for any change of the VIC-II's cycle behavior; the record, with the cycle
table and the known differences to VICE, is `doc/dev-vic/STATUS.md`.

#### 3.10.5 `iec_drive/` — simulated 1541 / 1581

SystemVerilog (Melnikov 2021). Cleanly partitioned:

- **`iec_drive.sv`** — top-level selector. Picks between 1541 (D64/G64)
  and 1581 (D81) per drive based on `img_type`. Routes IEC bus, parallel
  bus, sd_* signals, and ROMs.
- **`c1541_multi.sv`** — instantiates up to 4 C1541 drives sharing one
  ROM. Two clock domains: `clk` (drive logic, fed by core clock with a
  divided CE for ~16 MHz) and `clk_sys` (used for ROM/RAM writes and SD
  block transfers — in our port this is the **QNICE clock**, registered
  on falling edge per QNICE convention).
- **`c1541_drv.sv` / `c1541_logic.sv` / `c1541_track.sv` / `c1541_gcr.sv`
  / `c1541_direct_gcr.sv`** — the actual 6502 inside the drive, VIA, ROM,
  RAM, and GCR encode/decode.
- **`c1581_drv.sv` / `c1581_multi.sv` / `fdc1772.v`** — 1581 with WD1772
  FDC. Note: in C64MEGA65 R6, 1581/D81 support is on the roadmap but
  partially commented out (see `iec_drive.sv` `c1581_*` lines).
- **`iecdrv_via6522.vhd`, `iecdrv_mos8520.v`, `iecdrv_misc.sv`,
  `floppy.v`** — supporting peripherals.

The drive talks to the rest of the world through:

- **IEC pins** (`iec_atn_i`, `iec_data_i/o`, `iec_clk_i/o`) — the serial
  bus to the C64.
- **Mount interface** — the MiSTer convention `img_mounted`, `img_size`,
  `img_type`, `sd_lba[]`, `sd_blk_cnt[]`, `sd_rd/wr/ack`, `sd_buff_*`. In
  our port these are wired to `M2M/vhdl/vdrives.vhd`, which serves
  blocks from a RAM-cached disk image (filled by QNICE/Shell from FAT32).
- **ROM port** (`rom_addr_i`, `rom_data_i`, `rom_wr_i`, `rom_std_i`) —
  driven by QNICE for custom-DOS support (e.g. JiffyDOS-1541 — see
  `C_DEV_C64_KERNAL_C1541` in `globals.vhd`).

When debugging "drive 8 doesn't mount" or "save fails": follow the chain
**Shell asm (vdrives.asm) → M2M `vdrives.vhd` → main.vhd `i_iec_drive`
→ this folder**, watching `img_mounted`, `sd_rd`, `sd_ack`, and the
`prevent_reset`/`cache_dirty` interlock in `main.vhd`.

## 4. Cartridges

The C64MEGA65 supports cartridges in **two distinct modes**, switched by a
single 2-bit signal `c64_exp_port_mode_i` (driven from the OSM via
`C_MENU_SIM_CRT` and `C_MENU_SIM_REU` in `mega65.vhd`):

- bit 0 = `C_SIM_CRT` — `0` = real hardware cartridge in MEGA65 expansion
  port; `1` = simulated `.crt` file from the SD card.
- bit 1 = `C_SIM_REU` — independent of `C_SIM_CRT`; enables the simulated
  1750 REU (512 KB).

Constants live in `CORE/vhdl/main.vhd:259-260`. The single multiplexer that
chooses **what byte the C64 CPU sees on a read** is `cpu_data_in_proc` at
`main.vhd:597-631` — it picks between hard cart, sim cart BRAM cache, hard-
reset CBM80 mask, and plain C64 RAM. **Reading this process is the fastest
way to understand cartridge data flow.**

### 4.1 Background: the C64 expansion port

(Confirmed against https://www.c64-wiki.com/wiki/Expansion_Port — pin
names below match that page; this is not invented.)

The C64's expansion port is a 44-pin (2×22) edge connector that exposes the
6510 bus to the outside world. Key pins relevant to anything we do in this
codebase:

| Pin(s)        | Signal              | Purpose                                  |
| ------------- | ------------------- | ---------------------------------------- |
| 8             | `/GAME` (in)        | Cartridge tells the PLA "I'm here"       |
| 9             | `/EXROM` (in)       | Together with `/GAME` selects map mode   |
| 11            | `/ROML` (out)       | CPU reads \$8000–\$9FFF (LO ROM bank)      |
| B             | `/ROMH` (out)       | CPU reads \$A000–\$BFFF (HI ROM bank), or \$E000–\$FFFF in **Ultimax** |
| 7             | `/IO1` (out)        | CPU access to \$DE00–\$DEFF                |
| 10            | `/IO2` (out)        | CPU access to \$DF00–\$DFFF                |
| C             | R/`W` (out)         | Read/Write strobe                        |
| 12            | `BA` (out)          | VIC bus-available — bus owner indicator  |
| 13            | `/DMA` (in)         | External master can halt the CPU         |
| 4             | `/IRQ` (in)         | Maskable interrupt                       |
| F             | `/NMI` (in)         | Non-maskable interrupt (RESTORE / freeze)|
| 3             | `/RESET` (bidir)    | System reset; cartridges may pull it low |
| E             | `Phi2` (out)        | 0.985 MHz PAL CPU clock                  |
| 6             | `DotCLK` (out)      | 7.88 MHz PAL pixel clock                 |
| 14–21         | `D7..D0`            | Data bus                                 |
| 22–A          | `A15..A0`           | Address bus                              |

**The four PLA cart map modes** (set by `/EXROM:/GAME`):
| EXROM | GAME | Map           | Behavior                                  |
| ----- | ---- | ------------- | ----------------------------------------- |
| 1     | 1    | "no cart"     | Cart pins ignored                         |
| 0     | 1    | 8K cart       | ROML at \$8000–\$9FFF                       |
| 0     | 0    | 16K cart      | ROML at \$8000–\$9FFF + ROMH at \$A000–\$BFFF |
| 1     | 0    | **Ultimax**   | ROML at \$8000–\$9FFF + ROMH at \$E000–\$FFFF (KERNAL gone, RAM hidden) |

**The CBM80 trick:** for an 8K/16K cart to autostart, the KERNAL reads the
6 bytes at `$8003` after RESET and looks for the ASCII `CBM80` signature —
if present, it jumps via the cold-start vector at `$8000`. Hiding those
bytes is enough to *exit* a cart (this is what `main.vhd` does for hard
reset, see §4.5).

### 4.2 Hardware cartridges (real cart in the MEGA65 slot)

The MEGA65's expansion port is electrically a C64 expansion port behind a
bidirectional level translator. Pins are wired through `top_mega65-rX.vhd`
into the core's `cart_*_i / cart_*_o / cart_*_oe_o` ports
(`main.vhd:147-179`). For each line we control whether we drive it
(`*_oe_o = '1'`) or sense it (`*_oe_o = '0'`).

Routing for hardware mode (`c64_exp_port_mode_i(C_SIM_CRT) = '0'`) lives in
**`handle_hardware_expansion_proc`** at `main.vhd:961-1139`:

- `core_roml/romh/ioe/iof` come from inside the MiSTer core (`fpga64_sid_iec`
  → `fpga64_buslogic`) and are **registered** through `cart_*_q` (see the
  `cart_output_pipeline_proc` block) before being driven onto the slot —
  this is critical because real cartridges sample these on PHI2 edges and
  glitches break them. The four selects pass a second register
  (`cart_pin_*_n_q`) and are asserted one tick after the address, see
  "Address before select" below.
- `cart_phi2_o` and `cart_ba_o` go out **combinationally** (must be in
  lockstep with the C64's clock); in hardware-DMA mode `cart_ba_o` is
  additionally driven by the registered BA recharge logic. `cart_dotclock_o`
  is the registered 50 % square wave from `cart_dotclk_shape_proc` (issue
  #259), not the core's one-tick pixel enable.
- `cart_a_o` carries the registered address. In Ultimax + VIC fetch the
  upper bits are forced via `cart_out_a` so the cart sees `$3xxx` mapped to
  the ROMH window.
- `cart_rw_o` is the registered `not exp_port_we` (`cart_out_rw_q`), not
  `not c64_ram_we`: in turbo mode a CPU write that waits for its clean 1 MHz
  cycle (`cpu_deferred` of `fpga64_sid_iec`) keeps R/W high until it runs
  (issue #87, `doc/dev-turbo/TURBO-SPEC.md`). With turbo off `exp_port_we`
  equals `c64_ram_we`.
- The data bus `cart_d_io` is bidirectional: written when CPU writes to the
  ROM/IO window (e.g. for bank-switch registers), read when CPU reads from
  it. The direction switch at the end of `handle_hardware_expansion_proc`
  uses `exp_port_we` as well, and releases the bus while the C64 is in reset
  (`cart_quiet_q`, see "Quiet port in reset" below).
- `cart_en_o` is **always `'1'`** even when no cart is plugged in — there is
  a hardware bug on R5/R6 where joystick port B fails if the cart-port
  level shifter is disabled (`main.vhd:825-827`). Don't "fix" this.
- `cart_game_oe_o`, `cart_exrom_oe_o`, `cart_nmi_oe_o`, `cart_irq_oe_o` are
  hardcoded to `'0'` (read-only / sense): the core senses GAME/EXROM/NMI/IRQ
  from the cartridge but does not drive them, so a cartridge cannot use those
  lines to reconfigure the bus. A `@TODO` in `main.vhd` notes this is the
  remaining limit for *fully* busmastering modules that need to drive those
  control lines.

**Address before select (issue #259).** One C64 cycle is 32 `clk_main_i` ticks
(31.7 ns each in PAL, 30.6 ns in NTSC); PHI2 rises at the clock edge into tick
17 and falls at the edge into tick 31. The address and R/W of a CPU cycle reach
the pins at the edge at which PHI2 rises and stay until the edge into tick 1 of
the next cycle. /ROML, /ROMH, /IO1 and /IO2 of a CPU access are asserted one
tick later, at the edge into tick 18, and released together with the address.
Each select has a second register in `cart_output_pipeline_proc`
(`cart_pin_roml_n_q`, `cart_pin_romh_n_q`, `cart_pin_io1_n_q`,
`cart_pin_io2_n_q`) that samples the decode ORed with its registered copy, so
that it falls one tick after the registered copy and rises with it; a decode
that is low for a single tick does not reach the pin. On a real C64 the PLA and
the I/O decoder derive the selects from the address, which is therefore valid
25 to 40 ns before /ROML and /ROMH and longer before /IO1 and /IO2. From
WIP-V6-A12 (and its test builds A9X2 and A9X3) to WIP-V6-A24X3 address and
selects left the FPGA at the same clock edge, so a few nanoseconds of routing
and driver delay, different for every line and every build, decided which of
them a cartridge saw first: the Idun cartridge, which looks at its pins every
10 ns and answers ROM reads with one handler per level of A8, then answered
with both handlers at once and the C64 read two bytes ORed together
(WIP-V6-A24X2 and A24X3 on an R6). Never move a select back onto the edge of
its address. PHI2, the address, R/W, the write data, the data bus direction,
the sample points and the release of the selects are not affected. Two things
to know: (1) the rule costs one tick of every time that starts at a select;
cartridges that time their bus access from the falling PHI2 edge (Kung Fu
Flash 1 and 2) find the select 19 instead of 18 ticks after that edge, still
earlier than on the real C64s that were measured, but with less margin than
before, so do not delay the selects any further; (2) /ROMH of an Ultimax VIC
fetch is delayed in the same way, but the address of a VIC fetch reaches the
pins one tick after the bus switched to the VIC-II (before that the pins show
the VIC-II's address of the cycle before), so /ROMH usually falls at the edge
at which the fetch address appears (before the rule: one tick ahead of it).
Record: `doc/dev-idun/README.md`; benches: `CORE/vhdl/test/tb_idun/run.sh` (a
model of the Idun cartridge on the real RTL) and
`CORE/vhdl/test/tb_cartsel/run.sh` (the rule itself); mutants:
`doc/dev-idun/tools/mutants_cartsel.py`.

**Quiet port in reset (issue #233).** In hardware-slot mode the port is quiet
in every C64 cycle in which the core's sampled reset is active: the address
lines show `$0000` (what the CPU half of a reset cycle shows anyway), /ROML,
/ROMH, /IO1, /IO2 and R/W are high and the data bus is released; PHI2, the dot
clock, BA, /RESET, the sensing of the cartridge's lines and the /DMA handling
are unchanged (during a DMA in reset only /ROML and /ROMH stay high).
`cart_quiet_proc` samples `reset_core_n` in the tick in which PHI2 falls, the
tick in which `fpga64_sid_iec` samples it, in every Expansion Port mode;
`cart_quiet` gates the inputs of the pin-facing registers in
`cart_output_pipeline_proc`, so the pins switch at the edge into tick 1, where
they change from one cycle to the next anyway, and `cart_quiet_q` releases the
data bus in `handle_hardware_expansion_proc`. Without the rule the VIC-II's
fetches switch the port twice per cycle in reset, and on an R5/R6 the Kung Fu
Flash 2, which holds the C64 in reset until it has measured 100 clean PHI2
periods, does not finish that check (likely cause, not proven; with the rule
the KFF2 starts on an R6, confirmed on hardware with WIP-V6-A24X3). The address
is not held at its last value: a 1541 Ultimate with Kernal replacement probes,
outside Ultimax mode, every PHI2-high read of `$E000`-`$FFFF` with BA high.
Record: `doc/dev-kff2/STATUS.md`; bench: `CORE/vhdl/test/tb_cartquiet/run.sh`;
mutants: `doc/dev-kff2/tools/mutants_cartquiet.py`.

**DMA bus-mastering (V6 — "Full DMA support for hardware cartridges").** Despite
the read-only control lines above, the core **does** support cartridges that
take over the bus via the `/DMA` line (REU Grande, 1541 Ultimate II+, IDE64,
TeensyROM, Sidekick64, …; GitHub issue #199). This works on **all** supported
boards including R3 — it is not an R5/R6-only feature. When a cartridge pulls
`/DMA` low (`cart_in_dma_n_q = '0'`), `handle_hardware_expansion_proc`:
1. puts the C64 core's CPU into a DMA hold via `core_dma` —
   `core_dma_v := not cart_in_dma_n` in
   `handle_cores_expansion_port_signals_proc`;
2. tri-states the FPGA's own `cart_ctrl_oe_o` / `cart_addr_oe_o` /
   `cart_data_oe_o` so the cartridge can drive address/data/RW (the
   BA/R/W//IO1//IO2 transceiver a few ticks later than the other two, see 4);
3. samples the cart-driven bus into the core's DMA interface
   (`core_dma_addr <= cart_in_a_q`, `core_dma_dout <= cart_in_d_q`,
   `core_dma_we <= not cart_in_rw_q`) and returns read data via
   `cart_d_o <= core_dma_din`; and
4. yields to the VIC when `core_ba = '0'` (drives safe values, lets the VIC
   take its cycle), with four refinements from issue #259 (see the comment
   block at `cart_dma_ba_proc` in `main.vhd`): after a served cartridge access
   the core keeps serving the cartridge in the BA-low cycles in which a real
   C64 still answers the bus, i.e. before the VIC takes it in the fourth
   (`core_dma_grace`, a `dma_grace` input of `fpga64_sid_iec`), because a MOS
   8726 REC still accesses it: after a fetch's write, the next write in the
   first BA-low cycle (gated on the cartridge addressing the byte after the
   previous write); after a read, the held read of a stash or a verify in all
   three cycles, and after a swap's write the swap's next read, which the REC
   performs in the first cycle and holds through the other two (read data
   driven, no address gate; the REC latches that data in every cycle, so a
   floating bus makes a verify report a FAULT and a swap store `$FF` in the
   REU), unless it is the last read of the transfer: then the REC writes that
   byte in the second cycle and is done, so in the second cycle after a swap's
   write the core keeps off the data bus, releases the BA/R/W transceiver for
   two ticks in the middle of PHI2 high to see R/W (the two lines share one
   direction pin) and serves the write or the held read
   (`core_dma_sense_cyc`); nothing after a swap's read, which follows a write
   and is followed by one; after each
   stall BA is driven actively high for a few ticks (`cart_ba_recharge`,
   `cart_ba_drive_high`) instead of being released from a driven low (the VIC
   model releases BA at the start of the VIC half for badlines and sprites
   alike); a DMA begins in the same way, with the transceiver kept for those
   few ticks and R/W, /IO1 and /IO2 driven high, because a REC takes the bus
   right after the CPU's write to its command register, while the FPGA may
   still drive /IO2 and R/W low, and lines released while low only crawl up
   through the 4.7 kOhm pull-ups against the transceiver's bus hold (a real
   C64 drives /IO1 and /IO2 at all times); and the cartridge-port dot
   clock is a 50 % square wave with its edges one tick away from the PHI2
   edges (`cart_dotclk_shape_proc`), while the core's internal pixel enable
   stays a one-tick pulse. `CORE/vhdl/test/tb_cartport/run.sh` simulates both
   mechanisms with the real process text spliced out of `main.vhd` and
   `fpga64_sid_iec.vhd`; `CORE/vhdl/test/tb_vicdma/run.sh` puts the real VIC-II,
   bus logic and C64 RAM around the same spliced processes with a behavioral 8726
   under badline and sprite stalls (about four minutes, GHDL);
   `CORE/vhdl/test/tb_recirq/run.sh` runs the interrupt step of the CMD REU
   test on the real CPU in front of the same port logic;
   `CORE/vhdl/test/tb_cartquiet/run.sh` checks the quiet port in reset (see
   above) against the port of the base commit, tick by tick, and
   `CORE/vhdl/test/tb_ef3reset/run.sh` the EasyFlash 3's start after its own
   reset (needs `EF3_SRC`); `CORE/vhdl/test/tb_cartsel/run.sh` and
   `CORE/vhdl/test/tb_idun/run.sh` check the select rule (see "Address before
   select" above). Run them after touching either file.

Known limit (older than issue #259, not fixed): the core takes a /DMA at two
points of a cycle, `CYCLE_EXT1` and `CYCLE_EXT5` (`dma_active` in
`fpga64_sid_iec.vhd`; ticks 1 and 5, at the pin up to about tick 9 because of
the input register). A cartridge that pulls /DMA later in a cycle gets the
address pins at once, but the CPU still completes its access of that cycle: a
read of the cartridge area then takes `$00` (`cart_in_data` has no source in
the DMA branch), /ROML or /ROMH still falls for the CPU's address, and the
FPGA drives the data bus for the first tick after it released R/W. On a real
C64 /DMA takes the bus from the CPU at once. A MOS 8726 REC pulls /DMA early
enough (the hardware rounds of issue #259 passed); a master that takes the bus
at any time while the CPU reads cartridge ROM or I/O is at risk. Seen in
`tb_cartquiet` (scenario `q3` on R3 and with other seeds) and in the variants
`a10` and `a14` of `tb_recirq`; record and a proposed change:
`doc/dev-merge-reu1764/STATUS.md` section 5.

The same `core_dma` interface is shared with SIMREU and the `.crt` cacher (see
`handle_cores_expansion_port_signals_proc`). So the older statement "MEGA65
does not act as a busmaster on the slot" is **no longer true as of V6**; what is
still missing is *full* busmastering (driving GAME/EXROM/NMI/IRQ), per the
`@TODO` above. Note: known-difficult cases remain — e.g. a *continuous* full-CPU
busmaster such as the Z80/CP/M cartridge (issue #238) is still under
investigation even though the DMA path itself works.

The CPU's read mux for hardware-cart mode is just:

```vhdl
elsif c64_exp_port_mode_i(C_SIM_CRT) = '0' and
      (cart_out_roml_n = '0' or cart_out_romh_n = '0' or core_umax_unmapped = '1') then
   c64_ram_data <= cart_in_data;
```
(`main.vhd:709-710` in `cpu_data_in_proc` — `cart_in_data` comes from `cart_d_i` and is captured in `handle_hardware_expansion_proc`.)

#### EasyFlash 3 / cart-driven reset on R3/R3A (and R4)

R3, R3A and R4 boards have a **unidirectional** `/RESET` driver on the slot
— the C64MEGA65 can drive it but cannot sense a cartridge pulling it low.
Cartridges like the **EasyFlash 3** depend on this signal to reset the C64
when you pick a slot in their menu. To work around this we **infer the
intent** from a recognizable bus-access pattern:

- `cartridge_heuristics.vhd` watches a state machine: a write to `$DE00`,
  then a write to `$DE0E` (within ~200 main-clock cycles), a rising edge of
  `/IO1`, then three sequential PHI2-aligned addresses `$0108`, `$0109`,
  `$0013` (the EF3 menu's stack/jiffy-pointer fingerprint). When all of
  this aligns, `is_an_ef3_o` latches `'1'` until reset.
- Once flagged as EF3, `handle_cartridge_triggered_resets_proc`
  (`main.vhd:1004-1054`) catches the EF3's actual *reset request* — a
  write to `$DE0F` while in IO1 with data `$00`, `$04`, `$05`, or `$07`
  (kernel mode `$02` is deliberately unsupported because of an A14
  bus-fight risk) — and pulses `cart_reset_counter` for
  **`C_EF3_RESET_LEN = 7` PHI2 cycles** (`main.vhd:412`).
- `cart_res_flckr_ign` is a 2-cycle tail to suppress trailing glitches on
  `cart_reset_o` after the counter expires.
- On R5/R6 and newer the slot's `/RESET` is bidirectional, so cartridges
  reset the C64 directly and `cart_reset_counter` simply stays at `0`
  (the `else` branch at `main.vhd:1050-1053`).

Issue context: https://github.com/MJoergen/C64MEGA65/issues/60.

### 4.3 Simulated `.crt` cartridges — the file format

A `.crt` file (the format VICE adopted and which became the de-facto
emulator container) is:

```
CRT HEADER (0x40 bytes; padded to 64)          ← parsed once
   "C64 CARTRIDGE   "  16-byte ASCII signature
   $0010..$0013       Header length (BE, usually 0x00000040)
   $0014..$0015       Cartridge version
   $0016..$0017       Cartridge type ID  ← drives bank switching logic
   $0018              EXROM line at reset (0=low, 1=high)
   $0019              GAME line at reset
   $001A..$001F       reserved
   $0020..$003F       Cartridge name (ASCII, padded)

CHIP packet  (repeats; one per ROM bank or RAM block)
   "CHIP"             4-byte signature
   $04..$07           Total packet length (header + image), BE
   $08..$09           Chip type (0=ROM, 1=RAM no-image, 2=Flash ROM)
   $0A..$0B           Bank number
   $0C..$0D           Load address ($8000 / $A000 / $E000)
   $0E..$0F           Image size (typically $2000 = 8K, or $4000 = 16K)
   $10..$10+size-1    Raw ROM bytes
```

All multi-byte fields are **big-endian** in the file. The byte-level offsets
above are encoded in the `subtype R_CRT_*` / `R_CHIP_*` ranges in
`crt_parser.vhd:77-88`; that is the authoritative source for this codebase.
Do not just trust web docs — confirm against `crt_parser.vhd`.

### 4.4 Simulated cart loader pipeline

Top-level wrapper: **`sw_cartridge_wrapper.vhd`** (`CORE/vhdl/`). It
straddles three clock domains and contains everything below:

```
QNICE clock                    main clock                   HyperRAM clock
─────────────                  ─────────────                ─────────────────
QNICE writes raw .crt          cart_id, exrom, game,         crt_loader.vhd
into HyperRAM at the           bank_lo/hi (live state)         ├ crt_parser.vhd
G_BASE_ADDRESS offset                                            (reads HyperRAM,
(= C_HMAP_CRT = 0x0200,                                          decodes hdr+CHIPs)
~3.49 MB pool from globals.vhd)                                └ crt_cacher.vhd
        │                            ▲                            (fills 2×8 KB
        │ start, length              │                             BRAM bank cache
        ▼                            │                             on demand)
   crt_parser ───────────► header tables ──► cartridge.vhd  ──► bank_lo/hi
                                               (state machine     to crt_cacher
                                                per cart_id;
                                                drives EXROM/GAME)
```

Key files:

- **`crt_loader.vhd`** — arbiter wrapper that ties parser + cacher to the
  HyperRAM Avalon master via `i_avm_arbit` (`G_PREFER_SWAP=true`,
  parser-vs-cacher arbitration). Defines the BRAM port shape (12-bit addr,
  16-bit word, two BRAMs for ROML/ROMH).
- **`crt_parser.vhd`** — state machine
  `IDLE → WAIT_FOR_CRT_HEADER_00 → _10 → WAIT_FOR_CHIP_HEADER → READY/ERROR`.
  Validates the `"C64 CARTRIDGE   "` and `"CHIP"` signatures; emits a
  `cart_bank_wr_o` pulse per CHIP packet that the cacher latches into its
  bank tables. Error codes: `NO_CRT_HDR`, `NO_CHIP_HDR`, `WRONG_CRT_HDR`,
  `WRONG_CHIP_HDR`, `TRUNCATED_CHIP`.
- **`crt_cacher.vhd`** — keeps two `lobanks(0..127)` / `hibanks(0..127)`
  arrays of byte-addresses-in-HyperRAM. By default ROML and ROMH point to
  the same HyperRAM bank; if a CHIP packet declares `image_size > $2000`
  (i.e. a 16 KB bank), the HI half is offset by `+$2000` so a single
  16K bank populates both windows (`crt_cacher.vhd:111-124`). FSM:
  `IDLE → READ_HI → READ_LO`, asserting `bank_wait_o` while a fill is in
  progress. The BRAM cache itself holds **2^G_CACHE_SIZE = 32** entries per
  half (`G_CACHE_SIZE = 5`, set by `C_CACHE_SIZE` in
  `sw_cartridge_wrapper.vhd`); a miss replaces them round-robin.
- **`cartridge.vhd`** — *replaces* MiSTer's `cartridge.v`. This is the
  per-cart-id state machine that watches CPU writes to `$DExx` / `$DFxx`
  and updates `bank_lo_o`, `bank_hi_o`, `exrom_o`, `game_o`,
  `ioe_wr_ena_o`, `iof_wr_ena_o`, plus NMI on the freeze key. Currently
  supported `cart_id_i` values (from the `case … is` at line 105):
  `0` Generic 8K/16K/Ultimax, `1` Action Replay v4+, `3` Final Cart III,
  `4` Simons BASIC, `5` Ocean Type 1, `7` PowerPlay/FunPlay,
  `8` Super Games, `15` C64GS, `17` Dinamic, `19` Magic Desk,
  `20` Super Snapshot V5, `21` COMAL 80, `22` Waterloo, `28` Mikro Asm,
  `32` EasyFlash, `60` GMod2, `83` BMP-Data Turbo 2000,
  `85` Magic Desk 16K / MD2. Anything else falls through to `null` and
  the ROM is just whatever `bank_lo/hi = 0` exposes.

  **The RAM of the Action Replay (id `1`, issue #69).** The cartridge has one
  RAM of 8 kB and decodes it by the address lines, without the PLA of the C64.
  While the RAM is on (`$DE00` bit 5, `crt_ar_ram` in `main.vhd`),
  `$DF00-$DFFF` is the page `$1F00-$1FFF` of `cartridge_ram`, i.e. the same
  bytes as `$9F00-$9FFF`, and the RAM takes every write to `$8000-$9FFF` and
  to `$DF00-$DFFF` in every mode of the cartridge. Its software depends on
  that: it keeps its entry code in that page, runs it through both addresses,
  and patches it through `$DFxx`. `iof_ram` and `ioe_ram` (256 bytes each) are
  only for cartridges with RAM of their own in the I/O area (EasyFlash).
  The Restore key must not act on the cartridge (`allow_freeze` follows the
  freeze key only). The IRQ and NMI vectors of the cartridge's ROM lead into
  its freezer, so any interrupt that is taken in Ultimax mode is a freeze: a
  test has to give keys through the keyboard matrix, in the timer interrupt
  as a real key press arrives. Record: `doc/dev-actionreplay/STATUS.md`.

The CPU's read mux for sim-cart mode lives in the long `crt_lo/hi/ioe/iof`
chain at `main.vhd:613-625` — note the `crt_addr_bus_o(0)` switch picks the
correct byte from the 16-bit-wide BRAM word (the cache stores in word
units; LSB of the C64 byte address selects high/low byte of the BRAM word).

#### How cache misses pause the CPU

When the program writes to a bank-switch register and the new ROML/ROMH
bank isn't yet in the BRAM cache, `crt_cacher` raises `bank_wait_o`. That
signal arrives in `main.vhd` as `crt_bank_wait_i` and is OR-ed into
`core_dma_v` in `handle_cores_expansion_port_signals_proc`
(`main.vhd:953-958`):

```vhdl
core_dma_v := cartridge_loading_i or crt_bank_wait_i;
```

`core_dma` then asserts the MiSTer C64 core's `dma` input — which puts the
6510 into a hold: the core gates the CPU's clock enable completely, so the
CPU does not sample interrupts either, while the VIC-II and the CIAs keep
running. The CPU resumes once the bank is loaded. Measured in simulation
with the real cacher and HyperRAM controller state machine
(`CORE/vhdl/test/tb_crt_cacher/`): about 9000 HyperRAM clocks = 90 µs = 88 to
91 PHI2 cycles (1.4 raster lines) for the two 8 kB halves of an EasyFlash
bank, half of that for one half; on R3, where ascal shares the HyperRAM, a
miss takes about 100 to 115 PHI2 cycles. A miss is invisible to most games,
but a raster interrupt that falls into it is served late by up to the length
of the miss: **bank-switch-heavy carts with tight raster splits flicker when
they work with more banks than the cache holds.** That was issue #255: "Eye of the
Beholder" (EasyFlash) does 95 to 180 bank switches per frame through a
far-call trampoline, also from inside its interrupt handlers, chains 11
raster interrupts per frame and uses up to 24 banks while the player moves;
with the former 8 slots it took about one miss per frame. This is the
headline reason the BRAM cache exists at all (see §4.5).

### 4.5 Why HyperRAM (not SDRAM) — and why a BRAM cache is required

The MiSTer C64 core was designed to run cart ROMs **directly out of SDRAM**
on the DE10-Nano. We **cannot** do that on the MEGA65 because:

- On R3/R3A boards there is **no SDRAM**, only a small HyperRAM. The
  HyperRAM has high single-access latency (read latency ≈ 6 cycles after a
  command, plus burst time) and is **shared with `ascal.vhd`** (the HDMI
  scaler), the M2M framework, the REU mapper, and QNICE.
- A C64 read cycle is ~1 µs (PHI2 ≈ 985 kHz). Even one un-cached HyperRAM
  read per cycle would miss timing badly under ascal contention.
- On R4+ boards SDRAM exists, but ascal already lives there (`M2M: Swap
  around ascal and core access to SDRAM`, recent commit), so freeing
  SDRAM for cart ROM access isn't currently a free lunch.

Solution: **stage the entire `.crt` file in HyperRAM, then keep only the
two currently-active 8 KB banks in BRAM**, where the C64 can read them at
single-cycle latency. The price is a brief CPU stall on bank-switch (the
DMA pause described above). The BRAM cache size is `2**5 = 32` slots per
half (2 x 64 RAMB36), so 32 LO/HI banks stay warm — bank flips between those
are zero-cost. The slots are replaced round-robin, not least-recently-used.

#### HyperRAM memory map

From `CORE/vhdl/globals.vhd:97-100`:

| Constant       | Offset (units of 8 KB) | Region       | Size   | Used by              |
| -------------- | ---------------------- | ------------ | ------ | -------------------- |
| `C_HMAP_M2M`   | `x"0000"`              | M2M          | 4 MB   | framework reserved   |
| `C_HMAP_CRT`   | `x"0200"`              | SIMCRT       | ~3.49 MB | `.crt` staging     |
| `C_HMAP_REU`   | `x"03BF"`              | SIMREU       | 0.5 MB | simulated 1750 REU   |
| implicit guard | `x"03FF"`              | guard        | 8 KB   | SIMREU burst overrun guard |
| `C_HMAP_SIZE`  | `x"0400"`              | total        | 8 MB   |                      |

`sw_cartridge_wrapper`'s `G_BASE_ADDRESS` is wired to `C_HMAP_CRT` from
`mega65.vhd`. The ~3.49 MB pool is the hard upper bound on a single `.crt`
file size; in practice the largest stock cartridge formats (1 MB
EasyFlash, 8 MB GMod2 in theory) fit either trivially or not at all.

### 4.6 Reset semantics around cartridges

The reset rules around the cartridge subsystem are subtle and documented
in the **`RESET SEMANTICS` block at `main.vhd:325-358`**. Read it before
touching any reset-adjacent code. Key invariants:

1. **`reset_soft_i` and `reset_hard_i` must NEVER be used directly** in
   `main.vhd` (the comment block is explicit). Use `reset_core_n`. Two
   exceptions are commented in: `handle_cold_start_proc` and
   `handle_cartridge_triggered_resets_proc`.
2. **A soft reset starts cartridges** — both real and simulated. This is
   the normal "reset button" behavior, and it relies on the CBM80
   signature being visible at `$8003` so the KERNAL autoboots the cart.
3. **A hard reset must *exit* a cartridge.** It does this by masking
   `$8000–$8FFF` reads to `$00` while `hard_reset_n = '0'`
   (`main.vhd:605-606`):
   ```vhdl
   if hard_reset_n = '0' and c64_ram_addr_o(15 downto 12) = x"8" and
      cold_start_done = '1' then
     c64_ram_data <= x"00";
   ```
   This hides CBM80 from the KERNAL during the reset window so the cart
   does *not* re-autostart. The mask is gated by `cold_start_done`
   (`handle_cold_start_proc`, line ~582) so that a *first* boot still
   sees the signature and autoboots a real cartridge. The MiSTer core
   does not expose the EXROM line on the right path to do this the
   "proper" way (via PLA), so the data-bus mask is the chosen workaround.
4. **The minimum reset pulse is 32 main-clock cycles.** Both upstream
   reset sources (M2M reset manager, sw_cartridge_wrapper) guarantee that.
   A cart-driven reset (`cart_reset_i`) is assumed to satisfy this — EF3
   pulses for 7 PHI2 ≫ 32 main-clock cycles.
5. **`prevent_reset` interlock** — `reset_core_n` is gated against
   `vdrives.cache_dirty` so a reset cannot drop in-flight disk writes.
   This is mentioned in §3 (vdrives) and is *separate* from the cart
   reset machinery, but the two must coexist.
6. **`cartridge_inst` resets on `not hard_reset_n`, not on `reset_core_n`**
   (`main.vhd:1103`). Soft resets must *not* clear the cartridge state
   machine, otherwise `sw_cartridge_wrapper`'s soft reset (used to make
   the C64 re-enter the cart after a `.crt` mount) would itself wipe the
   `cartridge.vhd` `bank_lo/hi/exrom/game` registers. See the comment at
   `main.vhd:1095-1099`.
7. **Unloading a `.crt` (Space on `CRT:` in the OSM, issue #153).** CSR
   status "idle" means "no cartridge": `sw_cartridge_csr.vhd` turns it into
   `req_eject`, and `crt_parser.vhd` then reports id 0, EXROM/GAME `$FF` and
   size 0 (the power-on values) whenever it is idle, already in the clock
   cycle in which the parse status turns "idle". The statuses "loading" and
   "error" keep the current cartridge, as before; `LOAD_IMAGE` sets
   "loading" only after `PREP_LOAD_IMAGE` accepted a file, so a rejected
   file (for example a `.crt` that is too large) leaves the loaded one
   untouched. The Shell side is `UNLOAD_CRTROM` (`m2m-rom.asm`) +
   `CRTROM_M_UNLD` (`crts-and-roms.asm`): in "Simulate cartridge" mode it
   asserts the soft reset (`M2M$CSR_RESET`), checks the virtual drives for
   unsaved data (if there is any, `prevent_reset` swallows the reset, so it
   releases it and ignores the key), lets the parser go idle and releases
   the reset via `RESET_CORE`, so `cart_soft_reset` re-initializes
   `cartridge_inst` with id 0 (an eject *without* that reset would leave
   e.g. the EasyFlash RAM at `$DF00` visible). `cartridge.vhd` clears
   `roml_we_o` on that re-initialization (before, a Super Snapshot V5 left
   its RAM mapped over ROML, so the next `.crt` did not start). In "Use
   hardware slot" mode there is no reset; switching back to "Simulate
   cartridge" resets anyway (`OSM_SEL_POST`).

When debugging "cart doesn't autostart", "cart can't be exited via reset",
"cart comes back after unloading" or "EF3 menu does nothing": work through
this list before doing anything else.

### 4.7 Cross-reference

- §3 — overall architecture / `mega65.vhd` glue (where `C_MENU_SIM_CRT`
  / `C_MENU_SIM_REU` are wired into the OSM and into `c64_exp_port_mode`).
- §3 (MiSTer core deep-dive) — `fpga64_buslogic.vhd` is what actually
  implements PLA-style address decoding from EXROM/GAME/ROML/ROMH and
  is *not* per-cart-type; the per-cart-type logic is entirely above
  the core in `cartridge.vhd`.
- §6 — board deltas; this is where "no SDRAM on R3" matters.
- §9 (debugging table) — fast lookup by symptom.

---

## 5. Build & development workflow

(See `doc/developer.md` for the canonical version.)

```bash
git clone https://github.com/MJoergen/C64MEGA65.git
cd C64MEGA65
git submodule update --init --recursive

# 1) QNICE toolchain (one-time; produces M2M/QNICE/monitor/monitor.rom)
cd M2M/QNICE/tools && ./make-toolchain.sh && cd ../../..

# 2) Build the Shell ROM whenever you change CORE/m2m-rom/*.asm or M2M/rom/*.asm
cd CORE/m2m-rom && ./make_rom.sh && cd ../..
# Output: CORE/m2m-rom/m2m-rom.rom (firmware, read by qnice.vhd at synthesis)
#     and CORE/m2m-rom/m2m-strings.rom (string ROM, read by qnice_wrapper.vhd).
#     The last two lines report how full both are:
#     "String ROM: N/16384 characters in M strings." and "Shell ROM: N/28672 words."

# 3) Build the bitstream. The per-revision CORE-R{3,4,5,6}.xpr Vivado projects
#    are the SINGLE SOURCE OF TRUTH: file list, target part, synthesis +
#    implementation strategy and XDC order all live in the .xpr. Two ways in,
#    same result and same output location:
#
#    a) IDE (interactive): open CORE/CORE-R6.xpr in Vivado, then
#       Run Synthesis → Run Implementation → Generate Bitstream.
#    b) Command line / overnight (headless, reads the very same .xpr):
cd CORE
source /opt/Xilinx/2025.1/Vivado/settings64.sh   # or wherever Vivado is
./build_all.sh                 # all boards; or a subset, e.g. ./build_all.sh R6
#    (a board that only just misses timing is re-rolled afterwards,
#    see doc/timing_closure.md; --no-reroll skips that, --help lists options)
#    One board standalone, optionally with an ILA for hardware debug:
vivado -mode batch -source build_bitstream.tcl -tclargs R6 4         # release
vivado -mode batch -source build_bitstream.tcl -tclargs R6 4 debug   # + ILA (debug.tcl)
cd ..

# 4) Flash / load
#    Bitstreams land in CORE/CORE-R{rev}.runs/impl_1/mega65_r{rev}.bit — IDE
#    and command line alike — which is where load_bitstream.sh and
#    make_release.py look for them.
#    JTAG dev loop:   ./CORE/load_bitstream.sh          (wraps m65 -q, mega65-tools)
#    Distribution:    python3 make_release.py           (wraps bit2core into .cor)
```

**Per-revision Vivado projects:**
`CORE/CORE-R{3,4,5,6}.xpr` — synth/impl/bit runs are kept under
`CORE/CORE-R{3,4,5,6}.{cache,hw,runs,sim}/`. Don't accidentally edit the
generated dirs; Vivado regenerates them. `build_all.sh` /
`build_bitstream.tcl` build straight from these `.xpr` files (project mode),
so a command-line build never drifts from what the IDE produces — the `.xpr`
is the only place the file list and build strategy are defined. The one
exception is the **timing re-roll**: a board whose build only just missed
timing (the HyperRAM RWDS hold knife-edge of issue #224) is implemented again
by `reroll_bitstream.tcl` from that build's checkpoints with other placer and
router directives; the winner replaces `mega65_r?.bit` and
`mega65_r?_reroll.txt` records it (see `doc/timing_closure.md`). The re-roll
needs the post-route `phys_opt_design` checkpoint, so keep all four `.xpr` on
the same strategy, `Performance_ExplorePostRoutePhysOpt`. The `CORE.xdc`
sign-off gates live in `signoff_gates.tcl`, shared by `build_bitstream.tcl`
and `reroll_bitstream.tcl`; the same file checks the bus skew constraints
(`signoff_bus_skew`: a violation shows neither in WNS nor in WHS). `debug.tcl` is the stock Xilinx ILA-insertion
helper, invoked only by the `debug` build mode.

**Config file (saves user menu choices to SD):**
The framework cannot grow files on FAT32. Generate a correctly-sized
`/c64/c64mega65-<version>.cfg` file with
`M2M/tools/make_config.sh c64mega65-<version>.cfg auto`, where `<version>`
matches the `CORE_VERSION` constant in `CORE/vhdl/config.vhd` (size must
match `OPTM_SIZE` + `OPTM_FLAGS` from `config.vhd`). The version suffix on the
filename was introduced in V6 (issue #182), and a `.cfg` extension was added in
V6 (issue #239), so multiple core versions can keep their settings side by side
on the same SD card; `CFG_FILE` in `config.vhd`
derives the full path from `CORE_VERSION`.

**Debug console:** JTAG cable + serial 115200 8N1; press
<kbd>Run/Stop</kbd>+<kbd>Cursor Up</kbd>+<kbd>Help</kbd> to get the QNICE
interactive console. Set `QNICE_FIRMWARE := QNICE_FIRMWARE_MONITOR` in
`CORE/vhdl/globals.vhd` to load Shell into RAM via M/L instead of synthesizing
it as ROM.

---

## 6. Where C64MEGA65 differs from upstream MiSTer (gotchas)

These are documented in `doc/developer.md` and in code comments — but
internalize them before debugging anything visual or timing-related:

1. **PLL accuracy.** Xilinx MMCMs can't synthesize MiSTer's exact 31.527954
   MHz; we use 31.527778 MHz (≈6 ppm off) in PAL and the exact 32.727273 MHz
   in NTSC. For dynamic flicker-free we use two clocks per standard and
   switch between them: four permanently running MMCMs in `clk.vhd` instead
   of MiSTer's PLL reprogramming. A PAL/NTSC change soft-resets the C64
   (`mode_change_reset_proc` in `main.vhd`) so the KERNAL re-detects the
   region.
2. **Keyboard.** MEGA65 has a real keyboard, not PS/2. `keyboard.vhd`
   replaces `fpga64_keyboard.vhd` and feeds CIA1 directly.
3. **PHI2 to expansion port.** Added on top of MiSTer's `fpga64_sid_iec`;
   timing is fragile because real cartridges sample it.
4. **PLA.** MiSTer fuses PLA + ROMs + memmap into `fpga64_buslogic.vhd`. We
   bug-fixed it to match the documented PLA truth tables (see `doc/PLA.md`).
5. **Software cartridges (.crt).** MiSTer executes from SDRAM. We can't —
   HyperRAM contention from ascal is too high. Solution: BRAM bank cache,
   DMA-pause the CPU during bank fills (`crt_cacher.vhd`,
   `sw_cartridge_wrapper.vhd`).
6. **Reset semantics.** See main.vhd `RESET SEMANTICS` block. Soft vs hard,
   minimum-32-cycle pulse, prevent_reset interlock with vdrives.
7. **VIC-II.** Carries Videodr0me's "Fix 1" (NTSC sprite timing, BA for a
   late sprite 0), which MiSTer master does not have yet (section 3.10.4,
   `doc/dev-vic/STATUS.md`).
8. **RAM under the CPU port.** A CPU write to `$0000`/`$0001` stores the byte
   of the VIC-II's fetch instead of the CPU's byte (section 3.10.1), which
   MiSTer master does not do yet (pull request 241 there,
   `doc/dev-cpuport/STATUS.md`).

---

## 7. Coding conventions

- **VHDL** for almost everything; some Verilog/SystemVerilog from MiSTer
  (`reu.v`, `mos6526.v`, `c64.sv`, `rtcF83.sv`, `cartridge.v`). Don't rewrite
  upstream Verilog without a reason.
- **Style:** mixed within the repo; **match the surrounding file** (per
  CONTRIBUTING.md). Signals `lower_snake_case_with_io_suffix`: `_i` input,
  `_o` output, `_io` bidir, `_n` low-active, `_oe` output-enable.
- **American English** in comments and identifiers (color, behavior, …).
- **Branches:** PRs target `develop`. `master` ≈ latest release. Long-lived
  feature work goes on `dev-*` / `develop-*` branches and *may* be broken.
- **License:** GPL v3. New contributions must also be GPL v3.

### `tests/README.md` is an append-only per-version log

`tests/README.md` is not a current testing checklist — it is a **historical
regression-test record**, one section per shipped version, newest at the top
(Setext-style headers: `Version X - <date>` underlined with `-----`). Each
`Version X` block records what was tested for that specific release: the
bullets, tables, and procedures inside it describe the state of the OSM /
menu / features **as they existed when that version shipped**, not as they
exist today.

Consequences for agents:

- **Do not edit past `Version X` sections** to reflect renamed or removed
  menu items, new feature names, etc. — even when the rename is correct
  in the current codebase. A bullet like `* CRT emulation` inside the
  `Version 5.2` block is a true statement about V5.2 testing and must
  stay verbatim. Rewriting it falsifies the historical record.
- **For unreleased work (the version currently in development), prepend
  a new section at the top** of the file: `Version X.Y - TBD` underlined
  with `-----`, immediately after the intro paragraph and before the most
  recent shipped version. Put `@TODO` bullets there describing what needs
  to be tested or what the V5.x procedure should become in V(X.Y).
- Once the new version actually ships, the `TBD` becomes a real date and
  the `@TODO`s become concrete tested-or-not entries; from that point on
  it joins the historical record and is no longer edited.

The same append-only-newest-on-top convention is used by
`M2M/video_filters/README.md` (V2.1.0 above V1.0.0).

### Message strings live in the string ROM

A string costs one word per character and the firmware ROM has only 28672 words (`0x0000` to `0x6FFF`), so message strings are stored in a separate block RAM, the **string ROM**: QNICE device `M2M$STRROM` = `0x0007`, instance `i_strrom` in `M2M/vhdl/qnice_wrapper.vhd`, 16384 characters. `M2M/rom/strrom.asm` describes the concept. `M2M/tools/asm_strrom.sh`, called by `make_rom.sh`, moves the strings at build time and prints `String ROM: N/16384 characters in M strings.`

- Everything between the comment lines `;STRROM_BEGIN` and `;STRROM_END` goes into the string ROM. Such sections exist in `M2M/rom/strings.asm`, `M2M/rom/menu.asm`, `M2M/rom/monitor/qmon_m2m.asm` and `CORE/m2m-rom/m2m-rom.asm`. Only labels, `.ASCII_W` and `.ASCII_P` lines and comments are allowed there, and the last line needs to be an `.ASCII_W`. The build stops with an error otherwise.
- The label of such a string is a **handle** and not a pointer: it is the address of a table word that holds the position of the string in the string ROM. A handle can be passed to `SYSCALL(puts, 1)`, `LOG_STR`, `SCR$PRINTSTR`, `SCR$PRINTSTRXY`, `FATAL` and `FATAL_IDX`, and a callback can return one as its message (`PREP_LOAD_IMAGE`, `CUSTOM_MSG`, `PREP_START`), because the Shell prints these messages with the routines above.
- Everything else needs a pointer to characters: the string functions of the QNICE Monitor (`strlen`, `strcpy`, `strcmp`, `strstr`, ...), `M2M$CHK_EXT`, `M2M$RPL_S`, `OPTM_LIVE_TEXT`, and all code that reads a string with `@Rx` or calculates with its address. Such a string stays outside of the markers and therefore in the firmware ROM. Code that needs to read a string ROM string itself brackets the access with `STRROM$OPEN` and `STRROM$CLOSE`.
- A new string that is only printed belongs between the markers; a string that is processed belongs outside. `python3 M2M/rom/tests/strrom_test.py` checks the generated string ROM and every use of every handle: a use that it does not know fails the test. `python3 M2M/rom/tests/strrom_sim_test.py` simulates the hardware path with GHDL.
- The string ROM is used in release builds only. When `RELEASE` is not defined (firmware in RAM, the Monitor of QNICE in ROM) and in the emulator testbeds, the markers are plain comments and all strings are ordinary strings.

### Register bank depth

`INCRB` selects the next register bank (fresh `R0` to `R7`), `DECRB` the previous one; `SYSCALL(enter, 1)` and `SYSCALL(leave, 1)` do it twice. Every routine on a call chain that uses one of these frames therefore costs one or two bank levels, and the CPU of this core has 64 banks (`SHADOW_REGFILE_SIZE` in `M2M/vhdl/QNICE/qnice_globals.vhd`). The deepest chain of the Shell reaches level 41: `MAIN_LOOP`, the keyboard shortcut code that runs the menu invisibly (`SC$MAIN`, `SC_KEY`, `SC$SESSION`, `HELP_MENU`, `SC$IN_SESSION`, `SC$PRESS_IN`), `OPTM_RUN`, `OPTM_CB_SEL`, `HANDLE_MOUNTING`, `SELECT_FILE`, `DIRBROWSE_READ` and then eight routines of the FAT32 and math libraries of the Monitor.

- A level beyond the last bank is not an error on the hardware: the bank number wraps around, and the registers of the outermost routines are silently overwritten. The symptoms show up later and elsewhere.
- No emulator testbed can notice it (256 banks), and the GHDL simulations of the firmware tests do not run the deep chains.
- `python3 M2M/rom/tests/bankdepth_test.py` computes the deepest chain from the sources (static analysis of the call graph, a few seconds) and fails when fewer than 8 banks are left, when a routine returns at another level than it was entered, or when it finds an indirect call that its table `INDIRECT` does not know. Run it after every change that adds a routine to a call chain of the Shell or changes a frame; `--report` prints the chains hop by hop.
- When you add a routine to a deep chain, prefer a plain `INCRB` / `DECRB` frame (or no frame at all) over `SYSCALL(enter, 1)` / `SYSCALL(leave, 1)` if the routine does not need `R8` to `R12` saved.

### QNICE assembler is multi-pass — include order does not matter

`qasm` (the QNICE assembler used by `M2M/QNICE/assembler/asm` and invoked
from `CORE/m2m-rom/make_rom.sh`) resolves labels across multiple passes.
You can `#include` filter blobs, data tables, helpers, or callbacks **in
any order** — a forward reference from a `.DW` row to a `HDMI_FLT_TABLE`
that is `#include`d later in the same file (or in a different `#include`d
file altogether) resolves cleanly. Do not waste effort re-ordering
`#include` lines for "label visibility" — the only reason to reorder is
readability. Cross-file forward references between
`M2M/rom/{tools,filters,gencfg,shell}.asm` and
`CORE/m2m-rom/m2m-rom.asm` work the same way.

### No apostrophes in QNICE assembly comments

The `asm` wrapper script pipes every `.asm` source through the **C
preprocessor** before handing it to `qasm`. An unpaired `'` inside a
comment — `caller's`, `Tatham's`, `MiSTer's` — is treated as an
unterminated character constant and produces a
`missing terminating ' character [-Winvalid-pp-token]` warning per
occurrence. The build output is unaffected, but the logs drown in noise.

Write comments apostrophe-free: rephrase possessives ("preserve R9 of the
caller" instead of "preserve caller's R9"). The same applies to unpaired
`"` quotes in comments; paired quotes (as in `.ASCII_W "text"`) are fine.

### Verify QNICE code in the emulator — write testbeds, run them headlessly

Do not stop at "it assembles." QNICE assembly in this repo can be executed
and verified on the spot — no hardware, no Vivado — via the emulator's
headless batch mode. Any non-trivial change to Shell logic (sorting,
parsing, string handling, data structures) should come with an emulator run
that proves the behavior.

One-time setup per machine — the QNICE submodule tracks prebuilt **Linux**
binaries, so on macOS rebuild them (a submodule checkout reverts this):

```bash
cc M2M/QNICE/assembler/qasm.c -o M2M/QNICE/assembler/qasm
cc M2M/QNICE/assembler/qasm2rom.c -o M2M/QNICE/assembler/qasm2rom -std=c99
( cd M2M/QNICE/emulator && bash make.bash )
```

Assemble and run a test program:

```bash
( cd M2M/rom/tests && ../../QNICE/assembler/asm llist_test.asm )
M2M/QNICE/emulator/qnice -b 0x8000 \
    M2M/QNICE/monitor/monitor.out M2M/rom/tests/llist_test.out < /dev/null
```

`-b` loads the listed `.out` files, sets SP the way the monitor cold start
does, sets PC to the (hex) entry address and runs until `HALT`, an error,
CTRL-C, or stdin EOF — exit codes 0 / 1 / 130. Programs that use
`SYSCALL`s need `monitor.out` loaded alongside, as shown. Gotchas:

- If `qnice -h` does not mention `-b`, the emulator binary is stale —
  rebuild it from the current sources (see above).
- The emulator has 256 register banks, the hardware 64: a testbed cannot
  notice that the firmware nests too deep (see "Register bank depth" below).
- SD card tests: `-a <image>` attaches a raw disk image. A block access at
  or beyond its end fails like on the hardware (error `0x2704` for a read),
  and the environment variable `QNICE_SD_LOG` names a file that receives one
  line per block access. `M2M/QNICE/test_programs/fat32_chain.py` shows how
  to build FAT32 images in Python and judge a run by that log.
- A runaway program that never reads stdin spins forever: wrap emulator
  calls in a timeout (macOS has no `timeout(1)`; use a python
  `subprocess(..., timeout=...)` wrapper).
- In the interactive `Q>` shell, `RUN` does **not** set SP (do
  `SET R13 0xFEEB` first or the first `RSUB` pushes into the IO area) and
  bare numbers parse as *decimal* (`RUN 0x8000`, never `RUN 8000`).
  Batch mode gets both right automatically.

Write standalone testbeds in the style of `M2M/rom/tests/llist_test.asm` and
`M2M/rom/tests/dirbrowse_test.asm`: `.ORG 0x8000`, `#include` the module under
test, feed it fixed test data, print results via `SYSCALL(puts/puthex)`,
end with `SYSCALL(exit, 1)`. Then validate the captured stdout with a
script instead of eyeballing it — the llist testbed prints 500 strings
unsorted/ascending/descending and a python checker asserts sortedness,
multiset equality, and that descending is the exact reverse of ascending
(which proves the doubly-linked PREV chain). Precedent: the V6 mergesort
rewrite of `llist.asm` shipped with exactly this loop, and the testbed
caught a real memory-layout bug (heap trampling a variable) before any
hardware saw the code.

### Which tests to run: by scope and cost, not all of them

The repo has more than 30 test suites. Run together they take hours: the
firmware group about 5 to 10 minutes, the VHDL benches with their quick
sets about 1 to 1.5 hours, and the complete sets plus the regression of
the internal 1581 several more hours. Most of that time buys nothing for a
given change, so pick the suites with the two tables below. This is a
guideline, not a gate: run more when you have a reason (a change whose
reach you cannot bound, a shared building block, a release candidate),
and say in the report what you ran, what you skipped and why.

**Cost tiers** (wall time on the 8-core development machine, `JOBS=2`;
the numbers are in the README or the header of each runner):

| Tier | Wall time | Suites | Rule |
|---|---|---|---|
| 1 | up to about 2 min | every firmware test except the three below, `bankdepth_test.py`, `make_rom.sh`, the FAT32 tests of QNICE (`M2M/QNICE/test_programs/fat32_*.py`); `tb_hdmi_raw_menu`, `tb_capslock`, `tb_stereo_mix`, `tb_shortcuts`, `tb_drive_led`, `tb_crt_eject`, `tb_ntsc`, `tb_vic_timing`, `doc/dev-hdmi-raw/tools/old_modes_diff.sh` (about 30 s); `tb_physical_1581_mfm_decoder`, `tb_physical_1581_diag`, `tb_fdc1772_physical.sv +only26`; `tb_joyports --quick --no-mutants` (72 s at 6 jobs); `tb_cartport` (seconds), `tb_cartsel` (`default` about 1 min, `full` about 2 min), `tb_idun` (`default` about 1.5 min), `tb_ef3reset` (`all` 20 s at 4 jobs; needs `EF3_SRC`) | run freely when the scope matches |
| 2 | 2 to 15 min | `strrom_sim_test.py`, `crt_unload_test.py`, `browser_scroll_test.py` (3 to 10 min with 5 jobs); `tb_crt_cacher`, `tb_actionreplay` (`quick` 6 min, `all` 15 min at 6 jobs, `negative` 17 min; needs the cartridge image, `AR_CRT`), the replay of `doc/dev-actionreplay/tools/` (about 3 min per log; needs recordings made with a patched VICE), `tb_hdmi_raw_clock`, `tb_hdmi_raw_wiring` (`all`), the `quick` sets of `tb_hdmi_genlock` and `tb_hdmi_raw`, `tb_turbo`, `tb_paddles`, `tb_joyports` (`--quick` 400 s, complete 471 s at 6 jobs), `tb_cpuport` (`quick` about 10 min, complete about 15 min at 6 jobs on an idle machine); single jobs of the 1581 regression; `mutants_diag.py` (about 10 min), `run_flux_benches.sh` (12 to 25 min), `tb_fdc1772_physical.sv +only25`, `tb_fdc1772_image_golden.sv`, the genuine-ROM proofs `run_257_proofs.py`, `run_proofs.py` and `run_write_proofs.py` (a few minutes each); `tb_vicdma` (about 4 min; once more with `EXTRA=-gNTSC=1` for NTSC), `tb_recirq` (`default`, `controls`, `release`, `turbo` and `variants` a few minutes each, `a24x2` about 7 min), `tb_cartquiet` (all scenarios; the random one alone about 15 min, 1.5 min at 4 jobs on a fast machine), `tb_idun all` with its mutants (3 to 6 min), the mutant runners `mutants_cartport.py`, `mutants_cartquiet.py` and `mutants_cartsel.py` of the Expansion Port (minutes each; `mutants_cartsel.py` 7 min at 4 jobs) | only when the change is in the scope of the suite |
| 3 | 30 min to hours | `tb_vic_timing/mutants.py` (about 25 min), `tb_amiga_mouse all`, `tb_hdmi_genlock all`, `tb_hdmi_raw full`, `tb_hdmi_raw_wiring mutants`, the whole 1581 regression (`doc/dev-fdd/tools/README.md`), `run_tb_media_contract.sh` (31 mutants, about 40 min), `mutants_mfm_decoder.py` (about 70 min), `mutants_fdc1772.py` (about 47 min), `tb_fdc1772_physical.sv` complete (16 to 33 min; with `+long` more than an hour), the ROM matrix `doc/dev-fdd/tools/part_e/mfcwt_74/run_matrix.sh` (1.2 core hours) | once, at the end of a change to the subject of the bench itself; iterate with the quick set or single jobs; tell the user before you start one |

**Scope** (what a change has to touch for a suite to be worth running):

| Changed | Suites |
|---|---|
| any Shell or Monitor code (`M2M/rom/`, `CORE/m2m-rom/`, the QNICE monitor) | `make_rom.sh`, `bankdepth_test.py`, `strrom_test.py`, plus the tests of the area: menu (`menu.asm`, `menu_struct.asm`, menu parts of `options.asm`) → `menu_test.py run`; settings saving and loading, invisible settings → `rosm_save_test.py`, `cfm_test.py`, `config_file_test.py`; summaries → `summary_test.py`; shortcuts, mounting, `<Saving>`, hidden redraw → `shortcuts_test.py`, `next_disk_test.py`, `mount_reject_test.py`, `saving_text_test.py`, `hidden_redraw_test.py`; key repeat of cursor up/down (`keyboard.asm`, a new caller of `KEYB$SCAN`) → `keyrepeat_test.py`; what the file browser draws and how it scrolls (`selectfile.asm`, `screen.asm`, `llist.asm`, the read path of the video RAM in `qnice_wrapper.vhd`) → `browser_scroll_test.py`; ROM and CRT loading → `jiffy_test.py`, `crt_unload_test.py`; warning windows and everything in `OSM_SEL_PRE`, `OSM_SEL_POST` and `OPTM_CB_SEL` → `warnings_test.py`. The whole firmware group is cheap enough to run in one go before a commit |
| `strrom.asm`, `asm_strrom.sh`, the string ROM in `qnice_wrapper.vhd`, `IO$PUTS`, `LOG_STR`, `SCR$PRINTSTR` | `strrom_tool_test.py`, `strrom_sim_test.py`; for `SCR$PRINTSTR` also `help_test.py` (`_WHS_TITLE` follows its rules for new lines) |
| the FAT32 or SD card library of the QNICE Monitor (`M2M/QNICE/monitor/fat32_library.asm`, `sd_library.asm`), the SD card of the emulator (`M2M/QNICE/emulator/sd.c`) | `M2M/QNICE/test_programs/fat32_chain.py` (about 15 s), `fat32_lba.py`, `fat32_multiwrite.py`, plus the firmware group (the Shell contains the Monitor) |
| help pages (`HELP_*` in `config.vhd`, `_WHS_TITLE` in `whs.asm`) | `help_test.py` |
| menu definition (`config.vhd` `OPTM_*`, `C_MENU_*` in `mega65.vhd`) | `menu_test.py verify` and `run`, `help_test.py`, `tb_hdmi_raw_menu`; a setting that a warning window depends on (see `_WRN_STATE`) → `warnings_test.py` |
| simulated cartridges (`crt_*.vhd`, `sw_cartridge_*.vhd`, `cartridge.vhd`) | `tb_crt_cacher`, `tb_crt_eject`; for the Action Replay (case 1 of `cartridge.vhd`) and for `cpu_data_in_proc`, `crt_we_o`, `crt_ioe_we_o`, `crt_iof_we_o` and `crt_ar_ram` in `main.vhd`: `tb_actionreplay` (`quick` while iterating, `all` and `negative` once), and the replay of `doc/dev-actionreplay/tools/` when a load from a drive matters. `cpu_data_in_proc` is also spliced by the benches of the hardware cartridge port (next rows): a new signal in it needs a tie-off in their generators |
| clocks, NTSC, mode-change reset (`clk.vhd`, `video_modes_pkg.vhd`, `hr_core_speed`, `mode_change_reset_proc`) | `tb_ntsc`, which has four runners: `run.sh` (raster of the real VIC-II, dividers), `run_w1.sh` (clocks, `hr_core_speed`), `run_w2.sh` (video: `modes` and `py` for the mode records and the clock tables of the modes; its other parts are in the HDMI row below), `run_w3.sh` (mode-change reset) |
| VIC-II (`video_vicII_656x.vhd`) | `tb_vic_timing`, `tb_ntsc` |
| the data of the RAM writes of the core and the port of the CPU (`ramDout`, `lastVicDi` in `fpga64_sid_iec.vhd`, `cpu_6510.vhd`) | `tb_cpuport` (`quick` while iterating), and `tb_turbo`: it checks the data of every RAM write, and `main.vhd` shows `ramDout` on the data lines of the cartridge port, which are in its per-clock traces |
| HDMI pipeline, genlock, raw modes (`hdmi_genlock.vhd`, `ascal.vhd`, `crop.vhd`, `digital_pipeline.vhd`, `av_pipeline.vhd`, `video_overlay.vhd`, `vga_osm.vhd`, `video_out_clock.vhd`, `vga_to_hdmi.vhd`) | the `tb_hdmi_raw*` and `tb_hdmi_genlock` benches; their complete sets only for a change to the genlock or the scaler. For the rectangle of the picture in the HDMI frame, the crop window and the place of the on-screen menu: `CORE/vhdl/test/tb_ntsc/run_w2.sh` (`window` pins `hmin/hmax/vmin/vmax` of all 16 modes with `Zoom-in` off and on, on the real `av_pipeline`; `crop`; `osm`) and `doc/dev-hdmi-raw/tools/old_modes_diff.sh` (the ten standard modes against the tree before the raw modes) |
| turbo (`cpu_cyc` and turbo decision in `fpga64_sid_iec.vhd`, `cs_turbo_eligible_o`, `turbo_smart_iec_detector_proc`) | `tb_turbo`; Caps Lock override → `tb_capslock`; for `cpu_deferred`, `exp_port_we` and the turbo decision next to `dma_req` also the benches of the hardware cartridge port in the next row |
| hardware cartridge port (`cart_output_pipeline_proc`, `cart_quiet_proc`, `cart_dma_ba_proc`, `cart_dotclk_shape_proc`, `handle_hardware_expansion_proc`, `exp_port_we` in `main.vhd`; `dma_grace` and `cpu_deferred` in `fpga64_sid_iec.vhd`) | `tb_cartport`, `tb_cartsel`, `tb_idun`; `tb_cartquiet`, `tb_ef3reset` for anything that acts in reset; `tb_vicdma`, `tb_recirq` for the DMA logic; `tb_turbo` for R/W and the data direction in turbo mode, and `tb_recirq/run.sh turbo` and `tb_vicdma` with `EXTRA="-gTURBO_MODE=2 -gTURBO_SPEED=2 -gCPU_LOOP=1"` for a DMA cartridge with the turbo on; the mutant runners `mutants_cartport.py` (`doc/fix-issue-259/tools/`), `mutants_cartquiet.py` (`doc/dev-kff2/tools/`), `mutants_cartsel.py` (`doc/dev-idun/tools/`) once at the end. The generators of these benches splice named pieces out of `main.vhd` and tie what they do not splice to a default: a new signal between the core and the port has to be added to their splice lists, or the benches test a port that does not exist |
| audio (`audio_*_proc` in `main.vhd`, `stereo_mix_decode_proc`) | `tb_stereo_mix` |
| keyboard shortcuts in VHDL (`keyboard.vhd`, `m2m_keyb.vhd`) | `tb_shortcuts`, `tb_capslock` |
| drive LED (`c1581_error_led.vhd`, `drive_led_*` in `main.vhd`) | `tb_drive_led` |
| joystick ports (`amiga_mouse.vhd`, `debouncer.vhd`, `mega_key_n_o`, the joystick outputs of `keyboard.vhd`) | `tb_joyports` (`--quick --no-mutants` while iterating), `tb_amiga_mouse` (quick parts while iterating), `doc/dev-input/issue266/run.sh` (the port switcher end to end with `keyboard.vhd`, about a minute) |
| paddles (`mouse_input.vhdl`, the paddle path in `qnice_wrapper.vhd` and `framework.vhd`) | `tb_paddles` |
| internal 1581 (`physical_1581/`, the `phys_mode` parts of `fdc1772.v`) | the single jobs of the regression that cover the changed unit; for the decoder `tb_physical_1581_mfm_decoder` (tier 1), `run_flux_benches.sh` on the recorded flux of `doc/dev-fdd/tools/part_e/format_stop` (tier 2) and `mutants_mfm_decoder.py` (tier 3); for READY `run_tb_media_contract.sh` (tier 3) and, for a change of the rule, the ROM matrix `run_matrix.sh` (tier 3); for the `phys_mode` parts of `fdc1772.v` `tb_fdc1772_physical.sv` (`+only25` tier 2, `+only26` tier 1, complete tier 3), `tb_fdc1772_image_golden.sv` (tier 2), `mutants_fdc1772.py` (tier 3) and the genuine-ROM proofs `run_proofs.py` and `run_write_proofs.py` (tier 2); for the diagnostic device `tb_physical_1581_diag` (tier 1) and `mutants_diag.py` (tier 2); the whole regression and `run_257_proofs.py` once at the end |
| documentation, comments, `VERSIONS.md`, `tests/README.md` | nothing; an `.asm` comment needs `make_rom.sh` at most |

Notes:

- **Compiling a file is not the same as testing it.** `main.vhd`,
  `mega65.vhd` and `framework.vhd` are compiled by many benches
  (`tb_ntsc`, `tb_turbo`, `tb_shortcuts`, `tb_stereo_mix`, `tb_drive_led`,
  `tb_capslock`, `tb_amiga_mouse`, ...), but each of them checks one
  subject. A change elsewhere in these files needs only the bench of its own
  subject, plus one cheap bench (for example `tb_capslock`) that shows that
  the file still analyzes and elaborates.
- **A pass stays valid.** If a suite passed on an earlier commit and the
  diff since then does not touch its scope, do not run it again, also not
  for a review or a merge of an unrelated change.
- **Quick first, complete once.** While iterating, use the quick set, a
  single scenario or a single job of a bench; the complete set and the
  mutants once, when the change is finished.
- **Several suites in a row:** `doc/dev-a22x3/tools/suites.py <step> <suite> ...`
  runs them with the clipboard shim and prints one line per suite with its
  wall time; its groups `fw`, `tb` and `all` exist for a release candidate,
  not for an everyday change. Its suite `tb_ntsc` runs `run.sh all` only:
  `run_w1.sh`, `run_w2.sh`, `run_w3.sh` and `old_modes_diff.sh` are not in it.
- Mind the CPU budget of the user: long runs share the machine with the
  work of the user and with other simulations.

## 8. Useful pointers

- User docs (authoritative for behavior): https://c64.mega65.org
- M2M wiki (parts WIP): https://github.com/sy2002/MiSTer2MEGA65/wiki
- QNICE-FPGA: https://github.com/sy2002/QNICE-FPGA and http://qnice-fpga.com/
- Upstream MiSTer C64: https://github.com/MiSTer-devel/C64_MiSTer
- MEGA65 project: https://mega65.org
- Issue tracker: https://github.com/MJoergen/C64MEGA65/issues
  (at-mention `@MJoergen`, `@sy2002`, `@paich64` for big changes)

---

## 9. When debugging — quick orientation

| Symptom area              | Files to look at first                                    |
| ------------------------- | --------------------------------------------------------- |
| HDMI tearing / flicker    | `clk.vhd`, `mega65.vhd` (hr_core_speed), `hdmi_flicker_free.vhd`, `ascal.vhd` |
| HDMI Raw mode: no picture, tear line, stutter, sound dropouts | `M2M/vhdl/av_pipeline/hdmi_genlock.vhd`, `digital_pipeline.vhd` (reference pulse, `htotal` multiplexer, CTS), `video_modes_pkg.vhd` (the `*_RAW` records), `video_out_clock.vhd` (tables `"1000"` to `"1010"`), `mega65.vhd` (`C_MENU_HDMI_RAW*`, `qnice_video_mode_o`), `doc/dev-hdmi-raw/` (tools `mmcm_tables.py`, `old_modes_diff.sh`, `loop_model.py`, `clock_search.py`), benches in `CORE/vhdl/test/`: `tb_hdmi_genlock` (the entity against a cycle-exact model of the scaler's timing, all four raw timings, mutants), `tb_hdmi_raw` (the real `ascal.vhd` with crop and genlock: no tear, one core frame per HDMI frame, distances; nvc if installed), `tb_hdmi_raw_wiring` (the real `digital_pipeline` with the real genlock: reference pulse, multiplexer, mode changes), `tb_hdmi_raw_clock` (DRP sequences of `video_out_clock`, CTS), `tb_hdmi_raw_menu` (truth table of the two decoders in `mega65.vhd`). No picture on one display but a picture on another: the display does not accept the rate (a picture in 576p/480p but not in 720p: most likely the display minds the stretched back porch lines of 720p). A tear line that comes back, or a search that takes longer than 7 s after a change: the genlock does not lock (`locked_o`). The measured pixel clock is at `M2M$SYS_HDMI` (`0x0011`) offsets 3 and 4 |
| NTSC / PAL switch         | `clk.vhd` (four MMCMs, mux tree), `mega65.vhd` (`hr_core_speed`, `qnice_video_mode_o`), `main.vhd` (`mode_change_reset_proc`), `video_modes_pkg.vhd`, `doc/ntsc.md` |
| VIC-II cycle timing, BA, sprite fetches (a raster split or a sprite multiplexer glitches, a status bar jumps, the CPU stops a cycle too early or too late) | `video_vicII_656x.vhd` (`vicStateMachine`, the `baSprite*` logic, `ba_dma`, `cycleLast`), `fpga64_sid_iec.vhd` (the clock enables; the CPU samples BA at the end of `CYCLE_VIC3`; `ba_dma` grants the CPU half to an active DMA master), `doc/dev-vic/STATUS.md` (cycle table, known differences to VICE); bench `CORE/vhdl/test/tb_vic_timing/` (`run.sh`, `run.sh diff` against another VIC-II file, `mutants.py`) |
| A program that tests whether it runs on a real C64 refuses to start (Emu-Fuxx0r), or the RAM cells `$0000`/`$0001` hold unexpected bytes when the VIC-II displays them or an REU reads them | `fpga64_sid_iec.vhd` (`ramDout`: a CPU write to the port of the 6510 stores `lastVicDi`, the byte of the VIC-II's fetch of that cycle, in the RAM cell underneath; the CPU itself never reads these cells), `tests/cpu-port/` (the two test programs of VICE, for the hardware), bench `CORE/vhdl/test/tb_cpuport/`, `doc/dev-cpuport/STATUS.md` (sources, what changes at the cartridge port, known differences to a real C64) |
| Turbo mode (C128 / Smart) | `fpga64_sid_iec.vhd` `cpu_cyc` (turbo slots, clean-cycle rule for hardware carts) and the turbo decision (`turbo_m`, `cs_io`, `dma_req`), `fpga64_buslogic.vhd` `cs_turbo_eligible_o`, `main.vhd` `turbo_smart_iec_detector_proc`, `mega65.vhd` (`c64_turbo_mode`, `c64_turbo_speed`; the Caps Lock override `main_kb_capslock_n_i`, issue #261), `M2M/vhdl/m2m_keyb.vhd` (`capslock_n_o`), `doc/dev-turbo/`, benches `CORE/vhdl/test/tb_turbo/` and `CORE/vhdl/test/tb_capslock/` |
| VGA / scandoubler / CSYNC | `analog_pipeline.vhd`, `vga_controller.vhd`               |
| Audio volume / Stereo Mix | `main.vhd` (`audio_processing_proc` → `audio_stereo_mix_proc` → `audio_volume_proc`, `C_VOL_LUT`), `mega65.vhd` (`volume_decode_proc` and `stereo_mix_decode_proc` for `main_stereo_mix`, issue #247: both are registers that hold their value while no bit of their radio group is set, because the Shell writes the menu bits one at a time), `SUBMENU_SUMMARY` in `CORE/m2m-rom/m2m-rom.asm` (the `Volume: %s` line), bench `CORE/vhdl/test/tb_stereo_mix/`, `M2M/rom/tests/summary_test.py`. M2M's own MiSTer mixer (`av_pipeline.vhd` → `audio_out.v`, `audio_mix` in `globals.vhd`) is only heard while "Audio improvements" is on (`select_or_mute_audio` bypasses it otherwise): keep `audio_mix` at `"00"` |
| OSM rendering / scaling   | `vga_osm.vhd`, `video_overlay.vhd`, `vga_recover_counters.vhd` |
| Menu items / labels       | `CORE/vhdl/config.vhd` (OPTM_ITEMS, OPTM_GROUPS, WHS)     |
| Menu wiring → core        | `mega65.vhd` `C_MENU_*` constants → `main_osm_control_i`  |
| Disk mount / vdrive       | `vdrives.vhd`, `M2M/rom/vdrives.asm`, `iec_drive/`        |
| Internal 1581 (the MEGA65's floppy drive as a 1581) | `CORE/vhdl/physical_1581/` (start with the header of `physical_1581_controller.vhd`), the `phys_mode` parts of `fdc1772.v`, `doc/the_1581_book.md`, `doc/dev-fdd/` (specs, records, genuine-ROM emulator `rom_emu/`). There is no instrument on the floppy bus: the diagnostic device (`doc/1581_dd_debug_device.md`, `physical_1581_diag.vhd`, map v10) is the only view into the hardware, so ask for its dump with every hardware report (`MD 7000 703F`, `MD 7040 707F`, `MD 7080 70A5`; decoder: `doc/dev-fdd/tools/diag_dump_decode.py`; bench `tb_physical_1581_diag`, mutants `doc/dev-fdd/tools/regression/mutants_diag.py`). The records of the hardware tests of issue #257: `doc/dev-fdd/ISSUE257.md` (WIP-V6-A25), `doc/dev-fdd/ISSUE257-PART-E.md` and `doc/dev-fdd/ISSUE257-PART-E-FIXES.md` (WIP-V6-A28). The simulation regression of the folder takes hours; `doc/dev-fdd/tools/README.md` has the job queue that runs and judges it |
| Internal 1581 answers `74, DRIVE NOT READY` although a disk is in the drive | READY (`media_ready` in `physical_1581_controller.vhd`): the 1581 ROM examines it 0.80 to 0.83 s after it switched the motor on and does not retry, and READY needs the first index pulse; `SPINUP_MAX_MS` of the diagnostic device shows the margin. READY falls after 500 ms of settled time without an index edge; for a `74` inside or right after a recalibration see the next row. `doc/dev-fdd/ISSUE257.md`, proofs I1 to I6 of `doc/dev-fdd/rom_emu/run_257_proofs.py`, bench `tb_physical_1581_media_contract` |
| Internal 1581: `74, DRIVE NOT READY` right after `UI`, after a recalibration (Restore and Seek: power-on, `UI`, `UJ`, the bump after two failed retries) or with a fast-loader bus (JiffyDOS) | READY while the head moves: `media_ready` in `physical_1581_controller.vhd` counts its 500 ms only in settled time (step engine idle and `head_settled`), because a mechanism may withhold its index pulses while it steps; with the time of the steps counted, READY fell inside the recalibration, and a fast bus brings the next exam before it is back. Instruments: `IDX_GAP_MAX_MS` (`0xA2`: about 200 when every index pulse arrives; 2 to 5 revolutions, about 400 to 1000, after a recalibration at 6 ms per step when the mechanism withholds them, model `doc/dev-fdd/tools/idx_gap_model.py`; `CNT_RDY_STALE` and `CNT_CHANGE` tell a disk change apart; only a power cycle or a long press of the reset button clears it), `CNT_RDY_STALE` (`0xA3`: falls by the 500 ms rule, 0 while a disk is in the drive). Bench `tb_physical_1581_media_contract` (`run_tb_media_contract.sh`, 31 mutants; the mechanism model's option `G_IDX_HIDE`); the genuine ROM with both READY rules and a hiding mechanism: `doc/dev-fdd/tools/part_e/mfcwt_74/` (`h257.py`, `exp8_matrix.py`, `exp9_seek.py`, `run_matrix.sh`, `exp10_scenarios.py` for power-on, `UJ`, the bump, a seek with a write and a disk pulled during a seek); `doc/dev-fdd/ISSUE257-PART-E.md` section 2, `doc/dev-fdd/ISSUE257-PART-E-FIXES.md` section 1 |
| Internal 1581: the head is short of its cylinder after a long seek (the Read Address after a recalibration finds 37 where the track register says 39, then two more steps), or seeks sound too fast | the step rate in `fdc1772.v` (`phys_rate_cnt`, `phys_rate_ticks`): a physical Type I command paces its steps by its rate bits, 6 ms for the 1581 ROM, with the acknowledge of the controller's step engine (3.03 ms) as the lower bound; every accepted command clears the count and starts the Type I machine in state 0. The trace ring of the diagnostic device shows the STEP entries and the Read Address REQUEST and RESULT after them (`diag_dump_decode.py`; statistics over many dumps: `doc/dev-fdd/tools/part_e/mechanism/`). Bench `CORE/C64_MiSTerMEGA65/rtl/iec_drive/tb_fdc1772_physical.sv` group 25 (`+only25`, `+long`) and group 26 for the verify option (`+only26`), `tb_fdc1772_image_golden.sv` for the image path, mutants `mutants_fdc1772.py` next to them; `doc/dev-fdd/ISSUE257-PART-E-FIXES.md` section 2. The step rate must not go without the READY rule of the row above: at 6 ms a long seek lasts longer than 500 ms |
| Internal 1581: a sector header is not found on a disk that other drives read; a format stops with error 20 | the decoder's tolerance for a weak first sync byte (`physical_1581_mfm_decoder.vhd`: a mark after a train of two sync candidates, fenced by the record grammar; a weak second or third sync byte is not tolerated). `CNT_TOL_HIT` (`0xA4`) counts the uses, `RD_CTRL` (`0xA5`) bit 0 switches the tolerance off for a comparison; lost sync bytes show as `CNT_A1_CAND` (`0x38`) minus three times `CNT_A1_TRAIN` (`0x3A`), two per record and revolution, recovered or not. Benches `tb_physical_1581_mfm_decoder` (two decoders; mutants: `mutants_mfm_decoder.py`), `tb_physical_1581_quantise_ab` (column `toloff`), `tb_flux_dec` and `tb_flux_ctl` on recorded flux (both with and without the tolerance: `run_flux_benches.sh`); the survey tools with Greaseweazle captures (`.scp`) in `doc/dev-fdd/tools/part_e/format_stop/` (`decmodel.py`, `tolsurvey.py`, `pllcheck.py`, `a1margins.py`); `doc/dev-fdd/ISSUE257-PART-E.md` section 4, `doc/dev-fdd/ISSUE257-PART-E-FIXES.md` section 3 |
| Internal 1581 reads slowly (one revolution per sector, a format takes minutes) | the read-ahead buffer (`physical_1581_rdahead.vhd`, states `RD_ADOPT` and `RD_COPY` of the controller): the WD front end presents a sector only after its CRC verdict and at disk pace, so the next request comes a sector late. `CNT_RD_AHEAD` / `CNT_RD_AHEAD_DROP` of the diagnostic device, benches `tb_physical_1581_rdahead_ctl` (fast, with mutants: `run_tb_rdahead_ctl.sh`), `tb_physical_1581_rdseq` and `tb_physical_1581_rdahead_loop`, proofs R1 to R6 of `run_257_proofs.py`. A format takes about 1 min 45 s; the step rate of 6 ms does not lengthen it, because the Write Track after a one-step Seek waits for the index anyway |
| Drive LED (activity, error blink, yellow while saving) | `main.vhd` (`drive_led_o`, `drive_led_col_o`, `img_drive_busy`), `CORE/vhdl/c1581_error_led.vhd`, `led` and `pwr_led` of `iec_drive.sv`; bench `CORE/vhdl/test/tb_drive_led/` |
| A save lands in the wrong file, or a menu line shows a file that is not mounted or loaded | `HANDLE_MOUNTING` and `LOAD_IMAGE` (`M2M/rom/shell.asm`): the file handle of a drive (`HNDL_VD_FILES`, used by `FLUSH_CACHE` for the write-back) and the menu line may only change after `PREP_LOAD_IMAGE` accepted the file; test `M2M/rom/tests/mount_reject_test.py` |
| The menu line of a drive shows a wrong text after `<Saving>` | `OPTM_CB_SHOW` (`M2M/rom/options.asm`, cases #2a and #2b): every drive has a parking slot at `@OPTM_HEAP_LAST` + drive number x `@SCR$OSM_O_DX`, and the last word of the slot keeps the "%s is replaced" flag of the parked text; budget check in `HELP_MENU`; memory map at `OPTM_HEAP` in `M2M/rom/shell_vars.asm`; test `M2M/rom/tests/saving_text_test.py` |
| The key that ended the file browser reaches the C64 after a keyboard shortcut, or a shortcut reacts a third of a second late | `HM_KEYREAD` (`M2M/rom/shell_vars.asm`): `HANDLE_MOUNTING` and the warning windows (`M2M/rom/warnings.asm`) set it before they read a key, `SC$SESSION` clears it, and `_HLP_DIRECT` (`M2M/rom/options.asm`) waits 333 ms before it reconnects the keyboard only if it is set; tests `M2M/rom/tests/shortcuts_test.py` and `mount_reject_test.py` |
| A warning window appears although nothing was switched on, does not appear, comes back although its box was ticked, or a setting changes although the user left the window | `WARN_PRE` and `_WRN_STATE` (`CORE/m2m-rom/warnings_c64.asm`: the state of each warning before and after the selection), `OPTM_CB_SEL` from `_OPTMC_CANCEL` on (`M2M/rom/options.asm`), the invisible settings `OPTM_FLAG_*` (`config.vhd`; the size of the config file), `doc/dev-warnings/SPEC.md`; tests `M2M/rom/tests/warnings_test.py`, scenarios in `doc/dev-warnings/sim/` |
| The menu shows an old state after a PRG or CRT was loaded by a keyboard shortcut | `_OPTM_GK_MNT` (`M2M/rom/options.asm`) updates the menu items and `M2M$CFM_DATA`, but its tail `_OPTM_GK_MNT_S` does not redraw the menu while `OPTM_DIRECT` is set; the next opening of the menu draws everything anew; tests `M2M/rom/tests/hidden_redraw_test.py` and `mount_reject_test.py` |
| `.crt` won't load / parse | `crt_parser.vhd` (state machine + error codes), `sw_cartridge_wrapper.vhd` (QNICE side) |
| `.crt` cart-id unsupported| `cartridge.vhd` `case to_integer(unsigned(cart_id_i))` at line 109 |
| `.crt` bank-switch broken | `cartridge.vhd` per-id branch + `crt_cacher.vhd` (BRAM cache fill, bank tables) |
| Action Replay (`.crt` type 1): with its fastloader installed `LOAD` ends in the freezer menu, the cartridge hangs after Restore, a function of the freezer or of the toolkit misbehaves | the cartridge RAM and its window at `$DF00-$DFFF`: `crt_ar_ram`, `crt_we_o` and `cpu_data_in_proc` in `main.vhd`, `cartridge_ram` in `sw_cartridge_wrapper.vhd`, case 1 of `cartridge.vhd` (`allow_freeze`, `cart_disable`), section 4.4, `doc/dev-actionreplay/STATUS.md` (the cartridge's decoder table, what its software does, the known differences to the real cartridge). The freezer menu without a freeze means: code ran in the wrong ROM bank, or an interrupt was taken in Ultimax mode. Benches: `CORE/vhdl/test/tb_actionreplay/` (the real CPU and the cartridge's ROM; needs the `.crt`), `doc/dev-actionreplay/tools/` (replay of bus logs recorded in VICE, for loads from a drive). Reference without hardware: `x64sc-headless -cartcrt` |
| `.crt` exec stalls / glitch| `crt_cacher.vhd` (bank_wait_o), `main.vhd:957` (DMA pause), HyperRAM contention |
| `.crt` game flickers at its raster splits | more banks in use than the bank cache holds: `C_CACHE_SIZE` in `sw_cartridge_wrapper.vhd`, bench `CORE/vhdl/test/tb_crt_cacher/` (issue #255) |
| Hardware cart port        | `main.vhd` `handle_hardware_expansion_proc`, `cart_output_pipeline_proc`, `exp_port_we` (R/W and data direction in turbo mode), `cart_quiet_proc` (quiet port in reset), `cart_dma_ba_proc` and `cart_dotclk_shape_proc` (DMA cartridges, dot clock); section 4.2 |
| A genuine Commodore REU (1700/1764/1750) loses bytes, a verify reports FAULT, a swap stores a wrong byte | the grace cycles, the BA recharge and the hand-over at the start of a DMA in `cart_dma_ba_proc` and the DMA branch of `handle_hardware_expansion_proc` (`main.vhd`), `dma_grace` of `fpga64_sid_iec.vhd`, section 4.2 "DMA bus-mastering", `doc/fix-issue-259/STATUS.md`; benches `CORE/vhdl/test/tb_cartport/`, `tb_vicdma/`, `tb_recirq/` |
| The Kung Fu Flash 2 does not start on an R5/R6 (its LED blinks, the screen stays dark) | the quiet port in reset: `cart_quiet_proc` and the gate in `cart_output_pipeline_proc` (`main.vhd`), section 4.2 "Quiet port in reset", `doc/dev-kff2/STATUS.md`; benches `CORE/vhdl/test/tb_cartquiet/` and `tb_ef3reset/` |
| A hardware cartridge reads or answers wrongly at the start of an access, or works with one build and fails with the next (Idun: BASIC starts with 30719 bytes free instead of the cartridge) | the order of address and selects at the pins: `cart_output_pipeline_proc` in `main.vhd` (`cart_pin_*_n_q`, a select is asserted one tick after its address), section 4.2 "Address before select", `doc/dev-idun/README.md`; benches `CORE/vhdl/test/tb_idun/` and `CORE/vhdl/test/tb_cartsel/`. The port outputs are fabric flip-flops without output constraints, so lines that switch at the same clock edge arrive in an order that differs from build to build |
| EF3 / KFF doesn't reset C64 (R3/R3A/R4) | `cartridge_heuristics.vhd`, `main.vhd:1004-1054`         |
| Cart won't autostart / can't be exited  | `main.vhd` `cpu_data_in_proc` (\$8xxx mask), `cold_start_done` flag |
| `.crt` unload (Space on `CRT:`) misbehaves | `UNLOAD_CRTROM` + `OSM_SEL_PRE` (`m2m-rom.asm`), `CRTROM_M_UNLD` (`crts-and-roms.asm`), `HANDLE_MOUNTING` (`shell.asm`), `req_eject` in `sw_cartridge_csr.vhd` / `crt_parser.vhd`; benches `CORE/vhdl/test/tb_crt_eject/run.sh` and `M2M/rom/tests/crt_unload_test.py` (issue #153) |
| Keyboard                  | `keyboard.vhd`, `M2M/vhdl/m2m_keyb.vhd`                   |
| Joystick ports in both directions (issue #98): a device that the C64 drives through the port does not work (SNES pad on an adapter, keypad, MultiJoy, Protopad), a line reads pressed that nobody pressed, a line stays low, a joystick contact bounces through to a program | `CORE/vhdl/keyboard.vhd` (`joy_*_n_o` from `cia1_pbo_i` and `cia1_pao_i`, the guard for power-up), `M2M/vhdl/debouncer.vhd` (`handle_pull`: the pin outputs through the port switcher, released in Amiga mode, for a port that is off and in reset; `handle_inputs`: synchronizer, `guard_cnt`, `held_n`), `M2M/vhdl/framework.vhd` (`c64_pull_*_n_i` and `sock_pull_*_n_o` of `i_joy_debouncer`), the board files (`fa_*_n_o`, `fb_*_n_o`; R3 has no drivers), section 3.9, `doc/dev-joyports/` (`SPEC.md`; `RESEARCH-board.md`: the circuit and the rise times; `RESEARCH-devices.md`: the protocols); bench `CORE/vhdl/test/tb_joyports/`. A line pressed that nobody pressed: the echo of the own pull-down, if the line rises more slowly than the mask assumes (socket 2 is the slower one). A device with push-pull outputs does not cause that: it works against the driver of the board while a program pulls the line low, which is stress for both (`RESEARCH-board.md` section 7). On the hardware: Joyride, `tests/input-devices/joyecho.prg` (counts the reads in which a released line is still low) and `joylow.prg` (holds a line low for a multimeter). A line that stays low: its CIA bit is an output with a 0 (`$DC02`/`$DC03`, `$DC00`/`$DC01`). A bounce reaches the program because there is no filter, as on a real C64 |
| Amiga mouse (setting "Amiga"): the pointer does not move or moves the wrong way, the keyboard is disturbed, a button is missing or stuck, a left click with the MEGA key held is not a right click | `M2M/vhdl/amiga_mouse.vhd` (decoder, rate limiter, buttons on the paddle pins), `M2M/vhdl/debouncer.vhd` (masking of the direction lines, the right click with the MEGA key, port switcher), `M2M/vhdl/m2m_keyb.vhd` (`mega_key_n_o`), `mega65.vhd` (`main_mouse_amiga_o`, `main_mouse_rclick_o`), section 3.9, `doc/dev-input/SPEC.md` sections 1, 4 and 5.1; bench `CORE/vhdl/test/tb_amiga_mouse/`; on the hardware `tests/input-devices/inputmon.prg` shows what the C64 reads. The settings belong to the socket and move with the device when `Flip joystick ports` is on; a report that they follow the C64 port: `doc/dev-input/issue266/` (issue #266, end-to-end bench of the flip). Right and middle button need a device that holds pins 9 and 5 high while released; a USB adapter with a wheel can make the pointer twitch (the paddle discharge on pin 5 polls it) |
| Paddles read wrong values, Atari CX30 paddles, a 1351 that jumps | `M2M/vhdl/controllers/M65/mouse_input.vhdl` (measurement, Atari mode, synchronizer of the comparator inputs), `qnice_wrapper.vhd` (inversion, port switcher), `framework.vhd` (`i_qnice2main_paddles`), `fpga64_sid_iec.vhd` (port selection), `mega65.vhd` (`qnice_paddle_atari_o`), `doc/dev-input/SPEC.md` section 6; bench `CORE/vhdl/test/tb_paddles/`. A 1351 needs the paddle setting "C64" of its port |
| Reset / data corruption   | `main.vhd` RESET SEMANTICS block, `vdrives.vhd` (cache_dirty / prevent_reset) |
| QNICE Shell behavior      | `M2M/rom/shell.asm` + neighbors; callbacks in `CORE/m2m-rom/m2m-rom.asm` |
| A held cursor up or cursor down key repeats too slowly, too fast or unevenly in a menu or in the file browser, or the cursor moves on after the key was released | `M2M/rom/keyboard.asm`: `_KEYB_TYPEMATIC` and the repeat profiles `KEYB_REP_STD` (`KEYB$SCAN`: menus) and `KEYB_REP_ACC` (`KEYB$SCAN_ACC`: file browser), tables of intervals in counts of `IO$CYC_MID` (1.31 ms); `doc/dev-scroll/SPEC.md` section 2; test `M2M/rom/tests/keyrepeat_test.py`. The speed is real time: uneven steps mean that the loop of the caller was busy for longer than an interval (an access to the SD card in `HANDLE_IO`, a redraw). A key that is held while the menu or the file browser opens goes on repeating there |
| The file browser shows wrong, doubled or missing rows after the list scrolled by one line, or VGA and HDMI show different lists | `_SCROLL_1LN` in `M2M/rom/selectfile.asm` and `SCR$SCROLLINNER` in `M2M/rom/screen.asm`, which reads the video RAM of the VGA output through QNICE and writes the video RAMs of both outputs (`qnice_ramrom_devices` in `M2M/vhdl/qnice_wrapper.vhd`, `i_osm_vram_vga` and `i_osm_vram_hdmi` in `av_pipeline.vhd`); `doc/dev-scroll/SPEC.md` section 3; test `M2M/rom/tests/browser_scroll_test.py`. A page key that moves the list by more than one entry redraws the page from the list (more than a page below the top, cursor left and then cursor right bring the same page back): a page that is right after that points to the one-line path |
| Shell misbehaves on hardware only, after a deep call chain (wrong values after a file browser or mount action, menu stays invisible) | register bank overflow: `python3 M2M/rom/tests/bankdepth_test.py --report`, `SHADOW_REGFILE_SIZE` in `M2M/vhdl/QNICE/qnice_globals.vhd` |
| Firmware message garbled or missing (serial log, OSM) | `M2M/rom/strrom.asm` (handles, `STRROM$OPEN`, `STRROM$CLOSE`), `M2M/tools/asm_strrom.sh`, `i_strrom` in `M2M/vhdl/qnice_wrapper.vhd`, `CORE/m2m-rom/m2m-strings.rom` and `m2m-strings.lis`; tests `M2M/rom/tests/strrom_test.py` and `strrom_sim_test.py`. A handle that reaches code which needs a pointer prints garbage |
| ROM autoload (JiffyDOS)   | `globals.vhd` C_CRTROMS_AUTO, `M2M/rom/crts-and-roms.asm` |
| HyperRAM contention       | `globals.vhd` C_HMAP_*, `qnice2hyperram.vhd`, ascal       |
| REU                       | `reu_mapper.vhd`, MiSTer `reu.v`, `globals.vhd` C_HMAP_REU |
| Per-board pinout/timing   | `M2M/MEGA65-Rx.xdc`, `M2M/vhdl/top_mega65-rx.vhd`, `CORE/CORE.xdc` |
| Build misses hold on `hr_d_io[n]` (HyperRAM RWDS) | `doc/timing_closure.md`; `CORE/build_all.sh` re-rolls it; do not touch the field-calibrated IDELAY tap |
