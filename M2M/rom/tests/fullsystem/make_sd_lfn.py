#!/usr/bin/env python3
"""
Builds the cards of the scenarios lfn_* with make_sd2.py: files whose names have
255 characters, the longest name that FAT32 allows. The FAT32 library of the
Monitor puts such a name on the stack twice when it opens a file, so these are
the deepest stack chains of the Shell (doc/developers/firmware.md, section
"The general stack"). Each card has the files of card_full, and F9 is "Next
disk drive 8".

    card_lfn   Simulate cartridge; /c64/Afolder: two D64, a .crt and a .prg, each
               with a name of 255 characters                (lfn_menu, lfn_key)
    card_lfnr  Disk in drive 8 and Cartridge (CRT) on, Simulate cartridge;
               record 0 is a D64 and record 2 a .crt, both in the root folder
               with names of 254 characters (a record holds 255)    (lfn_rmb)
    card_lfnp  Disk in drive 8 on; record 0 is /a/a/.../a/x.d64, 124 folders
               deep (254 characters), and /a also holds a file with a name of
               255 characters                                      (lfn_rmb)

    python3 make_sd_lfn.py

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def name(prefix, ext, length=255):
    """A file name of length characters, ending in ext."""
    return prefix + "x" * (length - len(prefix) - len(ext)) + ext


DIR = "/c64/Afolder"
DEEP = "/a" * 124 + "/x.d64"
REC_D64 = "/" + name("Restore disk ", ".d64", 254)
REC_CRT = "/" + name("Restore cart ", ".crt", 254)
assert len(DEEP) == 254 and len(REC_D64) == len(REC_CRT) == 255

CARDS = [
    ("lfn", ["--on", "C64_OSM_SIM_CRT", "--off", "C64_OSM_EXP_PORT_HW",
             "--d64", DIR + "/" + name("Long name 1 ", ".d64"),
             "--d64", DIR + "/" + name("Long name 2 ", ".d64"),
             "--crt", DIR + "/" + name("Long name cart ", ".crt"),
             "--prg", DIR + "/" + name("Long name prg ", ".prg")]),
    ("lfnr", ["--on", "C64_OSM_RMB_DRV8", "--on", "C64_OSM_RMB_CRT", "--on", "C64_OSM_SIM_CRT",
              "--off", "C64_OSM_EXP_PORT_HW",
              "--d64", REC_D64, "--crt", REC_CRT, "--rec", "0", REC_D64, "--rec", "2", REC_CRT]),
    ("lfnp", ["--on", "C64_OSM_RMB_DRV8",
              "--d64", "/a/" + name("Long name 4 ", ".d64"), "--d64", DEEP, "--rec", "0", DEEP]),
]


def main():
    for card, opts in CARDS:
        subprocess.run([sys.executable, os.path.join(HERE, "make_sd2.py"), "--name", card] + opts, check=True)


if __name__ == "__main__":
    main()
