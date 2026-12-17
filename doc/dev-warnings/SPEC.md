# Warning windows for settings with side effects (issue #213)

This is the specification of the warning windows in the on-screen menu, of the box "Do not show this warning again" and of the place where its state is saved. The record of the decisions and of the verification is `STATUS.md` in this folder.

## 1. What the user gets

Some settings of the menu have side effects that surprise people: most C64 software cannot handle a REU, JiffyDOS replaces the Kernal, a display might not show a raw HDMI frame rate. When the user selects such a setting, a full-screen window explains what can happen. Nothing has changed at this time, and the C64 keeps running.

- **Go on:** press Cursor left, Cursor right, Cursor up and Cursor down, one after the other. The name of each key is highlighted as soon as it was pressed. A wrong cursor key starts the sequence again; pressing the last key once more does not (the cursor keys repeat while they are held). After the fourth key the window closes, the setting is applied, and the menu is back with the cursor on the same line.
- **Go back:** Space, Run/Stop or Enter closes the window. The setting keeps its old value, and the C64 is not reset.
- **Do not show again:** F13 and then Enter ticks the box "Do not show this warning again", F13 and Enter again unticks it. Enter has to be the next key after F13 (Shift does not count); after any other key, Enter closes the window as usual, and the hint below the box shows which of the two applies. The tick counts only if the user goes on afterwards. It is saved in the config file together with the other settings when the menu is closed.
- Any other key does nothing, and a key that is still held when the window closes does not count as a new key in the menu or in the file browser. Only Cursor up or down, if it is still held after the user left the window, goes on repeating there, as everywhere in the Shell (`doc/dev-scroll/SPEC.md`).

Each warning has a box of its own. A warning that was switched off comes back only with a new config file; there is deliberately no menu item for it. Without a config file on the SD card the tick lasts until the core is started again, like every other setting.

A window never appears when the user switches something off, and never for settings that the core loads from the config file when it starts.

## 2. The warnings

| Flag | Title | State of the settings | Reset |
|---|---|---|---|
| `WARN_REU` | Simulated 1750 REU 512KB | the simulated REU is on and "Use hardware slot" is selected | yes |
| `WARN_REU_CRT` | REU and simulated cartridge | the simulated REU is on and "Simulate cartridge" is selected | yes |
| `WARN_RRNET` | Simulated RR-Net | RR-Net is on (MK2, MK3 with the standard ROM or MK3 with a custom ROM) | yes |
| `WARN_JIFFYDOS` | JiffyDOS | the Kernal is JiffyDOS | yes |
| `WARN_SID` | Second SID at DE00 or DF00 | one of the four stereo SID setups is selected and the right SID port is DE00 or DF00 | no |
| `WARN_HDMI_RAW` | HDMI Frame Sync: Raw | `Raw 50.1 Hz` (PAL) or `Raw 59.8 Hz` (NTSC) | no |
| `WARN_IEC` | IEC: Use hardware port | "IEC: Use hardware port" is on | no |

**Rule 1.** A selection in the menu shows the window of a warning if the state of this warning is true after the selection and was not true before it. At most one state becomes true by one selection. Examples:

- REU on while "Use hardware slot" is selected: `WARN_REU`. The text covers a cartridge in the hardware slot as well, because the core cannot tell reliably whether there is one.
- REU on while "Simulate cartridge" is selected, with or without a loaded `.crt`: `WARN_REU_CRT`.
- "Simulate cartridge" while the REU is on: `WARN_REU_CRT`. "Use hardware slot" while the REU is on: `WARN_REU`.
- RR-Net from Off to any other item: `WARN_RRNET`. From one of the "On" items to another: no window.
- Right SID port DE00 or DF00 while a mono SID is selected: no window, because the port has no effect then. A stereo SID afterwards: `WARN_SID`. From DE00 to DF00 or back while a stereo SID is selected: `WARN_SID` again, because other devices use the new address; so a change of the port always counts as a new state.
- `WARN_HDMI_RAW` looks only at the group in which the user made the selection: PAL and NTSC each have a group of their own and remember their own choice, so switching between PAL and NTSC shows no window.

