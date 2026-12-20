#!/usr/bin/env python3
"""
Judges a run of one of the scenarios rmb_* (remembered files, GitHub issue #32).

    rmbcheck.py SCENARIO RUN_DIR

SCENARIO is rmb_ok, rmb_stop, rmb_miss, rmb_notnow, rmb_user, rmb_reboot or rmb_long;
RUN_DIR is the run folder of sim.py (runs/SCENARIO/VARIANT_SIM). The cards come from
make_sd_rmb.py. Each check prints PASS or FAIL and what it saw; the last line is
"RESULT: PASS" or "RESULT: FAIL (n)". The checks read uart.log, events.log, the
dumps, regs.log (menu bits), win.log (writes into the mount buffer of drive 8, device
0102, and the strobe of vdrives, device 0101) and sdwrites.log (the config file).

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_sd                                     # noqa: E402
import osmtext                                     # noqa: E402
import runtext                                     # noqa: E402

CARD = {"rmb_ok": "card_rmb1", "rmb_stop": "card_rmb1", "rmb_miss": "card_rmb2",
        "rmb_notnow": "card_rmb2", "rmb_user": "card_rmb3", "rmb_reboot": "card_rmb3b",
        "rmb_long": "card_rmb4"}
TEST_DISK = "/c64/games/sub/Test Disk.d64"
NEXT_DISK = "/c64/games/sub/Zweite Disk.d64"
WINDOW = [" Cannot mount the disk image of drive 8", " The core remembers this disk image and",
          " mounts it when it starts, but this time", " it did not work:", " The file was not found.",
          " /c64/games/sub/Missing.d64", " Try again", " Select another file",
          " Not now (ask again at the next start)", " Forget this file",
          " Cursor up/down and Return: choose", " Run/Stop: Not now"]

fails = 0


def check(ok, what, seen=""):
    global fails
    if not ok:
        fails += 1
    print("%s: %s%s" % ("PASS" if ok else "FAIL", what, (" (" + seen + ")") if seen else ""))


def uart_text(run):
    return "".join(chr(int(l.split()[1], 16)) for l in open(os.path.join(run, "uart.log"))
                   if len(l.split()) >= 2).replace("\r", "")


def screen(run, tag):
    """The rows of the window of a dump as text (osmtext.py), without the frame."""
    _, _, rows = osmtext.window(os.path.join(run, "vram_%s.txt" % tag))
    return [(t[1:-1].rstrip(), hi) for t, hi in rows]


def has_row(rows, text):
    return any(t == text or t.startswith(text) for t, _ in rows)


def cursor(rows):
    return [t for t, hi in rows if hi]


def cfg_saves(run, card):
    """The config file after each save of the run: the blocks of one save are written in
    the order of the file, so a write of the first block starts a new save."""
    ref, first = runtext.card_cfg(card)
    saves, cur = [], None
    path = os.path.join(run, "sdwrites.log")
    for line in open(path) if os.path.exists(path) else []:
        lba, hx = line.split()
        o = runtext.block_offset(lba, first)
        if not 0 <= o < len(ref):
            continue
        if o == 0:
            cur = bytearray(saves[-1] if saves else ref)
            saves.append(cur)
        cur[o:o + 512] = bytes.fromhex(hx)[:len(ref) - o]
    return ref, [bytes(s) for s in saves]


def record(data, n):
    o = make_sd.record_offset(make_sd.config_vhd(), n)
    return data[o:o + 256].split(b"\0")[0].decode("latin-1")


def menu_bits(run):
    """The last value of the 512 menu bits in regs.log."""
    v = 0
    for line in open(os.path.join(run, "regs.log")):
        m = re.match(r"\s*([\d.]+) control_m=([0-9A-F]+)", line)
        if m:
            v = int(m.group(2), 16)
    return v


def mount_buffer_tags(run):
    """The first 32 bytes after each write to offset 0 of the mount buffer of drive 8."""
    tags, cur = [], None
    for line in open(os.path.join(run, "win.log")):
        p = line.split()
        if p[0] == "W" and p[1] == "0102":
            a, d = int(p[2], 16), int(p[3], 16)
            if a == 0:
                cur = bytearray()
                tags.append(cur)
            if cur is not None and a == len(cur) and a < 32:
                cur.append(d)
    return [bytes(t).split(b"\0")[0].decode("latin-1") for t in tags]


def common(run):
    ev = open(os.path.join(run, "events.log")).read()
    check("TIMEOUT" not in ev and "end of script" in ev, "the script ran to its end without a timeout")


def main():
    scen, run = sys.argv[1], sys.argv[2]
    card = CARD[scen]
    common(run)
    u = uart_text(run)
    ref, saves = cfg_saves(run, card)
    bits = menu_bits(run)
    rmb8, crt, mount8 = (make_sd.osm_const(n) for n in ("C64_OSM_RMB_DRV8", "C64_OSM_RMB_CRT", "C64_OSM_SIM_CRT"))

    if scen == "rmb_ok":
        i_crt, i_disk = u.find("Selected file: GOOD.CRT"), u.find("Selected file: Test Disk.d64")
        check(0 <= i_crt < i_disk, "the restore loads GOOD.CRT before Test Disk.d64 (drive 8 has Unmount on reset)")
        check(u.count("Parsing CRT/ROM image: OK") == 1, "the .crt was parsed")
        check(u.count("Mounted disk image for drive #0000") == 2, "two mounts of drive 8: restore and Next disk")
        check("Selected file: Zweite Disk.d64" in u, "Next disk mounts Zweite Disk.d64")
        tags = mount_buffer_tags(run)
        check(tags == ["IMAGE Test Disk.d64", "IMAGE Zweite Disk.d64"], "the images in the mount buffer", repr(tags))
        check(not any(has_row(screen(run, t), " Cannot") or has_row(screen(run, t), " Warning")
                      for t in ("a_crt", "a_restored")), "no window during the restore (the REU is on)")
        b = screen(run, "b_menu")
        check(has_row(b, "=8:Test Disk.d64") and has_row(b, "=CRT:GOOD.CRT"), "the menu after the restore",
              " | ".join(t for t, _ in b if "8:" in t or "CRT:" in t))
        c = screen(run, "c_menu")
        check(has_row(c, "=8:Zweite Disk.d64"), "the menu after Next disk")
        check(len(saves) == 1 and record(saves[0], 0) == NEXT_DISK and record(saves[0], 2) == "/c64/GOOD.CRT",
              "one save, by Next disk: record 0 is the new image, record 2 stays",
              "%d saves%s" % (len(saves), ", record 0 %r" % record(saves[0], 0) if saves else ""))
        check(saves and saves[0][:346] == ref[:346], "the menu bytes of that save are the ones of the card")
        check((bits >> 2) & 1 and (bits >> 30) & 1, "menu bits of 8:%s and CRT:%s are set")

    elif scen == "rmb_stop":
        check("Remembered files: Run/Stop held, no restore" in u, "one line on the UART")
        check("Selected file:" not in u and not mount_buffer_tags(run), "nothing mounted or loaded")
        b = screen(run, "b_menu")
        check(has_row(b, " 8:+Mount Drive+") and has_row(b, " CRT:+Load+"), "the menu: drive 8 and CRT empty")
        check(not saves, "nothing saved")

    elif scen in ("rmb_miss", "rmb_notnow"):
        a = screen(run, "a_window")
        texts = [t for t, _ in a]
        check(all(w in texts for w in WINDOW), "the window of a missing file",
              "missing: %r" % [w for w in WINDOW if w not in texts])
        check(cursor(a) == [" Try again"], "the first answer is highlighted", repr(cursor(a)))
        if scen == "rmb_miss":
            check(cursor(screen(run, "b_again")) == [" Try again"], "Try again: the window again")
            check(cursor(screen(run, "c_forget")) == [" Forget this file"], "Down x 3: Forget this file")
            ok = len(saves) == 1 and record(saves[0], 0) == "" and saves[0][rmb8] == 1
            check(ok, "Forget: one save, record 0 empty, the switch stays on",
                  "%d saves" % len(saves))
            check(saves and saves[0][:346] == ref[:346], "the menu bytes of that save are the ones of the card")
        else:
            check(cursor(screen(run, "b_notnow")) == [" Not now (ask again at the next start)"],
                  "Up stays, Down x 2: Not now")
            check(not saves, "Not now: nothing saved, the record stays for the next start")
            check(has_row(screen(run, "c_menu"), " 8:+Mount Drive+"), "the menu: drive 8 empty")

    elif scen == "rmb_user":
        check(has_row(screen(run, "a_sub"), "Test Disk.d64"), "the file browser in /c64/games/sub")
        check(has_row(screen(run, "a_mounted"), "=8:Test Disk.d64"), "mounted: the menu line")
        check(len(saves) == 1 and record(saves[0], 0) == TEST_DISK and saves[0][rmb8] == 1,
              "Help: one save with record 0 = %s" % TEST_DISK, "%d saves" % len(saves))
        check(saves and saves[0][:346] == ref[:346], "the menu bytes of that save are the ones of the card")

    elif scen == "rmb_reboot":
        check("Selected file: Test Disk.d64" in u and "Mounted disk image for drive #0000" in u,
              "the restore mounts Test Disk.d64")
        check(mount_buffer_tags(run) == ["IMAGE Test Disk.d64"], "the image in the mount buffer")
        check(has_row(screen(run, "b_menu"), "=8:Test Disk.d64"), "the menu line")
        check(not saves, "nothing saved")

    elif scen == "rmb_long":
        check(u.count("Mounted disk image for drive #0000") == 1, "the image is mounted")
        w = screen(run, "a_window")
        check(has_row(w, " This file cannot be remembered"), "the window that the path cannot be remembered",
              " | ".join(t for t, _ in w if t.strip())[:200])
        # the window comes after the strobe of the mount (vdrives, device 0101, register 0);
        # its text comes from the string ROM, so a read of device 0007 lies between two
        # characters: look at the writes to the video RAM (device 0000) only
        log = open(os.path.join(run, "win.log")).read().split("\n")
        strobe = max(i for i, l in enumerate(log) if l.startswith("W 0101 0000000 0001"))
        vram = [(i, int(l.split()[3], 16) & 0xFF) for i, l in enumerate(log) if l.startswith("W 0000 ")]
        k = bytes(c for _, c in vram).find(b"This file cannot")
        first = vram[k][0] if k >= 0 else None
        check(first is not None and strobe < first, "the window is drawn after the strobe of the mount",
              "strobe at entry %d, window text at entry %s" % (strobe, first))
        m = screen(run, "a_menu")
        check(has_row(m, " C64 for MEGA65") and any(t.startswith("=8:Long File Name") for t, _ in m),
              "Space: the menu again, drive 8 mounted")
        check(not saves, "nothing saved: the record stays empty")

    print("RESULT: PASS" if fails == 0 else "RESULT: FAIL (%d)" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
