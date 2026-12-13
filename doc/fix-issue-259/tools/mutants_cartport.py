#!/usr/bin/env python3
"""Mutants of the port logic of WIP-V6-A24X3 against the bench tb_cartport (issue #259).

usage: mutants_cartport.py [name ...]

Each mutant is CORE/vhdl/main.vhd with one small change in the logic that senses R/W in the second
BA-low cycle after a swap's write, or in the hand-over of the control lines at the start of a DMA
(text substitutions; a substitution that no longer finds its text stops the run). The bench
CORE/vhdl/test/tb_cartport is generated from every mutant and has to fail. Prints one line per
mutant with the number of failing checks and the first of them, and "survivors: none" at the end;
exit status 0 only if no mutant passes the bench. Without names all mutants run (about two minutes).

Environment: GHDL (default /usr/local/bin/ghdl), TMPDIR. Nothing in the repository is changed.
"""
import os, shutil, subprocess, sys, tempfile

GHDL = os.environ.get("GHDL", "/usr/local/bin/ghdl")
FLAGS = ["--std=08", "-frelaxed"]
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))

# name: (what the mutant does, [(text in main.vhd, its replacement)])
M = {
 "nosense":  ("no sensing: second grace cycle after a swap's write served as a read (WIP-V6-A24X2)",
              [("if core_dma_grace_sw = '1' and core_dma_grace_cnt = 0 then", "if false then")]),
 "ticks1":   ("transceiver released for one tick only",
              [("constant C_CART_DMA_SENSE_TICKS : natural := 2;", "constant C_CART_DMA_SENSE_TICKS : natural := 1;")]),
 "ticks3":   ("transceiver released for three ticks",
              [("constant C_CART_DMA_SENSE_TICKS : natural := 2;", "constant C_CART_DMA_SENSE_TICKS : natural := 3;")]),
 "tick24":   ("release one tick later",
              [("constant C_CART_DMA_SENSE_TICK  : natural := 23;", "constant C_CART_DMA_SENSE_TICK  : natural := 24;")]),
 "tick22":   ("release one tick earlier",
              [("constant C_CART_DMA_SENSE_TICK  : natural := 23;", "constant C_CART_DMA_SENSE_TICK  : natural := 22;")]),
 "relcmp":   ("release flag set one tick late",
              [("if cart_phi_low_cnt = C_CART_DMA_SENSE_TICK - 1 then", "if cart_phi_low_cnt = C_CART_DMA_SENSE_TICK then")]),
 "wrkeep":   ("found write not forgotten at the start of the next grace",
              [("          core_dma_sense_wr    <= '0';\n          core_dma_sense_rd    <= '0';\n          core_dma_grace_armed <= '0';",
                "          core_dma_sense_rd    <= '0';\n          core_dma_grace_armed <= '0';")]),
 "rdkeep":   ("found read not forgotten at the start of the next grace",
              [("          core_dma_sense_wr    <= '0';\n          core_dma_sense_rd    <= '0';\n          core_dma_grace_armed <= '0';",
                "          core_dma_sense_wr    <= '0';\n          core_dma_grace_armed <= '0';")]),
 "deckeep":  ("decision flag not cleared with the sensed cycle",
              [("              end if;\n              core_dma_sense_dec <= '0';\n            else", "              end if;\n            else")]),
 "rwhigh":   ("R/W driven high after the decision, whatever was read",
              [("                cart_rw_o   <= cart_in_rw_q;", "                cart_rw_o   <= '1';")]),
 "nowe":     ("found write not passed to the core",
              [("                core_dma_we <= not cart_in_rw_q;", "                null;")]),
 "doe1":     ("data bus driven in the sensed cycle",
              [("              cart_data_oe_o <= core_dma_sense_rd;", "              cart_data_oe_o <= '1';")]),
 "doe0":     ("held read never gets its data in the sensed cycle",
              [("              cart_data_oe_o <= core_dma_sense_rd;", "              cart_data_oe_o <= '0';")]),
 "norel":    ("transceiver never released",
              [("              cart_ctrl_oe_o <= not core_dma_sense_rel;", "              null;")]),
 "sw_any":   ("sensing after every write, also a fetch's",
              [("core_dma_grace_sw    <= core_dma_last_we and core_dma_prev_valid and not core_dma_prev_we;",
                "core_dma_grace_sw    <= core_dma_last_we;")]),
 "sw_rd":    ("sensing after every grace, also a read's",
              [("core_dma_grace_sw    <= core_dma_last_we and core_dma_prev_valid and not core_dma_prev_we;",
                "core_dma_grace_sw    <= '1';")]),
 "cnt_any":  ("sensing in the third grace cycle too",
              [("if core_dma_grace_sw = '1' and core_dma_grace_cnt = 0 then", "if core_dma_grace_sw = '1' then")]),
 "noend":    ("a found write does not end the grace",
              [("if core_dma_grace_rd = '1' and core_dma_sense_wr = '0' and core_dma_grace_cnt < C_CART_DMA_GRACE_RD_CYCLES - 1 then",
                "if core_dma_grace_rd = '1' and core_dma_grace_cnt < C_CART_DMA_GRACE_RD_CYCLES - 1 then")]),
 "hist":     ("history after a found write: write after write",
              [("            if core_dma_sense_wr = '1' then\n              core_dma_prev_we    <= '0';",
                "            if core_dma_sense_wr = '1' then\n              core_dma_prev_we    <= '1';")]),
 "histrd":   ("history after a found write as after a read grace",
              [("            if core_dma_sense_wr = '1' then\n", "            if false then\n")]),
 "dmaclr":   ("sense state not cleared when /DMA goes high",
              [("        core_dma_sense_cyc   <= '0';\n        core_dma_sense_rel   <= '0';\n        core_dma_sense_dec   <= '0';\n        core_dma_sense_wr    <= '0';\n        core_dma_sense_rd    <= '0';\n        core_dma_grace_armed <= '0';",
                "        core_dma_grace_armed <= '0';")]),
 "aftclr":   ("sense flags not cleared after the grace",
              [("          core_dma_sense_cyc <= '0';\n          core_dma_sense_rel <= '0';\n          core_dma_sense_dec <= '0';\n        end if;",
                "          null;\n        end if;")]),
 "decaft":   ("decision flag not cleared one tick after the grace",
              [("          core_dma_sense_cyc <= '0';\n          core_dma_sense_rel <= '0';\n          core_dma_sense_dec <= '0';\n        end if;",
                "          core_dma_sense_cyc <= '0';\n          core_dma_sense_rel <= '0';\n        end if;")]),
 "decdma":   ("decision flag not cleared when /DMA goes high",
              [("        core_dma_sense_rel   <= '0';\n        core_dma_sense_dec   <= '0';\n        core_dma_sense_wr    <= '0';",
                "        core_dma_sense_rel   <= '0';\n        core_dma_sense_wr    <= '0';")]),
 "noprime":  ("no hand-over at the start of a DMA (WIP-V6-A24X2)",
              [("        cart_ba_recharge     <= '1';\n        cart_ba_drive_high   <= core_ba;",
                "        cart_ba_recharge     <= '0';\n        cart_ba_drive_high   <= '0';")]),
 "primeba1": ("hand-over drives BA high whatever the VIC has",
              [("        cart_ba_recharge     <= '1';\n        cart_ba_drive_high   <= core_ba;",
                "        cart_ba_recharge     <= '1';\n        cart_ba_drive_high   <= '1';")]),
 "primeba0": ("hand-over drives BA low whatever the VIC has",
              [("        cart_ba_recharge     <= '1';\n        cart_ba_drive_high   <= core_ba;",
                "        cart_ba_recharge     <= '1';\n        cart_ba_drive_high   <= '0';")]),
 "noand":    ("BA follows the primed register only (one tick behind the VIC when a stall begins in a hand-over)",
              [("          cart_ba_o      <= cart_ba_drive_high and core_ba;", "          cart_ba_o      <= cart_ba_drive_high;")]),
 "cntkeep":  ("hand-over counter not reset while no cartridge has the bus",
              [("        cart_ba_drive_high   <= core_ba;\n        cart_ba_recharge_cnt <= 0;", "        cart_ba_drive_high   <= core_ba;")]),
 "weforce":  ("RAM write enable not forced off while the FPGA drives the transceiver",
              [("          cart_rw_o      <= '1';\n          core_dma_we    <= '0';\n          cart_data_oe_o <= '0'; -- Leave data bus floating",
                "          cart_rw_o      <= '1';\n          cart_data_oe_o <= '0'; -- Leave data bus floating")]),
 "primeq":   ("primed with BA of two ticks ago",
              [("        cart_ba_drive_high   <= core_ba;\n        cart_ba_recharge_cnt <= 0;", "        cart_ba_drive_high   <= core_ba_q;\n        cart_ba_recharge_cnt <= 0;")]),
 "rwlow":    ("R/W not driven high in the hand-over and recharge",
              [("          cart_rw_o      <= '1';\n          core_dma_we    <= '0';\n          cart_data_oe_o <= '0'; -- Leave data bus floating",
                "          core_dma_we    <= '0';\n          cart_data_oe_o <= '0'; -- Leave data bus floating")]),
 "rech3":    ("recharge and hand-over one tick shorter",
              [("constant C_CART_BA_RECHARGE_TICKS : natural := 4;", "constant C_CART_BA_RECHARGE_TICKS : natural := 3;")]),
 "rech5":    ("recharge and hand-over one tick longer",
              [("constant C_CART_BA_RECHARGE_TICKS : natural := 4;", "constant C_CART_BA_RECHARGE_TICKS : natural := 5;")]),
}

