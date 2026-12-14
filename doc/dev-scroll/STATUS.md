# Faster and more consistent scrolling (issue #273)

Part of WIP-V6-A31 (branch `mh_fix_273`, merged into `develop` on 2026-12-14). Simulated, not synthesized, not tested on hardware. The specification is `SPEC.md` in this folder.

## 1. The problem

A held cursor up or cursor down key repeated by counting the calls of `KEYB$SCAN`: 32768 calls until the first repeat and 4096 calls between two repeats (`M2M$TYPEMATIC_DLY`, `M2M$TYPEMATIC_SPD`, "0.5 s and 12 per second" for the bare loop of 2021). Every loop that waits for a key also runs `HANDLE_IO` and more, so the repeat became slower with everything that was added to these loops, and each loop had a speed of its own. Measured in the full-system simulation of the firmware of `develop` (`bbdabcf4`; the Shell sources are the same at the base of this branch):

| | one pass of the key loop | first repeat after | then |
|---|---|---|---|
| menu (`_OPTMGK_LOOP`) | 43.95 µs | 1.44 s | one step per 180 ms: 5.6 steps per second |
| file browser, cursor inside the page (`_S_INPUT_LOOP`) | 30.05 µs | 0.99 s | one step per 123 ms: 8.1 steps per second |
| file browser, list scrolls | plus 5.2 ms for the redraw of the page | 0.99 s | one step per 128 ms: 7.8 steps per second |

A directory of 300 entries took 39 seconds from top to bottom.

## 2. What the user gets

| | first repeat after | then |
|---|---|---|
| every menu | 0.3 s | 20 steps per second |
| file browser | 0.3 s | 20 steps per second for 1.2 s, then the speed doubles every 0.75 s up to 76 steps per second (reached 2.9 s after the key press) |

In the file browser the cursor has moved 26 lines after 1.5 s, 90 after 3 s, 166 after 4 s and 243 after 5 s; 300 entries take 5.7 s and 1000 entries 15 s. Releasing the key stops at once, and the next press starts slowly again, so the last lines are done with taps or with a short hold. Cursor left and right (page up and down, first and last menu item) are unchanged and do not repeat.

## 3. Decisions

- **Real time instead of loop passes.** The repeat is measured with `IO$CYC_MID`, the middle word of the cycle counter of QNICE (1.31 ms per count), as the key repeat of the keyboard shortcuts in `shortcuts.asm` already does. The speed no longer depends on what else the loop does, and menu and file browser have the same base speed.
- **A profile is a table of intervals**, one per repeat, the last one for all further repeats. The state of a key is the time of its last step and the number of the running interval: two words per key, the four words that the old typematic had, so the RAM layout does not change. The numbers of the speed are data in `keyboard.asm` (`KEYB_REP_STD`, `KEYB_REP_ACC`) and can be tuned without touching code.
- **The acceleration belongs to the caller.** `KEYB$SCAN` (menus and everything else) repeats at a constant speed; only the file browser calls `KEYB$SCAN_ACC`. A menu wraps around at its ends and has at most a page of lines, so a cursor that gets faster and faster would only overshoot there.
- **The numbers.** 0.3 s until the first repeat is short enough to feel direct and longer than a tap. 20 steps per second is in the range of the key repeat of a PC keyboard: the cursor crosses a page of the file browser (31 lines) in 1.5 s, and it can still be stopped on a line. The acceleration starts after one page at constant speed and follows a speed that doubles every 0.75 s, so that equal times feel like equal gains. At the top speed of 76 lines per second (2.5 pages per second) the first letters of a sorted directory should still be readable, and the overshoot of a human reaction time of a quarter of a second is 19 lines, less than a page.
- **The file browser scrolls by moving the page.** Clearing and redrawing the page on every step takes 5.2 ms, during which part of the page is empty: at 20 to 76 steps per second that would flicker and take up to 40 % of the time of QNICE. A scroll by one line now moves the characters of the page in the video RAM and prints one entry with the unchanged `SHOW_DIR`, so every row is rendered by the same code as before. This is the first code of the firmware that reads the video RAM through QNICE (section 3.2 of the specification).
- **Cursor left and right do not repeat** (pages in the file browser, first and last item of a menu, pages of the help screens). Decided by sy2002 on 2026-12-14.
- **A key that is held while the screen changes** (the menu opens, the file browser opens or returns to the menu) goes on repeating there without a new delay, as the old firmware did at its lower speed. It stays that way (sy2002, 2026-12-14).

## 4. Verification

Everything below is simulation or emulation of the firmware; nothing ran on a MEGA65.

**The firmware in the full-system simulation** (the real QNICE CPU with the firmware ROM, video RAM and a model of the SD card; section 7), old firmware (`bbdabcf4`) against new:

