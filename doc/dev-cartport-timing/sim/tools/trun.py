#!/usr/bin/env python3
"""Run tb_tr configurations (MODE 0) in parallel and collect STAT results.
Library use: from trun import run_many; CLI: trun.py <variant> <test> <ntsc 0|1> [GEN=VAL ...]"""
import subprocess, os, re, sys, json, hashlib
from concurrent.futures import ThreadPoolExecutor

W = os.environ["CARTPORT_SIM_WORK"]  # work folder: holds runs/, build/ and a clone of the repository at repo/
JOBS = 5
TIMEOUT = 420


def key_of(variant, test, ntsc, gens):
    s = json.dumps([variant, test, ntsc, sorted(gens.items())])
    return hashlib.md5(s.encode()).hexdigest()[:12]


CACHE_DIR = os.path.join(W, "runs", "cache")
os.makedirs(CACHE_DIR, exist_ok=True)


def run_one(variant, test, ntsc, gens):
    k = key_of(variant, test, ntsc, gens)
    cf = os.path.join(CACHE_DIR, k + ".json")
    if os.path.exists(cf):
        return json.load(open(cf))
    bdir = os.path.join(W, "build", variant)
    tag = "r" + k
    args = ["./tb_tr", "--max-stack-alloc=0", "--ieee-asserts=disable", "-gMODE=0", f"-gTEST={test}",
            f"-gNTSC={'true' if ntsc else 'false'}", f"-gTAG={tag}"] + [f"-g{a}={b}" for a, b in gens.items()]
    try:
        p = subprocess.run(args, cwd=bdir, capture_output=True, text=True, timeout=TIMEOUT)
        txt = p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        txt = "TIMEOUT"
    st = {}
    for m in re.finditer(r"STAT " + tag + r" (\w+) (-?\d+)", txt):
        st[m.group(1)] = int(m.group(2))
    msgs = re.findall(r"\(report note\): ((?:CPUMIS|VICMIS|DMARDMIS|TRWRMIS|RAMDIFF)[^\n]*)", txt)[:6]
    try:
        os.remove(os.path.join(bdir, tag + ".ticks"))
    except OSError:
        pass
    res = dict(variant=variant, test=test, ntsc=ntsc, gens=gens, stat=st, msgs=msgs, ok=judge(test, st),
               err=("TIMEOUT" if txt == "TIMEOUT" else ("" if st else txt[-600:])))
    json.dump(res, open(cf, "w"))
    return res


def judge(test, st):
    if not st or "end_ns" not in st:
        return False
    if st.get("x_ram_writes", 0) or st.get("ram_diffs", 0) or st.get("cpu_mis", 0):
        return False
    if test == 1:
        return st.get("io_wr_mis", 1) == 0 and st.get("cpu_chk", 0) > 500 and st.get("io_wr", 0) > 40
    if test in (2, 3):
        return st.get("vic_lo_mis", 1) == 0 and st.get("vic_hi_mis", 1) == 0 and st.get("vic_lo_chk", 0) > 1000 and st.get("cpu_chk", 0) > 500
    if test in (4, 5):
        return st.get("dma_rd_mis", 1) == 0 and st.get("xfers", 0) == 5 and st.get("dma_rd", 0) == 1536 and st.get("dma_wr", 0) == 1280
    return False


def run_many(cfgs):
    """cfgs: list of (variant, test, ntsc, gens)"""
    with ThreadPoolExecutor(JOBS) as ex:
        return list(ex.map(lambda c: run_one(*c), cfgs))


def short(r):
    s = r["stat"]
    keys = ["cpu_chk", "cpu_mis", "vic_lo_chk", "vic_lo_mis", "vic_hi_chk", "vic_hi_mis", "io_wr", "io_wr_mis", "dma_rd",
            "dma_rd_mis", "dma_wr", "xfers", "ram_diffs", "x_ram_writes", "cont_d_ns", "cont_a_ns", "cont_rw_ns", "late_isr",
            "vic_served"]
    return ("PASS " if r["ok"] else "FAIL ") + " ".join(f"{k}={s[k]}" for k in keys if k in s) + (" " + r["err"][:200] if r["err"] else "")


if __name__ == "__main__":
    v, t, n = sys.argv[1], int(sys.argv[2]), sys.argv[3] == "1"
    g = dict(a.split("=") for a in sys.argv[4:])
    r = run_one(v, t, n, g)
    print(short(r))
    for m in r["msgs"]:
        print("   ", m)
