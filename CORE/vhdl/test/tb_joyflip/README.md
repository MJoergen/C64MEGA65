# tb_joyflip: "Flip joystick ports" with mice, joysticks and paddles

The settings in the submenus `Mouse` and `Paddles` belong to the sockets of
the MEGA65, not to the C64 ports. `Flip joystick ports` moves the processed
device of a socket, its five lines and its two paddle values, to the other
C64 port, so the setting moves with the device
([issue #266](https://github.com/MJoergen/C64MEGA65/issues/266)). This bench
checks that from the pins to what the C64 reads. Background:
`doc/developers/keyboard-and-joysticks.md`, section "Flip joystick ports and
the settings per socket".

```text
CORE/vhdl/test/tb_joyflip/run.sh             # variants 1 to 4, in parallel, less than a minute
CORE/vhdl/test/tb_joyflip/run.sh 2           # one variant
CORE/vhdl/test/tb_joyflip/run.sh control     # must FAIL inside: see below
```

The last line is `RESULT: PASS` or `RESULT: FAIL ...`. Uses nvc if it is
installed, GHDL otherwise.

Real: `mouse_input.vhdl` with a model of the paddle pins, `cdc_stable.vhd`,
`debouncer.vhd` with its `amiga_mouse.vhd` and `debounce.vhd`, and
`keyboard.vhd`, wired as in `framework.vhd`. Copied into `tb_joyflip.vhd`
between `--VERBATIM-BEGIN` and `--VERBATIM-END`, and compared with the sources
(comments included) before every run: `correct_and_flip_paddles` of
`qnice_wrapper.vhd` and the paddle selection of `fpga64_sid_iec.vhd`. Models:
`xpm_cdc_array_single` and the digital pins.

The bench reads both ports like `tests/input-devices/inputmon.prg` does. In
variants 1, 2 and 4 a program also pulls the five lines of one C64 port low:
the board may pull the pins of a socket only while it is set to `C64`. A
monitor fails the run if a movement of the mouse reaches a direction line, or
if a button changes where none may, also while the flip changes.

| Variant | Setup |
|---|---|
| 1 | Amiga mouse in socket 1 (pins 5 and 9 open), `Port 1: Amiga`; joystick in socket 2 |
| 2 | as 1, but the mouse holds pins 5 and 9 high: right and middle button, and `#1: MEGA+left = right` |
| 3 | Commodore paddles in socket 1, Atari CX30 paddles in socket 2, `Paddles` > `Port 2: Atari CX30` |
| 4 | as 1, but `Port 2: Amiga`: the joystick loses its directions, POT X and Y read 64 |

`control` runs variant 1 against a `debouncer.vhd` whose Amiga setting
follows the C64 port instead of the socket. That variant has to fail; the
runner then reports `RESULT: PASS`.
