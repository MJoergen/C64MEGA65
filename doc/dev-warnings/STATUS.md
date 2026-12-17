# Warning windows (issue #213): record

Part of WIP-V6-A32, which works on hardware (sy2002 on 2026-12-17, board not named); the step by step test is open (section 6). The empty characters between the texts and the lines of the windows (`SPEC.md`, section 5.1) are newer than WIP-V6-A32 and come with the next alpha. The specification is `SPEC.md` in this folder.

## 1. The problem

Since the simulated REU can run in parallel to hardware cartridges and to simulated cartridges, it is easy to leave it on by accident, and most C64 software does not expect a REU: the result looks like an incompatible core. The same is true for other settings: RR-Net shares its addresses with many cartridges, JiffyDOS replaces the Kernal, a second SID at `DE00` or `DF00` sits on the Expansion Port, and a display that does not accept a raw HDMI frame rate stays black, menu included.

## 2. Decisions

Decided by sy2002 on 2026-12-16:

- A window before the setting is applied, with a bit of work to overcome it: Cursor left, right, up, down with feedback on the screen; Space, Run/Stop and Enter leave.
- F13 and then Enter only ticks the box; the four cursor keys are still needed.
- The state of the box is in the config file but not in the menu. The warnings come back only with a new config file.
- REU and simulated cartridge: only when the combination is new, not for every `.crt` that is loaded.
- Besides REU, REU with a cartridge, RR-Net and JiffyDOS also the second SID at `DE00` or `DF00`, HDMI Raw and the IEC hardware port.

Decided while it was built:

- **One rule instead of seven triggers.** Every warning belongs to a state of the settings, and the window appears when a selection makes this state true (`SPEC.md`, rule 1). So no path through the menu can be forgotten: the SID warning appears no matter whether the port or the stereo setup is selected first, and "Use hardware slot" with the REU on shows the REU window as well. `DE00` and `DF00` count as different states, because different devices use them.
- **No separate window for the REU with a hardware cartridge.** `/GAME` and `/EXROM` do not tell whether there is a cartridge (a REU, an RR-Net or a switched-off freezer leaves both high). The REU window therefore covers the hardware slot.
- **The tick counts only if the user goes on.** Someone who ticks the box and then goes back has not used the setting, so the next attempt shows the warning again. A warning too many does no harm, a missing one does.
- **Flags behind the menu items instead of hidden menu lines.** A hidden menu line would cost two words of the general stack each, of which 49 are left in the deepest call chain, and at least seven words of the menu heap. The bits behind the menu items in `M2M$CFM_DATA` cost nothing, and the config file grows by one byte per flag.
- **The reset must not get lost.** `main.vhd` silently drops a soft reset while a virtual drive holds unsaved data. The windows say "The C64 will be reset", and the order for the REU with a cartridge was to enforce the reset. So a change of the REU, RR-Net, the Kernal or the Expansion Port mode now waits for the data, with or without a warning (`SPEC.md`, rule 3). This includes the line `CRT:` while "Use hardware slot" is selected, because it switches to "Simulate cartridge".
- **A window keeps the keys for itself that are held when it closes.** An Enter that the user presses in the last 0.3 seconds of a window would otherwise be a new key for the menu: it would select the line again and switch the setting off. So the windows scan the keyboard once more when they close and discard what they find (`_WARN_KEYS_DONE`).
- **Only in the release build.** A firmware that runs in RAM (`RELEASE` not defined in `m2m-rom.asm`) holds all strings itself. With the windows it would need about 4000 words more than there are, so it does without them; 612 words are left there (729 before).

## 3. Sizes

| | before | now | limit |
|---|---|---|---|
| firmware ROM | 20630 | 21652 | 28672 words |
| string ROM | 9071 | 12995 | 16384 characters |
| config file | 333 | 340 | bytes, see `OPTM_SIZE` and `OPTM_FLAGS` |
| register banks, deepest chain | 41 | 41 | 64 |
| general stack, deepest chain | 717 | 717 | 766 words (768 minus two that the file browser keeps) |

Going on in a warning window redraws the menu while `OPTM_RUN` is on the stack and needs exactly as many words as the former maximum (a `.crt` or PRG load in the visible menu).

## 4. Verification

Everything below is simulation or emulation of the firmware. The specification and the code were written first; the tests were written by someone else from the specification.

**The firmware code in the QNICE emulator** (`M2M/rom/tests/warnings_test.py`): the real `warnings.asm`, `warnings_c64.asm`, `OPTM_CB_SEL`, `OSM_SEL_PRE`, `OSM_SEL_POST` and the real menu engine with the menu of `config.vhd` against an independent model: more than 5000 selections and key sequences, the complete screen of every window with every note, registers, stack and register bank of every routine, and 76 mutants, all caught. `--full` runs rule 1 on the product of all settings that it depends on (about 62000 cases).

**The config file** (`M2M/rom/tests/config_file_test.py`): the real load and save code with the FAT32 library on a card image: a new file, a change of a flag alone, the state after a restart, a file of the old size, one byte too many, no file, an illegal value; 11 mutants.

**The whole system in simulation** (`doc/dev-a22x3/sim/`, scenarios in `sim/` next to this file): the real firmware ROM on the simulated QNICE with keyboard, SD card, menu and the registers of the core. Thirteen scenarios cover every window with every note, every way out of it, the box and the config file including a new start with the saved card, the paths of the REU with a cartridge, the keyboard shortcut Load CRT over a running program, keys that are held for seconds, and "Please wait" with a real write-back of a disk image. In all cases the bits of the menu change after the window has closed, and the reset comes last.

**Nothing else changed.** Two independent comparisons with the firmware before this change:

- Seven existing scenarios of the full-system simulation (start, menu, file browser, mounting, loading, shortcuts) give the same register writes, the same screens, the same commands and the same bytes on the SD card. The remaining differences are the number for the free ROM, one word less of free memory and the timing of the idle loop.
- The old and the new code for a selection in the menu, run side by side in the QNICE emulator for more than 60000 selections in random states of the menu: without a window there is no difference; after a window that the user confirmed, the rest of the selection is the same as before. Loading and saving the config file: 60 scenarios without a difference in the bytes of the menu.

**Stack and register banks** in the simulation: the lowest stack pointer leaves 49 words, exactly as before (a `.crt` load in the visible menu); the highest register bank is 38 in the runs and 41 in the static analysis, as before, of 64.

**Three independent reviews** (logic of the firmware, facts and wording, side effects), each with the specification and the commits only and with tests and mutants of its own: no open defect.

## 5. Known limits

- The reset at the end of loading a `.crt` is still lost if a virtual drive holds unsaved data at that moment (as before, with and without REU). Between the selection of the line `CRT:` and that moment the user is in the file browser, which saves the data in the background, so it needs a program that writes to a disk image in exactly these seconds.
- A config file of an older alpha that is renamed to the new version is seven bytes too short and is rejected: factory defaults, and nothing is saved.

## 6. Open

- The hardware test: section WIP-V6-A32 in `tests/README.md`.
- The user's manual: documentation issue in `Kugelblitz360/C64MEGA65DOCS`.
