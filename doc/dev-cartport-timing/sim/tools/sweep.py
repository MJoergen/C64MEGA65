#!/usr/bin/env python3
"""Window search for the TeensyROM knobs on the simulated core.
usage: sweep.py <plan name> [variant]
Each window: start at the release value, step outward (5, 10, 20, 40 ... ns) until a run fails, then bisect to 1 ns.
Results: runs/windows_<plan>_<variant>.json, every run appended to runs/raw_runs.csv."""
import sys, os, json, threading, csv, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trun
from concurrent.futures import ThreadPoolExecutor

W = trun.W
SEM = threading.Semaphore(trun.JOBS)
LOCK = threading.Lock()
RAW = os.path.join(W, "runs", "raw_runs.csv")
COLS = ["variant", "std", "test", "knob", "value", "gens", "crit", "pass", "cpu_chk", "cpu_mis", "vic_lo_chk", "vic_lo_mis",
        "vic_hi_chk", "vic_hi_mis", "io_wr", "io_wr_mis", "dma_rd", "dma_rd_mis", "dma_wr", "xfers", "ram_diffs", "x_ram_writes",
        "cont_d_ns", "cont_a_ns", "cont_rw_ns", "cont_d_events", "late_isr", "vic_served"]

RELEASE = {"PAL": dict(RWNREADY=135, PLAPROP=178, DATASETUP=221, DATAHOLD=390, VICSTART=220, VICDHOLD=370, DMAASSERT=40,
                       DMASETUP=454, DMADATASETUP=390, DMADATAHOLD=430),
           "NTSC": dict(RWNREADY=135, PLAPROP=178, DATASETUP=221, DATAHOLD=390, VICSTART=220, VICDHOLD=370, DMAASSERT=40,
                        DMASETUP=430, DMADATASETUP=404, DMADATAHOLD=424)}
LIMITS = dict(RWNREADY=(0, 700), PLAPROP=(0, 700), DATASETUP=(0, 800), DATAHOLD=(0, 800), VICSTART=(0, 700),
              VICDHOLD=(0, 950), DMAASSERT=(0, 1400), DMASETUP=(0, 1100), DMADATASETUP=(0, 900), DMADATAHOLD=(0, 950))


def crit_ok(crit, test, st):
    if not st or "end_ns" not in st:
        return False
    base = st.get("x_ram_writes", 0) == 0 and st.get("ram_diffs", 0) == 0 and st.get("cpu_mis", 0) == 0
    if crit == "cpu":
        ok = base and st.get("cpu_chk", 0) > 500 and st.get("io_wr_mis", 0) == 0
        if test == 1:
            ok = ok and st.get("io_wr", 0) > 40
        return ok
    if crit == "vic":
        return base and st.get("cpu_chk", 0) > 500 and st.get("vic_lo_mis", 1) == 0 and st.get("vic_hi_mis", 1) == 0 and \
            st.get("vic_lo_chk", 0) > 1000
    if crit == "dma":
        return base and st.get("dma_rd_mis", 1) == 0 and st.get("xfers", 0) == 5 and st.get("dma_rd", 0) == 1536 and \
            st.get("dma_wr", 0) == 1280
    raise ValueError(crit)


