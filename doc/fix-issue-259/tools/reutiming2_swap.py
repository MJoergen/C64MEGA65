#!/usr/bin/env python3
"""What a real 8726 does with a swap that meets a badline: a replay of VICE's REU/reutiming2 tests f3 and f4.

usage: reutiming2_swap.py <dir with f3-m2.bin f3-ref.bin f4-m2.bin f4-ref.bin>

The reference files are the data that real C64s produced for these tests (VICE repository,
testprogs/REU/reutiming2/ref; "-m2" a breadbox with an old VIC-II, "-ref" a machine on which a read with BA
low returns the RAM under the I/O area, a C64C or a new VIC-II according to the readme). They are not part
of this repository:
  https://sourceforge.net/p/vice-emu/code/HEAD/tree/testprogs/REU/reutiming2/ref/

The test (f.asm with SWAP=1): once per frame, 25 swaps of TRANSFERBYTES bytes (f3: 10, f4: 9) between
the fixed C64 address $DC04 (CIA 1 timer A, low byte, counting down once per cycle) and consecutive REU
bytes. The REU therefore receives, for every byte of every swap, the number of the cycle in which the
REC latched it. The swaps follow each other in a loop that is one to three cycles shorter than eight
raster lines (a fixed number of CPU cycles, the transfer, the stall), so the badline moves through
the first swaps and beyond their end; the later swaps meet no stall inside the transfer and only pin
down the alignment. The exception for the last byte shows in one swap per file (f3: swap 3, f4: swap 2). What the data cannot show is the C64 side (when a byte is written);
it follows from where the next read is, and from when the CPU gets the bus back (the start of the
next swap).

This script replays the loop cycle by cycle (6510 bus cycles of f.asm, BA of a PAL VIC-II with a
badline every eight lines) with a REC model in two variants and compares all 25 swaps of both tests
on both machines with the reference:

  hold  the rule of WIP-V6-A24X2: a read in the first BA-low cycle after a write is always held through
        the second and third BA-low cycle, its byte is written after the stall
  last  the same, except when that read is the last one of the transfer: then the REC writes the byte
        in the second BA-low cycle and the transfer is over

Rules common to both: a read that is held is latched again in the second and third BA-low cycle
(the value of the third is stored); a write that would start with BA low waits, and when BA is high
again the REC first reads the byte once more and writes it one cycle later; the CPU continues in
the first cycle with BA high in which the REC does not use the bus. On the C64C a read with BA low
returns the RAM under the I/O area (the test puts $42 there) instead of the timer; the breadbox
returns the timer.

The data cannot tell whether that last byte is written in the second or in the third BA-low cycle
(BA stops the CPU either way). That it is the second is what the C128 core found with a 1764:
sensing R/W in the second cycle and serving the write there removed the wrong bytes
(eilers/c128Mega65, pull request 68).

Exit status 0 if "last" reproduces every byte of the four files and "hold" does not.
"""
import sys

LINE, BADLINE_EVERY, BA_LOW = 63, 8 * 63, 43      # PAL: BA is low in cycles 12..54 of a badline
RAM_UNDER_IO = 0x42


def cpu_cycles(nbytes):
    """the loop lp2 of f.asm as a list of 6510 bus cycles ('r' or 'w'); 'D' marks where the DMA starts
    (right after the write of the command register, the last STA $DF01,X)"""
    c = ['r', 'r']                                # ldx #9
    for x in range(9, -1, -1):
        c += ['r'] * 4                            # lda reu2,x
        c += ['r'] * 4 + ['w']                    # sta $df01,x
        if x == 0:
            c.append('D')
        c += ['r', 'r']                           # dex
        c += ['r', 'r', 'r'] if x else ['r', 'r']  # bpl (taken / not taken)
    if nbytes == 10:
        c += ['r', 'r'] + ['r'] * (52 * 5 + 4) + ['r'] * 6        # ldx #59-6, dex/bne, bit $ea, bit $ea
    else:
        c += ['r', 'r'] + ['r'] * (53 * 5 + 4) + ['r'] * 3        # ldx #59-5, dex/bne, bit $ea
    c += ['r'] * 4 + ['r'] * 2 + ['r'] * 2 + ['r'] * 3 + ['w']    # lda reu2a, clc, adc #, sta reu2a
    c += ['r'] * 4 + ['r'] * 2 + ['r'] * 3 + ['w']                # lda reu2a+1, adc #0, sta reu2a+1
    c += ['r', 'r'] + ['r', 'r', 'r']                             # dey, bne lp2
    return c


