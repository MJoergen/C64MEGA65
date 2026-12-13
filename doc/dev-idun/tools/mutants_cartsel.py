#!/usr/bin/env python3
"""Mutants of the select rule of issue #259 (/ROML, /ROMH, /IO1, /IO2 asserted one tick after the address)
against the benches tb_cartsel and tb_cartquiet.

usage: mutants_cartsel.py [name ...]

Each mutant is CORE/vhdl/main.vhd with one small change in the pin registers cart_pin_*_n_q of
cart_output_pipeline_proc, in their declarations or in the pin assignments of handle_hardware_expansion_proc
(text substitutions; a substitution that no longer finds its text stops the run). Both benches run on every
mutant: CORE/vhdl/test/tb_cartsel/run.sh with the scenarios q4 q7 q8 and CORE/vhdl/test/tb_cartquiet/run.sh
with q4 q7 q8; a bench that passes a mutant there runs it again with q2 (resets at every tick,
about two minutes per bench on an idle machine). A mutant must fail both benches. Prints one line per
mutant and bench with the scenarios that rejected it and the first failing check, and "survivors: none" at
the end; exit status 0 only if no mutant other than the documented equivalents below passes a bench.

Equivalent mutants (EQUIV): ungated_roml, ungated_io1 and ungated_io2 (the pin register of /ROML, /IO1 or
/IO2 outside the quiet gate). The gated cart_out_*_n_q holds '1' from the second tick of a quiet window on,
so such a pin register can differ from the gated one only in the first tick of the window, where it takes
the combinational decode of tick 0 ORed with cart_out_*_n_q. cart_quiet changes only at the edge into
tick 0 (it samples reset_core_n at the PHI2 fall; the core never pauses), so that first tick is always
tick 1, and in tick 0 the core's cpuHasBus is '0' (fpga64_sid_iec.vhd: cleared at the edge after
CYCLE_CPUF); fpga64_buslogic.vhd sets cs_romL, cs_ioE and cs_ioF only while cpuHasBus is '1', also for the
address of a /DMA master (it reaches the decoder through cpuAddr). So the decode of tick 0 is never /ROML,
/IO1 or /IO2 and the mutated register equals the gated one in every tick. /ROMH differs: the VIC-II decodes
Ultimax ROMH in tick 0, and ungated_romh is rejected. The runner still runs the three and reports them as
EQUIVALENT when they pass, and as a finding when a bench rejects them.

Environment: GHDL (default /usr/local/bin/ghdl), JOBS (mutants in parallel, default 1), SIMJOBS
(simulations in parallel per bench run, default 2), TMPDIR. Nothing in the repository is changed.
"""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
BENCHES = {
    "cartsel":   (os.path.join(REPO, "CORE/vhdl/test/tb_cartsel/run.sh"), "q4 q7 q8"),
    "cartquiet": (os.path.join(REPO, "CORE/vhdl/test/tb_cartquiet/run.sh"), "q4 q7 q8"),
}
JOBS = int(os.environ.get("JOBS", "1"))
SIMJOBS = os.environ.get("SIMJOBS", "2")

SELS = ("roml", "romh", "io1", "io2")
OTHER = {"roml": "romh", "romh": "roml", "io1": "io2", "io2": "io1"}


def pad(x):
    return " " * (9 - len(x))


def sp(x):           # the alignment of the names with three letters
    return " " if len(x) == 3 else ""


def rule(x):        # the pin register line of cart_output_pipeline_proc
    return f"        cart_pin_{x}_n_q{sp(x)} <= cart_out_{x}_n{sp(x)} or cart_out_{x}_n_q;"


def quiet(x):       # the pin register line of the quiet branch
    return f"        cart_pin_{x}_n_q{sp(x)} <= '1';\n"


def pin(x):         # the pin assignment of handle_hardware_expansion_proc
    return f"      cart_{x}_o{pad(x)}<= cart_pin_{x}_n_q;\n"


def decl(x):
    return f"  signal   cart_pin_{x}_n_q{sp(x)} : std_logic := '1';"


PIPE_END = "      cart_out_d_q      <= c64_ram_data_o;\n"
DECL_ANCHOR = "  signal   cart_out_d_q      : unsigned( 7 downto 0); -- held copy of the C64's outgoing write byte\n"
ADDR_PIN = "      cart_a_o        <= cart_out_a_q;      -- Ultimax override is baked in via cart_out_a\n"
RW_PIN = "      cart_rw_o       <= cart_out_rw_q;\n"
EXTRA_DECL = DECL_ANCHOR + "  signal   mut_a_q  : unsigned(15 downto 0) := (others => '0');\n  signal   mut_rw_q : std_logic := '1';\n" + \
             "".join(f"  signal   mut_{x}_qq : std_logic := '1';\n" for x in SELS)