**Rule 2, loading a `.crt` file.** Pressing Enter (or Space, if no `.crt` is loaded) on the line `CRT:` while the REU is on shows `WARN_REU_CRT` before the file browser opens if

- "Use hardware slot" is selected: loading a `.crt` switches to "Simulate cartridge", so the combination is new; or
- "Simulate cartridge" is selected, no `.crt` is loaded, and the user has not confirmed `WARN_REU_CRT` since the core was started: the settings come from the config file, and this is the first `.crt`.

Replacing a loaded `.crt` and loading the next one after a confirmed warning show no window. Space on a loaded `.crt` unloads it: no window. If the user goes back, the file browser does not open and the mode of the Expansion Port stays. The keyboard shortcut "Load CRT" behaves in the same way: the window appears while the C64 is on the screen, and after it either the file browser opens or the C64 continues.

**Notes.** A window has an additional note below its text if the settings lead to a special problem:

| Window | Condition | Note |
|---|---|---|
| `WARN_REU_CRT` | the board is an R3 or R3A | REU, cartridge and HDMI share the HyperRAM, which can lead to minor glitches. On R4 and later the frame buffer of the HDMI scaler is in the SDRAM, so there is no note. |
| `WARN_REU`, `WARN_REU_CRT` | a stereo SID is selected and its right port is DF00 | the second SID uses an address of the REU |
| `WARN_RRNET` | a stereo SID is selected and its right port is DE00 | the second SID uses an address of RR-Net |
| `WARN_SID` | port DF00 and the REU is on, or port DE00 and RR-Net is on | the REU or RR-Net is on |
| `WARN_JIFFYDOS` | `/c64/jd-c64.bin` was not loaded when the core started | without this file the screen stays black |
| `WARN_IEC` | always | which of the drive numbers 8 and 9 the core itself uses (a drive counts as used if its mode is not "Off"), and what to do about it; if both are off, any number is free |

## 3. The reset

REU, RR-Net, Kernal and the mode of the Expansion Port reset the C64 when they change (`OSM_SEL_POST`), in both directions and with or without a window. `main.vhd` ignores such a reset as long as a virtual drive holds data that is not yet on the SD card (`prevent_reset`), so the setting would change without the reset that it needs: software does not notice that a REU has appeared, or the Kernal changes under a running program.

**Rule 3.** If a selection resets the C64 right away and a virtual drive holds unsaved data, a window explains this and waits. It closes by itself as soon as everything is saved; then the setting is applied and the reset takes effect. Space, Run/Stop and Enter cancel the selection. If there was a warning before, its tick is only saved if this window was not cancelled either. The rule applies to the groups Kernal, Expansion Port, REU and RR-Net in both directions, and to loading a `.crt` while "Use hardware slot" is selected, with and without the REU, because this switches to "Simulate cartridge".

The check is exact: `vdrives.vhd` sets the dirty flag of a drive only when QNICE acknowledges a write of the drive, i.e. inside of `HANDLE_IO`, and between the check and the reset nobody calls `HANDLE_IO`.

Without unsaved data nothing is different from before. The reset at the end of loading a `.crt` file comes from the cartridge loader (`sw_cartridge_wrapper.vhd`) and is not covered by this rule: as before, it is lost if a drive holds unsaved data at that moment. In practice the data is saved while the user is in the file browser.

## 4. Where the tick is saved: invisible settings ("flags")

`config.vhd` defines `OPTM_FLAGS` (7) invisible settings, `OPTM_FLAG_WARN_REU` (0) to `OPTM_FLAG_WARN_IEC` (6). 1 means that the box is ticked, the factory default is 0.

