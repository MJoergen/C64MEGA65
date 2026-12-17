# Key repeat and scrolling in the Shell (issue #273)

This is the specification of the key repeat of the cursor up and cursor down keys in the on-screen menu and in the file browser, and of the way the file browser scrolls. The record of the measurements and of the verification is `STATUS.md` in this folder.

## 1. What the user gets

- In every menu and in the file browser a held cursor up or cursor down key does its first repeat after 0.3 seconds and then 20 steps per second.
- In the file browser the repeat accelerates: after 25 repeats at 20 steps per second (1.5 seconds after the key press) the speed doubles every 0.75 seconds until it reaches 76 steps per second, 2.9 seconds after the key press. Releasing the key stops the movement at once; the next press starts slowly again.
- The speed is measured in real time: the delay and the base speed are the same in the menu and in the file browser, and the speed does not change when the list starts to scroll. It does not depend on the loop that waits for the key, as long as one pass of that loop is shorter than the time between two steps; a pass that takes longer (an access to the SD card for a disk drive of the core) delays the next step until it is over.
- The file browser scrolls a list by one line without clearing and redrawing the page.
- Everything else is unchanged: cursor left and right (first and last item in a menu, page up and down in the file browser) and all other keys do not repeat.

## 2. The key repeat (`M2M/rom/keyboard.asm`)

### 2.1 Time base

`IO$CYC_MID` (`0xFF09`) is the middle word of the 48-bit cycle counter of QNICE. It counts 65536 cycles of the 50 MHz system clock: one count ("tick") is 1.31072 ms, 762.94 ticks are one second, and the word wraps around after 85.9 seconds. The counter runs from power-on and no code of the firmware resets or stops it (`SD$WAIT_BUSY` of the Monitor only makes sure that it runs). All time differences are computed modulo 65536.

### 2.2 Repeat profiles

A repeat profile is a table of words in the firmware ROM: the first word is the amount of intervals `L`, then follow the intervals `I(1)` to `I(L)` in ticks. `I(1)` is the time between the key press and the first repeat, `I(n)` the time between repeat `n-1` and repeat `n`. `I(L)` is used for all further repeats.

| Profile | Used by | Content |
|---|---|---|
| `KEYB_REP_STD` | `KEYB$SCAN`: menus, help and welcome screens, main loop, waiting for Space after a failed load, warning windows | `L = 2`: 229 (300 ms), 38 (49.8 ms, 20.08 steps per second) |
| `KEYB_REP_ACC` | `KEYB$SCAN_ACC`: file browser | `L = 83`: 229, then 25 x 38, then the acceleration phase of 56 intervals from 36 down to 11, then 10 (13.1 ms, 76.3 steps per second) |

The acceleration phase follows a speed that doubles every 0.75 seconds: with `tick = 65536 / 50000000` seconds, `v0 = 1 / (38 * tick)` and `t = 0`, the next interval is `round(1 / (v0 * 2 ** (t / 0.75) * tick))`, and `t` grows by that interval times `tick`; the phase ends when the interval would be 10 or less, and 10 is the last entry. The first value of this sequence is 38 again, which is why the table has 25 and not 24 intervals of 38. With this profile the cursor has moved 26 lines after 1.5 s, 38 after 2 s, 90 after 3 s, 166 after 4 s and 243 after 5 s; a list of 1000 entries takes 15 seconds from top to bottom.

### 2.3 State

Each of the two repeating keys (cursor down `M2M$KEY_DOWN`, cursor up `M2M$KEY_UP`) has two words in `keyboard_vars.asm`:

- `KEYB_CDN_T`, `KEYB_CUP_T`: the value of `IO$CYC_MID` at the last step of the key (the key press or the last repeat).
- `KEYB_CDN_N`, `KEYB_CUP_N`: 0 while the key is not held; otherwise the number of the interval that runs right now (1 after the key press).

`KEYB$INIT` clears all four words, sets `KEYB_NEWKEYS` to 0 and sets `KEYB_PRESSED` to `0xFFFF`: every key counts as pressed until the first scan, so a key that is held at that moment is not new. The two keys are independent of each other.

### 2.4 `KEYB$SCAN` and `KEYB$SCAN_ACC`

Both do one scan and differ only in the profile `P` (amount of intervals `L`, intervals `I`). With `K` the keyboard word `M2M$KEYBOARD` (low active), `C` the value of `IO$CYC_MID`, `PRESSED` = `KEYB_PRESSED` and `NEW` = `KEYB_NEWKEYS`, one call does:

1. `H = not K` (16 bits).
2. `NEW = NEW or (H and not PRESSED)`: a key that went down counts as new.
3. `PRESSED = H`.
4. For the key `k` = cursor down and then for `k` = cursor up, with `T` and `N` of that key:
   - if `H and k` is zero: `N = 0`;
   - else if `N` is 0: `N = 1` and `T = C` (the key went down, or the scanner sees it held for the first time);
   - else: `i = min(N, L)` and `e = (C - T) mod 65536`; if `e >= I(i)`: `NEW = NEW or k`, `T = C`, and `N = N + 1` if `N < L`.

