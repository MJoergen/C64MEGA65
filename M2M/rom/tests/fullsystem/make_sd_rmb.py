#!/usr/bin/env python3
"""
Builds the cards of the scenarios rmb_* (remembered files, GitHub issue #32) with
make_sd2.py. Each card has the files of card_full, "Disk in drive 8" on and:

    card_rmb1  record 0 = /c64/games/sub/Test Disk.d64 (a D64 of the real size, and
               Zweite Disk.d64 next to it), record 2 = /c64/GOOD.CRT, "Cartridge (CRT)"
               on, Simulate cartridge, REU on        (rmb_ok, rmb_stop)
    card_rmb2  record 0 = /c64/games/sub/Missing.d64, a file that does not exist
                                                     (rmb_miss, rmb_notnow)
    card_rmb3  nothing remembered yet                (rmb_user)
    card_rmb4  nothing remembered; a D64 whose path has 271 characters
                                                     (rmb_long)

    python3 make_sd_rmb.py
    python3 make_sd_rmb.py --reboot RUN_DIR

--reboot makes card_rmb3b of card_rmb3 and the writes of the run RUN_DIR of
rmb_user (blkapply.py), for the scenario rmb_reboot.

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_sd                                     # noqa: E402

DIR = "/c64/games/sub"
LONG_DIR = "/c64/A" + "b" * 199                    # 200 characters
LONG_NAME = "Long File Name " + "x" * 45 + ".d64"  # 64 characters

CARDS = [
    ("rmb1", ["--on", "C64_OSM_RMB_DRV8", "--on", "C64_OSM_RMB_CRT", "--on", "C64_OSM_SIM_CRT",
              "--off", "C64_OSM_EXP_PORT_HW", "--on", "C64_OSM_SIM_REU",
              "--d64", DIR + "/Test Disk.d64", "--d64", DIR + "/Zweite Disk.d64",
              "--rec", "0", DIR + "/Test Disk.d64", "--rec", "2", "/c64/GOOD.CRT"]),
    ("rmb2", ["--on", "C64_OSM_RMB_DRV8", "--d64", DIR + "/Test Disk.d64",
              "--rec", "0", DIR + "/Missing.d64"]),
    ("rmb3", ["--on", "C64_OSM_RMB_DRV8", "--d64", DIR + "/Test Disk.d64",
              "--d64", DIR + "/Zweite Disk.d64"]),
    ("rmb4", ["--on", "C64_OSM_RMB_DRV8", "--d64", LONG_DIR + "/" + LONG_NAME]),
]


def reboot(run):
    """card_rmb3b: card_rmb3 with the writes of a run of rmb_user."""
    sd = make_sd.SD
    out = os.path.join(sd, "card_rmb3b")
    subprocess.run([sys.executable, os.path.join(HERE, "blkapply.py"), os.path.join(sd, "card_rmb3.blk"),
                    run, out + ".blk"], check=True)
    first = int(open(os.path.join(sd, "card_rmb3.cfg.lba")).read())
    size = len(open(os.path.join(sd, "card_rmb3.cfg.bin"), "rb").read())
    blocks = {}
    for line in open(out + ".blk"):
        lba, hx = line.split()
        blocks[int(lba)] = bytes.fromhex(hx)
    data = b"".join(blocks.get(first + i, bytes(512)) for i in range(-(-size // 512)))
    open(out + ".cfg.bin", "wb").write(data[:size])
    open(out + ".cfg.lba", "w").write("%d\n" % first)
    print("card_rmb3b.blk: record 0 = %r" % data[make_sd.record_offset(make_sd.config_vhd(), 0):].split(b"\0")[0])


def main():
    if "--reboot" in sys.argv:
        reboot(sys.argv[sys.argv.index("--reboot") + 1])
        return
    for name, opts in CARDS:
        subprocess.run([sys.executable, os.path.join(HERE, "make_sd2.py"), "--name", name] + opts, check=True)


if __name__ == "__main__":
    main()