def run(variant, std, test, gens, crit, knob, value):
    with SEM:
        r = trun.run_one(variant, test, std == "NTSC", {k: str(v) for k, v in gens.items()})
    ok = crit_ok(crit, test, r["stat"])
    with LOCK:
        new = not os.path.exists(RAW)
        with open(RAW, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(COLS)
            st = r["stat"]
            w.writerow([variant, std, test, knob, value, json.dumps(gens, sort_keys=True), crit, int(ok)] +
                       [st.get(c, "") for c in COLS[8:]])
    return ok, r


def window(variant, std, test, crit, knob, extra, lo_only=False):
    """extra: dict of non-default generics (e.g. MEM, HND)"""
    rel = RELEASE[std][knob]
    lo_lim, hi_lim = LIMITS[knob]
    seen = {}

    def P(v):
        if v not in seen:
            g = dict(extra)
            g[knob] = v
            seen[v] = run(variant, std, test, g, crit, knob, v)[0]
        return seen[v]

    start = rel
    if not P(start):
        # coarse scan for a passing value, nearest to the release value first
        cand = sorted(range(lo_lim, hi_lim + 1, 20), key=lambda v: abs(v - rel))
        start = None
        for v in cand:
            if P(v):
                start = v
                break
        if start is None:
            return dict(knob=knob, test=test, std=std, crit=crit, extra=extra, rel=rel, lo=None, hi=None, rel_pass=False,
                        runs=len(seen), seen=sorted(seen.items()))

    def edge(direction):
        step = 5
        good = start
        while True:
            v = good + direction * step
            if v < lo_lim or v > hi_lim:
                v = lo_lim if direction < 0 else hi_lim
                if v == good or P(v):
                    return v, True       # open up to the limit
                bad = v
                break
            if P(v):
                good = v
                step *= 2
            else:
                bad = v
                break
        while abs(bad - good) > 1:
            m = (bad + good) // 2
            if P(m):
                good = m
            else:
                bad = m
        return good, False

    lo, lo_open = edge(-1)
    hi, hi_open = (None, None) if lo_only else edge(+1)
    return dict(knob=knob, test=test, std=std, crit=crit, extra=extra, rel=rel, lo=lo, lo_open=lo_open, hi=hi,
                hi_open=hi_open, rel_pass=seen.get(rel, False), start=start, runs=len(seen), seen=sorted(seen.items()))


# window definitions: (knob, test, crit, extra, lo_only)
BASEWIN = [
    ("RWNREADY", 1, "cpu", {"HND": 30}, False),
    ("RWNREADY", 1, "cpu", {"HND": 130}, False),
    ("RWNREADY", 2, "cpu", {"HND": 30}, False),
    ("PLAPROP", 1, "cpu", {"HND": 30}, False),
    ("PLAPROP", 1, "cpu", {"HND": 130}, False),
    ("PLAPROP", 1, "cpu", {"HND": 170}, False),
    ("PLAPROP", 2, "cpu", {"HND": 30}, False),
    ("DATASETUP", 1, "cpu", {}, False),
    ("DATAHOLD", 1, "cpu", {}, False),
    ("DATAHOLD", 2, "cpu", {}, False),
    ("VICSTART", 2, "vic", {}, False),
    ("VICSTART", 3, "vic", {}, False),
    ("VICDHOLD", 2, "vic", {}, False),
    ("VICDHOLD", 3, "vic", {}, False),
    ("DMAASSERT", 4, "dma", {}, False),
    ("DMAASSERT", 5, "dma", {}, False),
    ("DMASETUP", 4, "dma", {}, False),
    ("DMASETUP", 5, "dma", {}, False),
    ("DMADATASETUP", 4, "dma", {}, False),
    ("DMADATASETUP", 5, "dma", {}, False),
    ("DMADATAHOLD", 4, "dma", {}, False),
    ("DMADATAHOLD", 5, "dma", {}, False),
]


def plan(name):
    """returns list of (std, knob, test, crit, extra, lo_only)"""
    out = []
    if "_M" in name:                       # e.g. pal_M0,-1 : the listed memory times
        std, ms = name.split("_M")
        for m in ms.split(","):
            for k, t, c, e, lo in BASEWIN:
                g = dict(e)
                if int(m) != 90:
                    g["MEM"] = int(m)
                out.append((std.upper(), k, t, c, g, lo))
        return out
    if name.startswith("port_"):           # port_pal: T_OUT, T_IN, LAT, LF on the tight windows
        std = name.split("_")[1].upper()
        sel = {("DATAHOLD", 1), ("PLAPROP", 1), ("VICDHOLD", 3), ("VICSTART", 3), ("DMADATAHOLD", 4), ("DMASETUP", 4),
               ("DMADATASETUP", 4), ("RWNREADY", 1)}
        for gk, vals in (("T_OUT", (8, 16)), ("T_IN", (5, 12)), ("LAT", (30, 50)), ("LF", (5, 15))):
            for v in vals:
                for k, t, c, e, lo in BASEWIN:
                    if (k, t) in sel and e.get("HND", 130) == 130:
                        g = dict(e); g[gk] = v
                        out.append((std, k, t, c, g, lo))
        return out
    if name in ("pal", "ntsc"):
        std = name.upper()
        for k, t, c, e, lo in BASEWIN:
            out.append((std, k, t, c, dict(e), lo))
    elif name.startswith("mem"):          # mem_pal / mem_ntsc: the M sweep
        std = name.split("_")[1].upper()
        for m in (0, 60, 120, -1):
            for k, t, c, e, lo in BASEWIN:
                g = dict(e); g["MEM"] = m
                out.append((std, k, t, c, g, lo))
    elif name.startswith("port"):         # port_pal / port_ntsc: T_OUT, T_IN, L, LF
        std = name.split("_")[1].upper()
        for gk, vals in (("T_OUT", (8, 16)), ("T_IN", (5, 12)), ("LAT", (30, 50)), ("LF", (5, 15))):
            for v in vals:
                for k, t, c, e, lo in BASEWIN:
                    g = dict(e); g[gk] = v
                    out.append((std, k, t, c, g, lo))
    elif name.startswith("v3"):           # Stage 3 variants: defaults and the M sweep (pass the variant on the command line)
        std = name.split("_")[1].upper()
        for m in (90, 0, 60, 120, -1):
            for k, t, c, e, lo in BASEWIN:
                g = dict(e)
                if m != 90:
                    g["MEM"] = m
                out.append((std, k, t, c, g, lo))
    return out


if __name__ == "__main__":
    name = sys.argv[1]
    variant = sys.argv[2] if len(sys.argv) > 2 else "base"
    only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
    items = plan(name)
    if only:
        items = [i for i in items if i[1] in only]
    outf = os.path.join(W, "runs", f"windows_{name}_{variant}" + ("_" + "_".join(only) if only else "") + ".json")
    res = []
    t0 = time.time()

    def job(it):
        std, k, t, c, e, lo = it
        r = window(variant, std, t, c, k, e, lo)
        r["variant"] = variant
        with LOCK:
            res.append(r)
            json.dump(res, open(outf, "w"), indent=0)
            print(f"[{time.time() - t0:7.0f}s] {variant} {std} T{t} {k:13} {json.dumps(e, sort_keys=True):40} rel={r['rel']} "
                  f"pass={r['rel_pass']} window=[{r['lo']}, {r['hi']}] runs={r['runs']}", flush=True)
        return r

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(job, items))
    print("DONE", name, variant, len(res), "windows", f"{time.time() - t0:.0f}s", flush=True)
