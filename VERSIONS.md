Version 6 - MONTH DAY, 2026
===========================

## New Features

* The built-in floppy drive can be used as an 1581 (reading and writing).
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/90 and
   GitHub issue https://github.com/MJoergen/C64MEGA65/issues/244)

* Virtual drive 8 can now mount `*.d81` disk images on a simulated Commodore
  1581 drive, in addition to the existing `*.d64` images. Just go to the disk
  mount menu and browse for either a D64 or a D81. D81 images must be exactly
  819,200 bytes. JiffyDOS support is now per drive: `jd-c1541.bin` and
  `jd-c1581.bin` are both optional (you need at least one), so you can run
  JiffyDOS on the simulated 1541, the simulated 1581, or both, depending on
  which drive ROMs you install.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/91)

* Added drive 9. Both drives 8 and 9 can be configured as simulated drives
  and optionally one of them can also be the build-in floppy as 1581. You can
  configure whether the drives are always on or (like in past) only active
  when a disk image is mounted. The unmount-on-reset behavior can be
  configured and one or both drives can also be switched off completely to
  make room for physical IEC devices.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/81 and
   https://github.com/MJoergen/C64MEGA65/issues/93 and
   https://github.com/MJoergen/C64MEGA65/issues/237)

* NTSC: Choose PAL (default) or NTSC in the "Model" submenu. In NTSC mode
  the core is an NTSC C64 (VIC-II 6567R8, NTSC clock) and resets automatically
  when you switch. HDMI gets its own 59.94 Hz modes (720p, 4:3 480p, 5:4 480p)
  including flicker-free. The analog output ("VGA") runs at the true
  NTSC frame rate of 59.83 Hz.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/181)

* HDMI at the C64's own frame rate: The new `HDMI Frame Sync` choice in the
  HDMI submenu offers `Off`, `Flicker-free` (default) and `Raw 50.1 Hz` (PAL)
  or `Raw 59.8 Hz` (NTSC). `Raw` keeps the C64 at its original speed and runs
  HDMI at the C64's frame rate: smooth on displays that accept this rate.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/184 and
   https://github.com/MJoergen/C64MEGA65/issues/148)

* Turbo modes: "C128" (fast while a program sets `$D030`) and "Smart" (fast
  except during disk access) at 2x, 3x or 4x. Caps Lock toggles Smart 4x.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/87 and
   https://github.com/MJoergen/C64MEGA65/issues/261)

* Full DMA support for hardware cartridges such as hardware REUs (for example
  REU Grande), Sidekick64, TeensyROM and more.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/199)

* Simulated RR-Net: The MEGA65's Ethernet port can now be used from the C64,
  so network software such as the Contiki BBS server runs on the core. Three
  choices: Mk2 is the plain RR-Net, Mk3 includes the ROM and its CodeNet
  server and you can also use your own custom ROM in `/c64/rn-mk3.bin`.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/234)

* Improved HDMI filter options: No Filter, Sharp Bilinear, Bicubic, Smooth,
  Lanczos, Scanlines (default setting and fka "CRT emulation"), CRT (S-Video)
  and CRT (Composite).
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/223)

* Keyboard shortcuts: `F9` to `F14` trigger actions while the on-screen menu
  is closed. Assign them in the new `Keyboard Shortcuts` submenu of
  `Advanced Settings`: Freeze, mount a disk image on drive 8 or 9, mount the
  next disk image of the same folder on drive 8 or 9 (handy for multi-disk
  games), load a PRG, load a CRT, flip the joystick ports, volume down and
  volume up. The file browser opens right away and after you select a file
  you are back in the running program.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/142)

* Amiga mouse: An Amiga mouse can be used as a C64 mouse; the C64 sees a
  Commodore 1351. Select `Amiga` per port in the new `Mouse` submenu of
  `Advanced Settings`. An optional switch turns MEGA + left button into a
  right click.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/190)

* Support for Atari CX30 paddles: On a C64 only about a third of their
  rotation does something, the rest is a dead zone. Select `Atari CX30` per
  port in the new `Paddles` submenu of `Advanced Settings` and the usable
  part of the rotation doubles.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/193)

* For simulated freezer cartridges (`*.crt`), the freezer button is now a
  keyboard shortcut, by default `F9` (before V6, it was the `Restore` key).
  The key only freezes with freezer cartridges (Action Replay, Final
  Cartridge III, Super Snapshot V5) and does nothing otherwise.