# name: (what the mutant does, [(text in main.vhd, its replacement)])
M = {}
for x in SELS:
    M[f"nodelay_{x}"] = (f"/{x.upper()} without the delay (pin register = live decode)",
                         [(rule(x), f"        cart_pin_{x}_n_q{sp(x)} <= cart_out_{x}_n;")])
    M[f"and_{x}"] = (f"/{x.upper()}: OR replaced by AND (asserted as before, released one tick late)",
                     [(rule(x), rule(x).replace(" or ", " and "))])
    M[f"oldpin_{x}"] = (f"/{x.upper()} pin driven from cart_out_{x}_n_q again",
                        [(pin(x), pin(x).replace(f"cart_pin_{x}_n_q", f"cart_out_{x}_n_q"))])
    M[f"ungated_{x}"] = (f"/{x.upper()} pin register outside the quiet gate (the rule also in reset)",
                         [(quiet(x), rule(x) + "\n")])
    M[f"init_{x}"] = (f"/{x.upper()} pin register starts as '0'",
                      [(decl(x), decl(x).replace(":= '1'", ":= '0'"))])
    M[f"other_{x}"] = (f"/{x.upper()}: the OR taken with the register of /{OTHER[x].upper()}",
                       [(rule(x), rule(x).replace(f"cart_out_{x}_n_q;", f"cart_out_{OTHER[x]}_n_q;"))])
    M[f"regonly_{x}"] = (f"/{x.upper()} pin register fed from the registered copy only (asserted and released one tick late)",
                         [(rule(x), f"        cart_pin_{x}_n_q{sp(x)} <= cart_out_{x}_n_q;")])
M["holdq"] = ("pin registers hold their value in reset instead of going quiet",
              [(quiet(x), "") for x in SELS])
M["addrlate"] = ("address and R/W delayed by one tick as well (they switch with the selects again)",
                 [(DECL_ANCHOR, EXTRA_DECL), (PIPE_END, PIPE_END + "      mut_a_q  <= cart_out_a_q;\n      mut_rw_q <= cart_out_rw_q;\n"),
                  (ADDR_PIN, ADDR_PIN.replace("cart_out_a_q;", "mut_a_q;")), (RW_PIN, RW_PIN.replace("cart_out_rw_q;", "mut_rw_q;"))])
M["rwonly"] = ("the delay applied to R/W only: selects as on the base, R/W one tick late",
               [(DECL_ANCHOR, EXTRA_DECL), (PIPE_END, PIPE_END + "      mut_rw_q <= cart_out_rw_q;\n"),
                (RW_PIN, RW_PIN.replace("cart_out_rw_q;", "mut_rw_q;"))] +
               [(pin(x), pin(x).replace(f"cart_pin_{x}_n_q", f"cart_out_{x}_n_q")) for x in SELS])
M["twoticks"] = ("two ticks of delay on all four selects",
                 [(DECL_ANCHOR, EXTRA_DECL), (PIPE_END, PIPE_END + "".join(f"      mut_{x}_qq <= cart_out_{x}_n_q;\n" for x in SELS))] +
                 [(rule(x), rule(x).replace(f"cart_out_{x}_n_q;", f"cart_out_{x}_n_q or mut_{x}_qq;")) for x in SELS])


def run(bench, mv, d, runs):
    script = BENCHES[bench][0]
    env = dict(os.environ, MAIN=mv, JOBS=SIMJOBS, RUNS=runs, TMPDIR=d)
    r = subprocess.run(["bash", script], capture_output=True, text=True, env=env)
    out = r.stdout + r.stderr
    fails = [l for l in out.splitlines() if l.startswith("FAIL:") or "RESULT: FAIL" in l]
    return ("RESULT: PASS" in out), fails, out


def one(n, src, work):
    desc, subs = M[n]
    s = src
    for old, new in subs:
        if s.count(old) != 1:
            return n, None, [f"the text to replace occurs {s.count(old)} times in main.vhd: {old[:80]!r}"]
        s = s.replace(old, new)
    d = os.path.join(work, n)
    os.makedirs(d)
    mv = os.path.join(d, "main_mut.vhd")
    open(mv, "w").write(s)
    lines, killed_all = [], True
    for b, (_, quick) in BENCHES.items():
        ok, fails, out = run(b, mv, d, quick)
        stage = quick
        if ok:
            ok, fails, out = run(b, mv, d, "q2")
            stage = "q2"
        if ok:
            killed_all = False
            lines.append(f"{b:9s} SURVIVES  ({desc})")
        else:
            first = next((f for f in fails if f.startswith("FAIL:")), fails[0] if fails else out.strip()[-200:])
            rejected = " ".join(m.group(1) for m in re.finditer(r"RESULT: FAIL(.*)", out)).strip() or "?"
            lines.append(f"{b:9s} killed by {stage}: {rejected}; first: {first[:120]}")
    return n, killed_all, lines + [f"{'':9s} ({desc})"]


EQUIV = {"ungated_roml", "ungated_io1", "ungated_io2"}


def main():
    names = sys.argv[1:] or list(M)
    unknown = [n for n in names if n not in M]
    if unknown:
        sys.exit("unknown mutant: " + " ".join(unknown) + "; known: " + " ".join(M))
    src = open(os.path.join(REPO, "CORE/vhdl/main.vhd")).read()
    work = tempfile.mkdtemp(prefix="mutants_cartsel.")
    surv = []
    try:
        with ThreadPoolExecutor(max_workers=JOBS) as ex:
            for n, killed, lines in ex.map(lambda x: one(x, src, work), names):
                for k, ln in enumerate(lines):
                    print(f"{n if k == 0 else '':12s} {ln}", flush=True)
                if n in EQUIV:
                    if killed is None:
                        surv.append(n)
                    elif any("killed by" in ln for ln in lines):
                        print(f"{'':12s} rejected although documented as equivalent: check the argument in the header", flush=True)
                    else:
                        print(f"{'':12s} EQUIVALENT (see the header)", flush=True)
                elif killed is not True:
                    surv.append(n)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("survivors:", " ".join(surv) if surv else "none", "(documented equivalents:", " ".join(sorted(EQUIV)) + ")")
    sys.exit(1 if surv else 0)


main()
