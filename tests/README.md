C64 for MEGA65 Regression Testing
=================================

Before releasing a new version we strive to run all regression tests described
here. Since running through all the [demos](demos.md) takes some serious
effort, it might be that we are not always doing it.

Version 6 - TBD
---------------

@TODO: Run these tests on R3/R3A and on R6 and fill in the tables. An empty status means "not tested yet".

| Status | Test                                           | Done by | Date
|:-------|:-----------------------------------------------|:--------|:-----
|        | Basic regression tests: Main menu              |         |
|        | Basic regression tests: Additional Smoke Tests |         |
|        | Basic regression tests: Reset                  |         |
|        | HDMI & VGA                                     |         |
|        | PAL & NTSC                                     |         |
|        | Turbo                                          |         |
|        | SID & Volume                                   |         |
|        | Disk drives                                    |         |
|        | Joysticks, mice and paddles                    |         |
|        | Network (simulated RR-Net)                     |         |
|        | GEOS                                           |         |
|        | [PLA Test](platest)                            |         |
|        | C64 Emulator Test Suite V2.15                  |         |
|        | [Demos](demos.md)                              |         |
|        | Dedicated REU tests                            |         |
|        | Dedicated hardware cartridge tests             |         |
|        | Dedicated simulated cartridge tests            |         |

### Basic regression tests

#### Main menu

Work with the main menu and run software that allows to test the following and make sure that
you have a JTAG connection and an **active serial terminal** to observe the debug output of the core:

* Go through all submenus: Cursor left/right jumps to the first/last item, a held cursor key repeats, Run/Stop goes back one level
* Filebrowser: A folder with several hundred files opens quickly. Hold cursor down, it scrolls faster and faster
* Mount disk: `*.d64` and `*.d81`, unmount with Space
* Long names: Mount a disk image whose name has about 250 characters from a folder whose name has about 250 characters, close the menu: No restart
* Load `*.prg`
* Load `*.crt` and unload it with Space on the `CRT:` line: The C64 restarts without the cartridge
* Stress the OSM ("unexpected" resets, opening closing "all the time" while things that change the OSM are happening in the background, etc.)
* Play with the Expansion Port settings, start a hardware CRT and an emulated CRT (there are more detailed and dedicated cartridge tests later)
* Warnings: Switch on the simulated REU (also together with a `*.crt`), RR-Net, JiffyDOS, HDMI Raw, the IEC port and a stereo SID
  with the right SID at DE00. With Space nothing changes, with the four cursor keys the setting is switched on. Tick
  "Do not show this warning again" (F13, then Enter), go on, close the menu and power cycle: The warning does not come back
* Keyboard shortcuts while a program is running: `F9` Freeze, `F10` Load CRT, `F11` Mount drive 8, `F12` Load PRG, `F13` and `F14` Volume.
  Assign "Next disk drive 8" and "Flip joysticks" to a key and use them
* Save configuration: Switch off and on, check configuration
* Save configuration: Switch the SD card while the core is running and observe how settings are not saved.
* Save configuration: Omit the config file and use a wrong config file (for example the one of V5.2 with the new name)
* Save configuration: V5.2 and V6 keep their own settings on the same SD card
* Remember: Switch on `Disk in drive 8` and `Cartridge (CRT)` in `Advanced Settings`, mount a disk, load a `*.crt` and power cycle: Both come back.
  Rename the disk image on the SD card and power cycle: A window shows the path; try each of its four answers. Run/Stop held at the start skips it.
* CIA: Use 8521 (C64C)
* Kernal: Test all Kernal variants including JiffyDOS. Use `jd-c64.bin` with `jd-c1541.bin`, with `jd-c1581.bin` and with both:
  The `Kernal:` line shows which drives use JiffyDOS
* Audio Improvements
* About and Help: Page through the seven pages with Cursor right and left, on HDMI and on VGA. No text touches the frame, only the
  title line of a page is yellow, and page 1 shows the version of the build and the matching name of the config file
* Close Menu

#### Additional Smoke Tests

* Try to mount disk while SD card is empty
* Work with both SD cards (and switch back and forth in file-browser)
* Remove external SD card while menu and file browser are not open;
  reinsert while file browser is open
* Work with large directory trees / game libraries
* Select a `*.d64` with a wrong size while another disk is mounted and leave the file browser with Run/Stop:
  The menu still shows the old disk and the next `SAVE` goes to it
* Run/Stop + Restore goes back to BASIC, also while a freezer (`*.crt`) is active. `F9` still works afterwards
* Giana Sisters: Joystick and latency
* Jupiter Fracture: It crashed after the splash screen in V5.2

#### Reset

* Short reset: Resets the C64 and starts cartridges again (hardware and `*.crt`). Eagle's Nest goes back to its main screen
* Long reset (the power LED turns blue): Resets the whole core (not only the C64). Eagle's Nest and the `*.crt` are gone
* "Unmount on reset" in the Drive Settings: With "on", a short reset unmounts the disk. With "off", the disk stays mounted,
  also when you load a `*.prg`
* The C64 resets when you change PAL/NTSC, the Kernal, the Expansion Port, the simulated REU or RR-Net
* Change the Kernal while the drive LED is yellow: "Please wait" is shown until the disk is saved, then the C64 resets
* Load a `*.prg` and a `*.crt` while the drive LED is yellow: "Please wait" is shown until the disk is saved, then the file
  is loaded and starts. The saved file is complete
* Short reset while the drive LED is yellow: Nothing happens. The C64 and a running `*.crt` go on, the picture stays and the
  saved file is complete. A long reset still resets everything
* Reset button of a hardware cartridge: Works on R6. On R3/R3A you need to use the reset button of the MEGA65
* EasyFlash 3 on R3/R3A: When you start a game in its menu, the C64 resets

### HDMI & VGA

#### HDMI

Test if the resolutions and frequencies are correct:

```
PAL:
16:9 720p 50 Hz    = 1,280 x 720 pixel
4:3  576p 50 Hz    =   720 x 576 pixel
5:4  576p 50 Hz    =   720 x 576 pixel

NTSC:
16:9 720p 59.94 Hz = 1,280 x 720 pixel
4:3  480p 59.94 Hz =   720 x 480 pixel
5:4  480p 59.94 Hz =   720 x 480 pixel
```

Test HDMI modes:

* HDMI Frame Sync: Watch the title scroller of Giana Sisters (PAL) and test pattern 1 of the
  [VideoTest](https://csdb.dk/release/?id=198494) (PAL and NTSC). With `Off` you see a tear line every 8 to 9 seconds,
  with `Flicker-free` and `Raw` it is smooth. Not every display supports `Raw`: Write down make and model
* DVI (no sound)
* Filter: All eight
* Zoom-in

#### VGA

Set `HDMI Frame Sync` to `Off` (PAL and NTSC have their own setting) before performing the following VGA tests and
check for each VGA mode in PAL and in NTSC if the **OSM completely fits on the screen**:

* Standard
* Retro 15 kHz with HS/VS
* Retro 15 kHz with CSYNC

Make sure that the Retro 15 kHz tests are performed on real analog retro CRTs.

### PAL & NTSC

* Switch between PAL and NTSC: `PRINT PEEK(678)` shows 1 in PAL and 0 in NTSC. The HDMI submenu remembers one display mode for each
* Speed of the 1541: Input 64 1/1985 works in PAL with `Flicker-free`, see [GitHub issue #2](https://github.com/MJoergen/C64MEGA65/issues/2)
* Use a fast loader, a `*.d81`, a hardware cartridge, a `*.crt` and a REU demo in NTSC

| Status | NTSC program         | Comment
|:-------|:---------------------|:------------------------------------------
|        | River Raid           | The bottom of the screen must not jump. Use the `*.d64` and the `*.crt` from [this issue](https://github.com/MiSTer-devel/C64_MiSTer/issues/69)
|        | Super Mario Bros. 64 | No jitter while scrolling
|        | Ballblazer           | Smooth movement
|        | Ghostbusters         | Speed of the music
|        | Beach-Head           | No flicker in the first line of the score

### Turbo

* `C128`: `POKE 53296,1` switches the turbo on and `POKE 53296,0` switches it off. Compare 2x, 3x and 4x using a BASIC loop
* `C128`: Uridium+ shows more stars than without turbo
* `Smart`: Test Drive II. Loading from a `*.d64`, a `*.d81`, the Internal 1581 and a real drive still works
* Caps Lock: Smart 4x, no matter what is selected in the menu
* Smart 4x with a hardware cartridge (EasyFlash 3 or Kung Fu Flash), an EasyFlash `*.crt` and the simulated REU

### SID & Volume

* Check 6581 vs 8580 detection using the [Mathematica demo](https://csdb.dk/release/?id=11611)
* Check the 8580 filters using the [Smile to the Sky demo](https://csdb.dk/release/?id=172574)
* Check true stereo SID using the [Game of Thrones demo](https://csdb.dk/release/?id=157533)
* Use [Sidplay64](https://csdb.dk/release/?id=161475) and dedicated stereo SID files to
  test the various "Right SID port" settings: `D420.d64` and `D500.d64`
* Volume: 50% sounds half as loud as 100%, 0% is silent. Test HDMI and the 3.5 mm audio jack (R3 and R6 have different audio hardware)
* Stereo: With headphones and a stereo SID, the two SIDs move together from `Full Stereo` to `Mono`
* Audio improvements: `POKE 54296,15:POKE 54277,0:POKE 54278,240:POKE 54273,220:POKE 54276,33` plays a sawtooth of 3.3 kHz.
  With `Audio improvements` off, HDMI and the audio jack of R6 add lower tones that do not belong to it; with it on the tone is clean.
  The audio jack of R3 is clean in both settings

The folder [sidtests](sidtests) in this repo contains all the test files including `D420.d64` and `D500.d64`.

### Disk drives

#### Writing to `*.d64` and `*.d81` images

* Work with `Disk-Write-Test.d64` and create some files and re-load them. Do the same with a `*.d81`
* Try to interrupt the saving by pressing <kbd>Reset</kbd> while the yellow light is on.
  Do this with the OSM open and also with the OSM closed. Watch if the `<Saving>` is
  being influenced by the reset attempt.
* Katakis: High score saving/loading

#### Drives 8 and 9

Use the Drive Settings. Load from both drives and save to both drives, switch the MEGA65 off and on and check the files.
Real drives need `IEC: Use hardware port`.

| Status | Drive 8       | Drive 9       | Comment
|:-------|:--------------|:--------------|:--------------------------------------------
|        | `*.d64`       | `*.d81`       | Use `SAV-WRITE` and `SAV-CHECK` from AmokPhaze101's [BasicTools](https://github.com/user-attachments/files/31609212/BasicTools.zip)
|        | `*.d81`       | `*.d81`       | Use `SAV-WRITE` and `SAV-CHECK`
|        | Internal 1581 | `*.d81`       | Copy files to the real disk and back using [DraCopy](https://github.com/doj/dracopy)
|        | `*.d64`       | Internal 1581 |
|        | Off           | `*.d64`       | Connect a real 1541 or an SD2IEC as drive 8
|        | `*.d64`       | Off           | Connect a real 1581 or an SD2IEC as drive 9

Save to drive 8 and mount a disk on drive 9 while the yellow light is on: The saved file must be complete.

#### Internal 1581

* Format a DD disk with `OPEN 15,8,15,"N0:TEST,ID"` (takes less than two minutes). Save, load and validate, also with JiffyDOS.
  The main menu shows what the drive is doing, for example `Format`
* Open the write protect hole: `SAVE` leads to `26, WRITE PROTECT ON`
* Change the disk: `LOAD"$",8` shows the new disk. Use disks that were formatted by the MEGA65 and by a real 1581, too
* Load a file that does not exist: The drive LED blinks until the next command. Same with a `*.d81`

### Joysticks, mice and paddles

* Joysticks in both ports, type on the keyboard while they are plugged in
* SNES pad on a "Trap Them" adapter and Atari CX21/CX50 keypad: Use [Joyride](https://github.com/T-Pau/Joyride/releases/tag/release-1.8) (R6 only)
* 1351 mouse in GEOS
* Amiga mouse in GEOS (set the port to `Amiga`). Switch on "MEGA+left = right", hold the MEGA key and press the left button:
  Our [input monitor](input-devices) shows `LINES 1`
* Space Lords: Support for 4 paddles
* Atari CX30 paddles (set the port to `Atari CX30`): The bat in Arkanoid reaches both edges of the screen
* Flip joystick ports with each of these devices

### Network (simulated RR-Net)

* `On: MK3 & Std ROM`: Hold the left Shift key during a reset: The C64 gets an IP address. Send a `*.prg` from a PC with CodeNet
* `On: MK2`: Connect to a BBS, for example with GuruTerm
* `On: MK3 & Custom ROM`: Copy [this ROM](https://github.com/user-attachments/files/30726695/rn-mk3.zip) to `/c64/rn-mk3.bin`: The border flashes

### GEOS

Use the [GEOS guide](../doc/GEOS_WITH_THE_C64_CORE.pdf):

* Simulated REU as RAM disk in PAL and in NTSC
* GeoRAM (hardware cartridge)
* Save a document to a `*.d81` and to the Internal 1581
* "GEOS Real-Time-Clock" shows the correct time, see [RTC.md](../doc/RTC.md)

### C64 Emulator Test Suite V2.15

| Status | Detail                                   | Done by | Comment
|:-------|:-----------------------------------------|:--------|:---------------------------------------------
|        | Disc 1: Complete                         |         |
|        | Disc 2: From start to and incl. "Trap15" |         |
|        | Disc 2: "Trap16"                         |         | Failed in V5.1 and V5.2, should work again
|        | Disc 2: "Trap17"                         |         | Known to fail, but it must not hang any more
|        | Disc 2: "Branchwrap" to  "MMU"           |         |
|        | Disc 2: "CPUPort"                        |         | Known to fail
|        | Disc 2: "CPUTiming" to  "Cntdef"         |         |
|        | Disc 2: "CIA1TA"                         |         | Known to fail
|        | Disc 2: "CIA1TB"                         |         | Known to fail
|        | Disc 3: "CIA2TA"                         |         | Known to fail
|        | Disc 3: "CIA2TB"                         |         | Known to fail

Additionally run the two programs in [cpu-port](cpu-port) in PAL: Both of them show green in the border.

### Dedicated REU tests

#### Demos

| Status | Demo                                        | Comment
|:-------|:--------------------------------------------|:-------------------------------------------
|        | Dark Mights - Movie 32                      | [CSDB](https://csdb.dk/release/?id=5903)
|        | Expand by Bonzai                            | [CSDB](https://csdb.dk/release/?id=192886)
|        | fREUd                                       | [CSDB](https://csdb.dk/release/?id=149560) The part with the bouncing balls did not work in V5.2
|        | Frontier                                    | [CSDB](https://csdb.dk/release/?id=120458)
|        | Globe 2016                                  | [CSDB](https://csdb.dk/release/?id=152053) Takes a few minutes to be fully rendered
|        | Life will never be the same Digidemo 286K_1 | [CSDB](https://csdb.dk/release/?id=3736)
|        | Qi                                          | [CSDB](https://csdb.dk/release/?id=139711) if loading disk 2 does not result in demo moving forward, reload disk2 again
|        | REU demo Zelda                              | [CSDB](https://csdb.dk/release/?id=68189)
|        | Treu Love                                   | [CSDB](https://csdb.dk/release/?id=144105) Ensure to use this file: `TreuLove_ForReal1750Reu.d64`

#### Games

| Status | Game                                | Comment
|:-------|:------------------------------------|:--------------------------------------------------------------------------
|        | Sonic The Hedgehog v1.2+5           | [CSDB](https://csdb.dk/release/?id=212617)
|        | Creatures II +9Hi - Mystic          | [CSDB](https://csdb.dk/release/?id=41884)
|        | Exterminator_1991_Audiogenic_(REU)  | [CSDB](https://csdb.dk/release/?id=168549)
|        | From the West                       | [CSDB](https://csdb.dk/release/?id=185613)
|        | Ski_or_Die_1990_Electronic_Arts_REU | [CSDB](https://csdb.dk/release/?id=161436) Takes ages to load but it's ok
|        | Walkerz +3                          | [CSDB](https://csdb.dk/release/?id=43006)

#### REU together with a cartridge

Switch on the simulated REU before you start the cartridge.

| Hardware | `*.crt` | Cartridge                | Comment
|:---------|:--------|:-------------------------|:-----------------------------------------------------------------
|          |         | A Pig Quest              | The game finds the REU and shows the next screen without a delay
|          |         | Metal Warrior Ultra      | The game finds the REU
|          |         | Snappy ROM               | Mount a disk and start Turbo Macro Pro: It shows "bank 0/1"
|          |         | Final Cartridge III 101% | Freeze a game, open the monitor and enter `G`: The game goes on
|          | -       | IDE64 or Link232-WiFi    | C64 OS finds the REU

### Dedicated hardware cartridge tests

"Last test" shows the last test that we know of (A17 means WIP-V6-A17). If a cartridge does not start the C64 core by itself
then hold <kbd>No Scroll</kbd> while you switch on the MEGA65 and choose the C64 core.

| Status | Test                                                                          | Last test                 | Comment
|:-------|:------------------------------------------------------------------------------|:--------------------------|:---------------------------------------------------------------------
|        | Using a correct core #0: Test if we can directly boot to a hardware cartridge | V5.2, AmokPhaze101        |
|        | Using a correct core #0: Test if the hardware cartridge is ignored in case a simulated cartridge is selected | V5.2, AmokPhaze101        |
|        | Test a bunch of original old game cartridges                                  | A16X1, AmokPhaze101       |
|        | Test an old Ultimax game                                                      | A16X1, AmokPhaze101       |
|        | Test a bunch of new game cartridges                                           | A16X1, AmokPhaze101       |
|        | Save game and load game to/from the original Sam's Journey cartridge          | A16X1, AmokPhaze101       | Switch off the simulated REU
|        | Final Cartridge III                                                           | V5.2, AmokPhaze101        | R3/R3A: Workaround needed, see [cartridges.md](../doc/cartridges.md)
|        | Final Cartridge III 101%                                                      | V6 alpha, Kugelblitz360   | Does not start reliably on R3/R3A
|        | Action Replay Professional 6.0                                                | V5.2, AmokPhaze101        |
|        | Power Cartridge                                                               | A28, MauriceMEGA65        | Its fast loader does not support the 1581
|        | Super Snapshot V5 or Snappy ROM                                               | A16X1, AmokPhaze101       |
|        | Magic Formel                                                                  | A17, Deft                 |
|        | Flash the EasyFlash **1CR** with a small (<64k) and large (>512k) game and playtest these games | A16X1, AmokPhaze101       |
|        | Flash the EasyFlash **3** with a small (<64k) and large (>512k) game and playtest these games | A16X1, AmokPhaze101       |
|        | EasyFlash **3**: Test all freezers that the EF3 supports as described in [cartridges.md](../doc/cartridges.md) | V5.2, AmokPhaze101        |
|        | Kung Fu Flash                                                                 | A16X1, AmokPhaze101       | R3/R3A: Workaround needed, see [cartridges.md](../doc/cartridges.md)
|        | Kung Fu Flash **2**                                                           | A24X4, Kugelblitz360      | R3/R3A: Its MENU button does not work
|        | 1541 Ultimate II+ and II+L: Menu, start a PRG and a CRT, use its REU          | A17, AmokPhaze101 (II+)   |
|        | TeensyROM and TeensyROM+: Start a PRG and a CRT with 1 MB, use the REU of the TeensyROM+ | A24X4, Kugelblitz360      |
|        | IDE64: `<-` and Restore opens the menu, `@$=P` lists the partitions           | A16X1, AmokPhaze101       |
|        | Idun: Starts every time you press its reset button                            | A24X4, idun-project       |
|        | BackBit                                                                       | A17                       |
|        | Sidekick64                                                                    | V5.3 alpha, Kugelblitz360 |
|        | REU 1750: Run the REU demos from above and the programs in [reu](reu)         | A24X4, AmokPhaze101       | Switch off the simulated REU
|        | REU 1764: Run the REU demos from above and the programs in [reu](reu)         | A24X2, Joe3f00ff          | Switch off the simulated REU
|        | REU Grande: Run the REU demos from above                                      | A17, AmokPhaze101         | Shows glitches in fREUd, Treu Love and Qi: This is not our bug
|        | RAD Expansion Unit: Run the REU demos from above                              | A17                       |
|        | Work with GEOS and GeoRAM                                                     | A17                       |
|        | RR-Net MK3: Send a PRG from a PC with CodeNet                                 | A24X4, glbyers            | Switch off the simulated RR-Net
|        | 64NIC+: Connect to a BBS, for example with GuruTerm                           | V6 alpha, xlar54          |
|        | Link232-WiFi or SwiftLink: Connect to a BBS, for example with CCGMS           | A16X1, CommodoreSam       |
|        | Chat64                                                                        | A17                       |
|        | Meatloaf: Connect with PTERM (uses the IEC port)                              | A16X1, CommodoreSam       |
|        | Comal 80                                                                      | A16X1, KenSim725          |
|        | Super Expander 64                                                             | A17, AmokPhaze101         |
|        | Super Smash                                                                   | A17, AmokPhaze101         |
|        | FM-YAM                                                                        | A17                       |
|        | MSSIAH                                                                        | V5.1                      | Does not work on R3/R3A
|        | Xpander 3 with Datel Midi interface, Cynth Cart 64 and Midi Keyboard          | V5.1, AmokPhaze101        |

These cartridges are known not to work: RAMLink, Turbo Chameleon, TurboMaster V3, CP/M, the Kernal mode of the EasyFlash 3
and Kernal replacement of the TeensyROM.

### Dedicated simulated cartridge tests

Press <kbd>F9</kbd> to freeze. This key does nothing when the cartridge is not a freezer.

| Status | Game Name                                                                     | Cartridge Type                         | Comment
|:-------|:------------------------------------------------------------------------------|:---------------------------------------|:------------------------------------------------------------------------
|        | Beamrider                                                                     | 0 - generic cartridge                  |
|        | Centipede                                                                     | 0 - generic cartridge                  |
|        | Gridrunner                                                                    | 0 - generic cartridge                  |
|        | Gyruss                                                                        | 0 - generic cartridge                  |
|        | Pac-Man                                                                       | 0 - generic cartridge                  |
|        | Q-Bert                                                                        | 0 - generic cartridge                  | Did not work in V5.2. Test the `*.prg`, too
|        | Action Replay v6.0 Professional                                               | 1 - Action Replay                      | Press F7 and load a game using the fast loader. Freeze and continue
|        | Black Box V8                                                                  | 3 - Final Cartridge III                |
|        | Final Cartridge III                                                           | 3 - Final Cartridge III                | Freeze and continue
|        | Final Cartridge III 101%                                                      | 3 - Final Cartridge III                | [Download](https://www.freepascal.org/~daniel/fc3/) Freeze and continue
|        | Simon BASIC                                                                   | 4 - Simon BASIC                        |
|        | Kung Fu Master                                                                | 5 - Ocean type 1                       |
|        | Ghostbusters                                                                  | 5 - Ocean type 1                       |
|        | Batman The Movie                                                              | 5 - Ocean type 1                       |
|        | Robocop 2                                                                     | 5 - Ocean type 1                       |
|        | Soul Force                                                                    | 5 - Ocean type 1                       | [Download](https://protovision.itch.io/soul-force)
|        | Wonderboy                                                                     | 5 - Ocean type 1                       | Use the file from [GitHub issue #138](https://github.com/MJoergen/C64MEGA65/issues/138)
|        | Codemasters - Fast Food, Pro Skateboard, Pro Tennis                           | 7 - Fun Play, Power Play               |
|        | Microprose  - Soccer, Rick Dangerous & Stunt Car Racer                        | 7 - Fun Play, Power Play               |
|        | Colossus Chess, International Football & Silicon Syborgs                      | 8 - Super Games                        |
|        | Vegetables Deluxe                                                             | 8 - Super Games                        |
|        | Fiendish Freddy's Big Top o' Fun, Flimbo's Quest, Klax & International Soccer | 15 - C64 Game System, System 3         |
|        | Last Ninja Remix                                                              | 15 - C64 Game System, System 3         |
|        | Myth - History in the Making                                                  | 15 - C64 Game System, System 3         |
|        | After the War                                                                 | 17 - Dinamic                           |
|        | Astro Marine Corps                                                            | 17 - Dinamic                           |
|        | Narco Police                                                                  | 17 - Dinamic                           |
|        | L'Abbaye Des Morts                                                            | 19 - Magic Desk, Domark, HES Australia |
|        | Archon II - Adept                                                             | 19 - Magic Desk, Domark, HES Australia |
|        | Arkanoid - Revenge of Doh                                                     | 19 - Magic Desk, Domark, HES Australia |
|        | Park Patrol                                                                   | 19 - Magic Desk, Domark, HES Australia |
|        | Super Bread Box                                                               | 19 - Magic Desk, Domark, HES Australia | [Download](https://rgcddev.itch.io/super-bread-box)
|        | Super Snapshot V5                                                             | 20 - Super Snapshot V5                 | Freeze and continue. Then load another `*.crt`
|        | Snappy ROM                                                                    | 20 - Super Snapshot V5                 | [Download](https://github.com/adrianglz64/snappyrom/releases) Freeze and continue
|        | Comal 80                                                                      | 21 - Comal 80                          |
|        | Structured BASIC Waterloo 1984                                                | 22 - Structured Basic                  |
|        | Mikro Assembler                                                               | 28 - Mikro Assembler                   |
|        | A Pig Quest                                                                   | 32 - EasyFlash                         | [Download](https://piggy18.itch.io/a-pig-quest)
|        | Bruce Lee II                                                                  | 32 - EasyFlash                         | [Download](https://rebel-android.itch.io/bruce-lee-duology)
|        | Eye of the Beholder                                                           | 32 - EasyFlash                         | [CSDB](https://csdb.dk/release/?id=226060) Walk around: There must be no flickering line below the 3D view
|        | Monstro Giganto                                                               | 32 - EasyFlash                         | [Download](https://pirates-of-zanzibar.itch.io/monstro-giganto)
|        | Muddy Racers                                                                  | 32 - EasyFlash                         | [Download](https://protovision.itch.io/muddy-racers)
|        | ZetaWing                                                                      | 32 - EasyFlash                         | [Download](https://sarahjaneavory.itch.io/zeta-wing)
|        | Freaky Fish DX                                                                | 60 - GMod2                             | [Download](https://designchaos.net/games/freaky_fish_dx/)
|        | Metal Warrior Ultra                                                           | 60 - GMod2                             | [Download](https://protovision.itch.io/mw-ultra)
|        | Outrage                                                                       | 60 - GMod2                             | [Download](https://protovision.itch.io/outrage)
|        | Polar Bear                                                                    | 60 - GMod2                             | [Download](https://psytronik.itch.io/polar-bear-c64)
|        | Sam's Journey                                                                 | 60 - GMod2                             | [Download](https://protovision.itch.io/sams-journey)
|        | BMP data turbo 2000                                                           | 83 - BMP data turbo 2000               |
|        | SNK vs Capcom - Stronger Edition                                              | 85 - Magic Desk 2                      | [Download](https://retrogl79.itch.io/snk-vs-capcom-for-c64c128-stronger-edition) Also while a `*.d81` is mounted on drives 8 and 9
|        | Impossible Mission 3                                                          | (512 kB)                               | [Download](https://psytronik.itch.io/im3-c64) Speech and graphics were broken in V5.2

There are more [cartridge releases](carts.md) to test.

### Demos

Run all [demos](demos.md) for this release. Start with these, because they are very demanding, new or did not work in V5.2.

| Status | Group                                                                        | Year | Demo                         | Comment
|:-------|:-----------------------------------------------------------------------------|:-----|:-----------------------------|:-------------------------------------------------------------------------------
|        | Arise                                                                        | 2022 | E2IRA                        | [CSDB](https://csdb.dk/release/?id=218343) Use `e2ira_101_by_arise.zip`
|        | Arise                                                                        | 2024 | 3SIRA                        | [CSDB](https://csdb.dk/release/?id=245148)
|        | Atlantis, Bonzai, Elysium, Genesis Project, Lethargy, Offence, Pretzel Logic | 2026 | Breadbin of Horror           | [CSDB](https://csdb.dk/release/?id=265512)
|        | Bonzai                                                                       | 2021 | Bromance                     | [CSDB](https://csdb.dk/release/?id=205526)
|        | Bonzai                                                                       | 2022 | All Hallows' Eve (coop demo) | [CSDB](https://csdb.dk/release/?id=225023) Requires joystick in port 2 to play the game at the end
|        | Booze Design                                                                 | 2008 | Edge of Disgrace             | [CSDB](https://csdb.dk/release/?id=72550) There are glitches, but they are also visible on a true C64
|        | Booze Design                                                                 | 2025 | Codeboys & Endians           | [CSDB](https://csdb.dk/release/?id=249805) There are glitches, but they are also visible on a true C64
|        | Censor Design, Oxyron                                                        | 2015 | ComaLand 100%                | [CSDB](https://csdb.dk/release/?id=139278) There are glitches, but they are also visible on a true C64
|        | Censor Design                                                                | 2023 | Wonderland XIV               | [CSDB](https://csdb.dk/release/?id=232980)
|        | Censor Design                                                                | 2024 | What is the matrix 2         | [CSDB](https://csdb.dk/release/?id=247796)
|        | Censor Design                                                                | 2025 | The Violators                | [CSDB](https://csdb.dk/release/?id=256168)
|        | Censor Design                                                                | 2026 | Viva Las Vegas               | [CSDB](https://csdb.dk/release/?id=264488)
|        | Censor Design, Fairlight, Offence                                            | 2018 | We come in Peace (coop demo) | [CSDB](https://csdb.dk/release/?id=163427)
|        | Crest                                                                        | 1997 | Krestage                     | [CSDB](https://csdb.dk/release/?id=2968) Many sprites, to test our new VIC-II timing
|        | Double Density, X-Ample                                                      | 1989 | Double Density               | [CSDB](https://csdb.dk/release/?id=2681) The big logo was broken in V5.2
|        | Elysium                                                                      | 2026 | The Lab                      | [CSDB](https://csdb.dk/release/?id=262146)
|        | Extend, Genesis Project                                                      | 2025 | We Are The Anomaly           | [CSDB](https://csdb.dk/release/?id=257561)
|        | Fairlight                                                                    | 2024 | 13:37                        | [CSDB](https://csdb.dk/release/?id=242855)
|        | Fairlight                                                                    | 2024 | The Demo Coder               | [CSDB](https://csdb.dk/release/?id=247776)
|        | Fairlight, Genesis Project                                                   | 2026 | The Hat                      | [CSDB](https://csdb.dk/release/?id=259070)
|        | Fossil                                                                       | 2018 | Old Men in Used Cars         | [CSDB](https://csdb.dk/release/?id=170944) Stopped after the disk swap in V5.2
|        | Genesis Project                                                              | 2020 | Memento Mori                 | [CSDB](https://csdb.dk/release/?id=195841)
|        | Genesis Project                                                              | 2023 | No Bounds                    | [CSDB](https://csdb.dk/release/?id=232957)
|        | Lethargy                                                                     | 2020 | Gamertro                     | [CSDB](https://csdb.dk/release/?id=195843)
|        | Lethargy                                                                     | 2026 | Colors                       | [CSDB](https://csdb.dk/release/?id=262141)
|        | Lft                                                                          | 2016 | Lunatico                     | [CSDB](https://csdb.dk/release/?id=151273)
|        | Lft                                                                          | 2025 | Nine                         | [CSDB](https://csdb.dk/release/?id=249713)
|        | Nah-Kolor                                                                    | 2024 | Multiverse 100%              | [CSDB](https://csdb.dk/release/?id=242830) There are glitches, but they are also visible on a true C64
|        | Performers                                                                   | 2018 | C=BIT18                      | [CSDB](https://csdb.dk/release/?id=170950)
|        | Performers                                                                   | 2023 | Next Level                   | [CSDB](https://csdb.dk/release/?id=232976)
|        | Performers                                                                   | 2026 | Next Round                   | [CSDB](https://csdb.dk/release/?id=262169)
|        | Quiss, Genesis Project                                                       | 2026 | Aloft                        | [CSDB](https://csdb.dk/release/?id=259056)
|        | Reflex                                                                       | 2023 | Boo!                         | [CSDB](https://csdb.dk/release/?id=232949) Set drive 8 to "Disk Image: Always" and load the `*.prg`. Did not work in V5.2

Version 5.2 - April 21, 2025
----------------------------

| Status                 | Test                                                 | Done by                | Date              
|:-----------------------|------------------------------------------------------|:-----------------------|:--------------------------
| :white_check_mark:     | Basic regression tests: Main menu                    | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | Basic regression tests: Additional Smoke Tests       | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | HDMI & VGA                                           | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | SID                                                  | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | C64 Emulator Test Suite V2.15                        | AmokPhaze101           | 04/21/2025 
| :grey_exclamation:     | [Demos](demos.md)                                    | AmokPhaze101           | 04/21/2025 (partial, 20 demos tested)
| :white_check_mark:     | Writing to `*.d64` images                            | AmokPhaze101           | 04/21/2025 
| :grey_exclamation:     | GEOS: REU (sim), GeoRAM (HW), mouse, disk write test | AmokPhaze101           | 04/21/2025 (only GeoRAM HW was not tested)
| :white_check_mark:     | PLA Test                                             | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | Dedicated REU tests                                  | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | Dedicated hardware cartridge tests                   | AmokPhaze101           | 04/21/2025
| :white_check_mark:     | Dedicated simulated cartridge tests                  | AmokPhaze101           | 04/21/2025

### Basic regression tests

All done by AmokPhaze101 on April 2025 (on R3A & R6)

#### Main menu

Work with the main menu and run software that allows to test the following and make sure that
you have a JTAG connection and an **active serial terminal** to observe the debug output of the core:

* Filebrowser
* Mount disk
* Load `*.prg`
* Short reset vs. long reset: Test drive led's behavior
* Stress the OSM ("unexpected" resets, opening closing "all the time" while things that change the OSM are happening in the background, etc.)
* Play with the Expansion Port settings, start a hardware CRT and an emulated CRT (there are more detailed and dedicated cartridge tests later)
* Flip joystick ports
* Save configuration: Switch off/switch, check configuration
* Save configuration: Switch the SD card while the core is running and observe how settings are not saved.
* Save configuration: Omit the config file and use a wrong config file
* CIA: Use 8521 (C64C)
* Kernal: Test all Kernal variants including Jiffy DOS.
* Audio Improvements
* About and Help
* Close Menu

#### Additional Smoke Tests

* Try to mount disk while SD card is empty
* Work with both SD cards (and switch back and forth in file-browser)
* Remove external SD card while menu and file browser are not open;
  reinsert while file browser is open
* Work with large directory trees / game libraries
* Eagle's Nest: Reset-tests: Short reset leads to main screen. Long reset
  resets the whole core (not only the C64).
* Giana Sisters: Joystick and latency
* Space Lords: Support for 4 paddles

### HDMI & VGA

All done by AmokPhaze101 on April 2025 (on R3A & R6)

#### HDMI

Test if the resolutions and frequencies are correct:

```
16:9 720p 50 Hz = 1,280 x 720 pixel
16:9 720p 60 Hz = 1,280 x 720 pixel
4:3  576p 50 Hz =   720 x 576 pixel 
5:4  576p 50 Hz =   720 x 576 pixel 
```

Test HDMI modes:

* Flicker-free: Use the [Testcase from README.md](../README.md#flicker-free-hdmi)
* DVI (no sound)
* CRT emulation
* Zoom-in

#### VGA

Switch-off "HDMI: Flicker-free" before performing the following VGA tests and
check for each VGA mode if the **OSM completely fits on the screen**:

* Standard
* Retro 15 kHz with HS/VS
* Retro 15 kHz with CSYNC

Make sure that the Retro 15 kHz tests are performed on real analog retro CRTs.

### SID

All done by AmokPhaze101 on April 2025 (on R3A & R6)

Identical to V5.1 on both R3A & R6 

* Check 6581 vs 8580 detection using the [Mathematica demo](https://csdb.dk/release/?id=11611)
* Check the 8580 filters using the [Smile to the Sky demo](https://csdb.dk/release/?id=172574)
* Check true stereo SID using the [Game of Thrones demo](https://csdb.dk/release/?id=157533)
* Use [Sidplay64](https://csdb.dk/release/?id=161475) and dedicated stereo SID files to
  test the various "Right SID port" settings: `D420.d64` and `D500.d64`

The folder [sidtests](sidtests) in this repo contains all the test files including `D420.d64` and `D500.d64`.

### Writing to `*.d64` images

All done by AmokPhaze101 on April 2025 (on R3A & R6)

Identical to Version 5.1 on both R3A & R6 - so we consider this as a success.

* Work with `Disk-Write-Test.d64` and create some files and re-load them
* Try to interrupt the saving by pressing <kbd>Reset</kbd> while the yellow light is on.
  Do this with the OSM open and also with the OSM closed. Watch if the `<Saving>` is
  being influenced by the reset attempt.
* Katakis: High score saving/loading

### C64 Emulator Test Suite V2.15

All done by AmokPhaze101 on March 2025 (on R3A & R6)

Identical to V5.1 on both R3A & R6 

As a reminder, with 5.1 on R3A we identified a difference with V5.0 and V4.0 :
This was investigated [GitHub issue #133](https://github.com/MJoergen/C64MEGA65/issues/133) and since at that time the involved change had no impact on the core behaviour, we considered it as a success.
However, later, we have identified and investigated two issue directly related to it : 
[GitHub issue #135](https://github.com/MJoergen/C64MEGA65/issues/135) 
[GitHub issue #164](https://github.com/MJoergen/C64MEGA65/issues/164).

This issue is planned to be fixed in V5.3/v6.0 as it impacts the behaviour of a few demos only.


| Status             | Detail                                      | Done by                |  Comment      
|:-------------------|---------------------------------------------|:-----------------------|:--------------
| :white_check_mark: | Disc 1: Complete                            | AmokPhaze101           |
| :white_check_mark: | Disc 2: From start to and incl. "Trap15"    | AmokPhaze101           |
| :x:                | Disc 2: "Trap16"                            | AmokPhaze101           | [GitHub issue #133](https://github.com/MJoergen/C64MEGA65/issues/133)
| :x:                | Disc 2: "Trap17"                            | AmokPhaze101           | [GitHub issue #133](https://github.com/MJoergen/C64MEGA65/issues/133) 
| :white_check_mark: | Disc 2: "Branchwrap" to  "MMU"              | AmokPhaze101           |
| :x:                | Disc 2: "CPUPort"                           | AmokPhaze101           |
| :white_check_mark: | Disc 2: "CPUTiming" to  "Cntdef"            | AmokPhaze101           |
| :x:                | Disc 2: "CIA1TA"                            | AmokPhaze101           |
| :x:                | Disc 2: "CIA1TB"                            | AmokPhaze101           |
| :x:                | Disc 3: "CIA2TA"                            | AmokPhaze101           |
| :x:                | Disc 3: "CIA2TB"                            | AmokPhaze101           |

### Dedicated REU tests

All done by AmokPhaze101 on April 2025 (on R3A & R6)

Identical to Version 5.1 on R6 & R3A - so we consider this as a success.

#### Demos

All done by AmokPhaze101 on April 2025 (on R3A & R6)

| Status             | Demo                                        | Comment
|:-------------------|---------------------------------------------|----------------------------------------------------
| :white_check_mark: | Dark Mights - Movie 32                      | [CSDB](https://csdb.dk/release/?id=5903)   be sure to enable REU : the demo will not complain if REU is disabled but won't display anything !
| :white_check_mark: | Expand by Bonzai                            | [CSDB](https://csdb.dk/release/?id=192886)
| :x:                | fREUd                                       | [CSDB](https://csdb.dk/release/?id=149560) In the part with boucing balls all the backgrounds are screwed up. Same issue on MiSTer C64_20221117.rbf. Perfectly runs on real Commodore C64 with Ultimate Cartridge.
| :white_check_mark: | Frontier                                    | [CSDB](https://csdb.dk/release/?id=120458)
| :white_check_mark: | Globe 2016                                  | [CSDB](https://csdb.dk/release/?id=152053) Takes a few minutes to be fully rendered
| :white_check_mark: | Life will never be the same Digidemo 286K_1 | [CSDB](https://csdb.dk/release/?id=3736)
| :white_check_mark: | Qi                                          | [CSDB](https://csdb.dk/release/?id=139711) if loading disk 2 does not result in demo moving forward, reload disk2 again
| :white_check_mark: | REU demo Zelda                              | [CSDB](https://csdb.dk/release/?id=68189)
| :white_check_mark: | Treu Love                                   | [CSDB](https://csdb.dk/release/?id=144105) Ensure to use this file: `TreuLove_ForReal1750Reu.d64`

#### Games

All done by AmokPhaze101 on April 2025 (on R3A & R6)

| Status             | Game                                        | Comment
|:-------------------|---------------------------------------------|----------------------------------------------------
| :white_check_mark: | Sonic The Hedgehog v1.2+5                   | [CSDB](https://csdb.dk/release/?id=212617)
| :white_check_mark: | Creatures II +9Hi - Mystic                  | [CSDB](https://csdb.dk/release/?id=41884)
| :white_check_mark: | Exterminator_1991_Audiogenic_(REU)          | [CSDB](https://csdb.dk/release/?id=168549)
| :white_check_mark: | From the West                               | [CSDB](https://csdb.dk/release/?id=185613)
| :white_check_mark: | Ski_or_Die_1990_Electronic_Arts_REU         | [CSDB](https://csdb.dk/release/?id=161436) Takes ages to load but it's ok
| :white_check_mark: | Walkerz +3                                  | [CSDB](https://csdb.dk/release/?id=43006)

### Dedicated hardware cartridge tests

All done by AmokPhaze101 on April 2025 (on R6 only)

Identical to Version 5.1 on R6 - so we consider this as a success.

| Status             | Test                                                                                                                        | Comment
|:-------------------|-----------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------
| :white_check_mark: | Using a correct core #0: Test if we can directly boot to a hardware cartridge                                               |
| :white_check_mark: | Using a correct core #0: Test if the hardware cartridge is ignored in case simulated REU or simulated cartridge is selected |
| :white_check_mark: | Test a bunch of original old game cartridges                                                                                | Tested Grid Runner, Avenger
| :white_check_mark: | Test an old Ultimax game                                                                                                    | Tested Pinball Spectacular, SeaWolves 
| :white_check_mark: | Test a bunch of new game cartridges                                                                                         | Tested A pig quest, ZetaWing, Sam's Journey, Galencia, Soul Force, Robot Jet Action, Super Bread Box  
| :white_check_mark: | Save game and load game to/from the original Sam's Journey cartridge                                                        |
| :white_check_mark: | Final Cartridge III                                                                                                         |
| :white_check_mark: | Action Replay Professional 6.0                                                                                              |
| :white_check_mark: | Power Cartridge                                                                                                             | 
| :white_check_mark: | Flash the EasyFlash **1CR** with a small (<64k) and large (>512k) game and playtest these games                             | Flashed and successfully run many small and big cartridges to EF1 "all through all" and smd versions (flashed 6 different EF1 devices)
| :white_check_mark: | Flash the EasyFlash **3** with a small (<64k) and large (>512k) game and playtest these games                               | Flashed and successfully run many small and big cartridges to 3 different EF3 devices
| :white_check_mark: | EasyFlash **3**: Test all freezers that the EF3 supports as described in [cartridges.md](../doc/cartridges.md)              | Only tested with Super Snapshot V5 and could trigger the monitor after having started a demo.
| :white_check_mark: | Kung Fu Flash                                                                                                               | Success: No workaround needed on R6 in contrast to R3A
| :grey_exclamation: | Work with GEOS and GeoRAM                                                                                                   | Not tested this time (last test: Version 5.0)
| :grey_exclamation: | Xpander 3 with Datel Midi interface, Cynth Cart 64 and Midi Keyboard                                                        | Not tested this time (last test: Version 5.1)

### Dedicated simulated cartridge tests

All done by AmokPhaze101 on April 2025 (on R3A & R6)

5 new cartridge types supported and all previously supported formats are ok on both R6 & R3A - so we consider this as a success.

| Status             | Game Name                                                                     | Cartridge Type                             | Comment
|:-------------------|:------------------------------------------------------------------------------|:-------------------------------------------|:---------------------------------------------------------------------
| :white_check_mark: | Beamrider                                                                     | 0 - generic cartridge                      |
| :white_check_mark: | Centipede                                                                     | 0 - generic cartridge                      |
| :white_check_mark: | Gridrunner                                                                    | 0 - generic cartridge                      |
| :white_check_mark: | Gyruss                                                                        | 0 - generic cartridge                      |
| :white_check_mark: | Pac-Man                                                                       | 0 - generic cartridge                      |
| :x:                | Action Replay v6.0 Professional                                               | 1 - Action Replay                          | [GitHub issue #69](https://github.com/MJoergen/C64MEGA65/issues/69)                      
| :white_check_mark: | Black Box V8                                                                  | 3 - Final Cartridge III                    |
| :x:                | Final Cartridge III                                                           | 3 - Final Cartridge III                    | [GitHub issue #71](https://github.com/MJoergen/C64MEGA65/issues/71)
| :white_check_mark: | Simon BASIC                                                                   | 4 - Simon BASIC                            |
| :white_check_mark: | Kung Fu Master                                                                | 5 - Ocean type 1                           |
| :white_check_mark: | Ghostbusters                                                                  | 5 - Ocean type 1                           |
| :white_check_mark: | Batman The Movie                                                              | 5 - Ocean type 1                           |
| :white_check_mark: | Robocop 2                                                                     | 5 - Ocean type 1                           |
| :white_check_mark: | Soul Force                                                                    | 5 - Ocean type 1                           |
| :white_check_mark: | Codemasters - Fast Food, Pro Skateboard, Pro Tennis                           | 7 - Fun Play, Power Play                   |
| :white_check_mark: | Microprose  - Soccer, Rick Dangerous & Stunt Car Racer                        | 7 - Fun Play, Power Play                   |
| :white_check_mark: | Colossus Chess, International Football & Silicon Syborgs                      | 8 - Super Games                            |
| :white_check_mark: | Vegetables Deluxe                                                             | 8 - Super Games                            |
| :white_check_mark: | Fiendish Freddy's Big Top o' Fun, Flimbo’s Quest, Klax & International Soccer | 15 - C64 Game System, System 3             |
| :white_check_mark: | Last Ninja Remix                                                              | 15 - C64 Game System, System 3             |
| :white_check_mark: | Myth - History in the Making                                                  | 15 - C64 Game System, System 3             |
| :white_check_mark: | After the War                                                                 | 17 - Dinamic                               |
| :white_check_mark: | Astro Marine Corps                                                            | 17 - Dinamic                               |
| :white_check_mark: | Narco Police                                                                  | 17 - Dinamic                               |
| :white_check_mark: | L'Abbaye Des Morts                                                            | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Archon II - Adept                                                             | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Arkanoid - Revenge of Doh                                                     | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Park Patrol                                                                   | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Super Bread Box                                                               | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Comal 80                                                                      | 21 - Comal 80                              |
| :white_check_mark: | Structured BASIC Waterloo 1984                                                | 22 - Structured Basic                      |
| :white_check_mark: | Mikro Assembler                                                               | 28 - Mikro Assembler                       |
| :white_check_mark: | A Pig Quest                                                                   | 32 - EasyFlash                             |
| :white_check_mark: | Bruce Lee II                                                                  | 32 - EasyFlash                             |
| :white_check_mark: | Monstro Giganto                                                               | 32 - EasyFlash                             |
| :white_check_mark: | Muddy Racer                                                                   | 32 - EasyFlash                             |
| :white_check_mark: | ZetaWing                                                                      | 32 - EasyFlash                             |
| :white_check_mark: | Freaky Fish DX                                                                | 60 - GMod2                                 |
| :white_check_mark: | Metal Warrior Ultra                                                           | 60 - GMod2                                 |
| :white_check_mark: | Outrage                                                                       | 60 - GMod2                                 |
| :white_check_mark: | Polar Bear                                                                    | 60 - GMod2                                 |
| :white_check_mark: | Sam's Journey                                                                 | 60 - GMod2                                 |
| :white_check_mark: | BMP data turbo 2000                                                           | 83 - BMP data turbo 2000                   |

### Demos 

All done by AmokPhaze101 on April 2025 (on R3A & R6)

Since running through all the [demos](demos.md) takes some serious
effort, we only tested 20 of the most demanding demos for this V5.2 minor release. 

| Group                                                                                                            | Year      | Demo                                                                  | Download                                                  | Instructions                                                                                                                                        | V4.0 status        | V5.0 status        | V5.1 status        | V5.2 status        | Issue description                                                                                                                                                                                                                                                                                                                                                                                                                                                    |Comment                                                        
|:-----------------------------------------------------------------------------------------------------------------|:----------|:----------------------------------------------------------------------|:----------------------------------------------------------|:----------------------------------------------------------------------------------------------------------------------------------------------------|:-------------------|:-------------------|:-------------------|:-------------------|:---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|:--------------------------------------------------------------
| Arise                                                                                                            | 2022      | E2IRA                                                                 | [Download on csdb.dk](https://csdb.dk/release/?id=218343) | Use [Use this specific version](https://csdb.dk/release/download.php?id=269249)                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |                                                               
| Arise                                                                                                            | 2024      | 3SIRA                                                                 | [Download on csdb.dk](https://csdb.dk/release/?id=245148) |                                                                                                                                                     |                    |                    |                    | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |                                                               
| Bonzai                                                                                                           | 2021      | Bromance                                                              | [Download on csdb.dk](https://csdb.dk/release/?id=205526) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Bonzai                                                                                                           | 2022      | All Hallows' Eve (coop demo)                                          | [Download on csdb.dk](https://csdb.dk/release/?id=225023) | Requires joystick in port 2 to play the game at the end.                                                                                            | :x:                | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Booze Design                                                                                                     | 2008      | Edge of Disgrace                                                      | [Download on csdb.dk](https://csdb.dk/release/?id=72550)  |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |  there are glitches but observables on both core and true c64. 
| Booze Design                                                                                                     | 2008      | Codeboys & Endians                                                    | [Download on csdb.dk](https://csdb.dk/release/?id=249805) |                                                                                                                                                     |                    |                    |                    | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |  there are glitches but observables on both core and true c64. 
| Censor Design                                                                                                    | 2015      | ComaLand 100%                                                         | [Download on csdb.dk](https://csdb.dk/release/?id=139278) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |  there are glitches but observables on both core and true c64 
| Censor Design                                                                                                    | 2023      | Wonderland XIV                                                        | [Download on csdb.dk](https://csdb.dk/release/?id=232980) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Censor Design                                                                                                    | 2024      | What is the matrix 2                                                  | [Download on csdb.dk](https://csdb.dk/release/?id=247796) |                                                                                                                                                     |                    |                    |                    | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Censor Design, Fairlight, Offence                                                                                | 2018      | We come in Peace (coop demo)                                          | [Download on csdb.dk](https://csdb.dk/release/?id=163427) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Fairlight                                                                                                        | 2024      | 13:37                                                                 | [Download on csdb.dk](https://csdb.dk/release/?id=242855) |                                                                                                                                                     |                    |                    | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Fairlight                                                                                                        | 2024      | The Demo Coder                                                        | [Download on csdb.dk](https://csdb.dk/release/?id=247776) |                                                                                                                                                     |                    |                    |                    | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Genesis Project                                                                                                  | 2020      | Memento Mori                                                          | [Download on csdb.dk](https://csdb.dk/release/?id=195841) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Genesis Project                                                                                                  | 2023      | No Bounds                                                             | [Download on csdb.dk](https://csdb.dk/release/?id=232957) |                                                                                                                                                     |                    | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Kryo                                                                                                             | 2025      | Nine                                                                  | [Download on csdb.dk](https://csdb.dk/release/?id=249713) |                                                                                                                                                     |                    |                    |                    | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Lethargy                                                                                                         | 2020      | Gamertro                                                              | [Download on csdb.dk](https://csdb.dk/release/?id=195843) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Lft                                                                                                              | 2016      | Lunatico                                                              | [Download on csdb.dk](https://csdb.dk/release/?id=151273) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Nah-Kolor                                                                                                        | 2024      | Multiverse 100%                                                       | [Download on csdb.dk](https://csdb.dk/release/?id=242830) |                                                                                                                                                     |                    |                    | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |  there are glitches but observables on both core and true c64                                                                
| Performers                                                                                                       | 2018      | C=BIT18                                                               | [Download on csdb.dk](https://csdb.dk/release/?id=170950) |                                                                                                                                                     | :white_check_mark: | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               
| Performers                                                                                                       | 2023      | Next Level                                                            | [Download on csdb.dk](https://csdb.dk/release/?id=232976) |                                                                                                                                                     |                    | :white_check_mark: | :white_check_mark: | :white_check_mark: |                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |                                                               

Version 5.1 - June 28, 2024
---------------------------

| Status                 | Test                                                 | Done by                | Date              
|:-----------------------|------------------------------------------------------|:-----------------------|:--------------------------
| :white_check_mark:     | Basic regression tests: Main menu                    | AmokPhaze101           | 6/25/24
| :white_check_mark:     | Basic regression tests: Additional Smoke Tests       | AmokPhaze101           | 6/25/24
| :white_check_mark:     | HDMI & VGA                                           | AmokPhaze101           | 6/25/24
| :white_check_mark:     | SID                                                  | AmokPhaze101           | 6/25/24
| :white_check_mark:     | C64 Emulator Test Suite V2.15                        | AmokPhaze101           | 6/25/24
| :white_check_mark:     | [Demos](demos.md)                                    | AmokPhaze101           | 6/25/24
| :white_check_mark:     | Writing to `*.d64` images                            | AmokPhaze101           | 6/25/24
| :white_check_mark:     | GEOS: REU (sim), GeoRAM (HW), mouse, disk write test | AmokPhaze101           | 6/25/24
| :white_check_mark:     | PLA Test                                             | AmokPhaze101           | 6/25/24
| :white_check_mark:     | Dedicated REU tests                                  | AmokPhaze101           | 6/25/24
| :white_check_mark:     | Dedicated hardware cartridge tests                   | AmokPhaze101           | 6/25/24
| :white_check_mark:     | Dedicated simulated cartridge tests                  | AmokPhaze101           | 6/25/24

### Basic regression tests

All done by AmokPhaze101 on June 2024 (on R3A & R6)

#### Main menu

Work with the main menu and run software that allows to test the following and make sure that
you have a JTAG connection and an **active serial terminal** to observe the debug output of the core:

* Filebrowser
* Mount disk
* Load `*.prg`
* Short reset vs. long reset: Test drive led's behavior
* Stress the OSM ("unexpected" resets, opening closing "all the time" while things that change the OSM are happening in the background, etc.)
* Play with the Expansion Port settings, start a hardware CRT and an emulated CRT (there are more detailed and dedicated cartridge tests later)
* Flip joystick ports
* Save configuration: Switch off/switch, check configuration
* Save configuration: Switch the SD card while the core is running and observe how settings are not saved.
* Save configuration: Omit the config file and use a wrong config file
* CIA: Use 8521 (C64C)
* Kernal: Test all Kernal variants including Jiffy DOS.
* Audio Improvements
* About and Help
* Close Menu

#### Additional Smoke Tests

* Try to mount disk while SD card is empty
* Work with both SD cards (and switch back and forth in file-browser)
* Remove external SD card while menu and file browser are not open;
  reinsert while file browser is open
* Work with large directory trees / game libraries
* Eagle's Nest: Reset-tests: Short reset leads to main screen. Long reset
  resets the whole core (not only the C64).
* Giana Sisters: Joystick and latency
* Space Lords: Support for 4 paddles

### HDMI & VGA

All done by AmokPhaze101 on June 2024 (on R3A & R6)

#### HDMI

Test if the resolutions and frequencies are correct:

```
16:9 720p 50 Hz = 1,280 x 720 pixel
16:9 720p 60 Hz = 1,280 x 720 pixel
4:3  576p 50 Hz =   720 x 576 pixel 
5:4  576p 50 Hz =   720 x 576 pixel 
```

Test HDMI modes:

* Flicker-free: Use the [Testcase from README.md](../README.md#flicker-free-hdmi)
* DVI (no sound)
* CRT emulation
* Zoom-in

#### VGA

Switch-off "HDMI: Flicker-free" before performing the following VGA tests and
check for each VGA mode if the **OSM completely fits on the screen**:

* Standard
* Retro 15 kHz with HS/VS
* Retro 15 kHz with CSYNC

Make sure that the Retro 15 kHz tests are performed on real analog retro CRTs.

### SID

All done by AmokPhaze101 on June 2024 (on R3A & R6)

Identical to Version 5.0 on R3A - so we consider this as a success.

* Check 6581 vs 8580 detection using the [Mathematica demo](https://csdb.dk/release/?id=11611)
* Check the 8580 filters using the [Smile to the Sky demo](https://csdb.dk/release/?id=172574)
* Check true stereo SID using the [Game of Thrones demo](https://csdb.dk/release/?id=157533)
* Use [Sidplay64](https://csdb.dk/release/?id=161475) and dedicated stereo SID files to
  test the various "Right SID port" settings: `D420.d64` and `D500.d64`

The folder [sidtests](sidtests) in this repo contains all the test files including `D420.d64` and `D500.d64`.

### Writing to `*.d64` images

All done by AmokPhaze101 on June 2024 (on R3A & R6)

Identical to Version 5.0 on R3A - so we consider this as a success.

* Work with `Disk-Write-Test.d64` and create some files and re-load them
* Try to interrupt the saving by pressing <kbd>Reset</kbd> while the yellow light is on.
  Do this with the OSM open and also with the OSM closed. Watch if the `<Saving>` is
  being influenced by the reset attempt.
* Katakis: High score saving/loading

### C64 Emulator Test Suite V2.15

All done by AmokPhaze101 on June 2024 (on R3A & R6)

Different from V5.0 and V4.0 on R3A  - However this was investigated [GitHub issue #133](https://github.com/MJoergen/C64MEGA65/issues/133) and since the involved change has no impact on the core behaviour, we consider this as a success.

| Status             | Detail                                      | Done by                |  Comment      
|:-------------------|---------------------------------------------|:-----------------------|:--------------
| :white_check_mark: | Disc 1: Complete                            | AmokPhaze101           |
| :white_check_mark: | Disc 2: From start to and incl. "Trap15"    | AmokPhaze101           |
| :x:                | Disc 2: "Trap16"                            | AmokPhaze101           | [GitHub issue #133](https://github.com/MJoergen/C64MEGA65/issues/133)
| :x:                | Disc 2: "Trap17"                            | AmokPhaze101           | [GitHub issue #133](https://github.com/MJoergen/C64MEGA65/issues/133) 
| :white_check_mark: | Disc 2: "Branchwrap" to  "MMU"              | AmokPhaze101           |
| :x:                | Disc 2: "CPUPort"                           | AmokPhaze101           |
| :white_check_mark: | Disc 2: "CPUTiming" to  "Cntdef"            | AmokPhaze101           |
| :x:                | Disc 2: "CIA1TA"                            | AmokPhaze101           |
| :x:                | Disc 2: "CIA1TB"                            | AmokPhaze101           |
| :x:                | Disc 3: "CIA2TA"                            | AmokPhaze101           |
| :x:                | Disc 3: "CIA2TB"                            | AmokPhaze101           |

### Dedicated REU tests

All done by AmokPhaze101 on June 2024 (on R3A & R6)

Identical to Version 5.0 on R3A - so we consider this as a success.

#### Demos

All done by AmokPhaze101 on June 2024 (on R3A & R6)

| Status             | Demo                                        | Comment
|:-------------------|---------------------------------------------|----------------------------------------------------
| :white_check_mark: | Dark Mights - Movie 32                      | [CSDB](https://csdb.dk/release/?id=5903)
| :white_check_mark: | Expand by Bonzai                            | [CSDB](https://csdb.dk/release/?id=192886)
| :x:                | fREUd                                       | [CSDB](https://csdb.dk/release/?id=149560) In the part with boucing balls all the backgrounds are screwed up. Same issue on MiSTer C64_20221117.rbf. Perfectly runs on real Commodore C64 with Ultimate Cartridge.
| :white_check_mark: | Frontier                                    | [CSDB](https://csdb.dk/release/?id=120458)
| :white_check_mark: | Globe 2016                                  | [CSDB](https://csdb.dk/release/?id=152053) Takes a few minutes to be fully rendered
| :white_check_mark: | Life will never be the same Digidemo 286K_1 | [CSDB](https://csdb.dk/release/?id=3736)
| :white_check_mark: | Qi                                          | [CSDB](https://csdb.dk/release/?id=139711)
| :white_check_mark: | REU demo Zelda                              | [CSDB](https://csdb.dk/release/?id=68189)
| :white_check_mark: | Treu Love                                   | [CSDB](https://csdb.dk/release/?id=144105) Ensure to use this file: `TreuLove_ForReal1750Reu.d64`

#### Games

All done by AmokPhaze101 on June 2024 (on R3A & R6)

| Status             | Game                                        | Comment
|:-------------------|---------------------------------------------|----------------------------------------------------
| :white_check_mark: | Sonic The Hedgehog v1.2+5                   | [CSDB](https://csdb.dk/release/?id=212617)
| :white_check_mark: | Creatures II +9Hi - Mystic                  | [CSDB](https://csdb.dk/release/?id=41884)
| :white_check_mark: | Exterminator_1991_Audiogenic_(REU)          | [CSDB](https://csdb.dk/release/?id=168549)
| :white_check_mark: | From the West                               | [CSDB](https://csdb.dk/release/?id=185613)
| :white_check_mark: | Ski_or_Die_1990_Electronic_Arts_REU         | [CSDB](https://csdb.dk/release/?id=161436) Takes ages to load but it's ok
| :white_check_mark: | Walkerz +3                                  | [CSDB](https://csdb.dk/release/?id=43006)

### Dedicated hardware cartridge tests

All done by AmokPhaze101 on June 2024 (on R6 only)

Better than Version 5.0 on R3A - so we consider this as a success.

| Status             | Test                                                                                                                        | Comment
|:-------------------|-----------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------
| :white_check_mark: | Using a correct core #0: Test if we can directly boot to a hardware cartridge                                               |
| :white_check_mark: | Using a correct core #0: Test if the hardware cartridge is ignored in case simulated REU or simulated cartridge is selected |
| :white_check_mark: | Test a bunch of original old game cartridges                                                                                | Tested Grid Runner, Avenger
| :white_check_mark: | Test an old Ultimax game                                                                                                    | Tested Pinball Spectacular, SeaWolves 
| :white_check_mark: | Test a bunch of new game cartridges                                                                                         | Tested ZetaWing, Sam's Journey, Galencia, Soul Force, Robot Jet Action, Super Bread Box  
| :white_check_mark: | Save game and load game to/from the original Sam's Journey cartridge                                                        |
| :grey_exclamation: | Final Cartridge III                                                                                                         | Not tested this time (last test: Version 5.0)  
| :grey_exclamation: | Action Replay Professional 6.0                                                                                              | Not tested this time (last test: Version 5.0)
| :white_check_mark: | Power Cartridge                                                                                                             |
| :white_check_mark: | Flash the EasyFlash **1CR** with a small (<64k) and large (>512k) game and playtest these games                             |
| :white_check_mark: | Flash the EasyFlash **3** with a small (<64k) and large (>512k) game and playtest these games                               |
| :white_check_mark: | EasyFlash **3**: Test all freezers that the EF3 supports as described in [cartridges.md](../doc/cartridges.md)              | 
| :white_check_mark: | Kung Fu Flash                                                                                                               | Success: No workaround needed on R6 in contrast to R3A
| :grey_exclamation: | Work with GEOS and GeoRAM                                                                                                   | Not tested this time (last test: Version 5.0)
| :white_check_mark: | Xpander 3 with Datel Midi interface, Cynth Cart 64 and Midi Keyboard                                                        |

### Dedicated simulated cartridge tests

All done by AmokPhaze101 on June 2024 (on R3A & R6)

Identical to Version 5.0 on R3A - so we consider this as a success.

| Status             | Game Name                                                                     | Cartridge Type                             | Comment
|:-------------------|:------------------------------------------------------------------------------|:-------------------------------------------|:---------------------------------------------------------------------
| :white_check_mark: | Beamrider                                                                     | 0 - generic cartridge                      |
| :white_check_mark: | Centipede                                                                     | 0 - generic cartridge                      |
| :white_check_mark: | Gridrunner                                                                    | 0 - generic cartridge                      |
| :white_check_mark: | Gyruss                                                                        | 0 - generic cartridge                      |
| :white_check_mark: | Pac-Man                                                                       | 0 - generic cartridge                      |
| :x:                | Action Replay v6.0 Professional                                               | 1 - Action Replay                          | [GitHub issue #69](https://github.com/MJoergen/C64MEGA65/issues/69)                      
| :x:                | Black Box V8                                                                  | 3 - Final Cartridge III                    |
| :x:                | Final Cartridge III                                                           | 3 - Final Cartridge III                    | [GitHub issue #71](https://github.com/MJoergen/C64MEGA65/issues/71)
| :white_check_mark: | Kung Fu Master                                                                | 5 - Ocean type 1                           |
| :white_check_mark: | Ghostbusters                                                                  | 5 - Ocean type 1                           |
| :white_check_mark: | Batman The Movie                                                              | 5 - Ocean type 1                           |
| :white_check_mark: | Robocop 2                                                                     | 5 - Ocean type 1                           |
| :white_check_mark: | Soul Force                                                                    | 5 - Ocean type 1                           |
| :white_check_mark: | Codemasters - Fast Food, Pro Skateboard, Pro Tennis                           | 7 - Fun Play, Power Play                   |
| :white_check_mark: | Microprose  - Soccer, Rick Dangerous & Stunt Car Racer                        | 7 - Fun Play, Power Play                   |
| :white_check_mark: | Colossus Chess, International Football & Silicon Syborgs                      | 8 - Super Games                            |
| :white_check_mark: | Vegetables Deluxe                                                             | 8 - Super Games                            |
| :white_check_mark: | Fiendish Freddy's Big Top o' Fun, Flimbo’s Quest, Klax & International Soccer | 15 - C64 Game System, System 3             |
| :white_check_mark: | Last Ninja Remix                                                              | 15 - C64 Game System, System 3             |
| :white_check_mark: | Myth - History in the Making                                                  | 15 - C64 Game System, System 3             |
| :white_check_mark: | After the War                                                                 | 17 - Dinamic                               |
| :white_check_mark: | Astro Marine Corps                                                            | 17 - Dinamic                               |
| :white_check_mark: | Narco Police                                                                  | 17 - Dinamic                               |
| :white_check_mark: | L'Abbaye Des Morts                                                            | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Archon II - Adept                                                             | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Arkanoid - Revenge of Doh                                                     | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Park Patrol                                                                   | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Super Bread Box                                                               | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | A Pig Quest                                                                   | 32 - EasyFlash                             |
| :white_check_mark: | Bruce Lee II                                                                  | 32 - EasyFlash                             |
| :white_check_mark: | Monstro Giganto                                                               | 32 - EasyFlash                             |
| :white_check_mark: | Muddy Racer                                                                   | 32 - EasyFlash                             |
| :white_check_mark: | ZetaWing                                                                      | 32 - EasyFlash                             |
| :white_check_mark: | Freaky Fish DX                                                                | 60 - GMod2                                 |
| :white_check_mark: | Metal Warrior Ultra                                                           | 60 - GMod2                                 |
| :white_check_mark: | Outrage                                                                       | 60 - GMod2                                 |
| :white_check_mark: | Polar Bear                                                                    | 60 - GMod2                                 |
| :white_check_mark: | Sam's Journey                                                                 | 60 - GMod2                                 |

Version 5 - June 23, 2023
-------------------------

| Status                 | Test                                                 | Done by                | Date              
|:-----------------------|------------------------------------------------------|:-----------------------|:--------------------------
| :white_check_mark:     | Basic regression tests: Main menu                    | AmokPhaze101           | 6/4/23
| :bangbang:             | Basic regression tests: Additional Smoke Tests       | sy2002                 | 6/19/23
| :white_check_mark:     | HDMI & VGA                                           | AmokPhaze101           | 6/3/23
| :white_check_mark:     | SID                                                  | AmokPhaze101           | 6/3/23
| :white_check_mark:     | C64 Emulator Test Suite V2.15                        | AmokPhaze101           | 6/4/23
| :white_check_mark:     | [Demos](demos.md)                                    | AmokPhaze101           | 6/19/23
| :white_check_mark:     | Writing to `*.d64` images                            | sy2002                 | 6/19/23
| :white_check_mark:     | GEOS: REU (sim), GeoRAM (HW), mouse, disk write test | sy2002                 | 6/19/23
| :white_check_mark:     | PLA Test                                             | sy2002                 | 6/19/23
| :white_check_mark:     | Dedicated REU tests                                  | AmokPhaze101           | 6/3/23
| :white_check_mark:     | Dedicated hardware cartridge tests                   | sy2002                 | 6/19/23
| :white_check_mark:     | Dedicated simulated cartridge tests                  | AmokPhaze101           | 6/7/23

### Basic regression tests

#### Main menu

Work with the main menu and run software that allows to test the following and make sure that
you have a JTAG connection and an **active serial terminal** to observe the debug output of the core:

* Filebrowser
* Mount disk
* Load `*.prg`
* Short reset vs. long reset: Test drive led's behavior
* Stress the OSM ("unexpected" resets, opening closing "all the time" while things that change the OSM are happening in the background, etc.)
* Play with the Expansion Port settings, start a hardware CRT and an emulated CRT (there are more detailed and dedicated cartridge tests later)
* Flip joystick ports
* Save configuration: Switch off/switch, check configuration
* Save configuration: Switch the SD card while the core is running and observe how settings are not saved.
* Save configuration: Omit the config file and use a wrong config file
* CIA: Use 8521 (C64C)
* Kernal: Test all Kernal variants including Jiffy DOS.
* Audio Improvements
* About and Help
* Close Menu

#### Additional Smoke Tests

* Try to mount disk while SD card is empty
* Work with both SD cards (and switch back and forth in file-browser)
* Remove external SD card while menu and file browser are not open;
  reinsert while file browser is open
* Work with large directory trees / game libraries
* Eagle's Nest: Reset-tests: Short reset leads to main screen. Long reset
  resets the whole core (not only the C64).
* Giana Sisters: Joystick and latency
* Space Lords: Support for 4 paddles

##### Regression

:bangbang: Long reset does not reset Eagle's Nest any more: [GitHub issue #79](https://github.com/MJoergen/C64MEGA65/issues/79)

### HDMI & VGA

#### HDMI

Test if the resolutions and frequencies are correct:

```
16:9 720p 50 Hz = 1,280 x 720 pixel
16:9 720p 60 Hz = 1,280 x 720 pixel
4:3  576p 50 Hz =   720 x 576 pixel
5:4  576p 50 Hz =   720 x 576 pixel
```

Test HDMI modes:

* Flicker-free: Use the [Testcase from README.md](../README.md#flicker-free-hdmi)
* DVI (no sound)
* CRT emulation
* Zoom-in

#### VGA

Switch-off "HDMI: Flicker-free" before performing the following VGA tests and
check for each VGA mode if the **OSM completely fits on the screen**:

* Standard
* Retro 15 kHz with HS/VS
* Retro 15 kHz with CSYNC

Make sure that the Retro 15 kHz tests are performed on real analog retro CRTs.

### SID

* Check 6581 vs 8580 detection using the [Mathematica demo](https://csdb.dk/release/?id=11611)
* Check the 8580 filters using the [Smile to the Sky demo](https://csdb.dk/release/?id=172574)
* Check true stereo SID using the [Game of Thrones demo](https://csdb.dk/release/?id=157533)
* Use [Sidplay64](https://csdb.dk/release/?id=161475) and dedicated stereo SID files to
  test the various "Right SID port" settings: `D420.d64` and `D500.d64`

The folder [sidtests](sidtests) in this repo contains all the test files including `D420.d64` and `D500.d64`.

### Writing to `*.d64` images

* Work with `Disk-Write-Test.d64` and create some files and re-load them
* Try to interrupt the saving by pressing <kbd>Reset</kbd> while the yellow light is on.
  Do this with the OSM open and also with the OSM closed. Watch if the `<Saving>` is
  being influenced by the reset attempt.
* Katakis: High score saving/loading

### C64 Emulator Test Suite V2.15

Identical to Version 4 - so we consider this as a success.

| Status             | Detail                                      | Done by                | Date              
|:-------------------|---------------------------------------------|:-----------------------|:--------------------------
| :white_check_mark: | Disc 1: Complete                            | AmokPhaze101           | 06/04/23
| :white_check_mark: | Disc 2: From start to and incl. "Trap16"    | AmokPhaze101           | 06/04/23
| :x:                | Disc 2: "Trap17"                            | AmokPhaze101           | 06/04/23
| :white_check_mark: | Disc 2: "Branchwrap" to  "MMU"              | AmokPhaze101           | 06/04/23
| :x:                | Disc 2: "CPUPort"                           | AmokPhaze101           | 06/04/23
| :white_check_mark: | Disc 2: "CPUTiming" to  "Cntdef"            | AmokPhaze101           | 06/04/23
| :x:                | Disc 2: "CIA1TA"                            | AmokPhaze101           | 06/04/23
| :x:                | Disc 2: "CIA1TB"                            | AmokPhaze101           | 06/04/23
| :x:                | Disc 3: "CIA2TA"                            | AmokPhaze101           | 06/04/23
| :x:                | Disc 3: "CIA2TB"                            | AmokPhaze101           | 06/04/23

### Dedicated REU tests

All done by AmokPhaze101 on 6/3/23

#### Demos

| Status             | Demo                                        | Comment
|:-------------------|---------------------------------------------|----------------------------------------------------
| :white_check_mark: | Dark Mights - Movie 32                      | [CSDB](https://csdb.dk/release/?id=5903)
| :white_check_mark: | Expand by Bonzai                            | [CSDB](https://csdb.dk/release/?id=192886)
| :x:                | fREUd                                       | [CSDB](https://csdb.dk/release/?id=149560) In the part with boucing balls all the backgrounds are screwed up. Same issue on MiSTer C64_20221117.rbf. Perfectly runs on real Commodore C64 with Ultimate Cartridge.
| :white_check_mark: | Frontier                                    | [CSDB](https://csdb.dk/release/?id=120458)
| :white_check_mark: | Globe 2016                                  | [CSDB](https://csdb.dk/release/?id=152053) Takes a few minutes to be fully rendered
| :white_check_mark: | Life will never be the same Digidemo 286K_1 | [CSDB](https://csdb.dk/release/?id=3736)
| :white_check_mark: | Qi                                          | [CSDB](https://csdb.dk/release/?id=139711)
| :white_check_mark: | REU demo Zelda                              | [CSDB](https://csdb.dk/release/?id=68189)
| :white_check_mark: | Treu Love                                   | [CSDB](https://csdb.dk/release/?id=144105) Ensure to use this file: `TreuLove_ForReal1750Reu.d64`

#### Games

| Status             | Game                                        | Comment
|:-------------------|---------------------------------------------|----------------------------------------------------
| :white_check_mark: | Sonic The Hedgehog v1.2+5                   | [CSDB](https://csdb.dk/release/?id=212617)
| :white_check_mark: | Creatures II +9Hi - Mystic                  | [CSDB](https://csdb.dk/release/?id=41884)
| :white_check_mark: | Exterminator_1991_Audiogenic_(REU)          | [CSDB](https://csdb.dk/release/?id=168549)
| :white_check_mark: | From the West                               | [CSDB](https://csdb.dk/release/?id=185613)
| :white_check_mark: | Ski_or_Die_1990_Electronic_Arts_REU         | [CSDB](https://csdb.dk/release/?id=161436) Takes ages to load but it's ok
| :white_check_mark: | Walkerz +3                                  | [CSDB](https://csdb.dk/release/?id=43006)

### Dedicated hardware cartridge tests

All done by sy2002 on 6/19/23

| Status             | Test                                                                                                                        | Comment
|:-------------------|-----------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------
| :white_check_mark: | Using a correct core #0: Test if we can directly boot to a hardware cartridge                                               |
| :white_check_mark: | Using a correct core #0: Test if the hardware cartridge is ignored in case simulated REU or simulated cartridge is selected |
| :white_check_mark: | Test a bunch of original old game cartridges                                                                                | Tested Last Ninja Remix, Super Games, Wizard of Wor
| :white_check_mark: | Test an old Ultimax game                                                                                                    | Tested Pinball Spectacular
| :white_check_mark: | Test a bunch of new game cartridges                                                                                         | Tested Muddy Racers, Sam's Journey, Soul Force, The Curse of Rabenstein, Wormhole
| :white_check_mark: | Save game and load game to/from the original Sam's Journey cartridge                                                        |
| :white_check_mark: | Final Cartridge III                                                                                                         | [Works with workarounds](../doc/cartridges.md#final-cartridge-iii)
| :white_check_mark: | Action Replay Professional 6.0                                                                                              |
| :white_check_mark: | Power Cartridge                                                                                                             |
| :white_check_mark: | Flash the EasyFlash **1CR** with a small (<64k) and large (>512k) game and playtest these games                             |
| :white_check_mark: | Flash the EasyFlash **3** with a small (<64k) and large (>512k) game and playtest these games                               |
| :white_check_mark: | EasyFlash **3**: Test all freezers that the EF3 supports as described in [cartridges.md](../doc/cartridges.md)              |
| :white_check_mark: | Kung Fu Flash using the workaround described in [cartridges.md](../doc/cartridges.md)                                       |
| :white_check_mark: | Work with GEOS and GeoRAM                                                                                                   |

### Dedicated simulated cartridge tests

All done by AmokPhaze101 on 6/7/23

| Status             | Game Name                                                                     | Cartridge Type                             | Comment
|:-------------------|:------------------------------------------------------------------------------|:-------------------------------------------|:---------------------------------------------------------------------
| :white_check_mark: | Beamrider                                                                     | 0 - generic cartridge                      |
| :white_check_mark: | Centipede                                                                     | 0 - generic cartridge                      |
| :white_check_mark: | Gridrunner                                                                    | 0 - generic cartridge                      |
| :white_check_mark: | Gyruss                                                                        | 0 - generic cartridge                      |
| :white_check_mark: | Pac-Man                                                                       | 0 - generic cartridge                      |
| :x:                | Action Replay v6.0 Professional                                               | 1 - Action Replay                          | [GitHub issue #69](https://github.com/MJoergen/C64MEGA65/issues/69)                      
| :x:                | Black Box V8                                                                  | 3 - Final Cartridge III                    |
| :x:                | Final Cartridge III                                                           | 3 - Final Cartridge III                    | [GitHub issue #71](https://github.com/MJoergen/C64MEGA65/issues/71)
| :white_check_mark: | Kung Fu Master                                                                | 5 - Ocean type 1                           |
| :white_check_mark: | Ghostbusters                                                                  | 5 - Ocean type 1                           |
| :white_check_mark: | Batman The Movie                                                              | 5 - Ocean type 1                           |
| :white_check_mark: | Robocop 2                                                                     | 5 - Ocean type 1                           |
| :white_check_mark: | Soul Force                                                                    | 5 - Ocean type 1                           |
| :white_check_mark: | Codemasters - Fast Food, Pro Skateboard, Pro Tennis                           | 7 - Fun Play, Power Play                   |
| :white_check_mark: | Microprose  - Soccer, Rick Dangerous & Stunt Car Racer                        | 7 - Fun Play, Power Play                   |
| :white_check_mark: | Colossus Chess, International Football & Silicon Syborgs                      | 8 - Super Games                            |
| :white_check_mark: | Vegetables Deluxe                                                             | 8 - Super Games                            |
| :white_check_mark: | Fiendish Freddy's Big Top o' Fun, Flimbo’s Quest, Klax & International Soccer | 15 - C64 Game System, System 3             |
| :white_check_mark: | Last Ninja Remix                                                              | 15 - C64 Game System, System 3             |
| :white_check_mark: | Myth - History in the Making                                                  | 15 - C64 Game System, System 3             |
| :white_check_mark: | After the War                                                                 | 17 - Dinamic                               |
| :white_check_mark: | Astro Marine Corps                                                            | 17 - Dinamic                               |
| :white_check_mark: | Narco Police                                                                  | 17 - Dinamic                               |
| :white_check_mark: | L'Abbaye Des Morts                                                            | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Archon II - Adept                                                             | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Arkanoid - Revenge of Doh                                                     | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Park Patrol                                                                   | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | Super Bread Box                                                               | 19 - Magic Desk, Domark, HES Australia     |
| :white_check_mark: | A Pig Quest                                                                   | 32 - EasyFlash                             |
| :white_check_mark: | Bruce Lee II                                                                  | 32 - EasyFlash                             |
| :white_check_mark: | Monstro Giganto                                                               | 32 - EasyFlash                             |
| :white_check_mark: | Muddy Racer                                                                   | 32 - EasyFlash                             |
| :white_check_mark: | ZetaWing                                                                      | 32 - EasyFlash                             |
| :white_check_mark: | Freaky Fish DX                                                                | 60 - GMod2                                 |
| :white_check_mark: | Metal Warrior Ultra                                                           | 60 - GMod2                                 |
| :white_check_mark: | Outrage                                                                       | 60 - GMod2                                 |
| :white_check_mark: | Polar Bear                                                                    | 60 - GMod2                                 |
| :white_check_mark: | Sam's Journey                                                                 | 60 - GMod2                                 |

Additional tests of [cartridge releases](carts.md) have been performed by AmokPhaze101 in May 2023.

Version 4 - November 25, 2022
-----------------------------

| Status             | Test                                        | Done by                | Date              
|:-------------------|---------------------------------------------|:-----------------------|:--------------------------
| :white_check_mark: | Basic regression tests                      | sy2002                 | 11/24/22
| :white_check_mark: | C64 Emulator Test Suite V2.15               | sy2002                 | 11/19/22
| :white_check_mark: | [Demos](demos.md)                           | AmokPhaze101           | October & November 2022
| :white_check_mark: | Disk-Write-Test.d64                         | sy2002                 | 11/24/22
| :white_check_mark: | Dedicated REU tests                         | AmokPhaze101           | 11/19/22
| :white_check_mark: | GEOS: REU, mouse, disk write test           | sy2002                 | 11/24/22

### How to interpret the test results

We consider the pattern of success (:white_check_mark:) and failure (:x:) in
the [Demos](demos.md), the C64 Emulator Test suite and the dedicated REU tests
(scroll down, see below) as the baseline for Version 4 and therefore as
"success". Future versions must deliver the same - or better.

### Basic regression tests

#### Main menu

Work with the main menu and run software that allows to test the following:

* Mount disk
* Filebrowser
* Save configuration, switch off/switch, check configuration
* Flip joystick ports
* SID: 6581 and 8580
* REU: 1750 with 512KB
* HDMI: CRT emulation
* HDMI: Zoom-in
* HDMI: 16:9 50 Hz
* HDMI: 16:9 60 Hz
* HDMI:  4:3 50 Hz
* HDMI:  5:4 50 Hz
* HDMI: Flicker-free
* HDMI: DVI (no sound)
* VGA: Retro 15Khz RGB
* CIA: Use 8521 (C64C)
* Audio Improvements
* About and Help
* Close Menu

#### Additional Smoke Tests

* Try to mount disk while SD card is empty
* Work with both SD cards (and switch back and forth in file-browser)
* Remove external SD card while menu and file browser are not open;
  reinsert while file browser is open
* Work with large directory trees / game libraries
* Eagle's Nest: Reset-tests: Short reset leads to main screen. Long reset
  resets the whole core (not only the C64).
* Giana Sisters: Scrolling while flicker-free is ON/OFF, joystick, latency
* Katakis: High score saving/loading
* Smile to the Sky (demo): SID 8580 filters
* Sonic the Hedgehog: REU
* Space Lords: Support for 4 paddles

### C64 Emulator Test Suite V2.15

Tested with 6526 CIA. We consider the following test pattern, i.e. "Disc 1
Complete" and Disc 2 "everything works but the below-mentioned exceptions" as
"success" and our baseline for Release 4.

| Status             | Detail                                      | Done by                | Date              
|:-------------------|---------------------------------------------|:-----------------------|:--------------------------
| :white_check_mark: | Disc 1: Complete                            | sy2002                 | 11/19/22
| :white_check_mark: | Disc 2: From start to and incl. "Trap16"    | sy2002                 | 11/19/22
| :x:                | Disc 2: "Trap17"                            | sy2002                 | 11/19/22
| :white_check_mark: | Disc 2: "Branchwrap" to  "MMU"              | sy2002                 | 11/19/22
| :x:                | Disc 2: "CPUPort"                           | sy2002                 | 11/19/22
| :white_check_mark: | Disc 2: "CPUTiming" to  "Cntdef"            | sy2002                 | 11/19/22
| :x:                | Disc 2: "CIA1TA"                            | sy2002                 | 11/19/22
| :x:                | Disc 2: "CIA1TB"                            | sy2002                 | 11/19/22
| :x:                | Disc 3: "CIA2TA"                            | sy2002                 | 11/19/22
| :x:                | Disc 3: "CIA2TB"                            | sy2002                 | 11/19/22

### Dedicated REU tests

All done by AmokPhaze101 on 11/19/22

#### Demos

| Status             | Demo                                        | Comment
|:-------------------|---------------------------------------------|:---------------------------------------------------
| :white_check_mark: | Dark Mights - Movie 32                      | 
| :white_check_mark: | Expand by Bonzai                            | 
| :x:                | fREUd                                       | In the part with boucing balls all the backgrounds are screwed up. Same issue on MiSTer C64_20221117.rbf. Perfectly runs on real Commodore C64 with Ultimate Cartridge.
| :white_check_mark: | Globe 2016                                  | Wait 7 minutes before rendering starts
| :white_check_mark: | Life will never be the same Digidemo 286K_1 | Press SPACE after having swapped disk
| :white_check_mark: | Qi                                          | 
| :white_check_mark: | REU demo Zelda                              | Just scroll the map with joystick in port 2
| :white_check_mark: | Treu Love                                   | OK but not 100%: In the main first scroller sprites have horizontal white pixel lines when on left and right borders, while they should not. Same issue on MiSTer C64_20221117.rbf. Perfectly runs on real Commodore C64 with Ultimate Cartridge.

#### Games

| Status             | Game                                        | Comment
|:-------------------|---------------------------------------------|:---------------------------------------------------
| :white_check_mark: | Sonic The Hedgehog v1.2+5                   | Joystick in port 2, choose options with ARROWS and RETURN, accept to load full game into the REU when asked
| :x:                | Creatures II +9Hi - Mystic                  | Impossible to load the game until the end. Same issues on MiSTer C64_20221117.rbf and real C64+Ultimate Cartridge.
| :white_check_mark: | Exterminator_1991_Audiogenic_(REU)          | 
| :white_check_mark: | from_the_west[r]                            | All is happening in REU (no disk access) but interraction is quite slow
| :white_check_mark: | Ski_or_Die_1990_Electronic_Arts_REU         | Joystick in port 2. Takes ages to load from disk to the REU on our core as well as on MiSTer and a real C64.
| :white_check_mark: | Walkerz +3                                  | Joystick in port 2