* The simulated REU can now be used in parallel to hardware cartridges and in
  parallel to simulated cartridges (`*.crt`). Example uses for this feature
  include Snappy ROM's built-in Turbo Macro Pro assembler, a better user
  experience for C64 OS while using an IDE64 hardware cartridge and for games
  like A Pig's Quest and Metal Warrior Ultra.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/136 and
   https://github.com/MJoergen/C64MEGA65/issues/198)

* You can adjust the audio volume via the OSM. Implemented as a perceptual,
  loudness-linear attenuation: 50% means half as loud as 100%. The "Stereo"
  setting in the same submenu blends the two channels of a stereo SID, which
  is easier on headphones: Full Stereo (default), Wide Stereo, Narrow Stereo
  or Mono.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/85 and
   https://github.com/MJoergen/C64MEGA65/issues/247)

* The C64MEGA65 config file now carries the core version and a `.cfg`
  filename extension (for example `c64mega65-V6.cfg` instead of just
  `c64mega65`). This lets you keep the config files of different core
  versions side by side in the same `/c64` folder on your SD card, which is
  handy when you run, say, the latest release in one MEGA65 core slot and an
  alpha core in another slot.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/182 and
   https://github.com/MJoergen/C64MEGA65/issues/239)

* The core (and any connected hardware cartridge) is now auto-reset when
  you change the Expansion Port mode in the on-screen menu (between
  "Use hardware slot" and "Simulate cartridge") or toggle "Simulate 1750
  REU 512KB". This avoids mistakes and therefore improves the usability.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/225 and
   https://github.com/MJoergen/C64MEGA65/issues/226)

* Warnings: Before you switch on the simulated REU, RR-Net, JiffyDOS or another
  setting that can break software, the core explains the side effects and asks
  you to confirm. You can switch off each warning for good.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/213)

* New help pages: "About & Help" starts with a Quickstart, followed by one page
  each about keys, disk drives, cartridges, picture, sound and speed, and about
  what to do if something does not work.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/251)

* Unload a simulated cartridge (`*.crt`): press `Space` on the `CRT:` line of
  the on-screen menu. This is like pulling the cartridge out of the C64: the
  C64 restarts without it and the menu shows `CRT:<Load>` again.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/153)

* Remember: The core can bring back the disk images of drive 8 and drive 9
  and the simulated cartridge (`*.crt`) when it starts. Switch it on for each
  of them in the new `Remember` section of `Advanced Settings`.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/32)

* The file browser loads large directories up to 15x faster.
  (https://github.com/MJoergen/C64MEGA65/issues/228)

* On-screen menu: Cursor left jumps to the first item and cursor right to the
  last item of the current menu or submenu.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/258)

* On-screen menu and file browser: holding cursor up or cursor down moves much
  faster than before. In the file browser the speed increases the longer you
  hold the key, so that long folders are quick to scroll through.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/273)

## Improved Compatibility of the Core

* Generally improved hardware cartridge compatibility, thanks to four
  fixes/improvements that benefit cartridges beyond the ones we explicitly
  tested: the BA signal is now routed to the Expansion port, DMA support
  (including a correct R/W signal), more faithful timing on the Expansion Port
  (signals at the cart connector now reproduce real-C64 setup and hold
  relationships), and proper Ultimax-mode memory mapping (previously the C64
  core saw floating data in some memory ranges instead of cartridge-provided
  RAM/ROM).

* The hardware cartridge port now provides a 50 % dot clock like a real C64,
  and during VIC-II bus pauses the core handles the BA line and the REU's
  accesses in the first cycles of a pause (its final write, and the reads it
  keeps making while a real C64 still answers the bus) the way a real C64
  does. Before, REU transfers could lose bytes, REU swaps could store a wrong
  byte and REU verify commands reported errors whenever the VIC-II
  interrupted them. This improvement
  should improve the compatibility beyond REUs to active and DMA-heavy
  hardware cartridges.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/259)

* Increased simulated REU accuracy and therefore compatibility: fREUd demo by
  Hoaxers and TreuLove by Booze Design both now work flawlessly.
  (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/150 and
  https://github.com/MJoergen/C64MEGA65/issues/180)

* The simulated REU now only claims the primary REU register window at
  `$DF00-$DF1F` when used together with a hardware cartridge. The remaining
  IO2 range `$DF20-$DFFF` stays available on the Expansion Port, improving
  coexistence with cartridges such as Daniel Mantione's Final Cartridge III
  101% and EasyFlash titles that use cartridge RAM for saves or high scores.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/208)

