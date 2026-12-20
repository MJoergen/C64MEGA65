# The Shell: the firmware on QNICE

The C64 of this core is pure hardware. Somebody still has to read the SD card,
draw the menu, show the file browser and copy disk images into the drives. This
is the job of a second, small CPU in the FPGA: QNICE. Its program is called the
Shell. This chapter explains how QNICE works, how the Shell is built, what fills
up its memory, and how you debug it.

Read [Architecture](architecture.md) first. The menu itself has a chapter of its
own: [The on-screen menu](menu.md).

* [Why there is a second CPU](#why-there-is-a-second-cpu)
* [QNICE in ten minutes](#qnice-in-ten-minutes)
* [From power-on to the main loop](#from-power-on-to-the-main-loop)
* [The callbacks of the core](#the-callbacks-of-the-core)
* [How the firmware is built](#how-the-firmware-is-built)
* [The string ROM](#the-string-rom)
* [Memory: what can run full](#memory-what-can-run-full)
* [The file browser](#the-file-browser)
* [SD card and FAT32](#sd-card-and-fat32)
* [Debugging](#debugging)
* [Rules for QNICE code](#rules-for-qnice-code)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)

## Why there is a second CPU

On MiSTer, the C64 core sits next to an ARM processor that runs Linux. Linux
reads the SD card, shows the menu and feeds disk images to the core through a
small protocol (`sd_lba`, `sd_rd`, `sd_buff_*`, `img_mounted`, ...). The MEGA65
has no ARM. So the MiSTer2MEGA65 framework (M2M) puts a 16-bit CPU into the
FPGA, QNICE, and gives it a firmware that does what Linux does on MiSTer.

QNICE talks to the rest of the FPGA through memory-mapped registers and through
"devices": RAMs, ROMs and registers of the core that QNICE can read and write.

```text
                         +------------------------------------------+
   SD cards  <---------->|  QNICE (50 MHz)                          |
   serial port (JTAG) <->|  firmware ROM: Monitor + Shell           |
   MEGA65 keyboard ----->|  RAM, I/O registers, 4k device window    |
                         +-------+--------------------------+-------+
                                 |                          |
                                 v                          v
          +-----------------------------+     +----------------------------------+
          | framework (M2M)             |     | the C64 core                     |
          |  video RAM of the menu      |     |  menu bits (512) = the settings  |
          |  config.vhd: menu text      |     |  C64 RAM, drive buffers,         |
          |  HyperRAM, string ROM       |     |  .crt loader, Kernal RAMs,       |
          +-----------------------------+     |  internal 1581, reset            |
                                              +----------------------------------+
```

The C64 does not know that QNICE exists. It sees the results: a bit of the menu
state changes, a disk image appears in a drive buffer, the reset line goes low.

Besides the on-screen menu (OSM) and the file browser, the Shell saves the
settings in the config file, writes changed disk images back to the SD card,
loads the optional ROMs (JiffyDOS, RR-Net) at start-up, and runs the keyboard
shortcuts F9 to F14 and the debug console.

## QNICE in ten minutes

The QNICE instruction set was invented by Bernd Ulmann, and sy2002 built
[QNICE-FPGA](https://github.com/sy2002/QNICE-FPGA) around it, a small computer
of which M2M uses the CPU, the Monitor and a few devices. If you know the 6502,
most of it feels familiar.

**Everything is 16 bits wide.** A memory cell is a 16-bit word and an address
counts words, not bytes. So the address space has 64k words. A character in a
string takes one whole word.

**The memory map** of QNICE in this core:

```text
 0x0000 +----------------------------------+
        | Monitor: SYSCALL table, FAT32,   |  firmware ROM, 28672 words,
        | string, math and I/O libraries   |  m2m-rom.rom, made by make_rom.sh
        | Shell (M2M/rom)                  |
        | part of the core (CORE/m2m-rom)  |
        | END_OF_ROM, then free            |
 0x7000 +----------------------------------+
        | window into one device (4k words)|  M2M$RAMROM_DATA
 0x8000 +----------------------------------+
        | variables of the Shell           |  RAM
 HEAP   | menu heap      (MENU_HEAP_SIZE)  |
        | file browser heap   (HEAP_SIZE)  |
        | free                             |
        | general stack (1280 words)       |  both stacks grow towards
        | file browser stack (1024 words)  |  lower addresses
 0xFEE0 | variables of the Monitor         |
 0xFF00 +----------------------------------+
        | I/O registers: UART, SD card,    |
        | cycle counter, M2M$CSR, keyboard,|
        | menu bits, device selection      |
 0xFFFF +----------------------------------+
```

**Registers.** There is no accumulator and no X or Y. All 16 registers are
general purpose, and three of them have a special job:

```text
 R0 .. R7    a window into 64 register banks; INCRB and DECRB move the window
 R8 .. R12   the same for everybody: parameters and return values
 R13 = SP    stack pointer, the stack grows downwards
 R14 = SR    status register: flags in the low byte, bank number in the high byte
 R15 = PC    program counter
```

**Instructions** read from left to right: `MOVE R0, R1` copies R0 into R1.
Intel assembler has it the other way round. The list is short: `MOVE`, `ADD`,
`ADDC`, `SUB`, `SUBC`, `SHL`, `SHR`, `SWAP`, `NOT`, `AND`, `OR`, `XOR`, `CMP`,
the control instructions (`HALT`, `INCRB`, `DECRB`, ...) and the four jumps
`ABRA`, `ASUB` (absolute) and `RBRA`, `RSUB` (relative). Every jump has a
condition: `RBRA LOOP, !Z` jumps if Z is not set, `RSUB ROUTINE, 1` always
jumps, because bit 0 of SR is always 1.

**Addressing** has four modes: `R1` (the register), `@R1` (the memory cell that
R1 points to), `@R1++` (the same, then R1 is incremented) and `@--R1` (R1 is
decremented first). A constant is written as `MOVE 0x1234, R0`: the assembler
puts the constant into the word after the instruction and reads it with
`@R15++`. `MOVE R0, @--SP` pushes R0, `MOVE @SP++, R0` pops it, and the macro
`RET` is nothing but `MOVE @R13++, R15`.

**Register banks replace push and pop.** A routine starts with `INCRB` and ends
with `DECRB`. In between it can use R0 to R7 as it likes, because the caller
has its own R0 to R7 in the bank below. R8 to R12 are shared, so they carry
the parameters in and the results out:

```text
   caller (bank 5)                                  ROUTINE (bank 6)
   R0..R7: its own data    RSUB ROUTINE, 1 -------> INCRB
   R8 = parameter                                   R0..R7: fresh, free to use
                                                    R8 = result
   R0..R7 unchanged  <----------------------------- DECRB, RET
```

`SYSCALL(enter, 1)` does a bit more: it saves R8 to R12 in a new bank and
switches to one more bank, and `SYSCALL(leave, 1)` restores them. A routine
with this frame can change every register without disturbing its caller, but it
uses two bank levels. Many routines return a yes or no in the Carry flag:
`RBRA FOUND, C`.

**SYSCALL** calls a routine of the Monitor, the "operating system" of QNICE, for
example `SYSCALL(puts, 1)`, `SYSCALL(strcpy, 1)` or `SYSCALL(f32_fopen, 1)`. It
is an absolute call into a jump table at the start of the ROM. The list is at
the beginning of `M2M/rom/monitor/qmon_m2m.asm`, and
`M2M/QNICE/doc/monitor/doc.pdf` describes all routines.

**Devices and the 4k window.** QNICE has only 64k words of address space, but
the core has much more to offer: the 64 kB of C64 RAM, the drive buffers, the
HyperRAM, the text of the menu. So QNICE sees one device at a time through a
window of 4096 words at `0x7000`. Two registers select what you see there:

| Register | Address | Meaning |
|---|---|---|
| `M2M$RAMROM_DEV` | `0xFFF4` | the device: `0x0000` to `0x00FF` belong to the framework (video RAM, `config.vhd`, HyperRAM, string ROM, ...), from `0x0100` on to the C64 core (`C_DEV_*` in `CORE/vhdl/globals.vhd`) |
| `M2M$RAMROM_4KWIN` | `0xFFF5` | which 4k block of that device |

[Architecture](architecture.md) lists the devices.

**An example.** This is a complete routine of the Shell. It prints the name of
the core on the serial terminal, and it takes the name out of `config.vhd`
through the window:

```text
LOG_CORENAME    SYSCALL(enter, 1)              ; new bank, R8..R12 saved

                MOVE    LOG_CORE, R8           ; R8: the text "Core: "
                SYSCALL(puts, 1)               ; print it on the serial terminal
                MOVE    M2M$RAMROM_DEV, R8     ; R8: address of the device register
                MOVE    M2M$CONFIG, @R8        ; device 0x0002 = config.vhd
                MOVE    M2M$RAMROM_4KWIN, R8   ; R8: address of the window register
                MOVE    M2M$CFG_CORENAME, @R8  ; window 0x0200 = the constant CORENAME
                MOVE    M2M$RAMROM_DATA, R8    ; R8 = 0x7000: the name, one char per word
                SYSCALL(puts, 1)               ; print it, too
                SYSCALL(crlf, 1)

                SYSCALL(leave, 1)              ; R8..R12 back, previous bank
                RET                            ; MOVE @R13++, R15
```

On the hardware side, the address decoder at the end of `config.vhd` answers
the read of `0x7000 + n` with character `n` of `CORENAME`. Every device of the
core works like that: a block RAM or a process that sees the device number, the
window and the 12-bit offset. QNICE devices deliver their data at the falling
edge of the QNICE clock, so a read needs no wait state.

**Two traps for 6502 programmers.** `CMP A, B` sets N when A is greater than B
(unsigned) and V when A is greater than B (signed): N does not mean "negative"
here. And the shifts do not fill with zeros: `SHL` fills with the X flag and
`SHR` with the Carry flag. This is why you find `AND 0xFFFD, SR` (clear X)
before many `SHL` and `AND 0xFFFB, SR` (clear Carry) before many `SHR`.

## From power-on to the main loop

QNICE starts at address 0, where the jump table of the Monitor begins. Its
first entry (`reset!` in `qmon_m2m.asm`) jumps to `INIT_FIRMWARE` in
`M2M/rom/main.asm` instead of starting the Monitor. From there:

```text
 INIT_FIRMWARE (main.asm)          bank 0, stack pointer, SD card not mounted
   |
 START_FIRMWARE (m2m-rom.asm)      P1581_OSM_INIT, WARN_INIT (core specific)
   |
 START_SHELL (shell.asm)
   |  log the name of the core, start the 2 s timer for the SD card
   |  file handles, file browser state, file browser stack
   |  SCR$INIT, FRAME_FULLSCR, VD_INIT, CRTROM_INIT, KEYB$INIT, SC$INIT,
   |  RMB$INIT
   |  HELP_MENU_INIT    check the menu, read the config file,
   |                    write the menu bits (M2M$CFM_DATA)
   |  CRTROM_AUTOLOAD   load /c64/jd-c64.bin and the other optional ROMs
   |  RP_SYSTEM_START   keep the C64 in reset for RESET_COUNTER loops
   |                    (config.vhd), then release it
   |  PREP_START        callback of the core: HDMI filter, JiffyDOS check
   |  START_CONNECT     wait 333 ms, connect keyboard and joysticks
   |  RMB$RESTORE       mount and load the remembered files
   v
 MAIN_LOOP  <------------------------------------------------------+
   HANDLE_IO       requests of the virtual drives, write-back,      |
                   SD card change, HANDLE_CORE_IO                   |
   KEYB$SCAN       read the keyboard, KEYB$GETKEY: the next new key |
   CHECK_DEBUG     Run/Stop + Cursor Up + Help: debug console       |
   SC$MAIN         keyboard shortcuts F9 to F14                     |
   HELP_MENU       Help: run the on-screen menu                     |
   LOG_COREINFO    once: log what the core looks like               |
   -----------------------------------------------------------------+
```

The order matters. The C64 is in reset from power-on (bit 0 of `M2M$CSR` is
set in `CSR_DEFAULT` of `qnice.vhd`), and the menu bits and the ROMs are loaded
while it still is. So the C64 starts with the saved settings (PAL or NTSC, the
Kernal, ...). `RP_SYSTEM_START` releases the reset after `RESET_COUNTER` loops,
and nothing keeps it. `PREP_START` therefore works on a C64 that already runs:
the HDMI filter changes after the first frames. If `PREP_START` falls back from
JiffyDOS to the standard Kernal, the menu changes at once, but the C64 keeps the
Kernal that it had in its reset until the next reset, because
`fpga64_buslogic.vhd` takes the selection only in reset. See [Clocks and
resets](clocks-and-resets.md), section "Power-on". The remembered disk images
and the `.crt` come last, when the C64 already runs: during the reset a mount
would get lost and a cartridge would not start ([The on-screen menu](menu.md),
section "Remembered files").

There are no interrupts. Whenever the Shell waits for something (a key in the
menu, a key in the file browser, a warning window), the waiting loop calls
`HANDLE_IO` again and again. This is cooperative multitasking: a drive of the
C64 that asks for a sector is served while the menu is open. A routine that
blocks for a long time without calling `HANDLE_IO` stalls the drives. The data
path of the virtual drives is explained in [Disk drives and the IEC
bus](drives.md).

## The callbacks of the core

The Shell (`M2M/rom/`) does not know that it runs a C64. Everything that is
special about the C64 is in `CORE/m2m-rom/`: `m2m-rom.asm` includes the Shell
and adds the callbacks, routines with fixed names that the Shell calls at
fixed moments. Each callback has its register contract in the comment above it.

| Callback | The Shell calls it | What the C64 core does there |
|---|---|---|
| `START_FIRMWARE` | once, after the Monitor is set up | prepares the status line of the internal 1581 and the warning windows, then jumps to `START_SHELL` |
| `PREP_START` | once, after the C64 has left its reset, before keyboard and joysticks are connected | loads the coefficients of the saved HDMI filter; if JiffyDOS is selected but its ROMs are missing, selects the standard Kernal in the menu for this session (the C64 sees it at its next reset) |
| `HANDLE_CORE_IO` | in every pass of `HANDLE_IO`, i.e. all the time | keeps the line "Internal 1581" of the menu up to date (`OPTM_LIVE_TEXT`) |
| `OSM_SEL_PRE` | when the user selects a menu line, before the Shell applies it | warning windows, the gate for the drive modes, switches to "Simulate cartridge" before a `.crt` is loaded; can cancel the selection |
| `OSM_SEL_POST` | after the Shell applied the selection | resets the C64 after a change of Kernal, Expansion Port mode, REU or RR-Net; loads a new HDMI filter; passes a changed switch of the remembered files to the Shell (`RMB_C64_POST`) |
| `SUBMENU_SUMMARY` | when the menu draws a submenu line with `%s` | the summaries of `Model:`, `Kernal:` and `Volume:` |
| `FILTER_FILES` | for every entry of a directory | shows only `.d64` and `.d81` for drives, `.prg` for `PRG:` and `.crt` for `CRT:` |
| `PREP_LOAD_IMAGE` | after the user picked a file, before it is loaded | checks the size: 174,848 or 196,608 bytes are a D64, 819,200 bytes a D81; a `.crt` must fit into its HyperRAM area |
| `UNLOAD_CRTROM` | <kbd>Space</kbd> on the line of a loaded `.crt` or `.prg` | unloads the `.crt` (issue [#153](https://github.com/MJoergen/C64MEGA65/issues/153)); on `PRG:` Space works like Return |
| `CUSTOM_MSG` | when the Shell needs a message for the user | "no D64 or D81 here" instead of the generic text |
| `SC_KEY` | F9 to F14 while the menu is closed | runs the action that the user picked for the key (`shortcuts_c64.asm`) |
| `RMB_SLOT` | whenever the remembered files need to know a slot | for drive 8, drive 9 and the `.crt`: drive or CRT/ROM number, the switch, whether the device is there, the step of the restore (`remember_c64.asm`) |
| `RMB_SLOT_TEXT` | when a remembered file does not come back at the start | the title and the parts of the text of the window that name the slot |

`OSM_SEL_PRE` and `OSM_SEL_POST` are where most of the behavior of the menu
lives. [The on-screen menu](menu.md) follows a key press through them.

The assembler works in several passes, so the Shell can call a callback that is
defined later in the source. The order of the `#include` lines does not matter
for the labels.

## How the firmware is built

`CORE/m2m-rom/make_rom.sh` turns the sources into the ROM files. Vivado runs it
at the start of every synthesis (`CORE/m2m-rom/synth_pre.tcl`), but run it
yourself after every change: it is fast, and it tells you how full the ROMs
are.

First it generates files from the VHDL, so that the firmware and the hardware
always agree on the numbers:

| Generated file | Made from | Contains |
|---|---|---|
| `osm_const.asm` | `C_MENU_*` of `mega65.vhd`, the decimal `OPTM_G_*` and the `OPTM_FLAG_*` of `config.vhd` | `C64_OSM_*`, `C64_OPTM_G_*`, `C64_FLAG_*` |
| `globals.asm` | `C_VDNUM`, `C_CRTROMS_MAN_NUM`, `C_CRTROMS_AUTO_NUM`, `C_HMAP_CRT`, `C_HMAP_CRT_GUARD` of `globals.vhd`, `OPTM_FLAGS` of `config.vhd` | `VDRIVES_MAX`, `CRTROM_MAN_MAX`, `CRTROM_AUT_MAX`, `C64_CRT_MAX_SIZE_HI`/`_LO`, `OPTM_FLAGS` |
| `shell_fhandles.asm` | `C_VDNUM`, `C_CRTROMS_MAN_NUM` | one FAT32 file handle per drive and per loadable file |
| `shell_fh_ptrs.asm` | the same | `HNDL_VD_FILES`, `HNDL_RM_FILES`: pointers to these handles |
| `CORE/vhdl/video_filters.rom` | `GS_Sharpness_050.asm`, `CRT_Sim_Composite_H.asm`, `CRT_Sim_SVideo_H.asm` of `M2M/video_filters/` | the coefficients of these three HDMI filters; the other filters stay in the firmware ROM, see [Video](video.md) |

Then it assembles:

```text
 m2m-rom.asm (+ all includes)
   --> asm_strrom.sh: C preprocessor, cut out the strings, qasm, qasm2rom
         --> m2m-rom.rom      firmware ROM, read by qnice.vhd at synthesis
             m2m-strings.rom  string ROM, read by qnice_wrapper.vhd
             m2m-rom.out      for the Monitor (M L) and the emulator
             m2m-rom.lis      listing with every address
```

The generated `.asm` files start with `; DO NOT MANUALLY EDIT`. Change the VHDL
instead. This is how the firmware learns the flat index of a menu line: you
write `C_MENU_KERNAL_JIFFY` in `mega65.vhd`, and the firmware uses
`C64_OSM_KERNAL_JIFFY`. All generated files, the ROMs and the listings are
ignored by git.

The last lines of the output tell you how much room is left, for example:

```text
Video filter ROM: 768 words in 3 slots.
qasm2rom: 22350 ROM lines written.
String ROM: 12995/16384 characters in 220 strings.
Shell ROM: 21652/28672 words.
```

The script fails if the ROM does not fit or if anything was placed behind the
label `END_OF_ROM`. `END_OF_ROM` has to stay the last thing before the
variables in `m2m-rom.asm`: the Shell also uses it to log the free ROM space.
The address of a label is in `m2m-rom.lis`.

## The string ROM

A string costs one word per character, and the 28,672 words of the firmware ROM
are precious. Most messages of the Shell are therefore stored in a separate
block RAM, the string ROM: device `M2M$STRROM` (`0x0007`), 16,384 characters of
8 bits, instance `i_strrom` in `M2M/vhdl/qnice_wrapper.vhd`.

In the sources you mark such strings with two comment lines:

```text
;STRROM_BEGIN
ERR_MOUNT       .ASCII_W "Error: Cannot mount SD card!\nError code: "
ERR_MOUNT_RET   .ASCII_W "\n\nPress Return to retry"
;STRROM_END
```

At build time `M2M/tools/asm_strrom.sh` cuts these lines out, places the strings
in the string ROM so that none of them crosses a 4k boundary (a string is read
through the 4k window), and puts one word per label into the firmware ROM
instead: the position of the string. These words form a table behind the marker
`;STRROM_TABLE` in `M2M/rom/strrom.asm`.

This is how it looks in one build:

```text
 firmware ROM                              string ROM (device 0x0007)
 address  content                          position  characters
 0x15BE   0x191D  ERR_MOUNT     --------->  0x191D   Error: Cannot mount SD card!\n...
 0x15BF   0x1948  ERR_MOUNT_RET --------->  0x1948   \n\nPress Return to retry
          (table STRROM$TAB)
```

So the label of such a string is a **handle**: the address of its table word
(`0x15BE`), not the address of the characters. `STRROM$OPEN` turns a handle
into a pointer: it reads the position (`0x191D`), selects the string ROM with
window 1 (`0x191D / 4096`) and returns `0x7000 + 0x091D = 0x791D`.
`STRROM$CLOSE` selects the device and the window again that were selected
before. `STRROM$OPEN` keeps them on the stack, so the two come in pairs at the
same stack level. A value that is not inside the table is left alone, so the
same routine works with handles and with ordinary pointers.

`SYSCALL(puts, 1)` (`IO$PUTS` in `M2M/rom/monitor/io_library_m2m.asm`),
`LOG_STR` (`tools.asm`), `SCR$PRINTSTR` and `SCR$PRINTSTRXY` (`screen.asm`) do
this by themselves and accept both, and so do `FATAL` and `FATAL_IDX`, which use
them. A callback can therefore return a handle as its message
(`PREP_LOAD_IMAGE`, `CUSTOM_MSG`, `PREP_START`).

Everything else needs real characters: `strlen`, `strcpy`, `strcmp` and the
other string routines of the Monitor, `M2M$CHK_EXT`, `M2M$RPL_S`,
`OPTM_LIVE_TEXT`, and any code that reads a string with `@R`. A string that is
used like this stays outside of the markers. The file extensions
(`C64_CRTFILE`, ...) and the status texts of the internal 1581 (`P1581_OSM*`)
are examples. The rule of thumb: a string that is only printed goes between the
markers, a string that is compared, copied, measured or patched goes outside.

CAUTION: a handle that reaches code which needs a pointer assembles without any
error. It prints garbage or compares wrong at run time. `strrom_test.py` checks
every use of every handle; run it after every change of the firmware.

Rules for the lines between the markers (the build stops if one is broken):
only labels, `.ASCII_W`, `.ASCII_P`, comments and empty lines; the last string
ends with `.ASCII_W`; at most 200 characters per line; no backslash in front of
a backslash or a double quote.

The string ROM exists in release builds only. If `RELEASE` is not defined (see
[Firmware in RAM](#firmware-in-ram)), the markers are plain comments and every
string is an ordinary string. The same is true for the emulator testbeds.

## Memory: what can run full

| What | Size | Used by | How you notice that it is full |
|---|---|---|---|
| Firmware ROM | 28,672 words (`0x0000` to `0x6FFF`) | code, tables, strings outside the markers | `make_rom.sh` stops: "exceeds the 28672-word Shell-ROM budget" |
| String ROM | 16,384 characters | strings between the markers | `make_rom.sh` stops: "the string ROM is full" |
| Menu heap | `MENU_HEAP_SIZE` (5824 words) | the menu, copied from `config.vhd` when it opens, and behind it the "OPTM heap" with the texts that replace `%s` | `menu_test.py verify` prints the peak; on the hardware a fatal error "Heap corruption: Hint: MENU_HEAP_SIZE" or "... OPTM_HEAP_SIZE" when the menu opens |
| File browser heap | `HEAP_SIZE` (22613 words) | the sorted list of the current directory | the browser warns "This directory contains more files than this core is able to load into memory" and shows what fits |
| File browser stack | `B_STACK_SIZE` (1024 words) | the file browser and everything it calls; it also keeps the cursor of each directory level there | a fatal error "Stack overflow: Hint: B_STACK_SIZE" when the cursors take too much; the depth in between: `stack_room_test.py`, see below |
| General stack | `STACK_SIZE - B_STACK_SIZE` (1280 words) | everything else | nothing while the Shell runs; `stack_room_test.py` checks the layout and the deepest chains that we know, see below |
| Register banks | 64 | `INCRB`, `SYSCALL(enter, 1)` | nothing on the hardware; `bankdepth_test.py` |

The sizes are constants at the end of `CORE/m2m-rom/m2m-rom.asm`. The heap and
the stacks share the RAM from `HEAP` to `0xFEE0`: every word that you give to
the menu heap is taken from the file browser. The same is true for the variables
of the Shell in front of `HEAP`. The remembered files take 1035 words of them,
1024 for the path of the folder and the three records (see
[The on-screen menu](menu.md), section "Remembered files"), in every release
build and also with all three switches off. When the menu opens for the first
time after the start, the serial log shows the numbers (`LOG_HEAP1`,
`LOG_HEAP2`): "Free menu heap space", "Free OPTM heap space", "Free space in
QNICE ROM" and the sizes of heap and stacks.

### Register banks

The QNICE of this core has 64 register banks (`SHADOW_REGFILE_SIZE` in
`M2M/vhdl/QNICE/qnice_globals.vhd`; a standard QNICE and the emulator have
256). Each `INCRB` on a call chain costs one level, each `SYSCALL(enter, 1)`
two. If a chain goes deeper than 63, nothing stops: the bank number wraps
around to 0, and the registers of the outermost routines are overwritten. The
symptoms show up much later and somewhere else.

The deepest chain is long. At the start of the core, the restore of the
remembered files runs the menu invisibly, the mount code shows a window that
waits with `HANDLE_IO`, and the write-back of a virtual drive goes into the
FAT32 library of the Monitor:

```text
 START_SHELL > RMB$RESTORE > SC$SESSION > HELP_MENU > SC$IN_SESSION
   > _RMB_SESSION > _RMB_TRY > _RMB_AUTO > SC$PRESS_IN > OPTM_RUN
   > OPTM_CB_SEL > HANDLE_MOUNTING > RMB$TELL_DUE > _RMB_TELL > HANDLE_IO
   > FLUSH_CACHE > FAT32$FILE_WB > ... > MTH$MULU         level 42 of 63
```

A keyboard shortcut that mounts a disk takes the same way from
`HANDLE_MOUNTING` on and is nearly as deep (level 40 for "Next disk").

`python3 M2M/rom/tests/bankdepth_test.py` computes this from the sources in a
second, and it fails when fewer than 8 banks are left. It assumes the worst at
the indirect call in `SC$IN_SESSION` and for the key repeat of `SC$MAIN`, and
therefore reports 46. Run it after every change that adds a routine to a call
chain or changes a frame. `--report` shows the chains hop by hop. If you add a
routine to a deep chain and it does not need R8 to R12 saved, use
`INCRB`/`DECRB` instead of `SYSCALL(enter, 1)`: one level instead of two.

### The general stack

The general stack has 1280 words (`STACK_SIZE - B_STACK_SIZE`), and nothing
checks its depth while the Shell runs. It begins right below the stack of the
file browser, at `0xFADE` (`0xFEE0`, minus the two words that `START_SHELL`
pushes, minus `B_STACK_SIZE`), and below it lies the end of the file browser
heap. That end is only in use when a directory is large. So an overflow does no
harm at first and then silently overwrites the end of the list of a large
directory, which the file browser uses again when it opens the next time.

Two things take a lot of it. The menu: `OPTM_RUN` reserves one word per menu
line on the stack (339 lines), and `OPTM_SHOW` one more when it redraws the
menu below `OPTM_RUN` after a `.crt` or a `.prg` was loaded from the visible
menu. And the FAT32 library of the Monitor, when it opens a file or changes
into a folder: `FAT32$CD_OR_OF` copies the path onto the stack (`STR$SPLIT`,
every folder of the path costs its length plus two words) and puts a directory
handle and a directory entry there (280 words), and `FAT32$DIR_LIST` collects
the long name of each directory entry on the stack, 13 words for every 13
characters. A name of 255 characters, the longest that FAT32 allows, costs 257
words in the copy and 260 words in `FAT32$DIR_LIST`.

The deepest chain that we know opens such a file below `OPTM_RUN`. A keyboard
shortcut that loads a `.crt` or a `.prg` goes this way:

```text
 MAIN_LOOP > SC$MAIN > SC_KEY > SC$PRESS > SC$SESSION > HELP_MENU
   > SC$IN_SESSION > SC$PRESS_IN > OPTM_RUN                  343 words
   > OPTM_CB_SEL > HANDLE_MOUNTING > LOAD_IMAGE > FAT32$FILE_OPEN
   > FAT32$CD_OR_OF                                          538 words
   > FAT32$DIR_LIST > FAT32$READ_FDH > ... > FAT32$CALL_DEV   1162 words in all
```

A load or a mount from the visible menu and the restore of the remembered
files take the same way from `OPTM_RUN` on and are a few words less deep. The
restore changes into the folder of a record before that, at the depth of its
session (`f32_cd` in `_RMB_AUTO`): a record of 255 characters with 124 folders
takes 926 words. The redraw of the menu after a load from the visible menu
takes 729 words. The full-system simulation of the Shell (see [Testing without
hardware](testing.md)) runs these chains with names of 255 characters in the
scenarios `lfn_key`, `lfn_menu` and `lfn_rmb`, and `stackcheck.py` compares
the lowest stack pointer of a run with the end of the heap.

`STACK_SIZE` (both stacks) reserves nothing by itself, the layout has to leave
the room:
`HEAP` + `MENU_HEAP_SIZE` + `HEAP_SIZE` + `STACK_SIZE` + 2 must not be above
`0xFEE0`, and today 28 words are left. `stack_room_test.py` checks this in
both builds, with and without `RELEASE`, and it checks that each of the two
stacks keeps at least 64 words free above its deepest chain, which it computes
from the number of menu lines and the structures of the FAT32 library. So it fails
when new variables move `HEAP` up by more than 28 words, when the menu grows by
more than about 50 lines, or when `HEAP_SIZE` grows. Then make `HEAP_SIZE`
smaller, raise `STACK_SIZE` by the same amount if the stack needs it, and
change the total of 28437 words in the comments of `m2m-rom.asm` and in
`HEAP_TOTAL` of `menu_test.py`, which checks them. Every word comes from the
file browser: an entry of its list takes the length of its name plus 7 words
(9 for a folder).

The test knows the chains only by the constants `LOAD_REST`, `PATH_REST`,
`REDRAW_REST` and `BROWSE_REST`, the words that do not depend on the menu or
on the name. A new routine on one of the chains, or a larger frame, does not
change them: run the scenarios `lfn_*` with `stackcheck.py` after such a
change, and update the constants with what the simulation shows.

### The stack of the file browser

`SELECT_FILE` switches to a stack of its own, the `B_STACK_SIZE` words (1024)
below `0xFEDE`, and the file browser and everything that it calls run on it.
Between two calls it keeps the cursor of every directory level there, one word
each, so that the browser opens again where the user left it. When the browser
ends, it checks how many words the cursors take ("Stack overflow: Hint:
B_STACK_SIZE"); how deep it goes in between, nothing checks while the Shell
runs. Below its last word, `0xFADE`, the general stack begins, and its first
words are the return addresses of `MAIN_LOOP` and `HELP_MENU`: an overflow
loses them, and the Shell starts again when the menu closes.

The deepest chain changes into a folder whose name has 255 characters:
`DIRBROWSE_READ` calls `f32_cd` with the name, and the FAT32 library takes the
same 797 words as for a file (the copy of the name, the directory handle and
entry, the long name). With the frames of the browser and the two words by
which `FB_RE_INIT` starts the stack deeper than `START_SHELL`, that is 807
words, and 217 are left for the cursors of deep folders and for the rest.
Sorting the list takes less: `_DIRBR_COMPARE` copies two names onto the stack,
517 words for two names of 255 characters. `stack_room_test.py` checks this
stack in the same way, and the scenario `lfn_dir` takes the chain.

## The file browser

`SELECT_FILE` (`selectfile.asm`) runs the browser. `DIRBROWSE_READ`
(`dirbrowse.asm`) reads the whole directory into a linked list on the file
browser heap and asks `FILTER_FILES` for every entry. Then `SLL$SORT`
(`llist.asm`, a mergesort) sorts the list: folders first (they are stored as
`<NAME>`), then the files, without regard to upper and lower case. Names that
consist only of digits are sorted by their value, so the folder `<2>` comes
before `<10>`; a file name has its extension, so `10.d64` still comes before
`2.d64`. If the heap is full, the browser sorts and shows what it has read so
far, after a warning.

The browser works with this copy of the directory. It remembers the cursor of
every directory level on its own stack, and when the same menu line opens it
again, it continues where the user left. Another menu line (a drive instead of
`CRT:`) starts again at `/c64` (`DIR_START` in `config.vhd`), because the filter
is a different one. F1 and F3 switch to the internal or the external SD card.

The browser does not know the path of the folder that it shows: it changes the
folder of `HANDLE_DEV` one step at a time. The remembered files need that path,
so `remember.asm` follows every change of the folder (`RMB$CD_PATH` before each
`DIRBROWSE_READ` of `SELECT_FILE`). [The on-screen menu](menu.md), section
"Remembered files", explains it.

**Scrolling.** If the list moves by exactly one line (cursor down on the last
row, cursor up on the first), `SCR$SCROLLINNER` (`screen.asm`) moves the
characters of the window by one line in the video RAM, and only the new entry
is printed. Every other move clears and redraws the page. The board has two
video RAMs with the same content, one for VGA and one for HDMI: QNICE writes
both and reads the one of VGA. This is the only code of the Shell that reads the
video RAM.

The screen after such a scroll has to be the same as after a complete redraw.
This works because a list only scrolls when it has more entries than the window
has rows: every row is in use before and after the scroll.
`browser_scroll_test.py` compares every session with a build in which every
scroll is a redraw.

**Key repeat.** A held cursor up or cursor down key repeats in the menus and in
the file browser (issue [#273](https://github.com/MJoergen/C64MEGA65/issues/273)).
The time is measured with `IO$CYC_MID`, the middle word of the 48-bit cycle
counter of QNICE: one count is 65536 cycles of 50 MHz, 1.31 ms. So the speed
does not depend on how busy the loop is that calls the scanner.

```text
 steps per second
  76 |                                    ......................  file browser
     |                                  .                         (KEYB$SCAN_ACC)
     |                                .
     |                             ..
     |                         ...
  20 |      +-----------------+-------------------------------  menus (KEYB$SCAN)
     |      |
   0 +------+-----------------+----------+--------------------> time after the
     0     0.3 s             1.5 s      2.9 s                    key press
```

The two profiles are tables of intervals in `M2M/rom/keyboard.asm`:
`KEYB_REP_STD` (0.3 s, then every 38 counts) for `KEYB$SCAN`, and
`KEYB_REP_ACC` for `KEYB$SCAN_ACC`, which only the file browser calls. To change
the feel, change the numbers in the tables and run `keyrepeat_test.py`. Cursor
left and right and all other keys do not repeat.

A caller that was busy for longer than an interval gets one step, not a burst,
and repeats that nobody fetches do not queue up. The profile belongs to the
call, not to the key: a key that is still held when the file browser returns to
the menu goes on repeating there, at the speed of the menu. A new caller of the
scanner belongs into the list `CALLERS` of `keyrepeat_test.py`.

## SD card and FAT32

The FAT32 library is part of the QNICE Monitor (`M2M/QNICE/monitor/`), and the
release firmware contains it. Its limits are the limits of the core:

* The card needs an MBR partition table, and the Shell always mounts partition
  1. It has to be FAT32 with 512 bytes per sector; FAT16 and exFAT do not work.
* The library can read and change files, but it cannot create a file and it
  cannot make a file longer. This is why the config file has to exist on the
  card with the right size ([The on-screen menu](menu.md) explains it) and why
  the core can only write into existing disk images.
* All virtual drives and the config file share the one 512-byte buffer of the
  SD card controller, which the library uses for its sectors. The settings are
  therefore not saved while a drive still has unsaved data; the log then says
  "New settings cannot be saved because the core is currently saving to a
  disk image".
* Right after power-on, the Shell waits until 2 seconds have passed before it
  touches the card (`WAIT_FOR_SD`, `SD_WAIT`). Many cards are not ready
  earlier.
* The back slot has priority over the bottom tray, unless the user picks a card
  in the file browser. When the active card changes, the Shell stops saving the
  settings until the next start of the core (`ROSM_INTEGRITY`), so that it never
  writes into a file on another card. So a file that is mounted after the
  change cannot be remembered either ([The on-screen menu](menu.md), section
  "Remembered files").

## Debugging

### The serial log

With a JTAG adapter, the Shell writes a log to the serial port: the name of the
core, what happens with the config file, which ROMs were loaded, the memory
usage when the menu opens, mounts and errors. Every `SYSCALL(puts, 1)` and
`LOG_STR` ends up there. How to connect a terminal is explained in
[developers.md](../developers.md#the-debug-console).

A fatal error (`FATAL`) prints its message on the screen and in the log and then
stops in the Monitor. Many texts start with the file in which the mistake is,
for example `config.vhd: The submenus in OPTM_GROUPS are not balanced`, and many
of them name the item index or an error code.

### The Monitor

Press <kbd>Run/Stop</kbd> + <kbd>Cursor Up</kbd> and then <kbd>Help</kbd> while
the C64 runs. The Shell stops and you are in the Monitor of QNICE. It prints
two addresses: `C R` with the first one returns to where you left off, `C R`
with the second one restarts the Shell. The C64 keeps running in the meantime,
but its virtual drives wait, because nobody serves them.

Useful commands (type the letters, the Monitor completes the words):

| Keys | Command |
|---|---|
| `H` | help |
| `M D` | dump memory: start and end address |
| `M C` | change a memory cell |
| `M S` | disassemble |
| `F D`, `F C`, `F R` | list a directory of the SD card, change it, load and run a `.out` file |

To look at a device, select it with `M C` at `FFF4` (device) and `FFF5`
(window) and dump `7000` and up. For example device `0100` is the RAM of the
C64. [The diagnostic device of the internal 1581](1581-diagnostics.md) is read
in this way, too.

`M L` loads pairs of address and value that you paste into the terminal (end
with CTRL-E). `M2M/tools/bin2qnice.py` turns a binary file into such pairs, one
byte per word, for example with the offset `7000` and chunks of `1000` words
for the device window.

### Firmware in RAM

A new bitstream takes long. For work on the firmware you can load it into the
RAM of a running core instead:

1. In `CORE/vhdl/globals.vhd`, set `QNICE_FIRMWARE := QNICE_FIRMWARE_MONITOR`
   and build a bitstream once. QNICE now starts the plain Monitor of QNICE.
2. In `CORE/m2m-rom/m2m-rom.asm`, comment out `#define RELEASE` and run
   `make_rom.sh`. It says `Firmware for RAM: ...`; the firmware now starts at
   `0x8000`.
3. Load `m2m-rom.out` into the running core: `M L` in the Monitor and paste the
   file into the terminal (end with CTRL-E) and start it with `C R` and the
   address `8000`. Or copy it to the SD card and load and start it with `F R`.

Such a firmware is smaller than the real one: there are no warning windows
(their texts do not fit), no string ROM, no remembered files, and the file
browser heap has only 896 words. Do not forget to switch both settings back.

### The emulator

Most of the firmware can be tested without any hardware. The QNICE emulator in
`M2M/QNICE/emulator` runs a program headless and ends at `HALT` or at
`SYSCALL(exit, 1)`:

```bash
( cd M2M/rom/tests && ../../QNICE/assembler/asm llist_test.asm )
M2M/QNICE/emulator/qnice -b 0x8000 \
    M2M/QNICE/monitor/monitor.out M2M/rom/tests/llist_test.out < /dev/null
```

A testbed includes the module under test, feeds it data, prints the results
with `SYSCALL(puts, 1)`, and a Python script checks the output. The testbeds in
`M2M/rom/tests/` work like this, and [Testing without hardware](testing.md)
explains them and the full-system simulation. The emulator has 256 register
banks, so it cannot see a bank overflow, and it has no devices of M2M: tests of
code that uses the window or the menu registers replace them with variables.

## Rules for QNICE code

* **No apostrophes in comments.** The `asm` wrapper runs the C preprocessor
  over every source, and an unpaired `'` or `"` in a comment produces a
  warning per line. Write "the stack of the caller", not "the caller's stack".
* **Keep R8 to R12 as the contract.** A routine documents its inputs and
  outputs in R8 to R12 and keeps everything else unchanged.
* **Device selection.** If your routine selects a device, the caller may lose
  its selection. Use `SAVE_DEVSEL` and `RESTORE_DEVSEL` (`tools.asm`) where it
  matters, and select your device again after a call of `HANDLE_IO` or of
  anything else that might select another one.
* **Labels.** A dollar sign in a label marks a public routine or constant of a
  module (`KEYB$SCAN`, `M2M$CSR`), a leading underscore marks an internal label
  of a module. Its variables in the `*_vars.asm` file count as part of the
  module, and a few such labels are used elsewhere (`_DIRBR_FH`,
  `_OPTM_GK_MNT`).

## Where to find it in the code

| File | What |
|---|---|
| `CORE/m2m-rom/m2m-rom.asm` | entry, callbacks of the core, strings, sizes of heap and stacks |
| `CORE/m2m-rom/shortcuts_c64.asm` | `SC_KEY`: what F9 to F14 do |
| `CORE/m2m-rom/warnings_c64.asm` | which selection needs a warning window, and the texts |
| `CORE/m2m-rom/remember_c64.asm` | the slots of the remembered files (`RMB_SLOT`) and their texts |
| `CORE/m2m-rom/make_rom.sh` | the build, generated files, ROM budget |
| `M2M/rom/main.asm` | release build (Monitor in ROM) or firmware in RAM |
| `M2M/rom/shell.asm` | `START_SHELL`, `MAIN_LOOP`, `HANDLE_MOUNTING`, `LOAD_IMAGE`, `HANDLE_IO`, `FATAL` |
| `M2M/rom/options.asm` | `HELP_MENU`, config file, `OPTM_CB_SEL`, `OPTM_CB_SHOW` |
| `M2M/rom/menu.asm`, `menu_struct.asm`, `optm_deps.asm` | the menu engine |
| `M2M/rom/selectfile.asm`, `dirbrowse.asm`, `llist.asm` | the file browser |
| `M2M/rom/keyboard.asm` | keyboard scanner and key repeat |
| `M2M/rom/screen.asm` | the windows of the OSM, printing, scrolling |
| `M2M/rom/vdrives.asm` | the virtual drives |
| `M2M/rom/crts-and-roms.asm` | loading ROMs, `.crt` and `.prg` files |
| `M2M/rom/shortcuts.asm`, `warnings.asm`, `whs.asm` | shortcuts, warning windows, help pages |
| `M2M/rom/remember.asm`, `remember_vars.asm` | the remembered files: records, path of the folder, restore at the start |
| `M2M/rom/strrom.asm`, `M2M/tools/asm_strrom.sh` | the string ROM |
| `M2M/rom/sysdef.asm` | registers, devices and constants of M2M |
| `M2M/rom/monitor/` | our changed files of the QNICE Monitor (its `README.md` lists the changes) |
| `M2M/vhdl/QNICE/qnice.vhd` | the CPU, the registers at `0xFFE0` and up, the window |
| `M2M/vhdl/qnice_wrapper.vhd` | the devices of the framework, the string ROM |
| `M2M/QNICE/doc/intro/qnice_intro.tex` | the QNICE CPU, short and complete |

## How to test a change

Everything below runs without hardware, most of it in seconds. The whole
firmware group takes about a quarter of an hour, so run it before a commit.

| You changed | Run |
|---|---|
| any `.asm` of the Shell or of the core | `CORE/m2m-rom/make_rom.sh`, `bankdepth_test.py`, `strrom_test.py` |
| the menu engine (`menu.asm`, `menu_struct.asm`, `optm_deps.asm`) | `menu_test.py run` |
| saving and loading the settings, invisible settings | `rosm_save_test.py`, `cfm_test.py`, `config_file_test.py` |
| `SUBMENU_SUMMARY` | `summary_test.py` |
| shortcuts, mounting, `<Saving>`, the hidden menu | `shortcuts_test.py`, `next_disk_test.py`, `mount_reject_test.py`, `saving_text_test.py`, `hidden_redraw_test.py` |
| `HANDLE_MOUNTING`, `LOAD_IMAGE`, the wait for the drives before a file is loaded | `load_wait_test.py`, `mount_reject_test.py` |
| the remembered files, the path code in `selectfile.asm` and `vdrives.asm` | `remember_test.py`, `remember_path_test.py`, `config_file_test.py`, `mount_reject_test.py`, `crt_unload_test.py` |
| key repeat | `keyrepeat_test.py` |
| `HEAP_SIZE`, `STACK_SIZE`, new variables, a longer menu | `stack_room_test.py` |
| a call chain that opens a file, or the frame of a routine on such a chain | the scenarios `lfn_key`, `lfn_menu` and `lfn_rmb` of the full-system simulation with `stackcheck.py` (see [The general stack](#the-general-stack)) |
| file browser, scrolling, `llist.asm` | `browser_scroll_test.py` |
| loading ROMs and `.crt` files | `jiffy_test.py`, `crt_unload_test.py` |
| `OSM_SEL_PRE`, `OSM_SEL_POST`, `OPTM_CB_SEL`, warning windows | `warnings_test.py` |
| `strrom.asm`, `asm_strrom.sh`, `IO$PUTS`, `LOG_STR`, `SCR$PRINTSTR` | `strrom_tool_test.py`, `strrom_sim_test.py` |
| the FAT32 or SD card library of the Monitor | `M2M/QNICE/test_programs/fat32_chain.py`, `fat32_lba.py`, `fat32_multiwrite.py`, and the whole firmware group: the Shell ROM contains these libraries |

The tests without a path are in `M2M/rom/tests/`; start them with `python3`.
They assemble in that folder with one fixed temporary file, so run them one
after the other. `M2M/rom/tests/README.md` describes each test.

On the hardware, open the menu once and read the serial log: it shows the free
heap and ROM space.
