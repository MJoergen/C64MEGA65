#!/usr/bin/env python3
"""
Builds sd/card_full.blk, the card of most scenarios:

    /c64/c64mega65-<version>.cfg  config file: factory defaults, except that the
                                  picker of F9 selects "Next disk drive 8"
                                  instead of "Freeze" (so that Next disk can be
                                  tested without a patched config.vhd)
    /c64/DISK1.D64 .. DISK3.D64   174848 bytes each (valid D64 size); the first
                                  sector holds the name of the image, the rest
                                  is zero
    /c64/TEST.PRG                 small program, load address $0801
    /c64/GOOD.CRT                 valid cartridge: header + one 8 KB CHIP packet
    /c64/TOOBIG.CRT               4 MB: larger than the cartridge pool

    python3 make_sd2.py [--no-f9] [--bad] [--jd] [--on NAME] [--off NAME] [--flag N]
                        [--d64 PATH] [--crt PATH] [--prg PATH] [--rec N PATH]
                        [--name NAME]
        --no-f9:     keep the factory default of F9
        --bad:       also /c64/BAD.D64 (1000 bytes: a .d64 of the wrong size); writes
                     sd/card_bad.blk instead of sd/card_full.blk
        --jd:        also /c64/jd-c64.bin (64 bytes; the Shell does not check the
                     content of an auto-load ROM)
        --on NAME:   the config file selects the menu line NAME (a C64_OSM_* constant
                     of osm_const.asm, for example C64_OSM_SIM_REU); repeatable
        --off NAME:  the config file does not select the menu line NAME; repeatable
                     (--on and --off do not know the radio groups: switch a radio
                     item off and its neighbor on)
        --flag N:    the invisible setting N (OPTM_FLAG_* of config.vhd, byte
                     OPTM_SIZE + N of the config file) is 1; repeatable
        --d64 PATH:  also a D64 of the real size at PATH (folders are made); its
                     first sector holds "IMAGE " and its name; repeatable
        --crt PATH:  also a copy of GOOD.CRT at PATH; repeatable
        --prg PATH:  also a copy of TEST.PRG at PATH; repeatable
        --rec N PATH: the record N of the remembered files (issue #32) in the config
                     file is PATH (0: drive 8, 1: drive 9, 2: .crt); repeatable
        --name NAME: write sd/card_NAME.blk and sd/card_NAME.cfg.bin

The first block of the config file on the card goes into sd/card_NAME.cfg.lba
(the file is contiguous), so that runtext.py and evalsteps.py find the offset
of every block of a config file that is larger than one block.

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mkfat32 import Fat32                          # noqa: E402
import make_sd                                     # noqa: E402

D64_SIZE = 174848


def d64(name):
    data = bytearray(D64_SIZE)
    tag = ("IMAGE " + name).encode()
    data[0:len(tag)] = tag
    return bytes(data)


def values(opt):
    """All values of a repeatable option of the command line."""
    return [sys.argv[i + 1] for i, a in enumerate(sys.argv[:-1]) if a == opt]


def main():
    text = make_sd.config_vhd()
    version = make_sd.core_version(text)
    size, defaults = make_sd.menu_defaults(text)
    sel = set(defaults)
    f9 = make_sd.osm_const("C64_OSM_SC_F9")
    if "--no-f9" not in sys.argv:
        assert f9 + 1 in sel, "F9 default is not Freeze"
        sel = (sel - {f9 + 1}) | {f9 + 4}             # Freeze -> Next disk drive 8
    sel = (sel - {make_sd.osm_const(n) for n in values("--off")}) | {make_sd.osm_const(n) for n in values("--on")}
    optm_size = int(re.search(r"constant OPTM_SIZE\s*:\s*natural\s*:=\s*(\d+)", text).group(1))
    for n in values("--flag"):
        assert optm_size + int(n) < size, "no invisible setting %s" % n
        sel.add(optm_size + int(n))
    cfg = bytearray(1 if i in sel else 0 for i in range(size))
    recs = [sys.argv[i + 1:i + 3] for i, a in enumerate(sys.argv[:-2]) if a == "--rec"]
    for n, path in recs:
        o = make_sd.record_offset(text, int(n))
        cfg[o:o + len(path)] = path.encode("latin-1")
    cfg = bytes(cfg)
    img = Fat32()
    img.add_dir("/c64")
    cfg_node = img.add_file("/c64/c64mega65-%s.cfg" % version, cfg)
    for n in ("DISK1", "DISK2", "DISK3"):
        img.add_file("/c64/%s.D64" % n, d64(n))
    if "--bad" in sys.argv:
        img.add_file("/c64/BAD.D64", bytes((i * 7 + 3) & 0xFF for i in range(1000)))
    if "--jd" in sys.argv:
        img.add_file("/c64/jd-c64.bin", bytes(range(64)))
    img.add_file("/c64/TEST.PRG", bytes([0x01, 0x08]) + bytes(range(1, 65)))
    img.add_file("/c64/GOOD.CRT", make_sd.good_crt())
    img.add_file("/c64/TOOBIG.CRT", size=4 * 1024 * 1024)
    for p in values("--d64"):
        img.add_file(p, d64(p.rpartition("/")[2]))
    for p in values("--crt"):
        img.add_file(p, make_sd.good_crt())
    for p in values("--prg"):
        img.add_file(p, bytes([0x01, 0x08]) + bytes(range(1, 65)))
    out = make_sd.SD
    os.makedirs(out, exist_ok=True)
    name = "card_bad" if "--bad" in sys.argv else "card_full"
    if values("--name"):
        name = "card_" + values("--name")[0]
    n = img.write_blk(os.path.join(out, name + ".blk"))
    with open(os.path.join(out, name + ".cfg.bin"), "wb") as f:
        f.write(cfg)
    lay = img.layout
    with open(os.path.join(out, name + ".cfg.lba"), "w") as f:
        f.write("%d\n" % (lay["data_start"] + (cfg_node.cluster - 2) * img.spc))
    print(name + ".blk: %d blocks; config file c64mega65-%s.cfg, %d bytes, selected lines %s" %
          (n, version, size, sorted(sel)))


if __name__ == "__main__":
    main()