* The SRQ line of the IEC bus is now connected to CIA 1's /FLAG pin, just as
  on a real C64. This makes IEC devices that use SRQ to interrupt the C64
  work, such as the modem emulation of the Meatloaf device.

* The freeze function has been moved away from the Restore key to the F9
  key (configurable, see keyboard shortcuts). The Restore key now only issues
  an NMI like on a C64. This enhances compatibility with all known simulated
  Freezers (`*.crt`).
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/217)

* Implemented proper RAM cold-start pattern, which raises compatibility with
  some original software quite a bit. This also fixes Q-Bert.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/125)

* River Raid finally flies smoothly in NTSC: the status bar at the bottom of
  the screen used to jump up and down every second or so. Videodr0me fixed it:
  the  VIC-II stopped the CPU for its sprite fetches one cycle later than a
  real NTSC C64 does. NTSC sprite timing is now cycle-exact.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/260 and
  https://github.com/MiSTer-devel/C64_MiSTer/issues/69)

* The RAM under the CPU port now behaves like on a real C64. A write to `$00`
  or `$01` sets the port of the CPU, and the two RAM cells at these addresses
  are written, too, but not with the program's value: the CPU keeps it off the
  data bus, so the RAM takes the byte that the VIC-II read a moment before.
  The CPU cannot read these two cells, but the VIC-II and an REU can, and some
  programs use this to tell a real C64 from an emulator. Fix by enver-haase.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/272)

* Hardware support for these cartridges:

  - 1541 Ultimate II+ and Ultimate II+L
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/139)

  - 64NIC+
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/115)

  - BackBit Cartridge

  - Chat64 Cartridge
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/177)

  - FM-YAM

  - IDE64
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/176)

  - Idun
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/204)

  - Kung Fu Flash 2 (KFF2)
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/233) 

  - Magic Formel
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/211)

  - Meatloaf
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/219)

  - RR-Net MK3
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/115)

  - Super Expander 64
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/130)

  - Super Smash
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/131)

  - TeensyROM and TeensyROM+
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/143)    

  - Various REUs such as: REU 1750, REU 1764, REU Grande, RAD Expansion Unit
    (GitHub issues https://github.com/MJoergen/C64MEGA65/issues/205 and
     https://github.com/MJoergen/C64MEGA65/issues/259)

* Simulated cartridges (`*.crt`) are now supporting:

  - Super Snapshot and Snappy ROM freezer cartridges
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/94)

  - ActionReplay freezer cartridge
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/69)

  - Final Cartridge III and Daniel Mantione's Final Cartridge III 101%
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/207)

  - Magic Desk 2 format that is for example being used by SNK-Vs-Capcom Stronger
    Edition (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/203)

  - Improved Ocean Type 1 compatibility, so that for example Wonderboy works
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/138)

* The PRG loader was not able to properly load the 4k intro "Boo" by "Reflex".
  Root cause: This very intro needs the 1541 drive to be on, as it runs code
  on the 1541 CPU. The standard setting of this core is, that the 1541 is only
  on when a disk image is mounted, so it was off when you used the PRG loader.
  Our new feature that allows you to configure drive #8 as "always on"
  resolves the issue with "Boo".
  (Github issue https://github.com/MJoergen/C64MEGA65/issues/88)

* The lines of the joystick ports reach the C64 unfiltered now, as on a real
  C64: the 1 ms filter, and with it 1 ms of input lag, is gone.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/98)

## Improvements for 2024+ MEGA65s (R6/R6A) only:

* We moved the HDMI image scaler (aka ASCAL) to the SDRAM. This frees up
  HyperRAM bandwidth for simulated cartridges (`.crt`) and the simulated REU.
  While everything runs and continues to run very fine on older machines,
  the newer machines benefit from slightly improved compatibility and an even
  lower amount of glitches.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/206)

* The Kung Fu Flash 2 (KFF2) works seamlessly on these machines, just as you
  would expect it: No workarounds are needed. Learn more about the KFF2 and
  about what applies to older machines at https://c64.mega65.org
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/233)