def main():
    names = sys.argv[1:] or list(M)
    unknown = [n for n in names if n not in M]
    if unknown:
        sys.exit("unknown mutant: " + " ".join(unknown) + "; known: " + " ".join(M))
    src = open(os.path.join(REPO, "CORE/vhdl/main.vhd")).read()
    gen = os.path.join(REPO, "CORE/vhdl/test/tb_cartport/gen_tb.py")
    sid = os.path.join(REPO, "CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd")
    work = tempfile.mkdtemp(prefix="mutants_cartport.")
    surv = []
    try:
        for n in names:
            desc, subs = M[n]
            s = src
            for old, new in subs:
                if s.count(old) != 1:
                    sys.exit(f"{n}: the text to replace occurs {s.count(old)} times in main.vhd: {old[:80]!r}")
                s = s.replace(old, new)
            d = os.path.join(work, n)
            os.makedirs(d)
            mv = os.path.join(d, "main_mut.vhd")
            open(mv, "w").write(s)
            r = subprocess.run([sys.executable, "-I", gen, mv, sid, d], capture_output=True, text=True)
            if r.returncode != 0:
                print(f"{n:9s} BENCH GENERATION FAILED: {(r.stdout + r.stderr).strip()[-300:]}")
                surv.append(n)
                continue
            built = True
            for step in (["-a"] + FLAGS + ["tb_dma_ba.vhd"], ["-e"] + FLAGS + ["tb_dma_ba"]):
                r = subprocess.run([GHDL] + step, cwd=d, capture_output=True, text=True)
                if r.returncode != 0:
                    print(f"{n:9s} DOES NOT COMPILE: {(r.stdout + r.stderr).strip()[-300:]}")
                    built = False
                    break
            if not built:
                surv.append(n)
                continue
            try:
                r = subprocess.run(["./tb_dma_ba"], cwd=d, capture_output=True, text=True, timeout=300)
                out = r.stdout + r.stderr
            except subprocess.TimeoutExpired:
                out = "FAIL: timeout"
            fails = [l.split("): ", 1)[-1] for l in out.splitlines() if "FAIL" in l]
            if "ALL CHECKS PASSED" in out or not fails:
                print(f"{n:9s} SURVIVES  ({desc})")
                surv.append(n)
            else:
                print(f"{n:9s} killed by {len(fails):3d} checks, first: {fails[0][:110]}  ({desc})")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("survivors:", " ".join(surv) if surv else "none")
    sys.exit(1 if surv else 0)


main()
