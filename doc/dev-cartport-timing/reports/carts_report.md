# Other cartridges that time themselves from PHI2: firmware timing against our port (2026-12-06)

Read from the public firmware and hardware sources named below; the margin arithmetic is in `../carts/margins.py`.

## Verdict

Bus timing does not explain the Kung Fu Flash 2 failure: its margins on our port are positive everywhere except for Ultimax VIC fetches, which are marginal for every microcontroller cartridge. Its reset handling differs from version 1 and is the remaining suspect; the mechanism derived below applies to R3/R4 boards, while issue #233 reports the opposite (R3 boots, R6 loops in reset), so this is not settled.

## Kung Fu Flash 2 (codeberg.org/KimJorgensen/KungFuFlash2 @ 9c84d99)

- STM32H7B0 at 280 MHz (3.571 ns per count). Address and control lines go straight to the MCU, D0..D7 through 100 Ohm, DOTCLK not connected. /RESET pulled low by a transistor from power-up; new against KFF1: /RESET is read back (PB9).
- Anchor: a timer reset on every PHI2 FALLING edge (c64_interface.c:127-142). Fixed counts after the fall (c64_interface.h:140-156, 286-322): address + selects read in one GPIO sample at 164 counts = 586 ns (PAL) / 154 = 550 ns (NTSC); read data released at 249 counts = 889 ns (PAL) / 236 = 843 ns (NTSC); VIC-half release (CRT handler only) 356 ns (PAL) / 340 ns (NTSC) after the next fall. User offset of +-30 counts (KFF2.cfg).
- Software latency between a constant and the pin is not in the source: instruction path 7..19 cycles (25..68 ns); calibrated against real C64s (it samples the PLA selects together with the address) about 21..35 cycles (75..125 ns).
- Start-up clock check: 100 consecutive periods with 270 <= CCR1 <= 284 (<= 285 since v2.05); failure = LED blinks rapidly, C64 stays in reset. Our PAL flicker-free PHI2 is 284.90 counts: 0.1 count of headroom on firmware <= 2.04 (KFF1 has the same headroom and works).
- Reset: after releasing /RESET it waits until the line reads high; from then on any falling edge of /RESET restarts the MCU. The launcher runs in Ultimax mode and starts only through a real C64 reset (IRQ/NMI vectors point to `dec $d020 / jmp *`).
- Margins on our port: address read after our address change: +40..83 ns PAL, +25..68 ns NTSC at the lower-bound latency (nominal +15 / 0), about +90..140 ns calibrated: fine. CPU read release against our sample: 17..81 ns before it at the lower bound, at or after it calibrated: fine. VIC-half release against our sample at 480..494 ns: gap 41..98 ns (lower bound), up to about 48 ns (calibrated): marginal, relies on the released bus; not used by the launcher.

## Kung Fu Flash 1 (codeberg.org/KimJorgensen/KungFuFlash @ c531db3)

STM32F405 at 168 MHz, same timer-reset-on-fall scheme: PAL 102/153 counts (607/911 ns), NTSC 98/147 (583/875 ns). No /RESET input, CRTs in internal flash.

## Others

- Sidekick64 (frntc/Sidekick64 @ 810ef37): Raspberry Pi, interrupt on the PHI2 RISE; address read +29 ns, selects +143 ns, read data driven until +339 ns, write latch +336 ns (plus interrupt latency, not in the source). VIC kernels: interrupt on the fall, release at +318 ns: about 394..430 ns against our sample at 480..494: marginal, relies on the released bus.
- 1541 Ultimate (GideonZ/1541ultimate @ 9494b3e, slot_timing.vhd, slot_slave.vhd): counters from both PHI2 edges; address sampled 100 ns after each edge; IO and write data sampled about 340..380 ns after the rise, only while PHI2 is still high: slack against our early fall 64..104 ns (PAL), 48..88 ns (NTSC), against about 130..170 ns on a real C64; read data held until a few clocks after the next edge: fine.
- EasyFlash 3 (gitlab easyflash/easyflash3-core @ 4f72116): CPLD at about 25 MHz; register writes latched about 280..360 ns after the PHI2 rise, at least 68 ns before our fall; flash reads follow /ROML, /ROMH: fine.
- Idun: firmware not public. The C128 core (eilers/c128Mega65 @ b22158b, main.vhd:1046-1060, its issue #32) says it latches the address on the falling edge of /ROML or /ROMH, and therefore lets a select reach the pin only one clock after its address.
- The C128 core uses a 50 % duty PHI2 that runs through reset ("a Kung Fu Flash 2 holds RESET until it sees PHI2") and samples CPU-half read data one clock after the fall.

## Port changes ranked by what they would do for these cartridges

1. KFF2 needs reset handling, not timing.
2. Selects one tick after the address (helps carts that latch the address on a select edge).
3. PHI2 rising one tick earlier (gives rise-anchored carts 32 ns; neutral for KFF).
4. VIC-half sample earlier (tick 12 or 13 instead of 15): helps every microcontroller cartridge that serves Ultimax VIC fetches; risk for ROMs slower than about 300 ns.
Do not move the CPU-half sample later.

## Not verified

KFF2's actual latency; the tester's board revision and firmware; the current through the R3/R4 /RESET driver while KFF2 pulls against it.
