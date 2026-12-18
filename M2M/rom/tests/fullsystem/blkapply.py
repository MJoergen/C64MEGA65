#!/usr/bin/env python3
"""
The SD card after a run: applies the block writes of a run (sdwrites.log) to the card
image that the run started with, so that the next run can start with the settings that
the firmware saved.

    blkapply.py CARD.blk RUN_DIR OUT.blk

The writes are applied in their order; blkdiff.py CARD.blk OUT.blk shows the result.

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import sys

from blkdiff import load


def main():
    card, run, out = sys.argv[1:4]
    blocks = load(card)
    n = 0
    path = os.path.join(run, "sdwrites.log")
    for line in open(path) if os.path.exists(path) else []:
        lba, hx = line.split()
        blocks[int(lba)] = bytes.fromhex(hx)
        n += 1
    with open(out, "w") as f:
        for lba in sorted(blocks):
            f.write("%d %s\n" % (lba, blocks[lba].hex().upper()))
    print("%s: %d writes of %s applied to %s" % (out, n, run, card))


if __name__ == "__main__":
    main()
