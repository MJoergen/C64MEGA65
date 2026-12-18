# The 1581 Book

The MEGA65 has a 3.5" floppy drive built in. In the core it can work as a
Commodore 1581: set drive 8 or drive 9 to "Internal 1581", and the C64 reads
and writes real disks with the original 1581 DOS. This book explains how that
works, from the magnetic flux on the disk up to the byte that the DOS fetches
from its floppy controller.

You do not need to know anything about floppy disks. The first two parts
explain what a disk stores and how a 1581 uses it; the rest of the book is
our implementation. The simulated 1581 that works with `.d81` images, the IEC
bus and the drive LED are in [Disk drives and the IEC bus](drives.md). How to
read the diagnostic device of the internal 1581 is in
[The diagnostic device of the internal 1581](1581-diagnostics.md).

## Contents

* [What the internal 1581 is](#what-the-internal-1581-is)
* [How a floppy disk stores data](#how-a-floppy-disk-stores-data)
* [The Commodore 1581](#the-commodore-1581)
* [The hardware chain](#the-hardware-chain)
* [Mechanics: motor, index, steps and disk change](#mechanics-motor-index-steps-and-disk-change)
* [Reading](#reading)
* [Writing](#writing)
* [Formatting](#formatting)
* [READY and its traps](#ready-and-its-traps)
* [Clock domains and resets](#clock-domains-and-resets)
* [How a hardware problem is analyzed](#how-a-hardware-problem-is-analyzed)
* [Testing](#testing)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [Known limits](#known-limits)
* [Glossary](#glossary)
* [Reference tables](#reference-tables)

## What the internal 1581 is

### One drive, two kinds of disk

Each drive of the core (8 and 9) contains a complete 1581, taken over from the
MiSTer C64 core: a 6502, the 8520 CIA, RAM, the original DOS ROM 318045-02
(or JiffyDOS) and a model of the WD1772 floppy controller in `fdc1772.v`. The
only open question is where the sector bytes come from:

```
                  C64
                   |  IEC bus
     +-------------+--------------+
     |   the 1581 of drive 8 or 9 |
     |   6502, 2 MHz -- DOS ROM   |
     |   8520 CIA: IEC, motor,    |
     |     READY, disk change     |
     |   WD1772 model (fdc1772.v) |
     +------+--------------+------+
            |              |
      disk image       "Internal 1581"
            |              |
  +---------+--------+  +--+-------------------------+
  | .d81 file from   |  | the MEGA65's 3.5" drive:   |
  | the SD card,     |  | flux in, MFM decoded,      |
  | cached in        |  | sectors checked by CRC,    |
  | HyperRAM         |  | written back as flux       |
  +------------------+  +----------------------------+
   drives.md               this book
```

In the menu, the submenu "Drive Settings" has a mode for each drive:
"Disk Image: If mounted", "Disk Image: Always", "Internal 1581" and "Off".
Only one drive at a time can be the internal 1581, because there is one
mechanism. While a drive is in that mode, the main menu shows a line
`8:Internal 1581` (or `9:`) with the state of the mechanism: `Motor`, `Head`,
`Reading`, `Writing`, `Format`, `Busy`. [Disk drives](drives.md), section "Switching
a drive to the internal 1581", explains the switch itself.

### Producing sectors, not emulating a drive

The basic idea of the internal 1581: **the drive computer stays as it
is, and the physical side only produces sectors that it has checked.** The
6502, the DOS, the CIA and the register model of the WD1772 are the same for a
disk image and for the real drive. Only below the WD1772, where the chip would
talk to the mechanism, does the physical path take over: it moves the head,
reads the flux, decodes it, checks the CRC, and only then hands a complete
sector to the WD1772 model, which presents it to the DOS byte by byte at the
pace of a real disk.

The reasons:

* Every behavior of the 1581 (its error messages, its timing, its fast
  loaders, its bugs) lives in its ROM. Run the original ROM on a faithful
  model of the hardware, and all of it comes along. A reimplemented DOS would
  mean chasing differences for years.
* The cut is inside `fdc1772.v` and not at the `sd_*` block interface that
  disk images use. That interface has no way to report an error or to cancel
  a request, a Seek of the DOS would not move the real head, CRC errors and
  the write protect tab would stay invisible, and the drive model would wait
  for its simulated disk to come round on top of the real one.
* We do not use the MEGA65's own floppy controller, the F011. Its registers
  differ from a WD1772 (status bits, DRQ, Read Address, the track commands),
  and its policy (seek on its own, retry a CRC error until a timeout) would
  hide the errors that the 1581 DOS reacts to. We took over the ideas
  of its MFM decoder, see [Reading](#reading).
* There is no model of the WD1772 at flux level. The 6502 only ever sees bytes
  and status bits, so a digital decoder that measures the flux with the FPGA
  clock is all we need. The MEGA65 reads its own disks the same way.

### The path of a sector

One sector on its way from the disk to the DOS. Every station has its own
part of the book:

```
  disk -- RDATA pin --> input conditioning (2 flip-flops, index filter)
                          |
                          v
                        MFM decoder: gaps -> classes -> bits -> bytes,
                          sync marks, ID and data fields, CRC
                          |
                          v
                        controller: find the sector, check it  --> read-ahead
                          |                                        buffer
                          v                                          |
                        read FIFO, 512 bytes  <---------- copy ------+
                          |   (clock domain crossing)
                          v
                        WD1772 model: holds the sector until it is
                          known to be good, then one byte per 31.5 us
                          |
                          v
                        6502 and the DOS ROM -- IEC --> C64
```

Everything down to the read FIFO runs on the 50 MHz clock of QNICE, the
WD1772 model and the 6502 run on the core clock.
[Clock domains and resets](#clock-domains-and-resets) has the picture with the
clocks.

## How a floppy disk stores data

This part is general floppy knowledge. If you know what MFM, a sync mark and
a write splice are, skip to [The Commodore 1581](#the-commodore-1581).

### Flux transitions

A floppy disk is a plastic ring with a magnetic coating. A head, a tiny
electromagnet, touches the coating. To write, the drive sends a current
through the head and magnetizes the coating in one direction or the other.

A read head does not sense the magnetization itself. It senses a *change*:
only where the magnetization flips, at a **flux transition**, does the
moving field induce a short pulse in the coil. The electronics of the drive
turn each pulse into one short low pulse on a digital line, `RDATA`. That is
all we get from a disk: a line that ticks once per transition, and silence
in between.

So a disk cannot store bytes, not even bits. It stores the *time between
transitions* along a circle, and everything else is encoding.

The geometry, in the words this book uses:

```
   one arm position  =  one CYLINDER  =  two TRACKS, one per side

             side 0   .......*.......     the track under the upper head
                             :
             side 1   .......*.......     the track under the lower head

   the stepper motor moves the arm from cylinder to cylinder:

      cylinder   0     1     2    ...    77    78    79
                 |     |     |            |     |     |
       outermost +-----+-----+--- ... ----+-----+-----+ innermost
                 ^                                    ^
                 |                                    |
      the track 0 switch closes here      the same number of bits on the
      (the only position the drive        shortest circle: the hardest
      can sense directly)                 place to record
```

Three sensors complete the drive:

* The **index** sensor gives one pulse per revolution, a fixed point on an
  otherwise featureless circle. A 3.5" disk has no index hole: the drive
  takes the pulse from its spindle.
* The **track 0** switch closes when the arm is at the outermost cylinder.
  Every other position is reached by counting steps from there.
* The **write protect** sensor looks at the sliding tab of the disk.

The spindle turns at 300 rpm, one revolution in 200 ms. The speed is fixed
in angle, not along the track, so every track holds the same number of bits,
and the inner tracks are the densest ones.

There is no "you are at sector 5" line, no bit clock and no byte boundary.
Everything else is convention.

### MFM

If a transition meant "1" and silence meant "0", a long run of zeros would
be one long silence, and the reader would have to divide it by the bit
period of a drive that wrote the disk years ago with its own motor speed.
That does not work. The data stream has to carry its own clock.

**MFM** (modified frequency modulation) does this with two rules. Each data
bit owns a **bit cell** of 4 µs (our disks hold 250,000 bits per second):

1. A 1 writes a transition in the middle of its cell.
2. A clock transition is written at the boundary between two cells only if
   the bits on both sides are 0.

Here is `1 0 1 1 0 0 1`. `|` marks the cell boundaries, `+` the cell centers:

```
data bits:     1     0     1     1     0     0     1
            |--+--|--+--|--+--|--+--|--+--|--+--|--+--|
flux:          ^           ^     ^        ^        ^
gaps:          <--- 8 us -->     <- 6 us ->
                           <4us  >        <- 6 us ->
```

Four of the five transitions are 1 bits in their cell centers. The fifth is
a clock transition on the boundary between the two zeros. What the head
reads back is only the spacing: 8, 4, 6 and 6 µs.

Transitions stand either on a center or on a boundary, and these alternate
every 2 µs. We call this 2 µs unit a **half-cell**. Between two neighboring
transitions there are always 2, 3 or 4 half-cells:

```
data bits      spacing
1 1            2 half-cells (4 us)   center to center
0 0 0 ...      2 half-cells (4 us)   boundary clock to boundary clock
1 0 0          3 half-cells (6 us)   center to boundary clock
0 0 1          3 half-cells (6 us)   boundary clock to center
1 0 1          4 half-cells (8 us)   center, skipped center, center
```

Nothing shorter is possible, because a boundary clock needs two zeros next
to it and a center transition is a one. Nothing longer is possible, because
a run of zeros clocks every boundary in it. We call the three classes
**short**, **medium** and **long**, and the time from one transition to the
next a **gap**.

A decoder therefore does three things: measure each gap, sort it into
short, medium or long, and unfold the classes into bits. Unfolding works
like this: walk along the half-cell grid, write a 0 for every half-cell
that a gap skips and a 1 where it lands. The grid positions alternate
between clock slots (`c`) and data slots (`d`), and the data bits are every
second slot:

```
slots:      1 0 0 0 1 0 1 0 0 1 0 0 1
slot kind:  d c d c d c d c d c d c d
data bits:  1   0   1   1   0   0   1
```

So the class of a gap is not enough. A short gap is `1 1` in one place and
a run of zeros in another. The decoder also has to know whether it stands
on a data slot or on a clock slot, and only a sync mark (below) tells it.

### What smears the gaps

Real gaps are never 4.000, 6.000 and 8.000 µs:

* **Speed.** The drive that wrote the disk and the drive that reads it both
  miss 300 rpm by a fraction of a percent, and motors wander. All gaps
  stretch or shrink together.
* **Jitter.** Noise moves every transition a little, independently.
* **Peak shift.** Two transitions close to each other push each other apart.
  Short gaps read longer than written, long gaps shorter. This is
  systematic and depends on the data, and it is worst on the inner
  cylinders.
* **Damage and splices.** Weak spots, dropouts, and the places where a
  write began or ended produce gaps that are not MFM at all.

Peak shift is predictable, so the writing drive fights it with **write
precompensation**: it moves a transition a little in the opposite
direction, on the inner cylinders, and lets the medium push it back.
A reader therefore sees what is left after the writer's correction, and
that rest differs from drive to drive.

The classic circuit that recovers the clock from the flux is the **data
separator**, built as a **PLL** (phase-locked loop): an oscillator at
roughly the half-cell rate, pulled earlier or later by every transition
until it runs in step with the disk. Every floppy controller of the time
has one, the WD1772 of the 1581 included. Ours works differently, see
[The adaptive estimate](#the-adaptive-estimate).

### The track: sync marks, fields and CRC

A track is a circle without beginning and end. The head lands somewhere in
the middle of something. The format that gives it structure came from IBM
and was taken over by the Western Digital controllers, the 1581 and the
MEGA65. Its elements:

**Gap bytes.** Runs of the filler byte `0x4E` separate everything. They give
the drive time to switch the write current off, to settle after a head
change, and the controller time to think. (Not to be confused with the
flux gaps above. This book says "gap bytes" when it means the filler.)

**Preamble.** Twelve bytes `0x00` in front of each field. In MFM a run of
zeros is one short gap after the other: the easiest signal to lock onto.

**Sync mark.** Then three bytes `0xA1`, but written with one clock
transition missing. Written as the disk sees it, 16 slots per byte, a 1 for
a transition:

```
data bits:    1    0    1    0    0    0    0    1
data 0xA1:   0 1  0 0  0 1  0 0  1 0  1 0  1 0  0 1    gaps: L M S S M
sync 0xA1:   0 1  0 0  0 1  0 0  1 0  0 0  1 0  0 1    gaps: L M L M
                                      ^
                               the missing clock
```

Read the slot row as a 16-bit number and you get the **raw word** of the
byte. A normal `0xA1` is `0x44A9`, the sync mark is `0x4489`. Its gaps read
long, medium, long, medium, and normal data can never produce that: a long
gap always ends on a cell center, a medium gap after a center always ends on
a boundary clock, and from a boundary the next transition is at most a
medium away. So "long, medium, long" cannot occur in data. This is the
**A1 sync mark**. It tells the reader where a byte begins, and with that
also which slots are data slots. Three of them in a row form the **A1
train**. The byte after the train is the **address mark** and says what
kind of field follows.

There is a second special mark, `0xC2` with a missing clock (raw word
`0x5224`), the index mark of the IBM format. The 1581 does not write it, but
the WD1772 knows it, and so do our encoder and decoder.

**Fields.** An **ID field** is the label of a sector: address mark `0xFE`,
then four bytes C, H, R, N (cylinder, head, sector number, size code; N is 2
for 512 bytes), then two CRC bytes. A **data field** is the payload: address
mark `0xFB` (or `0xF8`, "deleted data", which nobody uses), 512 bytes, two
CRC bytes. To read sector 7, a controller reads ID fields until one says
R = 7 with a good CRC, and then takes the data field that follows.

**CRC.** CRC-16/CCITT, polynomial `0x1021`, preset `0xFFFF`, computed over
everything from the first `A1` of the train to the last byte of the field.
If you feed the received CRC bytes into the generator as well, a good field
leaves the register at zero. After the three `A1` alone the register holds
`0xCDB4`, which is why a decoder can start a field with that value.

One sector of a 1581 track:

```
 ... 4E 4E          gap bytes
 00 x 12            preamble
 A1 A1 A1           sync train (missing clock)
 FE  C H R N        ID address mark and the label
 CRC CRC
 4E x 22            gap bytes ("gap 2")
 00 x 12            preamble
 A1 A1 A1           sync train
 FB  512 bytes      data address mark and payload
 CRC CRC
 4E ...             gap bytes, then the preamble of the next sector
```

At 250 kbit/s one byte takes 32 µs, and one revolution of 200 ms holds
6250 bytes. This **byte time** of 32 µs is the beat of the whole system.
Ten sectors do not fill the 6250 bytes, and they should not. The rest is
slack, and it absorbs the speed differences between drives, so that the
tenth sector of a track written by a fast drive does not overwrite the first:

```
  one track, unrolled: the left and the right edge are the same place

      index                                                        index
        :                                                            :
        v                                                            v
     ---+------+------+------ ... ------+------+------+-----------+---
        |  1   |  2   |                 |  9   |  10  |   slack   |
     ---+------+------+------ ... ------+------+------+-----------+---
        |                                                |
        +-------- 6250 bytes = one revolution = 200 ms --+
```

A sector is found by its label, not by its position, so the sectors need not
be in numerical order on the track. Placing them so that the next one
arrives when the host is ready for it is called **sector interleave**. It
is a choice of the formatter.

### The write splice

A drive never rewrites a whole track in normal use. It rewrites one data
field: it switches the write current on just after the ID field and off just
after the CRC of the data. That leaves two scars, and only the second one is
dangerous. The first is followed by the preamble and the sync train of the
new field, which anchor the reader again. At the second one, new flux meets
old flux at an arbitrary phase, sometimes with half a transition. The format
puts both scars into gap bytes where nothing has to be decoded, but a
reader still sees the flux there, and by bad luck it can look like legal
MFM, even like a sync mark. Our decoder treats every splice as an attacker;
see [Qualifying the sync mark](#qualifying-the-sync-mark).

## The Commodore 1581

### Anatomy of a 1581

The 1581 (1987) was Commodore's last 8-bit drive: 3.5" double density disks
with 800 kB in a standard MFM format. A Commodore drive is a computer of its
own. The C64 sends it requests over the serial IEC bus ("open the file named
SHADES", "give me the next byte"), and the drive does the rest with its own
CPU, RAM, ROM and controller. That is why the core contains a second
computer for each drive.

The parts of a 1581, as its CPU sees them:

```
   IEC bus <---> 8520 CIA       ($4000) --+
                                          |
                 8 kB RAM       ($0000) --+
                                          +--  6502 CPU, 2 MHz
                 32 kB DOS ROM  ($8000) --+
                                          |
 mechanism <---> WD1772 FDC     ($6000) --+
```

The 8 kB of RAM can hold a whole physical track (ten sectors of 512 bytes),
and the DOS uses this as a track cache.

The CIA is the nervous system. Port B talks to the IEC bus (CLK and DATA in
both directions, ATN in, the ATN acknowledge) and carries one lodger: the
write protect sense on bit 6. Port A belongs to the mechanism:

```
PA0  side select        out  which surface the head reads
PA1  /READY             in   the mechanism reports a disk turning at speed
PA2  /MOTOR             out  spindle motor on (active low)
PA3  device number      in   jumper: device 8..11
PA4  device number      in       "
PA5  power LED          out  blinks while an error is pending
PA6  activity LED       out  lit while the drive works on a job
PA7  /DISK CHANGE       in   latched: a disk was removed
```

`/DISK CHANGE` is a latch, not a level. It is set when a disk leaves the
slot and stays set, also after a new disk is inserted, until the head is
stepped. The DOS answers a disk change with one step in and one step out to
clear it.

A 1541 has one LED for activity and errors. A 1581 has two: PA6 is lit while
a job runs, and an error is shown on the power LED. While an error is
pending the DOS toggles PA5 every 100 ms, and when the error is cleared it
stops toggling and leaves the LED as it is, on or off. Only the blinking
means "error", never the level. The MEGA65 has one drive LED; how both LEDs
of a 1581 end up on it is in [Disk drives](drives.md), section "The drive
LED".

The WD1772 talks to the **mechanism** (a Chinon FB-354 in the original
1581) through the standard floppy interface: a bundle of single-purpose,
active-low lines. The MEGA65's internal drive has the same interface, and
that is the hardware fact that makes the internal 1581 possible: the FPGA
can drive these lines itself and be the electronics of a 1581.

The drive model of the MiSTer core also has a 6522 VIA at `$2000`, which
the real 1581 does not have. It models a parallel cable extension and is
idle in normal use.

### The 1581 disk format

Physically a 1581 disk has 80 cylinders, 2 sides, 10 sectors of 512 bytes
per track, numbered 1 to 10: 819,200 bytes.

The DOS thinks in **logical tracks** 1 to 80 with **40 logical sectors** of
256 bytes, numbered 0 to 39. Logical track T is cylinder T - 1. Logical
sectors 0 to 19 are on side 0, 20 to 39 on side 1, and each physical sector
holds two consecutive logical sectors. The first directory block as an
example:

```
the DOS asks for:  logical track 40, sector 3
   cylinder 39            track - 1
   side 0                 sector 3 is in 0..19
   physical sector 2      two logical per physical: 0,1 -> 1;  2,3 -> 2; ...
   second half            odd logical sector number
```

A `.d81` file is the logical view in order, 819,200 bytes without header.
The directory lives on logical track 40 (cylinder 39), in the middle of the
disk: sector 0 is the header with the disk name, sectors 1 and 2 hold the
BAM (block availability map), the directory chain starts at sector 3. That
is why every session of the drive begins with a burst of activity on
cylinder 39.

### The WD1772 floppy disk controller

The WD1772 sits between the 6502 and the mechanism. It has its own data
separator, steps the head, watches the index, finds ID fields, checks CRCs
and moves bytes one at a time. The CPU sees four registers: command/status,
track, sector and data.

The commands come in four types:

| Type | Commands | What they do |
|---|---|---|
| I | Restore, Seek, Step, Step In, Step Out | Move the head. Restore steps outward until track 0. Options: spin-up wait, verify. The two lowest bits set the **step rate**: 6, 12, 2 or 3 ms per step |
| II | Read Sector, Write Sector | Find a matching ID field with a good CRC, then move 512 bytes through the data register |
| III | Read Address, Read Track, Write Track | Read Address returns the next ID field that comes by (C, H, R, N and the two CRC bytes). Write Track writes a whole raw track and formats the disk |
| IV | Force Interrupt | Stop whatever runs |

Three status signals give the rhythm: **BUSY** (status bit 0) while a
command runs, **DRQ** (data request) when the data register needs service,
and **INTRQ** when a command is done. Three error flags matter later:
**RNF** (record not found: no matching ID with a good CRC within five index
pulses), **CRC error** and **LOST DATA**.

The disk does not wait. Once a transfer runs, a byte arrives every 32 µs,
and the host has one byte time to fetch it. If it is late, the next byte
overwrites the data register and the controller sets LOST DATA:

```
BUSY   __/~~~~ find the ID field ~~~~:~~~~~~~ 512 data bytes ~~~~~~~~~\____
DRQ                                  |     |     |     |  ...  |
                                     <32us >  fetch each byte before
                                              the next one arrives
INTRQ                                                              |
                                                          command done
```

Two more details: after a Type II command found its ID field, the data mark
has to follow within 43 byte times, or the controller gives up on this pass
and searches on. And Read Address copies the found cylinder number into the
*sector* register; the 1581 DOS relies on that.

### How the 1581 DOS uses the WD1772

The core runs the original DOS ROM 318045-02 (or JiffyDOS, if the user
loads it). We get every behavior of the real drive, and we have to meet
every assumption of that ROM, written down or not.

The DOS is a loop: it reads a command from the IEC bus, turns it into
**jobs** ("read logical track 40, sector 3") and runs each job against the
hardware. A job returns a code, and the error channel turns it into the
messages every C64 user knows: `20, READ ERROR` (header not found),
`23, READ ERROR` (data CRC), `74, DRIVE NOT READY`.

Four places of the ROM shaped our design:

**The transfer loop at `$C969`** polls BUSY, then DRQ, then reads the data
register. In the worst case it takes 34 CPU cycles (17 µs at 2 MHz) to fetch
a byte, against a byte time of 32 µs. Comfortable, as long as the bytes come
at disk pace and never faster.

**The status epilogue at `$CD3F`** turns the WD status into a job code with
a table at `$CD5A`. The CRC and the RNF bits form the index:

```
WD status flags          table result          what the DOS does
neither CRC nor RNF      job OK                takes the data
RNF only                 error                 "20, READ ERROR", retries
CRC only                 error                 "23, READ ERROR", retries
CRC and RNF together     0x00 = job OK  (!)    takes corrupt data
```

On a real WD1772 both flags at once almost never happen, so the hole does not
matter there. A controller model that sets both on a failure delivers corrupt
sectors as good ones. Our controller never reports a CRC error and RNF
together.

**The LOST DATA branch at `$CD49`** inside the same epilogue skips a `PLP`
that the other paths execute. The routine then returns through a misaligned
stack and the 6502 jumps into the void. On a real 1581 a LOST DATA is
practically impossible, so the bug never shows. For us it means: LOST DATA must be
possible, because the real chip has it, but it must never be reported
without a real reason.

**The readiness check at `$CD7B`, with its exam at `$CDBC`.** Before the first
job on a stopped drive, the DOS switches the motor on and waits 80 ticks of
its 10 ms timer, 0.8 s. Then it looks at the disk change line (PA7). If a
change is flagged, it steps in and out, waits 18 ms and looks again; if the
line is still set, the job ends with error 74. Then it examines `/READY`
once: 30 reads of PA1 within about 200 µs, and a single "not ready" fails
the job with error 74, before any command reached the WD1772. No retry, no
patience: 0.80 s after motor on for an unchanged disk, 0.83 s after a disk
change. Before a Read Address the DOS examines `/READY` again, without
looking at PA7. [READY and its traps](#ready-and-its-traps) tells what this
exam does to a READY signal that we have to synthesize.

The style of the DOS matters as well:

* It asks for 6 ms per step in every Type I command (12 ms if its probe of
  the CIA clock at `$C36A` fails).
* It positions relatively and checks the position with Read Address instead
  of trusting the step count.
* It reads a track side with ten single Read Sector commands in rotational
  order: it asks Read Address where the head is, starts with the sector
  after that one and wraps from 10 to 1. Each command follows the end of
  the previous one within a tenth of a millisecond.
* It retries failed jobs a few times before it reports an error.

### How the DOS writes and formats

**Writing.** The DOS does not write a block when the C64 saves it. It keeps one
track side (ten sectors, 5120 bytes at `$0C00` to `$1FFF`) in its RAM as a
cache, marks it dirty (`$87`) and writes it back later: when the bus has been
quiet for 32 ticks of 10 ms (about 0.32 s; `U0>I` changes this), or when a
job needs another track or side. The write-back always rewrites the whole
side, also for one changed block:

```
Read Address x2   where is the head? (the ID CRC is checked in software)
Write Sector x10  sector R+1, R+2, ... wrapping from 10 to 1, back to back,
                  about 66 us between the end of one and the next command
pause 1.65 ms
Read Address, then ten Read Sectors, compared with the cache ("verify")
```

So a `SAVE` shows up as Write Sectors in groups of ten. The verify runs if bit
7 of `$8D` is set. The DOS loads it from byte 6 of the BAM block (track 40,
sector 1) when it logs a disk in: it is set on disks formatted by a 1581 (and
by this core, which runs the 1581 DOS), and cleared on disks formatted by the
MEGA65 core. `U0>V1` switches it on. A difference in the verify ends with
`25, WRITE ERROR`. A failed write-back is tried three times; after that the
side is lost, although the `SAVE` was acknowledged long ago. The motor keeps
running for about 10 s after the last job.

The DOS samples the write protect tab (CIA port B bit 6) only when it logs a
disk in. Later writes onto a protected disk are refused with
`26, WRITE PROTECT ON` before a single command reaches the WD1772. A tab that
is closed after the log-in is noticed through bit 6 of the WD1772 status.

**Write precompensation.** The DOS sets the P bit of its write commands
(routine `$CFE3`) so that the WD1772 precompensates on cylinders 1 to 43, and
not on cylinder 0 and 44 to 79. That is the outer half of the disk, the
opposite of what you would expect; we do the same, see
[The writer](#the-writer-cells-pulses-and-precompensation).

**Formatting.** `N:` (the `HEADER` command) runs a Restore and then, for each
cylinder and side, one Write Track whose data the DOS feeds byte by byte.
The WD1772 turns three byte values into special patterns: `F5` writes an `A1`
sync mark with the missing clock and presets the CRC, `F6` writes the `C2`
mark, `F7` writes the two CRC bytes. The stream of the 1581 DOS:

```
32 x 4E
10 times (sector R = 1 .. 10):
   12 x 00   3 x F5   FE C H R 02   F7       the ID field
   22 x 4E   12 x 00  3 x F5   FB  512 x 00  F7   35 x 4E
then 4E until the WD1772 says it is done
```

That is 6122 byte times of the 6250 of one revolution, 2 % slack. After each
side the DOS reads all ten sectors back. One error ends the format, with a
half formatted disk; there is no retry. A real 1581 formats a disk in about
one and a half minutes.

### F011 media: the MEGA65's own dialect

The MEGA65 has its own floppy controller, the F011, a reimplementation of
the controller of the Commodore 65. It drives the same mechanism and writes
the same MFM in the same IBM grammar, almost. A disk that was formatted by
the MEGA65 differs from a 1581 disk in three ways:

* **No preamble before ID fields.** The F011 writes the sync train of an ID
  field directly after the gap bytes, without the twelve `0x00`. Data fields
  get their preamble in both dialects.
* **A track info block.** At the start of each track the F011 writes an extra
  field: sync train, address mark `0x65`, then track number, data rate,
  encoding and sector count, with a CRC. A WD1772 never looks for it.
* **A cut-off eleventh sector.** The F011 formats sector after sector until
  the index pulse comes and then switches the write current off. Ten
  sectors fit, and the start of an eleventh, cut by a splice. On the disks
  we know, the cut comes after the eleventh ID field is complete: the track
  has a valid ID field "sector 11" without data.

```
1581:
 ..4E | 00 x12 | A1 A1 A1  FE id CRC | 4E x22 | 00 x12 | A1 A1 A1  FB data CRC |..
        preamble before EVERY sync train                              (ten sectors)

F011:
 TIB | ..4E | A1 A1 A1  FE id CRC | 4E x23 | 00 x12 | A1 A1 A1  FB data CRC |..
  ^           ^ no preamble before ID fields, data fields keep theirs
  track info               .. | A1 A1 A1  FE sector-11 id CRC | cut at the index
  block                        the eleventh ID, its sector cut off
```

These disks matter, because today the natural way to get data onto a real
3.5" disk is to write it with the MEGA65. So the internal 1581 reads both
dialects, and each difference above shaped the decoder: it qualifies only
what both dialects guarantee (the shape of the sync train and the order "ID
before data") and nothing that only one of them provides.

## The hardware chain

### The floppy connector of the MEGA65

The internal drive hangs on a standard 34-pin floppy cable. All lines are
active low. The FPGA pins are the same on R3, R4, R5 and R6, and so is
everything in this book: there is no board-dependent code in the internal
1581.

| Signal in the core | FPGA pin | Direction | What it does |
|---|---|---|---|
| `f_rdata_i` | P1 | in | one short low pulse per flux transition |
| `f_index_i` | M2 | in | one pulse of about 2 to 3 ms per revolution |
| `f_track0_i` | N2 | in | low while the head is at cylinder 0 |
| `f_writeprotect_i` | P2 | in | low while the tab protects the disk |
| `f_diskchanged_i` | R1 | in | low after a disk was removed, until the next step with a disk |
| `f_motora_o` | M5 | out | spindle motor on |
| `f_selecta_o` | N5 | out | drive select; the drive drives its outputs only while it is selected |
| `f_side1_o` | M1 | out | which head reads |
| `f_stepdir_o` | P5 | out | step direction, high = outward |
| `f_step_o` | M3 | out | one low pulse moves the head by one cylinder |
| `f_density_o` | P6 | out | always `'1'`: double density |
| `f_wgate_o` | N3 | out | write gate: the head writes while it is low |
| `f_wdata_o` | N4 | out | one low pulse per flux transition to write |

The board tops tie `f_motorb_o` and `f_selectb_o` to `'1'`: a second drive on
the cable is never used. What sits between the FPGA and the connector
(buffers, pull-ups, levels during configuration) is not documented in this
repository.

On a PC the side line low means "head 1". On the 1581 the same level is side 0,
whose ID fields carry H = 0. Do not let the PC naming confuse you; see
[Side select](#side-select).

### Blocks and clocks

```
 board pins                50 MHz (QNICE clock)             core clock, 31.5/32.7 MHz
 (R3 to R6 the same)       physical_1581_controller          iec_drive.sv
                                                               c1581_multi.sv
 RDATA INDEX TRK0  ------>   physical_1581_inputs              c1581_drv.sv: one 1581
 WPROT DSKCHG                physical_1581_mfm_decoder           6502 at 2 MHz
                             physical_1581_rdahead               8520 CIA, RAM, ROM
 MOTOR SELECT SIDE <------   step, read and write engines        fdc1772.v at 8 MHz
 DIR STEP DENSITY            physical_1581_mfm_encoder            (phys_mode)
 WGATE WDATA       <------   physical_1581_writer
                                   |                                 |
                                   |  toggles, levels (2 flip-flops)  |
                                   |<------------------------------->|
                                   |  read FIFO, 512 bytes ---------->|
                                   |<---------- write FIFO, 4 bytes  |
                                   |                                 |
                             physical_1581_diag                PA1 /READY, PA7 /DSKCHG,
                             (QNICE device 0x0108)             PB6 /WPROT come from the
                                                               controller
```

Everything that touches the mechanism runs on one clock: `c64_clk_sd_i`, the
50 MHz clock of QNICE (`C_FDC_HZ` in `physical_1581_pkg.vhd`). One cycle is
20 ns, a half-cell of MFM is 100 cycles, a byte 1600. We use this clock
because it is exact and the same in PAL and NTSC and with the HDMI flicker-free
clock switching, and because it already reaches `main.vhd`. The MEGA65's own
decoder runs at 40.5 MHz, where a half-cell is 81 cycles; we did not take
over that divisor. All timing constants of the controller live in
`physical_1581_pkg.vhd` and as generics of the controller.

The 1581 runs in the core clock domain. `iec_drive_ce_proc` in `main.vhd`
makes a 16 MHz enable from the core clock, `c1581_multi.sv` divides it to the
2 MHz of the 6502 and the 8 MHz enable (`clk8m_en`) of the WD1772 model.
[Clock domains and resets](#clock-domains-and-resets) explains the crossings.

### The interface between the WD1772 model and the controller

`fdc1772.v` and `physical_1581_controller.vhd` talk over a small set of
signals (`phys_*` in `fdc1772.v`, `c1581_drv.sv` and `main.vhd`). There are
four kinds of request, each an event that crosses the clock domains as a
toggle (a level that changes once per event):

| Request | Parameters | Answer |
|---|---|---|
| one step | direction | step acknowledge toggle, after the step's recovery time |
| an operation | op code, track, sector, side, deleted mark, precompensation, a 2-bit sequence tag | done toggle with the same tag, result code, flags rnf, crc, deleted, and the found C, H, R, N |
| cancel | | the running operation ends with `RES_CANCELLED` |
| (levels) | motor request (CIA PA2), side (CIA PA0), enable | |

The op codes are `RDOP_READ_SECTOR` (`000`), `RDOP_READ_ADDRESS` (`001`),
`RDOP_VERIFY` (`010`), `WROP_WRITE_SECTOR` (`100`) and `WROP_WRITE_TRACK`
(`101`). `RDOP_READ_TRACK` exists in the package, but `fdc1772.v` never
issues it: Read Track finishes at once and returns nothing, in physical mode
and with disk images alike. Writes travel on the same channel as reads, with
the same sequence tag, the same latch and the same result codes.

The parameters are levels that do not change from before the toggle until the
next request, so the controller samples them at the toggle without a
synchronizer. The sequence tag pairs every result with its request: a result
of an operation that was cancelled in the meantime has an old tag, and
`fdc1772.v` drops it instead of taking it as the result of the next command.
A request that arrives while the controller is busy is latched, the latest
one wins. Two done toggles are at least `C_DONE_GAP` (8) clocks apart: two
toggles that came closer could reach `fdc1772.v` as no edge at all, for
example a cancelled operation followed by a pending request that ends at once.

The result codes are in [Reference tables](#reference-tables). One rule
holds for all of them: **the crc flag and the rnf flag are never set
together.** The table of the DOS at `$CD5A` turns that combination into
"success" ([How the 1581 DOS uses the WD1772](#how-the-1581-dos-uses-the-wd1772)).
The controller never produces it, and the status multiplexer of `fdc1772.v`
masks it again (`RNF & ~phys_crc_l`).

The same three CIA inputs that a disk image drives come from the controller
in physical mode: PA1 `/READY` from `media_ready`, PA7 `/DSKCHG` from
`change_latched`, PB6 `/WPROT` from the write protect line.

**Image mode stays untouched.** Every one of these paths is gated by
`phys_mode` in `fdc1772.v`; with physical mode off, the WD1772 model is the
one of the MiSTer core. Even small things are kept apart: the 1581 ROM checks
at power-on that the data register reads back what was written into it. In
physical mode it does (`cpu_din`), in image mode the register keeps its old
behavior (`data_in`), on which the loading of images depends.
`tb_fdc1772_image_golden.sv` compares the image path with a recorded
transcript.

## Mechanics: motor, index, steps and disk change

### Input conditioning

`physical_1581_inputs.vhd` brings the five input pins into the 50 MHz domain,
each through two flip-flops. TRACK0, WPROT and DSKCHG are inverted to
positive logic and not filtered (the write path filters write protect and
disk change itself, see [The write gate and its guards](#the-write-gate-and-its-guards)).
RDATA keeps its polarity and is not filtered here; short pulses are handled
when the gaps are measured ([Measuring gaps](#measuring-gaps)).

INDEX gets a glitch filter: only a low level that lasts `G_INDEX_MIN_LOW_CYC`
(10,000 cycles, 200 µs) is an index pulse. The shortest real index pulse is
about 1.5 ms, the mechanisms we know give 2 to 3 ms. So `index_edge_o` comes
200 µs after the pin fell, once per pulse. The block also measures the period
and the width of the index pulses, for the diagnostic device only: nothing in
the controller judges the speed of the disk.

### Motor and drive select

`f_selecta_o` is low as long as the drive is in "Internal 1581" mode, also with
the motor off, so that index, track 0, write protect and disk change are
always valid. The motor follows the DOS: CIA PA2 (`/MOTOR`) goes through
`c1581_drv.sv` and `fdc1772.v` to the controller, which switches `f_motora_o`.
The controller has no spin-up logic of its own. READY comes with the first
index pulse ([READY and its traps](#ready-and-its-traps)). Bit 7 of the WD1772
status shows the motor, as on the real chip.

### Stepping and head settle

One step, as the step engine of the controller (`step_st`: `SI_IDLE`,
`SI_SETUP`, `SI_LOW`, `SI_REC`) makes it:

```
 step request (toggle from fdc1772.v)
   |
   v   24 us      4 us
 DIR =X=========================================================
 STEP  ~~~~~~~~~~~\____/~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
                       |<--- 3 ms recovery (4 ms after a --->|
                       |     change of direction)             |
                       |                                      acknowledge (toggle)
 head_settled  \_______|______________________________________________/~~~~~~
                       |<------------------ 18 ms ------------------->|
                                                            (not to scale)
```

* The direction is set up 24 µs before the pulse (`G_DIR_SETUP_CYC`), the
  pulse is 4 µs low (`G_STEP_LOW_CYC`).
* After the pulse the engine waits 3 ms (`G_STEP_REC_CYC`), or 4 ms after a
  change of direction (`G_STEP_REV_CYC`), then it acknowledges the step:
  3.03 ms or 4.03 ms after the request.
* Independently of the acknowledge, `head_settled` falls when a step is
  accepted and rises 18 ms (`G_SETTLE_CYC`) after the trailing edge of the
  last step pulse. Reads and writes wait for it. A new step kills the running
  settle count; otherwise the count of the previous step could run out during
  the next pulse.
* `head_settled` is `'1'` after reset. A Restore with the head already on
  track 0 needs no step, and with `head_settled` low it would wait for ever.
  An assertion rejects `G_SETTLE_CYC = 0` for the same reason.
* For 700 µs after the write gate closed (`G_WR_GUARD_CYC`), a step request is
  held back and executed afterwards, never dropped: a lost step toggle would
  leave the WD1772 model waiting for an acknowledge that never comes.

Type I commands (Restore, Seek, Step) run in physical mode without asking for
READY, as on a real WD1772, which has no READY input. The DOS has to be able to
step without a disk, because stepping is how it clears the disk change latch.
Two more rules in `fdc1772.v`:

* A Type I command keeps BUSY for at least 1.5 ms (`PHYS_T1_MIN_TICKS`). The
  ROM writes a command and then waits for BUSY to rise (`$CBF4`). A Seek to
  the track where the head already is needs no step and would end in less
  than a microsecond; the ROM would miss BUSY and wait for ever.
* A Restore gives up after 255 steps without track 0 and reports a seek
  error.

When the step engine finishes a step outward and the track 0 sensor is active,
the controller sets its head estimate (`head_cyl`) to 0. The estimate counts
the steps from there. Nothing depends on it, it is only shown by the
diagnostic device: the DOS checks its position with Read Address, and the
track register of the WD1772 model decides where a Seek goes.

### The step rate

The two lowest bits of a Type I command choose the step rate of the WD1772:
6, 12, 2 or 3 ms. The 1581 DOS asks for 6 ms in every command. In physical
mode `fdc1772.v` keeps that pace: when it requests a step it loads
`phys_rate_cnt` from the rate bits (`phys_rate_ticks`, in ticks of the 8 MHz
enable: 48000, 96000, 16000, 24000), and the Type I state machine goes on only
when the count has run out *and* the controller has acknowledged the step. The
pace is the slower of the two: 6 ms for the 1581 DOS, with the 3.03 ms of the
controller as the lower bound. A Seek over 39 cylinders takes 234 ms, as on a
real 1581.

Every accepted command clears the count, as on the real chip, where the rate
delay belongs to the command: a Force Interrupt ends it, and the next command
starts at once.

The reason: at the pace of the acknowledge, 3 ms, the head of some
mechanisms ends two cylinders short after a long seek; their stepper loses an
electrical cycle. The DOS notices that with its Read Address and steps again,
so no data is lost, but the mechanism should only hear the pace that the DOS
asks for. And the step rate and READY depend on each other, see
[Trap: a step rate nobody asked for](#trap-a-step-rate-nobody-asked-for).

### Side select

`f_side1_o` equals CIA PA0, as on the original 1581, where PA0 drives the side
line of the mechanism directly. Pin low selects the surface whose ID fields
carry H = 0: side 0 of the DOS, the first half of a D81 with the header, the
BAM and the directory. The mapping comes from reading sector headers on both
surfaces, and the comment in the controller warns: do not derive it again
from the F011 register model of the MEGA65 core. The C65 DOS sets the side
register and the side pin of the F011 independently while it formats, which
leads to the wrong answer.

A side change waits 100 µs (`G_SIDE_SETTLE_CYC`) before a read or write
starts, and it resets the decoder.

### Disk change

The mechanism sets its disk change line when a disk leaves the slot, and the
line stays active, also after a new disk was inserted, until a step pulse
arrives while a disk is in the drive. The controller keeps its own latch,
`change_latched`, which the DOS sees as `/DSKCHG` on PA7:

* set by the disk change line;
* set on reset and when the drive is disabled, that is, when it leaves or
  enters the "Internal 1581" mode: a switch between an image and the real
  drive is a change of the disk for the DOS, which must read the directory
  again and must not keep a stale BAM;
* cleared at the end of a step's recovery time, if the line of the mechanism
  is released then. A step without a disk cannot clear it.

A disk change ends a running read at once (`RES_DISK_CHANGED`, on the level of
the line). A write ends on the *edge* of the line, not on its level: the
mechanism holds the line until the next step, and a level would block a DOS
that writes again after a swap without stepping first.

The 1581 DOS looks at PA7 at the start of a job and clears it with one step
in and one step out ([How the 1581 DOS uses the WD1772](#how-the-1581-dos-uses-the-wd1772)).
READY does not look at the latch, see
[Why READY ignores the disk change latch](#why-ready-ignores-the-disk-change-latch).

### Write protect

The write protect line goes to CIA PB6, where the DOS reads it when it logs a
disk in, and to bit 6 of the WD1772 status for Type I commands. For Write
Sector and Write Track, bit 6 reports a write that was refused because of the
tab. A write command meets four more checks before the write gate can open, see
[The write gate and its guards](#the-write-gate-and-its-guards). There is no
switch in the menu: the tab of the disk is the only guard. A switch that is
off by default would make every `SAVE` fail with error 26 for no visible
reason, and one that is on by default protects nobody.

## Reading

### The decoder chain

The decoder turns the RDATA pulses into ID fields and data fields. It is a
chain of small blocks, all on the 50 MHz clock, wrapped by
`physical_1581_mfm_decoder.vhd`:

```
 RDATA --> mfm_gaps --> mfm_quantise --> mfm_gaps_to_bits --> mfm_bits_to_bytes
           cycles       short/medium/    data bits,           bytes, A1 sync
           between      long/invalid,    A1 candidates        events
           edges        estimate
                                                                  |
                         mfm_decoder: sync qualification,  <------+
                         record grammar, field state machine, crc
                                  |
                                  v
                   ID fields:   C, H, R, N, CRC good or bad
                   data fields: start, 512 bytes, end with CRC good or bad
```

The stages come from the MEGA65's own floppy decoder by Paul Gardner-Stephen
(mega65-core, commit `a9158930`, LGPL v3); the adapted files say so in their
headers. What we kept and what we changed:

| Stage | MEGA65 | Here |
|---|---|---|
| CRC (`physical_1581_crc`) | CRC-16/CCITT, MSB first | the same |
| gaps (`physical_1581_mfm_gaps`) | time between two falling edges | the same, plus: gaps shorter than 320 ns are merged into the next one |
| quantiser (`physical_1581_mfm_quantise`) | fixed windows at 40.5 MHz | windows that follow the speed of the disk |
| gaps to bits (`physical_1581_mfm_gaps_to_bits`) | bit table, A1 = long, medium, long, medium | the same, plus: an invalid gap clears the history |
| bits to bytes (`physical_1581_mfm_bits_to_bytes`) | byte framing | the same |
| field parser (`physical_1581_mfm_decoder`) | a mark after any three syncs; any sync starts over, also inside a field; delivers only the sector it was asked for | new: the sync train is qualified by its timing, a data mark needs an ID right before it, data marks `F8` and N other than 2 are understood, the matching moved into the controller |

The F011 can be permissive, because its users read the data through a CRC and
retry. Our consumer is the 1581 ROM, which has the holes described in
[How the 1581 DOS uses the WD1772](#how-the-1581-dos-uses-the-wd1772). So our
decoder is strict, and behind it the controller hands over only sectors whose
CRC is good.

### Measuring gaps

`physical_1581_mfm_gaps` runs a counter that restarts at every falling edge of
RDATA and outputs the count: the gap since the previous edge, in cycles of
20 ns. Nominal gaps are 200, 300 and 400 cycles.

A gap shorter than `C_GAP_GLITCH` (16 cycles, 320 ns) is no flux: a real gap is
ten times longer. Such a **runt** is an electrical double pulse. Its edge is
dropped, but its time is kept: the counter runs on, so the runt's time ends up
in the next gap and no time is lost. The limit has to be this low. With a
looser limit, for example 120 cycles, a noise pulse late in a gap makes the
stage drop the *next real* edge instead, and two gaps become one wrong but
valid gap (60 + 200 = 260 cycles, a "medium"): silent corruption. At 16 cycles
only true double pulses are merged, and everything longer stays a loud error
further down.

The first edge after a reset only starts the counter; the time since the reset
is no gap.

### The adaptive estimate

The quantiser sorts each gap into short, medium, long or invalid. For that it
needs to know how long a half-cell is *right now*: the disk and the drive that
wrote it turn at their own speed, and that speed wanders. The quantiser keeps
an **estimate** of the half-cell, `est`: 100 cycles nominal, kept in
fixed point with 1/16 cycle resolution, limited to 90 to 110 cycles (±10 %).

A gap G is classified as the nearest of 2, 3 or 4 estimates, with the borders
at 2.5 and 3.5 estimates. It is accepted if it is within half an estimate of
its class:

```
          |<- short ->|<- medium ->|<-  long  ->|
   -------+-----+-----+------+-----+------+-----+-------
         1.5    2    2.5     3    3.5     4    4.5      (in estimates)
 invalid                                                  invalid

 at est = 100 cycles:  short 150..249   medium 250..349   long 350..450
```

The windows touch. There are no dead bands between the classes, so a gap is
always one of the three, unless it is far outside. Textbook windows have dead
bands between the classes (for example 160 to 240, 258 to 342 and 355 to 445
cycles; `C_GAP_SHORT_LO` and its neighbors in the package still hold them for
a reference model in the benches). On the inner cylinders, from about 60 on,
peak shift puts gap after gap into such bands, and whole sectors become
unreadable for revolutions. On a disk, a gap is one of three symbols; refusing
to decide only means failing later.

After each accepted gap the estimate moves by 1/8 cycle towards the gap: up if
the gap was longer than its class, down if it was shorter. Only the sign
counts, not the size of the error. Peak shift is the reason. It is not noise
around the true value: short gaps only get longer and long gaps only get
shorter. Look at the errors of many gaps:

```
 error of each gap against the true half-cell, strong peak shift:

   shifted long gaps         most gaps            shifted short gaps
   ooooo---------------------ooooooooooooooo---------------------ooooo
   read too short            on time                    read too long
                                   ^                    ^
                            median here          mean pulled here
```

An averaging filter chases the mean and ends up at a biased value; with strong
peak shift it runs into its limit and misclassifies. The sign step finds
the median: the point where as many gaps are longer as shorter, which is the
true speed of the unshifted majority. From nominal to a limit takes 80 gaps.

A gap outside every window is **invalid** (class `11`). It means loss of
lock: the field parser drops a field in progress, all sync qualification starts
over, and the estimate goes back to 100 cycles. Invalid gaps are normal between
fields and at splices; `CNT_GAPERR` of the diagnostic device counts them.

Why the tolerance is half an estimate and not tighter: peak shift moves the
gaps of a genuine sync train by as much as the junk at a write splice deviates
from legal values. No window per gap can tell the two apart. The next two
sections tell them apart by structure instead.

### From gaps to bytes

`physical_1581_mfm_gaps_to_bits` turns each class into one or two data bits,
depending on the last bit:

| last bit | gap | data bits |
|---|---|---|
| 0 | short | 0 |
| 1 | short | 1 |
| 0 | medium | 1 |
| 1 | medium | 0 0 |
| 0 | long | 0 1 |
| 1 | long | 0 1 |

The last bit tells where the decoder stands: 1 after a transition in a cell
center (a data transition), 0 after a clock transition on a boundary. A long
gap that starts on a boundary is not legal MFM. It occurs only inside the sync
mark, where the clock is missing, and the sync mark puts the decoder back on
the right slot.

It also keeps the last four classes. When they are long, medium, long, medium,
it reports an **A1 candidate**: the tail of the raw word `0x4489` of a sync
mark. The candidate sets the last bit to 1, and
`physical_1581_mfm_bits_to_bytes` starts a new byte there and reports an `A1`
sync event instead of a data byte. Here is the end of a zero run and the first
`A1` of a sync train, in half-cells:

```
 slots:  ..1 0 | 0 1 0 0 0 1 0 0 1 0 0 0 1 0 0 1    (00 byte | A1 = 0x4489)
 gaps:     3(M)   4(L)    3(M)  4(L)   3(M)
                  L M L M --> candidate
                  first to last edge: 14 half-cells
 next A1:  2(S) 4(L) 3(M) 4(L) 3(M) --> the next candidate, 5 gaps later
```

### Qualifying the sync mark

A candidate is cheap: four classes in the right order. At a write splice, old
and new flux meet at a random phase, and the junk there can produce that
order. Splices on real disks produce chains of alternating 446 and 344 cycle
gaps: each one inside the window of a long or a medium gap, a new candidate
every two gaps. The decoder therefore checks the structure of the whole train:

**Span.** The four gaps of a real candidate span 4 + 3 + 4 + 3 = 14 half-cells.
Peak shift moves single transitions, but inside the four gaps every inner
transition makes one gap longer and the next one shorter by the same amount,
so the sum hardly changes. The decoder adds the four raw gap lengths and
requires 14 estimates within half an estimate: 1400 ± 50 cycles at nominal
speed. The splice junk sums to 446 + 344 + 446 + 344 = 1580 and is rejected
(`CNT_A1_REJECT`).

**Spacing.** In a train of three `A1`, each byte gives its candidate after its
own four gaps, and one short gap bridges from one byte to the next:

```
 gaps:        L M L M   S L M L M   S L M L M   then the mark byte
                    ^           ^           ^
 candidate          1           2           3
 gaps since last    -           5           5
```

The first candidate is provisional. Only a candidate exactly five gaps after
the previous one extends the train; any other spacing starts a new train with
this candidate as its first. The overlapping junk candidates, two gaps apart,
never make a train. After the third candidate the decoder is locked and the
next byte is the address mark. The three `A1` are fed into the CRC by the
decoder itself, so the field is checked from the first `A1` on.

### The record grammar

Junk that passes both timing checks is rare, but it exists: there are disks
with two timing-perfect false trains per revolution at their splices. The last
line of defense is meaning: the order of fields that every formatter writes,
because the WD1772 needs it.

* `FE` after a train opens an ID field, always. A false one costs nothing: its
  CRC fails.
* `FB` or `F8` after a train opens a data field only if it is **armed**: an ID
  field with a good CRC must have come right before it. An ID with a good CRC
  arms, a new `FE`, an accepted data mark and an ID with a bad CRC disarm. A
  data field without its label cannot exist on a disk, so an unarmed data mark
  is ignored (`CNT_DAM_UNARMED`).
* A data mark needs a second credential: a **zero run** right before its sync
  train. The decoder counts runs of short gaps; a run of at least 16 (two
  bytes of `00`, `C_QUANT_SYNC_RUN`) that ended at most 6 gaps
  (`C_QUANT_SYNC_LAT`) before the first candidate of the train counts. Every
  formatter writes 12 bytes `00` before a data field, and so does every Write
  Sector. ID fields do not need the run, because the F011 writes them without
  a preamble ([F011 media](#f011-media-the-mega65s-own-dialect)). Requiring it
  for IDs would make every F011 disk unreadable.
* A full train followed by `FE` starts a new ID field even in the middle of
  another field. Legal data cannot contain three `A1` with missing clocks, so a
  real ID always wins over a false field that swallowed it. The damage of any
  false start is limited to some gap bytes.

The timing checks keep junk away from the parser; the grammar and the CRC make
sure that junk which gets through anyway delivers nothing.

The length of a data field comes from N of the last ID (128 to 2048 bytes; the
controller only accepts N = 2, 512 bytes). Twelve clocks after the last CRC
byte the decoder reports the field with "CRC good" (residue 0) or "bad". An
invalid gap inside a field ends it without a report.

### One weak sync byte

The quantiser judges every gap alone. If one pass of the head recorded the
*first* of the three sync bytes weakly, one of its long gaps can fall below the
border to medium; for example, peak shift shrinks it from 8 to 6.88 µs, 344
cycles against a border of 350. That byte gives no candidate, the other two are
no train of three, and the field is invisible in every revolution, although
every bit on the disk is right. A WD1772, which times each transition against
its PLL, would most likely have read it. When this hits an ID during the
verify of a format, the format stops with `20, READ ERROR`, because a format
does not retry.

So the decoder accepts a **train of two** in one situation, while the parser is
idle:

* Two candidates exactly five gaps apart (the second and third `A1`), each
  with a good span. The byte after them is taken as the mark, and the decoder
  feeds the missing `A1` into the CRC before the mark, so the field is checked
  as after three.
* `FE` on two: the ID is reported only if its CRC is good. With a bad CRC
  nothing happens: no report, and the arm of the ID before it stays. A false
  pair in junk therefore stays silent.
* `FB`/`F8` on two: needs the arm, and a zero run that ended 7 to 11 gaps
  before the first candidate of the pair (the window of a train of three,
  moved by the five gaps of the missing byte). A pair right behind the zero
  run is the start of a train, not its end; that is why the window starts at
  7 and not at 6.
* A pair never starts a new field in the middle of another one. That stays the
  privilege of a full train.
* A weak second or third byte is not tolerated. After a weak second byte a
  byte completes between the two remaining candidates; after a weak third byte
  the byte after the pair is the damaged `A1` and not the mark.

The tolerance exists only with the production generics of the decoder.
`RD_CTRL` of the diagnostic device switches it off at run time, and
`CNT_TOL_HIT` counts each use. One limit remains: a false `FE` on a pair keeps
the parser busy for six bytes, so a false `A1 A1 FE` with three to five bytes
of the zero run left before a real data field would hide that data field for
one revolution. No write and no splice puts such a pattern there, because the
zero run and its sync train are always written in one pass.

### Read operations of the controller

The controller (`physical_1581_controller.vhd`) turns fields into operations.
Its read part:

```
 RD_IDLE --request--> RD_WAIT --ready, settled--> RD_SEARCH --ID matches--> RD_DAM
    ^                  (1.1 s)                    (5 index edges,            (43 byte
    |                                              1.3 s)                     times)
    |                                                 |                        |
    |                                          Read Address:                data mark
    |                                          first ID with R in 1..10        |
    |                                                 v                        v
    |<------------- done, tagged result ------- RD_ADDR                    RD_STREAM
    |                                           (6 bytes)                (bytes into
    |                                                                     the FIFO)
    |                                                                         |
    +<------------- done, tagged result --------------------- data CRC good or bad
```

Every state can also end the operation early with a tagged done (not ready,
not found, cancel, disk change).

* **RD_WAIT** waits for READY, a settled head and a settled side, at most
  1.1 s (`G_READY_WD_CYC`, then `RES_NOT_READY`). Leaving it resets the
  decoder.
* **Read Sector** searches for an ID with C equal to the track and R equal to
  the sector, and a good CRC. H is not compared, as on a WD1772; the side
  line has chosen the surface already. N has to be 2, otherwise the result is
  `RES_UNSUPPORTED_SIZE`. The search ends after five index edges
  (`G_SEARCH_EDGES`) or 1.3 s (`G_SEARCH_WD_CYC`) with
  `RES_RECORD_NOT_FOUND`, or `RES_ID_CRC_ERROR` if a matching ID with a bad
  CRC was seen.
* After a match the data mark has to come within 43 byte times
  (`G_DAM_TIMEOUT_CYC`), as on a WD1772; otherwise the search goes on, and
  when its budget is used up the result is `RES_MISSING_DAM`.
* **RD_STREAM** pushes every data byte into the read FIFO as it comes off the
  disk, and the data CRC decides the result. A watchdog ends a stream that
  stops in the middle with a CRC error, not with "not found", because of the
  `$CD5A` hole.
* **Read Address** takes the first ID that comes, with a good or a bad CRC,
  and pushes its six bytes (C, H, R, N and the stored CRC). The 1581 ROM
  checks that CRC itself. Only IDs with R from 1 to 10 count: an F011 disk has
  a valid ID "sector 11" at the end of each track, which a real WD1772 would
  report, and the 1581 ROM, which does not expect it on a 1581 disk, can stop
  logging in the disk when it gets it. The filter shows the DOS a clean
  ten-sector disk. The decoder still sees and counts every ID.
* **Verify** (a Type I command with the verify bit) is done by the first ID
  with C equal to the track and a good CRC.

### The quarantine: delivery at disk pace

The DOS must never see a byte of a sector whose CRC was not checked. The read
FIFO (`physical_1581_rdfifo`, 512 bytes, one sector) is therefore a
**quarantine**. The controller pushes the bytes as they come off the disk, but
the WD1772 model does not present them until the done of the operation has
arrived with a matching sequence tag and with neither the crc nor the rnf flag:

```
 decoder --bytes, as they arrive--> +----------------------+
                                    |  read FIFO, 512 bytes |
 controller result (tag matched):   +-----------+----------+
                                                |
   good ---------------> present one byte per 31.5 us, DRQ for each
   CRC error, not found,
   cancel -------------> drain inside the WD1772 model: no byte, no DRQ
```

Presentation follows the WD1772 rules:

* One byte every `PHYS_PACE_TICKS` = 252 ticks of the 8 MHz enable: 31.5 µs,
  63 cycles of the 2 MHz 6502, 1.6 % faster than a byte on the disk. The
  transfer loop of the ROM needs at most 34 cycles per byte, so 29 cycles of
  margin remain.
* A byte is presented on time whether or not the previous one was fetched. If
  DRQ is still up, the data register is overwritten and LOST DATA is set. It
  has to be the truth: with the stack bug at `$CD49` a false LOST DATA crashes
  the DOS.
* A presentation waits while the 6502 is in the middle of reading the data
  register (up to about 0.5 µs). Presenting into an open read would give the
  CPU one byte twice, swallow a DRQ, and report a false LOST DATA.
* BUSY stays up for at least one byte time after the last DRQ. The ROM polls
  BUSY before DRQ and would otherwise leave the last byte in the register.

This costs time: a sector is presented only after it has passed under the head
completely, so the DOS gets it about 16 ms later than from a real WD1772. For
one sector nobody notices. For a whole track it would cost a revolution per
sector, which the read-ahead buffer avoids.

### The read-ahead buffer

The DOS reads a track side with ten Read Sectors in rotational order and sends
the next one about 66 µs after BUSY of the previous one fell. With a real
WD1772 BUSY falls right after the data CRC, and the next ID is still about a
millisecond away. Behind the quarantine BUSY falls one presentation later:

```
 the 20 ms after sector R has passed under the head:

 ms           0     2     4     6     8     10    12    14    16    18    20
 disk            ID    |<------------ data field of R+1 -------------->|
 presented    |<------- sector R: 512 bytes in 16.1 ms -------->|
 the DOS                                     asks for sector R+1 ^
 read-ahead           |<---------- takes R+1 and checks it ---------->|
```

By the time the DOS asks for R+1, its ID went by long ago. Without help the
controller would have to wait for the next revolution: 200 ms per sector, two
seconds for a track side.

So after a clean Read Sector the controller keeps listening, and
`physical_1581_rdahead` captures the sectors that pass under the head into a
buffer of 512 bytes, with the same checks as a live read: an ID with a good
CRC and N = 2, the data mark within 43 byte times, exactly 512 bytes, a good
data CRC. A capture that fails one check leaves nothing behind. A Read Sector
for the sector that the buffer holds, or that it is capturing right now, is
served from the buffer:

* `RD_ADOPT` waits until the capture is complete (at most 40 ms). If the
  capture fails, or anything below ends the engine, the request goes the live
  way with its full budget (`CNT_RD_AHEAD_DROP`).
* `RD_COPY` copies the 512 bytes into the read FIFO, one byte per 16 clocks
  (164 µs in all), waits 64 clocks and reports the done with the same result
  and tag as a live read (`CNT_RD_AHEAD`).

The rules that keep it safe:

* The buffer is used only when everything is perfect. It can make a read
  faster, never make it fail.
* The engine starts only after a clean live Read Sector. Every step, side
  change, motor stop, loss of READY, disk change, Force Interrupt and decoder
  reset switches it off and empties it, and so does every operation other than
  a Read Sector served from the buffer: a live read, a Read Address, a Verify,
  every write. So the first sector after any of these is always read live.
* A held sector is released 24 ms after its own data mark
  (`G_DATA_WD_CYC`): long enough for a sector at 10 % under speed, too short
  for anything old.
* The next capture releases the previous sector only when its own data mark
  arrives.

So every sector served from the buffer left the disk after the last of these
events and at most 24 ms before it was asked for. The WD1772 model does not
know the difference: it still presents nothing before a clean, tagged done.

Two details of `RD_COPY` come from the clock domain crossing: the write
pointer of the read FIFO crosses into the core clock domain over a false path
in `CORE.xdc`, and 16 clocks between two pushes make sure that the other side
never samples the Gray-coded pointer while two bits change. The 64 clocks
before the done make sure that the done does not overtake the last bytes in
the pointer synchronizer, because the WD1772 model finishes on "done and FIFO
empty".

With the buffer, the ten sectors of a track side take about one revolution
plus a sector, the same as with a real WD1772: nine of the ten come from the
buffer.

## Writing

### From the data register to the pins

```
 6502 writes the data register of the WD1772 model (fdc1772.v, core clock)
   |   DRQ = "the write FIFO has room"
   v
 physical_1581_wfifo: 4 bytes, Gray pointers         core clock -> 50 MHz
   |
   v
 controller, WR_STREAM / WR_TRK_STREAM: adds sync, mark, CRC,
   |   takes one byte per word slot
   v
 physical_1581_mfm_encoder: byte or mark -> 16 cells, running CRC
   |
   v
 physical_1581_writer: 4-word FIFO, serializer, precompensation,
   |   500 ns pulses, the write gate
   v
 f_wdata_o, f_wgate_o (registered, idle '1')
```

The controller owns every pin of the mechanism, so the encoder and the writer
sit inside it. A write is an operation on the same channel as a read
([The interface between the WD1772 model and the controller](#the-interface-between-the-wd1772-model-and-the-controller)),
and a Write Sector uses the same ID search as a Read Sector.

DRQ means "the FIFO has room". The FIFO holds four bytes, so the DOS has more
slack than with the one data register of the real chip, never less. The full
flag of the FIFO is computed in the core clock domain, where the DRQ is needed,
so no level has to cross clocks. A Write Sector takes at most 512 bytes; writes to
the data register outside of an operation are dropped and counted
(`CNT_WR_FIFO_OVF`).

Three words for the rest of this part. The **feed** is a level from the
controller to the WD1772 model that means "send me bytes": DRQ is set while
the feed is up and the FIFO has room. A **word slot** is the 32 µs in which
the writer writes one byte as 16 cells. A **session** is one write burst of
the writer, from its first cell to its last.

The writer is the writer of the Amiga core AExp, which uses the same
mechanism, with its lessons: only registered outputs and one driver per pin,
reset to `'1'` (a glitch of 20 ns on WDATA is written as flux); one pulse of
500 ns in the middle of the cell; a write gate that is a condition evaluated
in every clock; "done" is defined at the output stage, not when the FIFO is
empty.

### The MFM encoder

`physical_1581_mfm_encoder` makes a 16-cell channel word from each byte,
clock bit first:

```
 word = c7 d7 c6 d6 ... c0 d0            c7 leaves first
 c_i  = (not d_(i+1)) and (not d_i)      with d_8 = the last data bit of the byte before
```

The last data bit is carried across every byte boundary, also across marks
and CRC bytes. A missing clock cell is fatal on a disk and invisible in a
simulation that does not decode the flux independently, which is why the
benches check the written flux with an independent decoder. Marks are fixed
words: `A1` is `0x4489` (the normal word would be `0x44A9`), `C2` is `0x5224`
(normally `0x52A4`). The encoder keeps the CRC of the field as it goes (preset
`0xFFFF`, `0xCDB4` after three `A1`), and the controller emits the CRC as two
plain bytes, high byte first.

### The writer: cells, pulses and precompensation

`physical_1581_writer` shifts the cells out at 100 cycles (2.000 µs) each, on
the exact 50 MHz clock: 32 µs per byte. The pace comes from the writer alone,
never from the drive's 8 MHz enable. Each `1` cell becomes one low pulse of
25 cycles (500 ns) on WDATA, launched in the middle of the cell (cycle 50).
The mechanism takes pulses from 0.2 to 1.1 µs; only the falling edge is
written. 500 ns sits in the middle of that window, and the launch in the middle
of the cell leaves room for precompensation.

**Precompensation** shifts a pulse by 7 cycles (140 ns) against peak shift
(see [What smears the gaps](#what-smears-the-gaps)). The writer looks at a
window of seven cells with the written cell in the middle and compares the gap
before the pulse with the gap after it:

```
 gap before < gap after  -> write 140 ns early   (pairs 2/3, 2/4, 3/4 half-cells)
 gap before > gap after  -> write 140 ns late    (pairs 3/2, 4/2, 4/3)
 equal                   -> no shift
```

The pulse that peak shift would push into the longer gap is written early
into the shorter one. Cells near the start or the end of a write are not
shifted. 140 ns is what a real Amiga writes on this mechanism; the Amiga core
measured it from flux captures. A WD1772 shifts by about 125 ns.

When to precompensate is the DOS's choice: the WD1772 model passes the P bit
of the command (`phys_wr_precomp` is `not cmd[1]`), and the 1581 DOS asks for
precompensation on cylinders 1 to 43. Following P reproduces what a real 1581
writes, and that is what other drives read best. `WR_CTRL` of the diagnostic
device can force it off or on for experiments.

### Write Sector and its splice

A Write Sector of the DOS finds the ID first and then writes the data field
into the gap behind it, in the same revolution, as the WD1772 does:

1. `WR_WAIT`: READY, head and side settled, the writer idle, the tab
   qualified as writable (see below).
2. The ID search of Read Sector: C, R, a good ID CRC, N = 2.
3. On the match the controller raises the feed, and DRQ starts in the
   WD1772 model.
4. `WR_GAP` counts 22 byte times from the end of the ID CRC. If the FIFO is
   still empty then, the operation ends with `RES_LOST_DATA` and the gate never
   opens.
5. `WR_STREAM` writes 531 bytes with the gate open:

```
 byte   0..11   12 x 00            the zero run (no CRC)
       12..14   3 x A1 (4489)      CRC preset at the first
           15   FB  (F8 deleted)   data mark
       16..527  512 data bytes     from the FIFO; a missing byte writes 00
      528, 529  CRC high, low
          530   FF
```

The gate is open for 531 x 1600 = 849,600 cycles (16.99 ms). Here is what the
rewrite does to the track that the format wrote:

```
 format:  |A1 A1 A1 FE C H R N CRC|4E x22|00 x12|A1 A1 A1 FB|512 bytes|CRC|4E x35|
 rewrite: |<--------- untouched -------->|<= gate: 00x12 A1x3 FB 512 CRC FF =>|
                               splice in ^                                    ^ splice out
```

The new field starts where the format's zero run starts, and its own zero run
gives the reader the credential that a data mark needs
([The record grammar](#the-record-grammar)). The splice at the end falls into
the gap bytes behind the field.

The 22 byte times are 35,200 cycles. `G_WR_GAP_CYC` is 22 x 1600 - 488: the
488 cycles are the latency of the decoder (it reports the ID a little before
the last cell ends, -27 cycles) plus the write pipeline from the match to the
first cell at the pin (515 cycles), measured in the write bench. The gate opens
within about one cell of the 22 byte times. The image path of `fdc1772.v`
uses the same 22 byte times as the deadline for the first byte.

If a byte is late in the middle of the field, the writer writes `00` and sets a
sticky LOST DATA, and it goes on: an erased hole in the middle of a track is
worse than a wrong byte that the DOS's verify catches. The first byte is
different: without it the gate never opens, as on the real chip.

The done of a write comes only when the writer is idle and the feed has been
low for 16 clocks (`C_FEED_LOW_CYC`), so BUSY of the WD1772 model falls only
after the last cell is on the disk. While a write runs and until the writer is
done, the decoder is held in reset: RDATA means nothing while the head writes.

### The write gate and its guards

`f_wgate_o` is a registered AND of all of these, evaluated in every clock:

```
 a real cell at the output stage   AND  writer state STREAM   AND  no abort latched
 AND no abort term in this clock   AND  no underrun           AND  no cut at the index
 AND controller enabled            AND  motor requested       AND  READY
 AND tab qualified as writable
```

The moment one term is gone, the gate closes and WDATA goes high in the same
clock, cutting a pulse in flight. An abort is latched for the rest of the write,
so a term that comes back cannot open the gate again. An underrun of the writer
itself (abort reason `0x40`, `CNT_WR_UNDERRUN`) cannot happen in normal
operation: for a missing byte the controller writes a word with `00`, so the
writer always has a word.

**The tab qualifier** (`wr_ok` in the writer): the write protect line must read
"writable" for 10 ms of accumulated time (`C_WR_WPROT_QUAL_CYC`), counted
only while the drive is enabled and 50 µs after it was selected
(`C_WR_SEL_SETTLE_CYC`). A protected level that lasts four samples (80 ns,
`C_WR_FILT`), or the edge of a disk change, revokes it, so a swapped disk has
to qualify again. A 20 ns glitch does not.

A write meets these checks on its way:

| Where | Check | Result |
|---|---|---|
| `fdc1772.v`, command start | tab protected | status bit 6 alone, no request, BUSY for 1.5 ms |
| `WR_WAIT` | tab protected, or not qualified within 1.1 s | `RES_WRITE_PROTECTED` |
| `WR_WAIT` | not READY within 1.1 s | `RES_NOT_READY` |
| ID search | no matching ID within 5 index edges or 1.3 s | `RES_RECORD_NOT_FOUND` (or `RES_ID_CRC_ERROR`) |
| writer, before the first cell | every live term and the tab again (it waits for two buffered words) | otherwise the session is discarded: `RES_WRITE_PROTECTED` |
| any time after `WR_WAIT` | Force Interrupt | `RES_CANCELLED` |
| | disk change edge | `RES_DISK_CHANGED` |
| | protected for 4 samples | `RES_WRITE_PROTECTED` |
| | motor off, READY lost, side changed | `RES_CANCELLED` |

The disk change *latch* is no reason to refuse a write. The DOS checks PA7 at
the start of every job, and without a disk there is no ID for a Write Sector
and no index pulse for a Write Track, so nothing can be written anyway.

Never the wrong sector: the gate opens only behind an ID with the right C and
R and a good CRC, found in the current revolution; the side is latched when
the write starts and a side change aborts it.

After the gate closes, steps are held back for 700 µs while the write current
decays ([Stepping and head settle](#stepping-and-head-settle)). A reset or a
switch of the drive mode closes the gate in the next clock; the sector is
then torn, as on a real 1581 that is switched off while writing.

There is no menu switch for writes and no extra safety logic on a separate
clock: if the 50 MHz clock stopped, the whole machine would be dead anyway,
and the mechanism itself ignores WGATE while the tab protects the disk.

## Formatting

### Write Track

A Write Track writes one whole track from index pulse to index pulse with the
bytes the DOS feeds ([How the DOS writes and formats](#how-the-dos-writes-and-formats)):

1. `WR_WAIT` as for a sector, then `WR_TRK_ARM`: the feed goes up at once,
   because the DOS loads the first bytes long before the index comes.
2. At the next index edge (200 µs after the pulse began, see
   [Input conditioning](#input-conditioning)), an empty FIFO ends the
   operation with `RES_LOST_DATA` and no gate. Otherwise the gate opens and
   `WR_TRK_STREAM` writes one byte per word slot:

   | Byte from the DOS | Written |
   |---|---|
   | `F5` | `A1` with missing clock; the first `F5` of a row presets the CRC |
   | `F6` | `C2` with missing clock |
   | `F7` | CRC high, and in the next slot CRC low |
   | anything else | the byte |
   | nothing (FIFO empty) | `00`, LOST DATA is set |

   The CRC is preset only on the first `F5` of a row, not on every one: a CRC
   preset again at the second `A1` gives a value that no reader accepts.
3. At the next index edge the controller ends the write in one clock, and the
   writer cuts the current word at the next cell boundary, as the real chip
   does. The track is written for one revolution less about 10 µs; the index
   filter delays start and end alike, so it only rotates the track by a few
   bytes.
4. The DOS keeps feeding `4E` until BUSY falls; those bytes are dropped and
   counted in `CNT_WR_FIFO_OVF`, which is not an error here.

There is no check of the rotation speed: the track of the 1581 DOS fits with
4 ms to spare, and a disk that turns much too fast fails the verify of the
DOS, as on a real 1581. Watchdogs end a Write Track whose index does not come:
300 ms for the start, 260 ms for the end (`RES_NO_INDEX`).

### A whole disk

Per side the DOS waits for the index, writes one revolution, reads all ten
sectors back (a Read Address and ten Read Sectors, most of them served by the
read-ahead buffer), and then goes to the other side or one cylinder in. A Write
Track waits for its index anyway, so a side costs three revolutions and a
cylinder 1.2 s, whatever the step rate. 80 cylinders take about 96 s, as long
as with a real WD1772. Without the read-ahead buffer, every sector of the
verify would cost a revolution, and a format would take about four times as
long.

A format has no retry. One error, for example a sector header that the verify
cannot find, ends it with a half formatted disk.

## READY and its traps

The mechanism of the original 1581 has a READY line: "the disk turns at
speed". The mechanism of the MEGA65 has none; pin 34 of its connector is the
disk change line. So the controller has to make READY up from what it can
see, the motor request and the index pulses. The DOS looks at READY in one
moment only and does not retry, so the rule has to fit that moment.

### What the DOS expects

Before the first job on a stopped drive, the DOS switches the motor on, waits
0.8 s, and examines `/READY` once ([How the 1581 DOS uses the WD1772](#how-the-1581-dos-uses-the-wd1772)):

```
 0 s       motor on (CIA PA2 low)
           |
 0.62 to   |  first index pulse of a typical mechanism (+ 200 us filter)
 0.67 s    |  -> READY
           |
 0.80 s    |  the exam: 30 reads of PA1, one "not ready" = 74, DRIVE NOT READY
 0.83 s    |  the same exam after a disk change (step in, step out, 18 ms first)
           |
 0.82 to   |  the second index pulse
 0.87 s    v
```

There is no second exam and no retry. The DOS examines READY once more right
before a Read Address, without looking at the disk change line.

### The rule

`media_ready` in `physical_1581_controller.vhd`:

* READY rises with the **first index edge** after the motor was switched on,
  for every disk: one that sat in the drive for hours, one that was just
  inserted, one that the drive was just switched to. An index edge that came
  while the motor was off does not count.
* READY falls when the DOS switches the motor off, on reset, when the drive
  leaves the "Internal 1581" mode, and when no index edge came for **500 ms of
  settled time** (2 x `G_PERIOD_MAX_CYC`). Then it waits for the next edge.
* Settled time is time in which the step engine is idle and the head has
  settled (18 ms after the last step pulse). While the head steps, the count
  is held at 0, and it starts again from 0 when the head has settled. An index
  edge that arrives during a step still counts.
* Reads and writes wait up to 1.1 s for READY (`G_READY_WD_CYC`).

READY says nothing about the speed. Whether the flux can be read is the
business of the decoder and of the CRCs. The protection of the data does not
depend on READY either: without a disk the disk change line stays set and the
DOS ends its job with 74 before it reads or writes; every sector read is
checked by its CRC; a Write Sector needs a good ID first; a Write Track starts
at an index edge; and every state of the write engine aborts when READY falls.

### Trap: the second index pulse

A rule that waits for two index pulses, one full revolution from edge to edge,
would be a stronger proof of a turning disk. But on a mechanism whose first
pulse comes 0.62 to 0.67 s after the motor was switched on, the second one
comes at 0.82 to 0.87 s, after the exam, and the job fails with 74 although
the disk turns. No second pulse fits between the first one and the exam. With
the one-pulse rule the job succeeds if the first pulse comes before the exam:
up to 0.80 s after motor on for an unchanged disk, 0.83 s after a disk change.
That is the limit of the ROM itself.

### Trap: index pulses that pause while the head steps

Some mechanisms deliver no index pulses (and no read data) while the head moves.
The TEAC FD-235HF-C929, -C940 and -C991 gate both until 15.8 to 17.9 ms after
the last step pulse ("ready and seek-complete gate", sections 8.3.9 and 8.3.10
of their specification, Rev. A). Which other mechanisms do the same is not
documented. During a long seek the disk turns, but the controller sees no index
edge.

The DOS recalibrates the head inside `UI` (a warm reset of the drive), `UJ` and
at power-on: a Restore to track 0 and a Seek back to the directory on cylinder
39, for example 39 steps out and 39 steps in. At 6 ms per step each train takes
about a quarter of a second, and two trains in a row can hide two index pulses.
A rule that drops READY after 500 ms without an index pulse, counted in plain
time, would drop it right before the exam that follows the recalibration. A
program that sends `UI` and then a command over a fast bus (JiffyDOS) would
meet the exam in that moment every time; with the slower bus of the stock
Kernal the next index pulse usually comes first. A real 1581 cannot fail like
that: the READY of its mechanism knows nothing about the head.

So the 500 ms count only the time in which the head rests and has settled.
`head_settled` rises 18 ms after the last step pulse, after the 17.9 ms of the
TEAC. The rule survives a mechanism that withholds its pulses for up to about
318 ms after a step (500 ms + 18 ms, minus one revolution). The price: steps
that never stop (drive music, some copy protections) keep READY as it is, and
a disk pulled out during a long seek is noticed 500 ms after the head has
settled. Until then the disk change latch guards the data.

`IDX_GAP_MAX_MS` of the diagnostic device shows whether a mechanism withholds
its pulses: about 200 if not, 2 to 5 revolutions after a recalibration if it
does ([The diagnostic device](1581-diagnostics.md)).

### Trap: a step rate nobody asked for

The 1581 DOS asks for 6 ms per step ([The step rate](#the-step-rate)). At that
pace a Seek across the whole disk, 79 cylinders, takes 474 ms. With a
mechanism that hides its index pulses during the seek and a READY that counts
plain time, that alone would drop READY. The step rate and the READY rule
belong together: 6 ms needs the settled-time rule. The way around it,
stepping faster than the DOS asks so that seeks stay short, makes the head of
some mechanisms end short of its cylinder.

### Why READY ignores the disk change latch

READY and the disk change latch never consult each other. On the original
mechanism they are two separate signals, and the ROM reads them separately: in
its readiness stage first PA7 and then PA1, and before a Read Address PA1
alone. A READY that waited for the latch to clear would add a dependency the
ROM does not expect. The latch guards the data (through PA7, and by ending
reads when the line changes); READY only says that the disk turns. A disk that
is pulled out shows up in READY on its own, by the silence on the index line.

## Clock domains and resets

```
 50 MHz (QNICE clock, c64_clk_sd_i)                core clock (clk_main_i)
                                                   (16 MHz enable for the drives:
                                                    6502 at 2 MHz, WD1772 at 8 MHz)
 physical_1581_inputs     levels: 2 flip-flops
 decoder, rdahead         <------------------->    fdc1772.v (phys_mode)
 controller               events: toggles plus     c1581_drv.sv: 6502, CIA,
 encoder, writer          2-bit sequence tags      ROM, RAM
 physical_1581_diag       parameters: stable
                          before the toggle
 read FIFO, write side    === Gray pointers ==>    read FIFO, read side
 write FIFO, read side    <== Gray pointers ===    write FIFO, write side
```

Each kind of signal crosses in its own way:

* **Levels** (motor request, side, enable, READY, track 0, write protect, disk
  change, head settled, the result fields): two flip-flops with `ASYNC_REG`,
  `iecdrv_sync` on the core clock side, `sync_p` in the controller.
* **Events** (step request and acknowledge, operation request and done, cancel)
  are toggles: one change of the level is one event, whatever the clock ratio.
  The done is used two core clocks after it was synchronized
  (`phys_rd_done_c_d2`), so that the result fields, which cross on their own,
  are stable by then.
* **Parameters** of a request (op code, track, sector, side, tag) do not change
  from before the toggle until the next request and are sampled without a
  synchronizer. The byte count of the last operation for the diagnostic device
  (`LAST_PRESENT`) crosses the same way: `fdc1772.v` sets it before the finish
  toggle that samples it.
* **Bytes** go through the two FIFOs with Gray-coded pointers (after Cummings,
  SNUG 2002). `CORE.xdc` declares the two clocks a false path in both
  directions. That is why `RD_COPY` of the read-ahead buffer spaces its pushes
  ([The read-ahead buffer](#the-read-ahead-buffer)).

Rules that look odd and are needed:

* **Both sides of a FIFO reset from the same event**: the QNICE reset, on the
  core clock side through a synchronized copy (`p1581_fiforst_s`), never
  `reset_core_n`. A FIFO whose one pointer is reset while the other one is
  not delivers stale or shifted bytes. What is left in a FIFO after a C64
  reset is drained: the read FIFO by the WD1772 model, the write FIFO by the
  controller.
* **Request toggles are never reset.** A reset of a toggle is a phantom event.
  After a reset of the drive the WD1772 model takes the current levels as the
  starting point.
* **The internal drive can move between drive 8 and drive 9.** `c1581_multi.sv`
  connects the one bundle of `phys_*` signals to the drive whose bit is set
  and re-encodes the toggles per drive, so a move never creates an edge.

The resets:

| Reset | Comes from | What it does to the internal 1581 |
|---|---|---|
| QNICE reset (`c64_rst_sd_i`) | power-on, a new core, the reset button held for 1.5 s | controller, decoder, writer and diagnostic device start from scratch, both FIFOs are emptied |
| C64 reset | a short press of the reset button, a reset from the menu | resets the drive's 6502 (through `iec_drives_reset`), and through `phys_active` disables the controller |
| disable | the C64 reset, leaving or entering "Internal 1581", the 255-cycle pause of every mode change | the controller stops every operation without a done, closes the write gate, switches motor, select, step and side off, sets the disk change latch, clears READY |

After a disable the DOS boots, finds PA7 set and does its step pair, as after a
disk change. One case is not covered: a QNICE reset alone in the middle of an
operation would leave the WD1772 model waiting for a done that never comes. In
the M2M framework a QNICE reset always comes with a C64 reset, so it cannot
happen.

The 16 MHz enable of the drives is computed from the nominal core clock
(`iec_drive_ce_proc`). When the HDMI flicker-free mode makes the core clock a
little slower or faster, the drives follow, so the ratio between the C64 and
its drives stays the same. See [Disk drives](drives.md), section "The clock of the
drives", and [Clocks and resets](clocks-and-resets.md).

## How a hardware problem is analyzed

The hardware is somewhere else, and there is no instrument on the floppy bus.
This is how we find a problem:

1. **Get dumps of the diagnostic device right after the failure**, and the
   context: the error message, stock Kernal or JiffyDOS, the board, whether
   the disk was in the drive at power-on, what was done before.
   [Making a dump](1581-diagnostics.md#making-a-dump) is written for the
   tester. Decode them with `diag_dump_decode.py`.
2. **Do the accounting.** A healthy session balances: `CNT_A1_CAND` is three
   times `CNT_A1_TRAIN`, the trace ring has one STEP per step and a REQUEST and
   a RESULT per operation, a track side is ten Read Sectors with nine from the
   read-ahead buffer. One count that does not fit points to a layer, often to
   a signal. Read the trace ring: what did the DOS ask for, in which order,
   and what did it get?
3. **Turn counts into times.** Example: a failed job keeps the motor on for
   11.03 s (the ROM's timeout). 53 index pulses counted in that time mean
   that the first pulse came between 0.465 and 0.665 s after motor on.
4. **Find out what the program sent to the drive.** Disassemble the program
   or cartridge that triggers the problem. A copy program that sends `UI`
   before every check explains a recalibration in every dump.
5. **Put the genuine ROM in the loop.**
   [rom_emu_1581](../../CORE/vhdl/test/rom_emu_1581/README.md) runs the real
   1581 ROM on a 6502 in Python against a model of our WD1772 contract and of
   the mechanism. The parameters of the model are the hypothesis: when the
   first index pulse comes, how long the mechanism hides its pulses after a
   step, the step pace, the READY rule. Sweep them until the model reproduces
   every dump without a free parameter. Run the stock ROM and the JiffyDOS ROM
   to separate the ROM from the hardware. `ready_matrix/` holds such a study.
6. **For decoder questions, use flux.** A Greaseweazle capture (`.scp`) of the
   disk as the failure left it shows what is on the disk. `scp.py` decodes it,
   `decmodel.py` is a model of our decoder for surveys of whole captures, and
   `tb_flux_dec.vhd` and `tb_flux_ctl.vhd` run the real RTL on the flux of one
   track (`run_flux_benches.sh`, `rtlcmp.py` compares model and RTL event by
   event). All in `CORE/vhdl/test/tb_physical_1581_flux/`.
7. **Look for the physical reason.** If the model needs an assumption (index
   pulses that pause while the head steps), look for it in the data sheets of
   mechanisms.
8. **Say what you know and how.** Mark every statement: seen on the
   hardware, read in the code, simulated, or inferred.
9. **Prove the fix.** Put the behavior of the hardware into the bench model
   (`mech_model_1581.vhd` can hide index pulses, generic `G_IDX_HIDE`), check
   the rule at the pins, run the mutation runner of the bench, and run a
   matrix of the genuine ROM with the rule before the change as a control: it
   has to fail where the hardware failed. Then add a word to the diagnostic device that
   turns the inference into a measurement at the next hardware test.
10. **Give the models the latencies of the real design.** A ROM model whose
    WD1772 presents the bytes as they come off the disk, like a real chip,
    cannot show the cost of the quarantine, which delays every sector by one
    sector time.

## Testing

The benches of the internal 1581 simulate up to 1.5 s of the 50 MHz clock and
take time: one simulated second of the controller costs about a quarter of an
hour. Run the bench of the unit you changed, quick sets while iterating, the
long runs once. [Testing without hardware](testing.md) explains the general
organization.

| Bench or tool | Covers | Time |
|---|---|---|
| `tb_physical_1581_codec/`: `tb_physical_1581_mfm_decoder.vhd` | the decoder, all qualification rules, the tolerance (scenarios) | under a minute |
| `tb_physical_1581_codec/`: `tb_physical_1581_quantise_ab.vhd` | eight decoders on the same stress flux: production and the rejected variants (fixed windows, a sync from every candidate, a sync only after a zero run, a narrow window outside fields, no span check, no record grammar, no tolerance). Each rejected variant has to keep failing the stress that ruled it out | minutes |
| `tb_physical_1581_codec/`: CRC and encoder benches | `physical_1581_crc`, `physical_1581_mfm_encoder` | seconds |
| `tb_physical_1581_codec/mutants_mfm_decoder.py` | mutation runner of the decoder | about 70 min |
| `tb_physical_1581_inputs/`, `tb_physical_1581_writer/` | inputs, read FIFO, write FIFO, writer | minutes |
| `tb_physical_1581_controller/run_tb_media_contract.sh` | READY, disk change latch, Read Address without sector 11, plus a mutation run | about 40 min |
| `tb_physical_1581_controller/run_tb_rdahead_ctl.sh` | the read-ahead in the controller, plus a mutation run | about 13 min |
| `tb_physical_1581_controller/run_tb_write.sh` | the write engine against a writable flux model and an independent Python twin (`wr_twin.py`) | 10 to 30 min per group |
| `tb_physical_1581_controller/`: controller, rdseq, rdahead_loop, ovf | read operations against a mechanism model | 7 to 45 min each |
| `tb_physical_1581_controller/`: `tb_physical_1581_rdahead.vhd`, `tb_mech_model_1581.vhd` | the read-ahead engine alone; the mechanism model of the benches | seconds |
| `tb_physical_1581_diag/tb_physical_1581_diag.vhd`, `mutants.py` | the diagnostic device | seconds; 10 min |
| `tb_physical_1581_flux/run_flux_benches.sh` | decoder and controller on recorded flux | 20 to 25 min |
| `CORE/C64_MiSTerMEGA65/rtl/iec_drive/tb_fdc1772_physical.sv` | the `phys_mode` parts of `fdc1772.v` with the polling of the ROM (iverilog); `+only25` step rate, `+only26` verify | about 17 min; 11 min; 2 min |
| `tb_fdc1772_image_golden.sv` (same folder) | the image path of `fdc1772.v` against a recorded transcript | minutes |
| `mutants_fdc1772.py` (same folder) | mutation runner of the `phys_mode` parts | about 47 min |
| `rom_emu_1581/`: `run_proofs.py`, `run_write_proofs.py`, `run_257_proofs.py` | the genuine ROM against the contract: reads, writes, READY, read-ahead, the LED | 1 to 6 min each |
| `rom_emu_1581/ready_matrix/run_matrix.sh` | the genuine ROM with both READY rules over index phases and mechanisms | about 1.2 core hours |
| `regression_1581/` | the benches of `physical_1581/` with their mutation runners and the flux benches, as a queue of 30 jobs on a clone | about 7.5 core hours |

Which ones for which change:

* the decoder: the decoder bench, then `run_flux_benches.sh`, the mutation
  runner once at the end;
* READY or the disk change latch: `run_tb_media_contract.sh`, and for a change
  of the rule the READY matrix of the genuine ROM;
* the read-ahead: `run_tb_rdahead_ctl.sh` and the rdseq and rdahead_loop
  benches;
* the write path: `run_tb_write.sh`, the writer and FIFO benches;
* the `phys_mode` parts of `fdc1772.v`: `tb_fdc1772_physical.sv` (`+only25`,
  `+only26` while iterating), `tb_fdc1772_image_golden.sv`, the genuine-ROM
  proofs, `mutants_fdc1772.py` at the end;
* the diagnostic device: its bench and `mutants.py`;
* a big change: the whole regression of `regression_1581/`.

## Where to find it in the code

| File | What is in it |
|---|---|
| `CORE/vhdl/physical_1581/physical_1581_pkg.vhd` | the 50 MHz timing constants, quantiser and sync constants, result codes, op codes, marks, write timing |
| `physical_1581_controller.vhd` | the step engine, `media_ready`, `change_latched`, the read engine (`RD_*` states), the write engine (`WR_*` states), the read-ahead hand-over; instantiates inputs, decoder, read-ahead engine, encoder and writer |
| `physical_1581_inputs.vhd` | synchronizers, index filter, index period and width |
| `physical_1581_mfm_gaps.vhd` | gap measurement, runt merge |
| `physical_1581_mfm_quantise.vhd` | the adaptive estimate and the classes |
| `physical_1581_mfm_gaps_to_bits.vhd`, `physical_1581_mfm_bits_to_bytes.vhd` | bits, A1 candidates, byte framing |
| `physical_1581_mfm_decoder.vhd` | span and spacing of the sync train, record grammar, tolerance for a weak sync byte, field state machine |
| `physical_1581_crc.vhd` | CRC-16/CCITT, bit-serial |
| `physical_1581_rdahead.vhd` | the read-ahead engine and its buffer |
| `physical_1581_rdfifo.vhd`, `physical_1581_wfifo.vhd` | the two clock-crossing FIFOs |
| `physical_1581_mfm_encoder.vhd`, `physical_1581_writer.vhd` | MFM encoder; serializer, precompensation, pulses, write gate |
| `physical_1581_diag.vhd` | the diagnostic device ([its own page](1581-diagnostics.md)) |
| `CORE/C64_MiSTerMEGA65/rtl/iec_drive/fdc1772.v` | the WD1772 model; everything behind `phys_mode`: requests, quarantine and presentation, step rate, minimum BUSY, status bits, the write front end |
| `c1581_drv.sv` | one 1581: CIA bits from the controller in physical mode (`pa_in`), LEDs |
| `c1581_multi.sv` | the engines of all drives; connects the one `phys_*` bundle to the drive in "Internal 1581" mode |
| `iec_drive.sv` | `physical_mode`: 1581 engine on, 1541 engine off, image requests masked |
| `CORE/vhdl/main.vhd` | `i_physical_1581_controller`, the two FIFOs, `i_physical_1581_diag`, `phys_1581_en`, `phys_switch_seq_proc`, the FIFO reset, `p1581_dbg_sync_proc` |
| `CORE/vhdl/mega65.vhd` | the drive modes from the menu (`C_MENU_DRV8_1581`, `C_MENU_DRV9_1581`), the QNICE decode of the diagnostic device, the `f_*` pins |
| `CORE/m2m-rom/m2m-rom.asm` | the live status line and the busy check of the Shell (`P1581_CLASSIFY`, `_OSM_PRE_MODE`) |
| `M2M/vhdl/top_mega65-r*.vhd` | the floppy pins, drive B tied off |

## Known limits

* **Double density only.** The density line is fixed. HD disks (two holes) do
  not work.
* **512-byte sectors only.** A sector size other than N = 2 is
  `RES_UNSUPPORTED_SIZE`. The burst format command of the DOS can write disks
  with 256 or 1024 byte sectors, but they cannot be read back here.
* **No Read Track**, in physical mode and with disk images alike: the command
  finishes at once without data. With disk images, Write Track does nothing
  either.
* **No speed check.** Neither READY nor the decoder judges the rotation speed.
  A drive at the wrong speed shows up as CRC errors, and writes always use
  250 kbit/s.
* **READY and steps.** Steps that never stop (drive music, some copy
  protections) keep READY where it is; a disk pulled out during a seek is
  noticed 500 ms after the head has settled. A mechanism that hides its index
  pulses for more than about 318 ms after a step would lose READY.
* **Decoder.** A weak second or third sync byte is not tolerated, only a weak
  first one.
* **Some aborted writes look like success to the DOS.** An abort because the
  motor stopped, READY was lost or the side changed ends with
  `RES_CANCELLED` (an underrun of the writer with `RES_INTERNAL_FAULT`), and
  neither has a status bit for the DOS. The DOS cannot cause these while the
  command runs, and its verify catches the torn sector, if verify is on.
* **Verify of the DOS is off on some disks.** On disks formatted by the
  MEGA65 core, byte 6 of the BAM switches the verify of the DOS off, so a bad
  write goes unnoticed. `U0>V1` switches it on.
* **Status bit 1 during Type I commands** shows the index pulse inverted
  compared with a real WD1772 (0 during the pulse). The 1581 ROM never looks
  at it; custom drive code might.
* **A step right after a Force Interrupt** that hit a running step can be
  lost: the controller accepts a new step only when its step engine is idle,
  and the track register of the WD1772 model then runs one cylinder ahead of
  the head. The 1581 ROM never does this.
* **No C128 burst mode**: the fast serial line is not connected.
* The **controller inside some mechanisms** occasionally starts up in a bad
  state: it knocks and reads nothing. Only switching the MEGA65 off and on
  helps; it is not the core.

## Glossary

| Term | Meaning |
|---|---|
| A1 candidate | four gaps long, medium, long, medium: the tail of a possible sync mark |
| A1 sync mark | the byte `A1` written with one clock transition missing, raw word `0x4489`; three of them (the A1 train) start every field |
| address mark | the byte after the sync train: `FE` ID field, `FB` data field, `F8` deleted data |
| armed | the state of the decoder after an ID with a good CRC: the next data mark is accepted |
| BAM | block availability map, the list of free blocks of a disk |
| byte time | 32 µs, the time of one byte on the disk |
| C, H, R, N | cylinder, head, sector number, size code of an ID field |
| cell, half-cell | a bit cell is 4 µs; a half-cell, 2 µs, is the grid on which all transitions lie |
| class | short, medium or long gap (2, 3 or 4 half-cells), or invalid |
| CRC | CRC-16/CCITT over the sync train, the mark and the field |
| cylinder | the two tracks under the two heads at one position of the arm |
| D81 | a disk image of a 1581, 819,200 bytes |
| DAM | data address mark |
| disk change latch | `change_latched`: set when a disk leaves the slot, cleared by a step with a disk; PA7 of the 1581 |
| DOS | the firmware of the drive, ROM 318045-02 |
| DRQ | data request of the WD1772: the data register needs service |
| estimate | the decoder's measure of the current half-cell length, `est` |
| F011 | the floppy controller of the MEGA65 (and the Commodore 65) |
| flux transition | a change of the magnetization; the only thing a head can read |
| gap | the time between two flux transitions; also, as "gap bytes", the filler `4E` between fields |
| Greaseweazle | a USB device that captures the raw flux of a disk into a `.scp` file |
| index pulse | one pulse per revolution from the spindle |
| internal 1581 | the floppy drive of the MEGA65 used as a 1581 |
| job | an elementary request inside the DOS, such as "read logical track 40, sector 3" |
| LOST DATA | WD1772 status bit 2: a byte was not fetched or delivered in time |
| MFM | modified frequency modulation, the encoding of double density disks |
| peak shift | neighboring transitions push each other apart; short gaps read longer, long gaps shorter |
| precompensation | writing a transition a little early or late so that peak shift moves it back |
| quarantine | the read FIFO: a sector waits there until its CRC is known to be good |
| read-ahead buffer | a second sector buffer that captures the sector under the head while the previous one is presented |
| READY | `media_ready`, PA1 of the 1581: the disk turns |
| recalibration | Restore to track 0, then a Seek back to the directory |
| RNF | record not found, WD1772 status bit 4 |
| runt | an electrical double pulse on RDATA, shorter than 320 ns |
| sequence tag | two bits that pair a done with its request |
| settled time | time in which the step engine is idle and the head has settled |
| splice | the place where a write began or ended; old and new flux meet there |
| step rate | the time between steps of a Type I command, 6 ms for the 1581 DOS |
| TIB | track info block, an extra field that the F011 writes at the start of a track |
| toggle | a level that changes once per event, used to cross clock domains |
| Type I to IV | the command groups of the WD1772: head movement, sector transfer, track commands, Force Interrupt |
| WD1772 | the floppy controller of the 1581; `fdc1772.v` models it |
| write gate | WGATE: the head writes while it is active |
| zero run | the twelve `00` bytes before a sync train; a data mark needs it |

## Reference tables

### CIA bits of the 1581 in physical mode

| Bit | Name | Comes from or goes to |
|---|---|---|
| PA0 | side select (out) | `f_side1_o` (pin equals PA0; low = side 0, H = 0) |
| PA1 | `/READY` (in) | `media_ready` of the controller |
| PA2 | `/MOTOR` (out) | motor request to the controller, `f_motora_o` |
| PA3, PA4 | device number (in) | drive 8 or 9 |
| PA5 | power LED (out) | blinks while an error is pending; `c1581_error_led.vhd` |
| PA6 | activity LED (out) | drive LED, together with the BUSY of the WD1772 |
| PA7 | `/DSKCHG` (in) | `change_latched` of the controller |
| PB6 | `/WPROT` (in) | write protect line |

### WD1772 status in physical mode

| Bit | Type I (Restore, Seek, Step) | Read Sector, Read Address | Write Sector, Write Track |
|---|---|---|---|
| 7 | motor on | motor on | motor on |
| 6 | write protect line | 0 | write protected |
| 5 | spin-up done | deleted data mark (Read Sector) | 0 |
| 4 | seek error | RNF (never together with bit 3) | RNF |
| 3 | CRC error (verify) | CRC error | CRC error |
| 2 | track 0 | LOST DATA | LOST DATA |
| 1 | index (inverted, see [Known limits](#known-limits)) | DRQ | DRQ |
| 0 | BUSY | BUSY | BUSY |

### Result codes of the controller

| Code | Name | Flag | When |
|---|---|---|---|
| `00` | `RES_OK` | | done |
| `01` | `RES_NOT_READY` | rnf | no READY within 1.1 s |
| `02` | `RES_NO_INDEX` | rnf | Write Track: the index pulse did not come |
| `04` | `RES_RECORD_NOT_FOUND` | rnf | no matching ID within 5 index edges or 1.3 s |
| `05` | `RES_ID_CRC_ERROR` | crc | Read Address of an ID with a bad CRC, or only damaged matching IDs found |
| `06` | `RES_MISSING_DAM` | rnf | the matching ID never had a data mark in time |
| `07` | `RES_DATA_CRC_ERROR` | crc | bad data CRC, a stream that stopped, a full read FIFO |
| `08` | `RES_UNSUPPORTED_SIZE` | rnf | N is not 2 |
| `09` | `RES_WRITE_PROTECTED` | write protect | the tab, or a write session that the writer refused |
| `0A` | `RES_DISK_CHANGED` | rnf | the disk change line during the operation |
| `0B` | `RES_LOST_DATA` | lost data | the first byte of a write was not there in time |
| `0D` | `RES_CANCELLED` | | Force Interrupt; motor, READY or side lost during a write |
| `0F` | `RES_INTERNAL_FAULT` | | underrun of the writer, or a write that ended before the writer took its session; neither happens in normal operation |

`RES_TRACK0_FAILED` (`03`) and `RES_INVALID_REQUEST` (`0E`) exist in the
package and are never produced.

### Timing constants

| Constant | Value | What |
|---|---|---|
| `C_FDC_HZ` | 50 MHz | clock of the controller; 20 ns per cycle |
| `C_HALF_CELL_CYC` | 100 cycles, 2 µs | half-cell |
| `C_BYTE_CYC` | 1600 cycles, 32 µs | byte time |
| `C_GAP_GLITCH` | 16 cycles, 320 ns | runt limit |
| `C_QUANT_EST_MIN`, `C_QUANT_EST_MAX` | 90, 110 cycles | limits of the estimate |
| `C_QUANT_STEP_Q` | 2/16 cycle | step of the estimate |
| `C_QUANT_A1_CELLS`, `C_QUANT_A1_SPACING` | 14 half-cells, 5 gaps | span and spacing of sync candidates |
| `C_QUANT_SYNC_RUN`, `C_QUANT_SYNC_LAT` | 16 short gaps, 6 gaps | zero run before a data mark |
| `G_INDEX_MIN_LOW_CYC` | 10,000 cycles, 200 µs | index filter |
| `G_DIR_SETUP_CYC`, `G_STEP_LOW_CYC` | 24 µs, 4 µs | step pulse |
| `G_STEP_REC_CYC`, `G_STEP_REV_CYC` | 3 ms, 4 ms | step recovery |
| `G_SETTLE_CYC` | 18 ms | head settle |
| `G_SIDE_SETTLE_CYC` | 100 µs | side settle |
| `G_PERIOD_MAX_CYC` | 250 ms | READY falls after twice this much settled time without an index edge |
| `G_READY_WD_CYC` | 1.10 s | wait for READY |
| `G_SEARCH_EDGES`, `G_SEARCH_WD_CYC` | 5 edges, 1.3 s | search budget |
| `G_DAM_TIMEOUT_CYC` | 43 byte times | ID to data mark |
| `G_DATA_WD_CYC` (`physical_1581_rdahead`) | 24 ms | a held sector is released |
| `C_RA_ADOPT_WD_CYC`, `C_RA_COPY_DIV` | 40 ms, 16 clocks | read-ahead hand-over and copy pace |
| `C_WR_PULSE_CYC`, `C_WR_LAUNCH_CYC` | 500 ns, 1 µs | write pulse and its place in the cell |
| `C_WR_PRECOMP_CYC` | 140 ns | precompensation |
| `C_WR_WPROT_QUAL_CYC`, `C_WR_SEL_SETTLE_CYC` | 10 ms, 50 µs | tab qualifier |
| `C_WR_GAP_BYTES`, `C_WR_GAP_CAL_CYC` | 22 byte times, 488 cycles | ID CRC to write gate |
| `C_WR_TRK_START_WD_CYC`, `C_WR_TRK_END_WD_CYC` | 300 ms, 260 ms | Write Track watchdogs |
| `C_WR_GUARD_CYC` | 700 µs | no step after the write gate closed |
| `PHYS_PACE_TICKS` (`fdc1772.v`) | 252 ticks of 8 MHz, 31.5 µs | presentation of one byte |
| `PHYS_T1_MIN_TICKS` (`fdc1772.v`) | 12,000 ticks, 1.5 ms | minimum BUSY |

### Places in the 1581 ROM

| Address | What |
|---|---|
| `$C36A` | probe of the CIA clock; if it fails, the DOS steps at 12 ms |
| `$C600` | write-back of the track cache: Read Address, ten Write Sectors, verify |
| `$C667` | transfer loop for writing |
| `$C969` | transfer loop for reading, at most 34 cycles per byte |
| `$CBD5` | wait after a Type I command (18 ms) |
| `$CBF4` | writes a command and waits until BUSY rises |
| `$CD08` | READY exam before a Read Address |
| `$CD3F` | status epilogue, table at `$CD5A` (CRC and RNF together = success) |
| `$CD49` | the LOST DATA branch that skips a `PLP` |
| `$CD7B` | readiness stage: PA7, step pair, PA7 again, then the exam at `$CDBC` |
| `$CE11` | error blink of the power LED, every 100 ms |
| `$CFE3` | P bit: precompensation on cylinders 1 to 43 |
| `$DA63` | CRC check of a Read Address reply in software |
