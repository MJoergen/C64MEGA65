# The diagnostic device of the internal 1581

There is no oscilloscope and no logic analyzer on the floppy bus of the
MEGA65. When the internal 1581 misbehaves on somebody's desk, the only view
into the hardware is a bank of registers inside the FPGA that counts what the
drive does: index pulses, steps, sync marks, sectors, CRCs, writes, and the
last 32 operations. This page tells how to read that bank (the first section
is written for users who report a problem) and how to understand the numbers.

How the drive itself works is explained in [The 1581 Book](the-1581-book.md).
The words of this page (READY, sync mark, read-ahead buffer, ...) are
explained there.

## Contents

* [Making a dump](#making-a-dump)
* [Decoding a dump](#decoding-a-dump)
* [Reading the numbers](#reading-the-numbers)
* [An example](#an-example)
* [Register map](#register-map)
* [The trace ring](#the-trace-ring)
* [The two switches](#the-two-switches)
* [Where to find it in the code](#where-to-find-it-in-the-code)

## Making a dump

You need a [JTAG adapter](https://files.mega65.org?ar=3c388c8c-bc3f-461b-84bb-e12dfd479ae2)
and a serial terminal program on your computer.

1. Connect the JTAG adapter to the MEGA65 and open the serial port with 115200
   baud, 8 data bits, no parity, 1 stop bit, no flow control. Set the terminal
   emulation to "None" and, if your program has it, the send mode to
   "Interactive" (not "line buffered"). While the core runs, the terminal shows
   a log.
2. Reproduce the problem. Do **not** switch the MEGA65 off and do not hold the
   reset button for a long time afterwards: both clear the counters. A short
   press of the reset button is fine.
3. On the MEGA65, hold <kbd>Run/Stop</kbd> and <kbd>Cursor Up</kbd>, and while
   you hold them press <kbd>Help</kbd>. The terminal says "Entering
   MiSTer2MEGA65 debug mode". You now talk to the QNICE monitor.
4. Type the commands below. A command is two letters, a value is always four
   hex digits, and you never press Enter. The monitor does not echo the second
   letter of a command, so the screen looks a bit different from what you
   typed.

   ```
   MC FFF4 0108       select the device (Memory Change of address FFF4)
   ME 7000            must print 1581, else repeat the line above
   MD 7000 703F       dump, part 1
   MD 7040 707F       dump, part 2
   MD 7080 70A5       dump, part 3
   ```

   Type the selection again every time you enter the monitor. The Shell uses
   the same register for its own devices, and without the selection you dump
   some other device.
5. Copy everything from `7000:` to the last line of the third dump into your
   report on GitHub. Put it into a code block that starts with three
   backticks on a line of their own, and write a line `Dump` plus a short name
   above it (for example `Dump after-format`). Then the decoder of the next
   section finds it.
6. Also write down: the error message of the drive (`PRINT` the error channel,
   or the message that your program showed), whether you use JiffyDOS, the
   board revision of your MEGA65, whether the disk was in the drive when you
   switched the MEGA65 on, and what you did right before the problem.
7. To leave the monitor, type `C` `R` and the address that the monitor printed
   in its welcome message ("to return to where you left off").

While the monitor runs, the Shell is stopped: the menu does not open and disk
images are not served. The C64 and the internal 1581 keep running, so you can
dump again and watch the numbers change.

What clears the device: switching the MEGA65 off, loading a new core, and
holding the reset button for 1.5 s or longer. A short press of the reset
button resets the C64 and its drives, but not the device: all counters, the
trace ring and the two switches keep their values. Nothing else clears it,
there is no clear-on-read. The restarted DOS recalibrates its head after a
short reset, so you see its steps in the next dump.

## Decoding a dump

[diag_dump_decode.py](../../CORE/vhdl/test/tb_physical_1581_diag/diag_dump_decode.py)
reads the dumps from the comments of a GitHub issue and prints every word with
its name and meaning, the trace ring in order, and a few cross-checks:

```bash
gh api repos/MJoergen/C64MEGA65/issues/257/comments --paginate > comments.json
python3 -I CORE/vhdl/test/tb_physical_1581_diag/diag_dump_decode.py comments.json
python3 -I CORE/vhdl/test/tb_physical_1581_diag/diag_dump_decode.py comments.json 17 18
python3 -I CORE/vhdl/test/tb_physical_1581_diag/diag_dump_decode.py comments.json --only FMT
```

The numbers select comments (counted from 1), `--only` selects dumps by their
label. A dump is found only in a code block without a language name whose
first line starts with `7000:`, and its label is the nearest line before it
that contains `Dump` and a word. Lines in the block that are not dump lines
(the prompt of the monitor, empty lines) are skipped with a note.

To decode a raw terminal log, wrap it into the same JSON form first:

```
python3 -I - log.txt wrapped.json <<'EOF'
import json, sys
fence = chr(96) * 3
t = open(sys.argv[1]).read()
body = 'Dump X\n' + fence + '\n' + t[t.index('7000:'):] + fence + '\n'
json.dump([{'body': body}], open(sys.argv[2], 'w'))
EOF
```

The decoder flags a spin-up time of 800 ms or more and an index gap that is
not close to a whole number of revolutions, and it reads the index gap together
with `CNT_RDY_STALE` and `CNT_CHANGE`. The number "read ops in all" in its
read-ahead line is `CNT_READOP`, which also counts Read Address and Verify.

[idx_gap_model.py](../../CORE/vhdl/test/tb_physical_1581_diag/idx_gap_model.py)
in the same folder computes what `IDX_GAP_MAX_MS` reads on a mechanism that
withholds its index pulses while the head steps.

## Reading the numbers

Start with these five questions. The words are explained in the
[register map](#register-map); 32-bit values are two words, low word first.

**Is the disk turning?** `IDX_PERIOD` should be about 199 to 200 ms
(`0x0098` in the high word; `0x00989680` cycles are exactly 200 ms), and
`CNT_IDX_RAW` and `CNT_IDX_QUAL` grow by about five per second while the
motor runs. A period around 600 ms with a normal pulse width (`IDX_WIDTH` 2
to 3 ms) and a rhythmic clicking means that the spindle does not turn at
speed, usually because the disk is not seated properly: insert it again.

**Did READY come in time?** The 1581 DOS examines READY once, 0.80 s after it
switched the motor on (0.83 s after a disk change), and gives up with
`74, DRIVE NOT READY` if it is not there. `SPINUP_MAX_MS` is the longest time
from motor on to the first index pulse that the device has seen; real
mechanisms show 530 to 690 ms. 800 or more explains a `74` right after the
motor starts. `CNT_RDY_STALE` must be 0 while a disk is in the drive: each
count is a fall of READY because no index pulse came for 500 ms of settled
time (a disk was pulled out with the motor on, or the disk stopped).
`IDX_GAP_MAX_MS` is about 200 on a mechanism that delivers every index pulse.
Values of 2 to 5 revolutions (about 400 to 1000) with `CNT_RDY_STALE` and
`CNT_CHANGE` both at 0 mean that the mechanism withholds its index pulses while
the head steps. That is harmless, because READY counts only the time in which
the head rests. A gap that is not a whole number of revolutions belongs to a
disk change.

**Are the sectors readable?** `EST` is the decoder's idea of the length of a
half-cell: about 98.5 to 100 (`0x0628` to `0x0640`) is normal, a value stuck at 90
or 110 (`0x05A0`, `0x06E0`) means that the speed of the disk is far off.
`CNT_RNF` together with `RNF_CTX` names the sector that was not found: one
sector over and over is a bad spot on the disk, changing sectors point to the
disk or to the speed. `CNT_CRCERR` with a non-zero `DATA_CALC_CRC` is a data
field that was found but damaged. `CNT_A1_CAND` minus three times
`CNT_A1_TRAIN` is the number of sync bytes that the decoder did not see, but
only as long as neither counter has saturated at `0xFFFF`.
`CNT_TOL_HIT` counts the marks that the decoder accepted after a weak first
sync byte: 0 or a few. A count that grows on one track means a weak recording
there.

**Does the delivery work?** `CNT_LOST`, `CNT_BUSYCMD` and `CNT_RUNT` are 0 in
every healthy dump; any count is a finding. `CNT_DRAIN` grows with failed or
cancelled reads and with a reset in the middle of a read. `CNT_STALEDONE` may
grow by one with each Force Interrupt that hits a running operation (then
`CNT_CANCEL` grows too). `LAST_PRESENT` is 512 (`0x0200`) after a clean Read
Sector and 6 after a Read Address.

**Is reading fast?** When the DOS reads a track side, it sends one Read
Address and ten Read Sectors, and nine of the ten should come from the
read-ahead buffer. So `CNT_RD_AHEAD` is a good part of `CNT_READOP`, about 0.6
to 0.8 of it in normal use. A low ratio, or a growing `CNT_RD_AHEAD_DROP`
(normally 0), means slow reading.

**Did a write reach the disk?** After a `SAVE`, `CNT_WR_SECT` grows in steps
of ten (the DOS rewrites a whole track side), and `CNT_WR_GATE` and
`CNT_WR_FIN` both equal `CNT_WR_SECT` plus `CNT_WR_TRACK`. `WR_LAST` reads
`01xx` or `81xx` (done, without or with precompensation), `WR_GATE_CYC` is
`0x000CF6C0` = 849,600 cycles for a sector, and `CNT_WR_LOST`, `CNT_WR_ABORT`,
`CNT_WR_UNDERRUN` and `WR_PUSHFULL` are 0. `CNT_WR_FIFO_OVF` is 0 after sector
writes and a small number after a format: the DOS goes on feeding gap bytes
after the track has been cut at the index, and those bytes are dropped on
purpose. A `SAVE` onto a protected disk usually leaves `CNT_WR_WP` at 0,
because the DOS reads the tab when it logs the disk in and refuses the job
with `26, WRITE PROTECT ON` before any command reaches the controller.

Typical patterns:

| Symptom | Look at | Typical cause |
|---|---|---|
| `74` right after the motor started | `SPINUP_MAX_MS` | the first index pulse came after the exam of the DOS |
| `74` in the middle of work | `CNT_RDY_STALE`, `IDX_GAP_MAX_MS`, `CNT_CHANGE` | index pulses stopped: disk out, disk stopped, or a mechanism that hides pulses for longer than READY allows |
| `74` and `IDX_PERIOD` around 600 ms | `IDX_WIDTH` | the disk slips on the spindle |
| `20, READ ERROR` (header not found) | `CNT_RNF`, `RNF_CTX`, `CNT_A1_CAND`, `CNT_TOL_HIT` | the sector header is unreadable; a lost sync byte |
| `23, READ ERROR` (data CRC) | `CNT_CRCERR`, `DATA_CALC_CRC`, `EST` | damaged data field, or a speed far off |
| `25, WRITE ERROR` | `CNT_WR_LOST`, `WR_LAST`, `WR_REASON_ACC` | the DOS read back what it wrote and it differed: usually a worn disk |
| the drive reads one sector per revolution | `CNT_RD_AHEAD`, `CNT_RD_AHEAD_DROP` | the read-ahead buffer is not used |
| the head ends two cylinders short after a long seek | trace ring: STEP entries, then Read Address REQUEST and RESULT | the mechanism loses steps |

## An example

This dump was taken right after switching the MEGA65 on with a disk in the
internal drive, without touching anything:

```
7000: 1581 0AFE 003F 0071 0066 0127 0000 2702
7008: 0002 06AA 0000 0000 0003 0F1D 0098 FA9E
7010: 0001 00C8 007F FFFF 0036 0000 0036 0000
7018: 0054 0000 000F 0000 0000 0000 0000 0000
7020: 0000 0000 0000 0000 0222 0000 00E2 0000
7028: 0000 0072 0000 0200 0000 0000 0000 0000
7030: 0000 0000 0000 0000 0000 0000 063A 0000
7038: 0CD2 0000 0446 0222 0224 0002 000A 0000
7040: 2127 0400 3027 0400 2127 0500 3027 0500
7048: 2127 0600 3027 0600 2127 0700 3027 0700
7050: 2127 0800 3027 0800 2127 0900 3027 0900
7058: 2127 0A00 3027 0A00 2127 0100 3027 0100
7060: 2127 0200 3027 0200 1020 0000 1021 0000
7068: 1022 0000 1023 0000 1024 0000 1025 0000
7070: 1026 0000 1027 0000 2327 0000 3027 0100
7078: 2327 2700 3027 0200 2127 0300 3027 0300
7080: 1880 0000 0000 0000 0000 0000 0000 0000
7088: 0000 0000 0000 0000 0000 0000 0000 0000
7090: 0000 0000 0000 0000 0000 0000 00FF 00FF
7098: 0000 0000 0000 0000 0000 0000 0009 0000
70A0: 026E 026E 031D 0000 0000 0000
```

What it tells:

* `7001` = `0AFE`: map version 10.
* `7004` = `CTRL_STATE` `0066`: the motor is off again, so READY is 0. That is
  normal after the DOS has finished its start-up job.
* `7005` = `HEAD` `0127`: cylinder 39 (logical track 40, the directory), the
  estimate is valid.
* `700D/700E` = `IDX_PERIOD` `0x00980F1D` = 9,965,341 cycles = 199.3 ms,
  301 rpm.
* `7018` = `CNT_STEP` `0x54` = 84 steps since power-on: the DOS recalibrates
  its head when it starts.
* `7029` = `TRC_CNT` `0x72` = 114 events, so the ring has wrapped. The oldest
  entry is in slot 114 mod 32 = 18, at `7064`: the last eight STEP entries of
  the seek inward (`1020` to `1027`, cylinders 32 to 39). Then two Read
  Addresses (`2327`, `3027`), then ten Read Sectors in rotational order:
  sectors 3 to 10, then 1 and 2 (`21xx` requests, `30xx` results with H = 0).
* `709E` = `CNT_RD_AHEAD` 9: nine of these ten sectors came from the read-ahead
  buffer.
* `7036` = `EST` `0x063A` = 99.6.
* `7038` = `0x0CD2` = 3282 candidates and `703A` = `0x0446` = 1094 trains:
  3282 is three times 1094, no sync byte was lost.
* `70A0/70A1`: spin-up 622 ms, well before the exam at 800 ms.
* `70A2` = `IDX_GAP_MAX_MS` `0x031D` = 797 ms, four revolutions, with
  `CNT_RDY_STALE` and `CNT_CHANGE` at 0: this mechanism withholds its index
  pulses while the head steps.
* `7096/7097` = `FF`: no write since power-on.

## Register map

The device is QNICE device `0x0108` (`C_DEV_C64_PHYS1581`). Its words appear
at `0x7000` plus the offset in the tables. Only the low 8 bits of the address
are decoded: the map repeats every 256 words, and offsets `0xA6` to `0xFF`
read 0. The device runs on the 50 MHz clock of the controller, so every time
value in cycles is 20 ns per count. "sat" means that a counter stops at its
maximum, "wraps" that it starts again at 0.

### Identity and live state

| Offset | Name | Meaning |
|---|---|---|
| `00` | `SIGNATURE` | always `1581` |
| `01` | `VERSION` | high byte: map version (`0A`), low byte: capabilities (`FE`). Words added after map 7 have no capability bit; the map version says that they exist |
| `02` | `LIVE_IN` | bits 0 to 4: the pins RDATA, INDEX, TRACK0, WPROT, DSKCHG as they are (0 = active). Bit 5: RDATA after the synchronizer. Bit 6: filtered index (1 = in a pulse). Bit 7: track 0. Bit 8: write protected. Bit 9: disk change line (1 = active, momentary) |
| `03` | `LIVE_OUT` | bit 0 MOTOR (0 = on), 1 SELECT (0 = selected; low whenever the drive is in "Internal 1581" mode), 2 SIDE1 (0 = the surface with H = 0, side 0 of the DOS), 3 DIR (1 = outward), 4 STEP (0 during the 4 µs pulse), 5 DENSITY (always 1), 6 enable |
| `04` | `CTRL_STATE` | bit 0 READY, 1 head settled, 2 decoder locked, 3 motor requested, 4 disk change latch, 5 head estimate valid, 6 enable, 7 filtered index, 8 track 0, 9 write protected. Bits 11:10 step phase: 0 idle, 1 direction setup, 2 pulse, 3 recovery. Bits 15:12 read phase: 0 idle, 1 wait for READY, 2 ID search, 3 wait for the data mark, 4 stream, 5 Read Address, 6 `RD_ADOPT`, 7 `RD_COPY`. During a write bits 15:12 hold a write code instead: bit 15 set, bit 14 = Write Track, bits 13:12 wait, position, stream, end |
| `05` | `HEAD` | bits 7:0 the cylinder the controller believes the head is on (cylinder = logical track - 1), bit 8 the estimate is valid (anchored at track 0), bit 9 last direction (1 = outward), bit 10 track 0. For the trace only: nothing depends on it |

The Shell uses `CTRL_STATE` masked with `0xFC08` (write, read, step, motor)
for the live status line of the menu and for refusing a mode change while the
drive works ([Disk drives](drives.md), section "Switching a drive to the
internal 1581").

### Last read operation and CRCs

| Offset | Name | Meaning |
|---|---|---|
| `06` | `LAST_RESULT` | bit 7 deleted data mark, bit 6 rnf, bit 5 crc, bits 4:0 result code (see [the trace ring](#the-trace-ring)). Read operations only |
| `07`, `08` | `CHRN_CR`, `CHRN_HN` | C:R and H:N of the ID that the last read operation found. An operation that ends without a matching ID leaves the old values |
| `09`, `0A` | `ID_STORED_CRC`, `ID_CALC_CRC` | of the last ID field the decoder saw, with or without an operation; the residue is 0 for a good CRC |
| `0B` | `DATA_CALC_CRC` | residue of the last data field, 0 = good |
| `0C` | `CRC_FLAGS` | bit 0 last ID CRC good, bit 1 last data CRC good |

### Timing

| Offset | Name | Meaning |
|---|---|---|
| `0D`, `0E` | `IDX_PERIOD` | cycles between the last two index edges (also with the motor off), sat |
| `0F`, `10` | `IDX_WIDTH` | low time of the last index pulse in cycles; real mechanisms show 2.2 to 2.8 ms |
| `11` | `GAP_LAST` | the last flux gap in cycles (nominal 200, 300, 400) |
| `12` | `GAP_MIN` | shortest gap since reset (starts at `FFFF`); about 115 to 130 on real disks |
| `13` | `GAP_MAX` | longest gap since reset. Any flux pause of 1.3 ms or more saturates it, so it is `FFFF` in practically every dump |

### Counters

32 bits, two words, low word first, sat:

| Offset | Name | Counts |
|---|---|---|
| `14` | `CNT_IDX_RAW` | filtered index edges, motor on or off |
| `16` | `CNT_IDX_QUAL` | index edges while the motor is on |
| `18` | `CNT_STEP` | completed steps (acknowledged after their recovery time) |
| `1A` | `CNT_READOP` | finished read operations: Read Sector, Read Address, Verify, also failed and cancelled ones |
| `1C` | `CNT_RNF` | read operations with the rnf flag: not found, missing data mark, not ready, disk changed, unsupported size |
| `1E` | `CNT_CRCERR` | read operations with the crc flag: data CRC, or an ID CRC error (a Read Address, or a search that saw a matching but damaged ID and then gave up). Never together with rnf |
| `20` | `CNT_CANCEL` | read operations ended by a Force Interrupt |
| `22` | `CNT_CHANGE` | rising edges of the disk change latch: an eject, or the drive leaving "Internal 1581" mode. The latch that a reset sets does not count |
| `24` | `CNT_IDDEC` | decoded ID fields, good or bad CRC (an ID recovered by the tolerance for a weak sync byte is counted only with a good CRC) |
| `26` | `CNT_GAPERR` | flux gaps that fit no class. Hundreds to tens of thousands are normal: motor start, splices, gaps between fields |

### Image drives, trace count, delivery

| Offset | Name | Meaning |
|---|---|---|
| `28` | `IMG_DRIVE` | bit 0: drive 8 as an image drive is busy or holds unsaved data; bit 1: the same for drive 9 |
| `29` | `TRC_CNT` | events written into the trace ring since reset, 16 bits, wraps |
| `2A` | `FIFO_LEVEL` | bytes in the read FIFO right now, 0 to 512 |
| `2B` | `LAST_PRESENT` | bytes that the WD1772 model handed to the DOS in its last finished operation |
| `2C` | `CNT_LOST` | LOST DATA in the WD1772 model: the DOS fetched a byte too late. 32 bits, sat |
| `2E` | `CNT_DRAIN` | times the WD1772 model threw away bytes of the read FIFO that no operation presents (after an error result, a cancel or a reset). 32 bits, sat |
| `30` | `CNT_STALEDONE` | results with an old sequence tag, ignored. 32 bits, sat |
| `32` | `CNT_BUSYCMD` | command writes while the WD1772 model was busy. 32 bits, sat |
| `34` | `CNT_RUNT` | flux gaps shorter than 320 ns, merged into the next one. 32 bits, sat |

### Decoder

| Offset | Name | Meaning |
|---|---|---|
| `36` | `EST` | the decoder's half-cell estimate in 1/16 cycles: `0x640` = 100.0, limits 90 and 110 |
| `37` | `RNF_CTX` | requested track:sector of the last read operation with the rnf flag |
| `38` | `CNT_A1_CAND` | A1 candidates (the pattern long, medium, long, medium). 16 bits, sat |
| `39` | `CNT_A1_REJECT` | candidates rejected by the span check. 16 bits, sat |
| `3A` | `CNT_A1_TRAIN` | complete sync trains of three (a mark after a train of two shows only in `CNT_TOL_HIT`). 16 bits, sat |
| `3B` | `CNT_MARK_FE` | ID marks after a train. 16 bits, sat |
| `3C` | `CNT_MARK_DAM` | data marks after a full sync train, accepted or not (the ignored ones are also in `CNT_DAM_UNARMED`). 16 bits, sat |
| `3D` | `CNT_DAM_UNARMED` | data marks ignored, because no good ID came right before, the zero run was missing, or a field was still open. 16 bits, sat |
| `3E` | `CNT_MATCH_ID` | ID matches of a Read Sector or a Write Sector, and Read Sectors served from the read-ahead buffer. 16 bits, sat |
| `3F` | `CNT_DAM_MISS` | a matched ID that was not followed by a data mark in time. 16 bits, sat |
| `40` to `7F` | trace ring | see [The trace ring](#the-trace-ring) |

### Writing

| Offset | Name | Meaning |
|---|---|---|
| `80` | `WR_STATE` | bits 3:0 write phase (0 idle, 1 wait, 2 search, 3 gap, 4 stream, 5 tail, 6 abort, 7 track arm, 8 track stream), bits 6:4 writer state (0 idle, 1 armed or draining, 2 streaming, 3 discarding, 4 aborted), bit 7 tab qualified as writable, 8 session, 9 feed, 10 precompensation, 11 WGATE pin, 12 WDATA pin, 13 H of the last Write Sector, 14 abort |
| `81` | `WR_LAST` | high byte: bit 8 done, 9 lost data, 10 aborted, 11 refused (write protect), 12 first byte missing, 13 Write Track, 14 deleted data mark, 15 precompensation. Low byte: abort reason, `02` enable, motor or READY lost, `04` tab, `08` disk change, `20` side changed, `40` underrun, `80` aborted by the controller. 0 before the first write |
| `82` | `WR_LAST_CHR` | R:C requested by the last Write Sector |
| `83`, `84` | `WR_GATE_CYC` | how long WGATE was open in the last operation: 849,600 cycles for a sector, about one revolution for a track |
| `85` | `WR_BYTES_LAST` | bytes or tokens taken by the current or last operation |
| `86` | `CNT_WR_SECT` | Write Sector operations. 32 bits, sat (as all up to `90`) |
| `88` | `CNT_WR_TRACK` | Write Track operations |
| `8A` | `CNT_WR_GATE` | operations in which WGATE opened |
| `8C` | `CNT_WR_LOST` | operations with lost data |
| `8E` | `CNT_WR_WP` | write protect refusals, in the WD1772 model or in the controller |
| `90` | `CNT_WR_ABORT` | aborted operations |
| `92` | `WR_REASON_ACC` | all abort reasons of the writer since reset, ORed |
| `93` | `CNT_WR_FIFO_OVF` | data register writes that the WD1772 model dropped. 16 bits, sat |
| `94` | `CNT_WR_UNDERRUN` | the writer ran out of words. 16 bits, wraps |
| `95` | `WR_PRECOMP_CNT` | precompensated pulses in the last operation (depends on the data) |
| `96` | `WR_FIRST_MARGIN` | smallest margin of the first byte in byte times since reset, `FF` = none yet |
| `97` | `WR_DRQ_MARGIN` | smallest write FIFO level at a pop in the last operation, `FF` = none, 0 = a byte was late |
| `98`, `99` | `WR_TRK_CYC` | index to index of the last Write Track |
| `9A` | `WR_CTRL` | **writable**, see [The two switches](#the-two-switches) |
| `9B` | `CNT_WR_FIN` | write operations finished in the WD1772 model. 16 bits, sat |
| `9C` | `WR_PUSHFULL` | words refused by a full writer FIFO. 16 bits, wraps |
| `9D` | `WR_DISCARD` | writer sessions discarded before the gate opened. 16 bits, wraps |

### Read-ahead, spin-up, index gap

| Offset | Name | Meaning |
|---|---|---|
| `9E` | `CNT_RD_AHEAD` | Read Sectors served from the read-ahead buffer. 16 bits, sat |
| `9F` | `CNT_RD_AHEAD_DROP` | requests accepted for the buffer that then went the live way after all. 16 bits, sat |
| `A0` | `SPINUP_LAST_MS` | ms from the last motor start to the first index edge, `FFFF` = none yet, sat at `FFFE` |
| `A1` | `SPINUP_MAX_MS` | the largest `SPINUP_LAST_MS` since reset |
| `A2` | `IDX_GAP_MAX_MS` | longest time in ms between two index edges with the motor on all the time, 0 = none yet |
| `A3` | `CNT_RDY_STALE` | READY fell while the motor stayed on. 16 bits, sat |
| `A4` | `CNT_TOL_HIT` | marks accepted after a weak first sync byte, also an ID whose CRC then fails and that is not reported. 16 bits, sat |
| `A5` | `RD_CTRL` | **writable**, see [The two switches](#the-two-switches) |

## The trace ring

The ring holds the last 32 events of the controller, two words each: entry k
is at offset `0x40 + 2k` (first word) and `0x41 + 2k` (second word). An event
is written into slot `TRC_CNT` mod 32. So the newest entry is in slot
(`TRC_CNT` - 1) mod 32, and once `TRC_CNT` has reached 32, the oldest is in
slot `TRC_CNT` mod 32. The ring has no time stamps, only the order.

| Type | First word | Second word |
|---|---|---|
| STEP: a step finished | `0x1000`, plus `0x0100` if outward, plus the head estimate after the step | bit 0: track 0 |
| REQUEST: an operation accepted | `0x2000`, plus op x `0x200`, plus side x `0x100`, plus the requested track | sector x `0x100` |
| RESULT: an operation finished | `0x3000`, plus rnf x `0x800`, crc x `0x400`, deleted x `0x200`, bit 0 of H x `0x100`, plus C | R x `0x100` plus the result code |

Operations: 0 Read Sector, 1 Read Address, 2 Verify, 4 Write Sector,
5 Write Track (3, Read Track, is never issued).

Result codes:

| Code | Name | Code | Name |
|---|---|---|---|
| `00` | `RES_OK` | `08` | `RES_UNSUPPORTED_SIZE` |
| `01` | `RES_NOT_READY` | `09` | `RES_WRITE_PROTECTED` |
| `02` | `RES_NO_INDEX` (Write Track only) | `0A` | `RES_DISK_CHANGED` |
| `04` | `RES_RECORD_NOT_FOUND` | `0B` | `RES_LOST_DATA` |
| `05` | `RES_ID_CRC_ERROR` | `0D` | `RES_CANCELLED` |
| `06` | `RES_MISSING_DAM` | `0F` | `RES_INTERNAL_FAULT` |
| `07` | `RES_DATA_CRC_ERROR` | | |

Three traps:

* The side bit of a REQUEST is the side line as the controller sees it, the
  inverse of CIA PA0: **side 1 in a request is side 0 of the DOS**, and its
  RESULT shows H = 0. A normal read of the directory is `2127 0300` followed
  by `3027 0300`.
* The "sector" of a Read Address request is whatever the WD1772 sector register
  holds. A Read Address copies the found cylinder into that register, so the
  second Read Address in a row shows the cylinder there (`2327 2700`).
* The RESULT of an operation that found nothing carries the C and R of the
  previous match. `RNF_CTX` has the request.

If a step, a request and a result happen in the same clock, only one of them
is written (result before request before step), and `TRC_CNT` counts one.
The reset clears `TRC_CNT`, but not the memory of the ring: after a long press
of the reset button, the slots from `TRC_CNT` upwards still hold old entries.

A few sequences to recognize:

* **Recalibration** (power-on, `UI`, `UJ`): STEP entries outward (`11xx`,
  counting down to `1100` with track 0 set), then inward (`10xx`), then a Read
  Address whose RESULT names the cylinder reached. The REQUEST names where the
  DOS wanted to be; RESULT and REQUEST must agree. A RESULT two cylinders short,
  followed by two more STEP entries and a second Read Address, is a mechanism
  that lost steps on a long seek.
* **Reading a track side**: a Read Address, then ten Read Sectors, starting
  with the sector after the one the Read Address found and wrapping from 10
  to 1.
* **Writing a track side** (the DOS writes back its cache): two Read Addresses,
  ten Write Sectors (`29xx`), then the verify with a Read Address and ten Read
  Sectors.
* **Format**: per side a Write Track (`2Bxx` or `2Axx`), then the verify.

## The two switches

Two words can be written, for experiments without a new bitstream. They keep
their value through a short reset and go back to 0 with a long one; set them
back by hand when you are done. Select the device first (see
[Making a dump](#making-a-dump)).

`WR_CTRL` (`0x9A`) sets the write precompensation. The default follows the
DOS, which asks for it on cylinders 1 to 43:

```
MC 709A 0001       0 (or 3) = follow the DOS, 1 = off, 2 = always on
```

It applies from the next write operation. `WR_PRECOMP_CNT` shows the effect:
0 without precompensation.

`RD_CTRL` (`0xA5`), bit 0, switches off the decoder's tolerance for a weak
first sync byte. With the bit set the decoder behaves exactly like a decoder
that needs all three sync bytes:

```
MC 70A5 0001       1 = tolerance off, 0 = on (default)
```

It applies from the next mark the decoder decides on. `CNT_TOL_HIT` does not
grow while it is off.

## Where to find it in the code

| What | Where |
|---|---|
| The device | `CORE/vhdl/physical_1581/physical_1581_diag.vhd`: the `RM_*` constants are the map, the read multiplexer at the end shows the bits |
| Where the events come from | the `diag_*` and `st_*` outputs of `physical_1581_controller.vhd`; the `phys_dbg_*` toggles of `fdc1772.v`, synchronized in `p1581_dbg_sync_proc` of `main.vhd` |
| QNICE decode | `mega65.vhd`, `core_specific_devices`, case `C_DEV_C64_PHYS1581`; the id is in `globals.vhd` |
| Use by the Shell | `P1581_CLASSIFY` and the `P1581_*` constants in `CORE/m2m-rom/m2m-rom.asm` |
| Bench | `CORE/vhdl/test/tb_physical_1581_diag/tb_physical_1581_diag.vhd` (seconds); mutation runner `mutants.py` in the same folder (about 10 minutes) |
| Decoder for dumps | `CORE/vhdl/test/tb_physical_1581_diag/diag_dump_decode.py`, model of the index gap `idx_gap_model.py` |

A new word goes at the end of the map, raises `C_MAP_VERSION`, and needs a line
in the decoder and a check in the bench. Old dumps must still decode: the
decoder reads the map version from word `0x01` and skips what a dump does not
have.
