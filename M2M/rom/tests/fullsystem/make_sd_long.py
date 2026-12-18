#!/usr/bin/env python3
"""
Builds sd/card_long<N>.blk: /c64 with the config file (factory defaults) and N
entries for the file browser: mostly disk images with names of 12 to 38
characters, every 10th name longer than a line of the browser (ellipsis), and
a few folders.

    python3 make_sd_long.py <N>

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mkfat32 import Fat32                          # noqa: E402
import make_sd                                     # noqa: E402

WORDS = ["Alpha", "Bravo", "Castle", "Dragon", "Elite", "Falcon", "Giana", "Hawk", "Iridis",
         "Jumpman", "Katakis", "Lemming", "Maniac", "Nebulus", "Outrun", "Paradroid", "Quest",
         "Raid", "Sentinel", "Turrican", "Uridium", "Vikings", "Wizball", "Xenon", "Yie", "Zak"]


def names(n):
    out = []
    for i in range(n):
        w = WORDS[(i * 7) % len(WORDS)]
        v = WORDS[(i * 11 + 3) % len(WORDS)]
        if i % 10 == 9:
            nm = "%s %s the very long title of disk number %03d side A.d64" % (w, v, i)
        elif i % 4 == 0:
            nm = "%s %03d.d64" % (w, i)
        else:
            nm = "%s of %s %03d (Disk %d).d64" % (w, v, i, i % 3 + 1)
        out.append(nm)
    return out


def main():
    n = int(sys.argv[1])
    text = make_sd.config_vhd()
    version = make_sd.core_version(text)
    size, defaults = make_sd.menu_defaults(text)
    cfg = bytes(1 if i in set(defaults) else 0 for i in range(size))
    img = Fat32(total_sectors=400000)
    img.add_dir("/c64")
    img.add_file("/c64/c64mega65-%s.cfg" % version, cfg)
    for d in ("demos", "games", "tools"):
        img.add_dir("/c64/" + d)
        img.add_file("/c64/%s/inside.d64" % d, size=1024)
    nm = names(n - 3 - 1)          # N entries: "..", three folders and the files
    for x in nm:
        img.add_file("/c64/" + x, size=1024)
    os.makedirs(make_sd.SD, exist_ok=True)
    out = os.path.join(make_sd.SD, "card_long%d.blk" % n)
    nb = img.write_blk(out)
    with open(os.path.join(make_sd.SD, "card_long%d.names.txt" % n), "w") as f:
        f.write("\n".join(nm) + "\n")
    print("%s: %d blocks, %d files" % (out, nb, len(nm)))


if __name__ == "__main__":
    main()
