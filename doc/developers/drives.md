# Disk drives and the IEC bus

This chapter explains the simulated disk drives 8 and 9: how a C64 program talks
to them over the IEC bus, what is inside a simulated 1541 and 1581, how a sector
travels from the disk image on the SD card into the drive and back, and how the
drives share the bus with real devices on the IEC port of the MEGA65.

Read [Architecture](architecture.md) first, and have an idea of what QNICE and
the Shell are ([The Shell](firmware.md)). The MEGA65's own floppy drive, used as
a 1581, has a book of its own: [The 1581 Book](the-1581-book.md). Here you only
learn how a drive is switched over to it.

* [What the user sees](#what-the-user-sees)
* [The IEC bus](#the-iec-bus)
* [A drive is a computer of its own](#a-drive-is-a-computer-of-its-own)
* [Why the disk image is in HyperRAM](#why-the-disk-image-is-in-hyperram)
* [Following a LOAD](#following-a-load)
* [Following a SAVE: the write-back cache](#following-a-save-the-write-back-cache)
* [Mounting a disk image](#mounting-a-disk-image)
* [D64 or D81: two engines per drive](#d64-or-d81-two-engines-per-drive)
* [Drive modes and resets](#drive-modes-and-resets)
* [Switching a drive to the internal 1581](#switching-a-drive-to-the-internal-1581)
* [Custom DOS ROMs](#custom-dos-roms)
* [The clock of the drives](#the-clock-of-the-drives)
* [The hardware IEC port](#the-hardware-iec-port)
* [The drive LED](#the-drive-led)
* [Things that break easily](#things-that-break-easily)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Drive 8 does not mount](#drive-8-does-not-mount)
* [A save fails](#a-save-fails)
* [Known limits](#known-limits)

## What the user sees

The core has two simulated drives with the device numbers 8 and 9. In the
submenu "Drive Settings" each of them has one of four modes:

| Mode | The drive on the IEC bus | Line in the main menu |
|---|---|---|
| Disk Image: If mounted | present while a disk image is mounted, absent otherwise | `8:<Mount Drive>` or the name of the image |
| Disk Image: Always | always present; without an image it acts like a drive without a disk | the same |
| Internal 1581 | a 1581 that uses the floppy drive of the MEGA65 | `8:Internal 1581` plus the state of the mechanism (`Motor`, `Reading`, ...) |
| Off | absent: the device number is free for a real device on the IEC port | none |

By default drive 8 is "If mounted" and drive 9 is "Off", because some fast
loaders and demos do not work with a second device on the bus. "Internal 1581"
is possible on one drive at a time: there is only one mechanism.

Both drives mount D64 images (the drive is a 1541) and D81 images (a 1581). With
the switch "Unmount on reset" off (default: on), the image stays mounted when
the C64 is reset by a short press of the reset button, by a menu setting or by
loading a `.prg`
([issue #81](https://github.com/MJoergen/C64MEGA65/issues/81),
[issue #93](https://github.com/MJoergen/C64MEGA65/issues/93)). A long press of
the reset button unmounts both drives in any case. With the switch "Disk in
drive 8" or "Disk in drive 9" of "Advanced Settings" on, the core mounts the
last image of that drive again when it starts, also when a reset has unmounted
it ([The on-screen menu](menu.md), section "Remembered files").

A drive does not write to the SD card right away. Writes go into a copy of the
image in RAM, and the Shell writes the image back a few seconds later. Until
then the drive LED is yellow, the menu line shows `<Saving>`, and a soft reset
of the C64 is ignored; a long press of the reset button is not, and the unsaved
data is lost (see [Drive modes and resets](#drive-modes-and-resets)).

## The IEC bus

The C64 talks to its disk drives over a serial bus with three signal lines: ATN,
CLK and DATA. Two more lines are RESET and SRQ. Every line is open collector
with a pull-up: every device can pull a line low, nobody drives it high. A line
is high only while nobody pulls it. In logic: the level of a line is the AND of
what all devices put out, with 0 meaning "I pull".

An FPGA has no open-collector lines inside, so we build the AND by hand:

```text
  what the C64 reads         = C64 out  AND  drives out  AND  pins of the IEC port
  what the drives read       = C64 out  AND  drives out  AND  pins of the IEC port
  what the IEC port puts out = C64 out
```

```text
     +----------------+   c64_iec_*_out    +--------------------------------------+
     | C64            |------------------->| iec_drive.sv                         |
     | fpga64_sid_iec |                    |   drive 8: 1541 engine, 1581 engine  |
     | CIA 2 port A   |<-------------------|   drive 9: 1541 engine, 1581 engine  |
     +----------------+   c64_iec_*_in     +--------------------------------------+
        |        ^                                  ^
        |        |  hw_iec_*_n_in: what real        |
        |        |  devices on the port pull        |
        |        +---------------+------------------+
        | C64 out                |
        v                        |
     +-----------------------------------+
     | IEC port of the MEGA65            |   only while "IEC: Use hardware port" is on
     | handle_hardware_iec_proc          |
     +-----------------------------------+
```

`main.vhd` builds the AND for CLK and DATA in the port maps of
`fpga64_sid_iec_inst` and `iec_drive_inst`; the C64 adds its own output in CIA 2,
and inside `iec_drive.sv` every engine sees the others. ATN is pulled by the C64
only. Each drive gets its index as `drive_num` (0 or 1) instead of jumpers or
switches, and its DOS adds 8.

## A drive is a computer of its own

A Commodore disk drive is no simple block device. It is a computer with its own
6502, RAM, a ROM with the DOS, and I/O chips. Many programs (fast loaders, copy
protections, demos) upload code into the RAM of the drive and run it there, so
the whole drive is simulated, down to its CPU. The files in
`CORE/C64_MiSTerMEGA65/rtl/iec_drive/` come from the MiSTer C64 core; we adapted
them to our clocks and marked our changes with `MEGA65` in the comments.

```text
  simulated 1541: c1541_drv.sv                  simulated 1581: c1581_drv.sv

  IEC <--> VIA 1 <--> 6502 <--> VIA 2           IEC <--> CIA 8520 <--> 6502 <--> WD1772
                       |         |                                      |          |
            2 kB RAM, 16 kB ROM  |                           8 kB RAM, 32 kB ROM   |  fdc1772.v
                                 v                                                 v
            c1541_gcr.sv: GCR bit stream of the                         sector FIFO, one
            spinning disk, from the track buffer                        512-byte sector
            c1541_track.sv: loads and saves whole tracks                per request
```

| | 1541 | 1581 |
|---|---|---|
| CPU | 6502 (T65) at 1 MHz | 6502 (T65) at 2 MHz |
| I/O chips | two VIA 6522 | CIA 8520, WD1772 floppy controller |
| RAM, DOS ROM | 2 kB, 16 kB | 8 kB, 32 kB |
| Disk image | D64: 35 or 40 tracks, 17 to 21 sectors of 256 bytes | D81: 80 cylinders, 2 sides, 10 sectors of 512 bytes |
| Asks the image for | a whole track | one sector |

Why the 1541 needs whole tracks: its DOS does not get sectors from a controller.
The CPU of the drive reads the raw GCR bytes as they pass the head and finds the
sync marks and the sector headers itself. `c1541_gcr.sv` produces this stream
from the D64 data while the simulated disk turns, so it needs the complete track
in its track buffer (8 kB). A D64 has no sector headers; `c1541_gcr.sv` makes
them up and takes the disk ID for them from bytes `$A2` and `$A3` of track 18,
sector 0 (block 357), which it catches when that block is loaded. The 1581 has
a floppy controller chip, the WD1772, which hands over complete sectors, so
`fdc1772.v` asks the image for one sector at a time.

`c1541_multi.sv` and `c1581_multi.sv` hold the engines of all drives (generic
`DRIVES`) and share one ROM between them.

## Why the disk image is in HyperRAM

The drives of the MiSTer core ask for data with MiSTer's mount protocol:
`sd_lba` (block number), `sd_blk_cnt` (blocks minus one), `sd_rd` or `sd_wr`,
answered with `sd_ack` and a byte stream on `sd_buff_*`. On MiSTer, Linux on
the ARM answers it. In our core QNICE does, through `M2M/vhdl/vdrives.vhd`.

QNICE reads the SD card with a FAT32 library in software, byte by byte. That is
far too slow to answer a drive while it waits for its data. So the Shell copies
the whole image file into RAM when the user mounts it, into the mount buffer.
From then on every request of the drive is served from this RAM, and the SD card
is only touched again when the drive has changed something.

Which RAM: a D81 has 819,200 bytes. In block RAM that would be 200 RAMB36 tiles
for one drive; the FPGA has 365, and the core uses more than half of them. So
the images live in HyperRAM, 100 x 8 kB per drive: `C_HMAP_VD0` for drive 8 and
`C_HMAP_VD1` for drive 9 (map in [Architecture](architecture.md), section
"HyperRAM").

For the Shell, the image of a drive is a QNICE device, `C_DEV_C64_MOUNT`
(`0x0102`) for drive 8 and `C_DEV_C64_MOUNT2` (`0x0109`) for drive 9, one byte
per address. QNICE sees a device through a window of 4096 addresses, so byte
`n` of the image is at window `n / 4096`, offset `n mod 4096`.
`mount_buf_wrapper.vhd` turns each byte access into a 16-bit HyperRAM access
(address bit 0 selects the byte lane) and adds the base address of the area. A
read holds QNICE with wait states until the HyperRAM has answered.

The C64 and the drives never see the mount buffer. Only the Shell reads and
writes it. The drives see their own small buffers: the track buffer of the 1541
and the sector FIFO of the 1581.

## Following a LOAD

Example: a D64 is mounted on drive 8, the user types `LOAD"GAME",8`, and the
file GAME starts on track 17.

1. The DOS in the simulated 1541 finds the file in the directory on track 18
   and steps the head to track 17 (`c1541_drv.sv` counts half tracks in
   `track_num`).
2. `c1541_track.sv` sees the head over another track. Tracks 1 to 17 have 21
   sectors each, so track 17 starts at block 16 x 21 = 336 (table
   `start_sectors`). It sets `sd_lba` to 336, `sd_blk_cnt` to 20 (21 blocks) and
   raises `sd_rd`. While it is `busy`, `c1541_gcr.sv` delivers no sync marks, and
   the DOS waits as a real drive waits for its head.
3. `vdrives.vhd` does the arithmetic for the Shell: block 336 of 256 bytes is
   byte 86,016 of the image, QNICE window 21, offset 0 (`VD_4K_WIN`,
   `VD_4K_OFFS`), and 21 blocks are 5,376 bytes (`VD_SIZEB`). The registers are
   listed in the header of `vdrives.vhd`, their names in `M2M/rom/sysdef.asm`.
4. `HANDLE_IO`, which the Shell runs in its main loop and in every loop that
   waits for a key, sees `VD_RD` = 1 and calls `HANDLE_DRV_RD`. That routine sets
   `VD_ACK`, then copies the 5,376 bytes from the mount buffer through
   `VD_B_ADDR`, `VD_B_DOUT` and `VD_B_WREN` into the track buffer, and clears
   `VD_ACK`. All drives get the same byte stream; only the one whose `sd_ack` is
   high stores it.
5. The falling `sd_ack` ends the request: `busy` falls, the GCR stream of track
   17 flows, and the DOS finds sector 0.

```text
  C64            drive 8 (1541)           vdrives.vhd       Shell (QNICE)        HyperRAM
   | LOAD"GAME",8       |                      |                  |                  |
   |------------------->| head to track 17     |                  |                  |
   |                    | sd_lba=336, cnt=20   |                  |                  |
   |                    | sd_rd -------------->| VD_RD=1 -------->| HANDLE_IO        |
   |                    |                      |<---- VD_ACK=1 ---|                  |
   |                    |<- sd_buff_wr x 5376 -|<- VD_B_* x 5376 -|<- 5376 bytes ----|
   |                    |                      |<---- VD_ACK=0 ---|                  |
   |                    | GCR of track 17      |                  |                  |
   |<------ bytes ------|                      |                  |                  |
```

The 1581 works the same way, sector by sector. A request waits as long as the
Shell needs. While the Shell copies another disk image or a cartridge from the
SD card, it does not call `HANDLE_IO`: the drive waits, and the C64 waits for
the drive.

Clock domains: the drives run on the core clock, QNICE on its own 50 MHz clock.
The whole `sd_*` interface is in the QNICE domain: `c1541_track.sv` and the SD
state machine `label3` of `fdc1772.v` run on `clk_sys`, which is the QNICE
clock in our core (in MiSTer the drive and the SD side share one clock). The
track buffer and the sector FIFO are dual-clock RAMs. QNICE uses the falling
edge of `clk_sys` for the track buffer (the QNICE convention) and the rising
edge for the sector FIFO. What else crosses (the track number, `save_track`,
the request and done toggles `sd_rd_req_tgl`, `sd_wr_req_tgl`, `sd_done_tgl` of
`fdc1772.v`) goes through `iecdrv_sync`: two flip-flops, and the output takes a
value only when both agree. `CORE.xdc` has the false paths for these crossings.

## Following a SAVE: the write-back cache

The way back, again for a 1541:

1. The DOS writes a sector as GCR bytes, and `c1541_gcr.sv` decodes them back
   into the track buffer. `c1541_drv.sv` notes `track_modified`.
2. When the head leaves the track, or when the activity of the drive ends,
   `c1541_drv.sv` toggles `save_track`, and `c1541_track.sv` raises `sd_wr` for
   the whole track. (The 1581 raises `sd_wr` for each sector it writes.)
3. `HANDLE_DRV_WR` copies the track into the mount buffer (`VD_B_ADDR`, then
   read `VD_B_DIN`, for each byte) and then pulses `VD_ACK`. The acknowledge of
   a pending write sets the dirty flag of the drive in `vdrives.vhd`.
4. The dirty flag starts a timer of two seconds (`VD_ANTI_THRASHING_DELAY` in
   `config.vhd`), and every new write starts it again. Reason: a SAVE writes the
   file, the BAM and the directory, and every write would restart a running
   write-back.
5. When the timer has run out, `vdrives.vhd` sets `VD_CACHE_FLUSH_ST`, and
   `HANDLE_IO` calls `FLUSH_CACHE`. It seeks to byte 0 of the image file and
   writes the complete image, 100 bytes (`VD_ITERATION_SIZE`) per pass of
   `HANDLE_IO`, so that the drives are served in between. At the end it calls
   `f32_fflush` and clears the dirty flag. A new write in the middle stops the
   write-back, and it starts again from byte 0 two seconds later.

```text
  time        ------------------------------------------------------------------------>
  C64         SAVE"X",8             READY.
  sd_wr       ________|~|____|~|______________________________________________________
  dirty       __________|~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~|___
  timer                 |-2 s-X         (the second write starts it again)
                               |------- 2 s -------|
  write-back                                       |~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~|
  drive LED   green       yellow                                                    off
  soft reset  works     | ignored                                                 | works
```

The whole image goes back, 174,848 bytes for a D64 and 819,200 for a D81: the
mount buffer keeps no record of which parts changed. All drives share the one
512-byte sector buffer of the FAT32 library, so `HANDLE_IO` writes back one
drive at a time, and a drive in the middle of its write-back goes first.

While a drive holds unsaved data:

* `cache_dirty` (one bit per drive) crosses into the core clock domain, and
  `main.vhd` makes `prevent_reset` from it. A soft reset of the C64 is ignored:
  a short press of the reset button, a reset from the menu, a reset requested by
  a cartridge. The reset after a PAL/NTSC switch waits and comes afterwards.
  Reason: a reset during a write corrupts the data. A hard reset is not held
  back (see [Drive modes and resets](#drive-modes-and-resets)).
* `main.vhd` gives `prevent_reset` to the reset manager, which ignores a short
  press of the reset button as a whole. So the press does not reset the
  HyperRAM side with the mount buffers either.
* Before a menu setting that resets the C64 (Kernal, Expansion Port, REU,
  RR-Net, a `.crt` while the hardware slot is selected), the Shell waits in a
  window "Please wait" until the data is saved (`WARN_PRE` in
  `warnings_c64.asm`).
* The Shell waits in the same way before it loads a `.prg` or a `.crt`, right
  after the user has picked the file (`_HM_SDMOUNTED3` in `HANDLE_MOUNTING`).
  Both loads reset the C64: the hard reset of the PRG loader would throw the
  unsaved data of a drive away that unmounts on reset, and the soft reset at
  the end of a `.crt` load would be dropped. A drive gets unsaved data only
  while `HANDLE_IO` serves it, and between the end of the wait and the reset
  nobody calls `HANDLE_IO`.
* The drive LED is yellow and the menu line of the drive shows `<Saving>`
  (`OPTM_S_SAVING`).
* The Shell does not unmount or replace the image (branch `_HM_MOUNTED` of
  `HANDLE_MOUNTING`), does not change the drive mode, and "Next disk" answers
  with status 3.

## Mounting a disk image

The user selects `8:<Mount Drive>` or presses the keyboard shortcut "Mount drive
8". `OPTM_CB_SEL` in `options.asm` finds with `VD_DRVNO` that the menu item
belongs to drive 0 and calls `HANDLE_MOUNTING` in `shell.asm`:

1. The drive is mounted and holds unsaved data: nothing happens.
2. Space on a mounted drive: unmount it with `VD_STROBE_IM` and size 0, and
   forget the remembered image of the drive. Done.
3. Otherwise: open the file browser in the full-screen window. `FILTER_FILES` in
   `m2m-rom.asm` shows folders and files that end in `.D64` or `.D81`.
4. The user picks a file. `LOAD_IMAGE` opens it with a scratch file handle
   (`_DIRBR_FH`) and asks `PREP_LOAD_IMAGE` in `m2m-rom.asm`, which decides by
   the size alone:

   | Size in bytes | Image | Engine | Image type |
   |---|---|---|---|
   | 174,848 | D64, 35 tracks | 1541 | 0 (`C64_IMGTYPE_D64`) |
   | 196,608 | D64, 40 tracks | 1541 | 0 |
   | 819,200 | D81 | 1581 | 2 (`C64_IMGTYPE_D81`) |
   | anything else | rejected with the message `WRN_WRONG_IMG` | | |

   Images with error bytes at the end are rejected (a D64 with 175,531 bytes, a
   D81 with 822,400 bytes). For the 1581 this is necessary: `fdc1772.v` derives
   the geometry from the size (`image_spt`). 819,200 / 512 = 1,600 sectors gives
   two sides of 80 tracks with 10 sectors, but 822,400 bytes would give 11.
5. A rejected file changes nothing: the old image stays mounted, the menu line
   keeps its name, and the file handle of the drive (`HNDL_VD_FILES`) still
   points to the old file. That is why the check uses the scratch handle:
   `FLUSH_CACHE` writes back through the handle of the drive, so the next
   write-back would otherwise overwrite the rejected file.
6. An accepted file is opened with the handle of the drive, and `LOAD_IMAGE`
   copies it byte by byte into the mount buffer, with a progress bar.
7. The Shell notes the path of the image for the remembered files (`RMB$NOTE`).
   The name goes into the menu line, the window closes, and `VD_STROBE_IM` in
   `vdrives.asm` writes `VD_SIZE_L`, `VD_SIZE_H`, `VD_RO` (always 0) and
   `VD_TYPE`, then sets and clears the bit of the drive in `VD_IMG_MOUNT`. This
   is the MiSTer protocol: the drive takes size, read-only flag and type at the
   rising edge of its `img_mounted` bit.
8. The Shell remembers the folder for "Next disk" (`VD_NXT_INFO`), logs the
   mount on the serial console, shows the window "This file cannot be
   remembered" if it is due (`RMB$TELL_DUE`) and draws the menu.

In the hardware, `vdrives.vhd` turns the strobe into a level, `drive_mounted_o`
(size 0 clears it), which releases the reset of a drive in "If mounted" mode.
While the C64 is in reset, `write_qnice_registers` holds the mount registers at
0 and ignores every write of the Shell, so a strobe during a reset is lost. This
is why the Shell mounts the remembered images only after the C64 has started.
`iec_drive.sv` stores the image type in `dtype` and so selects the engine. The
1541 reports "no disk" for about two seconds (`ch_timeout`, 2^25 cycles of the
16 MHz clock enable) and flickers its write protect sensor, as a real 1541 sees
a disk pass the light barrier. The 1581 gets its disk change signal
(`disk_chng_n`), which the next step of the head clears.

Return on a drive that is already mounted replaces the image without switching
the drive off: a new `img_mounted` strobe with the new size and type. If the
type changes (a D81 replaces a D64), the other engine takes over.

The keyboard shortcuts "Mount drive 8/9" and "Next disk drive 8/9" go through
the same `HANDLE_MOUNTING` while the menu stays invisible. "Next disk"
(`VD_NEXT_DISK` in `vdrives.asm`) picks the image that follows the mounted one in
its folder and passes it in `HM_PRESELECT` instead of opening the browser. See
[The on-screen menu](menu.md).

## D64 or D81: two engines per drive

`iec_drive.sv` has both engines for each drive number, a 1541 and a 1581. At most
one of the two runs, the other one is held in reset. A drive in reset lets go of
all IEC lines (`c1541_multi.sv` and `c1581_multi.sv` OR the reset into the
outputs), so it is invisible on the bus.

The selection is `dtype`, two bits per drive: `00` = D64 and 1541 (also no
image, and the power-on value), `01` = G64 (disabled, the Shell never sends
it), `10` = D81 and 1581. `dtype` is stored on the core clock at every
`img_mounted` strobe: the image type for a mount, `00` for an unmount (size 0).
So an unmounted drive is always a 1541, also after a D81. That matters for
"Disk Image: Always": programs that upload code into a 1541 find one at drive 8
even without an image (the 4k intro "Boo" by Reflex,
[issue #88](https://github.com/MJoergen/C64MEGA65/issues/88)).

The resets of the two engines of drive `i`, in `iec_drive.sv` (`reset(i)` comes
from `main.vhd`, next section; `physical_mode` is "Internal 1581"):

```text
  1541 engine:  reset(i)  or  dtype(i) = 1x  or  physical_mode(i)
  1581 engine:  reset(i)  or  not (dtype(i) = 1x  or  physical_mode(i))
```

The `sd_*` signals of a drive come from the engine that runs. The 1581 thinks in
512-byte sectors, `vdrives.vhd` in 256-byte blocks (`BLKSZ => 1` in `main.vhd`),
so `iec_drive.sv` doubles `sd_lba` of the 1581 and sets `sd_blk_cnt` to 1 (two
blocks). `fdc1772.v` computes the sector number in the D81 like this
(`sd_lba_comb`, 10 sectors per track, two sides):

```text
  sector number = 20 x cylinder + (0 or 10, by the side) + sector - 1     (sector = 1..10)
  byte offset   = 512 x sector number

  example: the header of a 1581 disk, logical track 40 sector 0 of the DOS
           = cylinder 39, first side, sector 1  ->  780  ->  byte 399,360
           (as a D81 counts it: (40 - 1) x 40 sectors x 256 bytes = 399,360)
```

The WD1772 model of MiSTer starts the data field of a Write Sector at the next
byte clock and writes whatever the data register holds. The 1581 DOS needs about
37 µs from the command to its first byte, so with MiSTer's model its sectors
come out shifted by one byte. Our `fdc1772.v` follows the real chip in the
image path ([issue #248](https://github.com/MJoergen/C64MEGA65/issues/248)):

* Write Sector raises DRQ at the sector header and waits for the first byte.
  The data field starts with the byte clock after that byte was loaded. If no
  byte comes within 22 byte times after the ID field (`WR_FIRST_GRACE`, 27 byte
  clocks from the start of the header), the command ends with LOST DATA and
  writes nothing.
* LOST DATA stays set until the next Type I, II or III command, and accepting
  such a command clears DRQ. Force Interrupt leaves both alone.
* Read Sector and Read Address start only on a sector header that begins after
  the command, as on the real chip, which has to see the whole ID field. A
  command that came in the middle of a header would otherwise leave the CPU
  less than a byte time for its first byte.

`tb_fdc1772_image_golden.sv` (next to `fdc1772.v`) compares the image path with
a recorded transcript, so physical mode cannot change it unnoticed.

## Drive modes and resets

`mega65.vhd` turns the radio group of each drive into two bits
(`c64_drive_mode`), which arrive in `main.vhd` as `drive_mode_i`: `00` = Disk
Image: If mounted (also when no item of the group is set), `01` = Always, `10` =
Internal 1581, `11` = Off. `iec_drv_reset_gen` makes the reset of each drive:

```text
  iec_drives_reset(i) =  not reset_core_n                         the C64 is in reset
                      or mode is "Off"
                      or (mode is "If mounted" and no image is mounted)
```

So "Always" and "Internal 1581" run without an image. This is the MiSTer option
"Enable Drive #8: If Mounted, Always, Never" plus our "Internal 1581".

What a reset does to the image: `vdrives.vhd` gets the reset of the C64
(`reset_core_i`), a flag for a hard reset (`reset_hard_core_i`) and the switches
"Unmount on reset" (`unmount_on_reset_i`). A reset unmounts drive `i` if its
switch is on or if `reset_hard_core_i` is set, which the long press of the reset
button and the start of the clocks do. A drive that keeps its image keeps its
dirty flag and the state of its write-back, too. The Shell does not notice the
unmount at once (it reads `VD_DRV_MOUNT` only while the menu is open), and a
remembered image stays remembered: it comes back at the next start of the core.
A change of the drive mode unmounts nothing: the drive is only held in reset
("Off") or handed over to the internal 1581, and its image is still mounted
when it comes back.

There is a trap with "Always": the drive keeps running unmounted and remembers
its disk from the last `img_mounted` strobe, so after a reset that unmounted the
image it would serve a ghost disk out of a stale mount buffer. Therefore
`vdrives.vhd` sends a strobe with size 0 to each drive that a reset unmounted, a
few cycles after the reset ends (`rst_unmount_pulse`).

A soft reset is ignored while a drive holds unsaved data, so "Unmount on reset"
never throws that data away. The long press of the reset button does. This hard
reset gets through `prevent_reset`, unmounts both drives whatever "Unmount on
reset" says, and clears the dirty flags and the write-back state in
`vdrives.vhd`. The unsaved data is lost, and a write-back that had begun leaves
a file that is partly new and partly old. The user avoids this by waiting until
the drive LED is green or off.

Loading a `.prg` (from the menu or by its keyboard shortcut) is a hard reset as
well: the PRG loader resets the C64 before it copies the program, and
`main_reset_from_prgloader` is part of `reset_hard_i` in `mega65.vhd`, so that
no cartridge starts. For the drives it is an ordinary reset. `main.vhd` has
the input `drive_hard_reset_i` for the hard resets that unmount, `mega65.vhd`
connects only the long press and the start of the clocks to it, and
`drive_hard_reset_proc` passes `hard_reset_n` on to `reset_hard_core_i` only
for a hard reset that this input took part in. So after a PRG load "Unmount on
reset" decides, as after a soft reset
([issue #275](https://github.com/MJoergen/C64MEGA65/issues/275)). The data of
a drive that unmounts is not lost either, because the Shell loads the file
only when the drives have saved their data (see
[Following a SAVE: the write-back cache](#following-a-save-the-write-back-cache)).
More: [Clocks and resets](clocks-and-resets.md).

## Switching a drive to the internal 1581

In the mode "Internal 1581" the WD1772 emulation in `fdc1772.v` works with the
real floppy drive of the MEGA65 instead of a disk image. How that works is the
subject of [The 1581 Book](the-1581-book.md); this section covers the switch.

`iec_drive.sv` has the input `physical_mode`, one bit per drive. A set bit runs
the 1581 engine with or without an image and holds the 1541 engine in reset,
masks `sd_rd` and `sd_wr` of the drive, and connects its 1581 to the one bundle
of `phys_*` signals that goes to `physical_1581_controller.vhd`
(`c1581_multi.sv` selects the drive whose bit is set).

There is one mechanism, so at most one bit may be set. Three layers take care of
that:

1. The Shell: when the user selects "Internal 1581" for one drive while the
   other drive has it, `_OSM_PRE_STEAL` in `m2m-rom.asm` first switches the
   other drive to "Disk Image: If mounted", before the new selection reaches
   the menu bits.
2. `main.vhd`, `phys_1581_oh_gen`: if both bits arrive anyway (for example from
   a broken config file), the lower drive gets the mechanism. The other drive is
   not held in reset (`iec_drv_reset_gen` looks at the mode bits as they are),
   so it acts like "Disk Image: Always" while its menu says "Internal 1581".
3. `main.vhd`, `phys_switch_seq_proc`: on every change, `physical_mode` is all
   zero for 255 core clock cycles (`C_PHYS_SWITCH_GAP`, about 8 microseconds),
   so the controller sees its enable fall (which re-arms its disk change
   detection), and the selection in `c1581_multi.sv` never moves under a live
   engine.

The Shell also refuses a mode change while the drive is busy. `OSM_SEL_PRE`
(branch `_OSM_PRE_MODE`) reads two words of the diagnostic device of the
internal 1581 ([The diagnostic device of the internal 1581](1581-diagnostics.md)):
`RM_CTRL_STATE` (word `0x04`, the mechanism writes, reads, steps or its motor
turns; only checked when the change enters or leaves "Internal 1581") and
`RM_IMG_DRIVE` (word `0x28`, one bit per drive from `img_drive_busy` in
`main.vhd`: the activity LED of an image drive, or unsaved data; the error blink
of a 1581 does not count). If a word says busy, the Shell puts the old
selection back with `M2M$FORCE_MENU` before the hardware sees the change. The
user sees the radio button jump back; there is no message.

## Custom DOS ROMs

JiffyDOS needs a different Kernal in the C64 and a different DOS in the drive.
The user page [jiffy.md](../jiffy.md) explains which files go onto the SD card.

Each of `c1541_multi.sv` and `c1581_multi.sv` has two DOS ROMs (`DUALROM => 1`
in `main.vhd`): the standard ROM `romstd` and a writable ROM `rom`, which QNICE
can fill. At boot the Shell loads the optional files `/c64/jd-c1541.bin` (16 kB)
and `/c64/jd-c1581.bin` (32 kB) (`C_CRTROMS_AUTO` in `globals.vhd`) into the
devices `C_DEV_C64_KERNAL_C1541` (`0x0106`) and `C_DEV_C64_KERNAL_C1581`
(`0x0107`). Both share one 16-bit address bus into `iec_drive.sv`: bit 15 is 0
for the 1541 and 1 for the 1581 (`core_specific_devices` in `mega65.vhd`).

`rom_std_i` of `iec_drive` is `c64_rom_i(0) or c64_rom_i(1)`, so the drives run
the writable ROM while the Kernal "JiffyDOS" is selected, and the standard ROM
otherwise. One switch for the C64 and all drives.

The writable ROM is filled with the standard DOS at power-on (the same init
file). So if `jd-c1581.bin` is missing, the 1581 runs the standard DOS also with
the JiffyDOS Kernal, and JiffyDOS on the C64 falls back to the normal protocol
for that drive. `PREP_START` in `m2m-rom.asm` keeps JiffyDOS selected only if
`jd-c64.bin` and at least one of the two drive ROMs were loaded. Otherwise it
selects the standard Kernal in the menu state only: the config file keeps
JiffyDOS until the user saves another change. The C64 has already left its
reset at this point (`RP_SYSTEM_START` runs before `PREP_START`). The menu
switches at once, and so does the drive ROM select (`rom_std_i`), but
`fpga64_buslogic.vhd` takes a new Kernal only during a reset: the C64 keeps the
custom Kernal until the next reset. Without `jd-c64.bin` that Kernal RAM is
empty, and the C64 does not start until the user presses the reset button (not
simulated).

## The clock of the drives

A real 1541 runs at 1.000 MHz from its own crystal (16 MHz divided by 16), a
real PAL C64 at 0.985 MHz. The two are not in sync, but fast loaders that move
bits without a handshake depend on the ratio of the two speeds.

In the core the drives run on the core clock `clk_main_i` (about 31.5 MHz in
PAL, 32.7 MHz in NTSC) with a clock enable of 16 MHz on average, `iec_drive_ce`
from `iec_drive_ce_proc` in `main.vhd`. It is a fractional divider, as
`drive_ce` in MiSTer's `c64.sv`:

```text
  every core clock cycle:   sum = sum + 16,000,000
                            if sum >= clk_main_speed_i:  sum = sum - clk_main_speed_i,  ce = 1

  PAL: clk_main_speed_i = 31,527,778  ->  ce in 16,000,000 of 31,527,778 cycles,
       mostly every second cycle, now and then in two cycles in a row
```

`c1541_multi.sv` divides the enable by 16 for the 1 MHz of the 1541,
`c1581_multi.sv` by 8 for the 2 MHz of the 1581 and by 2 for the WD1772. The
enable runs freely, without any reset, and the GEOS real-time clock (`rtcF83`)
counts the same pulses.

With "HDMI Frame Sync: Flicker-free" the core switches between its original
clock and a slightly slower one (31,448,993 Hz in PAL; NTSC uses a slightly
faster one), so that on average it follows the 50 Hz of HDMI and runs 0.25 %
slower ([HDMI frame rates](hdmi-frame-sync.md)). `clk_main_speed_i` stays at
the nominal value (`c64_clock_speed` in `mega65.vhd`), so the drives slow down
together with the C64 (15.96 MHz on the slow clock), and the ratio between the
two stays that of the real machines. With the real clock the divider would keep
the drives at 16 MHz, and programs with tight timing between C64 and drive fail
([issue #2](https://github.com/MJoergen/C64MEGA65/issues/2), the disk magazine
Input 64). A real 1541 on the IEC port cannot slow down, which is why the FAQ
advises "Off" or "Raw" for real drives.

## The hardware IEC port

With "IEC: Use hardware port" on (`C_MENU_IEC`, `iec_hardware_port_en_i` of
`main.vhd`), `handle_hardware_iec_proc` connects the port:

* CLK and DATA: the board has a buffer with an output enable for each line.
  While the port is on, `main.vhd` drives the input of the buffer to 0, and the
  C64 pulls a line low by enabling the buffer:
  `iec_clk_en_o <= not c64_iec_clk_out`. Otherwise the line floats and the
  pull-ups of the bus decide, as with the open collector outputs of a real C64.
  (On R3 the enable is active high, on R4 to R6 active low; the board file
  inverts it there.)
* ATN and RESET are driven directly, because only the C64 may pull them: ATN
  from CIA 2, RESET from `reset_core_n`. A reset of the C64 resets the devices
  on the port.
* What the port reads (`iec_clk_n_i`, `iec_data_n_i`) goes to the C64 and to the
  simulated drives (`hw_iec_clk_n_in`, `hw_iec_data_n_in`).
* SRQ is only read. On a real C64 SRQ and the read line of the cassette port
  share one trace to the /FLAG pin of CIA 1, so we feed SRQ into `cass_read` of
  `fpga64_sid_iec` (the Meatloaf modem emulation interrupts the C64 by SRQ,
  [issue #219](https://github.com/MJoergen/C64MEGA65/issues/219)).
  `iec_srq_sync_proc` synchronizes the pin with two flip-flops and does not
  debounce it: /FLAG reacts to edges.
* Port off: CLK and DATA are released, ATN and RESET stay high, and the inputs
  read 1.

The port only gets the lines of the C64. A real device sees the C64 but not the
simulated drives. The simulated drives see both, because `main.vhd` ANDs the
pins into their inputs. A LOAD or SAVE is a conversation between the C64 and one
device, so this does not get in the way.

Two devices with the same number on one bus break every LOAD and SAVE. "Off"
frees the number of a drive, and the warning window that comes up when the user
switches the port on names the numbers that the core uses right now
(`_WRNT_IEC_8`, `_WRNT_IEC_9` in `warnings_c64.asm`). The turbo mode "Smart"
watches the clock line of the port, too: see [Turbo modes](turbo.md).

## The drive LED

The MEGA65 has one drive LED, and it has a color. `main.vhd` drives it with
`drive_led_o` and `drive_led_col_o`:

| LED | Meaning | Source |
|---|---|---|
| off | all drives idle | |
| green | a drive is busy | `c64_drive_led`: for a 1541 its LED or a running track transfer (`act`, `sd_busy` in `c1541_drv.sv`), for a 1581 its activity LED or the WD1772 being busy (`pa_out[6]`, `fdc_busy` in `c1581_drv.sv`) |
| green, blinking | a drive reports an error | a 1541 blinks its one LED itself; for a 1581 see below |
| yellow | unsaved data, the write-back waits or runs | `cache_dirty` of any drive; the LED is then always lit |

The 1581 has two LEDs, and its DOS reports an error by blinking the power LED
(CIA port A bit 5) every 100 ms. The level of this LED says nothing: when the
error is cleared, the DOS stops toggling and leaves the LED on or off.
`c1581_error_led.vhd` therefore watches the toggling: from the third toggle in a
row, each within about 200 ms of the one before, its output follows the power
LED, and `main.vhd` ORs it into the drive LED
([issue #257](https://github.com/MJoergen/C64MEGA65/issues/257)). One or two
edges are no blink: the reset of a drive switches its LED off and releases it.
The error blink is not part of `img_drive_busy`, the word that the Shell checks
before it changes the mode of a drive: a drive that only reports an error is
idle. The WD1772 busy flag counts as activity because fast loaders read sectors
without the DOS routine that switches the LED on
([issue #91](https://github.com/MJoergen/C64MEGA65/issues/91)).

## Things that break easily

* **Mixed-language arrays.** The outputs `sd_lba`, `sd_blk_cnt` and
  `sd_buff_din` of `iec_drive.sv` are unpacked SystemVerilog arrays with an
  ascending range. Bound to a VHDL `downto` array, Vivado matches the elements
  from the left, and drive 8 gets the requests of drive 9. `main.vhd` binds them
  to the ascending signals `iec_sd_*_sv` and copies them element by element in
  `iec_sd_order_gen`. Keep it like that.
* **Scalars declared below a generate block.** In a SystemVerilog file of the
  drives, a scalar that a generate block uses and that is declared further down
  becomes an undriven implicit net in Vivado (it reads 0). Vivado only warns.
  Declare such signals above the block, and after a change grep the synthesis
  log for `does not have driver`.
* **New crossings between the QNICE clock and the core clock** in the drives
  need a synchronizer and a false path in `CORE.xdc`, and `signoff_gates.tcl`
  checks that some of these false paths still find their pins. Rename an
  instance and the gate fails.
* **`HANDLE_IO` must keep running.** Shell code that loops for a long time
  without calling it starves the drives.
* **But not while a `.prg` or a `.crt` is loaded.** A drive gets unsaved data
  only through `HANDLE_IO`. So nothing may call it between the wait in
  `HANDLE_MOUNTING` (`_HM_SDMOUNTED3`) and the reset of the load: not
  `LOAD_IMAGE`, not `PREP_LOAD_IMAGE`, and not the loop in `HANDLE_CRTROM_M`
  that waits for the parser. Otherwise `main.vhd` drops the reset of a `.crt`
  again, and the reset of a `.prg` loses data. `load_wait_test.py` checks it.
* **And not between the copy of a disk image and its strobe.** From the copy in
  `LOAD_IMAGE` until `VD_STROBE_IM`, the mount buffer holds the new image, but
  the drive still believes that it has the old one, and a request of the drive
  would read or write the wrong image. So a window that waits with `HANDLE_IO`
  comes at the end of `HANDLE_MOUNTING` (`RMB$TELL_DUE`, see [The on-screen
  menu](menu.md), section "Remembered files"). `mount_reject_test.py` checks
  where the hooks are called, and `remember_test.py` what they do inside.
* **One set of mount registers.** `img_size`, `img_type` and `img_readonly` are
  shared by all drives. Never strobe two drives at once with different values.
* **The write-back trusts the file handle.** Anything that changes
  `HNDL_VD_FILES` of a mounted drive makes the next write-back go into that file
  (step 5 of [Mounting a disk image](#mounting-a-disk-image)).

## Where to find it in the code

| Where | What |
|---|---|
| `CORE/vhdl/config.vhd` | menu lines of the drives, "Drive Settings", `VD_ANTI_THRASHING_DELAY`, `VD_ITERATION_SIZE`, `OPTM_S_SAVING` |
| `CORE/vhdl/globals.vhd` | `C_VDNUM`, `C_VD_DEVICE`, `C_VD_BUFFER`, the devices `C_DEV_C64_*`, `C_HMAP_VD0`, `C_HMAP_VD1`, the auto-load ROMs `C_CRTROMS_AUTO` |
| `CORE/vhdl/mega65.vhd` | `c64_drive_mode`, `c64_drive_unmount`, `c64_clock_speed`; `core_specific_devices` (QNICE devices); the HyperRAM arbiter; `i_mount_buf_wrapper`, `i_mount_buf_wrapper2` |
| `CORE/vhdl/main.vhd` | `iec_drv_reset_gen`, `iec_drive_inst`, `vdrives_inst`, `drive_hard_reset_proc`, `iec_sd_order_gen`, `phys_1581_oh_gen`, `phys_switch_seq_proc`, `iec_drive_ce_proc`, `prevent_reset`, `drive_led_o`, `drive_err_led_gen`, `img_drive_busy`, `handle_hardware_iec_proc`, `iec_srq_sync_proc` |
| `CORE/vhdl/mount_buf_wrapper.vhd` | QNICE window into the image of one drive in HyperRAM |
| `CORE/vhdl/c1581_error_led.vhd` | error blink of a 1581 |
| `M2M/vhdl/vdrives.vhd` | MiSTer's mount protocol for QNICE, dirty flag and write-back timer, unmount on reset |
| `M2M/vhdl/qnice2hyperram.vhd` | QNICE access to HyperRAM with wait states; asks again for a read whose answer a reset of the HyperRAM side lost |
| `CORE/C64_MiSTerMEGA65/rtl/iec_drive/iec_drive.sv` | both engines per drive, `dtype`, `physical_mode`, ROM address bit 15 |
| same folder, `c1541_*.sv` | the 1541: `c1541_drv.sv` (disk change, head position, LED), `c1541_gcr.sv` (GCR, track buffer), `c1541_track.sv` (track requests) |
| same folder, `c1581_*.sv`, `fdc1772.v` | the 1581: `c1581_drv.sv`, the WD1772 with `image_spt`, `sd_lba_comb`, `label3` |
| `M2M/rom/shell.asm` | `HANDLE_MOUNTING` (also the wait before a `.prg` or `.crt` is loaded), `LOAD_IMAGE`, `HANDLE_IO`, `HANDLE_DRV_RD`, `HANDLE_DRV_WR`, `FLUSH_CACHE` |
| `M2M/rom/vdrives.asm` | `VD_INIT`, `VD_STROBE_IM`, `VD_MOUNTED`, `VD_NEXT_DISK`, register access `VD_CAD_*`, `VD_DRV_*` |
| `M2M/rom/options.asm` | `OPTM_CB_SEL` (calls `HANDLE_MOUNTING`), `OPTM_CB_SHOW` (`<Saving>`), `_OPTM_GK_MNT` (menu lines after a reset unmounted a drive) |
| `CORE/m2m-rom/warnings_c64.asm` | `WARN_PRE`: waits for unsaved data before a setting resets the C64; the IEC warning (`_WRNT_IEC_*`) |
| `CORE/m2m-rom/m2m-rom.asm` | `FILTER_FILES`, `PREP_LOAD_IMAGE`, `_OSM_PRE_MODE`, `_OSM_PRE_STEAL`, `HANDLE_CORE_IO` (status line of the internal 1581) |
| `CORE/CORE.xdc`, `CORE/signoff_gates.tcl` | false paths of the clock crossings in the drives |

## How to test a change

There is no bench that simulates a whole drive together with `vdrives.vhd`.

| Changed | Run |
|---|---|
| drive LED, error blink, `img_drive_busy` | `CORE/vhdl/test/tb_drive_led/run.sh` (one to two minutes) |
| the image path of `fdc1772.v` | `tb_fdc1772_image_golden.sv` in `CORE/C64_MiSTerMEGA65/rtl/iec_drive/`: a register-level transcript of mount, seek, Write Sector, Read Sector and steps, compared with `tb_fdc1772_image_golden.txt`; how to run it is in its header. `mutants_fdc1772.py` next to it, once at the end |
| the physical parts of `fdc1772.v`, `physical_1581/` | the benches of [The 1581 Book](the-1581-book.md) |
| mounting, `<Saving>`, "Next disk", shortcuts | `M2M/rom/tests/`: `mount_reject_test.py`, `saving_text_test.py`, `next_disk_test.py`, `shortcuts_test.py`, plus `make_rom.sh` and `bankdepth_test.py` |
| the wait for the drives before a `.prg` or a `.crt` is loaded | `M2M/rom/tests/load_wait_test.py` |
| "Unmount on reset", the hard reset flag of `vdrives.vhd`, the reset processes of `main.vhd` | `CORE/vhdl/test/tb_drive_reset/run.sh` (30 seconds, needs nvc), once its `mutants.py` |
| the remembered images, the hooks in `HANDLE_MOUNTING` and `VD_NEXT_DISK` | `M2M/rom/tests/`: `remember_test.py`, `remember_path_test.py`, `mount_reject_test.py` |
| JiffyDOS ROMs, the boot check | `M2M/rom/tests/jiffy_test.py` |
| the IEC warning window, drive modes in the menu | `M2M/rom/tests/warnings_test.py`, `menu_test.py verify` and `run` |
| `main.vhd` in general | one cheap bench that compiles `main.vhd` (for example `tb_drive_led`) |

The full-system simulation of the Shell in `M2M/rom/tests/fullsystem/` runs the
real firmware against a model of the `vdrives.vhd` registers, with scenarios
for unsaved data and write-backs. See [Testing without hardware](testing.md).

On the hardware: LOAD and SAVE on a D64 and on a D81, on drive 8 and on drive 9,
with both drives on at the same time; a reset while the LED is yellow (must be
ignored); "Unmount on reset" off and a reset (image stays); "Always" with no
image after a D81 was mounted (the error channel names a 1541); a real drive on
the IEC port next to the simulated ones. The open steps of the current version
are in `tests/README.md`.

## Drive 8 does not mount

| Check | Where to look |
|---|---|
| The line `8:<Mount Drive>` is missing | it exists only in the modes "Disk Image: If mounted" and "Always" (`OPTM_DEP2(OPTM_G_DRV8_MODE, 0, 1)` in `config.vhd`) |
| The file browser does not show the file | `FILTER_FILES` wants `.D64` or `.D81` |
| A message after the selection | wrong size: `PREP_LOAD_IMAGE`, table in [Mounting a disk image](#mounting-a-disk-image) |
| The serial log (see [The Shell](firmware.md), section "The serial log") lacks `Mounted disk image for drive #0000` | `VD_STROBE_IM` was never reached; the lines before it are `Selected file:` and `Successfully loaded disk image to buffer RAM.` |
| The hardware does not know the image | `VD_DRV_MOUNT` (window 0, offset `0xA`) needs bit 0; then `img_mounted`, `drive_mounted_o`, `vdrives_mounted`, `iec_drives_reset`, `dtype` in `iec_drive.sv` |
| `?DEVICE NOT PRESENT ERROR` | drive 8 is in reset: mode "Off", or "If mounted" without an image |
| The drive answers with an error | read the error channel (below). In the first two seconds after a mount the 1541 has no disk (`disk_present`). Later: did the first track request get its `sd_ack`, does `HANDLE_IO` run? For a D81 `dtype` must be `10` |
| Strange answers | a real device with number 8 on the IEC port |

```text
OPEN 15,8,15:INPUT#15,A,B$,C,D:PRINT A;B$;C;D
```

## A save fails

| Symptom | Where to look |
|---|---|
| The LED never turns yellow | the write did not reach `vdrives.vhd`. 1541: `track_modified`, `save_track`, `sd_wr` of `c1541_track.sv` (only when the head leaves the track or the drive stops). 1581: `sd_wr` of `fdc1772.v`. Then `VD_WR`, `HANDLE_DRV_WR`, `latch_sd_wr` |
| The LED stays yellow | the write-back starts two seconds after the last write, so a program that writes all the time postpones it. `VD_CACHE_FLUSH_ST`, `VD_CACHE_FLUSHING`. A D81 takes longer: the whole image goes back |
| The core stops with `Write disk: ...` | the FAT32 library failed (`ERR_FATAL_FZERO`, `ERR_FATAL_SEEK`, `ERR_FATAL_WRITE`, `ERR_FATAL_FLUSH`): SD card, file system, or the handle in `HNDL_VD_FILES` |
| The data is in another file | the file handle of the drive changed while the image stayed mounted (`mount_reject_test.py` covers one such path) |
| The data is gone after a reset | a long press of the reset button while the LED was yellow, or power off; see [Drive modes and resets](#drive-modes-and-resets) |
| A D81 has holes without an error | the image path of the WD1772 emulation; `tb_fdc1772_image_golden.sv` pins its behavior for Write Sector |

## Known limits

* Images are always mounted writable (`VD_RO` is always 0). There is no
  read-only mount.
* No G64: the "real GCR" engine `c1541_direct_gcr.sv` is commented out in
  `c1541_drv.sv` (its RAM `iecdrv_bitmem` is missing, and its crossings between
  the QNICE clock and the core clock were never done), so `FILTER_FILES` does
  not show `.G64`. No D64 or D81 with error bytes, no D71.
* The image path of the WD1772 fakes Write Track (`fdc1772.v`, "write track
  TODO: fake"): the low-level format of a D81 writes nothing to the tracks.
* The Shell cannot create files. For an empty disk the user copies an empty D64
  or D81 onto the SD card.
* The write-back rewrites the whole image in place. A long press of the reset
  button or a power-off in the middle leaves a file that is partly new and
  partly old.
* A soft reset while a drive holds unsaved data is dropped, not postponed.
* A short press of the reset button resets the HyperRAM side of the mount
  buffers under the running Shell. While a drive holds unsaved data, the reset
  manager ignores the press, but at the moment the drive LED turns yellow the
  two decisions can differ for up to about 0.2 µs
  ([Known limits](clocks-and-resets.md#known-limits) of the resets chapter).
  `qnice2hyperram.vhd` asks again for a read whose answer got lost; a write of
  the Shell into a mount buffer at that moment can get lost.
* A reset during the copy of a written track (`HANDLE_DRV_WR`, before the
  acknowledge turns the LED yellow) is not held back. `vdrives.vhd` ignores the
  register writes of the Shell during the reset, so with "Unmount on reset" off
  the kept image can end up with a half-copied track.
* The wait before a `.prg` or a `.crt` is loaded covers what the drives have
  handed to the Shell. A track that a drive still keeps to itself (LED green) is
  lost at the reset, as with every reset. And the C64 runs while the Shell
  copies a `.crt`, which takes seconds for a large file: the Shell does not
  take a track that a drive hands in during the copy, and the reset at the end
  of the load throws it away.
* Only an image on the SD card of the config file, with a path of at most 255
  characters, can be remembered ([The on-screen menu](menu.md), section
  "Remembered files").
* Two drives, with the fixed numbers 8 and 9 (`C_VDNUM`).
* No parallel cable (`PARPORT => 0`, so no DolphinDOS) and no fast serial bus of
  the C128 (`iec_fclk_i` of the 1581 is tied to 1).
* More open points and research: [Ideas and known limits](ideas.md).
