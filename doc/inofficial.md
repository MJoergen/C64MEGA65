# Work-in-Progress: List of inofficial builds

The purpose of this list is to track down regressions introduced in newer
builds that were not there in older builds. By finding the last known-to-work
build, we have a better chance to hunt down problems. The name of the build
can be checked in the "About & Help" menu of the core.

## Version 6

| Name          | Date     | Commit  | Comment
|---------------|----------|---------|--------------------------------------
| WIP-V6-A1     | 02/15/26 | b8d2971 | Support IDE64 (issue #176), disable RTC by default (issue #187)
| WIP-V6-A2     | 02/25/26 | 71023b4 | Connect BA and DMA pins on Cartridge Port
| WIP-V6-A3     | 04/10/26 | 83915fd | frREUd REU demo now works (issue #180) by implementing eriks5's REU register map fix
| WIP-V6-A4     | 04/13/26 | 3915f86 | Support Magic Desk 2 format (issue #203)
| WIP-V6-A5     | 04/13/26 | 54211ed | Support SnappyROM cartridge (issue #94)
| WIP-V6-A6     | 04/21/26 | 4975181 | Improve initial RAM contents (issue #125)
| WIP-V6-A7     | 04/22/26 | 4409a19 | SIMCRT: Support for Action Replay (issue #69)
| WIP-V6-A8     | 04/23/26 | adce33c | SIMCRT: Another fix for Action Replay (issue #69)
| WIP-V6-A9     | 04/25/26 | 05f2c25 | SIM REU: Allow parallel use with cartridges (issues #136 and #198)
| WIP-V6-A9X4   | 05/05/26 | 70e4de7 | SIMCRT: Fix FC3 freezer firing on software NMI (issue #207)
| WIP-V6-A10    | 05/01/26 | 6a33db8 | SIM REU: Use SDRAM on R6 and HyperRAM on R3 (issue #206)
| WIP-V6-A11    | 05/05/26 | 557e414 | SIM REU: Fix regression bugs (issue #198)
| WIP-V6-A12    | 05/05/26 | 1d8ec1c | Improved Expansion Port Timing and Idun support (issue #204)
| WIP-V6-A13    | 05/09/26 | 2c2e593 | SIM REU: Move backing store down 8 kB to guard top-of-HyperRAM bursts (issue #214)
| WIP-V6-A13X1  | 05/10/26 | aa7b7b2 | SIM REU: Only use DF00-DF1F internally, keeping DF20-DFFF on the cartridge port (issue #208)
| WIP-V6-A14    | 05/21/26 | 1af0705 | SIM CRT: Add support for separate FREEZE button (issue #217)
| WIP-V6-A15    | 05/24/26 | 5ed6a70 | Wire the IEC SRQ line to CIA1 /FLAG so SRQ-using IEC devices work, e.g. Meatloaf modem emulation (issue #219)
| WIP-V6-A16    | 06/06/26 | b2e2e45 | New naming convention for the C64MEGA65 config file (issue #182); auto-reset of the core and any connected HW cartridge on Expansion Port mode change and on SIM REU toggle (issues #225 and #226); fix T65 regression introduced by Alpha 14 (issue #221); HDMI scaling filters (#223)
| WIP-V6-A16X1  | 06/07/26 | fb08354 | Further improved Expansion Port timing: extend register envelope to data-direction and write-data to close the one-cycle skew left by Alpha 12 (issue #227)
| WIP-V6-A17    | 06/14/26 | c556cdc | DMA support for hardware cartridges (issues #199 and #205); fix two hardware cartridge regressions introduced by Alpha 12 (issues #220, #222 and #227); the file browser loads large directories up to 15x faster (issue #228); implemented first version of V6 OSM (issues #229 and #230)
| WIP-V6-A18    | 07/03/26 | 3d80b81 | Simulate 1581 drive and add support for D81 disk images (issue #91)
| WIP-V6-A18X1  | 07/18/26 | 95eae0f | Read-only support MEGA65's built-in floppy drive as 1581 (issue #90)
| WIP-V6-A18X2  | 07/18/26 | d94fa73 | Fixed a regression that prevented simulated D81 images to work
| WIP-V6-A19    | 08/04/26 | e96deb4 | Simulate RR-Net (issue #234). Switchable GEOS Real-Time-Clock (issues #133, #164 and #187). Audio level control (issue #85). Config file has now .cfg file-extension (issue #239).
| WIP-V6-A19X1  | 08/10/26 | 7161d96 | Simulated RR-Net hardening (issue #252).  Fix various vulnerabilities and improve robustness.
| WIP-V6-A19X2  | 08/19/26 | c515c68 | Simulated RR-Net hardening (issue #252).  Fix various vulnerabilities and improve robustness.
| WIP-V6-A20    | 08/01/26 | e9e8699 | Added drive 9; both drives can now be used either as simulated drives or one of them using the built-in floppy drive as 1581 (issues #93 and #237). Configurable drive activation (issue #88). Configurable un-mount on reset (issue #81).
| WIP-V6-A20X1  | 08/03/26 | 5673e57 | Fixed rare disk image corruption (commit c546c7c). Speed-up of disk image background saving (commit 5673e57). Refactored firmware & vhdl to save ROM space (commits d9f3307, 0145262, e29094e, f1d1600).
| WIP-V6-A20X2  | 08/05/26 | 57844f2 | Default is one drive 8; drive 9 is invisible. Merge mh_dev_drives branch (Alpha 20) into develop branch (Alpha 19).
| WIP-V6-A20X3  | 10/09/26 | 856e70f | Fixed silent sector loss when saving to a simulated 1581 under sustained write activity (issue #248)
| WIP-V6-A21X1  | 10/18/26 | b68949d | Write support for the built-in floppy drive as 1581, sector writes (issue #244)
| WIP-V6-A22    | 10/23/26 | d5494f7 | Added NTSC support (issue #181)
| WIP-V6-A22X1  | 11/05/26 | b21f164 | Turbo modes C128 and Smart at 2x, 3x or 4x; hardware cartridges keep running at 1 MHz (issue #87)
| WIP-V6-A22X2  | 11/10/26 | ecb4561 | Caps Lock toggles Smart 4x turbo (issue #261); cursor left/right jump to the first/last menu item (issue #258)
| WIP-V6-A22X3  | 11/14/26 | bcd4992 | Stereo Mix for stereo SIDs in the Volume submenu: Full Stereo, Wide Stereo, Narrow Stereo, Mono (issue #247); bank cache for simulated cartridges holds 32 instead of 8 banks: fixes the flickering of "Eye of the Beholder" and other bank-heavy `.crt` games (issue #255); Space on the `CRT:` line of the on-screen menu unloads a simulated cartridge (issue #153); a `.crt` after Super Snapshot V5 starts again; keyboard shortcuts F9 to F14 (issue #142); fixed: after a rejected disk image in the file browser the next save could go into the rejected file; message strings of the QNICE firmware moved from the firmware ROM into a string ROM, which frees about 8700 of the 28672 firmware ROM words
| WIP-V6-A23    | 11/03/26 | 2ce5e53 | Attempt to fix genuine Commodore REUs (1764/1750): faithful 50 % dot clock, BA recharge after VIC-II bus pauses and serving the 8726's extra access after BA drops (issue #259)
| WIP-V6-A24    | 11/04/26 | ade48e6 | Fix for the REU verify faults that remained in A23: the core also serves the read a MOS 8726 REC repeats after BA drops (issue #259)
| WIP-V6-A24X1  | 11/07/26 | cff5e95 | Fix for the REU verify faults: the core serves a MOS 8726 REC's held reads in all three BA-low cycles in which a real C64 still answers the bus, A24 served only the first (issue #259)
| WIP-V6-A24X2  | 11/10/26 | 32c4331 | Fix for REU swaps storing a wrong byte: the core serves the read that a MOS 8726 REC holds after a swap's write in all three BA-low cycles in which a real C64 still answers the bus, A24X1 served only the first (issue #259)
| WIP-V6-A24X3  | 12/07/26 | f185789 | Expansion Port quiet while the C64 is in reset, fix for the Kung Fu Flash 2 on R6 (issue #233); fix for REU swaps losing their last byte: the core serves the write that a MOS 8726 REC performs in the second BA-low cycle after a last read in the first; a DMA begins with BA, R/W, /IO1 and /IO2 handed over at their inactive levels (issue #259)
| WIP-V6-A24X4  | 12/08/26 | 834a0af | Expansion Port: /ROML, /ROMH, /IO1 and /IO2 are asserted one clock tick after the address, fix for the Idun cartridge (issue #259)
| WIP-V6-A25    | 11/14/26 | 6845596 | Internal 1581: the first access after inserting a disk works (it could fail with 74 DRIVE NOT READY); reading a track takes one revolution instead of ten, so a format takes about 1 min 45 s instead of 6 min 43 s; the drive LED blinks when a 1581 reports an error (issue #257)
| WIP-V6-A26    | 11/17/26 | 69d0f51 | Amiga mouse support incl. right click via MEGA + left button (issue #190); Atari CX30 paddle support (issue #193); fixed rare wrong paddle and 1351 values
| WIP-V6-A27    | 11/20/26 | c20a7f3 | HDMI Frame Sync `Raw`: HDMI at the C64's own frame rate (issues #184 and #148)
| WIP-V6-A28    | 11/24/26 | 4badd5c | File browser: no more error 2704 on folders whose directory exactly fills its clusters; a broken long file name no longer crashes it (MiSTer2MEGA65 issue #84); Internal 1581: no more 74 DRIVE NOT READY after UI, head steps at 6 ms like a real 1581, a weak first sync byte no longer hides a sector (issue #257)
| WIP-V6-A29    | 12/08/26 | 0aca848 | VIC-II fix by Videodr0me: in NTSC the sprite fetches are one cycle earlier, as on a real NTSC C64, which fixes the jumping status bar of River Raid; in PAL and NTSC the CPU now also stops for a sprite 0 that is switched on late (issue #260)
| WIP-V6-A30    | 12/11/26 | d738a0e | Bi-directional joystick ports on R4 to R6: the C64 pulls the lines of both ports low like a real C64, for SNES pad adapters ("Trap Them"), keypads and similar devices; the 1 ms filter of the joystick lines is gone on all boards (issue #98)
| WIP-V6-A31    | 12/14/26 | abfd636 | WIP-V6-A30 merged with WIP-V6-A24X4 (genuine REUs, issue #259; Kung Fu Flash 2, issue #233; Idun); fixes: simulated Action Replay, `LOAD` with its fastloader and the Restore key (issue #69); RAM under the CPU port gets the VIC-II's byte like a real C64 (issue #272); a held cursor up/down key moves much faster in the menu and accelerates in the file browser (issue #273)
| WIP-V6-A32    | 12/17/26 | 4d164e8 | Warnings before you switch on a setting that can break software: simulated REU (alone and together with a cartridge), RR-Net, JiffyDOS, second SID at DE00/DF00, HDMI Raw, IEC hardware port; each one can be switched off for good. A setting that resets the C64 waits until a drive has saved its disk image (issue #213)
| WIP-V6-A33    | 12/21/26 | 341fad9 | Seven new help pages behind "About & Help" (issue #251); new developer documentation and short comments in the sources (issue #245); warning windows: the text keeps away from the frame (issue #213); new test protocols for Version 6 in `tests/README.md` (issue #196); remember the disk images of drive 8 and 9 and the `.crt` and bring them back at the start (issue #32); fixes: loading a PRG or a CRT waits until a drive has saved its disk image, and a PRG load keeps the disk of a drive whose "Unmount on reset" is off (issue #275); a short press of the reset button while a drive is saving is ignored as a whole and no longer resets the memory side of the core (issue #277); very long file and folder names no longer damage the list of the file browser or restart the core
| WIP-V6-B1     | 12/22/26 | 7773d0a | Feature complete. Fix: "Audio improvements" delivers 48,000 samples per second instead of 24,000, so bright sounds have no mirror tones any more and get their treble back; a regression of V5.1 (issue #276)

## Version 5.2

| Name          | Date     | Commit  | Comment
|---------------|----------|---------|--------------------------------------
| WIP-V5.2-A1   | 07/09/24 | f4df717 | Fix HDMI jailbar issue #145, which was in reality a HyperRAM issue
| WIP-V5.2-A2   | 03/16/25 | 7f96970 | Fix PRG loader problems
| V5.2X1        | 04/26/25 | 9b50d8c | Disable RTC via tape port
| V5.2X2        | 04/27/25 | 4add6e2 | V5.2X1 plus new CIA version from MiSTer upstream: https://github.com/MiSTer-devel/C64_MiSTer/issues/162

## Version 5.1

| Name          | Date     | Commit  | Comment
|---------------|----------|---------|--------------------------------------
| WIP-V5.1-A1   | 10/20/23 | f1bf2f5 | First version that is able to generate an R3 and R4 bitstream using the refactored M2M framework
| WIP-V5.1-A2   | 10/21/23 | 5975fe7 | Dedicated test build for AmokPhaze101 for doing M2M regression tests to find refactoring-induced bugs
| WIP-V5.1-A3   | 11/02/23 | c099921 | Reconfigurable (and completely refactored) MMCM video clock, refactored reset, ASCAL reduced burst length that might fix some rare REU bugs
| WIP-V5.1-A4   | 11/29/23 | fdd6ec0 | HyperRAM stable on R3, R4, and R5, fixed .crt regression, improved HDMI's audio compatibility, fixed spinning floppy drive
| WIP-V5.1-A5   | 01/02/24 | b332107 | Bidirectional reset line for better hardware cartridge compatibility (R5 only), improved VIC-II compatibility, RTCF83
| WIP-V5.1-A6   | 01/05/24 | 9cdaa29 | Improved disk change detection for multi-disk demos and attempt to fix HDMI audio bug
| WIP-V5.1-A7   | 01/07/24 | 8c0a152 | Fixed HBlank issue and new attempt to fix HDMI audio bug
| WIP-V5.1-A8   | 01/09/24 | f0928ab | New attempt to fix HDMI audio bug
| WIP-V5.1-A9   | 01/14/24 | 94b7cd0 | New attempt to fix HDMI audio bug
| WIP-V5.1-RC1  | 01/26/24 | e168101 | Release Candidate 1
| WIP-V5.1-A10  | 01/29/24 | d3a028f | "Attack of the PETSCII Robots REU version" HyperRAM issue: Attempt to fix issue #127
| WIP-V5.1-A11  | 01/31/24 | ca70837 | "Attack of the PETSCII Robots REU version" HyperRAM issue: Confirmed fix of issue #127
| WIP-V5.1-A12  | 02/02/24 | fc997ec | "Attack of the PETSCII Robots REU version" HyperRAM issue: Failed and reverted additional attempt to fix issue #127
| WIP-V5.1-A13  | 02/03/24 | 53a06d7 | Fix macOS quirk / missing ".." in subfolders: Fixes issue #111
| WIP-V5.1-A14  | 02/04/24 | b272f0d | "Attack of the PETSCII Robots REU version" HyperRAM issue: Another attempt to fix issue #127
| WIP-V5.1-A15  | 02/17/24 | 3ade5ea | "Attack of the PETSCII Robots REU version" HyperRAM issue: Another attempt to fix issue #127
| WIP-V5.1-RC2  | 03/03/24 | 40c7b1a | Release Candidate 2
| WIP-V5.1-RC3  | 06/15/24 | 0e67535 | Release Candidate 3 for R6 boards only: Workaround attempt for HyperRAM lock-up
| WIP-V5.1-RC3A | 06/21/24 | ce927cb | Release Candidate 3A for R6 boards only: Attempt to fix the HyperRAM issue

## Version 5

| Name          | Date     | Commit  | Comment
|---------------|----------|---------|--------------------------------------
| WIP-V5-A1     | 11/30/22 | c124785 | First attempt to fix the analog VGA display challenge ("underwater" waving screen effect) discovered by Discord user Maurice#4307 and as described here: https://discord.com/channels/719326990221574164/794775503818588200/1045984002634428427
| WIP-V5-A2     | 12/02/22 | dba02bd | Same as WIP V5-A1 but built with Vivado 2022.2
| WIP-V5-A3     | 12/03/22 | f7b34fb | Rework interrupt dispatching. Fixed frequency-ratio bug in HDMI-Flicker-Free mode. Refactor audio clock. CIA: Disk parport: ignore inputs on pins configured as output. CIA: fix timer reset values (Arctic Shipwreck). VIC: change xscroll and turbo latch time.
| WIP-V5-A4     | 12/17/22 | f712c84 | Removed i_clk_hdmi_576p which generates 27.00 MHz for 576p @ 50 Hz and 5x27.00 MHz = 135.0 MHz for TMDS in the hope that this MMCM is the root cause of the "signal noise" that apparently disturbs the VGA signal. 5:4 and 4:3 HDMI modes, as well as the 60 Hz mode of 16:9 and DVI are not working any more with this experimental core. 50 Hz 720p HDMI does work.
| WIP-V5-A5     | 01/06/23 | caffa9c | First working version after the big refactoring to align the C64 core and the M2M framework
| WIP-V5-A6     | 01/07/23 | 6150985 | Identical with A5, but with a fixed regression introduced by the refactoring: In 5:4 and 4:3 modes, the file browser did not fit on the screen
| WIP-V5-A7     | 01/16/23 | cdfe960 | HDMI output works with more monitors, frame grabbers, switches, etc. than before: Asserting the +5V power signal according to 4.2.7 of the HDMI specification version 1.4b
| WIP-V5-A8     | 02/26/23 | aa1840d | Upgraded to new M2M framework containing the refactored menu system: More clearly arranged menu using submenus including preparing the menu for the new Expansion Port features. Needs a new c64mega65 menu file.
| WIP-V5-A9     | 03/11/23 | 65d8fc8 | Add work-around for errata in some HyperRAM devices: This improves the REU experience on newer batches of the MEGA65.
| WIP-V5-A10    | 03/13/23 | 9c336c2 | First version that supports hardware cartridges in the MEGA65's expansion port
| WIP-V5-A11    | 03/19/23 | f91c9c7 | Debug version: HyperRAM latency information is shown at the top of the screen: Number of fast accesses divided by number slow accesses in the last few seconds. The higher the numbers the better. The core is based on WIP-V5-A9 (commit 65d8fc8), i.e. it does not have the features of WIP-V5-A10.
| WIP-V5-A12    | 03/23/23 | dcb2196 | Dual SID support (aka Stero SID)
| WIP-V5-A13    | 03/26/23 | d0f9fa2 | Support for Ultimax cartridges
| WIP-V5-A14    | 04/07/23 | 7711653 | Support for the EasyFlash 1CR: Play games and also flash the cartridge using your MEGA65
| WIP-V5-A15    | 04/22/23 | 07f2b90 | Support for CRT file loading (simulated cartridges) and direct PRG file loading; fully dynamic HDMI flicker-free mode
| WIP-V5-A16    | 04/24/23 | 7162767 | Support for the hardware IEC port of the MEGA65: Connect disk drives, printers, SD2IEC, etc.
| WIP-V5-A17    | 04/24/23 | b0d47b2 | Add support for EasyFlash's 256 bytes of RAM or in general support for cartridge RAM that is located at \$DExx and \$DFxx (256 bytes each)
| WIP-V5-A18    | 04/29/23 | 4f91c48 | More stability for hardware cartridges: Delayed PHI2 signal by 63ns. PowerCartridge now works and EasyFlash 3 can be flashed (but does not run any games, yet). Simulated cartridges: Support for modern Ocean type 1B cartridges such as SoulForce (fixes https://github.com/MJoergen/C64MEGA65/issues/20)
| WIP-V5-A19    | 05/02/23 | bc3218b | Ability to switch Kernal versions: Standard, C64 Games System, Japanese Revision and JiffyDOS
| WIP-V5-A20    | 05/07/23 | dbc7143 | Fixed bug in FAT32 library that lead to an Settings file: Seek failed." error under certain circumstances. Plus other smaller bugs und features.
| WIP-V5-A21    | 05/08/23 | 18f8a0b | Eye of the Beholder is glitchfree now in CRT simulation: Heavily improved caching mechanisms for `*.crt` files
| WIP-V5-A22    | 05/10/23 | ce5c8c2 | Support for composite sync (CSYNC) via the MEGA65's VGA port
| WIP-V5-A23    | 05/10/23 | e1c696d | Dedicated test build for AmokPhaze101's 2-day intensive `*.crt` testing session that contains all the latest refactorings and bugfixes
| WIP-V5-B1     | 06/02/23 | 584972c | Feature complete and to our knowledge bug-free with the exception of the issues that are tagged with "V6 or later" on GitHub
| WIP-V5-B2     | 06/04/23 | 6b299b4 | Visualize long reset by turning the MEGA65's drive led blue
| WIP-V5-B3     | 06/06/23 | 197d9de | Add supoprt for OSM fractional scaling
| WIP-V5-B4     | 06/10/23 | ff71e71 | Release candidate for Version 5