* Bi-directional joystick ports: The C64 can now pull the lines of both
  joystick ports low, as a real C64 does. That is what devices need that are
  driven by the C64 through the port: SNES pads on a "Trap Them" adapter, the
  Atari CX21 keypad, the Protopad and others.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/98)

## Bugfixes

* The file browser stopped the core with "SD Card: Unknown error while trying
  to browse. Error code: 2704" on some folders, although the SD card was fine:
  folders whose directory exactly fills its space on the SD card. On cards
  with larger clusters such folders could show garbage entries instead. A
  broken long file name on the SD card could crash the file browser.
  (GitHub issue https://github.com/sy2002/MiSTer2MEGA65/issues/84)

* Paddles and the 1351 mouse: a program could read a paddle value or a mouse
  position in the very moment it changed and get a number that was never
  measured (a rare one-frame jump of a bat or a pointer). The values now
  change consistently.

* Simulated cartridges (`*.crt`) that work with many banks at once showed
  flickering lines where the game splits the screen, for example the
  EasyFlash version of "Eye of the Beholder" below its 3D view while the
  party moves.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/255)

* After a Super Snapshot V5 simulated cartridge (`*.crt`), the next `.crt`
  did not start until the MEGA65 was switched off, because Super Snapshot's
  RAM stayed mapped where the next cartridge's ROM belongs.

* Fixed a silent loss of saved data: when you replaced a mounted disk image
  via the file browser, picked a file that the core rejects (for example a
  D64 with a wrong size) and then left the file browser with `Run/Stop`, the
  drive kept the old disk image, but the next save was written into the
  rejected file. The on-screen menu also showed the name of the rejected
  file instead of the mounted disk image.

* Fixed a silent disk image corruption that could occur when the file browser
  was opened or an image was mounted while a drive was still saving its cache
  to the SD card ("yellow drive led"): the affected drive lost the bytes it
  had buffered at that moment.

* Fixed a loss of saved data: when you loaded a `*.prg` while a drive was
  still saving ("yellow drive led"), the unsaved data was lost, and a `*.crt`
  that was loaded in this situation did not start. Now a "Please wait" window
  is shown until everything is saved. Loading a `*.prg` also no longer
  unmounts a drive whose `Unmount on reset` is switched off.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/275)

* A short press of the reset button while a drive was still saving ("yellow
  drive led") did not reset the C64, which is intended, but it reset the
  memory side of the core under the running C64 (HDMI scaler, simulated
  cartridge, disk image buffers). Now such a press does nothing at all. The
  long press still resets everything.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/277)

* Very long file and folder names could crash or restart the core: mounting
  or loading a file whose name is longer than about 90 characters could damage
  the list that the file browser keeps of a large folder, and opening a folder
  whose name is longer than about 240 characters restarted the core.

* Regression fixed: Version 5.1 made the MEGA65's Real-Time-Clock (RTC)
  available for GEOS and other RTC consumers. The RTC communicates with the
  C64 via the cassette sense signal. By switching this RTC feature on by
  default, we introduced multiple regresions. From V6 on, the RTC is off by
  default and there is a configuration setting with which users can switch
  it on. Here are the currently known regressions/incompatibilities that
  the RTC generates:
  - The game "Game "Jupiter Fracture" crashed after the splash screen
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/187).
  - There was a visual regression in the 1989 demo "Double Density"
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/164).
  - The demo "Old Men in Used Cars" by "Fossil" stopped working
    (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/135).
  - The C64 Emulator Test Suite V2.15 failed on TRAP16 test and hung on
    TRAP17 (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/133).

* Regression fixed: Since Version 5.1, "Audio improvements" (on by default)
  delivered only 24,000 instead of 48,000 samples per second. Bright sounds
  got false tones ("mirror tones") and lost treble, on HDMI and on the audio
  jack.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/276)

## For Developers

* There is a new [developer documentation](doc/developers.md). It explains
  topic by topic how the core works and why it is built like this: cartridges
  and DMA, video and HDMI, the drives, the menu and more.
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/245)

Version 5.2 - April 28, 2025
============================

This is a maintenance release primarily aimed at stabilizing HDMI output by
fixing the "Jail Bars"/"Bar Code" issue, which mostly occurred on R6 boards
and occasionally on R3 boards. Additionally, it includes several bug fixes
and adds support for a few more simulated cartridge types.

