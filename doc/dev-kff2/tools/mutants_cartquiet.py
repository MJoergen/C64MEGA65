#!/usr/bin/env python3
"""Mutants of the quiet Expansion Port in reset (issue #233) against the bench tb_cartquiet.

usage: mutants_cartquiet.py [name ...]

Each mutant is CORE/vhdl/main.vhd with one small change in cart_quiet_proc, in the gated registers of
cart_output_pipeline_proc (including the pin registers of the select rule of issue #259, cart_pin_*_n_q)
or in the data-bus release of handle_hardware_expansion_proc (text
substitutions; a substitution that no longer finds its text stops the run). The bench
CORE/vhdl/test/tb_cartquiet/run.sh runs on every mutant, first with the short scenarios q4 q5 q6
q5r3 q7; a mutant that passes them is run again with q2 (about five minutes on an idle machine). A
mutant must fail the bench. Prints one line per mutant with the scenarios that rejected it and the
first failing check, and "survivors: none" at the end; exit status 0 only if no mutant other than the
documented equivalents below passes.

Equivalent mutants (EQUIV): pinroml, pinio1 and pinio2 (the pin register of /ROML, /IO1 or /IO2 of the
select rule of issue #259 not gated). The gated cart_out_*_n_q holds '1' from the second tick of a quiet
window on, so such a pin register can differ from the gated one only in the first tick of the window,
where it takes the combinational decode of tick 0 ORed with cart_out_*_n_q. cart_quiet changes only at
the edge into tick 0, so that first tick is always tick 1, and in tick 0 the core's cpuHasBus is '0'
(fpga64_sid_iec.vhd); fpga64_buslogic.vhd sets cs_romL, cs_ioE and cs_ioF only while cpuHasBus is '1',
also for the address of a /DMA master. So the decode of tick 0 is never /ROML, /IO1 or /IO2, and the
mutated register equals the gated one in every tick. /ROMH differs (the VIC-II decodes Ultimax ROMH in
tick 0): pinromh is rejected.

Environment: GHDL (default /usr/local/bin/ghdl), JOBS (mutants in parallel, default 3), SIMJOBS
(simulations in parallel per mutant, default 2), TMPDIR. Nothing in the repository is changed.
"""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
RUN = os.path.join(REPO, "CORE/vhdl/test/tb_cartquiet/run.sh")
JOBS = int(os.environ.get("JOBS", "3"))
SIMJOBS = os.environ.get("SIMJOBS", "2")

SAMPLE = "      if core_phi2 = '0' and cart_phi2_q = '1' then\n        cart_quiet <= not reset_core_n;\n      end if;"
GATE = "      if cart_quiet = '1' then\n        cart_out_a_q      <= (others => '0');"
OVR = "      elsif cart_quiet_q = '1' then\n        -- The C64 is in reset"

