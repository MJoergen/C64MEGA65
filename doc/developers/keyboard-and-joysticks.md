# Keyboard, joysticks, paddles and mice

This chapter follows a key press and a joystick move from the MEGA65 to CIA 1
of the C64, and the other way round: the lines that the C64 pulls low at the
joystick sockets. Then it shows how the paddle pins are measured, and how
paddles, a 1351 and an Amiga mouse reach the SID. If you do not know the
layers of the core yet, read [Architecture](architecture.md) first.

* [Words used in this chapter](#words-used-in-this-chapter)
* [How a C64 reads its keyboard](#how-a-c64-reads-its-keyboard)
* [From the MEGA65 keyboard to the matrix](#from-the-mega65-keyboard-to-the-matrix)
* [Special keys](#special-keys)
* [Joysticks on the same lines](#joysticks-on-the-same-lines)
* [Joystick lines in both directions](#joystick-lines-in-both-directions)
* [Our own echo and the guard time](#our-own-echo-and-the-guard-time)
* [Paddles](#paddles)
* [Atari CX30 paddles](#atari-cx30-paddles)
* [The 1351 mouse](#the-1351-mouse)
* [The Amiga mouse as a 1351](#the-amiga-mouse-as-a-1351)
* [Right click with the MEGA key](#right-click-with-the-mega-key)
* [Flip joystick ports and the settings per socket](#flip-joystick-ports-and-the-settings-per-socket)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## Words used in this chapter

The MEGA65 has two joystick sockets and the C64 has two control ports. With
"Flip joystick ports" switched off, socket 1 is C64 port 1. But they are not
the same thing, and the code keeps them apart:

| Name | What it is | In the code |
|---|---|---|
| socket 1, socket 2 | the two DB9 sockets of the MEGA65 | `fa_*` and `fb_*` in the board files; index 0 and 1 of the two-element vectors in `debouncer.vhd` |
| C64 port 1 | CIA 1 port B, `$DC01` | `cia1_pb*`, `joy_1_*` in `keyboard.vhd` and `main.vhd` |
| C64 port 2 | CIA 1 port A, `$DC00` | `cia1_pa*`, `joy_2_*` in `keyboard.vhd` and `main.vhd` |
| line | one of the five digital lines of a port | bit 0 up, 1 down, 2 left, 3 right, 4 fire, all low active |

Careful in `framework.vhd` and in the board files: there `joy_1_*` are the
pins of socket 1, and `main_joy1_*` are the lines of C64 port 1. The menu
items "Port 1" and "Port 2" in the submenus "Mouse" and "Paddles" are the
sockets.

## How a C64 reads its keyboard

The keyboard of a C64 is a grid of 8 by 8 wires. Every key sits on a
crossing and connects its column wire with its row wire while it is held.
The eight columns go to port A of CIA 1 (`$DC00`), the eight rows to port B
(`$DC01`). Both ports have pull-ups, so a line that nobody pulls down reads
as 1.

The Kernal scans the keyboard in its timer interrupt, sixty times per second
(the routine at `$EA87`). It makes port A an output and port B an input,
pulls one column low and looks which rows went low with it. Example: the user
holds the key A, which sits on column PA1 and row PB2.

```
                 PA0       PA1       PA2        $DC00: outputs, the Kernal writes $FD
                  |         |(low)    |
     PB0 ---------+---------+---------+------  ...
                  |         |         |
     PB1 ---------+---------+---------+------  ...
                  |         |         |
     PB2 ---------+---------A---------+------  ...  A is held: PB2 is pulled down by PA1
                  |         |         |
                                                $DC01: inputs, reads $FB (bit 2 is 0)
```

First the Kernal writes `$00` (all columns low) and reads `$DC01`. Anything
but `$FF` means that some key is held. Then it walks the columns, `$FE`,
`$FD`, `$FB` and so on. At `$FD` it reads `$FB`: column 1, row 2, the key A.

The whole matrix, columns PA0 to PA7 from left to right:

| | PA0 | PA1 | PA2 | PA3 | PA4 | PA5 | PA6 | PA7 |
|---|---|---|---|---|---|---|---|---|
| PB0 | Del | 3 | 5 | 7 | 9 | + | Pound | 1 |
| PB1 | Return | W | R | Y | I | P | `*` | Left arrow |
| PB2 | Cursor right | A | D | G | J | L | ; | Ctrl |
| PB3 | F7 | 4 | 6 | 8 | 0 | - | Clr/Home | 2 |
| PB4 | F1 | Z | C | B | M | . | Right Shift | Space |
| PB5 | F3 | S | F | H | K | : | = | Commodore |
| PB6 | F5 | E | T | U | O | @ | Up arrow | Q |
| PB7 | Cursor down | Left Shift | X | V | N | , | / | Run/Stop |

Nothing forces software to scan in this direction. A program may as well
drive the rows on port B and read the columns on port A, and the core
supports both. Restore is not in the matrix, see [Special keys](#special-keys).

## From the MEGA65 keyboard to the matrix

The MEGA65 keyboard has a controller of its own. It talks to the FPGA over a
serial link of three wires: a clock (`kio8`), the data to the keyboard, which
carries the colors of the power LED and the drive LED (`kio9`), and the state
of all keys (`kio10`).

```
 +-----------------+  kio8/9/10  +---------------------+         +--------------------+
 | MEGA65 keyboard |<----------->| mega65kbd_to_matrix |-------->| matrix_to_keynum   |
 | own controller  | serial link | state of all keys,  |         | walks keys 0 to 79 |
 +-----------------+             | Caps Lock line      |         | 438 ticks each     |
                                 +---------------------+         +--------------------+
                                           both inside m2m_keyb.vhd        |
                                                                           | key_num,
                                                                           | key_pressed_n
                                                                           v
          CIA 1 <------- AND logic: the matrix <------- key_pressed_n(79 downto 0)
                                     keyboard.vhd       one register per key
```

* `mega65kbd_to_matrix.vhdl` comes from the MEGA65 core (Paul
  Gardner-Stephen). It runs the serial link and keeps the state of all keys in
  a small RAM. It also delivers the Caps Lock line and drives the LEDs.
* `matrix_to_keynum.vhdl` walks through the 80 key numbers of the MEGA65, one
  key every 438 ticks (`keyscan_delay`), which is a round of 1.11 ms at the PAL
  clock. For each key it presents `m65_key_num` together with the debounced
  state of that key.
* `m2m_keyb.vhd` wraps both. It passes the walk on as `key_num_o` and
  `key_pressed_n_o`, and it reports the keys that the Shell needs to QNICE
  (`qnice_keys_n_o`, the `M2M$KEY_*` bits of `sysdef.asm`).
* `CORE/vhdl/keyboard.vhd` stores the state of the key that the walk is at in
  `key_pressed_n(key_num_i)`, one register per key. A key press reaches its
  register within about 1.6 ms, a release within about 2.7 ms. The Kernal
  looks only every 16.7 ms, so it never notices.

The rest is combinational logic that rebuilds the matrix. Each input bit of
CIA 1 is the AND of its own output bit, of every crossing on its line and of
the joystick line. Shortened, for row PB2 (the line of the key A):

```
cia1_pbi_o(2) <= cia1_pbo_i(2)                          and   -- the CIA drives PB2 itself
                 (cia1_pao_i(0) or key_pressed_n(...))  and   -- PA0: Cursor right
                 (cia1_pao_i(1) or key_pressed_n(m65_a)) and  -- PA1: A
                 ...                                          -- PA2 to PA7
                 joy_1_left_n_i;                              -- joystick, see below
```

Read it like this: PB2 reads 0 if the CIA drives it low itself, or if a
column is low whose key on this row is held, or if the joystick in C64 port 1
pulls its left line. `cia1_pai_o` is built the same way for a scan in the
other direction. `cia1_pao_i` and `cia1_pbo_i` are `pa_out` and `pb_out` of
`mos6526.v`: the data register OR NOT the direction register. A bit is 0
only while it is an output with a 0, so the logic does not need the
direction registers.

`keyboard.vhd` replaces `fpga64_keyboard.vhd` of MiSTer, which expects a PS/2
keyboard. `fpga64_sid_iec.vhd` gives us the ports of CIA 1 for it
(`cia1_pa_i`, `cia1_pa_o`, `cia1_pb_i`, `cia1_pb_o`), see
[What we changed in the MiSTer core](mister-core.md).

The MEGA65 keyboard has more keys than a C64:

* Cursor down and cursor right are the two cursor keys of the C64. Cursor up
  and cursor left are extra keys. `keyboard.vhd` turns them into the C64 key
  plus Right Shift, as a C64 user would type them.
* The MEGA key is the Commodore key.
* Help, Esc, Tab, Alt, No Scroll, Caps Lock and F9 to F14 are not in the
  matrix. Some of them have other jobs, see the next section.

While the on-screen menu is open, the Shell decouples the C64 from the
keyboard: `enable_core_i` of `m2m_keyb.vhd` is 0 (CSR bit `M2M$CSR_KBD`), and
every key reads as released for the C64. The two C64 ports are switched off
in the same way (`M2M$CSR_JOY1`, `M2M$CSR_JOY2`, `joy_1_on` and `joy_2_on` of
`debouncer.vhd`). The Caps Lock state and the MEGA key stay valid.

## Special keys

**Restore** is not part of the matrix. On a real C64 it fires a short pulse
into the NMI line of the CPU. `keyboard.vhd` gives its plain state as
`restore_n`, and `main.vhd` ANDs it into the NMI of the CPU: directly in the
mode "Use hardware slot" (together with the NMI line of the cartridge), and
through `cartridge.vhd` in the mode "Simulate cartridge", because there the
NMI of the CPU is `nmi_o` of `cartridge.vhd` (Restore and the freeze key share
its input `freeze_key_i`, see [Simulated cartridges](simulated-cartridges.md)).
The 6510 takes an NMI at the falling edge, so holding Restore gives one NMI,
as on a real C64.

**Caps Lock** is the turbo switch (GitHub issue #261). The MEGA65 keyboard
toggles Caps Lock by itself, lights its LED and sends that state on its own
bit of the serial frame. `m2m_keyb.vhd` filters it: a new state is accepted
after it was stable for 4 ms, so a single broken frame cannot flip it. The
result is `capslock_n_o`, which keeps working while the menu is open. While
Caps Lock is on, `mega65.vhd` sets the turbo to Smart at 4x, whatever the
menu says; see [Turbo modes](turbo.md). The state is never saved: the LED
always shows it.

**Help** opens and closes the on-screen menu. It is one of the QNICE key bits
(`M2M$KEY_HELP`), the C64 never sees it.

**F9 to F14** are the keyboard shortcuts (GitHub issue #142). F10, F12 and
F14 are Shift+F9, Shift+F11 and Shift+F13, because the MEGA65 has three
physical keys for them. The submenu "Keyboard Shortcuts" gives each of the
six an action. All actions are done by the Shell, except Freeze (the default
of F9), which `keyboard.vhd` handles:

* When F9, F11 or F13 goes down, `shortcut_keys_proc` samples Shift. This
  decides between F9 and F10 for the whole press: pressing or releasing Shift
  while the function key is held changes nothing.
* `freeze_n` is low while a function key is held whose resolved function is
  set to Freeze (`sc_freeze_i`, from the menu bits in `mega65.vhd`).
  `main.vhd` passes it on only to simulated cartridges with a freeze button
  (Action Replay, Final Cartridge III, Super Snapshot V5), see
  [Simulated cartridges](simulated-cartridges.md).
* While F9, F11 or F13 is held, the CIA does not see the physical Shift keys
  (`left_shift_n`, `right_shift_n`). Otherwise Shift+F9 would reach the C64
  as a plain Shift. The Shift that cursor up and cursor left add stays.

The other actions and the menu around them are explained in
[The on-screen menu](menu.md).

**MEGA** is the Commodore key for the C64. `m2m_keyb.vhd` also hands its
state to the joystick logic as `mega_key_n_o`, for the
[right click of an Amiga mouse](#right-click-with-the-mega-key).

`keyboard.vhd` can also type by itself: after a `.prg` was loaded,
`trigger_run_i` starts the small state machine `autokey_state`, which
presses R, U, N and Return for about a sixth of a second each.

## Joysticks on the same lines

A joystick is five switches to ground, one per line. C64 port 2 shares its
lines with the columns PA0 to PA4, C64 port 1 with the rows PB0 to PB4. A
real C64 has no buffer in between: the joystick pulls the same wires as the
keys.

So a joystick in C64 port 1 can type. Its lines are rows, and while the Kernal
drives any column low, a pulled row looks like a held key: fire in port 1 is row
PB4, which is Space in column PA7. That is why most games use port 2. The core
behaves the same, because `keyboard.vhd` ANDs the line of C64 port 1 into the
row bits of `cia1_pbi_o` and the line of C64 port 2 into the column bits of
`cia1_pai_o`, as shown above.

The fire line of C64 port 1 is also the light pen input of the VIC-II, as on
a real C64: `fpga64_sid_iec.vhd` takes `lp_n` from bit 4 of the input of
port B.

Before the lines reach `keyboard.vhd`, they pass `M2M/vhdl/debouncer.vhd`
in the core clock domain. The name is older than its job. Today it does
this, in this order:

```
 pins of socket 1 --> C64 mode: synchronizer, mask | Amiga mode: amiga_mouse --+
 pins of socket 2 --> C64 mode: synchronizer, mask | Amiga mode: amiga_mouse --+
                                                                               |
                            port switcher ("Flip joystick ports") <------------+
                            on/off switches of the Shell
                                          |
                                          v
                         C64 port 1, C64 port 2 --> keyboard.vhd --> CIA 1
```

A socket in C64 mode has no filter: every pin passes two flip-flops
(`async_reg`) and that is all, as on a real C64. A program sees the bounce of
a joystick contact as it would on a real machine.

## Joystick lines in both directions

A CIA port line is not only an input. A program can make it an output and
write a 0, and then the CIA pulls the line low, also on the pin of the
control port. The Kernal does this all the time: its keyboard scan pulls the
five lines of C64 port 2 low, sixty times per second. Some devices are made
for this: the C64 drives them through the port (GitHub issue #98).

| Device | The C64 drives | The C64 reads | Read after the write |
|---|---|---|---|
| SNES pad on a Trap Them adapter | clock and latch (pins 4 and 6) | data (pin 3) | 4 to 12 cycles |
| MultiJoy (8 or 16 joysticks) | address of a joystick on one port | the joystick on the other port | 4 cycles |
| Atari CX21 keypad | the rows on pins 1 to 4 | columns on pin 6 and on both paddle pins | many raster lines |
| Protopad, native mode | all five lines low, then a handshake | three buttons at a time on pins 1 to 3 | 10 cycles |

None of these devices needs the computer to drive a line high. A CIA cannot
do that either: its high level is a weak pull-up.

**The board.** R4, R5 and R6 have one open-drain driver per line (a
74AHCT1G125 whose data input is tied to ground). Its output enable is an FPGA
pin: `'0'` pulls the line to ground, `'1'` releases it. Every line has a pull-up
of 4.7 kOhm to the 5 V of the sockets. The board reads the lines back through
buffers: socket 1 through one NC7SZ126 per line, socket 2 through the level
shifter of the Expansion Port. That shared level shifter is why `main.vhd`
keeps `cart_en_o` at `'1'` at all times: without it, socket 2 does not work on
R5 and R6. R3 has no drivers, so the devices of the table above do not work
there.

```
         R4 to R6, one line                            the core
                       5 V
                        |
                      4.7k
                        |
   DB9 pin  ------------+----------------> buffer ---> fa_up_n_i      (in)
                        |
                        +---< driver <--- /OE -------- fa_up_n_o      (out, '0' = pull low)
                              (A = GND)
```

**The rule.** The C64 pulls a line low while its bit of CIA 1 is an output
with a 0, and only then, as a real C64 does. No setting, always on. The path:

```
 CIA 1 pa_out,  --> keyboard.vhd ----> debouncer.vhd -------------> pull_n ----> drivers
 pb_out             joy_*_n_o,         port switcher; released      register     fa_*_n_o
 (bits 0 to 4)      power-up guard     for Amiga mode, port off,                 fb_*_n_o
                                       framework in reset
```

* `keyboard.vhd` puts bits 0 to 4 of `pb_out` on `joy_1_*_n_o` and those of
  `pa_out` on `joy_2_*_n_o`.
* `debouncer.vhd` (`handle_pull`) routes them through the port switcher to
  the socket that is connected to the C64 port, and registers them in
  `pull_n`. These registers are the output enables of the drivers
  (`sock_pull_1_n_o`, `sock_pull_2_n_o`). A pin follows the CIA one tick
  later.
* A socket is released (all five lines `'1'`) while it is in Amiga mode,
  while the Shell has switched its C64 port off (menu open), and while
  `reset_n` is low. That `reset_n` is `not main_rst_i` of `framework.vhd`:
  the reset of the core clock domain until the clocks are locked, not the
  reset of the C64.
* On R3 the board file connects nothing: the ten outputs stay open and the
  framework gets `'1'` for every line that the C64 would pull.

**Power-up.** The output registers of the CIA are 0 after the configuration
of the FPGA, until the CIA sees its first clock enable. Without care the
board would pull all ten lines low for a moment. So `joy_out_guard_proc`
keeps the outputs at `'1'` until the CIA has shown all ten bits high once
(`joy_out_seen`).

**Reset.** A reset needs no guard of its own. It clears the registers of the
CIA, and the outputs follow within 65 ticks. A line that a program held low
is released once, as on a real C64. We do not force the outputs high for the
duration of the reset: a short reset (the one of the PRG loader lasts 32 to
35 ticks) can end before the CIA has cleared its outputs, and then the line
would be released and pulled low a second time.

The keyboard is not echoed to the pins. On a real C64 a held key connects a
line of port A with a line of port B, so the keyboard scan also shows on the
pins of port 1 while a key is held. The core pulls a line only for its own
CIA bit. No device is known that needs the echo of the matrix.

A device that drives a line high with a push-pull output works against the
driver of the board while a program holds that line low. The keyboard scan of
the Kernal does that on C64 port 2 sixty times per second. Our driver pulls
harder than a CIA, so such a device sees more current than on a real C64. The
control ports of a C64 were made for switches and open-collector outputs.

## Our own echo and the guard time

The board reads its pins back, also the ones that it pulls low itself. After
the release, the pull-up needs time to raise the line again: with a cable of
1.5 m up to about 1 us on socket 1 and about 2 us on socket 2, whose level
shifter also has bus hold (estimates from the circuit). A read in this time
would see a joystick that is held for a moment.

On a real C64 the line rises within about a microsecond, long before a
program at 1 MHz can read it again. On the MEGA65 it can rise more slowly,
and in a turbo mode a read can come much sooner. So the C64 never sees a pin
while it shows our own pull-down. Nothing gets lost by that: the input of the
CIA already contains the CIA's own output (see the AND logic above), so while
the C64 pulls a line, it reads 0 anyway. The pin only has to tell what the
device does. `debouncer.vhd` (`handle_inputs`) masks it like this:

* A line is masked in every tick in which its `pull_n` is `'0'`, and for
  `G_GUARD` ticks after that (a counter per line, `guard_cnt`).
* `held_n` takes the synchronized pin in every tick in which the line is not
  masked.
* The line that the C64 sees is the synchronized pin while the line is not
  masked, and `held_n`, the last value from before the pull, while it is.

```
 tick                  0    1                           w    w+1                w+97
                       |    |                           |    |                  |
 CIA bit          ~~~~~\________________________________/~~~~~~~~~~~~~~~~~~~~~~~~~~~
 pull_n           ~~~~~~~~~~\________________________________/~~~~~~~~~~~~~~~~~~~~~~
 pin              ~~~~~~~~~~~\________________________________/'''''''~~~~~~~~~~~~~~
                                                               (slow rise)
 masked           __________/~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\___
 line to the C64  pin       | held_n: the value from before the pull            | pin
```

`G_GUARD` is 96 ticks, three C64 cycles: 3.05 us at the PAL clock, 2.93 us at
the NTSC clock. At 1 MHz a program cannot notice the mask. The fastest
sequence is `STA $DC00` followed by `LDA $DC00`: four cycles, so the CIA
samples its input 125 ticks after its output changed. By then the mask has
ended 28 ticks ago, and the pin has had 122 ticks (3.9 us) to rise. In a
turbo mode a read can come before the mask ends. It then gets the value from
before the pull, which is right for everything that did not change in these
3 us.

If the hardware ever shows that a released line needs longer than the mask
assumes, `G_GUARD` is the value to raise (`joyecho.prg` shows it, see
[How to test a change](#how-to-test-a-change)).

## Paddles

A C64 paddle is a potentiometer between +5 V (pin 7) and a paddle pin (pin 9
for X, pin 5 for Y). The SID measures it with a capacitor: it discharges the
pin for 256 cycles, lets it go and counts the cycles until the voltage
crosses its threshold. The higher the resistance, the slower the capacitor
charges and the higher the count. A new value comes every 512 cycles. The
two buttons of a paddle pair are the left and right lines of the port.

The SID has only one pair of inputs. The two ports share it through an
analog switch, and bits 6 and 7 of CIA 1 port A select the port. The Kernal
leaves port 1 selected.

The MEGA65 board measures in the same way, with its own circuit per paddle
pin:

```
 pin 7 (+5 V) --[ paddle ]-- pin 9 --[ 1k ]--+------------+---------> NC7SZ126 --> paddle_i(n)
                                             |            |            (comparator)
                                           1.2 nF     2N7002 <------- paddle_drain_o
                                             |        (discharge, one signal for all four)
                                            GND
```

There is no pull-up on these pins. The capacitor only charges through
whatever connects the pin to +5 V: the potentiometer of a paddle or the
output of a mouse. So a pin that is open and one that is shorted to ground
both read 255. This is why the core does not try to find out what is plugged
in: the user selects the device in the menu.

`M2M/vhdl/controllers/M65/mouse_input.vhdl` (from the MEGA65 core) runs the
measurement in the QNICE clock domain and counts in microseconds (50 MHz
divided by 50). One cycle:

```
 time (us)        0                     256                   512                    768
 paddle_drain_o   ~~~~~~~~~~~~~~~~~~~~~~~\________________________________________________
 node             ________________________/'''''''''''''''''''''''''''''''''''''''''''''''
 comparator       ___________________________________/~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
 window, C64                             |<--- 258 to 512 ---->|
 window, Atari                           |<--------------- 258 to 767 --------------->|
```

The discharge is on from 0 to 255 us. Then the counter of a pin counts every
microsecond from 258 to 512 in which its comparator still reads `'0'`. The
result is 0 to 255, one step per microsecond like the SID. At 513 us the four
results are latched and the counters are cleared, so a cycle lasts 514 us.
The Atari window is explained in the next section.

The four comparator outputs pass a two-stage synchronizer first
(`pot_pins_d`, `pot_pins_dd`). Without it, an edge at the moment the counter
counts could reach some bits of it and not others.

From there the four values travel to the SID:

1. `qnice_wrapper.vhd` (`correct_and_flip_paddles`) inverts them (255 minus
   the value) and exchanges the ports if "Flip joystick ports" is on. The
   inversion is the convention of the MiSTer core: its paddle inputs carry
   255 minus the value, and `fpga64_sid_iec.vhd` inverts them back.
2. `framework.vhd` moves the four values (32 bits) into the core clock domain
   with `cdc_stable` (`i_qnice2main_paddles`). It takes a value over only when
   two samples in a row are equal. With a synchronizer per bit, the core
   could see some bits from before a change and some from after it, and a
   1351 would jump by up to 32 units.
3. `debouncer.vhd` (`handle_paddles`) replaces the values of a C64 port by the
   position of an Amiga mouse if its socket is in Amiga mode.
4. `fpga64_sid_iec.vhd` selects the port: bit 6 of `pa_out` for port 1, bit 7
   for port 2 (`pot_x1` to `pot_y2`). With neither bit set the SID reads `$FF`,
   with both the AND of both ports.

The 32 bits of `i_qnice2main_paddles` are not timed (false path), but
`cdc_stable` needs them within one core clock period of each other: a
`set_bus_skew` of 10 ns in `CORE/CORE.xdc` checks that, see
[Timing closure and the re-roll](timing-closure.md).

## Atari CX30 paddles

Atari paddles (CX30) have potentiometers of 1 MOhm, Commodore paddles
470 kOhm. A C64 reaches the value 255 at about 250 to 350 kOhm, depending on
the revision of the SID. So a Commodore paddle uses half to three quarters of
its rotation, an Atari paddle only a quarter to a third, and the rest reads
255 (GitHub issue #193).

The setting "Atari CX30" (submenu "Paddles", per socket) halves the
sensitivity. Because the charge time is proportional to the resistance (plus
the 1 kOhm in series), a factor on the time is a factor on the resistance.
The threshold of the comparator, the tolerance of the capacitor and the
voltage of the port all cancel out:

* A socket in Atari mode counts from 258 to 767 us (510 microseconds) and
  delivers half the count, rounded down: 0 to 255 with 2 us per step. A
  1 MOhm paddle then reads like a 500 kOhm paddle.
* While at least one socket is in Atari mode, the cycle is longer: it latches
  at 768 us, so it lasts 769 us. The modes of the next cycle are taken over
  at the latch (`atari_mode_a`, `atari_mode_b`).
* A socket in C64 mode always counts from 258 to 512 us, also in a long
  cycle. Its values do not change.

Do not make the long cycle longer than 832 us: a 1351 on the other socket
drives its lines again 832 us after the last discharge if no new one comes.

We use the factor 2 and not 1000/470, because real units measure less than
1 MOhm, and with the exact ratio such a unit might not reach 255 at the end
of its rotation. A game minds that more than a slightly shorter usable
rotation.

Everything that is not an Atari paddle needs the setting "C64": Commodore
paddles, a KoalaPad, and above all the 1351, whose position is encoded in
steps of 2 us.

## The 1351 mouse

The Commodore 1351 in its proportional mode uses the paddle measurement for
its position. It watches the discharge of the SID on the POT Y line and then
drives each paddle pin high at a time that depends on its position: the SID
reads about 64 plus 2 times the position. Bits 6 to 1 of the POT value hold
the position modulo 64, bit 0 is noise. A driver reads both values once per
frame and takes the difference modulo 128 (64 to 127 are negative steps).
The left button is the fire line, the right button the up line.

The core needs nothing special for a 1351. It works with the paddle setting
"C64" of its socket, because its timing is based on the 1 us steps of the
SID.

## The Amiga mouse as a 1351

An Amiga mouse cannot talk to a C64. It puts two square waves per axis, 90
degrees apart, on the four direction lines, and expects the computer to count
the edges. The setting "Amiga" (submenu "Mouse", per socket, GitHub issue
#190) lets `M2M/vhdl/amiga_mouse.vhd` count them and present the position as
a 1351 does. So every C64 program with a 1351 driver works with it, GEOS for
example. One instance per socket sits in `debouncer.vhd`, in the core clock
domain, and reads the raw pins. A filter of 1 ms would not work here: at 200
counts per inch a line keeps its level for only 0.25 ms at a hand speed of
1 m/s.

Pins and their meaning:

| DB9 pin | Amiga mouse | C64 line |
|---|---|---|
| 1 | V (vertical) | up |
| 2 | H (horizontal) | down |
| 3 | VQ (vertical, 90 degrees later) | left |
| 4 | HQ (horizontal, 90 degrees later) | right |
| 6 | left button | fire |
| 9 | right button | POT X |
| 5 | middle button | POT Y |

### Synchronizer and filter

Each line passes two flip-flops and then a filter: a new level counts once it
was stable for 2 us (`G_FILTER_NS`, 63 ticks). The outputs of a mouse are open
collector, and the buffers of the board have no Schmitt trigger, so slow edges
can chatter. The shortest real level lasts about 25 us (1000 counts per inch
at 2 m/s). All four lines have the same delay, so the order of the edges is
kept.

### Decoder

Every edge counts, four counts per period, like the counters of the Amiga's
Denise. The mouse moving to the right gives this sequence on the pair
(right, down), and each step is +1:

```
 (right, down)    11      10      00      01      11
 down (H)         ~~~~~\_______________/~~~~~~~~~~~~~~~~~~
 right (HQ)       ~~~~~~~~~~~~~\_______________/~~~~~~~~~~
 count                +1      +1      +1      +1
```

The reverse sequence counts -1. For Y the pair is (left, up) with the
sequence 11, 01, 00, 10: the mouse moving away from the user counts +1. A
change of both lines of a pair in the same tick counts nothing.

### Backlog and rate limiter

A 1351 driver takes a difference of 64 or more between two readings of a POT
value as a movement in the other direction. If every count went straight to
the POT value, a fast optical mouse would reach that at 8 cm/s. So the counts
of an axis go into a backlog (at most 127, `G_BACKLOG`; more counts are
dropped), and a free running clock enable every 400 us (`G_STEP_US`) moves
one count from the backlog into the position. The position then changes by at
most 50 counts in a PAL frame and 44 in an NTSC frame, which leaves a driver
that runs once per frame a margin of 12 counts: its call may come about 5 ms
late. Below 2500 counts per second the backlog stays almost empty and the
pointer follows within half a millisecond. After a fast movement it moves on
for at most 51 ms.

### POT values

Each axis has a 7-bit position that wraps around. The POT value is 64 plus
the position with bit 0 cleared, the even values from `$40` to `$BE`, the
range of a real 1351 (`pot_of`). So two counts of the mouse are one unit of
a 1351 driver, the scale of the MEGA65 core and of VICE. Bit 0 stays clear
because a driver halves the difference of two readings, drops the remainder
and still takes the new reading as its next reference. Every odd difference
would cost half a unit (or invent one, moving backwards).

### Right and middle button

They are switches to ground on the paddle pins 9 and 5. The board has no
pull-up there, so an open pin and a pressed button both read 255. Only a mouse
that holds the pins high while the buttons are released can report them: an
active output stage, a mouSTer in Amiga mode with `activepotlines=true`, or a
passive mouse behind an adapter with about 2 kOhm from pin 7 to pin 9 and to
pin 5. `amiga_mouse.vhd` reads the measured paddle values of its own socket
(`meas_x_i`, `meas_y_i`), with this rule per button:

* Below 128: something pulls the pin up, the button is released. Once seen
  for long enough, the flag `pullup_seen` is set.
* 192 or more: nothing pulls the pin up. With `pullup_seen` set this is a
  pressed button. Without it, the mouse has no pull-ups, and the button is
  never reported.
* 128 to 191 changes nothing.
* Every change needs its condition for 4 ms without a break
  (`G_CONFIRM_US`), so a single reading below 128 while a device is plugged
  in or out cannot arm a press. A value from 128 to 191 is such a break. The
  time is counted in steps of 400 us, so in practice it is 4.0 to 4.4 ms.
* A button that is pressed for 5 s (`G_STUCK_MS`) is released, and the flag
  is cleared. This covers a mouse with pull-ups that is unplugged while the
  setting stays "Amiga". The time is short because the right and the middle
  button are the up and down lines, which C64 port 1 shares with the
  keyboard: while they read pressed, the C64 sees held keys.

### The rest of the socket

In Amiga mode `debouncer.vhd` hides the direction lines from the C64, so the
quadrature never reaches the keyboard: up is the right button, down the middle
button, left and right are released. Fire is the left button, behind a 1 ms
debouncer (`debounce.vhd`). The C64 never pulls the lines of a socket in Amiga
mode.

While a socket is not in Amiga mode (`enable_i` of `amiga_mouse.vhd` is
`'0'`), nothing is counted, the backlog is empty, the position keeps its
value and the buttons are released. The synchronizer, the filter and the
decoder keep following the pins, so the switch to "Amiga" produces no count.

All times of `amiga_mouse.vhd` are computed from `G_CLK_FREQ`, the PAL
frequency of the core clock. In NTSC mode the clock is faster, and every time
is 3.7 % shorter.

## Right click with the MEGA key

Most Amiga mice have no right button that the board can read. The switch
"MEGA+left = right" (one per socket, off by default, shown in the menu only
while the socket is set to "Amiga") is the substitute: a press of the left
button that begins while the MEGA key is held is a right click. For the
whole press the C64 sees the up line pressed, as the right button of a 1351,
and the fire line released.

The key at the moment the button goes down decides, for the whole press.
`handle_rclick` keeps a flip-flop per socket, `rclick_q`. While the
debounced fire line is released, it follows "Amiga mode and switch on and
MEGA key held". While the line is pressed, it keeps its value. In the tick
in which the fire line goes low, `rclick_q` already holds the decision for
this press. The fire line and the up line are combinational functions of it,
so the fire line is never low in a single tick of a right click. A program
that polls the CIA in a tight loop would catch such a pulse.

The MEGA key comes from `m2m_keyb.vhd` (`mega_key_n_o`, `handle_mega_key`):
a register that takes the state of key 61 whenever the walk of the keys is at
that key. Unlike Caps Lock it has no filter of its own. The C64 still sees
the key as its Commodore key.

## Flip joystick ports and the settings per socket

"Flip joystick ports" exchanges the two sockets for the C64, in both
directions: the five lines that the C64 reads, the five lines that it pulls
low, and the two paddle values. Devices like the MultiJoy, which drive one
port and read the other, need both directions to move together.

The settings "Mouse" (with its switch "MEGA+left = right") and "Paddles"
belong to the socket, not to the C64 port. They describe the device that is
plugged in, so they travel with it when the ports are flipped:

* `debouncer.vhd` applies the mouse setting of each socket before the port
  switcher (`s1_*`, `s2_*`), and each `amiga_mouse` reads the pins and the
  paddle values of its own socket.
* `mouse_input.vhdl` applies the paddle setting per socket before
  `correct_and_flip_paddles` in `qnice_wrapper.vhd` exchanges the values.

The menu says "Port 1" and "Port 2", but it means the sockets (GitHub issue
#266).

The settings arrive in two clock domains, as three ports of `MEGA65_Core`
(index 0 is socket 1):

| Port of `MEGA65_Core` | Clock domain | `'1'` means | Goes to |
|---|---|---|---|
| `qnice_paddle_atari_o` | QNICE | Atari CX30 paddles | `mouse_input.vhdl` (via `qnice_wrapper.vhd`) |
| `main_mouse_amiga_o` | core | Amiga mouse | `debouncer.vhd`, `amiga_i` |
| `main_mouse_rclick_o` | core | "MEGA+left = right" is on | `debouncer.vhd`, `amiga_rclick_i` |

Only the bit of the item that is not the default is decoded. The Shell writes
the bits of a radio group one after the other, so for a moment neither bit
is set, and that moment then reads as the default. How the menu bits work in
general is explained in [The on-screen menu](menu.md).

## Where to find it in the code

| File | What is there |
|---|---|
| `CORE/vhdl/keyboard.vhd` | the matrix as AND logic (`cia1_pai_o`, `cia1_pbi_o`), extra cursor keys, `restore_n`, F9 to F14 and `freeze_n` (`shortcut_keys_proc`), the RUN autotyper (`autokey_state`), the joystick outputs and their power-up guard (`joy_out_guard_proc`) |
| `M2M/vhdl/m2m_keyb.vhd` | the keyboard driver: walk of the keys, QNICE key bits (`handle_qnice_keys`), Caps Lock filter (`handle_capslock`), MEGA key (`handle_mega_key`) |
| `M2M/vhdl/controllers/M65/mega65kbd_to_matrix.vhdl`, `matrix_to_keynum.vhdl` | serial link to the keyboard and the walk of the 80 keys (MEGA65 core) |
| `M2M/vhdl/debouncer.vhd` | both sockets in both directions: `handle_pull`, `handle_inputs` (synchronizer, mask, `held_n`), `handle_rclick`, `handle_outputs` (port switcher, on/off), `handle_paddles` |
| `M2M/vhdl/amiga_mouse.vhd` | Amiga mouse as a 1351: filter, decoder, rate limiter, POT format, buttons |
| `M2M/vhdl/controllers/M65/mouse_input.vhdl` | paddle measurement with the Atari mode (its Amiga part is switched off) |
| `M2M/vhdl/qnice_wrapper.vhd` | instance `i_mouse_paddles`, `correct_and_flip_paddles` |
| `M2M/vhdl/framework.vhd` | `i_joy_debouncer`, `i_m2m_keyb`, the paddle crossing `i_qnice2main_paddles` |
| `M2M/vhdl/top_mega65-r*.vhd` | the pins `fa_*`, `fb_*`, `paddle_i`, `paddle_drain_o`; R3 leaves the outputs open |
| `CORE/vhdl/mega65.vhd` | Caps Lock turbo, `main_sc_freeze`, `main_mouse_amiga_o`, `main_mouse_rclick_o`, `qnice_paddle_atari_o`, `qnice_flip_joyports_o` |
| `CORE/vhdl/main.vhd` | `keyboard_inst`, Restore into the NMI, `crt_is_freezer` |
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` | the ports of CIA 1, the light pen input, the paddle selection (`pot_x1` to `pot_y2`) |
| `CORE/CORE.xdc`, `CORE/signoff_gates.tcl` | the bus skew constraint of the paddle crossing and its check |

## How to test a change

All benches are in `CORE/vhdl/test/`, end with `RESULT: PASS` and run with
GHDL (`tb_joyflip` prefers nvc if it is installed). See
[Testing without hardware](testing.md) for the tools.

| Changed | Bench |
|---|---|
| joystick lines, `debouncer.vhd`, the joystick outputs of `keyboard.vhd` | `tb_joyports/run.sh` (`--quick --no-mutants` while you work, about a minute; `all` once at the end, about 8 minutes) |
| `amiga_mouse.vhd`, the Amiga parts of `debouncer.vhd`, `mega_key_n_o` | `tb_amiga_mouse/run.sh` with a part (`decoder`, `buttons`, `ports`, `keyb`, `wiring`) while you work; `all` takes more than half an hour |
| `mouse_input.vhdl`, the paddle path | `tb_paddles/run.sh` (about 10 minutes) |
| Caps Lock, `m2m_keyb.vhd` | `tb_capslock/run.sh` (seconds) |
| F9 to F14, `keyboard.vhd` around Shift and Freeze | `tb_shortcuts/run.sh` (about a minute) |
| port switcher and settings per socket, end to end | `tb_joyflip/run.sh` (issue #266: the real `mouse_input.vhdl`, `debouncer.vhd` and `keyboard.vhd` with mice, paddles and joysticks in both sockets, about a minute) |
| the menu items of this chapter | `M2M/rom/tests/menu_test.py`, see [The on-screen menu](menu.md) |

`tb_joyports` puts the real `keyboard.vhd` and `debouncer.vhd` between a
model of the port part of CIA 1 and models of the pins and of the devices
(SNES pad, MultiJoy, keypad, Protopad), and runs the keyboard scan of the
Kernal, translated from the ROM of the core.

On the hardware, `tests/input-devices/` has three BASIC programs (their
README explains them):

* `inputmon.prg` shows the paddle values and the five lines of both C64
  ports. Use it for joysticks, paddles, a 1351 and an Amiga mouse.
* `joyecho.prg` pulls the five lines of a port low, releases them and counts
  how often a line still reads low 4 us later. With nothing or an untouched
  joystick in the port it has to be 0.
* `joylow.prg` holds a line low for a multimeter (R4 to R6).

For devices that the C64 drives, use Joyride
(<https://github.com/T-Pau/Joyride>); it knows all of the devices above. It
does not run in NTSC mode.

## Known limits

* The matrix logic only knows direct crossings, so there are no ghost keys.
  On a real C64, three held keys on the corners of a rectangle make the
  fourth corner read as held, and a joystick in port 2 that pulls a column
  makes the keys of that column appear on port B. The core does neither.
* The rise time of a released line (about 2 us) is an estimate. The circuit
  of R4 and R5 is assumed to be the one of R6: their schematics are not
  public.
* Without the 1 ms filter a glitch on a line reaches the C64, as on a real
  C64. On R5 and R6 socket 2 is read through the same level shifter as lines
  of the Expansion Port, so a busy cartridge might couple glitches into an
  idle joystick.
* The MEGA key has no filter of its own. A broken frame of the keyboard link
  could turn a left click into a right click, if the click starts in that
  millisecond. The C64 sees such a frame as a Commodore key anyway.
* A right click with the MEGA key on C64 port 1 reaches the keyboard matrix:
  the up line together with the Commodore key. At the BASIC prompt it
  changes the text color.
* A REU transfer with `$DC00` as its fixed C64 address could read one cycle
  after a write, inside the mask of the guard time. No software is known that
  does this.
* USB adapters with a polled wheel (Micro Tom) take every discharge of the
  paddle pins as a request and answer it with a short code on the movement
  lines, so the pointer can twitch. The cure is a cable with wire 5 cut,
  which costs the middle button and the wheel.
* While the other socket is set to "Atari CX30", a 1351 sees a measuring
  cycle of 769 instead of 514 us. By the description of its controller that
  is harmless, but nobody has tried it.
