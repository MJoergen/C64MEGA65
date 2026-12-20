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
* [Warning windows](#warning-windows)
* [Keyboard shortcuts run the menu invisibly](#keyboard-shortcuts-run-the-menu-invisibly)
* [Help pages](#help-pages)
* [How to add a menu item](#how-to-add-a-menu-item)
* [Typical mistakes](#typical-mistakes)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)

## A small example

The real menu has 333 lines. Here is a small one with 14 lines that uses the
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
stay below 4096 characters (3487 today).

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
byte per line of the menu plus one byte per invisible setting: `OPTM_SIZE +
OPTM_FLAGS` bytes, 340 today. Byte n is 1 if line n is selected, else 0.

The FAT32 code of QNICE can change a file, but it cannot create one and it
cannot make one longer. So the file has to be on the card already, with the
right size:

```bash
cd M2M/tools
./make_config.sh c64mega65-WIP-V6-A33.cfg auto
```

`auto` reads `OPTM_SIZE` and `OPTM_FLAGS` from `config.vhd` and writes that many
bytes `0xFF`. `make_release.py` puts such a file into every release.

What the Shell does with the file:

```text
 start of the core (HELP_MENU_INIT)
   SAVE_SETTINGS false?            -> factory defaults (OPTM_G_STDSEL), never save
   no SD card, no file?            -> factory defaults, never save
   size != OPTM_SIZE + OPTM_FLAGS? -> "Corrupt config file": factory defaults,
                                      never save
   first byte 0xFF?                -> "New config file": factory defaults,
                                      save on the next change
   a byte that is not 0 or 1?      -> fatal error "Settings file: Corrupt:
                                      Illegal config value."
   else                            -> read the bytes into M2M$CFM_DATA

 menu closed (ROSM_SAVE)
   nothing changed since the menu opened  -> nothing
   a virtual drive has unsaved data        -> not saved (the log says why)
   the SD card was changed since the start -> not saved until the next start
   else                                    -> write all bytes
```

A save that was skipped because a drive had unsaved data is not tried again.
The next opening of the menu takes the current state as the old one, so the
change goes into the file only together with the next change of a setting. Only
a keyboard shortcut tries again (`ROSM_FORCE`).

Mount and load lines are always written as 0: a mounted disk image is not
remembered. A new version has a new file name, so a version never reads the
settings of another one. The bytes of another version mean other things, even
if the size is the same by chance. The serial log tells you which case applies
("Using config file", "New config file found", "Corrupt config file", ...).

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
running program after a keyboard shortcut. A `.crt` that is loaded while "Use
hardware slot" is selected can show the window twice, because the switch to
"Simulate cartridge" resets the C64 before the file browser opens (`_WRNP_CRT`
in `WARN_PRE`).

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
   behind the last group id (`OPTM_G_MOUSE_P2_RCLICK`), before the functions
   `OPTM_DEP`:

   ```vhdl
   constant OPTM_G_FAST_IEC      : integer := 49;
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
   * `G`: `FAST_IEC=49`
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
  `OPTM_ITEMS`, budget, peak, headroom) and `(333 lines today)` at
  `STACK_SIZE`. Its message gives the new numbers; copy them.
* **Room in the menu heap.** `verify` prints a line like this (one line in the
  real output):

  ```text
  menu heap: structure 4841 + slots 26 x 27 = 5543 words at peak of
  MENU_HEAP_SIZE 5760 (headroom 217, at least 180), ...
  ```

  A line costs 4 words plus its text, a submenu 27 words more. If the headroom
  drops below 180, `verify` fails. Only then increase `MENU_HEAP_SIZE` and lower
  `HEAP_SIZE` by the same amount: these words are missing in the file browser.
  The example sentence above `MENU_HEAP_SIZE` and the comment
  `; 30208 - 5760 = 24448` of `HEAP_SIZE` change with them.
* **Its walk through the real menu.** `run` drives the menu with key scripts
  (`nav_script`, `nav4_script`), and both commands check parts of today's
  layout. Two assertions want the F12 picker of the Keyboard Shortcuts across
  the border between bit 255 and bit 256, so every line in front of the
  Keyboard Shortcuts breaks them, and `verify` compares the view of Advanced
  Settings from Input Devices on with `INPUT_DEVICES_VIEW`. A broken script or
  assertion stops `run` with a bare `AssertionError`; the traceback names the
  place to adapt.
* **Two words of the general stack** per line, which nothing checks (see [The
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
| `OSM_SEL_PRE`, `OSM_SEL_POST`, `OPTM_CB_SEL`, warning windows | `warnings_test.py`, `crt_unload_test.py` |
| keyboard shortcuts | `shortcuts_test.py`, `next_disk_test.py`, `hidden_redraw_test.py`, `mount_reject_test.py` |

The firmware tests are in `M2M/rom/tests/` (start them with `python3`),
`tb_hdmi_raw_menu` is in `CORE/vhdl/test/`. Also run the tests of
[The Shell](firmware.md#how-to-test-a-change) that every firmware change needs.
`menu_test.py` assembles in its own folder, so do not run it at the same time as
another firmware test.
