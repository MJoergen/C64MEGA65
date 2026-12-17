C64 for MEGA65 Regression Testing
=================================

Before releasing a new version we strive to run all regression tests described
here. Since running through all the [demos](demos.md) takes some serious
effort, it might be that we are not always doing it.

The sections below are a log, newest version first. Some of them mention notes in `doc/dev-...` and `doc/fix-...` that are not part of the repository any more. `git show f4179b06:doc/dev-idun/README.md` shows such a file.

Version 6 - TBD
---------------

@TODO: Run these tests on R3/R3A and on R6 and fill in the tables. An empty status means "not tested yet".
The test plans of the alpha versions below (WIP-V6 and "Version 6.0") are not part of this test.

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
* CIA: Use 8521 (C64C)
* Kernal: Test all Kernal variants including JiffyDOS. Use `jd-c64.bin` with `jd-c1541.bin`, with `jd-c1581.bin` and with both:
  The `Kernal:` line shows which drives use JiffyDOS
* Audio Improvements
* About and Help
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
* "Unmount on reset" in the Drive Settings: With "on", a short reset unmounts the disk. With "off", the disk stays mounted
* The C64 resets when you change PAL/NTSC, the Kernal, the Expansion Port, the simulated REU or RR-Net
* Change the Kernal while the drive LED is yellow: "Please wait" is shown until the disk is saved, then the C64 resets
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

Version WIP-V6-A33 - TBD
------------------------

