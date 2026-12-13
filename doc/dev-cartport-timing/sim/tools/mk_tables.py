#!/usr/bin/env python3
"""Collect window results (runs/windows_*.json) into tables. Library + CLI.
CLI: mk_tables.py <variant> <std>   -> prints a markdown table of all windows found for that variant/std"""
import json, glob, os, sys, csv

W = os.environ["CARTPORT_SIM_WORK"]  # work folder: holds runs/, build/ and a clone of the repository at repo/


def load_all():
    rows = []
    for f in glob.glob(os.path.join(W, "runs", "windows_*.json")):
        try:
            for r in json.load(open(f)):
                rows.append(r)
        except Exception:
            pass
    return rows


def keyof(r):
    e = dict(r["extra"])
    m = e.pop("MEM", 90)
    other = tuple(sorted((k, v) for k, v in e.items() if k != "HND"))
    return (r.get("variant", "base"), r["std"], r["knob"], r["test"], e.get("HND", None), other), m


def index(rows):
    idx = {}
    for r in rows:
        k, m = keyof(r)
        idx.setdefault(k, {})[int(m)] = r
    return idx


def fmt_edge(v, op):
    if v is None:
        return "-"
    return (f"<= {v}" if op == "lo" else f">= {v}") if False else str(v)


def win_str(r):
    if r is None:
        return "n/a"
    if r["lo"] is None:
        return "none"
    lo = f"{r['lo']}" + ("(floor)" if r.get("lo_open") else "")
    hi = "-" if r["hi"] is None else f"{r['hi']}" + ("(cap)" if r.get("hi_open") else "")
    return f"{lo}..{hi}"


def margins(r):
    if r is None or r["lo"] is None:
        return "-"
    rel = r["rel"]
    if not (r["lo"] <= rel <= (r["hi"] if r["hi"] is not None else 10 ** 6)):
        return "release FAILS"
    a = rel - r["lo"]
    b = (r["hi"] - rel) if r["hi"] is not None else None
    sa = f"-{a}" + ("+" if r.get("lo_open") else "")
    sb = "-" if b is None else f"+{b}" + ("+" if r.get("hi_open") else "")
    return f"{sa} / {sb}"


def mdep(byM):
    """M-dependence of the release value and of each edge"""
    r0, r90, rinf = byM.get(0), byM.get(90), byM.get(-1)
    notes = []
    if r90 and r0:
        if r90["rel_pass"] and not r0["rel_pass"]:
            notes.append("**release passes only with bus memory (fails at M=0)**")
        if r90["lo"] is not None and r0["lo"] is not None and (r90["lo"], r90["hi"]) != (r0["lo"], r0["hi"]):
            notes.append("edges move with M")
    if r90 and not r90["rel_pass"]:
        if rinf and rinf["rel_pass"]:
            notes.append("**release FAILS at M=90, passes with longer memory**")
        else:
            notes.append("**release FAILS at M=90**")
    return "; ".join(notes) if notes else "M-independent" if (r0 and rinf and r0.get("lo") == rinf.get("lo") and r0.get("hi") == rinf.get("hi")) else "-"


TNAME = {1: "T1 8K", 2: "T2 MAX/ROMH", 3: "T3 MAX/RAM", 4: "T4 DMA off", 5: "T5 DMA badl."}


def table(variant, std, other=()):
    idx = index(load_all())
    lines = ["| knob | test | release | window M=90 (margin below / above) | M=0 | M=60 | M=120 | M=inf | M-dependence |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    keys = sorted((k for k in idx if k[0] == variant and k[1] == std and k[5] == tuple(other)),
                  key=lambda k: (["RWNREADY", "PLAPROP", "DATASETUP", "DATAHOLD", "VICSTART", "VICDHOLD", "DMAASSERT",
                                  "DMASETUP", "DMADATASETUP", "DMADATAHOLD"].index(k[2]), k[3], k[4] or 0))
    for k in keys:
        byM = idx[k]
        r90 = byM.get(90)
        t = TNAME[k[3]] + (f" H={k[4]}" if k[4] is not None else "")
        rel = r90["rel"] if r90 else next(iter(byM.values()))["rel"]
        lines.append(f"| {k[2]} | {t} | {rel} | {win_str(r90)} ({margins(r90)}) | {win_str(byM.get(0))} | {win_str(byM.get(60))} | "
                     f"{win_str(byM.get(120))} | {win_str(byM.get(-1))} | {mdep(byM)} |")
    return "\n".join(lines)


def export_csv(path):
    rows = load_all()
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["variant", "std", "knob", "test", "HND", "MEM", "other_params", "release", "release_pass", "lo_edge",
                    "lo_open", "hi_edge", "hi_open", "runs", "points(value:pass)"])
        for r in rows:
            e = dict(r["extra"])
            m = e.pop("MEM", 90)
            h = e.pop("HND", "")
            w.writerow([r.get("variant", "base"), r["std"], r["knob"], r["test"], h, m, json.dumps(e, sort_keys=True), r["rel"],
                        int(bool(r["rel_pass"])), r["lo"], int(bool(r.get("lo_open"))), r["hi"], int(bool(r.get("hi_open"))),
                        r["runs"], " ".join(f"{v}:{int(p)}" for v, p in r["seen"])])


if __name__ == "__main__":
    print(table(sys.argv[1], sys.argv[2]))