# name: (what the mutant does, [(text in main.vhd, its replacement)])
M = {
 "lategate":  ("registers gated with cart_quiet_q: the window one tick late",
               [(GATE, GATE.replace("cart_quiet = '1'", "cart_quiet_q = '1'"))]),
 "phirise":   ("reset sampled at the PHI2 rise instead of the PHI2 fall",
               [(SAMPLE, SAMPLE.replace("core_phi2 = '0' and cart_phi2_q = '1'", "core_phi2 = '1' and cart_phi2_q = '0'"))]),
 "noalign":   ("reset sampled in every tick, not once per cycle",
               [(SAMPLE, SAMPLE.replace("core_phi2 = '0' and cart_phi2_q = '1'", "true"))]),
 "intonly":   ("only the core's own resets, not a cartridge holding /RESET",
               [(SAMPLE, SAMPLE.replace("not reset_core_n", "not reset_core_int_n"))]),
 "hwonly":    ("quiet state frozen while \"Simulate cartridge\" is selected",
               [(SAMPLE, SAMPLE.replace("cart_phi2_q = '1' then", "cart_phi2_q = '1' and c64_exp_port_mode_i(C_SIM_CRT) = '0' then"))]),
 "simclear":  ("quiet state cleared while \"Simulate cartridge\" is selected",
               [(SAMPLE, SAMPLE.replace("cart_quiet <= not reset_core_n;", "cart_quiet <= not reset_core_n and not c64_exp_port_mode_i(C_SIM_CRT);"))]),
 "addrhold":  ("address held at the last CPU address instead of $0000",
               [("        cart_out_a_q      <= (others => '0');\n", "")]),
 "addrlive":  ("address not gated",
               [("        cart_out_a_q      <= (others => '0');\n", "        cart_out_a_q      <= cart_out_a;\n")]),
 "roml":      ("/ROML not gated",
               [("        cart_out_roml_n_q <= '1';\n", "        cart_out_roml_n_q <= cart_out_roml_n;\n")]),
 "romh":      ("/ROMH not gated",
               [("        cart_out_romh_n_q <= '1';\n", "        cart_out_romh_n_q <= cart_out_romh_n;\n")]),
 "io1":       ("/IO1 not gated",
               [("        cart_out_io1_n_q  <= '1';\n", "        cart_out_io1_n_q  <= cart_out_io1_n;\n")]),
 "io2":       ("/IO2 not gated",
               [("        cart_out_io2_n_q  <= '1';\n", "        cart_out_io2_n_q  <= cart_out_io2_n;\n")]),
 "rw":        ("R/W not gated",
               [("        cart_out_rw_q     <= '1';\n        cart_pin_roml_n_q <= '1';", "        cart_out_rw_q     <= not c64_ram_we;\n        cart_pin_roml_n_q <= '1';")]),
 "nodata":    ("data bus not released in reset",
               [(OVR, OVR.replace("elsif cart_quiet_q = '1' then", "elsif false then"))]),
 "dataearly": ("data bus released one tick early (with cart_quiet)",
               [(OVR, OVR.replace("elsif cart_quiet_q = '1' then", "elsif cart_quiet = '1' then"))]),
 "datadma":   ("data bus release placed in front of the /DMA branch",
               [("      if cart_in_dma_n_q = '0' then\n        -- When changing to DMA mode",
                 "      if cart_quiet_q = '1' then\n        cart_data_oe_o <= '0';\n      elsif cart_in_dma_n_q = '0' then\n        -- When changing to DMA mode")]),
 "init0":     ("cart_quiet starts as '0'",
               [("  signal   cart_quiet        : std_logic := '1';", "  signal   cart_quiet        : std_logic := '0';")]),
 "initsel":   ("/ROMH register starts as '0'",
               [("  signal   cart_out_romh_n_q : std_logic := '1';", "  signal   cart_out_romh_n_q : std_logic := '0';")]),
 "dmagate":   ("registers not gated while /DMA is low",
               [(GATE, GATE.replace("cart_quiet = '1'", "cart_quiet = '1' and cart_in_dma_n_q = '1'"))]),
 # the pin registers of the select rule (issue #259): the selects reach the pins through them
 "pinroml":   ("/ROML pin register not gated (the select rule also in reset)",
               [("        cart_pin_roml_n_q <= '1';\n", "        cart_pin_roml_n_q <= cart_out_roml_n or cart_out_roml_n_q;\n")]),
 "pinromh":   ("/ROMH pin register not gated (the select rule also in reset)",
               [("        cart_pin_romh_n_q <= '1';\n", "        cart_pin_romh_n_q <= cart_out_romh_n or cart_out_romh_n_q;\n")]),
 "pinio1":    ("/IO1 pin register not gated (the select rule also in reset)",
               [("        cart_pin_io1_n_q  <= '1';\n", "        cart_pin_io1_n_q  <= cart_out_io1_n  or cart_out_io1_n_q;\n")]),
 "pinio2":    ("/IO2 pin register not gated (the select rule also in reset)",
               [("        cart_pin_io2_n_q  <= '1';\n", "        cart_pin_io2_n_q  <= cart_out_io2_n  or cart_out_io2_n_q;\n")]),
 "pinhold":   ("pin registers hold their value in reset instead of going quiet",
               [("        cart_pin_roml_n_q <= '1';\n        cart_pin_romh_n_q <= '1';\n        cart_pin_io1_n_q  <= '1';\n        cart_pin_io2_n_q  <= '1';\n", "")]),
 "pininit":   ("/ROMH pin register starts as '0'",
               [("  signal   cart_pin_romh_n_q : std_logic := '1';", "  signal   cart_pin_romh_n_q : std_logic := '0';")]),
}


def run(mv, d, runs):
    env = dict(os.environ, MAIN=mv, JOBS=SIMJOBS, RUNS=runs, TMPDIR=d)
    r = subprocess.run(["bash", RUN], capture_output=True, text=True, env=env)
    out = r.stdout + r.stderr
    fails = [l for l in out.splitlines() if l.startswith("FAIL:") or "RESULT: FAIL" in l or "never saw" in l]
    return ("RESULT: PASS" in out), fails, out


def one(n, src, work):
    desc, subs = M[n]
    s = src
    for old, new in subs:
        if s.count(old) != 1:
            return n, None, f"the text to replace occurs {s.count(old)} times in main.vhd: {old[:80]!r}"
        s = s.replace(old, new)
    d = os.path.join(work, n)
    os.makedirs(d)
    mv = os.path.join(d, "main_mut.vhd")
    open(mv, "w").write(s)
    ok, fails, out = run(mv, d, "q4 q5 q6 q5r3 q7")
    stage = "q4 q5 q6 q5r3 q7"
    if ok:
        ok, fails, out = run(mv, d, "q2")
        stage = "q2"
    if ok:
        return n, False, f"SURVIVES  ({desc})"
    first = next((f for f in fails if f.startswith("FAIL:")), fails[0] if fails else out.strip()[-200:])
    rejected = " ".join(m.group(1) for m in re.finditer(r"RESULT: FAIL(.*)", out)).strip() or "?"
    return n, True, f"killed by {stage}: {rejected}; first: {first[:110]}  ({desc})"


EQUIV = {"pinroml", "pinio1", "pinio2"}


def main():
    names = sys.argv[1:] or list(M)
    unknown = [n for n in names if n not in M]
    if unknown:
        sys.exit("unknown mutant: " + " ".join(unknown) + "; known: " + " ".join(M))
    src = open(os.path.join(REPO, "CORE/vhdl/main.vhd")).read()
    work = tempfile.mkdtemp(prefix="mutants_cartquiet.")
    surv = []
    try:
        with ThreadPoolExecutor(max_workers=JOBS) as ex:
            for n, killed, msg in ex.map(lambda x: one(x, src, work), names):
                print(f"{n:10s} {msg}", flush=True)
                if n in EQUIV and killed is False:
                    print(f"{'':10s} EQUIVALENT (see the header)", flush=True)
                elif n in EQUIV and killed is True:
                    print(f"{'':10s} rejected although documented as equivalent: check the argument in the header", flush=True)
                elif killed is not True:
                    surv.append(n)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("survivors:", " ".join(surv) if surv else "none", "(documented equivalents:", " ".join(sorted(EQUIV)) + ")")
    sys.exit(1 if surv else 0)


main()