- *Menu at real speed.* Cursor down held for 900 ms: 14 steps, the first 0.06 ms after the key went down, the second 300.1 ms later, then one every 49.80 to 49.84 ms. A tap of 150 ms: one step. A hold of 330 ms: two steps. In all three cases nothing moved after the release.
- *File browser at real speed*, a folder of 400 entries, cursor down held for 4 s: 167 steps. The second step came 299.2 ms after the first, and every later interval is the one of the table within 0.03 ms, also from the moment the list starts to scroll (step 31). From 2.91 s on the steps come every 13.107 ms (76.3 per second). 137 of the steps scrolled the list by one line (0.47 to 0.61 ms each; 0.45 ms was the shortest in the run of the single keys). Nothing moved after the release, and the page on the screen is then 31 consecutive entries of the sorted folder with the cursor 167 entries below the first one. Cursor up held for 600 ms right after that: 8 steps, the second 299.1 ms after the first and then one every 49.81 ms, so every press starts slowly again. A tap of 100 ms: one step.
- *Same display.* 208 single keys in a folder of 120 entries (cursor down and up over both ends of the page, pages with and without a remainder, the ends of the list), with a dump of the complete video RAM (characters and attributes) after every key on the old and on the new firmware: all 211 dumps are identical. 37 of these scrolls took the one-line path. The lowest stack pointer (`0xFE95`) and the highest register bank (29) of the browser are the same in both runs.

**New regression tests** in `M2M/rom/tests/` (`README.md` there describes them):

- `keyrepeat_test.py` (emulator, about 15 s): the real scanner against a model written from section 2.4 of the specification. 53,203 calls in 20 scenarios (taps, holds through both profiles, a busy caller, both keys, the wrap-around of the counter, changes of the caller in the middle of a hold, a key held at `KEYB$INIT`, random scripts), the register contract after every call, the profile tables against the formula and the numbers of section 2.2, the callers of section 2.5; 28 of 28 mutants caught.
- `browser_scroll_test.py` (simulated hardware as in `strrom_sim_test.py`: the real QNICE CPU in the real `qnice_wrapper.vhd` with the video RAM; 3 to 10 minutes): the real `SELECT_FILE`, `SHOW_DIR`, `SELECT_LINE`, `screen.asm` and list routines with scripted keys, built twice, as it is and as a reference in which every scroll redraws the page. 1813 keys in 36 sessions, on lists of 30 to 100 entries in the window of the core and on lists of 5 to 8 entries in windows of 1 to 3 rows: after every key both builds agree on both planes of the complete video RAM, the cursor, the device selection, the registers of the browser and what it returns, and both agree with an independent model of the screen. A direct test of `SCR$SCROLLINNER` checks every cell of both planes and the register contract in 12 cases. 30 of 30 mutants caught; a copy of `qnice_wrapper.vhd` whose read path returns the wrong byte of the video RAM is caught too. In a complete run the build with the one-line path has to need less than 75 % of the clock cycles of the reference build (it needs 42 %), so a change that keeps the screen right and makes the scroll slow fails as well.

**Two independent reviews**, each with the specification and the commits only, each with tests and mutants of its own: no defect in the firmware.

- The first compared, in an emulator copy with a model of the two planes of the video RAM, the file browser as it is, the same code without the one-line path and the code of `bbdabcf4`: identical screens, registers, cursor and device selection in 17,513 states of 120 cases (five window geometries, among them pages of one and of two rows; lists from one entry less than a page to three pages; 3617 one-line scrolls through all four ways into the scroll code), and the scanner against its own model of the specification in 19,978 scans.
- The second went through the firmware diff once more, recomputed the numbers of the specification and of this record, and ran 37 mutants of its own against the two new tests: 34 were caught, and the firmware behaves the same with the other three (one of them only costs time, in a window of one row).

**Existing tests:** the firmware group of `doc/dev-a22x3/tools/suites.py` (`make_rom`, `menu_run`, `menu_verify`, `strrom`, `strrom_tool`, `strrom_sim`, `rosm`, `jiffy`, `summary`, `crt_unload`, `shortcuts`, `next_disk`, `cfm`, `saving_text`, `hidden_redraw`), `mount_reject_test.py` and `bankdepth_test.py` (deepest register bank level 41 of 64, as before) pass. The Shell ROM has 20630 of 28672 words (20395 before); the string ROM and the RAM layout are unchanged (no variable was added, and the scanner needs one register bank instead of three); the variant of the firmware without `RELEASE` assembles.

**Not covered by an automated test:** the real scanner, the real file browser and the real cycle counter together. Each of the two tests replaces one of them (`keyrepeat_test.py` the counter, `browser_scroll_test.py` the scanner); only the full-system simulation above runs all three, and it is run by hand (section 7).

