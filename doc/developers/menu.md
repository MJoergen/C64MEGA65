# The on-screen menu

Press <kbd>Help</kbd> and the menu appears over the picture of the C64. This
chapter explains how the menu is defined in `config.vhd`, how a selection gets
from the keyboard into a bit of the core, how the settings are saved on the SD
card, and how you add a new menu item without breaking anything.

The menu is drawn by the firmware on QNICE. If QNICE, the Shell and the 4k
window are new to you, read [The Shell](firmware.md) first, at least up to the
callbacks.

* [A small example](#a-small-example)
* [Groups, switches and the other flags](#groups-switches-and-the-other-flags)
* [One line, one index, one bit, one byte](#one-line-one-index-one-bit-one-byte)
* [Submenus and the summary in %s](#submenus-and-the-summary-in-s)
* [Lines that change while the menu is open](#lines-that-change-while-the-menu-is-open)
* [Lines that are only there sometimes](#lines-that-are-only-there-sometimes)
* [The way of a key press](#the-way-of-a-key-press)
* [The config file](#the-config-file)
* [Invisible settings](#invisible-settings)
* [Remembered files](#remembered-files)
* [Warning windows](#warning-windows)
* [Keyboard shortcuts run the menu invisibly](#keyboard-shortcuts-run-the-menu-invisibly)
* [Help pages](#help-pages)
* [How to add a menu item](#how-to-add-a-menu-item)
* [Typical mistakes](#typical-mistakes)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)

## A small example

The real menu has 339 lines. Here is a small one with 14 lines that uses the
same building blocks. It is defined by two constants in `CORE/vhdl/config.vhd`
that have to fit together line by line: `OPTM_ITEMS`, the text, and
`OPTM_GROUPS`, one integer per line that says what the line is.

```vhdl
constant OPTM_ITEMS : string :=
   " C64 for MEGA65\n"        &   --  0
   "\n"                       &   --  1
   " Model: %s\n"             &   --  2
   " Model\n"                 &   --  3
   "\n"                       &   --  4
   " PAL\n"                   &   --  5
   " NTSC\n"                  &   --  6
   "\n"                       &   --  7
   " Back\n"                  &   --  8
   " Flip joystick ports\n"   &   --  9
   "\n"                       &   -- 10
   " About & Help\n"          &   -- 11
   "\n"                       &   -- 12
   " Close Menu\n";               -- 13

constant OPTM_GROUPS : OPTM_GTYPE := (
   OPTM_G_HEADLINE,                                    --  0 C64 for MEGA65
   OPTM_G_LINE,                                        --  1
   OPTM_G_SUBMENU,                                     --  2 opens "Model: %s"
   OPTM_G_HEADLINE,                                    --  3 Model
   OPTM_G_LINE,                                        --  4
   OPTM_G_MACHINE_MODE  + OPTM_G_STDSEL,               --  5 PAL (default)
   OPTM_G_MACHINE_MODE,                                --  6 NTSC
   OPTM_G_LINE,                                        --  7
   OPTM_G_CLOSE         + OPTM_G_SUBMENU,              --  8 closes "Model: %s"
   OPTM_G_FLIP_JOYS     + OPTM_G_SINGLESEL + OPTM_G_START, --  9
   OPTM_G_LINE,                                        -- 10
   OPTM_G_ABOUT_HELP    + OPTM_G_HELP,                 -- 11
   OPTM_G_LINE,                                        -- 12
   OPTM_G_CLOSE                                        -- 13
);
```

`OPTM_SIZE` is the number of lines (14 here), and `OPTM_DY` the height of the
largest view. This is what the user sees:

```text
   main menu                          after Return on "Model: PAL"
  +-------------------------+        +-------------------------+
  | C64 for MEGA65          |        | Model                   |
  |-------------------------|        |-------------------------|
  | Model: PAL              |        |*PAL                     |
  | Flip joystick ports     |        | NTSC                    |
  |-------------------------|        |-------------------------|
  | About & Help            |        | Back                    |
  |-------------------------|        +-------------------------+
  | Close Menu              |
  +-------------------------+
```

The Shell prints the mark of a selected line into the first column, where the
text has its leading space: a dot for an item of a group (shown as `*` here) and
`=` for a switch that is on. Every line that can be selected therefore starts
with a space.

Two details of `OPTM_ITEMS` cause trouble again and again. Every line ends with
`\n`, also the last one, and an empty line is only `"\n"`. And VHDL strings have
no escape sequences: `\n` is two characters, a backslash and an `n`, which the
Shell interprets. The whole string is read through one 4k window, so it has to
stay below 4096 characters (3556 today).

## Groups, switches and the other flags

The low byte of each `OPTM_GROUPS` entry is the **group id**, a number from 1
to 254 that you give a name in `config.vhd`, for example
`constant OPTM_G_MACHINE_MODE : integer := 22`. All lines with the same id form
a group, and one item of a group is selected at a time: radio
buttons. "PAL" and "NTSC" above are such a group. Which one is selected when
there is no config file is set by `OPTM_G_STDSEL`.

A line with `OPTM_G_SINGLESEL` is a **switch** of its own: on or off. It still
needs a group id, and it has to be a unique one ("Flip joystick ports" above).
In the source code the groups are called "multi-select" and the switches
"single-select".

The other flags are added to the group id:

| Flag | Meaning of the line |
|---|---|
| `OPTM_G_TEXT` (0) | text that cannot be selected |
| `OPTM_G_HEADLINE` | like text, but in a brighter color |
| `OPTM_G_LINE` | a horizontal line; the text in `OPTM_ITEMS` is empty |
| `OPTM_G_STDSEL` | selected by default (the factory setting) |
| `OPTM_G_START` | the cursor starts here; once, on a line of the main menu |
| `OPTM_G_SINGLESEL` | a switch |
| `OPTM_G_SUBMENU` | opens a submenu; together with `OPTM_G_CLOSE` it closes one ("Back") |
| `OPTM_G_CLOSE` | closes the menu |
| `OPTM_G_MOUNT_DRV` | the mount line of a virtual drive: the first such line is drive 8, the second drive 9 |
| `OPTM_G_LOAD_ROM` | the load line of a file: the first one is `PRG:`, the second `CRT:` (the order of `C_CRTROMS_MAN` in `globals.vhd`) |
| `OPTM_G_HELP` | opens a help page: the first such line opens `WHS(1)`, the second `WHS(2)` |
| `OPTM_DEP(...)`, `OPTM_DEP2(...)` | the line is only visible in some cases, see below |

The flags are bits of one integer, and `OPTM_G_MOUNT_DRV`, `OPTM_G_LOAD_ROM`,
`OPTM_G_HELP` and `OPTM_G_SUBMENU` contain the bit of `OPTM_G_SINGLESEL`: for the
menu engine they are special switches. Give every switch, mount line and load
line a group id that no other line uses: the callbacks and the Shell tell the
lines apart by it.

## One line, one index, one bit, one byte

Count the lines of `OPTM_ITEMS` from 0, including headlines, separators and the
lines inside of submenus. This number is the **flat index** of a line. The bit
in the hardware, the names in the sources and the byte in the config file all
come from it:

```text
 flat index      0  1  2  3  4  5  6  7  8  9 10 11 12 13
 line            C  -  M  M  -  P  N  -  B  F  -  A  -  C
 menu bit        0  0  0  0  0  1  0  0  0  0  0  0  0  0    osm_control(13 downto 0)
 config file    00 00 00 00 00 01 00 00 00 00 00 00 00 00    bytes 0 to 13
```

* **A bit in the hardware.** QNICE holds a register of 512 bits, one per line
  (`M2M$CFM_DATA`, 32 banks of 16 bits selected by `M2M$CFM_ADDR`). It reaches
  `mega65.vhd` as `qnice_osm_control_i` in the QNICE clock domain and as
  `main_osm_control_i` in the clock domain of the C64. Bit 6 is 1 while "NTSC"
  is selected. Lines that cannot be selected keep their bit at 0.
* **A name in `mega65.vhd`.** For each bit that the core uses there is a
  constant, `constant C_MENU_MACHINE_NTSC : natural := 6;` in the example (39 in
  the real menu), and the core reads `main_osm_control_i(C_MENU_MACHINE_NTSC)`.
* **A name in the firmware.** `make_rom.sh` turns every `C_MENU_*` into a
  `C64_OSM_*` and every decimal `OPTM_G_*` into a `C64_OPTM_G_*` in
  `CORE/m2m-rom/osm_const.asm`, so the callbacks can say
  `C64_OSM_MACHINE_NTSC` instead of 39.
* **A byte in the config file.** Byte 6 of the file is 1 or 0.

The consequence: if you add a line at index 10, every line behind it moves by
one, and so does every `C_MENU_*` constant behind it, and every byte of the
config file. Nobody warns you if a constant points to the wrong line. The core
then quietly reads the bit of the neighbor line. This is why there is a golden
model of the menu in `M2M/rom/tests/menu_test.py`: it computes the constants
from the structure of the menu, and `menu_test.py verify` compares them with
`config.vhd` and `mega65.vhd`. The recipe at the end shows how to use it.

## Submenus and the summary in %s

A submenu is a bracket in `OPTM_GROUPS`: a line with `OPTM_G_SUBMENU` opens it,
a line with `OPTM_G_SUBMENU + OPTM_G_CLOSE` closes it, and everything in between
belongs to it. Submenus can be nested to any depth: put a complete bracket into
another one. The opening line is the label of the submenu in the parent menu,
and it is not shown inside. The closing line ("Back") is shown inside and leads
back to the parent. <kbd>Run/Stop</kbd> does the same.

A `%s` in the opening line is replaced when the menu is drawn:

```text
 " Model: %s\n"   -->   Model: PAL           (no turbo)
                  -->   Model: PAL C128 2x   (turbo on, from SUBMENU_SUMMARY)
```

Without help from the core, the Shell takes the first item of a group inside
the submenu that is selected and visible (`OPTM_SUMM_SCAN` in
`menu_struct.asm`). The callback `SUBMENU_SUMMARY` in
`CORE/m2m-rom/m2m-rom.asm` can return its own text instead. It returns 0 for
all lines but these three:

| Line | What the C64 core shows |
|---|---|
| `Model: %s` | `PAL` or `NTSC`; while a turbo mode is on also the mode and the speed: `PAL C128 2x` |
| `Kernal: %s` | the selected Kernal; for JiffyDOS also the drive whose JiffyDOS ROM was loaded: `JiffyDOS 1541`, or `Jiffy 1541+1581` for both, because the long form does not fit into 25 columns |
| `Volume: %s` | the volume; while a stereo SID is selected also the Stereo Mix: `80% Wide` (`Stereo`, `Wide`, `Narrow` or `Mono`) |

The callback finds the lines by their flat index (`C64_OSM_MODEL`, ...) and
takes most words out of `OPTM_ITEMS`, so a renamed item needs no change of the
firmware. A text that is too long is cut at the width of the menu.

There are two more kinds of `%s` lines. A mount line (`" 8:%s\n"`) shows
`<Mount Drive>` or the name of the disk image, and `<Saving>` while the drive
writes the image back to the SD card. A load line (`" CRT:%s\n"`) shows
`<Load>` or the name of the file. The three texts are `OPTM_S_MOUNT`,
`OPTM_S_CRTROM` and `OPTM_S_SAVING` in `config.vhd`.

Each `%s` costs memory: the replaced line is built in the menu heap, one buffer
of the width of the menu per submenu, per mount line and per load line, plus a
parking place per drive for the text behind `<Saving>`.

## Lines that change while the menu is open

A `%s` is only filled in when the menu is drawn. The status line of the
internal 1581 changes while the user looks at it:

```text
  8:Internal 1581              idle
  8:Internal 1581 Motor        the motor turns
  8:Internal 1581 Head         the head steps
  8:Internal 1581 Reading      a sector is read
  8:Internal 1581 Writing      a sector is written
  8:Internal 1581 Format       a track is written
  8:Internal 1581 Busy         a disk image drive (8 or 9) is busy or has
                               unsaved data
```

The line in `OPTM_ITEMS` is a text line (`OPTM_G_TEXT`) that ends with
spaces, `" 8:Internal 1581        \n"`, and that is only visible while drive 8 is
in the mode "Internal 1581" (`OPTM_DEP`). The callback `HANDLE_CORE_IO` in
`CORE/m2m-rom/m2m-rom.asm`, which `HANDLE_IO` calls all the time, reads the
diagnostic device of the internal 1581 about 95 times per second and gives a
new label of 23 characters to `OPTM_LIVE_TEXT` (`menu.asm`) when the state
changes. `OPTM_LIVE_TEXT` overwrites the characters of the item in the copy of
`OPTM_ITEMS` on the heap and paints them at once if the line is visible. It
keeps the frame, the mark and the colors, so the menu is not redrawn. Its
input is the flat index of the line, an offset, the new text and its length,
and the new text has to be exactly as long as the part that it replaces.

`HANDLE_CORE_IO` does nothing while the main menu is not on the screen. Which
state is which label: `P1581_CLASSIFY` and the tables `P1581_OSM_STR8` and
`P1581_OSM_STR9`.

## Lines that are only there sometimes

Some lines make sense only in some cases. "Turbo speed" is useless while the
turbo is off, and the HDMI display modes of PAL are wrong in NTSC. Such a line
gets `OPTM_DEP(mother, item)` added to its group entry: it is visible only while
item `item` of the group `mother` is selected. `OPTM_DEP2(mother, a, b)` makes
it visible for two items.

```vhdl
OPTM_G_HDMI_MODES_PAL  + OPTM_G_STDSEL + OPTM_DEP(OPTM_G_MACHINE_MODE, 0), -- 720p 50 Hz
OPTM_G_HDMI_MODES_NTSC + OPTM_G_STDSEL + OPTM_DEP(OPTM_G_MACHINE_MODE, 1), -- 720p 59.94 Hz
```

This changes only what the user sees. A hidden line keeps its bit, its byte in
the config file and its selection. So PAL and NTSC each remember their own
display mode, and the VHDL decides which group counts: `qnice_video_mode_o` in
`mega65.vhd` looks at `C_MENU_MACHINE_NTSC` first and then at the group of that
standard.

The rules, checked by the Shell at start-up (a fatal error names the line):

* The mother is a group (items 0 to 3 can be used) or a switch (item 0: visible
  while it is off, item 1: while it is on).
* All lines of one group carry the same dependency.
* A mother must not depend on anything itself: no chains.
* Submenu brackets, the line that closes the menu, load lines and help lines
  cannot be dependent. Mount lines and the start line can.

`OPTM_DY` counts the lines that can be visible at the same time, not all lines:
"8:%s" and "8:Internal 1581" are never visible together. `menu_test.py verify`
computes the right value.

## The way of a key press

Let us follow the user who selects "NTSC" in the submenu "Model".

```text
 MEGA65 keyboard
   |  m2m_keyb.vhd: 14 keys of the Shell as bits, low active
   v
 M2M$KEYBOARD (0xFFE8)
   |  KEYB$SCAN, KEYB$GETKEY (keyboard.asm)
   v
 MAIN_LOOP --> HELP_MENU (options.asm)        Help: copy the menu from config.vhd
                 |                             into the menu heap, draw it
                 v
               OPTM_RUN (menu.asm)  <------ OPT_MENU_GETKEY: HANDLE_IO, keys
                 |  Return on "NTSC": PAL off, NTSC on (selection on the heap)
                 v
               OPTM_CB_SEL (options.asm)
                 |  OSM_SEL_PRE (m2m-rom.asm): warning window? may cancel
                 |  help line? mount or load line? -> HANDLE_HELP, HANDLE_MOUNTING
                 |  copy the selection of all lines into M2M$CFM_DATA, bit by bit
                 |  OSM_SEL_POST (m2m-rom.asm): reset the C64? new HDMI filter?
                 v
 qnice.vhd: control_m_o(511 downto 0)
   |  framework.vhd: xpm_cdc_array_single, two flip-flops per bit
   v
 mega65.vhd: main_osm_control_i(C_MENU_MACHINE_NTSC) --> c64_ntsc --> main.vhd
```

The core sees the change while the menu is still open. When the menu closes,
`ROSM_SAVE` writes the config file if anything has changed since the menu was
opened.

The keys of the menu: <kbd>Cursor up</kbd> and <kbd>Cursor down</kbd> move (and
repeat while held), <kbd>Cursor left</kbd> and <kbd>Cursor right</kbd> jump to
the first and the last line, <kbd>Return</kbd> selects, <kbd>Space</kbd> selects
in a different way on mount and load lines (unmount, unload),
<kbd>Run/Stop</kbd> goes one level up (in the main menu it closes the menu) and
<kbd>Help</kbd> closes the menu.

CAUTION: `OPTM_CB_SEL` copies the selection of the menu lines into
`M2M$CFM_DATA` one bit at a time, in the order of the flat index, and every bit
crosses into the clock domain of the C64 on its own. So when "NTSC" replaces
"PAL", the core sees neither of them for a short time; in the other direction it
sees both. Decode a group so that this does not hurt: with a priority and a
default (`qnice_video_mode_o`), or with a register that keeps its value while no
bit of the group is set (`volume_decode_proc` and `stereo_mix_decode_proc` in
`mega65.vhd`).

`OSM_SEL_PRE` runs before the Shell applies the selection. At this time the
menu engine has already changed the selection on the heap, but `M2M$CFM_DATA`
and therefore the core still have the old state. So this is where the core
checks and warns, and where it can cancel the selection. Returning
`OSM_SEL_CANCEL` in R8 undoes the selection: the Shell copies the old state from
`M2M$CFM_DATA` back to the heap, redraws the menu and does nothing else.

`OSM_SEL_POST` runs after the bits are written. The C64 core uses it to reset
the C64 after a change of the Kernal, the Expansion Port mode, the REU or RR-Net
(`RESET_CORE`). A change between PAL and NTSC resets the C64 in `main.vhd`
itself, see [Clocks and resets](clocks-and-resets.md).

To read or change a setting from the firmware, use the routines of
`M2M/rom/tools.asm`. All of them take the flat index. `M2M$GET_SETTING` reads
the bit. `M2M$SET_SETTING` changes only this one bit, so in a group you have to
clear the old item yourself. `M2M$FORCE_MENU` changes the bit and the menu on
the screen and clears the old item of a group; it needs the data of the running
menu, so use it in the callbacks of the menu, for example in `OSM_SEL_PRE`.

## The config file

The settings are saved in `/c64/c64mega65-<version>.cfg` on the SD card, where
the version is `CORE_VERSION` in `config.vhd` (`CFG_FILE`). The file has one
byte per line of the menu, one byte per invisible setting and then the records
of the [remembered files](#remembered-files): `OPTM_SIZE + OPTM_FLAGS +
RMB_FILES x RMB_PATH_SIZE` bytes, 1114 today. Byte n of the first part is 1 if
line n is selected, else 0.

The FAT32 code of QNICE can change a file, but it cannot create one and it
cannot make one longer. So the file has to be on the card already, with the
right size:

```bash
cd M2M/tools
./make_config.sh c64mega65-WIP-V6-A33.cfg auto
```

`auto` reads `OPTM_SIZE`, `OPTM_FLAGS`, `RMB_FILES` and `RMB_PATH_SIZE` from
`config.vhd` and writes that many bytes `0xFF`. `make_release.py` puts such a
file into every release.

What the Shell does with the file:

```text
 start of the core (HELP_MENU_INIT)
   SAVE_SETTINGS false?            -> factory defaults (OPTM_G_STDSEL), never save
   no SD card, no file?            -> factory defaults, never save
   wrong size?                     -> "Corrupt config file": factory defaults,
                                      never save
   first byte 0xFF?                -> "New config file": factory defaults,
                                      save on the next change
   a menu byte or a flag that is   -> fatal error "Settings file: Corrupt:
   not 0 or 1?                        Illegal config value."
   else                            -> read the bytes into M2M$CFM_DATA,
                                      then the records (RMB$READ)

 menu closed (ROSM_SAVE)
   nothing changed since the menu opened,  -> nothing
   no remembered file changed
   a virtual drive has unsaved data        -> not saved (the log says why)
   the SD card was changed since the start -> not saved until the next start
   else                                    -> write all bytes
```

A save that was skipped because a drive had unsaved data is not tried again.
The next opening of the menu takes the current state as the old one, so the
change goes into the file only together with the next change of a setting. Only
a keyboard shortcut (`ROSM_FORCE`) and a changed record of the remembered files
try again.

Mount and load lines are always written as 0. A remembered disk image or `.crt`
is a record behind the menu bytes, see [Remembered files](#remembered-files). A
new version has a new file name, so a version never reads the settings of
another one. The bytes of another version mean other things, even if the size
is the same by chance. The serial log tells you which case applies ("Using
config file", "New config file found", "Corrupt config file", ...).

## Invisible settings

Some settings need to be saved but do not belong into the menu. Today all of
them are the boxes "Do not show this warning again" of the warning windows.
They are defined at the end of the menu part of `config.vhd`:

```vhdl
constant OPTM_FLAGS              : natural := 7;
constant OPTM_FLAG_WARN_REU      : natural := 0;
...
constant OPTM_FLAG_WARN_IEC      : natural := 6;
```

Flag n follows the menu lines: it is bit `OPTM_SIZE + n` of the menu state and
byte `OPTM_SIZE + n` of the config file. The firmware reads and writes it like a
menu line, with `M2M$GET_SETTING` and `M2M$SET_SETTING` and the index
`@OPTM_ICOUNT + n`; `make_rom.sh` exports the numbers as `C64_FLAG_*`. A flag
costs neither menu heap nor stack, and nothing in VHDL uses its bit.
`OPTM_SIZE + OPTM_FLAGS` must not be larger than 512; the Shell checks this at
start-up. Number the flags from 0 without a gap: `warnings_c64.asm` relies on
it.

## Remembered files

With a switch in the menu, the core remembers the disk image of drive 8, the
disk image of drive 9 and the `.crt` that the user loaded, and brings them back
when it starts ([issue #32](https://github.com/MJoergen/C64MEGA65/issues/32)).
Like on real hardware, a disk stays in the drive and a cartridge stays in the
slot until somebody takes it out.

The switches are the section "Remember" at the end of "Advanced Settings". All
three are off by default. The switch of a drive is only visible while the drive
is in one of the two "Disk Image" modes (`OPTM_DEP2`):

```text
 Remember
 ---------------------------
 =Disk in drive 8              only in a Disk Image mode of drive 8
  Disk in drive 9              only in a Disk Image mode of drive 9
 =Cartridge (CRT)
 ---------------------------
 Back
```

The VHDL does not use the three bits. `C_MENU_RMB_DRV8`, `C_MENU_RMB_DRV9` and
`C_MENU_RMB_CRT` are in `mega65.vhd` only so that `make_rom.sh` makes the names
`C64_OSM_RMB_*` for the firmware.

The code is split like the warning windows: the machinery is in
`M2M/rom/remember.asm` (variables in `remember_vars.asm`), and what only the
core knows is in `CORE/m2m-rom/remember_c64.asm`. The three things that can be
remembered are called slots: slot 0 is drive 8, slot 1 is drive 9 and slot 2 is
the `.crt` of the line `CRT:%s` (the line `PRG:` is no slot). The callback
`RMB_SLOT` tells the Shell for each slot its drive or CRT/ROM number, the menu
line of its switch, whether its device is there, and its step in the order of
the restore.

### What is remembered and what forgets

The record of a slot is the path of a file on the SD card, for example
`/c64/games/Foo.d64`, or it is empty. A new file on a slot replaces the old one,
and only the user makes the core forget a file:

| What happens | The record |
|---|---|
| a file is mounted or loaded on the slot: in the menu, with a shortcut, with "Next disk", or in the window of the restore | the path of the new file |
| <kbd>Space</kbd> on the menu line of the slot unmounts the drive or unloads the `.crt` | empty |
| "Forget this file" in the window of the restore | empty |
| the user switches the switch on or off while the slot is empty | empty |
| the user switches the switch off while the slot is filled | stays |
| a reset unmounts the drive ("Unmount on reset", also the reset of a `.prg` load), a long press of the reset button, power-off | stays |
| <kbd>Space</kbd> does nothing, because a drive holds unsaved data | stays |
| "Not now" in the window of the restore, <kbd>Run/Stop</kbd> at the start, the device of the slot is not there | stays |

Why a reset does not make the core forget: "Unmount on reset" is on by default,
so with the factory settings every reset ejects the disks, also the reset of
loading a `.prg` (issue
[#275](https://github.com/MJoergen/C64MEGA65/issues/275)). If that counted,
"Remember" would be of no use for most people. It also keeps the code simple.
The Shell learns that the hardware unmounted a drive only when it reads
`VD_DRV_MOUNT`, and it does that only while the menu is open (`_OPTM_GK_MNT`).
So nothing polls the hardware, and every change of a record happens inside a
menu session, visible or invisible, and is saved at its end.

The record follows the slot also while the switch is off. Only the config file
gets 256 zero bytes for a slot whose switch is off. So switching the switch on
remembers the file that is in the slot at that moment. Every change of the
switch while the slot is empty drops the record: a reset may have unmounted the
drive since the file was noted, and the next start must not bring back a file
that was not in the slot when the user decided.

### The records in the config file

The records follow the invisible settings in the config file, one per slot,
`RMB_PATH_SIZE` (256) bytes each: the characters of the path, then zero bytes.
`RMB_FILES` (3) and `RMB_PATH_SIZE` are constants in `config.vhd` next to
`OPTM_FLAGS`. `make_rom.sh` exports both and their product `RMB_CFG_BYTES` to
`globals.asm`, and `make_config.sh auto` adds the records to the size:

```text
 byte 0                   339     346           602           858          1114
      +-------------------+-------+-------------+-------------+-------------+
      | menu lines        | flags | record 0    | record 1    | record 2    |
      | 0 or 1 each       |       | drive 8     | drive 9     | .crt        |
      +-------------------+-------+-------------+-------------+-------------+

 record 0:  / c 6 4 / g a m e s / F o o . d 6 4  00 00 00 ... 00   (256 bytes)
```

A path has at most 255 characters, so at least one zero byte follows it. The
order of the records is the order of the slots in `RMB_SLOT`.

At the start, `HELP_MENU_INIT` reads the menu bytes and then calls `RMB$READ`.
A record counts if its switch is on, its first byte is `/`, it contains a zero
byte and its last character before the zero byte is not `/`. Every other record
is empty in RAM. That is never an error: a new config file is all `0xFF`. Any
other byte value is fine. The FAT32 library keeps only the low byte of each
UTF-16 character of a long name, so a name can contain any byte from 1 to 255,
and the same conversion happens when the file is opened again. With the factory
defaults (no file, wrong size, new file) every record is empty.

`ROSM_SAVE` writes the menu bytes and the invisible settings and then calls
`RMB$WRITE`: for each slot the path and zero bytes if its switch is on, else 256
zero bytes.

### The path of the active folder

The file browser does not know the path of the folder that it shows.
`SELECT_FILE` changes the active folder of `HANDLE_DEV` one step at a time: with
the start path from `config.vhd`, with `/` when that path does not exist, with
the name of a subfolder, or with `..`. And `VD_NEXT_DISK` jumps into the folder
of a disk image by its start cluster. A FAT32 folder does not know its own name,
so the path cannot be read back later. This is why `remember.asm` follows every
change and keeps the path in `RMB_FOLDER` (256 words), with a state in
`RMB_FLD_ST`:

| State | `RMB_FOLDER` |
|---|---|
| exact | the path of the folder, for example `/c64/games`; empty for the root folder |
| too long | the deepest folder whose path fits; `RMB_FLD_DEEP` counts the levels below it, so that `..` gets back to exact |
| unknown | not valid; the state after the start of the Shell, and after "Next disk" on a drive whose record is empty |

These places change the path:

| Where | Call | The path afterwards |
|---|---|---|
| `_S_CD_AND_READ` and `_S_ERR_PNF` in `SELECT_FILE` | `RMB$CD_PATH`, right before `DIRBROWSE_READ` | follows the path for `f32_cd`, part by part |
| `_HM_SDUNMOUNTED` in `HANDLE_MOUNTING`, and `_RMB_AUTO` | `RMB$ROOT`, after `f32_mnt_sd` | the root folder |
| `_VDNX_READ` in `VD_NEXT_DISK` | `RMB$NXT_DIR` | the folder part of the record of the drive, or unknown if the record is empty |
| `_RMB_AUTO` (the restore) | `_RMB_SETFLD` | the folder part of the record |

`RMB$CD_PATH` runs before `DIRBROWSE_READ`, because the name of a subfolder is
in the directory list on the heap, which `DIRBROWSE_READ` overwrites. If the
change of folder fails, `HANDLE_DEV` stays where it was, but then `SELECT_FILE`
goes to `/`, and that sets the path again. Every other error of the browser is
fatal. `RMB$NXT_DIR` can take the folder from the record, because every mount
goes through `RMB$NOTE`: the record of a mounted drive is the path of its image
or empty.

### Where a record changes and when it is saved

| Where | Routine | The record |
|---|---|---|
| `_HM_SDMOUNTED6A` in `HANDLE_MOUNTING`: `LOAD_IMAGE` has accepted the file | `RMB$NOTE` | the path of the folder, `/` and the name of the file; empty if the path of the folder is not exact or the result is longer than 255 characters |
| `_HM_MOUNTED_C`: Space unmounts the drive | `_HM_FORGET`, `RMB$FORGET` | empty |
| `_HM_UNLOADED`: Space on a loaded `.crt` | `_HM_FORGET`, `RMB$FORGET` | empty, but only if `CRTROM_MAN_LDF` is 0 afterwards: `UNLOAD_CRTROM` also reports "handled" when it ignored Space because a drive holds unsaved data |
| `RMB_C64_POST`, called by `OSM_SEL_POST`: a switch changed | `RMB$SWITCH` | switched on or off while the slot is empty: empty |
| `_RMB_TRY`: "Forget this file" | `_RMB_DROP` | empty |

`RMB$NOTE` finds the slot with `RMB_SLOT` and returns at once for everything
that is no slot, like the line `PRG:`. When the restore mounts the file of a
record, the record already is the path of that file and does not change
(`RMB_PRESEL`).

Each slot has a dirty flag in `RMB_DIRTY`, set only when its record really
changes. `ROSM_SAVE` saves when `ROSM_FORCE` is set, when `ROSM_CHANGES` finds
a changed setting, or when `RMB$DIRTY` finds a dirty slot whose switch is on (a
slot with its switch off gets zero bytes anyway). `RMB$SAVED` clears the flags
after the flush. While a drive holds unsaved data, nothing is saved (see [The
config file](#the-config-file)). If a record is dirty then, `ROSM_SAVE` calls
`SC$SAVE_LATER`, and the save is tried again every three seconds until it
works.

Two things cannot be remembered. If the switch of the slot is on, a small
window tells the user (`_RMB_TELL`, a text and "Press Space to continue."):

* The path of the folder is unknown or the path of the file is longer than 255
  characters (`RMB_W_LONG`). The record is empty then.
* The active SD card changed since the core started, so `ROSM_INTEGRITY` has
  stopped saving the settings until the next start (`RMB_W_NOSAVE`). This
  window comes once per start of the core, and only if there was a config file
  at the start.

`RMB$NOTE` only decides which window is due (`RMB_PEND`). `RMB$TELL_DUE` shows
it at `_HM_SDMOUNTED7`, where a mount or a load in `HANDLE_MOUNTING` ends, after
`VD_STROBE_IM` (the reason is the first of the traps below). `RMB$SWITCH` shows
the same windows when the user switches a switch on while the slot holds such a
file, and then draws the menu again.

### The restore at the start

`START_SHELL` calls `RMB$INIT` before `HELP_MENU_INIT` and `RMB$RESTORE` right
before the main loop:

```text
 START_SHELL
   RMB$INIT          every record empty, the path of the folder unknown
   HELP_MENU_INIT    menu bytes and invisible settings, then RMB$READ
   CRTROM_AUTOLOAD   JiffyDOS and the other ROMs
   RP_SYSTEM_START   the C64 leaves its reset
   PREP_START
   START_CONNECT     333 ms later: keyboard and joysticks
   RMB$RESTORE       nothing to restore: return at once
                     Run/Stop held: one line in the log, return
                     else one invisible menu session (SC$SESSION):
                       step 1: disks of the drives with "Unmount on reset" off
                       step 2: the .crt
                       step 3: disks of the drives with "Unmount on reset" on
 MAIN_LOOP
```

A long press of the reset button also starts at `START_SHELL`, and the RAM of
QNICE keeps its content. So `RMB$INIT` has to initialize every variable.

**Why not earlier.** It would be simpler to mount and load while the Shell still
holds the C64 in reset, but the hardware does not allow it. `vdrives.vhd`
ignores every register write of QNICE while the C64 is in reset, so the strobe
of a mount would get lost. And while `hard_reset_n` is low, until 100,000 ticks
(about 3 ms) after the release, every reset unmounts every drive, whatever
"Unmount on reset" says ([Disk drives and the IEC bus](drives.md),
section "Drive modes and resets"). A `.crt` that is parsed during the start-up
reset gets the reset at the end of its load while the C64 is still held in
reset, and `hard_reset_n` holds `cartridge_inst` in reset as well: the cartridge
does not start. After `START_CONNECT` the C64 runs, and a mount and a load work
like a manual one.

**Why through the menu.** The restore works like a keyboard shortcut (see
[Keyboard shortcuts run the menu
invisibly](#keyboard-shortcuts-run-the-menu-invisibly)). `SC$PRESS_IN` selects
the mount or load line, and `HM_PRESELECT` gives `HANDLE_MOUNTING` the name of
the file instead of opening the file browser, as for "Next disk". So the menu,
`M2M$CFM_DATA`, the `%s` line, `VD_NXT_INFO` and the hardware end up as after a
manual mount, and the user sees the progress bar while a file is loaded.

A slot is restored if the config file is in use (`CONFIG_FILE`), its switch is
on, its record is not empty and its device is there: the drive is in a "Disk
Image" mode, or the Expansion Port is on "Simulate cartridge" (`RMB_SLOT`). A
slot whose device is not there is skipped without a message, and its record
stays. If no slot is to be restored, `RMB$RESTORE` does nothing at all: no
session, no access to the SD card, no change of `M2M$CSR` or of the screen.

**The order.** Loading a `.crt` resets the C64 (`sw_cartridge_wrapper.vhd`),
and this reset unmounts every drive whose "Unmount on reset" is on. So the disks
of these drives come after the `.crt`. A drive with "Unmount on reset" off keeps
its disk through the reset, so its disk comes first, and the cartridge finds it
when it starts. The GEOS cartridge needs this. Inside a step, drive 8 comes
before drive 9. The step of a slot comes from the core (R12 of `RMB_SLOT`), and
it is the order in which a user would do it by hand.

**The checks in front of the load.** `LOAD_IMAGE` stops the Shell with a fatal
error if it cannot open the file. So `_RMB_AUTO` checks everything that it can
before it calls `SC$PRESS_IN`:

1. The SD card. If `HANDLE_DEV` is not mounted or `SD_CHANGED` is set, it
   mounts the card as `_HM_SDCHANGED` and `_HM_SDUNMOUNTED` do.
   `HANDLE_MOUNTING` has to find the card mounted and `SD_CHANGED` clear: its
   own mount would put `HANDLE_DEV` back into the root folder, and `LOAD_IMAGE`
   would not find the preselected file.
2. The folder: `f32_cd` with the folder part of the record.
3. The file: it opens the file with the scratch handle `_DIRBR_FH` and asks
   `PREP_LOAD_IMAGE`, as `VD_NEXT_DISK` does.
4. The mount or load: `HM_PRESELECT` points to the name of the file in the
   record, `RMB_AUTO` is set, and `SC$PRESS_IN` selects the line.
5. For a drive, word 3 of its `VD_NXT_INFO` becomes the stack pointer of the
   file browser that belongs to the depth of the folder: `FB_STACK_INIT` + 2,
   minus one for every `/` in the path. `HANDLE_MOUNTING` stores the stack
   pointer of the browser there, but the restore did not use the browser.
   Without this, "Next disk" would give the browser a stack of the wrong depth.

The file browser starts anew (`FB_RE_INIT`), and the next time it opens, it
starts in `/c64`.

**No warning windows.** While `RMB_AUTO` is set, `WARN_PRE` returns at once.
Otherwise a REU together with a `.crt` would show `WARN_REU_CRT`. The restore
does not tick any box and does not set `WARN_REU_CRT_OK`. A file that the user
picks with "Select another file" is a manual load and warns as usual. The window
"Please wait" in front of a `.crt` stays (see [Warning
windows](#warning-windows)): if a drive holds unsaved data when the restore
loads the `.crt`, `HANDLE_MOUNTING` waits for it as for a manual load, because
`main.vhd` would drop the reset of the `.crt` otherwise.

**The emergency exit.** If <kbd>Run/Stop</kbd> is held down when `RMB$RESTORE`
begins (bit `M2M$KEY_RUNSTOP` of `M2M$KEYBOARD`, low active), nothing is
mounted or loaded and every record stays. The serial log says so:
`Remembered files: Run/Stop held, no restore`. A file that stops the Shell
with a fatal error while it is loaded (a read error of the SD card, for
example) would otherwise stop the core at every start.

**A long press** of the reset button restarts the Shell ([Clocks and
resets](clocks-and-resets.md), section "The reset button: short and long
press"). `CRTROM_INIT` unloads the `.crt`, the hard reset has unmounted both
drives, `RMB$INIT` empties the records, and `RMB$READ` reads them from the
config file again. Then the restore brings the files back. So with "Cartridge
(CRT)" on, a long press does not get rid of a simulated cartridge.
<kbd>Space</kbd> on `CRT:` does.

After the session, `HELP_MENU` saves the config file if a record changed
("Forget this file", another file) and connects keyboard and joysticks again,
as after every shortcut.

### The window when a file does not come back

If a remembered file cannot be restored, `_RMB_ASK` opens a full-screen window
like the warning windows (`WARN$OPEN`). It names the slot, the reason and the
full path, and it offers four answers. The texts that name the slot come from
the core (`RMB_SLOT_TEXT`).

```text
 +------------------------------------------+
 |                                          |
 | Cannot mount the disk image of drive 8   |    title color
 |                                          |
 | The core remembers this disk image and   |
 | mounts it when it starts, but this time  |
 | it did not work:                         |
 |                                          |
 | The file was not found.                  |    the reason
 |                                          |
 | /c64/games/Some Game (Side 1).d64        |    up to 7 lines
 |                                          |
 | Try again                                |    highlighted
 | Select another file                      |
 | Not now (ask again at the next start)    |
 | Forget this file                         |
 |                                          |
 | Cursor up/down and Return: choose        |
 | Run/Stop: Not now                        |
 +------------------------------------------+
```

| Reason | When | Text |
|---|---|---|
| `RMB_R_NOTFOUND` | `f32_cd` or `f32_fopen` does not find the folder or the file | The file was not found. |
| `RMB_R_REJECT` | `PREP_LOAD_IMAGE` refuses the file | for a drive: The file is not a valid disk image. For the `.crt`: The file is too large. |
| `RMB_R_SD` | any other error of the FAT32 library, also when the card does not mount | The SD card cannot be read (error `<code>`). The code is in hex. |
| `RMB_R_EMPTY` | the file was accepted, but the slot is still empty afterwards | The file was found but could not be used. |

`RMB_R_EMPTY` covers what the checks cannot see. One case is a `.crt` that the
parser rejects. There `HANDLE_MOUNTING` first shows its own message and opens
the file browser, as after a manual load of such a file. When the user leaves
the browser and the slot is still empty, the window follows. It also follows
when the user leaves the window "Please wait" in front of the `.crt`, and when
`HANDLE_MOUNTING` notices a new SD card right before it loads the `.crt` (see
the traps below) and the user leaves the file browser of the new card. The last
case is a mount while somebody holds the reset button: `vdrives.vhd` ignores the
strobe, and the drive stays empty.

"Try again" runs the same attempt once more. "Select another file" opens the
file browser of the menu line, as a manual mount or load; if the slot is still
empty afterwards, the window comes back. If the core accepted a file there
(`LOAD_IMAGE` took it and `RMB$NOTE` ran), the window shows its path with
`RMB_R_EMPTY`; if the path of that file cannot be remembered, the record is
empty and the restore of the slot ends, because nothing is left to try. "Not
now" goes on without the file, and the record stays, so the next start asks
again. "Forget this file" empties the record, and the switch stays on.
<kbd>Cursor up</kbd> and <kbd>Cursor down</kbd> move the highlight,
<kbd>Return</kbd> chooses, and <kbd>Run/Stop</kbd> means "Not now". Like the
warning windows, the window calls `HANDLE_IO` while it waits and sets
`HM_KEYREAD`. A key that was pressed before the window opened, or that is still
held then, does not answer it: `_WARN_KEYS_INIT` drops the new keys, and
`_WARN_KEYS_DONE` scans the keyboard once and drops what it finds. At the start
of the core and after a long load the last scan of the keyboard is old, and a
held key would otherwise answer the window at once. A held <kbd>Cursor up</kbd>
or <kbd>Cursor down</kbd> even repeats, so this window waits until both keys are
up before it scans. Only a new press moves the highlight. The small windows of
`_RMB_TELL` scan at once: they wait for <kbd>Space</kbd>, which does not repeat.
Each file that fails gets its own window, in the order of the restore.

### The firmware in RAM

A firmware without `RELEASE` (see [Firmware in
RAM](firmware.md#firmware-in-ram)) has no room for the 1024 words of
`RMB_FOLDER` and `RMB_RECORDS`. There `remember.asm` and `remember_c64.asm`
assemble only stubs, `m2m-rom.asm` does not include `remember_vars.asm`, and the
three switches do nothing. The places that call the routines need no `#ifdef`.
The config file keeps its size: `HELP_MENU_INIT` expects the same 1114 bytes,
and `ROSM_SAVE` leaves the records in the file as they are.

### Traps

* A window that waits with `HANDLE_IO`, or anything else that calls
  `HANDLE_IO`, must never run between the copy of `LOAD_IMAGE` and
  `VD_STROBE_IM` in `HANDLE_MOUNTING`. In that time the mount buffer already
  holds the new image, but the drive still believes that it has the old one,
  and a request of the drive would read or write the wrong image. This is why
  `RMB$NOTE` only notes its window and `RMB$TELL_DUE` shows it at the end.
  `mount_reject_test.py` checks where the hooks are called, and
  `remember_test.py` what they do inside.
* A new place that changes the active folder of `HANDLE_DEV` has to keep the
  path up to date (`RMB$CD_PATH`, `RMB$ROOT`, or the state unknown). Otherwise
  the next mount writes a wrong path into the record, and the next start mounts
  another file or shows the window.
* No `HANDLE_IO` in `_RMB_AUTO` between the mount of the card and
  `SC$PRESS_IN`. `HANDLE_IO` notices a change of the SD card (`SD_CHANGED`), and
  then `HANDLE_MOUNTING` would mount the card again and lose the folder.
  Before a `.crt`, `HANDLE_MOUNTING` calls `HANDLE_IO` itself and maybe
  `WARN$WAIT` (the wait for the drives), but only after `_HM_PRESEL` has used up
  the preselected name. If that call notices a new card, `HANDLE_MOUNTING`
  mounts it and opens the file browser, and nothing stops with a fatal error.
  Keep this order.
* `f32_cd` with a path puts a copy of the path, a directory handle and a
  directory entry on the general stack. So the restore changes the folder in
  `_RMB_AUTO`, at the depth of its session, and not inside `HANDLE_MOUNTING`,
  which runs below `OPTM_RUN` (see [The general
  stack](firmware.md#the-general-stack)).
* Some tests cut routines out of `remember.asm`, `remember_c64.asm`,
  `shell.asm`, `selectfile.asm` and `vdrives.asm` by their labels and by comment
  lines. The mutants of `mount_reject_test.py`, `crt_unload_test.py` and
  `remember_path_test.py` find the hooks by their text, comment included. A
  changed line of a hook makes the test fail: change the test in the same
  commit.

To add a slot: `RMB_FILES` + 1 in `config.vhd` (the config file grows by 256
bytes), a switch in the menu (see [How to add a menu
item](#how-to-add-a-menu-item)), its row in `RMB_SLOT` with its texts in
`RMB_SLOT_TEXT`, and its group in
`RMB_C64_POST`. `remember.asm` counts with `RMB_FILES` and asks `RMB_SLOT` for
everything else. `menu_test.py verify` expects 3 records of 256 bytes: change
it there, too. The new record moves `HEAP` up by 257 words: lower `HEAP_SIZE`
by the same amount (see [The general stack](firmware.md#the-general-stack)).

### How to test the remembered files

* `remember_test.py` (about 5 minutes): the real `remember.asm` and
  `remember_c64.asm` with the FAT32 library on a card image. What changes a
  record, the switches, the small windows, the restore with its order, every
  reason and every answer of its window, <kbd>Run/Stop</kbd>, no warning window
  during the restore, and nothing at all when nothing is to be restored. Some
  scenarios use the real `keyboard.asm` with keys that are held when a window
  opens. Static checks find the calls in `START_SHELL`, `HANDLE_MOUNTING` and
  `OSM_SEL_POST`.
* `remember_path_test.py`: the path with the real file browser and "Next disk"
  on nested folders with long names; every record is opened again as an absolute
  path. A second build without the path code shows that the browser behaves the
  same.
* `config_file_test.py`: the records in the config file, well formed and
  malformed, a blocked save that is tried again, and the bytes of the menu
  lines and the invisible settings in front of the records.
* `mount_reject_test.py` and `crt_unload_test.py`: the hooks in
  `HANDLE_MOUNTING`, and that the small window comes after `VD_STROBE_IM`.
* `menu_test.py verify` and `run` for the menu lines, and `bankdepth_test.py`:
  the restore at the start is a deep call chain (see [Register
  banks](firmware.md#register-banks)).
* The scenarios `rmb_*` of the full-system simulation in
  `M2M/rom/tests/fullsystem/` (cards from `make_sd_rmb.py`, judged by
  `rmbcheck.py`): the restore with the real `HANDLE_MOUNTING`, its window, the
  save of a mount, a path that is too long. This is the only test where the
  restore meets the real mount code. It is slow, so run it once at the end of a
  change. Its model of the drives keeps a mount during a reset, so the order of
  the restore shows only in the log of the serial line.

On the hardware: remember a disk in drive 8 and a `.crt`, switch the MEGA65 off
and on, and both are back; then rename the file on the card and answer the
window each way once.

### Known limits of the remembered files

* After "Next disk" on a drive whose record is empty (its image could not be
  remembered), the path of the folder is unknown. It stays unknown while the
  user browses on from that list, into subfolders and back with `..`. So the
  next files of that drive are not remembered either, until the file browser
  starts anew in `/c64`.
* A record does not say on which SD card the file is. The restore looks on the
  card that is active at the start, and that is the card of the config file.
* If a `.crt` passes the size check, but its parser fails during the restore,
  or if `HANDLE_MOUNTING` notices a new SD card right before it loads the
  `.crt`, it opens its file browser inside the automatic attempt. A file
  that the user picks there is loaded while `RMB_AUTO` is still set, so
  `WARN_PRE` shows no warning window for it.

## Warning windows

Some settings surprise people: most C64 software does not like a REU,
JiffyDOS replaces the Kernal, a display may not show a raw HDMI frame rate. So
before such a setting is applied, a full-screen window explains the side
effects (issue [#213](https://github.com/MJoergen/C64MEGA65/issues/213)). The
user goes on with <kbd>Cursor left</kbd>, <kbd>right</kbd>, <kbd>up</kbd> and
<kbd>down</kbd> pressed one after the other, so that nobody does it by accident.
<kbd>Space</kbd>, <kbd>Run/Stop</kbd> or <kbd>Return</kbd> go back, and nothing
changes. <kbd>F13</kbd> and then <kbd>Return</kbd> ticks "Do not show this
warning again".

| Warning | Shown when the selection makes this true | Resets the C64 |
|---|---|---|
| `WARN_REU` | the simulated REU is on and "Use hardware slot" is selected | yes |
| `WARN_REU_CRT` | the simulated REU is on and "Simulate cartridge" is selected | yes |
| `WARN_RRNET` | RR-Net is on (any of the three variants) | yes |
| `WARN_JIFFYDOS` | the Kernal is JiffyDOS | yes |
| `WARN_SID` | a stereo SID is selected and its right port is DE00 or DF00 | no |
| `WARN_HDMI_RAW` | HDMI Frame Sync is "Raw" | no |
| `WARN_IEC` | "IEC: Use hardware port" is on | no |

The rule: a window appears if its condition is true after the selection and was
not true before. So switching something off never shows a window, and the
settings from the config file at start-up do not either. Two exceptions: every
new right SID port warns again, also DE00 to DF00, because other devices use
the new address; and for HDMI Raw only a selection in the Frame Sync group
counts, so switching between PAL and NTSC never shows it. Loading a `.crt` while
the REU is on is a special case: the window comes before the file browser opens
(`_WRNP_CRT`), if "Use hardware slot" is selected (loading switches to
"Simulate cartridge") or if no `.crt` is loaded yet and the user has not
confirmed `WARN_REU_CRT` since the core started (`WARN_REU_CRT_OK`).

Some windows add a note below their text (`_WRN_TEXT`): on an R3 or R3A that
REU, cartridge and HDMI share the HyperRAM; that a second SID at DF00 or DE00
uses the address of the REU or RR-Net, and the other way round; that the screen
stays black without `/c64/jd-c64.bin`; and for IEC which of the drive numbers 8
and 9 the core uses.

There is one more window. Some settings reset the C64, but `main.vhd` ignores a
reset while a virtual drive holds unsaved data (`prevent_reset`, see [Disk
drives and the IEC bus](drives.md)). The setting would then change without its
reset. So if a selection resets the C64 and a drive is still saving, a window
says "please wait" and closes by itself when the data is on the card
(`WARN$WAIT`). The user can leave it with <kbd>Space</kbd>, <kbd>Run/Stop</kbd>
or <kbd>Return</kbd>; then the selection is undone.

Loading a `.prg` or a `.crt` resets the C64, too. There the window comes after
the file is picked, with a text of its own (`WRN_WAIT_LOAD`), and
`HANDLE_MOUNTING` in `M2M/rom/shell.asm` calls it: the C64 runs while the user
browses, so a drive can get new data to save until the moment the file is
chosen. Leaving the window ends the load as <kbd>Run/Stop</kbd> in the file
browser does: nothing is loaded, and the user is back in the menu, or in the
running program after a keyboard shortcut, or, in the restore at the start, in
the window of the restore ([Remembered files](#remembered-files)). A `.crt` that
is loaded while "Use hardware slot" is selected can show the window twice,
because the switch to "Simulate cartridge" resets the C64 before the file
browser opens (`_WRNP_CRT` in `WARN_PRE`).

The machinery is in `M2M/rom/warnings.asm` (the window, the keys, the box) and
the decision and the texts in `CORE/m2m-rom/warnings_c64.asm`: `WARN_PRE`,
called at the start of `OSM_SEL_PRE`, compares the state of each warning on the
heap (after the selection) with `M2M$CFM_DATA` (before it) in `_WRN_STATE`. The
windows exist in the release build only, because their texts do not fit into a
firmware in RAM.

To add a warning: a new `OPTM_FLAG_WARN_*` and a larger `OPTM_FLAGS` (the
config file grows by one byte), a larger `WARN_NUM`, its condition in
`_WRN_STATE`, its text in `_WRN_TEXT`, and its group in `WARN_PRE` if it resets
the C64. `warnings_test.py` has a model of every warning (state, title, text,
notes, `RESET_GROUPS`): add the new one there, too. Then run `warnings_test.py`
and `config_file_test.py`.

## Keyboard shortcuts run the menu invisibly

F9 to F14 can mount a drive, load a file, flip the joysticks and so on (issue
[#142](https://github.com/MJoergen/C64MEGA65/issues/142)). Which key does what
is itself a menu setting: the submenu "Keyboard Shortcuts" has one group of 11
actions per key, and `SC_KEY` in `CORE/m2m-rom/shortcuts_c64.asm` looks up
which action is selected.

Most actions select a menu line, and they do it with the real menu. `SC$PRESS`
(`M2M/rom/shortcuts.asm`) calls `HELP_MENU` like the <kbd>Help</kbd> key does,
but with `OPTM_DIRECT` set: the menu is built on the heap but not shown, and
`OPTM_RUN` gets a scripted <kbd>Return</kbd> on the first line of the group and
then <kbd>Help</kbd>. So every callback runs as if the user had done it: the
warning window, the file browser, the mount code, the saving of the settings.
Only a file browser or a window that the action opens is visible.

Two things are different from a normal session. After the session, the Shell
connects the keyboard to the C64 again at once, unless the session read a key
of the user (`HM_KEYREAD`): F9 to F14 are not keys of the C64, but a
<kbd>Return</kbd> in the file browser would be. And settings that a shortcut
changes without the menu (volume) are saved three seconds after the last change
(`SC$SAVE_LATER`), so that holding the key writes the file once.

An invisible session goes deep: it is the deepest call chain of the Shell, see
[Register banks](firmware.md#register-banks).

## Help pages

A line with `OPTM_G_HELP` opens a help page. The pages are strings in
`config.vhd`, joined into `WHS_DATA`, and the array `WHS` says where each page
starts and how long it is. `WHS(0)` is the welcome screen (switched off in this
core with `WELCOME_ACTIVE`), `WHS(1)` belongs to the first help line of the
menu, `WHS(2)` to the second. This core has one help line, and `HELP_1` to
`HELP_7` are the seven pages of `WHS(1)`; a second help line needs a larger
`WHS_RECORDS` and a record of its own. A help item can have up to
`WHS_MAX_PAGES` pages, and <kbd>Cursor left</kbd> and <kbd>right</kbd> turn
them. A page is at most 4094 characters, and like in `OPTM_ITEMS`, `\n` counts
as two of them.

Rules for the text of a page:

* The text keeps one empty character away from the frame: a line has at most
  42 characters including the space at its beginning, and the text uses the
  lines 2 to 30.
* The line of a page that contains `==` is its title. `_WHS_TITLE` in
  `M2M/rom/whs.asm` shows it in the title color before `SCR$PRINTSTR` prints
  the page. It finds the lines of a page by the rules of `SCR$PRINTSTR`, so a
  change of how that routine breaks lines needs the same change there. A page
  without such a line has no title (the welcome screen).
* The first page shows the version and the name of the config file. Both are
  built from `CORE_VERSION`. Never write them into a page as fixed text.
* The pages mention menu items, default shortcut keys and file names. Run
  `M2M/rom/tests/help_test.py` after a change of a page, of the menu or of
  `_WHS_TITLE`.

## How to add a menu item

Example: a new switch "Fast IEC" in the submenu "Advanced Settings". You touch
`config.vhd`, `mega65.vhd`, the golden model `menu_test.py` and two comments in
`m2m-rom.asm`.

1. **Write the line.** In `CORE/vhdl/config.vhd`, add `" Fast IEC\n"` to
   `OPTM_ITEMS` at the place where it shall appear. Start it with a space and
   end it with `\n`.

2. **Give it a group id.** A switch gets an id of its own. Add the constant
   behind the last group id (`OPTM_G_RMB_CRT`), before the functions
   `OPTM_DEP`:

   ```vhdl
   constant OPTM_G_FAST_IEC      : integer := 52;
   ```

   Take a number from 1 to 254 that no other group uses; nothing checks this.
   Write it in decimal and keep the spaces around `:` and `:=`: `make_rom.sh`
   reads the line word by word. The lines of a choice all get the same new id.

3. **Write its group entry** at the same position in `OPTM_GROUPS`:
   `OPTM_G_FAST_IEC + OPTM_G_SINGLESEL,`. Add `+ OPTM_G_STDSEL` if it shall be
   on by default; in a choice one line gets it.

4. **Increase `OPTM_SIZE`** by the number of new lines.

5. **Update the golden model** in `M2M/rom/tests/menu_test.py`:

   * `V6_MENU`: the line at the same position,
     `(" Fast IEC", "FAST_IEC", ["SINGLESEL"]),`
   * `G`: `FAST_IEC=52`
   * `C_MENU`: `("C_MENU_FAST_IEC", "FAST_IEC", 0),` (group and ordinal inside
     the group)
   * `V6_DEPS`: its keys are flat indices, so every key behind the new line
     grows by one.

6. **Let the model compute the constants** for `CORE/vhdl/mega65.vhd`:

   ```bash
   python3 M2M/rom/tests/menu_test.py vhdl
   ```

   It prints the `C_MENU_*` constants of the groups and the subtypes
   `C_MENU_VOLUME`, `C_MENU_OSM_SCALING` and `R_MENU_RRNET`; its first two
   comment lines show `OPTM_SIZE` and `OPTM_DY` ("max height"). Add the new
   constant to `mega65.vhd` and copy every value that changed: everything
   behind the new line has moved. The three openers `C_MENU_MODEL`,
   `C_MENU_KERNAL` and `C_MENU_VOLUME_OPENER` are not printed; step 9 tells you
   if one of them moved. If `OPTM_DY` changed, copy it into `config.vhd`.

7. **Use the bit.** In `mega65.vhd`, read `main_osm_control_i(C_MENU_FAST_IEC)`
   (clock domain of the C64) or `qnice_osm_control_i(C_MENU_FAST_IEC)` (QNICE)
   and wire it to where it is needed. For a group, decode it so that a moment
   with no bit or two bits does no harm (see [The way of a key
   press](#the-way-of-a-key-press)).

8. **Firmware, if needed.** A summary goes into `SUBMENU_SUMMARY`, a warning
   into `warnings_c64.asm`. A setting that resets the C64 goes into three lists:
   `OSM_SEL_POST` (the reset itself), the groups at the start of `WARN_PRE` in
   `warnings_c64.asm` (there the user waits while a drive still saves; without
   that, `main.vhd` drops the reset) and `RESET_GROUPS` in `warnings_test.py`.
   Use the generated names (`C64_OSM_FAST_IEC`, `C64_OPTM_G_FAST_IEC`), never a
   number.

9. **Check:**

   ```bash
   python3 M2M/rom/tests/menu_test.py verify
   python3 M2M/rom/tests/menu_test.py run
   ( cd CORE/m2m-rom && ./make_rom.sh )
   ```

   `verify` must say `VERIFY OK` and `run` `ALL TESTS PASSED`. Both usually want
   something from you first, see the list below.

10. **Run the tests of what you touched:** `summary_test.py` for a submenu with
    a summary, `warnings_test.py` for a setting that a warning looks at or that
    resets the C64, `tb_hdmi_raw_menu` for the HDMI settings, and the bench of
    the feature that uses the bit.

11. **Ship it with a new version.** The config file has a new size. A file of
    the old size counts as corrupt: the core uses the factory defaults and
    saves nothing. So a menu change goes out with a new `CORE_VERSION`, as every
    alpha does, and `make_release.py` makes the matching file. For your own SD
    card make one with `make_config.sh` (see [The config
    file](#the-config-file)).

What `menu_test.py` wants from you after a new line:

* **The numbers in two comments of `CORE/m2m-rom/m2m-rom.asm`.** `verify`
  checks the comment above `MENU_HEAP_SIZE` (number of lines, length of
  `OPTM_ITEMS`, budget, peak, headroom) and `(339 lines today)` at
  `STACK_SIZE`. Its message gives the new numbers; copy them.
* **Room in the menu heap.** `verify` prints a line like this (one line in the
  real output):

  ```text
  menu heap: structure 4934 + slots 26 x 27 = 5636 words at peak of
  MENU_HEAP_SIZE 5824 (headroom 188, at least 180), ...
  ```

  A line costs 4 words plus its text, a submenu 27 words more. If the headroom
  drops below 180, `verify` fails. Only then increase `MENU_HEAP_SIZE` and lower
  `HEAP_SIZE` by the same amount: these words are missing in the file browser.
  The example sentence above `MENU_HEAP_SIZE` and the comment
  `; 28437 - 5824 = 22613` of `HEAP_SIZE` change with them.
* **Its walk through the real menu.** `run` drives the menu with key scripts
  (`nav_script`, `nav4_script`), and both commands check parts of today's
  layout. Two assertions want the F12 picker of the Keyboard Shortcuts across
  the border between bit 255 and bit 256, so every line in front of the
  Keyboard Shortcuts breaks them, and `verify` compares the view of Advanced
  Settings from Input Devices on with `INPUT_DEVICES_VIEW`. A broken script or
  assertion stops `run` with a bare `AssertionError`; the traceback names the
  place to adapt.
* **One or two words of the general stack** per line. `stack_room_test.py`
  fails when fewer than 64 words are left above the deepest chain (see [The
  general stack](firmware.md#the-general-stack)).

## Typical mistakes

| What you see | Why |
|---|---|
| A menu item switches another feature than its label says | a `C_MENU_*` constant still has its old value after a line was added or removed; `menu_test.py verify` |
| Fatal error "Illegal menu size" at start-up | `OPTM_SIZE` is outside 1 to 512 - `OPTM_FLAGS` |
| Fatal error "submenus ... are not balanced" at start-up | a submenu bracket is missing; the error code is the item index |
| Fatal error "Each line in OPTM_ITEMS needs to be terminated by a newline character" when the menu opens | `OPTM_ITEMS` has fewer lines than `OPTM_SIZE` (a `\n` is missing). With more lines there is no error, the rest is not shown. An `OPTM_GROUPS` with a different count does not compile |
| Selecting a line clears a line in a different part of the menu | two groups use the same id, so the Shell treats them as one group. `verify` only notices it if the golden model has the right id; nothing checks that the ids are unique |
| The mark of a selected line covers the first letter | the line does not start with a space |
| The last lines of the menu or of a submenu run over the frame | `OPTM_DY` is too small; `menu_test.py verify` computes the right value. The Shell only logs a warning at start-up, and it can miss the case |
| A feature flickers or glitches for a moment when the user changes a setting | the VHDL decodes a group without a default; the Shell writes the bits one after another |
| Fatal error "Heap corruption: Hint: MENU_HEAP_SIZE" or "OPTM_HEAP_SIZE" when the menu opens | the menu does not fit into the menu heap |
| Strange behavior of the Shell after the menu grew by many lines | the general stack ran over; see [The general stack](firmware.md#the-general-stack) |
| The settings are not saved | no config file, wrong size, the SD card was changed, or a drive was saving; the serial log says which |
| A remembered file does not come back at the start | its switch is off, its drive is not in a "Disk Image" mode or the Expansion Port is not on "Simulate cartridge", <kbd>Run/Stop</kbd> was held, or the record is empty (the settings were not saved, the path was too long or unknown); see [Remembered files](#remembered-files) |
| All settings are back at the factory defaults after an update | the new version has a new file name; make the file with `make_config.sh` |
| The firmware reacts to the wrong line | a number instead of a `C64_OSM_*` name in the assembly, or `make_rom.sh` was not run after the change |

## Where to find it in the code

| File | What |
|---|---|
| `CORE/vhdl/config.vhd` | `OPTM_ITEMS`, `OPTM_GROUPS`, group ids, `OPTM_SIZE`, `OPTM_DX`, `OPTM_DY`, flags, help pages, `CFG_FILE`, `SAVE_SETTINGS`; at the end the address decoder that QNICE reads (DO NOT TOUCH) |
| `CORE/vhdl/mega65.vhd` | `C_MENU_*` constants and the decoders of the bits |
| `M2M/vhdl/QNICE/qnice.vhd` | the 512-bit register (`control_m_o`) |
| `M2M/vhdl/framework.vhd` | `i_qnice2main`: the bits into the clock domain of the C64 |
| `M2M/rom/options.asm` | `HELP_MENU`, `HELP_MENU_INIT` (config file), `OPTM_CB_SEL`, `OPTM_CB_SHOW`, `ROSM_SAVE` |
| `M2M/rom/menu.asm` | the menu engine: `OPTM_SHOW`, `OPTM_RUN`, `OPTM_SET`, `OPTM_LIVE_TEXT` |
| `M2M/rom/menu_struct.asm` | submenu structure, `OPTM_SUMM_SCAN` |
| `M2M/rom/optm_deps.asm` | dependencies |
| `M2M/rom/tools.asm` | `M2M$GET_SETTING`, `M2M$SET_SETTING`, `M2M$FORCE_MENU` |
| `M2M/rom/shortcuts.asm`, `CORE/m2m-rom/shortcuts_c64.asm` | keyboard shortcuts |
| `M2M/rom/warnings.asm`, `CORE/m2m-rom/warnings_c64.asm` | warning windows |
| `M2M/rom/remember.asm`, `remember_vars.asm`, `CORE/m2m-rom/remember_c64.asm` | remembered files: records, path of the folder, the restore, `RMB_SLOT` |
| `M2M/rom/whs.asm` | welcome and help pages |
| `CORE/m2m-rom/m2m-rom.asm` | `OSM_SEL_PRE`, `OSM_SEL_POST`, `SUBMENU_SUMMARY`, `MENU_HEAP_SIZE` |
| `M2M/tools/make_config.sh` | makes a config file |
| `M2M/tools/optm_heap.py` | shows a Monitor dump of the OPTM heap (the `%s` texts) as text, for debugging |
| `M2M/rom/tests/menu_test.py` | golden model of the menu |

## How to test a change

| You changed | Run |
|---|---|
| `OPTM_ITEMS`, `OPTM_GROUPS`, `C_MENU_*` | `menu_test.py verify` and `run`, `tb_hdmi_raw_menu`; `warnings_test.py` if a warning looks at the setting |
| the menu engine (`menu.asm`, `menu_struct.asm`, `optm_deps.asm`) | `menu_test.py run`, and `menu_test.py mutate` once at the end |
| `SUBMENU_SUMMARY` | `summary_test.py` |
| the config file, invisible settings | `config_file_test.py`, `rosm_save_test.py`, `cfm_test.py` |
| remembered files: `remember.asm`, `remember_c64.asm`, their hooks | `remember_test.py`, `remember_path_test.py`, `config_file_test.py`, `mount_reject_test.py`, `crt_unload_test.py`, `bankdepth_test.py` (see [How to test the remembered files](#how-to-test-the-remembered-files)) |
| `OSM_SEL_PRE`, `OSM_SEL_POST`, `OPTM_CB_SEL`, warning windows | `warnings_test.py`, `crt_unload_test.py` |
| keyboard shortcuts | `shortcuts_test.py`, `next_disk_test.py`, `hidden_redraw_test.py`, `mount_reject_test.py` |

The firmware tests are in `M2M/rom/tests/` (start them with `python3`),
`tb_hdmi_raw_menu` is in `CORE/vhdl/test/`. Also run the tests of
[The Shell](firmware.md#how-to-test-a-change) that every firmware change needs.
`menu_test.py` assembles in its own folder, so do not run it at the same time as
another firmware test.
