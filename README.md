Commodore 64 for MEGA65
=======================

Experience the [Commodore 64](https://en.wikipedia.org/wiki/Commodore_64) with
great accuracy and sublime compatibility on your
[MEGA65](https://mega65.org/)!
To get a glimpse of what the C64 core can do for you,
[watch this trailer on YouTube](https://youtu.be/n3ke0alwjds?si=RT6c1nxfgn12dWsv).
Go to the MEGA65 Filehost to
[download the most recent version 6](https://files.mega65.org?id=896a012f-59e4-456c-b91f-7e989b958241)
of the C64 core.
If you are in a hurry or have issues, read the
[FAQ - Frequently Asked Questions](FAQ.md). If you are a developer
and want to build the C64 core by yourself then head to our
[developer documentation](doc/developers.md).
You can also
[learn more what's new in Version 6](VERSIONS.md).
Otherwise, enjoy the [user's guide](https://c64.mega65.org).

![Commodore64](doc/c64.jpg)

Credits
-------

* This core is based on the
  [MiSTer](https://github.com/MiSTer-devel/C64_MiSTer) Commodore 64 core which
  itself is based on the work of [many others](AUTHORS).
* [MJoergen](https://github.com/MJoergen) and
  [sy2002](http://www.sy2002.de) ported the core to the MEGA65 and are working
  on-again and off-again at it since 2022.
* Special thanks to
  [Amokphaze101 aka Paich64](https://github.com/paich64) for ensuring that the
  core adheres to highest [quality control standards](tests/README.md).
* Special thanks to [Kugelblitz360](https://github.com/Kugelblitz360) for the
  awesome [documentation](https://c64.mega65.org).
* The core uses the [MiSTer2MEGA65](https://github.com/sy2002/MiSTer2MEGA65)
  framework and [QNICE-FPGA](https://github.com/sy2002/QNICE-FPGA) for
  FAT32 support (loading ROMs, mounting disks) and for the
  on-screen-menu.

Comprehensive user's guide
--------------------------

Starting with version 6 of the core, we removed the documentation in this
README.md file and are pointing to the very comprehensive and great user's
guide for the C64 core.

You might want to bookmark [https://c64.mega65.org](https://c64.mega65.org).

If you want to know how the core works inside or if you want to change it, then
have a look at our [developer documentation](doc/developers.md).

Features of the C64 for MEGA65 core
-----------------------------------

With our [Release 6](VERSIONS.md), we are striving for a **retro C64
experience**: The core turns your MEGA65 into a Commodore 64 with a C1541
drive (you can mount `*.d64` images) and a C1581 drive (you can mount `*.d81`
images). It supports the following hardware ports of the MEGA65:

* Joystick port for joysticks, mice and paddles
* Expansion port for C64 cartridges: Games, freezers, fast loader
  cartridges, GeoRAM, multi-function flash cartridges, etc.
* IEC port so that you can attach real 1541 & 1581 drives as well as
  printers, plotters or modern devices such as the SD2IEC
* Use the MEGA65's built-in floppy drive as 1581 (it also writes from
  WIP-V6-A21X1 on, see [below](#writing-to-real-disks-with-the-internal-1581))

Additionally, the C64 for MEGA65 core can simulate a 1750 REU with 512KB
of RAM, it can simulate cartridges (by loading `*.crt` files) and it offers
a Dual SID / Stereo SID experience.

The C64 runs the original Commodore KERNAL and the C1541 runs the original
Commodore DOS, which leads to authentic loading speeds. You will be surprised,
how slowly the C64/C1541 were loading... :-) You can optionally
[install JiffyDOS](https://c64.mega65.org/jiffydos-and-alternative-kernals.html)
or use fast loader cartridges to speed up loading.

And you will be amazed by the 99.9% compatibility that this core has when it
comes to games, demos and other demanding C64 software. Some demos are even
recognizing this core as genuine C64 hardware. And even things like using
a fast loader cartridge while connecting a genuine 1541 via IEC are working
flawlessly.

### Video and Audio

Our philosophy on the MEGA65's outputs is that VGA is the "pure" retro-output
(and you can also switch it to 15 kHz and composite sync for a true retro
feeling) while HDMI is the "processed" modern output. So there is no
"processing" such as CRT emulation and other things on the VGA output, while
on the HDMI output several algorithms are working for a very nice looking
authentic image.

* HDMI: The core outputs 1280×720 pixels (720p) at 50 Hz and HDMI audio at
  a sampling rate of 48 kHz by default. This is supported by a vast majority
  of monitors and TVs. The 4:3 aspect ratio of the C64's output is preserved
  during upscaling, so that even though 720p is a 16:9 picture, the C64 looks
  pixel perfect and authentic on HDMI.

  If you use a 4:3 or 5:4 display via HDMI then use the option "HDMI: 4:3
  50 Hz" or "HDMI: 5:4 50 Hz" respectively to activate "PAL over HDMI";
  the core will output 720x576 pixels (576p) at 50 Hz.

* VGA: For a true retro feeling, we are providing a 4:3 image via the
  MEGA65's VGA port, so that you can connect real CRT monitors or older
  4:3 LCD/TFT displays. The resolution is 720x576 pixels and the frequency
  is 50.125 Hz in PAL mode. If your monitor supports this, you will
  experience silky smooth scrolling without any flickering and tearing.

* Retro 15 kHz RGB over VGA: This is for the ultimate retro experience:
  Connect an old SCART TV or an old RGB-capable monitor to MEGA65's VGA port.
  The core supports composite sync (CSYNC) so that SCART and other retro
  devices work flawlessly. Learn more in the dedicated documentation
  about [using analog retro cathode ray tubes](https://c64.mega65.org/hdmi-and-analog-output.html#retro-15-khz-for-cathode-ray-tubes).
  
Important: If you use VGA displays or analog retro monitors, please select
`Off` under `HDMI Frame Sync` in the HDMI submenu instead of the default
`Flicker-free`, as described
[here](https://c64.mega65.org/hdmi-and-analog-output.html#the-hdmi-flicker-free-option).
The third choice, `Raw 50.1 Hz` (`Raw 59.8 Hz` in NTSC), also keeps the C64 at
its original speed and runs HDMI at the C64's own frame rate, which is smooth
on HDMI displays that accept this rate (see the
[FAQ](FAQ.md#25-which-hdmi-frame-sync-should-i-choose-off-flicker-free-or-raw)).

### PAL and NTSC

*This applies from WIP-V6-A22 on.* The core is a PAL C64 by default. To turn it into an NTSC C64, open the on-screen menu with <kbd>Help</kbd>, go to "Model" and choose "NTSC"; choose "PAL" to switch back. The choice is saved in the C64MEGA65 config file like all other settings, so the core starts directly in NTSC again the next time you switch the MEGA65 on.

* The C64 resets automatically when you switch between PAL and NTSC, so that the C64 and your software detect the new mode. This is the same as a short press of the reset button: cartridges start again, and mounted disk images are unmounted unless you switched off "Unmount on reset" for the drive.
* HDMI: NTSC has its own display modes at 59.94 Hz: "16:9 720p 59.94 Hz" (default), "4:3 480p 59.94 Hz" and "5:4 480p 59.94 Hz", and its own `HDMI Frame Sync` choice (`Flicker-free` by default, `Raw 59.8 Hz` instead of `Raw 50.1 Hz`). The HDMI menu only shows the modes of the active mode, and PAL and NTSC each remember their own choice.
* VGA: the analog output carries the true NTSC frame rate of 59.83 Hz (31.47 kHz in "Standard", 15.73 kHz in the retro 15 kHz modes), which older VGA monitors that only accept 60 Hz handle fine. Select `Off` or `Raw 59.8 Hz` under `HDMI Frame Sync` when you use the analog output: with `Flicker-free`, the core is nudged to 59.94 Hz to match HDMI (in PAL to 50.00 Hz instead of the true 50.12 Hz).
* In NTSC on VGA and on the two 480p HDMI modes, the on-screen menu looks slightly smaller (89 %) so that it fits on the screen.

### Writing to real disks with the Internal 1581

*This applies from WIP-V6-A21X1 on.* The built-in floppy drive in "Internal 1581" mode also writes: `SAVE`, scratching and renaming files, `VALIDATE`, copy programs and GEOS work on real disks as they do with a real 1581, and so does formatting a disk (`N0:`). Please read this before you insert a disk you care about.

**The write-protect tab of the disk is the only thing that protects it.** There is no switch in the menu and no "are you sure": if the tab is closed, the C64 can write to the disk, and it will. On a 3.5" disk the tab is the small sliding shutter in the corner:

* **Hole open**: the disk is protected and nothing can be written to it. The drive then answers every write with `26, WRITE PROTECT ON`.
* **Hole closed**: the disk can be written.

So keep the hole **open** on every original and on every disk you could not replace. For writing, use blank disks or disks whose contents you would not miss: writing real disks is the youngest part of the core.

* Use **double density (DD)** disks, the kind with one square hole. High-density (HD) disks, with two holes and usually marked "HD", do not work.
* `25, WRITE ERROR` means that the 1581 DOS read the sectors back after writing them and they did not match what it wrote. Try another disk first; a worn or dirty disk is the usual cause. If it happens with fresh disks, please report it together with a dump of the [diagnostic device](doc/developers/1581-diagnostics.md). The DOS only reads back if its "verify" switch is on for the disk, and that switch is stored on the disk: it is on for disks formatted by a 1581 or by this core and off for disks formatted by the MEGA65 core (`HEADER`). `OPEN 15,8,15,"U0>V1":CLOSE 15` switches it on until you change the disk or initialize it again.
* Rarely, the drive mechanism itself starts up in a bad state: right after switching on, it knocks and reads nothing, not even a disk that worked before. This is the small controller inside the drive, not the core and not your disk: switch the MEGA65 off and on again.

### Constraints and Roadmap

Our Release 6 is a mature release. Thanks to all the folks who
[contributed](AUTHORS) to the core, it is incredibly compatible to an original
Commodore 64. With our Release 6 you can play nearly all the available games
and watch almost all demos ever written for the C64. You can plug nearly
every hardware cartridge ever made for the C64 into the MEGA65's expansion
port and enjoy working/playing with it and you can work with any IEC device
(retro devices such as original 1541 or 1581 drives, printers, plotters
and modern devices such as the SD2IEC). It happens more
often than not, that the core is recognized as real hardware by software.

Yet, at this moment, our MEGA65 version of the MiSTer core is still lacking
some nice features such as:

* Mounting tapes (`*.tap`)
* Supporting G64 disk images (`*.g64`)
* Formatting disk images (`*.d64` and `*.g64`)
* Supporting MiSTer's GCR-level disk manipulation

And there is much more. Have a look at our [Roadmap](ROADMAP.md)
to learn what we plan to do in future.

Since we do this as a hobby, it might take a while until these
things are supported. So please bear with us or [help us](CONTRIBUTING.md).

Some demo pictures
------------------

| ![c64-1](doc/demopics/c64mega65-1.jpg)    | ![c64-2](doc/demopics/c64mega65-2.jpg)   | ![c64-3](doc/demopics/c64mega65-3.jpg) | 
|:-----------------------------------------:|:----------------------------------------:|:--------------------------------------:| 
| *Core Menu*                               | *Disk mounting / file browser*           | *Giana Sisters*                        |
| ![c64-4](doc/demopics/c64mega65-4.jpg)    | ![c64-5](doc/demopics/c64mega65-5.jpg)   | ![c64-6](doc/demopics/c64mega65-6.jpg) | 
| *Censor Design & Oxyron: Comaland*        | *Robot Jet Action*                       | *A Pig Quest*                          |

Clarification: These screenshots are just for illustration purposes.
This repository does not contain any copyrighted material.

Installation
------------

1. [Download](https://files.mega65.org?id=896a012f-59e4-456c-b91f-7e989b958241)
   the ZIP file that contains the bitstream and the core file and unpack it.
2. Choose the correct `.cor` file for your [MEGA65 model](https://c64.mega65.org/installation.html#differences-between-mega65-revisions):
   Please be aware that there are [multiple MEGA65 models](https://c64.mega65.org/installation.html#differences-between-mega65-revisions) out
   there and that each `.cor` file only works with the model that it was
   built for. So in case you are not sure, what R3/R3A, R4 and R5 means and
   which model you have, head over to the [model documentation](https://c64.mega65.org/installation.html#differences-between-mega65-revisions)
   to learn more.
2. Copy the `.cor` file on an SD card that has been formatted using the
   MEGA65's built-in formatting tool. If you want to be on the safe side, just
   use the internal SD card (bottom tray), which is formatted like this
   by default.
3. Read the section "How do I install an alternative MEGA65 core?" on the
   [alternative MEGA65 cores](https://cores.mega65.org)
   website or read the section "Bitstream Utility" in the
   [MEGA65 Starter Guide](https://files.mega65.org?id=315bbad5-f97b-4070-bab4-3ff06d5ab8ba).
4. The core supports FAT32 formatted SD cards to mount `.D64` (C1541) and
   `.D81` (C1581) disk images at drive 8.
5. If you put your disk images into a folder called `/c64`, then the core will
   display this folder on startup. Otherwise the root folder will be shown.
   If you want the core to remember the settings, make sure you read the
   section [Config file](https://c64.mega65.org/installation.html#config-file)
   in the user's guide. Starting with Version 6 the config file name includes
   the core version and a `.cfg` extension (for example `c64mega65-V6.cfg`).
   When you upgrade to a core with a different version, the new core does not
   find the old file and starts from the factory defaults, so re-select your
   settings (for example the Kernal) once and let the matching config file
   save them again.
6. Optional: Install
   [JiffyDOS](https://c64.mega65.org/jiffydos-and-alternative-kernals.html)
   and install the Real-Time-Clock (RTC) [driver for GEOS](doc/RTC.md).
7. Press the <kbd>Help</kbd> key on your MEGA65 keyboard as soon as the core
   is running to mount disks and to configure the core.
   
### Using `.bit` files instead of `.cor` files

If you are a developer and/or have a JTAG adaptor connected to your MEGA65,
then you can use the `.bit` file from the ZIP instead of the `.cor` file:
Run the [M65 tool](https://github.com/MEGA65/mega65-tools) using this
syntax `m65 -q yourbitstream.bit` and the core will be immediately loaded
into the FPGA of the MEGA65 and automatically started.

Using `.bit` files is very useful, in case you want to try out multiple cores
or core versions quickly without going through the lengthy process of
flashing `.cor` files.