## New Features: All MEGA65

* Simulated cartridges (`*.crt`) are now also supporting COMAL 80,
  Simons BASIC, Waterloo Structured BASIC, Mikro Assembler and
  BMP-Data Turbo 2000.

* The link to the official documentation website https://c64.mega65.org/
  is now shown in the "About & Help" section.

## Bugfixes

* Fixed the "Jail Bars" HDMI problem aka vertical bars over HDMI. The root
  cause was a problem with our HyperRAM controller.
  (Fixed GitHub issues https://github.com/MJoergen/C64MEGA65/issues/145 and
   https://github.com/MJoergen/C64MEGA65/issues/166)

* Quite a few `.prg` files were not loading correctly.
  (Fixed GitHub issues https://github.com/MJoergen/C64MEGA65/issues/144 and
   https://github.com/MJoergen/C64MEGA65/issues/174)

* The RESTORE key did not work as expected in simulated cartridge mode.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/175)

Version 5.1 - June 28, 2024
===========================

The main purpose of this release is to support the new 2024 version of the
MEGA65 (aka "R6") which sports enhanced hardware and better compatibility for
Commodore 64 cartridges. Moreover, this release also delivers improvements
for all MEGA65 models such as improved sound-over-HDMI compatibility,
bugfixes such as the "long-reset bug" and it improves the compatibility of
the core with demanding demos. Last but not least it makes the MEGA65's
Real-Time-Clock (RTC) available in GEOS.

## New Features: 2024 MEGA65 only

* Heavily improved quality of the analog audio output via the 3.1mm audio jack
  thanks to utilizing MEGA65's new audio DAC.

* The hardware of the MEGA65's Expansion Port (aka cartridge port) is now 100%
  compatible to the C64's hardware as it has bi-directional signals for RESET,
  IRQ and NMI. The C64 core is currently only leveraging the bi-directional
  signals for RESET, but this allowed us to make the core compatible with even
  more cartridges. Three examples that stand out are: (1) You do not need the
  "reset workaround" for the Kung Fu Flash (KFF) any more that is documented
  for the R3 board in doc/cartridges.md. (2) Reset buttons and "special"
  buttons at most freezer cartridges are working now. (3) MSSIAH works.

## New Features: All MEGA65

* The MEGA65's Real Time Clock (RTC) is now able to power the date/time in
  GEOS as soon as the appropriate [GEOS driver is installed](doc/RTC.md).
  From a technical perspective, we are simulating the "CP-Uhr F83" by
  Jörg Sproß which uses a PCF8583 chip that is connected via the tape port.

* You can now close the "About & Help" screens also by pressing Run/Stop.

## Improved HDMI Compatibility: All MEGA65

* Some monitors (e.g. the Philips S-line 275S1AE) did not output audio when
  displaying HDMI. The problem was related to a parity error in the IEC60958
  channel which is fixed now.

* Fixed random micro cuts of sound that occured on on some HDMI displays.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/13)

## Improved C64 Accuracy & Compatibility: All MEGA65

* Added VIC-II compatibility fix from MiSTer by gyurco which improves the
  core's compatibility with several demos
  (Fixes GitHub issue https://github.com/MiSTer-devel/C64_MiSTer/issues/160)

* Improved disk change detection for multi-disk demos. This fixes for
  example Royal Arte/Booze Design.
  (MiSTer's GitHub issue 160 was "re-used" for this fix which is completely
  independent from the above-mentioned one, this is why we are linking to
  a specific comment: https://github.com/MiSTer-devel/C64_MiSTer/issues/160#issuecomment-1874613523)

## Bugfixes: 2024 MEGA65 only

* HDMI backpower is no issue any more

## Bugfixes: All MEGA65

* The "long-reset" feature was broken in V5.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/79)

* Fixed missing ".." in folders created with certain macOS versions
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/111)

* Fixed a crash in the file browser.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/95)

* Stabilized the REU simulation. This fixes a known glitch plus it ensures
  that the REU simulation will run more stable also on the newer
  HyperRAM revisions that are built into 2023 and 2024 batches of the MEGA65:
  Treu Love demo: Fixed very rare REU/HyperRAM issues
  (GitHub issue https://github.com/MJoergen/C64MEGA65/issues/55)

* In V5 we introduced a new feature: You can go one menu-level up (from a sub-
  menu to the main-menu) by pressing Run/Stop. Subsequently you can also close
  then the main menu via Run/Stop (additionally to via Help). But if you did
  so, the Run/Stop keypress that happens to close the OSM was propagated to
  the C64.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/80)