@TODO: WIP-V6-A33 has no new feature. It brings the new developer documentation in `doc/developers.md` and `doc/developers/` and short comments in all source files (issue #245). A tool compared the code of all files before and after: only comments changed, and the ROM of the Shell is byte-identical. One thing is visible: in the warning windows (issue #213) the text does not touch the frame and the separator any more. Everything of WIP-V6-A32 below still applies.

* @TODO Vivado build: all four boards meet timing, and the synthesis log has no new critical warning and no new `does not have driver`. LUTs and flip-flops are about the same as in WIP-V6-A32.
* @TODO Smoke test on R3/R3A and on R6: the core starts, the menu opens, a game from a `*.d64`, a `*.crt` and a hardware cartridge start, sound and picture are there on HDMI and VGA.
* @TODO One look at a warning window, for example `Simulate 1750 REU 512KB`: the text does not touch the frame.

Version WIP-V6-A32 - TBD
------------------------

@TODO: Test the warnings of issue #213. Before a setting with side effects is switched on, a window explains them, and you press Cursor left, right, up and down to go on; Space, Run/Stop or Enter goes back, and nothing changes. Everything else is WIP-V6-A31, so its test plan below still applies. The change is simulated and not yet tested on any hardware. Specification and record: `doc/dev-warnings/`.

On one machine, about 10 minutes, with a `*.crt` and a `*.d64` at hand:

* @TODO `Simulate 1750 REU 512KB`: the window appears. Space: the REU stays off and the running program continues. Again, then the four cursor keys (each name is highlighted): the REU is on and the C64 restarts. Switch it off: no window.
* @TODO REU on and `Use hardware slot`, then load the `*.crt`: the window "REU and simulated cartridge" comes first. On R3/R3A it mentions the shared HyperRAM, on R6 it does not. After the four keys the file browser opens and the cartridge starts. Load another `*.crt`: no window.
* @TODO The same with the keyboard shortcut `Load CRT` (F10) while a program runs: Space brings you back to the program, and it did not get the key.
* @TODO The box, with the config file of this version on the SD card (a renamed older one does not work, the file is seven bytes longer now): F13 and then Enter ticks it. Go on with the four keys, close the menu, switch the MEGA65 off and on: this warning does not come back, the others still do.
* @TODO `HDMI Frame Sync` > `Raw`: after the window, Cursor up and then Enter brings `Flicker-free` back without looking at the screen.
* @TODO Start to save a program to the `*.d64` in BASIC, open the menu, and select another Kernal while the drive LED is yellow: the window "Please wait" appears and closes by itself, then the C64 restarts. The program is complete on the disk image.
* @TODO RR-Net, JiffyDOS, a stereo SID with the right port DE00, `IEC: Use hardware port`: one look at each window. Is the text right and easy to understand?

Version WIP-V6-A31 - TBD
------------------------

@TODO: WIP-V6-A31 is WIP-V6-A30 merged with WIP-V6-A24X4 (branch `reu1764`). It has no new feature: the Expansion Port work of WIP-V6-A23 to A24X4 (genuine Commodore REUs, issue #259; the Kung Fu Flash 2 on R5/R6, issue #233; the Idun cartridge, issue #259) is now in one build with everything of WIP-V6-A25 to A30, in particular with the turbo modes (issue #87) and the VIC-II fix (issue #260), which it had never met. To test: both halves still work, and the two combinations that are new, a hardware cartridge with the turbo on and a DMA cartridge in NTSC with sprites. The merge is simulated and not yet tested on any hardware. Everything of WIP-V6-A30 and of WIP-V6-A24X4 below still applies. Record: `doc/dev-merge-reu1764/STATUS.md`. The build also contains a fix for the simulated Action Replay (issue #69), simulated and not yet tested on any hardware. Record: `doc/dev-actionreplay/STATUS.md`. And it contains a fix for the RAM under the CPU port (issue #272), simulated and not yet tested on any hardware either. Record: `doc/dev-cpuport/STATUS.md`. One thing is new: a held cursor up or cursor down key moves much faster in the on-screen menu and in the file browser (issue #273), simulated and not yet tested on any hardware. Record: `doc/dev-scroll/STATUS.md`.

The Expansion Port, as in WIP-V6-A24X4:

* @TODO Genuine 1764/1750 on R3/R3A or R6, display on, after a cold start: the programs of `tests/reu/reu-tests5.d64` and the CMD `REUTEST` report what they reported on WIP-V6-A24X3, in particular `13-SWAPCHK`: `RUNS OK: 20 OF 20, WRONG C64: 0 REU: 0`. This is also the retest of the genuine REU that was still open for WIP-V6-A24X4.
* @TODO Kung Fu Flash 2 on R6: it starts (its LED stays on, its menu appears a few seconds after the core started); start a PRG and an EasyFlash CRT from its menu.
* @TODO Idun on R6: 10 resets with the cartridge's button, and the cartridge starts every time.

The new combinations:

* @TODO A hardware cartridge with the turbo on (`Model` > `Turbo mode` > `Smart` with `4x`, or Caps Lock), on R3/R3A and on R6: an EasyFlash game from an EasyFlash 1, an EasyFlash 3 or a Kung Fu Flash starts and plays as with the turbo off. Then the genuine REU once more with the turbo on: `13-SWAPCHK` and `3-VERIFY` of the round-5 disk report the same as with the turbo off.
* @TODO NTSC (`Model` > `NTSC`) with a REU in the Expansion Port (a genuine one, a REU Grande, a TeensyROM+ or a 1541 Ultimate II+) and sprites on the screen: GEOS with its REU RAM disk, with the mouse pointer moved while files are copied to and from the RAM disk; the copies are intact. In NTSC the VIC-II now stops the CPU for sprites one cycle earlier than in the versions these REUs were tested with.

The simulated Action Replay (issue #69), on R3/R3A or R6, with `Action_Replay_V6.0_6.0_1989_PAL.crt`, a `*.d64` in drive 8 and the standard Kernal:

* @TODO F7 in the start menu of the cartridge (BASIC with the line `FASTLOAD V6.0`), then `LOAD"$",8` with `LIST` and `LOAD"*",8,1` with `RUN`: the directory and the program load, and the freezer menu does not appear by itself (on WIP-V6-A30 it did).
* @TODO Restore alone, then Run/Stop + Restore, then load again: still works.
* @TODO F9 in BASIC: the complete freezer menu; `M` and `X` for the monitor and back; F3: BASIC again, and it takes input. Then freeze a running game and continue it with F3.
* @TODO Regression: one EasyFlash game (`*.crt`) that is known to work starts and plays.

The RAM under the CPU port (issue #272), on R3/R3A or R6, with the two programs of `tests/cpu-port` (load each with the `PRG:` line of the menu and start it with `RUN`). A write to `$00`/`$01` now leaves the byte that the VIC-II read last in the two RAM cells at these addresses, as on a real C64; both programs check that:

* @TODO PAL, `ram0001-test1.prg`: the stripe at the top of the border is green and stays green for a minute (on WIP-V6-A30 it is light red).
* @TODO PAL, `ef2-inst4a.prg`: the border turns green after about half a second (on WIP-V6-A30 it turns red).
* @TODO NTSC (`Model` > `NTSC`), `ram0001-test1.prg`: green as in PAL.

The key repeat of the cursor keys (issue #273), on R3/R3A and on R6. A held cursor up or cursor down key now repeats after 0.3 s at 20 lines per second in every menu; in the file browser it then gets faster and faster, up to two and a half pages per second:

* @TODO Menu (Help): hold cursor down. After a third of a second the cursor runs at about 20 lines per second and wraps around at the end. It stops at once when the key is released, and a tap moves exactly one line.
* @TODO File browser in a folder with 150 or more entries: hold cursor down. One page at the speed of the menu, then faster and faster for a second and a half, then constant. The list stays readable while it runs. A single picture in which one row is doubled or still empty is expected; rows that stay wrong after the release, or steady flicker, are not.
* @TODO Release more than a page below the top: every row shows a different entry, in order. Press cursor left and then cursor right (each redraws the page): the page is the same as before. Then the same with cursor up from the end of the list; at the first and at the last entry the cursor just stops.
* @TODO VGA and HDMI show the same list after a scroll.
* @TODO Load a program from a mounted disk image, open the file browser for the other drive while it loads and hold cursor down for a few seconds: the program still loads.

Regression of WIP-V6-A30:

* @TODO Joysticks in both ports, and typing on the keyboard while they are plugged in: as in WIP-V6-A30. If at hand, the SNES pad on the "Trap Them" adapter in Joyride.
* @TODO The simulated REU (`Simulate 1750 REU 512KB`) and a simulated cartridge (`*.crt`, for example an EasyFlash game), each with the turbo off and with `Smart` `4x`: as in WIP-V6-A30.

Vivado build:

* @TODO Timing is met on all four boards. The synthesis log reports no latch and no new critical warning for `main.vhd`, `cartridge.vhd` and `fpga64_sid_iec.vhd`.

Version WIP-V6-A30 - TBD
------------------------

@TODO: Test the bi-directional joystick ports of issue #98. On R4, R5 and R6 the C64 now pulls a line of a joystick port low whenever its bit of CIA 1 is an output that holds a 0, as a real C64 does; devices that the C64 drives through the port need that. On all boards, R3 included, the 1 ms filter of the joystick lines is gone. There is no menu item. The change is simulated and not yet tested on any hardware. Everything of WIP-V6-A29 below still applies.

With the devices, on R6, in Joyride 1.8 (https://github.com/T-Pau/Joyride/releases/tag/release-1.8; `Model` has to be PAL; F2, F4 and F6 are F1, F3 and F5 with Shift):

* @TODO SNES pad on the "Trap Them" adapter in port 2: press F6 until the window of port 2 says "trap them". Every button and every direction shows while it is held, and nothing flickers while the pad is untouched. Then the same in port 1, with F4.
* @TODO The keypad (Atari CX21 or a compatible one) in port 1: press F2 and then F3 until the window says "atari cx21/cx50". Each key is highlighted while it is held, and no other key with it.

Without any device, on R3 or R3A and on R6, with the programs of `tests/input-devices` (its README describes them):

* @TODO `joyecho.prg` with nothing in the ports: `LOW READS 0 OF 200` for port 1 and for port 2, and again with the CPU turbo on (Caps Lock). Note every other number with the board and the port.
* @TODO Optional, with a multimeter on R6: `joylow.prg` pulls the line that was entered to below 0.5 V for five seconds, and the other lines stay at about 5 V.

Regression, on R3 or R3A and on R6:

* @TODO A game with the joystick in port 2 and one with the joystick in port 1, and typing on the keyboard while both joysticks are plugged in: everything as in WIP-V6-A29; no direction, no fire and no character appears by itself.
* @TODO If at hand, a mouse (a 1351, or an Amiga mouse with the setting `Amiga`) and paddles: as in WIP-V6-A29.

Vivado build:

* @TODO Timing is met on all four boards. The synthesis log reports no latch and no new critical warning for `debouncer.vhd`, `keyboard.vhd` and `framework.vhd`.

Version WIP-V6-A29 - TBD
------------------------

@TODO: Test the VIC-II fix of issue #260 on R3/R3A and R6. It is Videodr0me's fix for the MiSTer C64 core ("Fix NTSC VIC-II timing and late sprite 0 BA"), taken unchanged. In NTSC the sprite fetches, and the cycles in which the VIC-II stops the CPU for them, are one cycle earlier, as on a real NTSC C64. In PAL and in NTSC the VIC-II now also stops the CPU when a program switches sprite 0 on exactly between the two cycles in which the VIC-II checks whether a sprite starts (before, the sprite started but the CPU was not stopped); apart from that one case PAL is unchanged. Everything of WIP-V6-A28 below still applies. Background: `doc/dev-vic/STATUS.md`.

NTSC (`Model > NTSC`; the C64 resets):

* @TODO River Raid, both images of `RR.zip` from https://github.com/MiSTer-devel/C64_MiSTer/issues/69: `River Raid.d64` (mount it on drive 8 and load the game) and `river_raid.crt` (load it with the `CRT:` line of the menu). Play each for at least five minutes: the status area at the bottom of the screen stays steady. In WIP-V6-A28 it jumps up by one line and back every 0.5 to 2 seconds.
* @TODO Super Mario Bros. 64: the sprites line up with the background (Mario stands on the ground and on the blocks, no gap, no overlap) and do not jitter while the screen scrolls. According to Videodr0me, the upstream change of 2023 that moved the NTSC sprite window fixed the sprite alignment of this game; it must look exactly as in WIP-V6-A28.
* @TODO At least three further NTSC games or demos with many sprites, raster splits or sprite multiplexers: no flicker, no tear at a split line, no missing, doubled or cut sprites, no line that jumps; compare with WIP-V6-A28 where in doubt. Note the titles you tried.
* @TODO The NTSC picture sits exactly where it sat in WIP-V6-A28, on HDMI and on VGA: same border widths, same position of the screen. In a demo part that opens the side border, sprites at the right edge may differ by a few pixels from WIP-V6-A28 (expected, `doc/dev-vic/STATUS.md` section 6).
* @TODO Simulated REU (`Simulate 1750 REU 512KB` on) with sprites on: GEOS with its REU RAM disk (move the mouse pointer, which is sprite 0, while files are copied to and from the RAM disk; the copies are intact), and a REU program that shows all eight sprites while it transfers, if one at hand runs in NTSC. No crash, no garbled graphics. Then the same with a real REU (1750, 1764, REU Grande) in the expansion port, if at hand.
* @TODO Hardware cartridges see BA for sprites one cycle earlier now, as on a real NTSC C64: an EF3 game with sprites, and a cartridge that uses DMA (a hardware REU, the REU of a 1541 Ultimate II+, TeensyROM) if at hand. Everything works as in WIP-V6-A28.

PAL (the default; one detail changed, see above):

* @TODO The usual demo regression (`tests/demos.md`), with an eye on sprite-heavy parts such as Bonzai's "The Sprite Demo": nothing may differ from WIP-V6-A28. Report every difference with the demo, the part and a photo or video.
* @TODO A short smoke test of games with sprite multiplexers (many sprites on the screen at once, for example shoot 'em ups): no flicker, no missing or cut sprites, no slowdown that WIP-V6-A28 does not show.

Vivado build:

* @TODO Timing is met on R3 and R6. The change is a few gates of `video_vicII_656x.vhd` in the main clock domain: the synthesis log reports no latch and no new critical warning for it, and the LUT and flip-flop counts are about those of WIP-V6-A28.

Version WIP-V6-A28 - TBD
------------------------

@TODO: Test the fix of the file browser (MiSTer2MEGA65 issue #84) and the three fixes for the `Internal 1581` that came out of part E of issue #257 (READY while the head moves, the step rate of the head, the decoder's tolerance for a weak sync byte). Everything of WIP-V6-A27 below still applies.

Test folder: on an SD card formatted with the MEGA65 (4 KB clusters), create a new folder and copy exactly 126 files with short upper-case names (for example `T001.PRG` to `T126.PRG`) into it, using Windows or Linux (macOS adds hidden `._` files, which changes the count). Together with `.` and `..`, the directory then fills its first 4 KB cluster exactly.

* @TODO Open the test folder in the file browser: all 126 files are listed, no error (WIP-V6-A27 stops with "SD Card: Unknown error while trying to browse. Error code: 2704"). Replace `T126.PRG` by a D64 with a short upper-case name (for example `GAME.D64`), mount it from the test folder and load a program from it.
* @TODO Regression check with ordinary folders: browse folders and subfolders, go up with `..`, mount D64 and D81 images, save to a mounted disk image (yellow drive LED, then reload the image and check the saved data), load PRG and CRT files, load JiffyDOS, and check that the settings are saved and restored after a power cycle.

Internal 1581 (issue #257, part E), on R3/R3A and R6. Use DD disks that may be overwritten. Where a step asks for a dump, dump the diagnostic device in the same visit of the console (`MD 7000 703F`, `MD 7040 707F` and `MD 7080 70A5`, map v10, see `doc/developers/1581-diagnostics.md`; select the device again at every visit); `CORE/vhdl/test/tb_physical_1581_diag/diag_dump_decode.py` decodes the dumps and the trace ring. Background and numbers: `doc/dev-fdd/ISSUE257-PART-E-FIXES.md`.

MFCWT and `74, DRIVE NOT READY` (in WIP-V6-A25, MFCWT 1.6 under JiffyDOS reported `REREAD DIRECTORY FIRST` or `REREAD TARGET DIRECTORY` at almost every check, with `74,DRIVE NOT READY` in the error channel):

* @TODO With the JiffyDOS Kernal and the JiffyDOS ROM in the internal 1581, MFCWT 1.6: read the directory of a disk in the internal drive, format a disk there, copy files from a D81 image to the internal drive and back. No `REREAD DIRECTORY FIRST`, no `REREAD TARGET DIRECTORY`, and the error channel never reads `74`.
* @TODO The same check without the cartridge, still with JiffyDOS: the program below sends `UI`, reads the answer and opens `$` in the next statement, in ten rounds with a pause of 15 seconds between them, so that the motor stops. Expected: `0 OK` in every line (for WIP-V6-A25 the analysis, `doc/dev-fdd/ISSUE257-PART-E.md` section 9, expects `74` in a good part of the rounds). Dump the device after the run.

```
10 OPEN 15,8,15
20 FOR R=1 TO 10
30 PRINT#15,"UI":INPUT#15,A,A$,B,C
40 OPEN 2,8,0,"$":INPUT#15,E,E$,TR,SE:CLOSE 2
50 PRINT R;E;E$
60 T0=TI
70 IF TI-T0<900 THEN 70
80 NEXT R
90 CLOSE 15
```

The step rate (in WIP-V6-A25 the head stepped every 3 ms instead of the 6 ms that the 1581 DOS asks for, and the mechanism of the R6 ended every long seek two cylinders short of its target):

* @TODO With a disk in the drive, switch the MEGA65 off and on (the DOS recalibrates the head at power-on: a Restore to cylinder 0, then a Seek to cylinder 39, the directory track 40), wait until the motor is off, and dump the device. In the trace ring, the Read Address right after the STEP entries inward finds cylinder 39 at once, and no two further STEP entries and no second Read Address follow it. In WIP-V6-A25 the R6's mechanism found cylinder 37 there and the DOS stepped twice more (`doc/dev-fdd/ISSUE257-PART-E.md`, section 3). Report it for every board and mechanism.
* @TODO Seeks take twice as long as in WIP-V6-A25 (39 cylinders: 234 ms instead of 119 ms), so the stepping sounds slower. Report anything unusual, for example a head that knocks at the end of a seek.

Formats:

* @TODO Three formats in a row (`OPEN 15,8,15,"N0:NAME,ID":INPUT#15,A,A$,B,C:CLOSE 15:PRINT A;A$;B;C`, and once with DraCopy under JiffyDOS, which stopped once with error 20 in WIP-V6-A25): each ends with `0 OK 0 0` and a directory with 3160 blocks free, in about the time of WIP-V6-A25 (1 min 45 s). Dump the device after the third.

The words of map v10 of the diagnostic device:

* @TODO In the dumps of the steps above (`MD 7080 70A5`), report per board and per mechanism: `IDX_GAP_MAX_MS` (`0xA2`), the longest time between two index pulses with the motor on, in milliseconds: about 200 (`00C7` or `00C8`, one revolution) means that the mechanism delivers its index pulses while the head steps; a whole multiple of a revolution from 2 to 5, about 400, 600, 800 or 1000, that it withholds them, which is what the READY fix assumes and what no one has measured yet. The clean reading is the dump of the power-cycle step under "The step rate": the power cycle clears the word, and the DOS recalibrates once. There a mechanism that withholds its index pulses reads 400, 600 or 800 (up to about 1000 if the head was on cylinder 47 or further in before the power cycle), never 200, and one that delivers them reads about 200 (`doc/developers/1581-diagnostics.md`, section "Reading the numbers"). A short press of the reset button does not clear the word, and a disk taken out and put back with the motor on can leave any value from a few hundred milliseconds on; so do not change the disk before that dump, and report `CNT_CHANGE` (`0x22`) with it. `CNT_RDY_STALE` (`0xA3`): 0, unless a disk was out for more than half a second while the motor ran; withheld index pulses do not count here. `CNT_TOL_HIT` (`0xA4`): how often the decoder accepted a mark behind a weak sync byte, 0 or small on a healthy disk; report it together with `CNT_A1_CAND` (`0x38`) and `CNT_A1_TRAIN` (`0x3A`) of the same dump. `RD_CTRL` (`0xA5`): `0000`.
* @TODO The off switch of the decoder's tolerance (`doc/developers/1581-diagnostics.md`, section "The two switches"): in the console, select the device and dump it, then `MC` `70A5` `0001` switches the tolerance off, and `ME` `70A5` reads `0001` back. Leave the console, read the directory and load a file: the drive works as before. In the next dump `RD_CTRL` reads `0001` and `CNT_TOL_HIT` has the value of the dump before the switch. `MC` `70A5` `0000`, or a power cycle, switches the tolerance on again; a short press of the reset button does not (it resets the C64, not the diagnostic device).

Regression:

* @TODO Everything of the sections WIP-V6-A25 and WIP-V6-A21 for the internal drive still applies (the first access after inserting a disk, the speed of reading, the error blink of the drive LED, writing and formatting).
* @TODO Take the disk out while the motor runs and access the empty drive: `74, DRIVE NOT READY`, as before (READY falls when no index pulse came for half a second while the head rested); the next disk works. If the motor ran on for more than half a second after the disk came out, `CNT_RDY_STALE` counts one more.
* @TODO Disk images behave as before: `LOAD` and `SAVE` on a D64 image and on a D81 image, with the stock Kernal and with JiffyDOS.

Open point, not a check of a fix:

* @TODO Maverick V4.0, "Dual Drive 1581 Data Copier", between two D81 images (both drives set to disk image, no internal drive): note exactly what happens, which function you used, where it stops, what it shows on the screen, and the error channel of both drives (`doc/dev-fdd/ISSUE257-PART-E.md`, section 7).

Vivado build (Internal 1581):

* @TODO Timing is met on R3 and R6 in every clock domain, in particular in the QNICE clock domain (`qnice_clk`): the read multiplexer of the diagnostic device has four more words. The synthesis log reports no latch and no new critical warning for `physical_1581_controller.vhd`, `physical_1581_mfm_decoder.vhd`, `physical_1581_diag.vhd`, `main.vhd` and `fdc1772.v`; none of these changes adds a block RAM.

Version WIP-V6-A27 - TBD
------------------------

@TODO: Test the new group `HDMI Frame Sync` of the HDMI submenu on R3/R3A and R6 (issues #184 and #148). It replaces the switch `HDMI: Flicker-free` with three choices: `Off` and `Flicker-free` are the switch off and on as in WIP-V6-A26; `Raw 50.1 Hz` (PAL) or `Raw 59.8 Hz` (NTSC) keeps the C64 at its original speed and runs the HDMI output at the C64's own frame rate (50.124 Hz or 59.826 Hz), locked to the C64's picture. Which displays show `Raw` is not known before this test: for every display you try, report make and model and the result of each step. Everything of WIP-V6-A26 below still applies. Background: `doc/dev-hdmi-raw/SPEC.md`.

Tools: the title screen of "The Great Giana Sisters" (a long, smooth horizontal scroller: a tear line or a jump shows there first) and a game or demo with continuous music for the sound steps.

Getting the picture back: if a display shows nothing after you selected `Raw`, the menu is still open and the selection bar is on the `Raw` line. Press Cursor Up and then Return: `Flicker-free` is selected and the picture comes back. A VGA monitor on the analog output shows the menu in any case. Switching between `Raw` and the two other items changes the HDMI frame rate, so most displays go black for 1 to 3 seconds; that is expected.

Menu:

* @TODO The HDMI submenu shows: the headline `HDMI Display Mode`, a line, the three display modes of the active machine mode, a line, the yellow headline `HDMI Frame Sync`, a line, `Off`, `Flicker-free`, `Raw 50.1 Hz` (PAL) or `Raw 59.8 Hz` (NTSC), a line, the yellow headline `HDMI Options`, a line, `DVI (no sound)`, the filter submenu `Filter: <filter>`, `Zoom-in`, a line and `Back`. The three items of `HDMI Frame Sync` are a radio group: exactly one of them is selected at any time.
* @TODO On the first start with the new config file `Flicker-free` is selected in PAL; switch `Model` to NTSC and open the HDMI submenu again: `Flicker-free` is selected there too.
* @TODO PAL and NTSC remember their choice separately: select `Raw 50.1 Hz` in PAL and switch to NTSC: `Flicker-free` is still selected; select `Off` there and switch back to PAL: `Raw 50.1 Hz` is still selected.
* @TODO Close the menu, switch the MEGA65 off and on: the choice of both machine modes is restored, and the HDMI output starts in the restored mode (try it with `Raw` selected in the active machine mode).
* @TODO The menu bits of every item below the HDMI display modes moved. Change one item in each of `HDMI Options` (DVI, a filter, zoom-in), `VGA`, `SID`, `Kernal`, the Volume submenu and `Advanced Settings` (a keyboard shortcut, `Mouse`, `Paddles`): each one takes effect at once and is restored after a power cycle.

`Off` and `Flicker-free` (nothing may differ from `HDMI: Flicker-free` off and on in WIP-V6-A26):

* @TODO PAL, in `16:9 720p 50 Hz`, `4:3 576p 50 Hz` and `5:4 576p 50 Hz`: with `Off`, a tear line crosses the picture about every 8 seconds and the Giana Sisters scroller jumps at that moment; with `Flicker-free`, the picture is smooth after the first seconds. The display reports 50 Hz in all six cases.
* @TODO NTSC, in `16:9 720p 59.94 Hz`, `4:3 480p 59.94 Hz` and `5:4 480p 59.94 Hz`: the same, with the tear line about every 9 seconds with `Off`. The display reports 59.94 Hz (720p shows as 59.93 Hz on displays that print two decimals).
* @TODO Existing behavior, not part of this feature (WIP-V6-A26 behaves the same): in `4:3 480p 59.94 Hz` and `5:4 480p 59.94 Hz` with `Flicker-free`, watch a scroller or a moving sprite in the lower third of the picture. Expected in 5:4: a tear line in the lower half of the picture in every frame; in 4:3: a tear line in the lowest third at times, whenever flicker-free holds the C64 in the lower part of its window. Report what you see. `Raw 59.8 Hz` in the same two display modes is expected to be free of it.

`Raw` (each step in PAL with the three PAL display modes and in NTSC with the three NTSC display modes):

* @TODO Does the display show a picture at all? Note make and model of the display and the frame rate that its info screen reports (expected: 50.12 Hz in PAL and 59.83 Hz in NTSC, or 50 Hz and 60 Hz on displays that round). If it shows nothing or a message such as "not supported", get the picture back as described above and go on with the next display mode. If a display shows `Raw` in 576p or 480p but not in 720p, say so: in 720p some lines of the vertical blanking are a little longer in every frame, in 576p and 480p the signal is static.
* @TODO After selecting `Raw` the HDMI output finds its position behind the C64's picture: at most 7 s in PAL 720p, 5 s in NTSC 720p, 2.5 s in 576p, 1.7 s in 480p. During a part of that time (less than a second) a tear line may wander through the picture; during all of it some lines of the vertical blanking are longer, so note whether the display goes black or shows a message. After that: no tear line and no jump in the Giana Sisters scroller for several minutes. A display that shows the picture but still jumps about every 8 seconds (PAL) or 9 seconds (NTSC) converts the frame rate internally: report it as "picture yes, not smooth".
* @TODO Sound over HDMI plays for at least 10 minutes without dropouts, clicks or crackling.
* @TODO `Zoom-in` on and off, several times, while `Raw` is active and the picture is steady: the picture is framed as with `Flicker-free`. Apart from the moment of the switch itself, which looks the same as with `Flicker-free`, the picture stays steady: no tear line, no black screen, no new search for the position (in 576p and 480p the C64's picture reaches the screen up to 2.5 ms later after zoom-in was switched off, which is not visible).
* @TODO The on-screen menu, a help page and the file browser look as with `Flicker-free` (in NTSC on the 480p modes at 89 % of the size).
* @TODO Every HDMI filter, from `No Filter` to `CRT (Composite)`: the picture looks as with `Flicker-free`.
* @TODO `DVI (no sound)` on: picture as before, no sound over HDMI; off again: the sound is back.
* @TODO After a reset of the C64 (short press of the reset button) and after a change of `Model` between PAL and NTSC with `Raw` selected in both: a tear line may wander through the picture for a moment while the HDMI output finds its position again (at most 7 s after the event), then the picture is steady again. Note whether the display goes black or shows a message during these seconds (the PAL/NTSC change changes the HDMI mode, so a short black screen is expected there).
* @TODO On-screen menu and file browser: open the menu, and from it the file browser, leave them open for a while (once 5 seconds, once 2 minutes) and close them again, with the Giana Sisters scroller running. While they are open and after they are closed the picture stays steady: no tear line, no black screen and no message of the display.
* @TODO Blind recovery: select `Raw`, then without looking at the screen press Cursor Up and Return: `Flicker-free` is selected and the picture is back. In PAL and in NTSC, and on a display that does not show `Raw` if you have one.
* @TODO Analog output while `Raw` is selected: VGA `Standard` and both 15 kHz modes behave exactly as with `Off`, because the C64 runs at its original, constant speed (a monitor that shows the rate reports 50.12 Hz in PAL and 59.83 Hz in NTSC). No "underwater" effect or loss of sync, which `Flicker-free` can cause on some analog monitors.
* @TODO TOD accuracy as for WIP-V6-A22, with `Raw` instead of `Off`: deviation below 1 s over 10 minutes, in PAL and in NTSC.
* @TODO Pixel clock: enter the QNICE debug console, select the HDMI device with `MC FFF4 0011` and `MC FFF5 0000`, then `MD 7003 7004` prints the pixel clock in Hz, measured over one second, as two words: first the low word, then the high word. Expected in `Raw` (as printed, the low word may differ by a few counts): PAL 720p 74.444 MHz (`EE9C 046F`), PAL 576p 27.024 MHz (`59C1 019C`), NTSC 720p 74.063 MHz (`1AA4 046A`), NTSC 480p 27.000 MHz (`FCC0 019B`). For comparison with `Flicker-free`: 74.250 MHz (`F710 046C`) in PAL 720p, 74.167 MHz (`B18A 046B`) in NTSC 720p, 27.000 MHz (`FCC0 019B`) in 576p and 480p.

Vivado build:

* @TODO Timing is met on R3 and R6 in every clock domain, `hdmi_clk` included (`M2M/common.xdc` adds a setup uncertainty of 0.100 ns on `hdmi_clk` for the faster raw pixel clocks). The synthesis log reports no latch and no critical warning for `hdmi_genlock.vhd`, `digital_pipeline.vhd`, `video_out_clock.vhd`, `video_modes_pkg.vhd` and `framework.vhd`.

Version WIP-V6-A26 - TBD
------------------------

@TODO: Test the two new settings of the section `Input Devices` in `Advanced Settings` on R3/R3A and R6: `Mouse` with `C64` or `Amiga` per port and, for a port with an Amiga mouse, the switch `MEGA+left = right` (issue #190), and `Paddles` with `C64` or `Atari CX30` per port (issue #193). `Port 1` and `Port 2` in both submenus are the two sockets of the MEGA65; a setting describes the device that is plugged into that socket and travels with it when `Flip joystick ports` is on. Everything of WIP-V6-A25 below still applies. Background: `doc/dev-input/SPEC.md`.

Tool for most steps: the input monitor `tests/input-devices/inputmon.prg` (copy it to the SD card and load it with the `PRG:` line of the menu; its `README.md` has the listing for typing it in). It shows for both ports the two paddle values X (pin 9) and Y (pin 5) and `LINES`, the sum of the digital lines that are low: 1 up, 2 down, 4 left, 8 right, 16 fire. The buttons of a paddle pair are 4 and 8; the left button of a mouse is 16, the right one 1 and the middle one 2. Do not touch the keyboard while it runs, except for Run/Stop to end it and for the MEGA key where a step asks for it (the MEGA key does not show up in `LINES`; release it before Run/Stop).

Menu:

* @TODO `Advanced Settings` shows the section `Input Devices` with `Keyboard Shortcuts`, `Mouse` and `Paddles`. All four settings are `C64` on the first start with the new config file. Change all four, close the menu, switch the MEGA65 off and on: the four settings are restored.
* @TODO The `Mouse` submenu shows `#1: MEGA+left = right` directly below `Port 1: Amiga`, and only while `Port 1: Amiga` is selected; the same for `#2: MEGA+left = right` and port 2. Both are off on the first start. Switch `#1: MEGA+left = right` on, select `Port 1: C64` (the line disappears) and `Port 1: Amiga` again: it is still on. Close the menu, switch the MEGA65 off and on: both switches are as you left them.
* @TODO The keys F9 to F14 still do what the submenu `Keyboard Shortcuts` says, and the assignments can be changed as before (their menu lines moved).

Amiga mouse (a tank mouse or any other Amiga mouse; `Mouse`: `Port 1: Amiga` with the mouse in port 1):

* @TODO In the input monitor, X of port 1 rises while the mouse moves to the right and falls while it moves to the left; Y rises while the mouse moves away from you and falls while it moves towards you. Both values are even numbers from 64 to 190 and wrap around. `LINES` of port 1 is 16 while the left button is held and 0 otherwise, also while the mouse moves: the movement itself never shows up as 1, 2, 4 or 8.
* @TODO End the monitor and type at the BASIC prompt while you move the mouse: no stray characters, and Run/Stop works. (With `Port 1: C64` and the Amiga mouse still plugged in, the keyboard is disturbed: that is the behavior of all earlier versions and the reason for the setting.)
* @TODO GEOS with the input driver for the 1351: the pointer follows the mouse in every direction, slowly and fast; a fast flick never moves the pointer in the wrong direction and never makes it jump; click, double click and dragging with the left button work.
* @TODO The same in port 2 with `Port 2: Amiga` and a program that expects its mouse in port 2. Then with the mouse in port 2, `Port 2: Amiga` and `Flip joystick ports` on: the C64 sees the mouse in port 1.
* @TODO A joystick in the other port works while one port is set to `Amiga`.
* @TODO Right and middle button: with an original Amiga mouse they do nothing (`LINES` never shows 1 or 2); this is a limit of the board, whose paddle pins have no pull-up resistors. With a device that holds pins 9 and 5 high while the buttons are released, `LINES` shows 1 while the right button is held and 2 while the middle button is held: an adapter or mouse with an active output stage, a mouSTer in Amiga mode with `activepotlines=true`, or a passive mouse behind a straight-through adapter with about 2 kOhm from pin 7 to pin 9 and from pin 7 to pin 5 (the same devices give the right button in the Amiga core). Report the paddle values X and Y of that port with the buttons released and pressed, read with the mouse setting `C64` (expected: 0 to 3 released, 255 pressed). Unplug such a device while the setting stays `Amiga` and plug in an original mouse: `LINES` shows 1 (and 2) for at most five seconds and is 0 afterwards.
* @TODO Right click with the MEGA key (`#1: MEGA+left = right` on, the mouse in port 1, input monitor): hold MEGA and press the left button: `LINES` of port 1 shows 1 and never 16 for as long as the button is held, also when you release MEGA before the button. Press the button first and then MEGA: `LINES` stays 16. Without MEGA the left button is 16 as before. With the switch off, MEGA makes no difference. Port 2 likewise with `#2: MEGA+left = right`, and with `Flip joystick ports` on (the switch belongs to the socket, like the setting `Amiga`). A device that delivers a right button of its own still shows 1 for that button, with and without MEGA.
* @TODO If a program at hand uses the right button of a 1351: MEGA+left works there as the right button, and a click without MEGA is a left click as before. The C64 still sees the MEGA key as its Commodore key while the switch is on (MEGA+Shift switches the character set at the BASIC prompt as usual). A right click at the BASIC prompt with the mouse in port 1 can type a character or change the text color: every right button of a 1351 in port 1 does that, because the up line is a keyboard line.
* @TODO USB adapters with a wheel (Micro Tom and similar) in Amiga mode: note whether the pointer twitches while the mouse lies still. If it does, the cure of the Amiga core applies: an extension cable with wire 5 cut.
* @TODO Report the feel: the speed of the pointer compared with a 1351 in the same program, and whether a fast movement feels delayed.
* @TODO If more Amiga mice are at hand (optical ones, adapters in Amiga mode): the same checks with each.

Atari CX30 paddles (`Paddles`: `Port 1: Atari CX30` with the paddles in port 1):

* @TODO First with all four settings at `C64`: note for each pair of paddles at hand (Commodore, Atari CX30, Atari CX30+) the value of X and Y at both end stops and how much of the rotation is needed from the stop that reads 0 until 255 is reached. Expected: a Commodore paddle reaches 255 after half to three quarters of its rotation, an Atari paddle after a quarter to a third.
* @TODO The same measurement for the Atari paddles with `Port 1: Atari CX30`. Expected: 0 at the same end stop as before, 255 after about twice the rotation; the values rise evenly and without jumps; a paddle at rest flickers by one or two at most; the two buttons show up as 4 and 8.
* @TODO Port 2 likewise, and with `Flip joystick ports` on (Atari paddles in port 2 with `Port 2: Atari CX30`: the C64 reads them on port 1, with the Atari scale).
* @TODO Mixed: Commodore paddles in port 1 (`C64`) and Atari paddles in port 2 (`Atari CX30`): the Commodore paddles read the same values as with both settings at `C64`.
* @TODO Games: in Arkanoid (paddle in port 1) and Pinball Spectacular the bat reaches both edges of the screen with a CX30 in the setting `Atari CX30`, with about twice the rotation that the setting `C64` needs.
* @TODO Space Lords with four paddles in whatever mix of types is at hand, each port set to the type of its pair.
* @TODO If 1 % resistors are at hand: connect 0 Ohm, 100 k, 220 k, 330 k, 470 k, 680 k and 1 M from pin 7 to pin 9 of a port and report the value of each in both paddle settings, on both boards. Expected: `Atari CX30` shows half of the `C64` value (rounded down) as long as the `C64` value is below 255. These numbers show how close the board is to a real C64, which reaches 255 between 250 k and 350 k.

Regression with all four settings at `C64`:

* @TODO Space Lords with four Commodore paddles, a 1351 in GEOS (movement, both buttons), joysticks in both ports with and without `Flip joystick ports`: all as in WIP-V6-A25.
* @TODO A 1351 in port 1 (`C64` in both submenus for port 1) while port 2 is set to `Atari CX30`, with or without paddles in port 2: the pointer in GEOS moves as before. This is the one combination in which the 1351 sees a longer measuring cycle than the 512 µs of a C64 (769 µs).
* @TODO A 1351 in a port whose paddle setting is `Atari CX30` does not work properly (the pointer moves at half speed and jumps): expected, the setting is only for paddles.

Vivado build:

* @TODO Timing is met on R3 and R6 in every clock domain. The new logic is small (a few hundred flip-flops in the core clock domain, a few dozen in the QNICE clock domain, no block RAM). The synthesis log reports no latch and no critical warning for `amiga_mouse.vhd`, `debouncer.vhd`, `m2m_keyb.vhd`, `mouse_input.vhdl` and `framework.vhd`.

Version WIP-V6-A25 - TBD
------------------------

@TODO: Test the three changes for the `Internal 1581` that came out of the hardware test of issue #257, on R3/R3A and R6: the first access after inserting a disk, the speed of reading (format, load, verify), and the error blink of the drive LED. Use DD disks that may be overwritten. Where a step asks for a dump, dump the diagnostic device in the same visit of the console (`MD 7000 703F` and `MD 7080 70A1`, map v9, see `doc/developers/1581-diagnostics.md`; select the device again at every visit). Everything of WIP-V6-A22X3 below still applies, and so do the write tests of WIP-V6-A21. Background and numbers: `doc/dev-fdd/ISSUE257.md`.

First access after inserting a disk (in WIP-V6-A21X1 to A22X3 it failed with `74, DRIVE NOT READY` whenever the drive delivered its first index pulse late; a `SAVE` was then lost without a message on the C64):

* @TODO With the MEGA65 switched on and the drive idle (motor off, LED off), insert a formatted disk and make `SAVE"A",8` the very first access. Error channel: `0 OK 0 0`, and the file is in the directory. Repeat at least ten times: take the disk out, wait until the motor is off, put it (or another disk) in again, and alternate the first access between `SAVE`, `LOAD"$",8` and `OPEN 15,8,15,"I0":CLOSE 15`. Not a single `74`.
* @TODO The same right after a power cycle without a disk in the drive: insert the disk, first access.
* @TODO Dump the device after these runs. `SPINUP_LAST_MS` (`0xA0`) and `SPINUP_MAX_MS` (`0xA1`) show how long the drive took from motor-on to its first index pulse, in milliseconds. Report both numbers for every board: READY needs this pulse, and the 1581 DOS examines READY once, 800 to 830 ms after it switched the motor on, so `SPINUP_MAX_MS` needs to stay well below `0x0320` (800).
* @TODO Regression: with the disk in the drive at power-on the first access works as before. Take the disk out while the motor runs and access the empty drive: `74, DRIVE NOT READY` (this one is correct); the next disk works.

Speed of reading (every sector of a track cost a full revolution of the disk):

* @TODO Format a disk with `OPEN 15,8,15,"N0:NAME,ID":CLOSE 15` and time it from `Return` to `READY.`: about 1 min 45 s (WIP-V6-A21X1: 6 min 43 s; a real 1581: 75 to 105 s). Error channel `0 OK 0 0`, 3160 blocks free, `CNT_WR_TRACK` (`0x88`) reads `00A0`.
* @TODO `LOAD` a long program (for example the 36-block `BIG`) from the internal drive, with the stock KERNAL and with JiffyDOS, time it and compare with WIP-V6-A22X3 if you can; `VERIFY` it against the source.
* @TODO `SAVE` the same program with the DOS's verify on (a disk formatted by this core, or `OPEN 15,8,15,"U0>V1":CLOSE 15` first): `0 OK 0 0`, and it no longer takes noticeably longer than without verify.
* @TODO Dump the device after these runs: `CNT_RD_AHEAD` (`0x9E`) is about nine tenths of the Read Sector operations (the trace ring shows the pattern: one Read Address, then ten Read Sectors per track side), `CNT_RD_AHEAD_DROP` (`0x9F`) is 0 or very small, `CNT_CRCERR` (`0x1E`), `CNT_RNF` (`0x1C`) and `CNT_LOST` (`0x2C`) are 0 on a healthy disk, `LAST_PRESENT` (`0x2B`) reads `0200` after a sector.
* @TODO Data integrity: `SAV-WRITE` and `SAV-CHECK` as for WIP-V6-A21 (internal drive on 9 and a D81 on 8, then the other way round) pass. A disk written with this version is read completely by the MEGA65 core and by a Greaseweazle (1600 of 1600 sectors), and a disk written with WIP-V6-A21X1 loads and verifies here.
* @TODO Disks formatted by the MEGA65 core (`HEADER`: eleven sector IDs per track), by this core and, if available, by a real 1581: directory, load, save and verify work on all of them.

Error blink of the drive LED (a 1581 reports an error by blinking its power LED; the MEGA65's drive LED now shows that):

* @TODO Internal 1581: `LOAD"NOSUCHFILE",8` ends with `?FILE NOT FOUND ERROR`, and the drive LED blinks green about five times per second until the next command to the drive (reading the error channel, for example); then it is off. The same with a write-protected disk and `SAVE` (`26, WRITE PROTECT ON`) and with the empty drive (`74, DRIVE NOT READY`).
* @TODO The same with a D81 image, on drive 8 and on drive 9.
* @TODO Regression: a D64 image blinks on an error as before. No blinking after a successful command, after a reset of the C64, after mounting or unmounting an image, or after switching a drive between "Disk Image" and "Internal 1581". While a drive reads or writes, the LED is steadily lit as before.
* @TODO While the LED blinks because of an error, the mode of that drive can be changed in `Drive Settings` at the first attempt: the blink does not count as activity.

Vivado build:

* @TODO Timing is met on R3 and R6 in every clock domain. Compare the utilization with the WIP-V6-A22X3 build: the read-ahead buffer is a 512-byte RAM (one block RAM or about a hundred LUTs of distributed RAM), the rest of the changes a few hundred LUTs and flip-flops in the 50 MHz domain.

Version WIP-V6-A24X4 - TBD
--------------------------

@TODO: Fix for the Idun cartridge of issue #259, on top of WIP-V6-A24X3. Up to WIP-V6-A24X3 the address and the select lines (/ROML, /ROMH, /IO1, /IO2) of a CPU access left the FPGA at the same clock edge, so a few nanoseconds of routing, different in every build, decided which of them a cartridge saw first; the Idun then answered ROM reads with two of its handlers at once (BASIC with 30719 bytes free instead of the cartridge, freezes). Now a select is asserted one clock tick (about 32 ns) after the address, as the PLA of a real C64 does it, and released as before; nothing else on the port changes. The price is one tick of margin for cartridges that time their bus access from the falling PHI2 edge (Kung Fu Flash 1 and 2), so they are tested right after the Idun. Record: `doc/dev-idun/README.md`. Everything listed under WIP-V6-A24X3 applies unchanged; in addition:

* @TODO Idun on R6 (and on R3/R3A if available), PAL and NTSC: 20 resets with the cartridge's button and 5 starts of the core: the cartridge starts every time (WIP-V6-A24X2: one start in ten, WIP-V6-A24X3: none). The reload of its ROM by NMI works. A longer session with file transfers runs without a freeze.
* @TODO Kung Fu Flash 2 on R6, NTSC first, then PAL, with its PHI2 offset at 0 (its diagnostic screen shows any other value in yellow): the launcher (browse, start a PRG, mount a D64 and load from it), an EasyFlash CRT, a normal 8K or 16K CRT, an Ultimax CRT, a Magic Desk or Ocean CRT, a freezer CRT (Action Replay, Final Cartridge III or Super Snapshot) including a freeze, its REU emulation; once more on a warm machine. A regression would show as sporadic wrong bytes (garbage in the launcher, corrupted loads, crashes), not as a cartridge that does not start. To measure the margin, store negative PHI2 offsets step by step in its diagnostic tool and note the first one that fails, on WIP-V6-A24X3 and on this version (about 9 counts apart are expected; if both fail at the same offset, the release of the read data is what limits it, which this version does not change).
* @TODO Kung Fu Flash 1 on R3/R3A and on R6: the same list, NTSC first.
* @TODO Genuine 1764/1750: the round-5 disk (`tests/reu/reu-tests5.d64`), `17-START` of the C128 core's test disk and the CMD `REUTEST` report what they reported on WIP-V6-A24X3. The REU's registers are now selected through an /IO2 that is one tick shorter and falls at a rising edge of the port's dot clock (before: one tick ahead of it).
* @TODO EasyFlash 1 and EasyFlash 3 on R3/R3A and R6: start EasyFlash images with bank switching (Eye of the Beholder, Sam's Journey with saving to the flash), flash an image with EasyProg, the EasyFlash 3's menu, slots and buttons.
* @TODO Plain ROM cartridges, 8K, 16K and Ultimax (for example Jupiter Lander, Radar Rat Race, Pinball Spectacular): they start, and Ultimax games show their graphics without stray pixels (the VIC-II fetches them from the cartridge with a /ROMH that falls one tick later).
* @TODO TeensyROM+ and SideKick64: menu, a CRT, a PRG by DMA, the REU emulation, and one Ultimax game each in PAL and NTSC.
* @TODO 1541 Ultimate II+: cartridge images, its REU, its freezer, a PRG loaded by DMA.
* @TODO Cartridges with discrete logic: Action Replay or Retro Replay, Final Cartridge III, Super Snapshot (freeze, fastloader, monitor), Epyx FastLoad (stays active through several loads), a Magic Desk or Ocean game, Simons' BASIC, a GeoRAM or NeoRAM under GEOS.
* @TODO Cartridges with I/O chips or logic that is not public: IDE64, SwiftLink or Link232-WiFi, a MIDI interface, a SID expansion at `$DE00` or `$DF00`, the CP/M cartridge, GMod2 games with saving, Turbo Chameleon, BackBit.

Version WIP-V6-A24X3 - TBD
--------------------------

@TODO: Fix for the last byte of a REU swap of issue #259, on top of WIP-V6-A24X2. When the VIC-II pulls BA low right after the write half of a swap and the byte that follows is the last one of the transfer, a MOS 8726 REC reads it in the first BA-low cycle and writes it to the C64 in the second; WIP-V6-A24X2 served that cycle as a read, so the C64 kept its old byte (about one swap in 800 with the display on). The core now senses R/W in the second BA-low cycle after a swap's write and serves a write there. Second change: when a cartridge takes the bus, the core keeps driving BA, R/W, /IO1 and /IO2 at their inactive levels for four ticks before it releases them; WIP-V6-A24X2 released them at once, possibly while /IO2 and R/W were still low from the CPU's write to the REU's command register.

* @TODO Genuine 1764/1750, display on, after a cold start: every program of `tests/reu/reu-tests5.d64` reports what it reported on WIP-V6-A24X2 (`doc/fix-issue-259/STATUS.md` section 1e), in particular `13-SWAPCHK`: `RUNS OK: 20 OF 20, WRONG C64: 0 REU: 0`.
* @TODO Genuine 1764/1750: `17-START` of the C128 core's test disk (`doc/fix-issue-259/PROTOCOL-round6.md`), three runs: `0 0` in every line, in particular `SWAP ON: 0 0 / 0 0 OF 2000`. On WIP-V6-A24X2 the second number of that line is above zero in most runs.
* @TODO The CMD `REUTEST`, at least ten runs with the display on: OK in every step; count `Interrupt Register: err 1` (about one run in five on WIP-V6-A24X2). The second change is a candidate for its cause, not a proven one.
* @TODO Modern DMA cartridges (REU Grande, RAD, TeensyROM+, 1541 Ultimate II+; for the Kung Fu Flash 2 see below): no change against WIP-V6-A24X2. Two differences at the port: for the first four ticks after a cartridge pulled /DMA low the core still drives BA, R/W, /IO1 and /IO2 (R/W high); and in the second BA-low cycle after a cartridge write that followed a cartridge read the core no longer drives read data from the start of that cycle, lets go of BA and R/W for two ticks (about 63 ns) in the middle of PHI2 high, accepts a write there and otherwise drives the read data for the rest of the cycle.

@TODO: Candidate fix for the Kung Fu Flash 2 of issue #233, the third change of this version. On the R6 (the R5 has the same circuit and is untested) the Kung Fu Flash 2 holds the C64 in reset until it has measured 100 clean PHI2 periods in a row, and it does not finish that check: its LED blinks about nine times per second and the screen stays dark. While the C64 is in reset the Expansion Port is now quiet: the address lines show `$0000`, /ROML, /ROMH, /IO1, /IO2 and R/W are high and the data bus is released; PHI2, the dot clock, BA and /RESET are as before, and outside of reset nothing changes. The cause is likely, not proven, and the change is not tested on hardware yet. Background, what is proven and what is not, and the full test protocol: `doc/dev-kff2/STATUS.md`.

* @TODO Kung Fu Flash 2 on R6, plugged in directly, the core started with No Scroll from the core menu (the automatic start by the cartridge detection failed already on 5.2 and is a separate case): its LED goes dark for about 0.3 s and then stays on, and its menu appears a few seconds after the core started (the core holds the C64 in reset for about two seconds at its start). From its menu start a PRG and a CRT (a CRT start runs the PHI2 check twice), press its MENU button, its reset button and the MEGA65's reset button: the cartridge comes back every time. Note the firmware version of the cartridge. If the LED still blinks: note PAL or NTSC, repeat once with HDMI flicker-free off and report both.
* @TODO Kung Fu Flash 2 on R3/R3A: no change against WIP-V6-A24X2 is expected (on R3 it always started; note any difference in starting a PRG or a CRT and in its buttons).
* @TODO EasyFlash 3 on R3/R3A and on R6: from its menu start an EasyFlash image, the C64 mode without a cartridge, an Action Replay and a Super Snapshot slot; then its menu button and its reset button. The EF3 lets go of /GAME at the first /ROMH access after its own reset; that access now comes from the first cycles after the reset (`CORE/vhdl/test/tb_ef3reset/run.sh` simulates it with the EF3's own logic).
* @TODO 1541 Ultimate II+ on R6, with its Kernal replacement off and on: power-on, the MEGA65's reset button pressed for about one second (shorter than 1.5 s: a longer press restarts the whole core), "Reset C64" from its menu, a cartridge started from its menu, a PRG loaded by DMA, its REU.
* @TODO TeensyROM+ on R6: its menu shows the right video standard at power-on (it measures PHI2 while it holds the C64 in reset); a reset from its menu, a CRT and a PRG.
* @TODO Cartridges with their own reset button (Action Replay, Final Cartridge III, KCS Power Cartridge, Retro Replay): start at power-on, press the cartridge's reset button, then freeze. Plain ROM cartridges (an Ultimax game, Sam's Journey with saving): start at power-on and after the MEGA65's reset button.
* @TODO A GEOS RAM disk on a GeoRAM / NeoRAM or on a genuine 1764/1750 is intact after a reset of about one second.
* @TODO Cartridges whose logic is not public (SideKick64, IDE64, Idun, Turbo Chameleon, TurboMaster V3, the CP/M cartridge, a SuperCPU): start at power-on and after the MEGA65's reset button.
* @TODO A hardware cartridge in the slot while the video standard is switched between PAL and NTSC (the core resets the C64 for 32 cycles): the cartridge starts again.

Version WIP-V6-A24X2 - TBD
--------------------------

@TODO: Fix for REU swaps of issue #259, on top of WIP-V6-A24X1. When the VIC-II pulls BA low right after the write half of a swap, a MOS 8726 REC reads the next byte in the first BA-low cycle and keeps that read on the bus for the next two cycles, latching the data lines again in each; WIP-V6-A24X1 served only the first cycle, so the REU stored `$FF` for that byte (one byte per VIC-II bus pause, the C64 side was correct). The core now serves all three cycles after a swap's write, exactly as after any other cartridge read. Everything listed under WIP-V6-A24X1 and WIP-V6-A23 applies unchanged; in addition:

* @TODO Genuine 1764/1750, display on, after a cold start: every program of `tests/reu/reu-tests5.d64` (`PROTOCOL-round5.md`) prints `REU CHECK OK` at its start and at its end; `15-HEALTH` reports `REU AWAKE`; `16-SOAK` reports no wrong register write in 30 minutes; `3-VERIFY` and `9-VALUES` report zero faults; `12-POSITION` shows `80 255 1` in every run with about 318 cycles at line 50 and 275 at line 52; `13-SWAPCHK` ends with `RUNS OK: 20 OF 20, WRONG C64: 0 REU: 0`; `1-FETCH` and `2-STASH` end with `RUNS OK: 20 OF 20, BAD BYTES: 0`; the patched CMD `REUTEST` reports OK in every step.
* @TODO Modern DMA cartridges (REU Grande, RAD, TeensyROM+, 1541 Ultimate II+, Kung Fu Flash 2): no change against WIP-V6-A24X1. The only difference is that the core keeps driving read data in the second and third BA-low cycle when the cartridge's last two accesses were a read and then a write (a swap).

Version WIP-V6-A24X1 - TBD
--------------------------

@TODO: Fix for the REU verify faults of issue #259, superseding the WIP-V6-A24 candidate. A MOS 8726 REC keeps its read on the bus for the three cycles after the VIC-II pulls BA low, during which a real C64 still answers (AEC stays high), and its verify compares the data of every one of them; the core now serves all three cycles (WIP-V6-A24 served only the first and left the data bus floating in the other two, which the port pull-ups turn into `$FF`). Everything listed under WIP-V6-A23 applies unchanged; in addition:

* @TODO Genuine 1764/1750, display on: `3-VERIFY` (round-2 disk), `9-VALUES` and `12-POSITION` (round-3 disk) from `doc/fix-issue-259/tests/` report zero faults (`12-POSITION`: every line-50 run ends with `80 255 1`), the patched CMD `REUTEST` reports OK in every step, including `Block/Page Addressing`, `Byte Addressing`, `Address Control` and `CBR Refresh Integrity`, and the round-4 programs of `doc/fix-issue-259/tests/round4/` (`PROTOCOL-round4.md`) report no wrong byte after swaps with the display on.
* @TODO Modern DMA cartridges (REU Grande, RAD, TeensyROM+, 1541 Ultimate II+, Kung Fu Flash 2): no change against WIP-V6-A23. The core now drives read data onto the port in the first three BA-low cycles after a cartridge read, which a master that stops at once simply ignores.
* @TODO The config file is named after `CORE_VERSION`, so `c64mega65-WIP-V6-A24X1.cfg` must be generated with `M2M/tools/make_config.sh`.

Version WIP-V6-A24 - TBD
------------------------

@TODO: Candidate fix for the REU verify faults of issue #259. In the first cycle after the VIC-II pulls BA low, the core now also serves the read that a MOS 8726 REC repeats after the pause (WIP-V6-A23 served only the REC's extra write). Everything listed under WIP-V6-A23 applies unchanged; in addition:

* @TODO Genuine 1764/1750, display on: `3-VERIFY` (round-2 disk) and `9-VALUES` (round-3 disk) from `doc/fix-issue-259/tests/` report zero faults, and the patched CMD `REUTEST` reports OK in every step, including `Block/Page Addressing`, `Byte Addressing`, `Address Control` and `CBR Refresh Integrity`.
* @TODO The round-3 programs `8-SWAP` to `12-POSITION` are run on WIP-V6-A23 first (they measure the REC's behavior, not the fix); their outcome is recorded in `doc/fix-issue-259/STATUS.md`.
* @TODO Modern DMA cartridges (REU Grande, RAD, TeensyROM+, 1541 Ultimate II+, Kung Fu Flash 2): no change against WIP-V6-A23. The core now drives read data onto the port in the first BA-low cycle after a cartridge read, which a master that stops at once simply ignores.
* @TODO The config file is named after `CORE_VERSION`, so `c64mega65-WIP-V6-A24.cfg` must be generated with `M2M/tools/make_config.sh`.

Version WIP-V6-A23 - TBD
------------------------

@TODO: Hardware REU regression for issue #259. The core now shapes the Expansion Port dot clock to a 50 % square wave, drives BA high after every VIC-II bus pause during a hardware DMA and serves the one extra write a MOS 8726 REC performs after BA dropped. Test with a genuine Commodore REU (1764 or 1750) and with the modern REUs that worked before.

* @TODO Genuine 1764/1750: CMD `REUTEST` from the CMD 1750XL disk, patched so that it does not stop at the first error (lines 90 to 194, see issue #259), with the display on. Every step must report OK, in particular `Byte Addressing`, `Address Control`, `$FF00 Option` and `CBR Refresh Integrity`. Repeat with the display off (`55 POKE 53265,11`).
* @TODO Genuine 1764/1750: Turbo REU Tester 1.2 must stay in its size detection forever (title screen only). That is the correct behavior on a 512 KB REU; leaving the loop means a REU-to-C64 copy lost a byte.
* @TODO Genuine 1764/1750: the 10 second retention program from issue #259 (stash 64 KB, wait 10 s, verify) reports fault bit 0 with the display on and off.
* @TODO REU Grande, RAD and TeensyROM+ as REU: the four reference demos (EXPAND, QI, Treu Love, fREUd) behave exactly as in WIP-V6-A22; GEOS with the REU as RAM disk; the patched CMD `REUTEST` with the display on, including `Bit Fill` (swap transfers) and the bytes just before and after a fetched block (a REU test that fills the buffer with a different pattern first). Partly done: Kugelblitz360, 2026-11-04 (issue #259): TeensyROM+ in NTSC and PAL runs its internal REU, its Expansion Port test, 1 MB EasyFlash images with bank switching and BA halt, and the Gameboy and Doom virtual machines exactly as before, no functional change against WIP-V6-A22.
* @TODO DMA cartridges that write C64 RAM: TeensyROM (large `.crt`), Kung Fu Flash 2 (PRG load), 1541 Ultimate II+ (REU and DMA load); Sidekick64 if available. Kung Fu Flash 2: Kugelblitz360's unit did not work before WIP-V6-A23 and does not work with it, no change (2026-11-04).
* @TODO Cartridges known to work in WIP-V6-A22: Idun, Kung Fu Flash, EasyFlash 3, KCS Power Cartridge, 64NIC+, RR-Net MK3, IDE64 must behave exactly as before on R3 and R6 (the dot clock on the port now looks different). A Swiftlink reproduction cartridge (issue #165) needs the dot clock and may start working.
* @TODO The config file is named after `CORE_VERSION`, so `c64mega65-WIP-V6-A23.cfg` must be generated with `M2M/tools/make_config.sh`; verify that the settings persist across reboots.
* @TODO Re-test issues #238 (CP/M Z80 card, clocked from the dot clock), #235 (TurboMaster V3) and #232 (Turbo Chameleon) once the REU tests pass.

Version WIP-V6-A22X3 - TBD
--------------------------

@TODO: Test the Stereo Mix (issue #247), the larger bank cache for simulated cartridges (issue #255), unloading simulated cartridges (issue #153), the keyboard shortcuts (issue #142), rejected files in the file browser, the `<Saving>` texts of the drive lines and the string ROM on R3/R3A and R6 at least (R4/R5 when available), the Stereo Mix on HDMI and on the 3.5 mm audio jack, best with headphones. Everything of WIP-V6-A22X2 below still applies.

Stereo Mix for stereo SIDs in the Volume submenu (issue #247):

* @TODO Menu: the `Volume` submenu shows `Stereo: Full Stereo` below `0%`, framed by separator lines, and still fits the screen on HDMI and on VGA (also 15 kHz). `Stereo: %s` opens a nested submenu with `Full Stereo` (default), `Wide Stereo`, `Narrow Stereo` and `Mono`; its `Back` returns to the `Volume` submenu.
* @TODO Main menu line: with `Mono SID` (6581 or 8580) it reads `Volume: 100%` whatever the Stereo setting; with any `Stereo SID` setup it reads `Volume: 100% Stereo` / `Wide` / `Narrow` / `Mono`. Changing the SID setup and returning to the main menu updates the line at once.
* @TODO Sound, stereo SID (for example `L: 6581 R: 8580` with the right SID at `D420`, and a stereo SID tune): `Full Stereo` sounds exactly like A22X2; `Wide Stereo` and `Narrow Stereo` move each voice audibly towards the center, `Narrow` more than `Wide`; `Mono` sounds the same on both ears. No clicks, no distortion when switching between the four settings while music plays, also not between two settings that are not `Full Stereo` (for example from `Mono` up to `Wide Stereo` and down again): the sound must never open up to full stereo for a moment.
* @TODO Pseudo-stereo (`Same as left SID port` with two different SID models): the four settings behave as above.
* @TODO Mono SID: the four settings sound the same.
* @TODO Interplay: the Stereo setting together with every volume step (incl. `0%` = mute), with `Audio improvements` on and off, with `HDMI: DVI (no sound)` (the 3.5 mm jack keeps working), in PAL and NTSC.
* @TODO The Stereo setting is saved in the config file and restored after a power cycle.

Bank cache for simulated cartridges (32 instead of 8 ROML and ROMH banks):

* @TODO "Eye of the Beholder" V1.00 (EasyFlash `.crt`, https://csdb.dk/release/?id=226060) as simulated cartridge: choose `Quickstart game` in its main menu, then walk and turn continuously for several minutes (`W`, `S`, `Q`, `E`), bumping into walls included. Expected: no flickering line directly below the bitmap area, the three message lines and the `CAMP` button never vanish for a frame, the sprite overlay of the 3D view does not flicker. WIP-V6-A22X2 shows one of these glitches every few seconds while moving. A single glitch is still possible when something is drawn for the first time (its bank is fetched from the HyperRAM once); note how often that happens.
* @TODO The same on VGA and on HDMI, in PAL; on R3/R3A the HDMI scaler shares the HyperRAM, so run it there with `HDMI: Flicker-free` on, too.
* @TODO The same with the simulated REU switched on (it shares the HyperRAM with the bank cache).
* @TODO Stand still in "Eye of the Beholder" for five minutes: no flicker.
* @TODO Regression: the other simulated cartridges of the usual set start and run as before, in particular the bank-switch-heavy ones (EasyFlash, GMod2, Magic Desk, Ocean) and the freezers (Action Replay, Final Cartridge III, Super Snapshot); mount a second `.crt` while one is running, soft reset and hard reset with a `.crt` mounted.
* @TODO A 1 MB EasyFlash `.crt` and a small 8 kB `.crt` load and start on R3 and R6.

Unload a `.crt` with `Space` on the `CRT:` line of the on-screen menu:

* @TODO Load a 16K game `.crt`, an EasyFlash `.crt` and a freezer (Action Replay or Final Cartridge III) one after the other. Each time: `Space` on `CRT:` restarts the C64 to the BASIC start screen at once, the line shows `CRT:<Load>`, "Expansion Port" stays at "Simulate cartridge". Afterwards a short and a long press of the reset button, `SYS 64738` and the freezer button (`F9`) do not bring the cartridge back.
* @TODO After unloading, load another `.crt` (and the same one again): it starts and runs as before, incl. bank switching (EasyFlash).
* @TODO `Space` on `CRT:<Load>` (nothing loaded) opens the file browser, `Return` on a loaded `CRT:` opens the file browser and loads another `.crt`: both as before.
* @TODO `Space` on a loaded `PRG:` still opens the file browser (no unloading of PRGs).
* @TODO "Use hardware slot": load a `.crt` (switches to "Simulate cartridge"), plug in or keep a hardware cartridge, switch back to "Use hardware slot" (the hardware cartridge runs). `Space` on `CRT:`: the line shows `<Load>`, the hardware cartridge keeps running (no reset), "Expansion Port" stays at "Use hardware slot". Switching to "Simulate cartridge" then starts BASIC without a cartridge.
* @TODO Mount a `.d64` on drive 8 and save a file from BASIC; while the drive still saves (yellow LED, `<Saving>` in the menu) press `Space` on `CRT:`: nothing happens. When the saving is done, `Space` unloads. The saved file is intact.
* @TODO "Unmount on reset" on for drive 8 and a mounted disk image: unloading the `.crt` unmounts drive 8 and the menu shows `8:<Mount>` right away. With "Unmount on reset" off, the disk image stays mounted.
* @TODO Simulated REU on: after unloading the `.crt` the REU is still there (for example a REU test program or C64 OS).
* @TODO A damaged `.crt` that ends with a parse error and then `Run/Stop` in the browser: if `CRT:` shows its name, `Space` unloads it and BASIC works normally.
* @TODO Load a `.crt`, then pick a `.crt` that is too large (the core rejects it), `Run/Stop`: the first cartridge keeps running and `CRT:` still shows its name; `Space` unloads it.
* @TODO Super Snapshot V5 `.crt`, then unload it (or load another `.crt` directly): the next `.crt` (for example a 16K game) starts. Before WIP-V6-A22X3 it did not start until the MEGA65 was switched off.
* @TODO Unload, close the menu, power-cycle: the config file is fine and `CRT:` shows `<Load>`.

Keyboard shortcuts F9 to F14 (issue #142):

* @TODO The menu has a new submenu `Advanced Settings` / `Keyboard Shortcuts` with one line per key `F9` to `F14`; each opens a list of 11 actions. Defaults: `F9` Freeze, `F10` Load CRT, `F11` Mount drive 8, `F12` Load PRG, `F13` Volume down, `F14` Volume up. Changed assignments survive a power cycle (config file).
* @TODO Freeze (default `F9`): freezes simulated Action Replay, Final Cartridge III and Super Snapshot V5 `*.crt` files; does nothing with other `*.crt` files, with a hardware cartridge and without a cartridge. Assign Freeze to another key (for example `F12`): that key freezes, `F9` no longer does. `Restore` still only sends an NMI (Run/Stop + Restore works with a freezer `*.crt` inserted).
* @TODO Mount drive 8 / 9: the file browser opens directly while the C64 keeps running; selecting an image mounts it and returns to the running program (the menu is never shown); Run/Stop in the browser returns without changes. Drive 9 off (default): message `Drive 9 is off`. Drive set to `Internal 1581`: message `Drive 8 is the internal 1581`. While a disk image is being saved: message `Drive 8 is still saving`.
* @TODO Next disk drive 8 / 9: with a multi-disk game in one folder (for example `game-1.d64`, `game-2.d64`, `game-3.d64`) each press mounts the next image and shows its name; after the last image it starts again with the first. Nothing mounted yet: the file browser opens. Only one image in the folder: message `no other disk image`. Also test D81 images and a folder with mixed D64/D81/other files (only the images the browser shows are used).
* @TODO Next disk without a waiting time: the message with the name of the new image appears as soon as the progress bar is gone, and the C64 reacts to its keyboard at once. Press the key again as soon as the message is on the screen, several times in a row: every press mounts the image after the one before (a press while the progress bar is still visible is ignored, as before).
* @TODO The keys that end a file browser still do not reach the C64: at the BASIC prompt use `Mount drive 8`, `Load CRT` and `Next disk` on an empty drive (all open the file browser) and leave the browser once with `Return` on a file and once with `Run/Stop`: no empty line, no `?SYNTAX ERROR` and no break of a running program follows. Do the same with a `.d64` of the wrong size (error window, `Space`, then `Run/Stop`).
* @TODO Load PRG and Load CRT: browser opens directly; the PRG autostarts; a CRT switches the Expansion Port to `Simulate cartridge` (from `Use hardware slot` the C64 is reset first, like in the menu).
* @TODO After `Load PRG` and after `Load CRT` by shortcut, open the menu with `Help`: it looks as usual, `PRG:` and `CRT:` show the names of the loaded files, and the lines of the drives show what is mounted. Then switch "Unmount on reset" on for drive 8, mount a disk image and use `Load CRT` by shortcut again (the cartridge starts with a reset of the C64): afterwards the menu shows `8:<Mount Drive>`; with "Unmount on reset" off the line keeps the name of the image.
* @TODO Flip joysticks: each press toggles the joystick ports and shows `Joystick ports: flipped` or `normal`; the menu item `Flip joystick ports` shows the same state; the setting is saved about three seconds later (survives a power cycle).
* @TODO Volume down/up (`F13`/`F14`): 5% steps with the message `Volume: 75%`; holding the key repeats; stops at 0% and 100%; the `Volume` submenu shows the same value; saved about three seconds after the last change; no clicks while stepping.
* @TODO `F10`, `F12` and `F14` (with `Shift`): while `F9`, `F11` or `F13` is held, the C64 does not see `Shift` (in BASIC: hold `F11`, then press `C=` and `Shift` together: the character set must not switch). Pressing `Shift` only after the F-key does not change the action of that key press.
* @TODO The shortcuts do nothing while the on-screen menu is open; `Help` still opens the menu, also while a message is visible.
* @TODO Deep call chains (the shortcuts run the menu invisibly and nest deeper than the menu itself, which is why QNICE has 64 instead of 32 register banks now): switch drive 9 on, mount a disk image on it and save a file to it from BASIC. While drive 9 still saves (yellow LED), press the key for `Mount drive 8`, change into a sub-folder in the file browser and mount an image. Repeat it with `Next disk drive 8` on a key while nothing is mounted on drive 8 (the file browser opens). Afterwards `Help` opens the menu, which looks and works as usual, and the file that was saved on drive 9 is intact.

A file that the core rejects leaves the mounted disk image alone:

* @TODO Mount a D64 on drive 8, save a small file to it from BASIC and wait until the saving is done. Press `Return` on the line of drive 8 and pick a `.d64` with a wrong size (for example a 40-track image, or a text file renamed to `wrong.d64`): the message about the file size appears. `Space`, then `Run/Stop`: the line of drive 8 still shows the name of the mounted disk image. Save another file from BASIC and wait for the saving: on a PC the mounted image contains both files, and `wrong.d64` is unchanged (same size, same content). Before WIP-V6-A22X3 the second save went into `wrong.d64`.
* @TODO The same, but pick a valid disk image after the rejected one instead of `Run/Stop`: it is mounted, the line shows its name, and saving works on it.
* @TODO An empty drive and a rejected file, then `Run/Stop`: the line still shows `<Mount>`.

`<Saving>` in the menu lines of the drives:

* @TODO Two drives saving at the same time: switch drive 9 on, mount a disk image with a different name on each drive and open the menu once (the lines read `8:` and `9:` plus the names). Close the menu, save a file to drive 8 and directly afterwards one to drive 9 (for example `SAVE"A",8:SAVE"B",9`), and press `Help` while both drives still save (both LEDs yellow): both lines show `<Saving>`. Keep the menu open until both are done: line `8:` shows the name of the image of drive 8 again and line `9:` the name of the image of drive 9. Before WIP-V6-A22X3 one of the two lines could show the name of the other image until the next mount.
* @TODO The same with one drive only: `<Saving>`, then the name again, as before.
* @TODO A drive that was mounted by a keyboard shortcut: mount a disk image on drive 8 with the key for `Mount drive 8` (or change it with `Next disk drive 8`) and do NOT open the menu. Save a file from BASIC and press `Help` while the drive still saves: the line shows `8:<Saving>`; when the saving is done it shows `8:` followed by the name of the image. Repeat it with an image whose name is longer than the menu is wide (the name ends with `...`). The line must never show the name without `8:`, and a long name must not run over the right border of the menu.

String ROM: the message strings of the QNICE firmware moved from the firmware ROM into a block RAM of their own (see "The string ROM" in `doc/developers/firmware.md`), so every text that the firmware prints on the serial terminal or on the screen takes a new path. Nothing changes for the user: all texts need to look exactly as in WIP-V6-A22X2. Connect a serial terminal (115200 baud, 8-N-1) for the items that mention the serial log.

String ROM, build:

* @TODO On the build machine (Linux), run `python3 M2M/rom/tests/strrom_test.py` once: it rebuilds the firmware with the local tools and checks the generated string ROM.
* @TODO On the build machine (Linux), run `python3 M2M/rom/tests/bankdepth_test.py` once: it ends with `BANKDEPTH TEST OK: deepest register bank level 41 (static), 64 banks, margin 22`.
* @TODO The Vivado log shows `String ROM: 9071/16384 characters in 198 strings.` and `Shell ROM: 20284/28672 words.`, and timing is met in every clock domain. Look at `qnice_clk` in particular: the register file of QNICE has 64 instead of 32 banks (see the keyboard shortcuts above), and the builds before had about 0.4 ns of slack in this domain. Compare the block RAM count with the WIP-V6-A22X2 build; expect about 100 tiles more: the bank cache for simulated cartridges adds 96 RAMB36 (issue #255), the string ROM about 4 tiles, and the firmware ROM, which is sized by its content, may need fewer tiles than before.

String ROM, serial log:

* @TODO Power on: the banner (`MiSTer2MEGA65 Firmware and Shell, ...`), the core name with the version, the configuration messages, the auto-load ROM lines, the video timing block and the memory statistics are complete and free of stray characters. `Free space in QNICE ROM` is about 8,400 words.
* @TODO With JiffyDOS selected as Kernal: the `JiffyDOS status:` block is printed, once with all three ROM files on the SD card and once with `jd-c1581.bin` missing.
* @TODO Debug console: hold Run/Stop and Cursor Up, press Help. The text `Entering MiSTer2MEGA65 debug mode.` appears with two addresses. Press `H`: the help text of the QNICE Monitor is complete. `M`, `D`, `7000`, `7010` dumps memory. `C`, `R` and the first of the two addresses returns to the core: the menu still opens and works.

String ROM, on-screen menu and messages:

* @TODO The menu, all submenus, the help pages and the file browser look and work as before.
* @TODO Mount a file with a wrong size as disk image (for example a text file renamed to `test.d64`): the message `A D64 disk image must be exactly 174848 bytes ...` appears, followed by `Press SPACE to continue.`; Space returns to the file browser.
* @TODO Load a `.crt` file that is larger than the cartridge memory (for example a 4 MB file of zeros named `big.crt`): the message `This .crt file is too large: it does not fit into the simulated cartridge memory.` appears in two lines inside of the frame of the window, followed by `Press SPACE to continue.`
* @TODO Load a broken `.crt` file (for example a text file renamed to `broken.crt`): the error message of the cartridge parser appears as before.
* @TODO Browse an SD card (or a folder structure) without any `.d64` or `.d81` file: the text `This core uses D64 and D81 disk images. ...` appears.
* @TODO Mount and unmount disk images on drive 8 and 9, load a `.prg` and a `.crt`, save something to a disk image: the serial log shows the usual messages (`Selected file:`, `Mounted disk image for drive #`, ...).

Version WIP-V6-A22X2 - TBD
--------------------------

@TODO: Test the Caps Lock turbo key (issue #261) and the new menu navigation (issue #258) on R3 and R6 at least (R4/R5 when available). Everything of WIP-V6-A22X1 below still applies. For measuring the speed use the same method as for A22X1 (section 3 of `doc/dev-turbo/TEST-PLAN.md`).

Caps Lock turbo:

* @TODO Caps Lock off (LED off): the core runs exactly the turbo setting of the `Model` submenu; check `Off`, `C128 4x` and `Smart 2x`.
* @TODO Caps Lock on (LED on): `Smart 4x`, whatever the menu says: with `Off`, with `C128 2x` (a program that leaves `$D030` alone is fast anyway) and with `Smart 2x` (faster than before). The summary line of the `Model` submenu keeps showing the menu setting.
* @TODO Caps Lock off again: back to the menu setting at once, no reset. Toggle quickly a few times while a program runs: no crash, no reset.
* @TODO The Caps Lock turbo stays on while the on-screen menu is open (press Help with the LED on; a running program keeps its speed) and while a file is loaded from the file browser.
* @TODO PAL and NTSC; switching the machine mode with the LED on resets the C64 as usual and it comes up in `Smart 4x`.
* @TODO The LED is on when the core starts (switch Caps Lock on in another core or in the MEGA65 core, then start the C64 core without a power cycle): the C64 runs in `Smart 4x` right from the start; Caps Lock off returns to the menu setting.
* @TODO Smart rules apply under Caps Lock: loading from a simulated drive, from the built-in floppy as 1581 and from a real IEC device works (turbo pauses during IEC activity); a real cartridge (EF3) keeps working.
* @TODO Holding Caps Lock for about a second makes the keyboard toggle it twice (LED off, then on again); the turbo follows the LED.
* @TODO Typing in BASIC: Caps Lock has no other effect on the C64 (no shifted letters).

Menu navigation:

* @TODO In the main menu and in every submenu (including the nested HDMI and OSM submenus): Cursor left jumps to the first item, Cursor right to the last item (`Close Menu` or `Back`).
* @TODO `Model` submenu with turbo `Off` (the `Turbo speed` block is hidden) and with `Smart`: Cursor right jumps to `Back`, Cursor left to `PAL`.
* @TODO Help screens and file browser keep their own meaning of Cursor left/right (previous/next page).

Version WIP-V6-A22X1 - TBD
--------------------------

@TODO: Test the turbo modes (issue #87) on R3 and R6 at least (R4/R5 when available), in PAL and in NTSC. `Turbo mode` (`Off`, `C128`, `Smart`) and `Turbo speed` (`2x`, `3x`, `4x`) are in the `Model` submenu; changing them never resets the C64. Where timing matters, test with `HDMI: Flicker-free` on and off. Measure the effective speed instead of assuming the nominal factor (I/O, badlines and sprite DMA keep C64 timing), see section 3 of `doc/dev-turbo/TEST-PLAN.md`. Items marked **(community)** are for Boris and other community testers, who get asked on GitHub (#87) when WIP-V6-A22X1 is ready. The design is in `doc/dev-turbo/TURBO-SPEC.md`.

Regression with turbo `Off`:

* @TODO The usual demo set (`tests/demos.md`), a few games, hardware and simulated cartridges: identical to WIP-V6-A22.

C128 mode:

* @TODO **(community)** Rescue on Fractalus, patched by Boris (MagicDesk `.crt`, https://webdrive.commodoregames.net/SHARE_AL9YKJD5OG), in `2x` and `4x`: faster 3D, correct picture. Once as a simulated cartridge, once from a real cartridge (KFF or EF3).
* @TODO **(community)** Uridium+ (uses the C128 2 MHz mode: more background stars).
* @TODO **(community)** The original Rescue on Fractalus (reportedly fails on a real C128 because it touches `$D030`): see what happens in C128 mode.
* @TODO Software that never touches `$D030` stays at 1 MHz: a demo with C128 mode on behaves exactly like `Off`.
* @TODO `PRINT PEEK(53296)`: 255 with C128 mode off; 254 with C128 mode on; `POKE 53296,1` switches turbo on, `POKE 53296,0` off again.
* @TODO The `$D030` bit survives menu changes and is cleared only by a C64 reset: `POKE 53296,1` with turbo `Off`, then select `C128`: the turbo is on at once; switch to `Off` and back to `C128`: still on; reset the C64: off. This is MiSTer behavior.
* @TODO In C128 mode a program that reads `$D030` to detect a C128 sees one (254 instead of 255) and may take its C128 code path: try a program with such a check, if one is at hand.

Smart mode:

* @TODO **(community)** Test Drive II (the game behind #87) in `2x` / `3x` / `4x`.
* @TODO Loading and saving: simulated 1541 (D64 with the standard loader, a fastloader game, `SAVE`), simulated 1581 (D81), the built-in floppy drive as 1581, JiffyDOS (`@$` and a JiffyDOS load), a real drive or SD2IEC on the IEC port.
* @TODO **(community)** Rescue on Fractalus (patched) in Smart: screen corruption expected; this documents why such software needs C128 mode.
* @TODO **(community)** Koronis Rift V2.1 beta (EasyFlash `.crt`, https://webdrive.commodoregames.net/SHARE_BGVKGUOOR4) in Smart `4x`: does its C64 Ultimate speed check pass, and if so, does its 4 MHz version play correctly? Holding left SHIFT at the title picture skips the check.
* @TODO A timing-critical demo in Smart: breaks as expected (for the documentation).

Real cartridges in turbo (C128 and Smart, `2x` and `4x`, R3 and R6). Every failure here is a bug to fix: real cartridges stay usable in turbo.

* @TODO **(community)** KFF with both patched games (exercises the cartridge timing fix of `TURBO-SPEC.md` section 2.2).
* @TODO EF3: menu, then start a game; on R3/R3A/R4 the EF3 reset detection (`cartridge_heuristics_inst`).
* @TODO EF3 on R3/R3A/R4 in Smart mode (`2x` and `4x`): start a game from the EF3 menu. The C64 resets and the game starts; the core keeps the turbo off while the EF3 detection is armed.
* @TODO Writes to a real cartridge happen exactly once in turbo (Ultimax writes, flash command sequences): in Smart `4x`, write an EasyFlash `.crt` to an EF3 with EasyProg (or another flash tool), let it verify the flash content, then start the written program. **Use a spare cartridge:** a failed write sequence can leave the flash in an unusable state.
* @TODO A freezer (Action Replay, Retro Replay or Final Cartridge III): freeze and resume in turbo.
* @TODO IDE64 (Ultimax unmapped path).
* @TODO GMod2.
* @TODO A hardware REU with DMA (REU Grande or 1764): DMA forces turbo off.
* @TODO A hardware REU transfer that a write to `$FF00` starts (command register with the `$FF00` trigger, for example a small test program that sets up the transfer and then writes to `$FF00`), in Smart `4x`: the transfer starts and the data is correct.

Simulated cartridges and REU:

* @TODO Bank-switch-heavy simulated cartridges (EasyFlash, GMod2, Magic Desk) in `4x`.
* @TODO Simulated REU on R3 and R6 in `4x`: a REU test program (for example the CMD REU test used in #259) and a REU game or demo (R3 shares the HyperRAM with the HDMI scaler).
* @TODO Simulated REU together with a simulated cartridge.

Clocks and drift:

* @TODO The 1541 drift tests and the programs of #2 (Input 64 1/1985) in `2x` / `3x` / `4x`, with `HDMI: Flicker-free` on and off: unchanged behavior expected.
* @TODO TOD accuracy (10 minutes against a stopwatch) with turbo `4x`, PAL and NTSC: same result as with turbo `Off`.

OSM and settings:

* @TODO Summary line: `Model: PAL` (turbo `Off`), `Model: PAL C128 2x`, `Model: NTSC Smart 4x`.
* @TODO The `Turbo speed` block (headline, `2x` / `3x` / `4x` and the blank line above it) is hidden while turbo is `Off` and appears for `C128` and `Smart`; the menu never shows two blank lines in a row.
* @TODO Changing turbo mode or speed does not reset the C64 and takes effect immediately.
* @TODO PAL/NTSC switch with turbo on: the machine-mode reset happens, the turbo setting stays, the `$D030` bit is cleared.
* @TODO Config-file persistence: select `Smart` and `4x`, save the settings, power cycle: both are restored, and the summary line shows them.
* @TODO A config file copied from WIP-V6-A22 may carry a turbo setting: A22 had the turbo items selectable but inactive, so a turbo choice made there becomes active in this version. Check the `Model:` summary line after the first start with such a file.

Version WIP-V6-A22 - TBD
------------------------

@TODO: Test the NTSC machine mode (issue #181) on R3 and R6 at least. NTSC is selected in `Model > NTSC`; every change of the machine mode resets the C64 automatically. In NTSC the HDMI submenu offers `16:9 720p 59.94 Hz`, `4:3 480p 59.94 Hz`, `5:4 480p 59.94 Hz` and the NTSC twin of `HDMI: Flicker-free`. The design, including the expected clocks and frame rates, is in `doc/developers/vic-ii.md` and `doc/developers/video.md`.

* @TODO PAL regression: power on in PAL, all three PAL HDMI modes, `HDMI: Flicker-free` on and off, VGA `Standard` and both 15 kHz modes, the usual demo set. Nothing may differ from WIP-V6-A21.
* @TODO Switch to NTSC in `Model`: the C64 resets automatically and `PRINT PEEK(678)` (`$02A6`) prints 0; switch back to PAL: it prints 1. The HDMI submenu shows only the items of the active machine mode.
* @TODO NTSC on HDMI: `16:9 720p 59.94 Hz`, `4:3 480p 59.94 Hz` and `5:4 480p 59.94 Hz`. The display reports 59.94 Hz (720p shows as 59.93 Hz on displays that print two decimals). HDMI audio has no periodic dropouts over 10 minutes in each mode.
* @TODO NTSC on VGA with `HDMI: Flicker-free` off: `Standard` (31.47 kHz, the true 59.83 Hz; with flicker-free on 59.94 Hz is expected instead) on a 60 Hz-only VGA monitor; the 15 kHz modes with HS/VS and with CSYNC on a CRT or a 15 kHz-capable display. Watch the vertical sync stability: like on MiSTer, the NTSC vertical sync has no vertical front porch.
* @TODO OSM in NTSC: the whole options menu, a help page and the file browser are fully visible on VGA (31 kHz and 15 kHz), on 720p59.94 and on both 480p items, at OSM scaling 100 % and 50 %.
* @TODO `HDMI: Flicker-free` in NTSC: with it on, smooth horizontal scrolling (for example the Ballblazer or Skate or Die intro) has no periodic stutter; with it off, a stutter about every 9 s is expected (59.826 Hz content on a 59.94 Hz output).
* @TODO The programs from the Discord discussion in NTSC: Ballblazer (60 Hz motion), M.U.L.E. (music tempo), Impossible Mission (speech pitch and speed), Maniac Mansion (aspect, music), Skate or Die (sampled intro), Beachhead (the score-line raster glitch reported by KeithHenrickson-Retro in PAL: check that the score line is stable in NTSC). Plus the PAL re-check of issue #2 and of the programs from issue #2 in PAL, as requested in issue #181.
* @TODO 1541 loading in NTSC: a D64 with the standard loader, a fastloader game, and `SAVE` to a D64 (also with `HDMI: Flicker-free` on); the same with a D81 on the simulated 1581.
* @TODO TOD accuracy in NTSC: switch `HDMI: Flicker-free` off for the standard under test, set the TOD clock (CIA1 `$DC08-$DC0B`, the 50/60 Hz bit in `$DC0E` as the program expects) and let it run 10 minutes against a stopwatch: deviation below 1 s. Repeat in PAL. With `HDMI: Flicker-free` on (the default) expect about +1.1 s per 10 minutes in NTSC and about -1.5 s per 10 minutes in PAL; that is by design, because flicker-free shifts the speed of the whole machine.
* @TODO JiffyDOS in NTSC: `Kernal > JiffyDOS` with the JiffyDOS 1541 ROM; `@$` and a JiffyDOS load.
* @TODO Config-file persistence: select NTSC, save the settings, power cycle: the core starts directly in NTSC, without a PAL start-up screen (`PRINT PEEK(678)` prints 0); the NTSC HDMI mode and the NTSC flicker-free setting are restored.
* @TODO GEOS real-time clock in NTSC (`GEOS Real-Time-Clock` on): GEOS shows the correct time after 10 minutes.
* @TODO Mode change while a D64 write-back is pending (drive LED yellow, `<Saving>` shown): the reset happens after the write-back and the image on the SD card is intact.
* @TODO Hardware cartridge in NTSC (an EF3 menu, a 1541 Ultimate II+ or similar): the cartridge starts after the automatic reset.
* @TODO HyperRAM bandwidth on R3/R3A (risk 4 in `doc/dev-ntsc/NTSC-SPEC.md`): NTSC, `16:9 720p 59.94 Hz`, `HDMI: Flicker-free` on, simulated REU on. Run a REU-heavy demo (for example Treu Love with `TreuLove_ForReal1750Reu.d64`, or the REU demo Zelda, see "Dedicated REU tests" in the Version 5.2 section below) for 10 minutes; then a bank-switching EasyFlash `.crt` loaded from the SD card for 10 minutes; then the Final Cartridge III freezer with simulated REU (issue #214). Expected: no picture tearing, no REU errors, no cartridge hangs, flicker-free stays locked. Repeat everything with `4:3 480p 59.94 Hz`.

Version WIP-V6-A21 - TBD
------------------------

@TODO: Test writing to real disks with the `Internal 1581` (issue #244). WIP-V6-A21X1 writes sectors (`SAVE`, scratch, rename, `VALIDATE`, copy programs, GEOS) and formats real disks (`N0:`, the WD1772 Write Track). Media: new old stock DD blanks only, labelled; originals and anything irreplaceable stay write-protected (tab hole open). Board order: R3 first, then R6. Every step names its expected observation; an observation outside it stops the round, which goes back to simulation with the dump. Dump the diagnostic device in the same session as the step (`MD 7000 703F` and `MD 7080 709D`, see `doc/developers/1581-diagnostics.md`). The full protocol, including what to suspect when a step fails, is in `doc/dev-fdd/WRITE-PLAN.md`, sections 5 and 6.

Bench round 1 (WIP-V6-A21X1, sector writes):

* @TODO Read regression first: the A18X2 read recipes (directory, `LOAD`, a file on side 1, a disk written by a genuine 1581 if available) must behave unchanged. If not, the integration regressed the read path: stop.
* @TODO Power on, `Internal 1581` on drive 8, a formatted disk with the tab hole **open** (protected): `SAVE"T",8` must end in `26, WRITE PROTECT ON`. `CNT_WR_GATE` (`0x8A`) stays 0 and `WR_STATE` (`0x80`) bit 7 (`wr_ok`) reads 0. `CNT_WR_WP` (`0x8E`) stays 0 as well: the DOS reads the tab when it logs the disk in and then refuses the write by itself, without a write command to the WD1772. (The counter only counts when the hole is opened after the disk was logged in: then it reads 3, one per attempt of the DOS.) If the gate opened: stop everything.
* @TODO Close the tab hole (writable) and wait one second: `WR_STATE` bit 7 reads 1.
* @TODO On a disk that is already 1581-formatted (by the MEGA65 core or by a real 1581), `SAVE"T",8` a 2-block program. The status line shows `Writing` during the flush. `CNT_WR_SECT` (`0x86`) grows by a multiple of 10 (one flush of ten sectors per touched side), `WR_GATE_CYC` (`0x83`/`0x84`) reads 849,600 (`F6C0`/`000C`), `CNT_WR_LOST` (`0x8C`) and `CNT_WR_ABORT` (`0x90`) stay 0, `WR_FIRST_MARGIN` (`0x96`) is 18 or more, `WR_DRQ_MARGIN` (`0x97`) is 1 or more, and the trace ring shows each flush as Read Address, Read Address, ten writes starting at the sector after the one under the head, Read Address. Ten reads follow only if the DOS's verify is on for this disk: it is on for a disk formatted by a 1581 or by this core and off for a disk formatted by the MEGA65 core (`HEADER`); `OPEN 15,8,15,"U0>V1":CLOSE 15` switches it on until the disk is logged in again.
* @TODO `LOAD"T",8` after a power cycle, then `VALIDATE`: the program loads and the DOS reports `00, OK,00,00`.
* @TODO Save a 30-block file that spans both sides, load it back and compare it byte by byte.
* @TODO paich64's `SAV-WRITE` with a D81 on drive 8 and the `Internal 1581` on drive 9, run 0: completes, every file audits clean, the counters behave as in the 2-block step.
* @TODO Eject the disk in the middle of a `SAVE` (sacrificial disk): the DOS reports an error (`74, DRIVE NOT READY`), nothing hangs, and the next disk works. The disk keeps an unclosed file of 0 blocks (`*` in the directory). `CNT_WR_ABORT` grows by one and `WR_LAST` (`0x81`) shows reason `0x08` only if the eject cut a write that was running: a `SAVE` writes in bursts of about a quarter of a second, and most ejects fall between two bursts.
* @TODO Press reset in the middle of a `SAVE`: nothing hangs after the reset and the next `SAVE` works. As with the eject, the abort counters only move if the reset cut a running write.
* @TODO Mode-change gate: while the drive writes (status `Writing`) or while its motor still runs, a change of the drive mode in `Drive Settings` must be refused.
* @TODO Referee: the disk of the 30-block step read by an independent reader (the MEGA65's own core with `DIR` and `DLOAD`, a real 1581, or a Greaseweazle `commodore.1581` decode compared with the source D81): directory and file identical.

Bench round 2 (format):

* @TODO `OPEN 15,8,15,"N0:ALPHA,A1":CLOSE 15` on a blank: the status line shows `Format`, `CNT_WR_TRACK` (`0x88`) reads 160, `CNT_WR_LOST` stays 0, `WR_TRK_CYC` (`0x98`/`0x99`) is about 9,990,000, the DOS's own verify passes, the DOS reports `00, OK,00,00` and the directory shows 3160 blocks free.
* @TODO Fill the disk with files, `VALIDATE`, power cycle, load some of them: all OK.
* @TODO Format a disk that was formatted by the MEGA65 core before, and one that was written by a real 1581: both OK.
* @TODO Referee on the formatted and written disk: passes.

Community recipes (Discord; each report pastes back the diagnostic dump and the step at which it was taken):

* @TODO R1 Save and load: a short program to a blank DD disk (tab hole closed), power cycle, load, `LIST`: identical.
* @TODO R2 Write protect: the same with the tab hole open: `26, WRITE PROTECT ON`, nothing written (`CNT_WR_GATE` unchanged).
* @TODO R3 Stress: `SAV-WRITE` with the `Internal 1581` on drive 9 and a D81 on drive 8, then the other way round; report the audit result and the dump.
* @TODO R4 Format: `OPEN 15,8,15,"N0:MYDISK,ID":CLOSE 15` on a blank; time it (a real 1581 takes roughly 75 to 105 s, typically 90 s); the directory shows 3160 blocks free; fill the disk; validate.
* @TODO R5 Copy a D81 to a real disk and back with a 1581 copier (drive 8 = D81, drive 9 = `Internal 1581`), then copy the real disk to a fresh D81 and compare the two D81 files on the PC.
* @TODO R6 JiffyDOS: R1 and R5 with `jd-c64.bin` and `jd-c1581.bin`.
* @TODO R7 GEOS: boot GEOS, save a document to the real disk, reboot, open it.
* @TODO R8 Referee: anyone with a real 1581 or a Greaseweazle reads a disk written in R5 and reports back (with the `.d81` or `.scp` file).
* @TODO R9 Reads still fine: disks written by a genuine 1581 still read.

Version WIP-V6-A20 - TBD
------------------------

@TODO: Test the two simulated drives 8 and 9 and the new per-drive
`Drive Settings` submenu (issues #93 and #90). The main menu now shows
dependent entries per drive: `8:<Mount Drive>` / `9:<Mount Drive>` while the
drive is in one of the two "Disk Image" modes, `8:Internal 1581` /
`9:Internal 1581` (with the live physical-drive status in the trailing field)
while it is in "Internal 1581" mode, and no entry at all for a drive that is
`Off`. Factory defaults (since A20X2): drive 8 = `Disk Image: If mounted`,
drive 9 = `Off`, both `Unmount on reset` items on. So out of the box there is
exactly one drive on the IEC bus and the main menu shows no drive-9 entry at
all - multi-drive is a conscious choice the user has to make in
`Drive Settings`, because some fastloaders and demos do not cope with a second
device on the bus.

* Out-of-the-box regression (the reason for the A20X2 default change): with a
  freshly generated config file, the core must behave exactly like the
  single-drive builds up to A18X2. Re-run the fastloader and demo tests from
  [demos.md](demos.md) that are known to be sensitive to a second IEC device,
  plus a JiffyDOS load, and compare against A18X2. Then switch drive 9 to a
  `Disk Image` mode and confirm the affected titles fail the same way they do
  on a real C64 with two drives attached - that is expected, not a bug.

* Mount D64 and D81 images on drive 8, on drive 9, and on both at the same
  time. LOAD and SAVE on both drives and verify on the SD card that the data
  landed in the correct image: upstream M2M issue #57 describes cross-wired
  drives (drive 8 serving the track drive 9 asked for) which the new
  index-preserving wiring in `main.vhd` prevents; this is the key test for it.
* Write to both drives in one session, let both caches flush (yellow drive-LED
  phases), power-cycle and verify both images are intact, including the last
  byte of a written track (upstream M2M issue #52).
* Change and save OSM settings while zero, one and two drives are mounted and
  while a cache is dirty: exercises the formerly endless all-vdrives
  dirty-check loop of the settings-save path (upstream M2M issue #58) - the
  Shell must never freeze and must save once the caches are clean.
* `Disk Image: Always`: with no image mounted the drive must answer on the IEC
  bus like a real drive without a disk (e.g. an error blink / DEVICE NOT
  PRESENT free operation), and mounting must work as usual.
  An unmounted drive must always be a 1541, whatever was mounted before: mount
  a D81 on the drive, unmount it, then read the error channel (e.g.
  `OPEN 15,8,15:INPUT#15,A,B$,C,D:PRINT A,B$,C,D:CLOSE 15`); the answer must
  name the 1541 (stock DOS: `73,CBM DOS V2.6 1541,00,00`), not the 1581. Then,
  still with nothing mounted, load the 4k intro "Boo" by Reflex through the
  PRG loader (issue #88): it runs code on the 1541 CPU and must work in this
  state too.
* `Internal 1581` on either drive: the physical drive must appear as IEC
  device 8 or 9 accordingly, with the live status (`Motor`, `Head`, `Reading`,
  `Busy`) shown on the main-menu line. Selecting it on one drive while it is
  active on the other must automatically switch the other drive to
  `Disk Image: If mounted` (there is only one physical mechanism). The
  symmetric idle-gate must refuse mode changes while either the physical drive
  or an image drive is mid-access or holds unsaved data.
* `Off`: the drive must be completely silent on the IEC bus so its device
  number can be used by a real drive or an SD2IEC on the hardware IEC port
  (with `IEC: Use hardware port` enabled).
* `Unmount on reset` switched off: a mounted image must survive a soft reset
  (reset button short press and OSM-triggered resets) with the menu still
  showing the image name; a long-press hard reset must always unmount.
* Config file: `OPTM_SIZE` grew from 170 to 189 and the version changed, so a
  new config file (named after the current `CORE_VERSION`, e.g.
  `c64mega65-WIP-V6-A20X2.cfg`) must be generated with
  `M2M/tools/make_config.sh` - verify all settings incl. the new Drive
  Settings persist across reboots.
* SIMCRT regression: the HyperRAM map was retuned (M2M framework region 4 MB
  to 3 MB, adversarially validated against the ascal scaler footprint), the
  CRT staging pool moved and grew to 2.90 MB, and every region boundary now
  has an explicit 8 kB guard window. Load a small `.crt`, a 1 MB EasyFlash
  `.crt` and a 2 MB MD2 `.crt` on an R3 machine while both drives are
  mounted, and re-test SIMREU, to prove the regions do not overlap.
* Drive-steal stress (adversarial-review residuals, static analysis only so
  far): move `Internal 1581` back and forth between drives 8 and 9 many
  times, with and without a real disk in the physical drive, immediately
  after physical-drive activity (motor still spinning down) and with a D81
  image still mounted on the stolen drive. Expected: no phantom head steps,
  no spurious error blinks, the physical drive re-appears with a
  disk-change indication, and the stolen drive keeps serving its D81
  correctly. This exercises the toggle re-encoders in `c1581_multi.sv`, the
  phys switch sequencer in `main.vhd` and the clear-before-set steal in the
  Shell, none of which have a testbench yet.
* Corrupt/older config file: restore a config saved by a pre-A20 build (or
  a deliberately corrupted one). The core must come up with at most one
  drive in `Internal 1581` mode (RTL one-hot guard keeps the lower drive)
  and the menu must recover once the user touches the Drive Settings.

* A20X3: silent sector loss on the simulated 1581 (issue #248). The WD1772
  emulation gave the drive CPU at most one byte-time for the first byte of a
  sector write; when the host acknowledge of the previous sector landed the
  next command on the sector header, the sector was written shifted by one
  byte under a clean status and the 1581 DOS silently dropped the rest of the
  track-side write-back. Gate: paich64's `SAV-WRITE` stress run (D64 on
  drive 8, D81 on drive 9, run 0, 50/60 records, 10/20 files) must complete
  on an R3/R3A and an R6, and every file must pass his sector-level audit;
  repeat with two D81s and with the D81 on drive 8. Then the usual D81
  smoke tests (LOAD/SAVE/verify, directory, JiffyDOS 1581) to confirm that
  reads and the physical-1581 path are unchanged.

Version WIP-V6-A19 - TBD
------------------------

@TODO: Test the reworked master-volume control (issue #85). The OSM "Volume"
slider went from 10% to 5% steps (21 positions, 100% down to 0%) and is now
actually wired to the audio path with a perceptual, loudness-linear taper: each
5% step is a 5 percentage-point change in *perceived* loudness, so 50% sounds
half as loud as 100% (-10 dB), 25% a quarter (-20 dB) and 0% is silence.

* Confirm the slider attenuates audio identically on **both** outputs: HDMI and
  analog (VGA 3.5 mm line-out). The gain is applied once in `main.vhd` ahead of
  the audio split in the framework, so both paths should track.
* Confirm 100% is bit-transparent (no perceived loss versus earlier releases,
  where the volume was effectively fixed at full scale).
* Confirm 50% is roughly half as loud and 0% is fully muted.
* Regression-check the OSM items whose control bits shifted by +10 when the ten
  extra volume steps were inserted: `CIA: Use 8521`, `OSM Scaling`,
  `GEOS Real-Time-Clock` and the `VIC-II model`. Their behavior must be
  unchanged.
* Config file: `OPTM_SIZE` grew from 160 to 170, so any existing saved-settings
  config file must be regenerated with `M2M/tools/make_config.sh` or the
  on-screen settings will no longer persist across reboots.

@TODO: Test the now switchable GEOS Real-Time-Clock (issues #133, #164 and
#187). In "Advanced Settings" the item formerly labeled `RTC for GEOS` is now
called `GEOS Real-Time-Clock` and it is actually wired: it connects the emulated
PCF8583 to the cassette port. It defaults to off, so out of the box the core
behaves like V5.1 and earlier, which had no RTC at all; V5.2 had it permanently
on and no way to switch it off.

* With the item **off**, the C64 must see an empty cassette port again. Re-run
  the cases that regressed when the RTC was permanently on in V5.2: TRAP16 and
  TRAP17 of the C64 Emulator Test Suite V2.15 (#133), the demo "Double Density"
  (#164), the demo "Old Men in Used Cars" (#135) and the game "Jupiter Fracture"
  (#187).
* With the item **on**, GEOS must pick up date and time from the MEGA65 RTC
  again (install the F83 driver, then check the GEOS clock; see
  `doc/GEOS_WITH_THE_C64_CORE.pdf` and `doc/RTC.md`).
* Toggling the item must take effect without a core restart, and the setting
  must survive a reboot once the settings are saved.
* Note that while the RTC is on, the tape-port incompatibilities above are
  expected to come back - that is exactly why the switch exists and why it
  defaults to off.

@TODO: Test the simulated RR-Net (issue #234) and its new OSM section. In
"Advanced Settings" the former single `SIM-RRNET` checkbox became a radio group
below a yellow `RR-Net` headline: `Off` (the default), `On: MK2`,
`On: MK3 & Std ROM` and `On: MK3 & Custom ROM`.

* Confirm that each of the three `On` entries switches the simulated CS8900A on
  and that `Off` switches it off again. Changing any of these forces a core
  reset.
* Confirm the radio behavior itself: exactly one entry selected at a time, `Off`
  after a fresh config file, and the choice surviving a reboot once the settings
  are saved.
* No wired menu item moved: every `C_MENU_*` control bit sits below the new
  block, so only the items after it shifted. A quick sanity pass over
  `About & Help` and `Close Menu` is enough.
* Config file: the new lines grew `OPTM_SIZE` further, so the regeneration
  note above applies to this change as well. See the VIC-II item below for
  the final count.

@TODO: Test that the removed VIC-II submenu left nothing behind (issue #120).
"Advanced Settings" no longer has a `VIC-II: %s` entry with its `656x/NMOS`,
`856x/HMOS` and `856x/old HMOS` options. The submenu was never wired, so the
picture must be bit-identical to before: the core keeps the hardcoded old-HMOS
`variant` that paich64 regression-tested, and `mode6567old`/`mode6572` stay at
`'0'`. Background is in `doc/developers/vic-ii.md`.

* Confirm "Advanced Settings" now reads `GEOS Real-Time-Clock`, `OSM: %s`,
  `CIA: Use 8521 (C64C)`, the `RR-Net` block and then `Back` - with no VIC-II
  entry between the CIA line and the RR-Net block.
* Confirm the remaining nested submenu `OSM: %s` still opens, scales the OSM
  and returns via its own `Back`, since it is now the only region nested
  inside Advanced Settings.
* Regression-check the OSM items whose control bits moved when the eight
  VIC-II lines gave way to the seven `RR-Net` lines: the four `RR-Net` entries
  are the only wired ones in that block, everything above `CIA: Use 8521` is
  unaffected and everything below it shifted down by one.
* Confirm no color-rendering change: mid-line border/background color writes
  (the "grey dot" scenarios) must look exactly as they did before this change.
* Config file: `OPTM_SIZE` ends up at 189 for this release, so regenerate the
  config file with `M2M/tools/make_config.sh` as noted above.

Version WIP-V6-A18X2 - 2026-07-18
---------------------------------

WIP-V6-A18X2 (`d94fa73`) was released to the community as an explicitly
identified Alpha build.

* Build availability: PASS for R3, R4, R5 and R6; all four artifacts were
  produced and distributed
* R3 reader qualification: PASS in the controlled simulation/hardware campaign,
  with additional positive community reports covering three physical 1581 disks
* R3 JiffyDOS/internal-1581 compatibility: PASS; Mike351 reported JiffyDOS and
  the internal physical 1581 working without issue on WIP-V6-A18X2. The report
  did not state whether `jd-c1581.bin` was loaded, so stock-ROM fallback versus
  accelerated JiffyDOS-1581 remains to be distinguished if that detail matters
* R4/R5/R6 functional reader qualification: PENDING community feedback over the
  following days and weeks; artifact availability alone is not a functional pass
* Physical disk writes remain deliberately unsupported in this Alpha

Version WIP-V6-A18X1 - TBD
--------------------------

@TODO: Test the experimental read-only internal-1581 read path (#90). This is
the first hardware bring-up of the MEGA65's internal 3.5" drive as a physical
Commodore 1581 behind drive 8. Simulation and extensive R3 testing have passed;
on 2026-07-19 Discord tester Mike351 additionally reported a correct directory
and successful PRG load from a test/demo disk originating with his genuine
1581, followed by successful demo execution from a second 1581-formatted
floppy. On 2026-07-20 a second tester, dejavu4u2, independently reported loading
a GEOS 1581 disk from another physical 3.5-inch floppy in the internal drive.
A separate CBM-subpartition concern from nobruinfo was withdrawn after he found
an incorrect Wedge command and a malformed on-disk partition track/sector chain;
the BASIC command-channel test behaved as expected, so this was not a core
defect. Complete the remaining items below and ensure all four board bitstreams
build (R3/R4/R5/R6; functional read testing is on R3):

* Source select: with a DD disk in the internal drive, switch on "Use internal
  1581" in the disk-mount menu and confirm drive 8 now talks to the physical
  drive (motor spins up, drive responds); switch it off again and confirm
  drive 8 is served from the mounted disk image once more (the previously
  mounted image is preserved across the switch)
* Source select WITHOUT a mounted image: from a fresh boot with no disk image
  mounted at all, switch on "Use internal 1581" and confirm drive 8 comes
  alive and reads the physical disk (the drive must NOT stay in the
  held-in-reset state that unmounted image drives normally have); switching it
  off again with nothing mounted returns drive 8 to "device not present"
* Media revalidation on source switch: with a D81 mounted, load the directory
  from the image, switch to the internal drive and `LOAD"$",8` again - the
  REAL disk's directory must appear (not a stale copy of the image's); switch
  back and confirm the image's directory returns likewise
* Read directory: `LOAD"$",8` then `LIST` returns the real disk's directory
* Load a program: `LOAD"<name>",8` (and `,8,1`) loads and runs a program off
  the physical disk
* Record-not-found: reading a file or sector that is not present, or a track
  the head cannot find, fails cleanly with a DOS error instead of hanging, and
  the drive recovers for the next access
* Disk-change and write-protect sensing: ejecting and re-inserting a disk is
  noticed (the next access reads the new disk, not a stale one) and a
  write-protected disk is reported as protected; confirm the assumed pin
  polarities on R3 (see the change_o / write-protect NOTEs in
  physical_1581_inputs.vhd)
* QNICE `0x0108` diagnostic device: follow doc/developers/1581-diagnostics.md to read
  the register bank from the QNICE monitor - SIGNATURE reads `0x1581`, the index
  period settles near one revolution while the motor is on, CNT_READOP climbs on
  each load and LAST_RESULT is `0x0000` after a clean read; use CNT_RNF,
  CNT_CRCERR, GAP_MIN and GAP_MAX to triage any read trouble
* Image-mode regression, MUST be unaffected: with "Use internal 1581" OFF, the
  existing `*.d64` (1541) and `*.d81` (1581) disk-image mount / directory / load
  / write / flush / power-cycle behaviour is exactly as before - the physical
  path must be completely transparent when it is not selected. Automated gate:
  `CORE/C64_MiSTerMEGA65/rtl/iec_drive/tb_fdc1772_image.sv` holds
  `phys_mode=0`, locks shared WD register behavior to early reference commit
  `88c09d2`, and reads all ten directory-track sectors in ROM order through the
  real image/SD buffer crossing. Reference and fixed transcripts must match;
  the `b2bd629`/unfixed-HEAD negative control must fail the image readback check
* Idle-gate (symmetric): toggling "Use internal 1581" is ignored in BOTH
  directions while drive 8 is busy - switching to image mode is blocked while
  the physical drive reads/steps/spins, and switching to the internal drive is
  blocked while the image drive is active or its write cache is still being
  flushed (yellow drive led); once the drive is quiet the toggle works again
* Not expected to work yet (this is the read-only milestone): writing, saving,
  scratch/rename and formatting to the internal drive - these are the next
  milestone

Version 6.0 - TBD
-----------------

@TODO: Test the new multi-level on-screen-menu (#189, M2M V2.1.0 nested
submenus, see doc/path-to-OSM-submenus.md section 10 for the full plan).
Before any hardware test, run the headless regression suite, which must
pass: `python3 M2M/rom/tests/menu_test.py run` (builder equivalence vs. the old
parser, structure/validation fixtures, scripted navigation of the whole V6
menu in the QNICE emulator) and `python3 M2M/rom/tests/menu_test.py verify`
(config.vhd/mega65.vhd indices vs. the golden model). On hardware:

* Navigate main menu -> Advanced Settings -> OSM Scaling and back twice:
  leaving lands the cursor on " OSM: %s" and then on " Advanced Settings"
* Run/Stop pops exactly one level from a sub-submenu (OSM Scaling /
  VIC-II / HDMI Filter), pops to the main menu from a depth-1 submenu and
  closes the OSM at the main menu
* Close the OSM with Help while inside the VIC-II sub-submenu, reopen:
  still inside that sub-submenu, cursor preserved
* Mount a disk image, write to it, then enter a sub-submenu while
  `<Saving>` shows: the background redraw keeps level and cursor
* All %s summaries show the selected item of their own submenu at every
  level, including both " HDMI: %s" headings (display mode vs. filter)
* All pre-V6 features still react: every entry of Expansion Port, HDMI
  display modes/flicker-free/DVI/filter/zoom, VGA modes, SID settings,
  IEC, Kernal selection, OSM scaling, CIA model, flip joystick, REU,
  improve audio, PRG/CRT/D64 loading (the new Model/Turbo/Volume/RTC/
  VIC-II/NTSC entries are intentionally silent placeholders)
* Settings save/restore across a power cycle with the new 170-byte
  config file `/c64/c64mega65-<CORE_VERSION>.cfg` (re-generate it with
  M2M/tools/make_config.sh)
* Provoke each authoring fatal once in a scratch config.vhd: unbalanced
  brackets (boot fatal with item index), OPTM_G_START inside a submenu
  (boot fatal), oversized submenu view (serial-console warning only)

@TODO: Test the new smart dependencies (#229, M2M V2.1.0 OPTM_DEP, see
doc/path-to-OSM-dependencies.md section 8). The headless suite already covers
the algorithms: `python3 M2M/rom/tests/menu_test.py run` includes the
optm_deps_test testbed (resolution, the five boot fatals, the OPTM_DEP_OK
predicate via the builder and the %s walk) and a dependency navigation
scenario, and `python3 M2M/rom/tests/menu_test.py mutate` proves every
dependency code path is covered (it must report "ALL ... MUTANTS KILLED").
`verify` checks the OPTM_DEP() tags in config.vhd against the model and, when
ghdl is installed, drives the real config.vhd SEL_OPTM_DEPS decoder and checks
its raw output against the model (also available standalone as
`menu_test.py ghdl`). On hardware (the V6 menu wires PAL/NTSC in the Model
submenu as the mother of the HDMI display-mode and flicker-free lines):

* Open the HDMI submenu with PAL selected: only the three PAL display modes
  (16:9/4:3/5:4 50 Hz) and the PAL flicker-free + Raw 50.1 Hz lines show;
  the " HDMI: %s" heading summarizes the selected PAL mode
* Switch to NTSC in the Model submenu, reopen HDMI: now only the three NTSC
  modes (59.94 Hz) and the NTSC flicker-free line show, Raw 50.1 Hz is gone,
  and the heading summarizes the selected NTSC mode
* The menu reflows immediately when the mother changes in a shared view and
  the cursor never lands on a hidden line
* Per-mode memory: a PAL HDMI choice and an NTSC HDMI choice are each
  remembered across PAL<->NTSC switches and across a power cycle (the hidden
  lines keep their config-file byte)
* On the serial console the boot log reports "Smart dependencies (OPTM_DEP):
  ON"; an unmodified other-core config.vhd reports "OFF" and behaves as before
* Provoke each dependency fatal once in a scratch config.vhd: a missing
  mother group, an out-of-range item index, a mixed group, a dependency
  chain and a dependency on a submenu/mount/load/help/start line

Known automated-coverage gaps (adversarial review, June 2026; all inspected
and found correct on the shipped V6 config, but worth a manual eye until a
harness exists): the production boot wiring `HELP_MENU` / `HELP_MENU_INIT`
(heap accounting, the SEL_OPTM_DEPS feature probe, the special-line array the
boot validator is fed, and the error-class to ERR_F_DEP* mapping) is exercised
by no automated testbed - confirm on the serial console that the OSM opens,
the deps log line is correct, and a deliberately broken dependency boot-fatals
with a sensible message. Also note `FATAL` omits the numeric "Error code"
when the offending item is flat index 0 (shared with the pre-existing
ERR_F_MENUSUB / ERR_F_MENUSTRT2 fatals); the message string still identifies
the error class.

@TODO: Update the "Test HDMI modes" sub-checklist. The single "CRT emulation"
toggle from earlier versions has been replaced by an "HDMI: %s" submenu with
six filter pairs (Sharp / Smooth / Lanczos / Scanlines / CRT (S-Video) /
CRT (Composite)); the default selection is "Scanlines", which loads the same
coefficient pair (lanczos2_12 + Scan_Br_110_80) as the V5 CRT emulation, so
existing users see no visual change on upgrade. The V6 HDMI test block
should at minimum:

* Cycle through all six filter options and confirm each renders without
  artifacts on the C64 boot screen and on a known dithered scene (e.g.
  the [demos](demos.md) shadebobs)
* Confirm the default selection is "Scanlines" on first boot (empty or
  missing SD config file)
* Confirm the saved selection persists across power cycles
* Confirm changing the filter at runtime does NOT reset the C64 (the
  running program keeps going; only the picture changes from the next
  frame)
* Confirm that switching to "Sharp" eliminates the uneven-column-width
  artefact reported in issue #223
* Verify the "HDMI: %s" header line correctly reflects the current
  selection (e.g. " HDMI: Sharp", " HDMI: CRT (Composite)") and that
  the longest label fits inside the menu frame without ellipsis

@TODO: Confirm `M2M$LOAD_POLYPHASE` (new V2.1 framework helper in
`M2M/rom/tools.asm`) plays nicely with `LOAD_ASCAL_FLT` for cores that do
NOT override the polyphase loader: those should still get the V1
Lanczos2_12 + Scan_Br_110_80 default at boot, bit-identical to V2.0.

@TODO: D81 / simulated 1581 drive (see doc/path-to-d81.md). The Shell logic
was validated headlessly in the QNICE emulator (D64/D81 size detection, the
.D64/.D81 browser filter, the .crt pool-boundary guard) and the new HyperRAM
mount-buffer VHDL was elaborated with ghdl, but the 1581 RTL and the HyperRAM
buffer relocation MUST be exercised on hardware on all four board revisions:

* Regression FIRST, with NO D81 mounted: D64 mount / run / write / flush /
  power-cycle still works through the new HyperRAM mount buffer (the 1581
  engine is permanently reset and the IEC AND-wiring must be transparent).
  A/B against the previous BRAM-buffer behaviour.
* Mount a D81 (exactly 819,200 bytes), `LOAD"$",8`, load and run a program
* Write to a D81, wait for the drive LED to settle, power-cycle, verify the
  written data persisted (create a `Disk-Write-Test.d81` counterpart to the
  existing D64 asset)
* Wrong-size D81 (e.g. 822,400-byte error-info variant) is rejected with the
  updated message; a 0-byte / tiny file is rejected
* GEOS boot from D81 + work disk via CONFIGURE (highest-value real-world test)
* 1581 partition / sub-directory commands work (handled inside the image)
* JiffyDOS active on C64 + 1541 with a STOCK 1581 (no jd-c1581.bin): mixed
  JD/stock on the IEC bus works (graceful degradation)
* JiffyDOS-1581: with jd-c1581.bin present, the 1581 also uses JiffyDOS;
  toggling "JiffyDOS" in the Kernal submenu flips all three ROMs
* fdc1772 SD clock-domain-crossing: soak on R3 (worst HyperRAM contention)
  with HDMI flicker-free + REU + a `.crt` active while reading/writing the D81
* Oversized `.crt` (> 2,842,624 bytes) is rejected (the SIMCRT pool shrank to
  make room for the D81 buffer)
* Flush duration on a D81 is ~4.7x a D64 (819,200 vs 196,608 bytes); confirm a
  GEOS-style periodically-writing program still completes a flush

@TODO: Test per-drive JiffyDOS, i.e. the 1541 JiffyDOS ROM is now optional too
(#91). Headless FIRST, both must pass: `python3 M2M/rom/tests/jiffy_test.py`
(asserts the boot gate decision, the debug-console status report and the
on-screen Kernal summary for every decision-table row) and
`python3 M2M/rom/tests/menu_test.py verify` (the new C_MENU_KERNAL=101 opener
index). On hardware, with Kernal = JiffyDOS selected:

* Dead-1541 canary: with `jd-c64.bin` + `jd-c1581.bin` but NO `jd-c1541.bin`,
  mount a `.d64` -> a WORKING standard-speed 1541 (not a dead all-`$00` drive),
  and the 1581 runs JiffyDOS for a `.d81` (the case the old boot gate forbade)
* With `jd-c64.bin` + `jd-c1541.bin` but NO `jd-c1581.bin`: 1541 runs JiffyDOS,
  1581 runs stock (the unchanged 1581-optional path)
* With `jd-c64.bin` only (neither drive ROM): boot reverts the live Kernal to
  Standard; the debug console prints "disabled (no drive ROM)"
* With `jd-c1541.bin` present, the 1541 still runs fast JiffyDOS (no
  regression); Standard / Games System / Japanese unchanged in every combination
* The main-menu "Kernal" line reads back the installed drive ROMs as
  "JiffyDOS 1541", "JiffyDOS 1581" or "Jiffy 1541+1581" (24 columns, fits the
  menu width); no JiffyDOS is advertised while `jd-c64.bin` is absent
* Config-orphan awareness: finalizing CORE_VERSION renames the config file, so
  saved settings reset to Standard -- re-select JiffyDOS once (not a gate bug)
* Transient missing `jd-c64.bin`: the live revert is session-only, so a later
  normal boot with the file present restores the saved JiffyDOS choice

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