`KEYB_PRESSED` always mirrors the keyboard. All registers of the caller stay unchanged (the routine works in one register bank of its own and does not touch `R8` to `R12`); the status register is not preserved. `KEYB$GETKEY` is unchanged: it returns the lowest set bit of `NEW` in `R8` and clears it, or 0.

Consequences:

- The profile belongs to the call and not to the key. If a key stays held while the caller changes (the file browser closes and the menu takes over), the repeat continues with the profile of the new caller; `N` is not reduced, and `N > L` uses `I(L)` without changing `N`.
- The state of a key survives a change of the screen. A cursor key that is still held when the menu or the file browser opens, or when the file browser returns to the menu, goes on repeating there without a new delay (as before, at the new speed), and if nothing called the scanner for longer than the running interval in between (a directory is read), the first step there comes at once.
- A repeat sets the bit of the key in `NEW`. There is one bit per key, so repeats that nobody fetches do not queue up, and nothing moves after the key is released (a bit that is already set is fetched by the `KEYB$GETKEY` call that follows the scan).
- The time of a step is the time of the scan that noticed it. If the caller is busy for longer than an interval (a slow redraw), the next step comes with the first scan after that, and the interval after it starts there: no burst. An interval is therefore never shorter than the distance of two scans; the key loops of the file browser and of the menu scan every 30 and every 44 µs.
- The time since the last step is computed modulo 65536 ticks. If nothing calls the scanner for 65536 ticks (85.9 seconds) or more while a key is held, the next step can come up to one interval late.
- A key that is held when `KEYB$INIT` runs does not count as new (as before: `KEYB$INIT` marks all keys as pressed), and it repeats `I(1)` after the first scan. A key that went down while nothing called the scanner and is still held counts as new at the first scan that sees it (as before); a key that was pressed and released in such a time is lost (as before).

### 2.5 Callers

`M2M/rom/selectfile.asm` (`_S_INPUT_LOOP`) calls `KEYB$SCAN_ACC`. All other callers call `KEYB$SCAN`: `MAIN_LOOP` and `_HM_SDMOUNTED5A` in `shell.asm`, `_OPTMGK_KEYSCAN` in `options.asm`, `_WHS_SP_1` in `whs.asm`, `_WARNA_KEY` (`WARN$ASK`), `_WARNW_LOOP` (`WARN$WAIT`) and `_WARN_KEYS_DONE` (the close of both) in `warnings.asm` (the warning windows of issue #213).

## 3. The file browser (`M2M/rom/selectfile.asm`, `M2M/rom/screen.asm`)

### 3.1 Scrolling by one line

All four ways to scroll (cursor up on the first row, cursor down on the last row, page up, page down) go through `_SCROLL`, which moves the head of the visible part of the list by `R10` entries and updates the counters. If the head moved by exactly one entry, the screen is updated at `_SCROLL_1LN`:

1. `SCR$SCROLLINNER` moves the characters of the inner part of the window by one line (up if the list moved forward, down if it moved backward) and fills the row that becomes free with 0. The attributes are not touched.
2. The entry that appears is printed with `SHOW_DIR` (one entry): the new head on the first row, or the entry `rows - 1` behind the new head on the last row. The start column is 1 for the first row and `SCR$ILX` for every other row, as in a complete redraw.
3. `SCR$CUR_Y` is set to `rows + 1`, where a complete redraw leaves it.
4. The browser continues at `_S_SELECT_LOOP`, which writes the attributes of the selected row again.

A scroll by another amount clears and redraws the page as before (`_S_DRAW_DIRLIST`).

The screen after `_SCROLL_1LN` is the same as after a complete redraw, in both planes of the video RAM, and so are the internal cursor, the selected device and window at `_S_INPUT_LOOP` and the registers `R1` to `R7` of the browser. This holds because a list scrolls only if it has more entries than the page has rows: every row is in use before and after the scroll, and the selected row does not move.

### 3.2 `SCR$SCROLLINNER`

Input `R8`: 1 moves everything one line up and frees the last line, -1 (any other value) moves everything one line down and frees the first line. It uses the geometry of `SCR$CLRINNER`: the inner part is `SCR$OSM_M_DX - 2` characters wide and `SCR$OSM_M_DY - 2` lines high and starts at the video RAM address `SCR$OSM_M_DX + 1`; the frame columns are not read and not written. It selects the device `M2M$VRAM_DATA` and the 4k window 0 and leaves them selected, leaves all registers and the internal cursor unchanged, and uses one register bank and no stack beyond its return address.

The routine reads the video RAM through QNICE. The board has two video RAMs with the same content, one for the VGA and one for the HDMI output; QNICE writes both and reads the one of the VGA output.

## 4. What must not change

- The behavior of every key other than a held cursor up or cursor down key.
- The meaning of `KEYB_NEWKEYS` and `KEYB$GETKEY`, and the register contract of `KEYB$SCAN`. `KEYB_PRESSED` now mirrors the keyboard at every scan (the old repeat cleared the bit of the repeating key for one scan); no code outside the scanner reads it.
- What the file browser shows after any sequence of keys, and what it returns.
- The RAM layout (no new variable), the depth of the register banks (41 of 64 in the deepest chain) and of the stacks.
- How often `HANDLE_IO` runs while no key is held.
