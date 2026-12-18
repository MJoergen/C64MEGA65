# Test programs for the control ports

Three small BASIC V2 programs for the hardware test of joysticks, paddles and mice, on the C64MEGA65 core and on a real C64. Load a `.prg` with the `PRG:` line of the on-screen menu (the core resets the C64, loads and starts it), or on a real C64 with `LOAD`, for example `LOAD"INPUTMON",8`, and `RUN`. The `.bas` files are the sources; `build.sh` rebuilds the `.prg` files with petcat (`PETCAT` names another petcat binary).

## `inputmon.prg`: what the C64 sees on both control ports

```
INPUT MONITOR, STOP ENDS IT
TOUCH NO OTHER KEY WHILE IT RUNS

PORT 1  X 255  Y 255  LINES  0
PORT 2  X 255  Y 255  LINES  0
```

`X` is the paddle value of pin 9 (`$D419`), `Y` the one of pin 5 (`$D41A`), 0 to 255; an open pin reads 255. `LINES` is the sum of the digital lines that are low. A joystick pushed up and left with fire pressed shows 21.

| Value | Line | Pin | Joystick | Paddles | 1351 or Amiga mouse |
|---|---|---|---|---|---|
| 1 | up | 1 | up | | right button |
| 2 | down | 2 | down | | middle button |
| 4 | left | 3 | left | button of paddle X | |
| 8 | right | 4 | right | button of paddle Y | |
| 16 | fire | 6 | fire | | left button |

* **Paddles:** turning clockwise lowers the value. Atari CX30 paddles need the setting "Atari CX30" of their port (Advanced Settings, Input Devices, Paddles); with "C64" they read 255 over a large part of their travel.
* **1351, and an Amiga mouse on a port set to "Amiga":** X rises to the right, Y away from the user, both between 64 and 191 with wrap-around. An Amiga mouse on the core gives the even values 64 to 190. On a port set to "Amiga" moving the mouse must not change `LINES`. The right and middle button of an Amiga mouse need a mouse or adapter that holds pins 9 and 5 high while released.
* "Port 1" and "Port 2" in the menu of the core are the sockets of the MEGA65, the monitor shows the ports of the C64: with "Flip joystick ports" on, a device in socket 1 shows up as port 2.

The display updates about four times per second.

**Do not touch the keyboard** except STOP. While port 1 is read, `$DC00` = 64 drives keyboard column 7, and its keys show up as lines of port 1 (SPACE 16, 1 as 1, 2 as 8, CTRL 4, left arrow 2). The Commodore key (MEGA key) is in that column but on no joystick line, so it can be held for the test of "MEGA+left = right". To end the program, hold STOP until `BREAK` appears; first release the joystick or buttons of port 1 and the Commodore key, because the KERNAL does not see STOP while another line of that column is low.

How it works: line 30 switches off the timer interrupt of CIA 1 (the keyboard scan of the KERNAL would rewrite `$DC00`) and makes only bits 6 and 7 of `$DC00` outputs, to select the port for the SID. From a new selection to the first `PEEK` of the SID the program needs at least 11 ms, much more than the 1.6 ms that a real SID needs to follow; the core follows at once. Line 80 gives the KERNAL its state back. `POKE 56320,255` in front of `POKE 56333,127` makes sure that the program can only stop at a STOP poll while the interrupt is on; without it, STOP can end the program with the interrupt off and the keyboard dead.

`check_inputmon.py` runs `inputmon.prg` headlessly on py65 with the ROMs of VICE, against models of CIA 1, the keyboard, both ports and a SID that settles after 1.6 ms, and checks the screen, the wait, STOP at every moment of the loop and two controls that must fail. It needs py65 (`pip install py65`), the C64 ROM folder of VICE in `VICE_ROMS` and petcat in `PETCAT` (both default to the macOS VICE application); `--quick` takes about two minutes, the full run four and a half. It ends with `RESULT: PASS` or `RESULT: FAIL`.

## `joyecho.prg` and `joylow.prg`: the lines that the C64 pulls low (issue #98)

* `joyecho.prg` needs no device and no instrument. For the port that you enter (1 or 2) it pulls the five lines low, releases them, reads them 4 us later, as early as a C64 can, 200 times, and prints how often a line was still low: `PORT 2 : LOW READS 0 OF 200`. With nothing or an untouched joystick in the port the number is 0 on every board, also with the turbo on; with a direction or fire held it is 200. Any other number means that a line rises more slowly than the core assumes. The 43 bytes of machine code are in its `DATA` lines.
* `joylow.prg` holds lines of a port low for about five seconds, for a multimeter or an LED on R4 to R6. Enter port and line, for example `2,1`: 1 up (pin 1), 2 down (pin 2), 4 left (pin 3), 8 right (pin 4), 16 fire (pin 6), or a sum. Against pin 8 (ground) the line goes from about 5 V to below 0.5 V and back. The keyboard is dead during the five seconds. On R3 nothing happens: that board cannot pull the lines low.

How the core does it: `doc/developers/keyboard-and-joysticks.md`.