- In the menu state (`M2M$CFM_DATA`, 512 bits, `osm_control` in VHDL) flag `n` is bit `OPTM_SIZE + n`, right behind the menu items. Nothing in VHDL uses these bits. `OPTM_SIZE + OPTM_FLAGS` has to be 512 or less; the Shell checks this when it starts.
- In the config file flag `n` is byte `OPTM_SIZE + n`, with the value 0 or 1 like every other byte. The size of the file is `OPTM_SIZE + OPTM_FLAGS` (333 + 7 = 340 bytes). A file of any other size counts as corrupt, as before: factory defaults, and nothing is saved. `make_config.sh <file> auto` creates a file of the right size. A file that starts with `0xFF` is new: factory defaults, all flags 0.
- `M2M$GET_SETTING` and `M2M$SET_SETTING` accept the index `@OPTM_ICOUNT + n`. The comparison that decides whether the settings have to be saved (`ROSM_CHANGES`) and the saving itself (`ROSM_SAVE`) include the flags; the tables of `config.vhd` that exclude mount and load lines are not read for them, because these tables end with the last menu item.
- The menu engine does not know the flags: they have no line, and they cost no menu heap and no stack.

`make_rom.sh` exports `OPTM_FLAGS` (to `globals.asm`) and the numbers of the flags as `C64_FLAG_WARN_*` (to `osm_const.asm`).

## 5. Implementation

### 5.1 The window: `M2M/rom/warnings.asm`

- `WARN$OPEN` switches the OSM off and draws an empty full-screen window. The caller prints the text with `SCR$PRINTSTR`, starting in the first line: an empty line, the title (line 2, in the title color), an empty line, and the text in the lines 4 to 17, notes included. A line has at most 42 characters including the space at its beginning. So the text touches no line of the window: one empty character remains to the frame on all four sides (columns 1 and 43, lines 1 and 31), and one empty line above and below the separator (lines 18 and 20).
- `WARN$ASK` prints a separator in line 19 and the instructions in the lines 21 to 30, shows the window and waits. Output: Carry = 1 and the tick in `R8`, or Carry = 0. The OSM is off afterwards. After the fourth key it waits until no cursor key is pressed, at least 0.3 seconds, so that the user sees the feedback and the key does not move the cursor in the menu.
- `WARN$WAIT` is the window of rule 3: it returns with Carry = 1 as soon as `VD_ANY_DIRTY` (`vdrives.asm`) reports no unsaved data, or with Carry = 0 if the user leaves.
- Both call `HANDLE_IO` while they wait, discard keys that were pressed before the window opened, and set `HM_KEYREAD`, so that the invisible session of a keyboard shortcut waits before it connects the keyboard to the C64 again. When a window closes, the keys that are held at this moment or that were pressed since the last scan are discarded as well (`_WARN_KEYS_DONE`): an Enter that the user presses while the window waits its last 0.3 seconds would otherwise reach the menu and select the line again, or reach the file browser.

### 5.2 The decision: `CORE/m2m-rom/warnings_c64.asm`

`OSM_SEL_PRE` calls `WARN_PRE` before everything else. At this time `menu.asm` has already changed the selected state of the menu items on the heap (`OPTM_IR_STDSEL`), and `M2M$CFM_DATA` still has the state from before the selection. `WARN_PRE` evaluates rule 1 by testing the state of each warning on both, handles rule 2 for the group `C64_OPTM_G_MOUNT_CRT`, and applies rule 3. If there was a window and the user went on, it draws the menu again, except for the line `CRT:`, where the file browser comes next, and in the invisible session of a keyboard shortcut. The flag is written at the very end, after all windows were confirmed. `WARN_REU_CRT_OK` is the variable behind "has not confirmed since the core was started"; `WARN_INIT` clears it when the firmware starts.

### 5.3 Cancelling a selection

`OSM_SEL_PRE` has a new return value: `R8 = OSM_SEL_CANCEL` (1). `OPTM_CB_SEL` (`options.asm`) then copies the state of all menu items from `M2M$CFM_DATA` back to `OPTM_IR_STDSEL`, draws the menu again (not in the invisible session of a keyboard shortcut, `OPTM_DIRECT`) and returns. It does not mount or load anything, does not change `M2M$CFM_DATA` and does not call `OSM_SEL_POST`.

## 6. What does not change

- Selections without a warning and without unsaved data run the same code as before, in the same order, plus the test in `WARN_PRE`.
- The menu has the same lines, and every `C_MENU_*` index is the same.
- `RESET_CORE`, the mount code, the file browser, the unload of a `.crt` and the drive modes are unchanged.
- The RTL is unchanged, apart from constants that only the firmware uses.