**Not verified:** the read path of the video RAM in the FPGA (first use by the firmware). It is the same RAM entity and the same clock edge as the string ROM and the RAM of the C64, which QNICE reads through the same multiplexer, both video RAMs get the same inputs on the port of QNICE, and the path has been part of every bitstream; the hardware test (section 6, steps 3 and 4) confirms or refutes it within a minute. What the display shows while the page is being moved (0.5 ms, not synchronized to the picture): a single frame can show one row twice or the new row still empty. And the feel of the numbers: section 8.

## 5. Load: what QNICE does meanwhile

`HANDLE_IO`, which serves the disk drives of the core, runs once per pass of the loop that waits for a key.

| | old firmware | new firmware |
|---|---|---|
| menu, no key: one pass | 43.95 µs | 43.19 µs (the scanner needs 13 instructions less) |
| menu, key held | | 43.92 µs average, including the steps |
| one step in the menu | below 0.1 ms | 0.03 to 0.1 ms |
| file browser, no key: one pass | 30.05 µs | 29.21 µs |
| file browser, cursor down held for 4 s (167 steps, 137 of them scrolls) | | 30.43 µs average, including the steps |
| cursor step inside the page | 0.02 ms | 0.025 ms |
| scroll by one line | 5.2 ms (redraw) | 0.45 to 0.61 ms |
| scrolling at full speed | 7.8 steps per second: 4.1 % of the time | 76.3 steps per second: 4.1 % of the time |
| longest time without `HANDLE_IO` caused by a scroll step | 5.2 ms | 0.6 ms (5.2 ms for a page, as before) |

At 76 steps per second the list scrolls ten times as fast as before and takes the same share of the time of QNICE. While the key was held in the menu and in the file browser, `HANDLE_IO` ran 22,770 and 32,860 times per second; without a key the old firmware runs it 22,750 and 33,280 times per second.

## 6. Hardware test

TL;DR: hold cursor down and cursor up in the menu and in a long folder of the file browser. It has to be fast, even and without garbage on the screen, on VGA and on HDMI.

1. Menu (Help): hold cursor down. After a third of a second the cursor runs at about 20 lines per second and wraps around at the end. It stops at once when the key is released. A tap moves exactly one line.
2. File browser in a folder with 150 or more entries (any large folder of disk images does): hold cursor down. One page at the speed of the menu, then faster and faster for a second and a half, then constant at about two and a half pages per second. The list stays readable while it runs.
3. Release somewhere in the middle, more than a page below the top, and look at the page: every row shows a different entry, in order. Press cursor left and then cursor right (each redraws the page from the list): the page is the same as before.
4. The same with cursor up from the end of the list. At the first and at the last entry the cursor just stops.
5. Compare VGA and HDMI after a scroll: both show the same list.
6. Load a program from a mounted disk image, open the file browser while it loads and hold cursor down for a few seconds: the program still loads.

A single frame in which one row is doubled or still empty while the list runs is expected (the page is moved without waiting for the picture). Rows that stay wrong after the release, or steady flicker, are not. Please report the board (R3 or R6), and for a failure a photo of the screen. The section of WIP-V6-A31 in `tests/README.md` has these steps.

## 7. How the numbers were measured

With the full-system simulation of `doc/dev-a22x3/sim/` (nvc; the unmodified `qnice_wrapper.vhd` with the firmware ROM, a model of the SD card, scripted keys). That tool set got what this work needed: it runs on the current sources again (its range guards for `qnice_wrapper.vhd` no longer applied, the design checks these indexes itself since `4e3bb3fb`), a script can switch the time compression of the cycle counter (compressed for the boot, real time while keys are held: command `cycspeed`), and `vram.log` has every access to the video RAM with its time. The scenarios, the generator of the SD card images with folders of 120 and 400 entries and the two evaluation scripts are in `sim/` of this folder; its `README.md` has the commands. The time of one pass of a loop is the time between two points of a script divided by the number of passes (program counter watch of the testbench); a step is a burst of accesses to the video RAM. Simulated time: 0.72 s for the boot, 1 to 6 s per scenario.

## 8. Open

- **The hardware test** of section 6.
- **The numbers on a MEGA65.** sy2002 tried both profiles on 2026-12-14 in a browser page that moves a list with the same intervals and accepted them. That page cannot show what the MEGA65 adds: 50 or 60 pictures per second, and a page that is moved without waiting for the picture (section 4). The numbers are two tables in `keyboard.asm`; `keyrepeat_test.py` checks the tables against the formula of the specification, so a change of the numbers is a change of the tables and their comments, of sections 1 and 2.2 of the specification, of the expectations of that test and of its entry in the README of the tests, of sections 2, 3 and 6 of this record and of the paragraph on the key repeat in section 3.4 of `AGENTS.md`. If the top speed is too fast on the hardware: at 76 steps per second a reaction time of 0.2 to 0.3 s overshoots by 15 to 23 lines; a top speed of 50 would overshoot by 10 to 15 and need 21 s instead of 15 s for 1000 entries.
