# Test disk for genuine Commodore REUs

`reu-tests5.d64` tests a genuine 1700, 1764 or 1750 REU in the Expansion Port
of the MEGA65 ([issue #259](https://github.com/MJoergen/C64MEGA65/issues/259)).
The MOS 8726 in these REUs is pickier than modern DMA cartridges, and most of
the programs therefore run their transfers with the display on, so that the
VIC-II stops the REU again and again.

Settings: `Use hardware slot` on and `Simulate 1750 REU 512KB` off, everything
else as usual. Start with a cold start (MEGA65 off for ten seconds), then
`LOAD"name",8` and `RUN` for each program, without a reset in between. Take a
photo of every final screen.

## Is the REU awake?

Every program except `15-HEALTH`, `16-SOAK` and `12-POSITION` prints
`REU CHECK OK` at its start and at its end. The check (`reucheck.bas`, line
900) writes four registers and reads them back, then stashes one byte and
fetches it back. `REU CHECK FAILED n:` means that the REU does not answer, and
then nothing else on that screen counts: n is 1 (a register did not keep its
value) + 2 (the stash did not run) + 4 (the fetch did not run or brought
another byte), followed by the values that were read.

## The programs

| Program | What it does | Good result |
|---|---|---|
| `15-HEALTH` | the long form of the check, 30 s, transfers with the display off: 40 writes of two patterns to each register from `$DF02` to `$DF0A`, a stash, a fetch, a verify, and a verify with one byte changed on purpose | `RESULT: REU AWAKE`, nine lines that end in `0 0`, `STASH STATUS 80 ADR 16640 LEN 1`, `FETCH STATUS 80 WRONG BYTES 0`, and the planted fault found: `CHANGED: 48 BYTE 100` |
| `16-SOAK` | 30 minutes of register writes and reads, never a transfer, one line every three minutes (minute, writes, wrong, wrong since the last line). Start it right after a cold start | the last two numbers of every line are 0, then `DONE: 0 WRONG OF ...` |
| `3-VERIFY` | five series of 10 to 100 verifies with the display on: 256 bytes of 0 to 255, 256 bytes of `$AA`, 4 kB, 64 kB and 16 kB against a fixed C64 address. Two minutes | `0 FAULTS` in all five lines |
| `9-VALUES` | 50 verifies of 256 bytes for each of eight uniform values | `0 FAULTS IN 50` for all eight values |
| `12-POSITION` | a verify of 256 bytes that starts in raster line 50 (a badline follows) and in line 52, ten times each; two screens, press a key after the first. Columns: status, byte, length, cycles, line at the end | `80 255 1` at the start of every line; the cycles about 318 on the first screen (the badline adds 43) and about 275 on the second |
| `13-SWAPCHK` | 20 swaps of 4 kB with the display on, more than 200 stalls; both sides are compared with reference copies afterwards. Two minutes | `RUNS OK: 20 OF 20, WRONG C64: 0 REU: 0` |
| `1-FETCH` | 20 fetches of 4 kB with the display on into a buffer filled with 255 | `RUNS OK: 20 OF 20, BAD BYTES: 0` |
| `2-STASH` | 20 stashes of 4 kB with the display on into REU memory filled with 255 | `RUNS OK: 20 OF 20, BAD BYTES: 0` |

`13-SWAPCHK`, `1-FETCH` and `2-STASH` let the REU do the comparing: after the
transfer they switch the display off and let the REU verify the block against
a reference copy (in another REU bank, for `2-STASH` in C64 memory). That
counts every wrong byte in a fraction of a second.

The status is printed in decimal: 80 is `$50`, "end of block" plus bit 4,
which a 1764 and a 1750 set. A 1700 shows 64 instead of 80 and 32 instead
of 48.

What a wrong result points to: wrong REU bytes that read 255 after a swap mean
that the reads of the REU in the cycles after the VIC-II took the bus did not
get their data. Wrong C64 bytes mean that a write of the REU was lost.
`12-POSITION` with the status 16 and about 19 cycles means that no transfer
ran at all.

Two more programs belong to a complete test: the CMD `REUTEST` (file `REUTEST`
on [CMD-1750XL.d64](https://www.zimmers.net/anonftp/pub/cbm/demodisks/cmd/CMD-1750XL.d64.gz)),
which should say OK in every step with the display on, and `17-START` of the
[C128 core's REU tests](https://github.com/eilers/c128Mega65/tree/develop/test/reu-1764),
which should print only zeros between the colon and `OF` in all eight lines.

## Building the disk

`build.sh` tokenizes the BASIC programs with `petcat`, appends `reucheck.bas`
to the programs that call it, assembles the machine code of `12-POSITION`
(`12-position.s`, ca65 and ld65, at `$0C00`) and writes the PRGs onto a new
`reu-tests5.d64` with `c1541`. `VICE` names the folder with `petcat` and
`c1541`. It also packs the disk into `reu-tests5.zip` for a GitHub comment;
the zip is not kept in the repository.