def replay(nbytes, rule, c64c, ba_start, timer0, rows=25):
    """returns the stored bytes of all rows; ba_start = cycle (counted from the first read of the first
    swap) of the first BA-low cycle of the first badline; timer0 = timer value at that first read"""
    prog = cpu_cycles(nbytes)
    out = []
    t = None                                      # cycle counter, 0 = first read of the first swap

    def ba_low(cyc):
        return 0 <= (cyc - ba_start) % BADLINE_EVERY < BA_LOW

    def ba_idx(cyc):                              # 1.. within the BA-low time, 0 if BA is high
        d = (cyc - ba_start) % BADLINE_EVERY
        return d + 1 if d < BA_LOW else 0

    def value(cyc):
        return RAM_UNDER_IO if (c64c and ba_low(cyc)) else (timer0 - cyc) & 0xFF

    cyc = 0
    pc = prog.index('D') + 1                      # the replay starts with the first swap
    for row in range(rows):
        # ---- the swap ----
        stored = []
        k = 0
        while ba_low(cyc):                        # a transfer does not start with BA low
            cyc += 1
        while k < nbytes:
            # read of byte k
            if not ba_low(cyc):
                v = value(cyc); cyc += 1
            else:
                # first BA-low cycle, right after a write (the loop below never gets here otherwise)
                v = value(cyc); cyc += 1
                if rule == 'last' and k == nbytes - 1:
                    stored.append(v)              # written in the second BA-low cycle, done
                    cyc += 1
                    k += 1
                    break
                v = value(cyc + 1)                # held: the latch of the third BA-low cycle counts
                cyc += 2
                while ba_low(cyc):
                    cyc += 1
                stored.append(v); cyc += 1; k += 1   # the write, in the first cycle with BA high
                continue
            # write of byte k
            while ba_low(cyc):
                while ba_low(cyc):
                    cyc += 1
                v = value(cyc); cyc += 1          # BA is back: read again, then write
            stored.append(v); cyc += 1; k += 1
        out.append(stored)
        # ---- the CPU until the next command write ----
        n = 0
        while True:
            op = prog[pc]
            pc = (pc + 1) % len(prog)
            if op == 'D':
                break
            if op == 'r':
                while ba_low(cyc):
                    cyc += 1
            else:
                assert ba_idx(cyc) <= 3, "a write in the fourth BA-low cycle cannot happen"
            cyc += 1
    return out


def main():
    d = sys.argv[1]
    ok_all = True
    for name, nbytes in (('f3', 10), ('f4', 9)):
        for mach, c64c in (('m2', False), ('ref', True)):
            ref = open(f"{d}/{name}-{mach}.bin", 'rb').read()
            rows = [list(ref[i * nbytes:(i + 1) * nbytes]) for i in range(25)]
            res = {}
            for rule in ('hold', 'last'):
                best = None
                for ba_start in range(0, BADLINE_EVERY):           # the alignment is not known: take the best fit
                    got = replay(nbytes, rule, c64c, ba_start, rows[0][0])
                    bad = [i for i in range(25) if got[i] != rows[i]]
                    if best is None or len(bad) < len(best[1]):
                        best = (ba_start, bad, got)
                res[rule] = best
            for rule in ('hold', 'last'):
                ba_start, bad, got = res[rule]
                print(f"{name}-{mach} ({nbytes} bytes per swap, {'RAM under I/O with BA low' if c64c else 'breadbox'}), rule '{rule}': "
                      f"{25 - len(bad)} of 25 swaps reproduced (badline first meets the swap in cycle {ba_start})" +
                      (f"; first difference in swap {bad[0]}: replay {' '.join('%02x' % b for b in got[bad[0]])}, "
                       f"real {' '.join('%02x' % b for b in rows[bad[0]])}" if bad else ""))
            ok_all &= not res['last'][1] and bool(res['hold'][1])
    print("RESULT: " + ("the reference data are reproduced by the rule 'last' only" if ok_all else "NOT as expected"))
    sys.exit(0 if ok_all else 1)


if __name__ == '__main__':
    main()
