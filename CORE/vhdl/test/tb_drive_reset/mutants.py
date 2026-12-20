#!/usr/bin/env python3
"""Mutants of the hard reset for the drives (GitHub issue #275) against tb_drive_reset.

    mutants.py [--keep] [name ...]

Each mutant is one exact text replacement in a copy of CORE/vhdl/main.vhd or CORE/vhdl/mega65.vhd
(the working tree is not touched). run.sh quick runs against the copy (MAIN_VHD, MEGA65_VHD) and
must fail. The unchanged files run first and must pass. One line per mutant: "killed by" with the
parts of run.sh that failed and the first error, or "SURVIVED". A text that is not found exactly
once stops the runner: the mutant needs an update. Each mutant works in a temporary folder that is
removed afterwards; --keep keeps the folders (with run.log) and prints their paths.
Environment: JOBS (mutants in parallel, default 2), RUN_JOBS (simulations of each run of run.sh,
default 3), GHDL, NVC.
Ends with "RESULT: PASS" (exit status 0) or "RESULT: FAIL" (exit status 1). About 4 minutes with
JOBS=3 and RUN_JOBS=2.

done by sy2002 in 2026 and licensed under GPL v3
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
MAIN = os.path.join(REPO, "CORE/vhdl/main.vhd")
MEGA = os.path.join(REPO, "CORE/vhdl/mega65.vhd")
JOBS = int(os.environ.get("JOBS", "2"))
RUN_JOBS = os.environ.get("RUN_JOBS", "3")

DHR_IF = """      if drive_hard_reset_i = '1' then
        drive_hard_reset <= '1';
      elsif hard_reset_n = '1' then
        drive_hard_reset <= '0';
      end if;"""
RHC = "reset_hard_core_i  => (not hard_reset_n) and drive_hard_reset,"
DHR_WIRE = "drive_hard_reset_i     => main_reset_m2m_i,"

# name: (file, old text, new text)
MUTANTS = {
    # the actual of reset_hard_core_i in vdrives_inst
    "old_wiring":      (MAIN, RHC, "reset_hard_core_i  => not hard_reset_n,"),
    "dhr_alone":       (MAIN, RHC, "reset_hard_core_i  => drive_hard_reset,"),
    "or_not_and":      (MAIN, RHC, "reset_hard_core_i  => (not hard_reset_n) or drive_hard_reset,"),
    "raw_input":       (MAIN, RHC, "reset_hard_core_i  => (not hard_reset_n) and drive_hard_reset_i,"),
    "only_in_reset":   (MAIN, RHC, "reset_hard_core_i  => (not hard_reset_n) and drive_hard_reset and not reset_core_n,"),
    # drive_hard_reset_proc
    "set_by_reset_hard": (MAIN, DHR_IF, DHR_IF.replace("if drive_hard_reset_i = '1' then", "if reset_hard_i = '1' then")),
    "no_clear":        (MAIN, DHR_IF, DHR_IF.replace("elsif hard_reset_n = '1' then", "elsif false then")),
    "clear_inverted":  (MAIN, DHR_IF, DHR_IF.replace("elsif hard_reset_n = '1' then", "elsif hard_reset_n = '0' then")),
    "clear_on_core":   (MAIN, DHR_IF, DHR_IF.replace("elsif hard_reset_n = '1' then", "elsif reset_core_n = '1' then")),
    "clear_when_low":  (MAIN, DHR_IF, DHR_IF.replace("elsif hard_reset_n = '1' then", "else")),
    "clear_at_last_prg": (MAIN, DHR_IF, DHR_IF.replace("elsif hard_reset_n = '1' then",
                          "elsif hard_reset_n = '1' or (hard_rst_counter = 0 and reset_hard_i = '1') then")),
    "clear_at_counter0": (MAIN, DHR_IF, DHR_IF.replace("elsif hard_reset_n = '1' then",
                          "elsif hard_reset_n = '1' or hard_rst_counter = 0 then")),
    "priority_swapped": (MAIN, DHR_IF, """      if hard_reset_n = '1' then
        drive_hard_reset <= '0';
      elsif drive_hard_reset_i = '1' then
        drive_hard_reset <= '1';
      end if;"""),
    "power_on_one":    (MAIN, "signal   drive_hard_reset : std_logic                            := '0';",
                              "signal   drive_hard_reset : std_logic                            := '1';"),
    "wrong_clock":     (MAIN, """  drive_hard_reset_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then""", """  drive_hard_reset_proc : process (c64_clk_sd_i)
  begin
    if rising_edge(c64_clk_sd_i) then"""),
    # the reset logic around it
    "prg_dropped_when_dirty": (MAIN, "reset_core_int_n <= prevent_reset and (not reset_hard_i);",
                                     "reset_core_int_n <= prevent_reset and (not drive_hard_reset_i);"),
    "prg_no_window":   (MAIN, """        if reset_hard_i = '1' then
          hard_rst_counter <= C_HARD_RST_DELAY;""", """        if drive_hard_reset_i = '1' then
          hard_rst_counter <= C_HARD_RST_DELAY;"""),
    "unmount_always":  (MAIN, "unmount_on_reset_i => drive_unmount_i,", "unmount_on_reset_i => (others => '1'),"),
    "reset_core_int":  (MAIN, "reset_core_i     => not reset_core_n,", "reset_core_i     => not reset_core_int_n,"),
    # the wiring in mega65.vhd
    "mega_or_prg":     (MEGA, DHR_WIRE, "drive_hard_reset_i     => main_reset_m2m_i or main_reset_from_prgloader,"),
    "mega_zero":       (MEGA, DHR_WIRE, "drive_hard_reset_i     => '0',"),
    "mega_one":        (MEGA, DHR_WIRE, "drive_hard_reset_i     => '1',"),
    "mega_core_rail":  (MEGA, DHR_WIRE, "drive_hard_reset_i     => main_reset_core_i,"),
    "mega_hard_no_prg": (MEGA, "reset_hard_i           => main_reset_m2m_i or main_reset_from_prgloader,",
                               "reset_hard_i           => main_reset_m2m_i,"),
}


# Mutants that cannot change the behavior: they run, and a pass is not counted as a survivor
EQUIVALENT = {
    "power_on_one": "hard_reset_n powers on as '1', so the first clock edge sets drive_hard_reset to "
                    "drive_hard_reset_i or clears it, and before that edge reset_hard_core_i is "
                    "masked by hard_reset_n; the power-on value of drive_hard_reset is never visible",
}


def run_quick(main, mega):
    env = dict(os.environ, MAIN_VHD=main, MEGA65_VHD=mega, JOBS=RUN_JOBS)
    r = subprocess.run(["bash", os.path.join(HERE, "run.sh"), "quick"], env=env, capture_output=True,
                       text=True, timeout=1800)
    return r.stdout + r.stderr


def verdict(out):
    m = re.search(r"^RESULT: (PASS|FAIL.*)$", out, re.M)
    if not m:
        return "NO RESULT", ""
    lines = [l.strip() for l in out.splitlines()]
    first = next((l for l in lines if "TB_ERROR" in l), "") or \
            next((l for l in lines if l.startswith("i_main:") and "(expected" in l), "") or \
            next((l for l in lines if l.startswith(">")), "")
    first = re.sub(r"^.*?TB_ERROR", "TB_ERROR", first)
    return m.group(1), first[:150]


KEEP = False


def one(name):
    path, old, new = MUTANTS[name]
    src = open(path).read()
    if src.count(old) != 1:
        return name, "PATTERN", f"text found {src.count(old)} times (expected once)"
    d = tempfile.mkdtemp(prefix=f"tb_drive_reset_mut_{name}_")
    dst = os.path.join(d, os.path.basename(path))
    open(dst, "w").write(src.replace(old, new))
    main = dst if path == MAIN else MAIN
    mega = dst if path == MEGA else MEGA
    try:
        out = run_quick(main, mega)
        open(os.path.join(d, "run.log"), "w").write(out)
        res, first = verdict(out)
    finally:
        if not KEEP:
            shutil.rmtree(d, ignore_errors=True)
    if KEEP:
        first += f" [kept: {d}]"
    return name, res, first


def main():
    global KEEP
    args = sys.argv[1:]
    if "--keep" in args:
        KEEP = True
        args = [a for a in args if a != "--keep"]
    names = args or list(MUTANTS)
    for n in names:
        if n not in MUTANTS:
            sys.exit(f"unknown mutant {n}; known: {' '.join(MUTANTS)}")
    print("original: ", end="", flush=True)
    res, first = verdict(run_quick(MAIN, MEGA))
    print(res)
    if res != "PASS":
        print(f"  {first}")
        print("RESULT: FAIL (the original files do not pass)")
        sys.exit(1)
    survivors, broken = [], []
    with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as ex:
        for name, res, first in ex.map(one, names):
            if res == "PATTERN":
                print(f"{name:24s} PATTERN: {first}")
                broken.append(name)
            elif res.startswith("FAIL"):
                parts = res[len("FAIL:"):].strip()
                print(f"{name:24s} killed by {parts}; {first}")
            elif res == "PASS" and name in EQUIVALENT:
                print(f"{name:24s} EQUIVALENT: {EQUIVALENT[name]}")
            else:
                print(f"{name:24s} SURVIVED ({res})")
                survivors.append(name)
    eq = [n for n in names if n in EQUIVALENT]
    print(f"survivors: {' '.join(survivors) if survivors else 'none'}" +
          (f" (documented equivalents: {' '.join(eq)})" if eq else ""))
    if survivors or broken:
        print("RESULT: FAIL")
        sys.exit(1)
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