* The "Audio improvements" feature only worked with analog audio (3.5mm jack)
  but not with digital audio via HDMI.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/100)

* MEGA65's internal floppy drive kepts spinning when a floppy was inserted.
  (Fixed GitHub issue https://github.com/MJoergen/C64MEGA65/issues/110)

Version 5 - June 23, 2023
=========================

Hardware support release: Insert hardware cartridges into the MEGA65's
Expansion Port or simulate cartridges via `*.crt` files. Connect IEC devices
such as drives and printers and enjoy Stereo SID sound. For an authentic
retro feeling, feed a 15 kHz CSYNC video signal into your monitor or use the
MiSTer VGA to RGB SCART cable to connect an old TV. Load faster using JiffyDOS
or by directly loading `*.prg` files.

## New Features

* Hardware cartridges can be used in the MEGA65's Expansion Port. Most game
  cartridges are supported and also many Flash Cartridges (e.g. EF1, EF3, KFF)
  and some more sophisticated utility cartridges and freezers are supported
  (see [cartridge documentation](doc/cartridges.md)).

* Run simulated cartridges by loading `*.crt` files from your SD card. Most
  cartridge types are supported. Saving data on the cartridge is not yet
  supported.

* Ability to directly load `*.prg` files.

* Ability to switch Kernal versions: Standard, C64 Games System, Japanese
  Revision and [JiffyDOS](doc/jiffy.md).

* Stereo SID support: You can choose from multiple real dual SID combinations
  and enjoy stereo SID tunes and demos. And you can also use "pseudo stereo"
  by running the two different SID models 6581 and 8050 at the same (one left
  and one right) while they play the same mono tune.

* Hardware IEC port: Attach real 1541 & 1581 drives as well as printers,
  plotters or modern devices such as the SD2IEC and the Ultimate-II+.

* Support for three VGA output modes: Standard VGA, 15 kHz retro RGB output
  with either horizontal & vertical sync signals or with a composite sync
  (CSYNC) signal. The latter one allows you for example to connect the MEGA65
  to an old SCART TV using the [MiSTer VGA to RGB SCART cable](https://ultimatemister.com/product/rgb-scart-cable/)
  or to connect it to an old monitor using a standard VGA to BNC cable.

* More clearly arranged menu system using submenus.

* Possibility to scale-down the On-Screen-Menu (OSM). Use-case: Compensate
  for large overscans of certain retro Cathode Ray Tubes.

* File browser's page up/down (cursor left/right) now jumps to the very first
  item when you press cursor left one (more) time while you are on the first
  page and to the very last item when you press cursor right one (more) time
  while you are on the last page.

* A long reset is now visualized: The power led is glowing blue as long as the
  user keeps the reset button pressed during a long reset.

## Improved C64 and C1541 Accuracy & Compatibility

* Improved the 6510 CPU's interrupt dispatching which results in more demos
  working flawlessly (for example "All Hallows' Eve", this fixes
  https://github.com/MJoergen/C64MEGA65/issues/9).

* Improved accuracy of the frequency ratio between the C64's CPU and the C1541
  floppy's CPU which results in more demos working flawlessly (for example
  "Unbounded" by Demotion and "Ice Cream Castle" by Crest). It also fixes an
  issue with the diskmag "Input 64"
  (https://github.com/MJoergen/C64MEGA65/issues/2).

* Merge MiSTer upstream fixes to improve simulation accuracy and compatibility
  with real hardware:
  - CIA: Disk parport: Ignore inputs on pins configured as output
    (MiSTer commit 4da804c, fix by sorgelig)
  - CIA: Fix timer reset values: Game "Arctic Shipwreck" works now and
    therefore this fixes https://github.com/MiSTer-devel/C64_MiSTer/issues/107
    (MiSTer commit 7eca7e3, fix by gyurco)
  - VIC: Change xscroll and turbo latch time
    (MiSTer commit f3a137b, fix by sorgelig)

## Improved HDMI Compatibility

* Works with more HDMI monitors, frame grabbers, HDMI switches, etc.
  The core was not compliant to section 4.2.7 of the HDMI specification
  version 1.4b: It did not assert the +5V power signal. Now it does
  assert the +5 power signal via the FPGA pin `ct_hpd`.

* Fully dynamic flicker-free HDMI, which reduces our output latency on
  HDMI to less than 1ms and also eliminates the artifact, that moved from
  the top to the bottom of the screen every once in a while.

## Bugfixes

* Fixed a bug in the REU simulation that affected some owners of the newest
  MEGA65 batches who have a so called "Revision D HyperRAM". One effect of the
  bug was that these users were not able to play Sonic the Hedgehog.

* Fixed the possibility of corrupting currently mounted D64 images: If the
  user changed menu settings while the core was writing to a D64 disk image
  (yellow MEGA65 drive led), then there was the possibility that this very D64
  disk image would be corrupted.

## Under the Hood

* Updated to Vivado 2022.2 which will result in higher quality bitstreams.

* Migrated to the newest version of the MiSTer2MEGA65 framework. The C64
  core will benefit from an easier and faster workflow when it comes to
  migrating new framework features to the core.

* Now using glitch-free clock multiplexers: The user can switch the
  "HDMI: Flicker-free" mode ON/OFF without the system performing a reset.

Version 4 - November 25, 2022
=============================

Productivity release: Write support for the virtual C1541 and a 512 KB RAM
Expansion Unit (1750 REU) are the main features: Save your high-scores and
your gaming progress to disk (D64) and work productively with GEOS by speeding
up 10x using the REU and by saving your work persistently to disk.
Demo fans can now enjoy all the awesome REU releases on CSDB and gamers can
play the fantastic Sonic the Hedgehog for REU.

## New Features

* C1541 write support using D64 image files on the SD card.

* Read/write support for non-standard D64 images with 40 tracks and no error
  bytes, i.e. additionally to D64 files that are exactly 174,848 bytes in size
  you can now also use files that are 196,608 bytes in size.

* 1750 REU support: The REU is as close to cycle accurate as it can go. It is
  not perfect, but 99.9% perfect - it even runs the picky
  [TreuLove_ForReal1750Reu.d64](http://csdb.dk/getinternalfile.php/144854/TreuLove_ForReal1750Reu.d64)
  version of Booze Design's Treu Love demo
  ([see CSDB page](https://csdb.dk/release/?id=144105))
  that is supposed to only run on real hardware. The REU also works perfectly
  with GEOS. You can switch the REU on/off using the options menu.

* Choice between 16:9 or 4:3 HDMI output resolutions: By default the core
  outputs 720p on HDMI which is a 16:9 resolution (even though the actual
  C64's output is pixel-perfect 4:3 as we are adding black bars left and
  right). With this new feature you can switch from 720p to 576p aka
  PAL over HDMI (720x576 pixels) and then select if you have a 4:3 monitor
  or a 5:4 monitor and then enjoy the best possible image.

* Ability to save the configuration settings of the core. You need to copy
  the file c64mega65 to the folder /c64 to activate this feature.

* CIA: New option to configure CIA version (6526 or 8521): There is at least
  one demo known - XXX from Lethargy - where the demo only runs flawlessly if
  the CIA is a 8521.

* Mouse: Support for C64 mice and MouSTer

* Reduced joystick latency from 5ms to 1ms by decreasing the stable time of
  the signal debouncer.

## Bugfixes

* The drive led is not blinking any more during normal read/write operations.
  It behaves now like the real drive led and only blinks on errors.

* Fixed a small (probably inaudible) SID bug by merging
  [this](https://github.com/MiSTer-devel/C64_MiSTer/commit/711dffbddf0b591fadfe81e4e3ed4dd3af6be143)
  an upstream fix from MiSTer.

* Fixed several bugs in the file browser that you use for mounting D64 files:

  - The file browser was not able to display the "+" sign due to a bug
    in the font. Instead, a space (empty character, " ") was printed, for
    example the file name "C64+" was shown as "C64 ".

  - Directories where not always being sorted in proper alphabetical order and
    ascending numbers.

  - While browsing directories with a large amount of subdirectories (e.g.
    large game libraries): When you entered a subdirectory located on a page
    other than page one (e.g. by scrolling down quite a bit) and then left
    this very subdirectory (one level up), then the selection cursor jumped
    back to page one.

  - Fixed file browsing bug that still displayed the old SD card's
    directory when you changed the SD card while the file browser was *not*
    open. (The bug did not occur when you changed the SD card while the file
    *was* open.)

## Known problems that we plan to fix in Version 5

* Formatting disks does not work. We know how to fix it but this will need a
  larger refactoring (see "Technical Roadmap" in `ROADMAP.md`).

* The demo "All Hallows' Eve" (https://demozoo.org/productions/314618/) is
  crashing towards the end of disk 2. We fixed the issue in an experimental
  core that you can download here on GitHub:
  https://github.com/MJoergen/C64MEGA65/issues/9

* There is a compatibility issue due to the "HDMI: Flicker-free" mode. We only
  saw it occur at the German disk magazine "Input 64 Issue 1/85" and at the
  1991 demo Unbounded by Demotion (https://csdb.dk/release/?id=2464). We fixed
  the issue in an experimental core that you can download here on GitHub:
  https://github.com/MJoergen/C64MEGA65/issues/2

Version 3 - June 27, 2022
=========================

This version is mainly a bugfix & compatibility release that is meant to
heavily increase the C64 compatibility of the core. It also adds support
for Paddles.

## New Feature

* Support for Paddles added: Connect compatible paddles to the joystick ports.

## Bugfixes

* CIA Bug fixed: The bug prevented demos like Comalight and Apparatus to run
  and in games like Commando, the joystick's fire button did not work.

* CIA Bug fixed: "icr3 set priority over clear", merged from from MiSTer to
  our codebase. This bug prevented games like Arkanoid to run.

* User Port "low active" bug fixed: The bug prevented games like
  Bomberman C64, that support a Multiplayer Joystick Interface
  (https://www.c64-wiki.com/wiki/Multiplayer_Interface), to work. Reason is,
  that due to the low-active nature of the User Port these games detected
  "ghost activities" on the (not existent) joystick connected via User Port.

* Zero Page register `$01` has the correct default value `$37` now. It had the
  wrong value `$C7` due to two bugs that have been fixed:
  (a) The Cassette Port's s SENSE and READ input are low active.
  (b) The wrapper code that turns the 6502 into a 6510 contained a bug.

Version 2 - June 18, 2022
=========================

This version is mainly a bugfix & stability release: The focus was not to add
a lot of new features, but to make sure that the C64 core works flawlessly
with more MEGA65 machines than version 1 did. We also added a DVI option
(see below) to increase the amount of displays that work with the core.

## Bugfixes

* MAX10 reset bug fixed: Fixes the "ambulance lights" problem when starting
  the core and fixes non-working reset buttons
* SD card problem fixed: When neither any D64 file was present on the SD card
  and additionally, there was not a single subdirectory, then the core
  crashed with "Corrupt memory structure: Linked-list boundary" when one tried
  to mount a disk.
* Fixed distorted On-Screen-Menu in "VGA Retro 15KHz RGB" mode

## DVI Option

* The DVI option is meant to improve the compatibility with certain monitors.
  Choosing "HDMI: DVI (no sound)" in the On-Screen-Menu will activate it and
  thus stop sending sound packages within the HDMI data stream.

Version 1 - April 26, 2022
==========================

Experience the Commodore 64 with great accuracy and sublime compatibility
on your MEGA65! It can run a ton of games and demos and it offers convenient
features.

## Features

* PAL standard C64 (running standard KERNAL and standard C1541 DOS)
* PAL 720 x 576 pixels (4:3) @ 50 Hz via VGA: for a true retro feeling
* 720p @ 50 Hz or 60 Hz (16:9) via HDMI: for convenience
* Sound output via 3.5mm jack and via HDMI
* SID 6581 and 8580
* MEGA65 keyboard support (including cursor keys)
* Joystick support
* On-Screen-Menu via Help button to mount drives and to configure options
* C1541 read-only support: Mount standard `*.D64` via SD card to drive 8
* Drive led during virtual disk access
* CRT filter: Optional visual scanlines on HDMI so that the output looks more
  like an old monitor or TV
* Crop/Zoom: On HDMI, you can optionally crop the top and bottom border of
  the C64's output and zoom in, so that the 16:9 screen real-estate is
  utilized more efficiently. Great for games.
* Audio processing: Optionally improve the raw audio output of the system
* Smart reset: Press the reset button briefly and only the C64 core is being
  reset; press it longer than 1.5 seconds and the whole machine is reset.
