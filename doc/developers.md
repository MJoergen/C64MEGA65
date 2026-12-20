# C64 for MEGA65: developer documentation

You want to build the core by yourself, find a bug or add a feature? Welcome!
This page shows how to get from a fresh clone to a running core. If you want
to understand how the core works, then jump to the [chapters](#chapters): they
explain it topic by topic, and the comments in the source code refer to them.

Please also have a look at [CONTRIBUTING.md](../CONTRIBUTING.md) before you
send us a pull request.

* [What you need](#what-you-need)
* [Build the core](#build-the-core)
* [Build from the command line](#build-from-the-command-line)
* [Make a .cor file](#make-a-cor-file)
* [The config file](#the-config-file)
* [Package a release](#package-a-release)
* [The debug console](#the-debug-console)
* [Chapters](#chapters)
* [Keep the documentation alive](#keep-the-documentation-alive)

## What you need

* **Vivado.** The projects have been created with version 2022.2, newer
  versions work, too. The free edition is sufficient for the Artix-7 in the
  MEGA65. Vivado runs on Linux and Windows. There is no version for the Mac, so
  Mac users need a virtual machine.
* **A `bash` shell with GCC, `make`, `awk`, `python3` and `git`** to build the
  tool chain of QNICE and the firmware. QNICE is the little helper CPU that
  draws the on-screen menu and reads the SD card.
* **A MEGA65** of any revision (R3, R3A, R4, R5, R6). A
  [JTAG adapter](https://files.mega65.org?ar=3c388c8c-bc3f-461b-84bb-e12dfd479ae2)
  is not mandatory, but it saves a lot of time: you can load a bitstream without
  flashing it, and you can use the [debug console](#the-debug-console).

You do not need any hardware to work on the firmware or to run the simulations.
See [Testing without hardware](developers/testing.md).

## Build the core

1. Clone the repository with its submodules:

    ```bash
    git clone https://github.com/MJoergen/C64MEGA65.git
    cd C64MEGA65
    git submodule update --init --recursive
    ```

2. Build the QNICE tool chain. You need to do this only once. Answer all
   questions that you are being asked by pressing <kbd>Enter</kbd>:

    ```bash
    cd M2M/QNICE/tools
    ./make-toolchain.sh
    ls -l ../monitor/monitor.rom
    cd ../../..
    ```

    If `monitor.rom` is there, everything went well.

3. Build the firmware:

    ```bash
    cd CORE/m2m-rom
    ./make_rom.sh
    cd ../..
    ```

    The last two lines tell you how full the two ROMs of the firmware are.
    Vivado also runs this script at the beginning of each synthesis, so you
    cannot forget it. But it is nice to find a typo before Vivado does.

4. Open the Vivado project of your board and let it generate the bitstream:

    | Board    | Project            | Bitstream |
    |----------|--------------------|-----------|
    | R3, R3A  | `CORE/CORE-R3.xpr` | `CORE/CORE-R3.runs/impl_1/mega65_r3.bit` |
    | R4       | `CORE/CORE-R4.xpr` | `CORE/CORE-R4.runs/impl_1/mega65_r4.bit` |
    | R5       | `CORE/CORE-R5.xpr` | `CORE/CORE-R5.runs/impl_1/mega65_r5.bit` |
    | R6, R6A  | `CORE/CORE-R6.xpr` | `CORE/CORE-R6.runs/impl_1/mega65_r6.bit` |

    Check the timing summary afterwards: the worst negative slack (WNS) and the
    worst hold slack (WHS) must not be negative. The GUI does not run the
    sign-off checks (see below), so build what you give to testers with
    `build_all.sh`.

5. If you have a JTAG adapter, then load the bitstream with the
   [M65 tool](https://github.com/MEGA65/mega65-tools) and the core starts
   immediately:

    ```bash
    m65 -q CORE/CORE-R6.runs/impl_1/mega65_r6.bit
    ```

    Without a JTAG adapter you need to [make a .cor file](#make-a-cor-file) and
    flash it.

The file list, the strategies and all other settings of Vivado are in the
`.xpr` files and nowhere else. If you add a source file, add it to all four
projects.

## Build from the command line

Four boards take a whole night. This is what `build_all.sh` is made for:

```bash
cd CORE
source /opt/Xilinx/2025.1/Vivado/settings64.sh   # or wherever your Vivado is
nohup ./build_all.sh > build_all.out 2>&1 &
```

It uses the same `.xpr` files as the GUI and puts the bitstreams to the same
place. In the morning you find a summary with one line per board at the end of
`build_all.out` and the complete logs in `build_R3.log` and so on.

```bash
./build_all.sh R4 R6            # only these boards
JOBS=8 ./build_all.sh           # 8 parallel jobs in Vivado instead of 4
DEBUG=1 ./build_all.sh R6       # with a logic analyzer inside (ILA), see below
./build_all.sh --no-reroll      # do not try again if a board misses timing
./build_all.sh --help
```

**What does "re-roll" mean?** Now and then a board misses timing by up to a few
hundred picoseconds although nothing is wrong with the design. Building again
does not help, because Vivado is deterministic. So `build_all.sh` implements
such a board again with a list of other placer and router settings, and in
almost all cases one of them fits. Read
[Timing closure and the re-roll](developers/timing-closure.md) to learn where
this comes from and why such a bitstream is as good as any other.

To build one board without `build_all.sh`, call the script that does the work:

```bash
vivado -mode batch -source build_bitstream.tcl -tclargs R6 8
```

The parameters are the board, the number of jobs and optionally the word
`debug`. The last line of the log starts with `RESULT`:

| Exit code | Line | Meaning |
|---|---|---|
| 0 | `RESULT R6 OK WNS=.. WHS=.. bit=..` | all good |
| 0 | `RESULT R6 OK-DEBUG bit=.. probes=..` | debug build is ready |
| 1 | `RESULT R6 FAILED ..` | synthesis or implementation failed |
| 2 | `RESULT R6 TIMING-FAILED WNS=.. WHS=..` | negative slack |
| 3 | `RESULT R6 SIGNOFF-FAILED ..` | a constraint does not do what we think it does |

The last one needs an explanation. If you rename an instance in VHDL, then a
timing constraint in `CORE.xdc` that mentions the old name does nothing any
more. Vivado only prints a warning about it, somewhere in a log with thousands
of lines. This is why `signoff_gates.tcl` checks the important ones after each
command-line build. If you rename something that is mentioned there, update the
list, too.

**Debug builds.** Mark the signals that you want to see in VHDL with

```vhdl
attribute mark_debug of my_signal : signal is "true";
```

and build with `debug`. The script inserts an ILA for them and writes the file
with the probes (`mega65_r6.ltx`) next to the bitstream. Load both into the
hardware manager of Vivado. A debug build does not check the timing, so use it
to find a bug and not to play with it.

## Make a .cor file

A `.cor` file is a bitstream plus some information for the core selection menu
of the MEGA65. You make it with `coretool`, which is part of the
[MEGA65 tools](https://github.com/MEGA65/mega65-tools):

```bash
coretool -B C64MEGA65-V6-R6.cor --bit mega65_r6.bit --target mega65r6 \
         --bit-name "C64 for MEGA65" --bit-version "V6" \
         --flags c64cart --caps c64cart,default
```

Do not forget `--flags` and `--caps`. They tell the MEGA65 that this core can
run C64 cartridges: if there is one in the Expansion Port at power-on, then the
MEGA65 starts the C64 core by itself.

If you only have the older `bit2core`, use this:

```bash
bit2core mega65r6 mega65_r6.bit "C64 for MEGA65" "V6" \
         C64MEGA65-V6-R6.cor "=default,c64cart+c64cart"
```

Releases are called "V5", "V5.1", "V6" and so on. Alpha versions are called
"WIP-V6-A15": the 15th alpha on the way to version 6. Beta versions have a "B"
instead of the "A". A test build between two alphas gets an X and a number:
"WIP-V6-A24X3".

## The config file

The core remembers the settings of the on-screen menu in a file on the SD card.
Our FAT32 code can change the content of a file, but it cannot create one and it
cannot make one longer. So the file needs to be there already, and it needs to
have the right size: one byte per menu line, one per invisible setting, and 256
bytes for each remembered disk image or cartridge.

The file is called `/c64/c64mega65-<version>.cfg`, where `<version>` is the
constant `CORE_VERSION` in `CORE/vhdl/config.vhd`. This is how you create it:

```bash
cd M2M/tools
./make_config.sh c64mega65-WIP-V6-A33.cfg auto
```

`auto` reads the size from `config.vhd`. A fresh file means "use the factory
settings". Each version has its own file, so you can have several versions of the
core on the same MEGA65 without them overwriting the settings of each other.

Do not use a renamed file of another version. Even if the size is the same by
chance, the bytes can mean something else now.
[The on-screen menu](developers/menu.md) explains the details.

## Package a release

`make_release.py` collects everything that belongs to a release: the bitstreams
of all boards, the `.cor` files, the config file and the release notes.

```bash
python3 make_release.py WIP-V6-A33 ~/Desktop
```

The version needs to be the same as `CORE_VERSION`. An alpha or a beta also
needs a line in [inofficial.md](inofficial.md), otherwise the script refuses to
work. The names and rules for this core are in `CORE/release.toml` and
`CORE/release_hooks.py`.

## The debug console

With a JTAG adapter you can watch what the firmware is doing. Connect a serial
terminal to the MEGA65 with 115,200 baud, 8-N-1, no flow control. Set the
terminal emulation to "None" and the send mode to "Interactive" if your program
has such settings. You see a log: the name and the version of the core, what is
read from the SD card, errors, and so on.

Press <kbd>Run/Stop</kbd> + <kbd>Cursor Up</kbd> and while you are holding these
press <kbd>Help</kbd>: the log stops and you are in the Monitor of QNICE. Here
you can look at the memory and the devices of the running core. This is for
example how we get to see what the floppy controller is doing, see
[The diagnostic device of the internal 1581](developers/1581-diagnostics.md).

[The Shell](developers/firmware.md) describes what else you can do, for example
how to load a new firmware without a new bitstream.

## Chapters

Start with the first two. After that, read what you need.

**The big picture**

* [Architecture](developers/architecture.md): the layers from the board to the
  6510, where to find what, clocks, memory, and the rules you have to know.
* [What we changed in the MiSTer core](developers/mister-core.md): our core is
  based on the C64 core of MiSTer. What is different and why?
* [Clocks and resets](developers/clocks-and-resets.md): four clocks for one
  C64, and what happens when somebody presses the reset button.

**The C64 and its picture**

* [The VIC-II, PAL and NTSC](developers/vic-ii.md): raster lines, badlines,
  sprites, and everything that changes when you switch to NTSC.
* [PLA and memory map](developers/pla.md): who answers at which address.
* [Turbo modes](developers/turbo.md): where the additional CPU cycles come from.
* [Video](developers/video.md): from the VIC-II to HDMI and VGA.
* [HDMI frame rates](developers/hdmi-frame-sync.md): why 50.12 Hz do not fit
  into 50 Hz, and what Flicker-free and Raw do about it.
* [Audio](developers/audio.md): from the SID to your ears.

**Cartridges and memory expansions**

* [Hardware cartridges](developers/expansion-port.md): real cartridges expect a
  real C64. Timing, resets and DMA on the Expansion Port.
* [Simulated cartridges](developers/simulated-cartridges.md): from the `.crt`
  file to the C64.
* [The simulated REU](developers/simulated-reu.md): 512 kB in the HyperRAM.
* [RR-Net](developers/rr-net.md): networking for the C64.

**Drives and other devices**

* [Disk drives and the IEC bus](developers/drives.md): the simulated 1541 and
  1581 and how their disk images get from the SD card into the drive and back.
* [The 1581 Book](developers/the-1581-book.md): how the floppy drive of the
  MEGA65 became a Commodore 1581, from magnetic flux to `LOAD"$",8`.
* [The diagnostic device of the internal 1581](developers/1581-diagnostics.md):
  how to look into the floppy controller when something goes wrong.
* [Keyboard, joysticks, paddles and mice](developers/keyboard-and-joysticks.md)

**Firmware and menu**

* [The Shell](developers/firmware.md): the program on our helper CPU QNICE.
* [The on-screen menu](developers/menu.md): how it is defined, how a setting
  gets from the menu into the core, and how to add a new one.

**Working on the core**

* [Testing without hardware](developers/testing.md): the test benches, the
  emulator, and which of them you need after a change.
* [Timing closure and the re-roll](developers/timing-closure.md)
* [Ideas and known limits](developers/ideas.md): things that we looked into but
  did not build, and things that do not work yet.

## Keep the documentation alive

* If you change how something works, then update the chapter in the same pull
  request. A chapter describes how the core works today. The history is in git.
* Comments in the source code are short: what is it, why is it like this, what
  must you not do. If it needs more than a few lines, then explain it in a
  chapter and refer to it with the name of the file and the title of the
  section.
* Notes, logs and scripts that you need while you are working on something do
  not belong into the repository. Put them into the folder `local/` at the top
  of the repository: git ignores it.
