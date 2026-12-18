#!/usr/bin/env python3
"""Mutant runner for the VIC-II timing regression (GitHub issue #260).

usage: mutants.py [--full] [--only ID,ID,...] [--list]

Each mutant is one small textual change of the repo VIC-II file
(CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd): the revert of one
functional hunk of the upstream NTSC fix (Videodr0me/C64_MiSTer commit
10063c5), or a single-line change of the VIC's timing. First the runner checks
that the unmutated file passes run.sh. Then, for every mutant, it calls
run.sh with VIC=<mutant>. A mutant is killed if a VICE check of compare.py or
a checksum fails; any other failure of run.sh makes the mutant INVALID.

To save time run.sh is called in two stages: first with the scenarios of
STAGE1 (ONLY=...), and only if they pass with all other scenarios. The verdict
is the same as that of a full run. --full runs all scenarios in one call.

Mutants marked "equivalent" cannot change the simulation; the table gives
the reason, and they must survive. The runner prints a table and
"RESULT: PASS" only if every other mutant is killed.

Environment: JOBS (default 4; simulations in parallel within one run.sh
call), NVC and PYTHON as for run.sh.

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
VIC = os.path.join(REPO, "CORE", "C64_MiSTerMEGA65", "rtl", "video_vicII_656x.vhd")
STAGE1 = "pal_mff ntsc_mff pal_ecm ntsc_ecm pal_late55 ntsc_late56"

T = "\t"

# (id, what it breaks, change, old text, new text, reason if equivalent)
MUTANTS = [
    # --- reverts of the functional hunks of the upstream fix (10063c5) ---
    ("F1", "NTSC", "revert: cycleIdle1 -> cycleIdle2 -> cycleCalcSprites (old 6567R8 idle order)",
     T*5 + "-- NTSC adds an idle cycle before sprite 0; 6567R8 also adds one after sprite 7.\n" +
     T*5 + "when cycleIdle1 => vicCycle <= cycleCalcSprites;\n" +
     T*5 + "when cycleIdle2 => vicCycle <= cycleRefresh1;\n",
     T*5 + "when cycleIdle1 =>\n" +
     T*6 + "if mode6567R8  = '1' then\n" +
     T*7 + "vicCycle <= cycleIdle2; -- New NTSC - 2 extra idle cycles (65 cycles/line)\n" +
     T*6 + "else\n" +
     T*7 + "vicCycle <= cycleCalcSprites; -- Old NTSC - 1 extra idle cycle (64 cycles/line)\n" +
     T*6 + "end if;\n" +
     T*5 + "when cycleIdle2 => vicCycle <= cycleCalcSprites;\n", None),
    ("F2", "NTSC", "revert: no cycleIdle2 after sprite 7",
     T*7 + "vicCycle <= cycleRefresh1;\n" + T*7 + "if mode6567R8 = '1' then\n" +
     T*8 + "vicCycle <= cycleIdle2;\n" + T*7 + "end if;\n",
     T*7 + "vicCycle <= cycleRefresh1;\n", None),
    ("F3", "-", "revert: mode6567R8 not in the address generator sensitivity list",
     "MDMA_next, refreshCounter, mode6567R8)", "MDMA_next, refreshCounter)",
     "sensitivity list only: the mode inputs are constant in a run and vicCycle, which is in "
     "the list, changes in every cycle; synthesis ignores sensitivity lists"),
    ("F4", "NTSC", "revert: ECM masks the idle address in the 6567R8 idle slots too",
     "if ECM = '1' and not (mode6567R8 = '1' and\n" + T*3 +
     "   (vicCycle = cycleIdle2 or vicCycle = cycleCalcSprites)) then",
     "if ECM = '1' then", None),
    ("F5", "NTSC", "revert: baSpriteLast not sampled in cycleIdle2",
     "if vicCycle = cycleIdle2 or vicCycle = cycleRefresh1 then",
     "if vicCycle = cycleRefresh1 then", None),
    ("F6", "both", "revert: sprite 0 BA only at the first DMA check",
     "if MDMA_next(0) and\n" + T*4 + "   (vicCycle = cycleCalcSprites or vicCycle = cycleSpriteBa1) then",
     "if MDMA_next(0) and (vicCycle = cycleCalcSprites) then", None),
    ("F7", "NTSC", "revert: RC/VCBASE update at sprite 0 (6567R8: cycle 60)",
     T*4 + "when cycleSpriteBa2 | cycleSpriteA =>\n" +
     T*5 + "-- RC/VCBASE update in cycle 58; 6567R8 sprite 0 starts one cycle later.\n" +
     T*5 + "if (mode6567R8 = '1' and vicCycle = cycleSpriteBa2) or\n" +
     T*5 + "   (mode6567R8 = '0' and vicCycle = cycleSpriteA and sprite = 0) then\n",
     T*4 + "when cycleSpriteA =>\n" + T*5 + "if sprite = \"000\" then\n", None),
    ("F8", "NTSC", "revert: 6567R8 raster line starts after sprite 2 (one cycle late)",
     "cycleLast <= (vicCycle = cycleSpriteA) and (sprite = 3) when mode6567R8 = '1' else\n" +
     "             (vicCycle = cycleSpriteB) and (sprite = 2);",
     "cycleLast <= (vicCycle = cycleSpriteB) and (sprite = 2);", None),
    # --- single-line timing mutants ---
    ("T1", "PAL", "PAL raster lines 311 -> 310 (raster line end)",
     "rasterLines := 311; -- PAL", "rasterLines := 310; -- PAL", None),
    ("T2", "NTSC", "6567R8 raster lines 262 -> 261 (raster line end)",
     "rasterLines := 262; -- NTSC (R8", "rasterLines := 261; -- NTSC (R8", None),
    ("T3", "both", "cycleChar ends one cycle early (cycle constant 40 -> 39)",
     "if rasterX(9 downto 3) = \"0101000\" then", "if rasterX(9 downto 3) = \"0100111\" then", None),
    ("T4", "both", "badline BA released one cycle late (BA condition)",
     "if rasterX(9 downto 3) < \"0101001\"", "if rasterX(9 downto 3) < \"0101010\"", None),
    ("T5", "both", "sprite 1 BA one cycle late (BA condition)",
     "if MDMA(1) and (vicCycle = cycleSpriteBa2) then", "if MDMA(1) and (vicCycle = cycleSpriteBa3) then", None),
    ("T6", "both", "sprite 3 BA one sprite slot late (BA condition)",
     "if MDMA(3) and (vicCycle = cycleSpriteB) and (sprite = 1) then",
     "if MDMA(3) and (vicCycle = cycleSpriteB) and (sprite = 2) then", None),
    ("T7", "PAL", "PAL RC update at sprite 1 instead of sprite 0 (RC update)",
     "(mode6567R8 = '0' and vicCycle = cycleSpriteA and sprite = 0) then",
     "(mode6567R8 = '0' and vicCycle = cycleSpriteA and sprite = 1) then", None),
    ("T8", "NTSC", "6567R8 RC update one cycle late (RC update)",
     "if (mode6567R8 = '1' and vicCycle = cycleSpriteBa2) or",
     "if (mode6567R8 = '1' and vicCycle = cycleSpriteBa3) or", None),
    ("T9", "both", "idle state at RC = 6 instead of 7 (RC update)",
     T*6 + "if rowCounter = 7 then\n" + T*7 + "colRestart <= colCounter;",
     T*6 + "if rowCounter = 6 then\n" + T*7 + "colRestart <= colCounter;", None),
    ("T10", "both", "VC reload and RC reset one cycle late (cycle 15)",
     T*4 + "when cycleRefresh4 =>\n" + T*5 + "-- 2. In the first phase of cycle 14",
     T*4 + "when cycleRefresh5 =>\n" + T*5 + "-- 2. In the first phase of cycle 14", None),
    ("T11", "both", "line 0 starts in cycle 1 like every other line (raster line end)",
     "if (lastLineFlag and cycleLastDelay) or (not lastLineFlag and cycleLast) then\n" +
     T*5 + "rasterY <= rasterY_next;",
     "if cycleLast then\n" + T*5 + "rasterY <= rasterY_next;", None),
    ("T12", "both", "sprite DMA ends at MCBASE 60 instead of 63",
     "if MCBase_next(i) = 63 then", "if MCBase_next(i) = 60 then", None),
    ("T13", "NTSC", "6567R8 idle fetch in cycleCalcSprites masked by ECM (idle fetch address)",
     "(vicCycle = cycleIdle2 or vicCycle = cycleCalcSprites)) then",
     "(vicCycle = cycleIdle2)) then", None),
    ("T14", "both", "idle g-access in ECM reads $3DFF instead of $39FF (idle fetch address)",
     "vicAddrLoc(10 downto 9) <= \"00\";", "vicAddrLoc(10 downto 9) <= \"10\";", None),
]


def run_sh(vic, only, jobs):
    env = dict(os.environ, VIC=vic, JOBS=str(jobs))
    env.pop("KEEP", None)
    if only:
        env["ONLY"] = only
    else:
        env.pop("ONLY", None)
    p = subprocess.run(["bash", os.path.join(HERE, "run.sh")], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return p.returncode, p.stdout


def failing(out):
    """Scenario names that failed the VICE checks, and those with changed checksums."""
    vice = sorted(set(re.findall(r"^RESULT: FAIL (\w+)\.txt:", out, re.M)))
    vice += sorted(set(re.findall(r"^RESULT: FAIL (\w+): simulation did not finish", out, re.M)))
    gold = re.findall(r"^   (\w+)\s+(?:trace|pixels)(?: and pixels)? changed", out, re.M)
    return vice, gold


def main():
    args = sys.argv[1:]
    full = "--full" in args
    only = None
    if "--only" in args:
        only = set(args[args.index("--only") + 1].split(","))
    if "--list" in args:
        for m in MUTANTS:
            print("%-4s %-5s %s" % (m[0], m[1], m[2]))
        return 0
    jobs = int(os.environ.get("JOBS", "4"))
    src = open(VIC).read()
    t0 = time.time()
    rc, out = run_sh(VIC, None, jobs)
    if rc != 0 or not re.search(r"^RESULT: PASS", out, re.M):
        print(out[-2000:])
        print("RESULT: FAIL the unmutated VIC-II does not pass run.sh")
        return 1
    print("unmutated VIC-II: run.sh passes (%d s)" % (time.time() - t0), flush=True)
    tmp = tempfile.mkdtemp(prefix="tb_vic_mutants.")
    try:
        return run_mutants(src, tmp, only, full, jobs, t0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_mutants(src, tmp, only, full, jobs, t0):
    rows = []
    for (mid, target, desc, old, new, equiv) in MUTANTS:
        if only and mid not in only:
            continue
        n = src.count(old)
        if n != 1:
            rows.append((mid, target, desc, "INVALID", "pattern found %d times" % n, ""))
            print("%s: INVALID (pattern found %d times)" % (mid, n), flush=True)
            continue
        path = os.path.join(tmp, "vic_%s.vhd" % mid)
        with open(path, "w") as f:
            f.write(src.replace(old, new))
        t1 = time.time()
        stages = [None] if full else [STAGE1, " ".join(
            s for s in all_scenarios() if s not in STAGE1.split())]
        verdict, detail, by = "survived", "", ""
        for k, st in enumerate(stages):
            rc, out = run_sh(path, st, jobs)
            if "nvc analysis" in out:
                verdict, detail = "INVALID", "does not analyze"
                break
            if rc != 0:
                vice, gold = failing(out)
                if not (vice or gold):
                    verdict, detail = "INVALID", "run.sh failed without a failing check: " + \
                        (out.strip().splitlines() or ["no output"])[-1]
                    break
                verdict = "killed"
                names = sorted(set(vice) | set(gold))
                detail = "stage %d: %s%s" % (k + 1, " ".join(names[:6]), " ..." if len(names) > 6 else "")
                by = "+".join(x for x, y in (("VICE", vice), ("golden", gold)) if y)
                break
        if equiv and verdict == "survived":
            verdict = "equivalent"
            detail = equiv
        elif equiv:
            verdict = "UNEXPECTED " + verdict
        rows.append((mid, target, desc, verdict, detail, by))
        print("%s: %s (%d s) %s" % (mid, verdict, time.time() - t1, detail), flush=True)
    print()
    print("| ID | breaks | mutant | verdict | caught by | failing scenarios / reason |")
    print("| -- | ------ | ------ | ------- | --------- | -------------------------- |")
    for (mid, target, desc, verdict, detail, by) in rows:
        print("| %s | %s | %s | %s | %s | %s |" % (mid, target, desc, verdict, by or "-", detail))
    bad = [r[0] for r in rows if r[3] not in ("killed", "equivalent")]
    print("mutants: %d, killed %d, equivalent %d; runtime %d s" %
          (len(rows), sum(r[3] == "killed" for r in rows), sum(r[3] == "equivalent" for r in rows),
           time.time() - t0))
    if bad:
        print("RESULT: FAIL mutants not killed: %s" % " ".join(bad))
        return 1
    print("RESULT: PASS")
    return 0


def all_scenarios():
    names = []
    for std, chk in (("pal", 55), ("ntsc", 56)):
        names += ["%s_m%s" % (std, m) for m in ("00", "01", "06", "08", "80", "81", "ff")]
        names += ["%s_ecm" % std, "%s_wrapdma" % std]
        names += ["%s_late%d" % (std, chk + d) for d in (-2, -1, 0, 1, 2)]
        names += ["%s_latebad" % std]
    return names


if __name__ == "__main__":
    sys.exit(main())
