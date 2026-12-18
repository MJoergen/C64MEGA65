#!/usr/bin/env python3
"""Differences between two runs of the same tb_vic scenario.

usage: tracediff.py <traceA> <traceB> <pixA> <pixB> <pal|ntsc>

Prints the trace columns that differ (cycle positions in bench numbering,
"L<line>C<cycle>:<A>><B>") and where the pixel dumps differ, as "dot after
the VIC hsync rise" (the unit of video_sync). The visible window of the core
is taken from CORE/vhdl/test/tb_ntsc (tb_video_sync_geometry): PAL dots 107
to 488 of raster lines 17 to 286, NTSC dots 112 to 515 of raster lines 26 to
262 and 0 to 12. Exit status 1 if anything differs.

done by sy2002 in 2026 and licensed under GPL v3
"""
import sys

COLS = ["BA", "BD", "P1", "P2", "RC", "IDLE", "IRQ", "X8", "VC", "M1", "M2"]
WINDOW = {"pal": (107, 489), "ntsc": (112, 516)}
PERIOD = {"pal": 63 * 8, "ntsc": 65 * 8}   # pixels from one hsync rise to the next


def visible_line(std, line):
    if std == "pal":
        return 17 <= line <= 286
    return line >= 26 or line <= 12


def load_trace(p):
    """(line, cycle, occurrence) -> record; occurrence counts repeated line numbers."""
    r = {}
    seen = {}
    for ln in open(p):
        d = dict(kv.split("=") for kv in ln.split())
        lc = (int(d["L"]), int(d["C"]))
        seen[lc] = seen.get(lc, 0) + 1
        r[lc + (seen[lc],)] = d
    return r


def trace_diff(pa, pb):
    a, b = load_trace(pa), load_trace(pb)
    diffs = {c: [] for c in COLS}
    missing = []
    for k in sorted(set(a) | set(b)):
        if k not in a or k not in b:
            missing.append(k)
            continue
        for c in COLS:
            if a[k].get(c) != b[k].get(c):
                diffs[c].append((k, a[k].get(c), b[k].get(c)))
    n = 0
    for c in COLS:
        v = diffs[c]
        if v:
            n += len(v)
            s = " ".join("L%dC%d:%s>%s" % (k[0], k[1], x, y) for (k, x, y) in v[:12])
            print("   trace %-4s %4d cycles differ  %s%s" % (c, len(v), s, " ..." if len(v) > 12 else ""))
    if missing:
        n += len(missing)
        print("   trace: %d cycles only in one run, e.g. %s" %
              (len(missing), " ".join("L%dC%d" % (k[0], k[1]) for k in missing[:8])))
    return n


def load_pix(p):
    out = []
    for ln in open(p):
        ln = ln.rstrip("\n")
        if ": " in ln:
            a, b = ln.split(": ", 1)
            out.append((int(a), b))
    return out


def segments(lines):
    """Split the dump into runs of consecutive raster lines."""
    segs, cur = [], []
    for n, s in lines:
        if cur and n != cur[-1][0] + 1 and not (n == 0 and cur[-1][0] > 200):
            segs.append(cur)
            cur = []
        cur.append((n, s))
    if cur:
        segs.append(cur)
    return segs


def pix_diff(pa, pb, std):
    A, B = load_pix(pa), load_pix(pb)
    if [n for n, _ in A] != [n for n, _ in B] or [len(s) for _, s in A] != [len(s) for _, s in B]:
        print("   pixels: the dumps have different line structure (line count or length)")
        return 1
    v0, v1 = WINDOW[std]
    vis, invis, nopos = [], [], 0
    segs_a, segs_b = segments(A), segments(B)
    for sa_l, sb_l in zip(segs_a, segs_b):
        sa = "".join(s for _, s in sa_l)
        sb = "".join(s for _, s in sb_l)
        owner = []
        for n, s in sa_l:
            owner += [n] * len(s)
        # hsync rises; a block may start inside a pulse, so index 0 is never a rise.
        # Pixels before the first rise are placed one line period before it.
        rises = [i for i in range(1, len(sa)) if sa[i] == "h" and sa[i - 1] != "h"]
        rise = rises[0] - PERIOD[std] if rises else None
        k = 0
        for i in range(len(sa)):
            while k < len(rises) and rises[k] <= i:
                rise = rises[k]
                k += 1
            if sa[i] != sb[i]:
                if rise is None or i < rise:
                    nopos += 1
                    continue
                dot = i - rise
                inside = v0 <= dot < v1 and visible_line(std, owner[i])
                (vis if inside else invis).append((owner[i], dot, sa[i], sb[i]))
    total = len(vis) + len(invis) + nopos
    if total == 0:
        return 0
    print("   pixels: %d differ inside the visible window, %d outside%s" %
          (len(vis), len(invis), (", %d before the first hsync of a block" % nopos) if nopos else ""))
    for name, lst in (("VISIBLE", vis), ("outside", invis)):
        if lst:
            dots = sorted(set(d for _, d, _, _ in lst))
            byline = {}
            for ln, d, _, _ in lst:
                byline.setdefault(ln, []).append(d)
            print("     %s: dots %d..%d, lines %s, e.g. line %d dot %d: %s > %s" %
                  (name, dots[0], dots[-1],
                   ", ".join("%d (%d px)" % (k, len(v)) for k, v in list(byline.items())[:6]) +
                   (" ..." if len(byline) > 6 else ""), lst[0][0], lst[0][1], lst[0][2], lst[0][3]))
    return total


def main():
    if len(sys.argv) != 6 or sys.argv[5] not in WINDOW:
        sys.exit(__doc__)
    n = trace_diff(sys.argv[1], sys.argv[2])
    n += pix_diff(sys.argv[3], sys.argv[4], sys.argv[5])
    if n == 0:
        print("   identical")
    return 1 if n else 0


if __name__ == "__main__":
    sys.exit(main())
