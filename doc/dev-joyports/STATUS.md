# Bi-directional joystick ports (issue #98): status and running memory

The C64 pulls the lines of its control ports low on R4, R5 and R6, and the 1 ms filter of the joystick lines is gone on all boards. `SPEC.md` is the design, `RESEARCH-board.md` and `RESEARCH-devices.md` are the facts behind it. This file records the state of the work, the decisions, the verification and what is open.

## 0. State

Last update: 2026-12-11 16:20 CET.

* Target: WIP-V6-A30 on `develop` (base `8398d05`, WIP-V6-A29). Nothing is pushed yet.
* Done: research, specification.
* Running: nothing yet. Next: the implementing agent on a worker clone, then the independent review, then the documentation and the version, then commit and push.

| Step | State |
|---|---|
| 1. Research (issue #98 with all links, board circuit, MEGA65 core, devices, Joyride) | done |
| 2. Specification | done |
| 3. Implementation: `keyboard.vhd`, `debouncer.vhd`, `framework.vhd`, bench `CORE/vhdl/test/tb_joyports/`, adapted benches `tb_amiga_mouse` and `doc/dev-input/issue266` | open |
| 4. Independent review on its own clone (specification and commits only), findings back to the implementing agent | open |
| 5. `CORE_VERSION` WIP-V6-A30, `VERSIONS.md`, `doc/inofficial.md`, `tests/README.md`, `AGENTS.md`, `doc/dev-input/SPEC.md` | open |
| 6. Suites of the scope on the integrated tree, commit, push `develop` | open |
| 7. Draft of the comment for issue #98 as a file in `~/Downloads` of this machine | open |
| 8. Documentation issue for the user's manual (`Kugelblitz360/C64MEGA65DOCS`) | only on the owner's word, last |

Working rules of this task: implementation and review by Opus subagents at effort xhigh; at most 6 simulation jobs on this machine, runs of more than a minute under `taskpolicy -b`; a second controller session ("Implement bi-directional joystick port (GitHub #98) Controller 2") stands by and takes over on a message that starts with HANDOVER, continuing from this file.

## 1. Decisions

| # | Decision | Why |
|---|---|---|
| D1 | The outputs are always on; there is no menu item. | Decided by the owner on 2026-12-11: a real C64 needs no setting either. The MEGA65 core drives the same pins without a switch since its release 0.96. A switch can follow if the hardware tests ask for one; a menu line costs two of the 49 words that the deepest stack chain has left. |
| D2 | A line is pulled low exactly while its bit of CIA 1 is an output with a 0. The keyboard matrix is not echoed to the pins of port 1. | The rule of the MEGA65 core and of VICE; no device needs the echo of the matrix. |
| D3 | The 1 ms filter of the lines goes on all boards for a socket in C64 mode, R3 included. | Decided by the owner on 2026-12-11 for consistency. Every protocol reads within microseconds, a real C64 has no filter, and the Amiga core for the MEGA65 runs with plain synchronizers on R3 and R6 in the field. One input path on all boards. |
| D4 | A socket in Amiga mode is untouched: never pulled low, and its left button keeps the 1 ms filter. | The mouse drives its lines; the behavior of WIP-V6-A26 is confirmed on hardware and stays provably identical. |
| D5 | The core never reads its own pull-down back from the pin: a line is masked while the board pulls it and for 96 clock cycles after the release, and shows the value from before during that time. | Read back through any delay, the own pull-down looks like a pressed joystick. 96 clock cycles are invisible at 1 MHz (the earliest read is 125 cycles after the change) and cover the rise time of socket 2; in turbo mode they prevent phantom presses. |
| D6 | The port switcher exchanges outputs and inputs together; a port that the Shell switched off and a framework in reset release the lines. | Devices with fixed roles of the two ports (MultiJoy, Ninja SNES Pad) need the pair; the MEGA65 core switches the inputs only, which is a defect there. While the menu is open the socket is passive in both directions. |
| D7 | The outputs of the core are held released until the CIA has shown all ten bits high once, and during every reset. | The output registers of the CIA are 0 after configuration and keep their value for up to two C64 cycles into a reset. |
| D8 | The logic is the same on all boards; the board file of R3 leaves the outputs open. | No board generic, one configuration to verify. |
| D9 | No program of our own for the hardware test: Joyride for the devices, and one BASIC line that holds a line low for a multimeter. | Joyride knows every device; `petcat` and a C64 emulator are not on this machine. |

## 2. Numbers

To be filled by the implementation: flip-flop counts of `debouncer.vhd` and `keyboard.vhd` before and after, run times of the bench.

## 3. Verification record

To be filled: the bench, the adapted benches, the reviews, the suites on the integrated tree.

## 4. Open points

* The schematics of R4 and R5 are not public; their output circuit is taken to be the one of R6 (`RESEARCH-board.md` section 6).
* A device that drives a line high with a push-pull output works against the board's driver while a program holds that line low (`RESEARCH-board.md` section 7). The MEGA65 core has the same exposure.
* Nobody on the team has measured a line on the hardware yet; section 9 of `SPEC.md` lists what the hardware has to show.
