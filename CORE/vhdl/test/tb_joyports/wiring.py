#!/usr/bin/env python3
# --------------------------------------------------------------------------------------------------
# Bi-directional joystick ports (GitHub issue #98): the wiring, used by run.sh (part wiring)
#
#   wiring.py check   <repo> <build> <ghdl> <base>            the checks below on the working tree
#   wiring.py mutants <repo> <build> <ghdl> <base> <jobs>     every mutant must fail a check
#
# GHDL (-a --std=08 -frelaxed):
#   * the four board files analyze and elaborate against shells (entity declarations) of framework,
#     MEGA65_Core, audio, max10 and pcm_to_pdm of the working tree
#   * differential analysis against the base commit of framework.vhd (with the real debouncer.vhd),
#     main.vhd (with the real keyboard.vhd), mega65.vhd (with a shell of main) and the board files:
#     no diagnostic that the base does not show, apart from "not found" for missing entities
#   * keyboard.vhd and debouncer.vhd analyze without any diagnostic
# Static checks, the path of the ten outputs from the core to the pins:
#   * keyboard.vhd assigns each joy_<p>_<line>_n_o once; main.vhd and mega65.vhd pass them on
#   * R4, R5, R6: the output of MEGA65_Core and the input of framework share one signal that is used
#     nowhere else; joy_1_<line>_n_o of framework goes to fa_<line>_n_o, joy_2_* to fb_*
#   * R3: the outputs are open and the inputs of framework are '1', as in the base commit
#   * framework.vhd: i_joy_debouncer gets c64_pull_<p>_n_i(k) and sock_pull_<p>_n_o(k) for up, down,
#     left, right, fire at k = 0 to 4, and these twenty names appear nowhere else
#   * debouncer.vhd: both synchronizer stages carry async_reg
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

import collections
import os
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

FILES = {
    "framework":       "M2M/vhdl/framework.vhd",
    "qnice_wrapper":   "M2M/vhdl/qnice_wrapper.vhd",
    "r3":              "M2M/vhdl/top_mega65-r3.vhd",
    "r4":              "M2M/vhdl/top_mega65-r4.vhd",
    "r5":              "M2M/vhdl/top_mega65-r5.vhd",
    "r6":              "M2M/vhdl/top_mega65-r6.vhd",
    "mega65":          "CORE/vhdl/mega65.vhd",
    "main":            "CORE/vhdl/main.vhd",
    "keyboard":        "CORE/vhdl/keyboard.vhd",
    "audio":           "M2M/vhdl/controllers/M65/audio.vhd",
    "max10":           "M2M/vhdl/controllers/M65/max10.vhdl",
    "pcm_to_pdm":      "M2M/vhdl/controllers/M65/pcm_to_pdm.vhdl",
    "debounce":        "M2M/vhdl/debounce.vhd",
    "amiga_mouse":     "M2M/vhdl/amiga_mouse.vhd",
    "debouncer":       "M2M/vhdl/debouncer.vhd",
    "cdc_stable":      "M2M/vhdl/cdc_stable.vhd",
    "m2m_keyb":        "M2M/vhdl/m2m_keyb.vhd",
    "vdrives":         "M2M/vhdl/vdrives.vhd",
    "tools":           "M2M/QNICE/vhdl/tools.vhd",
    "video_modes_pkg": "M2M/vhdl/av_pipeline/video_modes_pkg.vhd",
    "types_pkg":       "M2M/vhdl/controllers/HDMI/types_pkg.vhd",
    "globals":         "CORE/vhdl/globals.vhd",
}
PKGS = ["tools", "video_modes_pkg", "types_pkg", "globals"]
BOARDS = ["r3", "r4", "r5", "r6"]
DIFFED = ["framework", "main", "mega65"] + BOARDS
GF = ["--std=08", "-frelaxed", "-fno-caret-diagnostics"]
LINES = ["up", "down", "left", "right", "fire"]
# diagnostics that entities outside the library of an analysis cause
OUTSIDE = [r'^unit "\w+" not found in library "work"$', r"ghdl: compilation error$"]

XPM_STUB = """library ieee;
use ieee.std_logic_1164.all;
package vcomponents is
   component xpm_cdc_array_single is
      generic (
         DEST_SYNC_FF   : integer := 4;
         INIT_SYNC_FF   : integer := 0;
         SIM_ASSERT_CHK : integer := 0;
         SRC_INPUT_REG  : integer := 1;
         WIDTH          : integer := 2
      );
      port (
         dest_out : out std_logic_vector(WIDTH - 1 downto 0);
         dest_clk : in  std_logic;
         src_clk  : in  std_logic;
         src_in   : in  std_logic_vector(WIDTH - 1 downto 0)
      );
   end component xpm_cdc_array_single;
   component xpm_cdc_single is
      generic (
         DEST_SYNC_FF   : integer := 4;
         INIT_SYNC_FF   : integer := 0;
         SIM_ASSERT_CHK : integer := 0;
         SRC_INPUT_REG  : integer := 1
      );
      port (
         dest_out : out std_logic;
         dest_clk : in  std_logic;
         src_clk  : in  std_logic;
         src_in   : in  std_logic
      );
   end component xpm_cdc_single;
end package vcomponents;
"""


# --------------------------------------------------------------------------------------------------
# sources

def load_tree(repo):
    return {k: open(os.path.join(repo, p)).read() for k, p in FILES.items()}


def load_base(repo, rev):
    out = {}
    for k in DIFFED:
        r = subprocess.run(["git", "-C", repo, "show", f"{rev}:{FILES[k]}"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"cannot read {FILES[k]} of {rev}")
        out[k] = r.stdout
    return out


def strip_comments(text):
    return "\n".join(l.split("--", 1)[0] for l in text.splitlines())


def no_unisim(text):
    return "\n".join(l for l in text.splitlines()
                     if not re.match(r"\s*(library|use)\s+unisim\b", l, re.I)) + "\n"


def shell(text, ent):
    """the entity declaration of ent with its context clauses and an empty architecture"""
    lines = text.splitlines()
    s = next(i for i, l in enumerate(lines) if re.match(rf"\s*entity\s+{ent}\s+is\b", l, re.I))
    e = next(i for i in range(s, len(lines)) if re.match(rf"\s*end(\s+entity)?(\s+{ent})?\s*;", lines[i], re.I))
    ctx = [l for l in lines[:s] if re.match(r"\s*(library|use)\b", l, re.I) and not re.search(r"\b(xpm|unisim)\b", l, re.I)]
    return "\n".join(ctx + lines[s:e + 1] + [f"architecture shell of {ent} is begin end architecture shell;", ""])


def vdrives_pkg(text):
    """only the package vdrives_pkg of vdrives.vhd (the rest needs xpm)"""
    m = re.search(r"^library ieee;.*?^end package;", text, re.S | re.M | re.I)
    if not m or "package vdrives_pkg" not in m.group(0):
        raise SystemExit("vdrives.vhd: package vdrives_pkg not found")
    return m.group(0) + "\n"


# --------------------------------------------------------------------------------------------------
# GHDL

class Ghdl:
    def __init__(self, ghdl, build):
        self.ghdl, self.build = ghdl, build
        os.makedirs(build, exist_ok=True)
        self.xpm = os.path.join(build, "xpm")
        os.makedirs(self.xpm, exist_ok=True)
        p = os.path.join(build, "xpm_stub.vhd")
        open(p, "w").write(XPM_STUB)
        r = subprocess.run([ghdl, "-a"] + GF + ["--work=xpm", f"--workdir={self.xpm}", p], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("cannot analyze the stub of xpm: " + r.stdout + r.stderr)

    def write(self, name, text):
        p = os.path.join(self.build, name)
        open(p, "w").write(text)
        return p

    def analyze(self, lib, paths):
        os.makedirs(lib, exist_ok=True)
        r = subprocess.run([self.ghdl, "-a"] + GF + [f"--workdir={lib}", f"-P{self.xpm}"] + paths,
                           capture_output=True, text=True)
        return r.returncode == 0, r.stdout + r.stderr

    def elaborate(self, lib, unit):
        r = subprocess.run([self.ghdl, "-e"] + GF + ["--workdir=.", f"-P{self.xpm}", unit], cwd=lib,
                           capture_output=True, text=True)
        return r.returncode == 0, r.stdout + r.stderr

    def diags(self, lib, name, text):
        """analyze text into a copy of lib; the diagnostics without file names and positions"""
        work = os.path.join(self.build, "d_" + name)
        if os.path.exists(work):
            shutil.rmtree(work)
        shutil.copytree(lib, work)
        p = os.path.join(work, name + ".vhd")
        open(p, "w").write(no_unisim(text))
        r = subprocess.run([self.ghdl, "-a"] + GF + [f"--workdir={work}", f"-P{self.xpm}", p], capture_output=True, text=True)
        out = []
        for l in (r.stdout + r.stderr).splitlines():
            m = re.match(r"^[^:]*:\d+:\d+:\s*(.*)$", l)
            out.append(m.group(1) if m else l.strip())
        return sorted(x for x in out if x)


def first_error(text):
    for l in text.splitlines():
        m = re.match(r"^[^:]*:\d+:\d+:\s*(.*)$", l)
        if m and "warning" not in l:
            return m.group(1).strip()
    for l in text.splitlines():
        if "error" in l.lower():
            return l.strip()
    return text.strip().splitlines()[0] if text.strip() else "?"


def ghdl_checks(tree, base, g):
    errs, notes = [], []
    pk = [g.write(k + ".vhd", tree[k]) for k in PKGS]
    vd = g.write("vdrives_pkg.vhd", vdrives_pkg(tree["vdrives"]))
    # keyboard.vhd and debouncer.vhd on their own
    lib_s = os.path.join(g.build, "lib_single")
    os.makedirs(lib_s, exist_ok=True)
    for k, deps in (("keyboard", []), ("debouncer", ["debounce", "amiga_mouse"])):
        paths = [g.write(d + ".vhd", tree[d]) for d in deps] + [g.write(k + ".vhd", tree[k])]
        r = subprocess.run([g.ghdl, "-a"] + GF + [f"--workdir={lib_s}"] + paths, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or out:
            errs.append(f"GHDL analysis of {os.path.basename(FILES[k])}: {first_error(out) if out else 'failed'}")
        else:
            notes.append(f"{os.path.basename(FILES[k])}: analysis without any diagnostic")
    # board files: analysis and elaboration against the shells
    shells = [g.write("sh_" + k + ".vhd", shell(tree[k], ent)) for k, ent in
              (("framework", "framework"), ("mega65", "MEGA65_Core"), ("audio", "audio"), ("max10", "max10"),
               ("pcm_to_pdm", "pcm_to_pdm"))]
    lib_b = os.path.join(g.build, "lib_boards")
    ok, out = g.analyze(lib_b, pk + shells)
    if not ok:
        return errs + [f"GHDL analysis of the shells: {first_error(out)}"], notes
    for b in BOARDS:
        lib = os.path.join(g.build, "lib_" + b)
        if os.path.exists(lib):
            shutil.rmtree(lib)
        shutil.copytree(lib_b, lib)
        p = g.write(b + ".vhd", no_unisim(tree[b]))
        ent = re.search(r"^entity\s+(\w+)\s+is", tree[b], re.M | re.I).group(1)
        ok, out = g.analyze(lib, [p])
        if not ok:
            errs.append(f"GHDL analysis of top_mega65-{b}.vhd: {first_error(out)}")
            continue
        ok, out = g.elaborate(lib, ent)
        if not ok:
            errs.append(f"GHDL elaboration of top_mega65-{b}.vhd: {first_error(out)}")
            continue
        notes.append(f"top_mega65-{b}.vhd ({ent}): analysis and elaboration against the entity declarations")
    # libraries for the differential analysis
    lib_f = os.path.join(g.build, "lib_framework")
    ok, out = g.analyze(lib_f, pk + [g.write(k + ".vhd", tree[k]) for k in ("cdc_stable", "debounce", "amiga_mouse", "debouncer")]
                        + [g.write("sh_qnice_wrapper.vhd", shell(tree["qnice_wrapper"], "qnice_wrapper")),
                           g.write("sh_m2m_keyb.vhd", shell(tree["m2m_keyb"], "m2m_keyb"))])
    if not ok:
        return errs + [f"GHDL analysis of the library for framework.vhd: {first_error(out)}"], notes
    lib_m = os.path.join(g.build, "lib_main")
    ok, out = g.analyze(lib_m, pk + [vd, g.write("keyboard.vhd", tree["keyboard"])])
    if not ok:
        return errs + [f"GHDL analysis of the library for main.vhd: {first_error(out)}"], notes
    lib_c = os.path.join(g.build, "lib_mega65")
    ok, out = g.analyze(lib_c, pk + [vd, g.write("sh_main.vhd", shell(tree["main"], "main"))])
    if not ok:
        return errs + [f"GHDL analysis of the library for mega65.vhd: {first_error(out)}"], notes
    for k, lib in [("framework", lib_f), ("main", lib_m), ("mega65", lib_c)] + [(b, lib_b) for b in BOARDS]:
        d_base = g.diags(lib, k + "_base", base[k])
        d_new = g.diags(lib, k + "_new", tree[k])
        extra = collections.Counter(d_new) - collections.Counter(d_base)
        other = [d for d in d_new if not any(re.search(p, d) for p in OUTSIDE)]
        name = os.path.basename(FILES[k])
        if extra:
            errs.append(f"differential analysis of {name}: new diagnostic: {sorted(extra)[0]}")
        elif other:
            errs.append(f"analysis of {name}: {other[0]}")
        elif not d_new:
            notes.append(f"{name}: no diagnostic (the base: {len(d_base)})")
        else:
            notes.append(f"{name}: {len(d_new)} diagnostics, none that the {len(d_base)} of the base do not have, "
                         f"all about entities outside the library")
    return errs, notes


# --------------------------------------------------------------------------------------------------
# static checks

ASSOC = re.compile(r"^\s*(\w+)\s*(?:\(\s*([^()]*?)\s*\))?\s*=>\s*(.*?)\s*,?\s*$")


def block(text, label):
    m = re.search(r"^\s*" + label + r"\s*:\s*(?:entity\s+work\.(\w+)|(\w+))(.*?)^\s*\)\s*;\s*--\s*" + label + r"\s*$",
                  text, re.S | re.M | re.I)
    if not m:
        return None, None
    return (m.group(1) or m.group(2)), m.group(3)


def assocs(blk):
    out = []
    for line in strip_comments(blk).splitlines():
        if "=>" not in line:
            continue
        m = ASSOC.match(line)
        if m:
            out.append((m.group(1).lower(), m.group(2), m.group(3).strip()))
    return out


def actual(a, formal, idx=None):
    v = [act for f, r, act in a if f == formal and (r or None) == idx]
    return v[0] if len(v) == 1 else None


def count(code, name):
    return len(re.findall(rf"\b{name}\b", code, re.I))


def static_checks(tree, base):
    errs, notes = [], []
    # keyboard.vhd
    kc = strip_comments(tree["keyboard"])
    bad = [f"joy_{p}_{n}_n_o" for p in (1, 2) for n in LINES
           if len(re.findall(rf"^\s*joy_{p}_{n}_n_o\s*<=", kc, re.M | re.I)) != 1]
    if bad:
        errs.append(f"keyboard.vhd: not assigned exactly once: {', '.join(bad)}")
    # main.vhd
    _, kb = block(tree["main"], "keyboard_inst")
    ka = assocs(kb) if kb else []
    bad = [f"joy_{p}_{n}_n_o" for p in (1, 2) for n in LINES if actual(ka, f"joy_{p}_{n}_n_o") != f"joy_{p}_{n}_n_o"]
    if kb is None or bad:
        errs.append(f"main.vhd: keyboard_inst does not connect {', '.join(bad) or 'anything'} to the port of the same name")
    # mega65.vhd
    _, mb = block(tree["mega65"], "i_main")
    ma = assocs(mb) if mb else []
    bad = [f"joy_{p}_{n}_n_o" for p in (1, 2) for n in LINES
           if actual(ma, f"joy_{p}_{n}_n_o") != f"main_joy_{p}_{n}_n_o"]
    if mb is None or bad:
        errs.append(f"mega65.vhd: i_main does not connect {', '.join(bad) or 'anything'} to main_joy_<p>_<line>_n_o")
    if not errs:
        notes.append("keyboard.vhd -> main.vhd (keyboard_inst) -> mega65.vhd (i_main): the ten outputs keep their names")
    # board files
    for b in BOARDS:
        t = tree[b]
        _, fb = block(t, "i_framework")
        _, cb = block(t, "CORE")
        if fb is None or cb is None:
            errs.append(f"top_mega65-{b}.vhd: i_framework or CORE not found")
            continue
        fa, ca = assocs(fb), assocs(cb)
        code = strip_comments(t)
        bad = []
        for p in (1, 2):
            pin = "fa" if p == 1 else "fb"
            for n in LINES:
                fo, fi = actual(fa, f"joy_{p}_{n}_n_o"), actual(fa, f"main_joy{p}_{n}_n_i")
                co = actual(ca, f"main_joy_{p}_{n}_n_o")
                if b == "r3":
                    if fo != "open" or co != "open" or fi != "'1'":
                        bad.append(f"joy_{p}_{n}: framework output {fo}, core output {co}, framework input {fi} "
                                   f"(expected open, open, '1')")
                    continue
                if fo != f"{pin}_{n}_n_o":
                    bad.append(f"framework joy_{p}_{n}_n_o goes to {fo}, expected {pin}_{n}_n_o")
                if co is None or fi is None or co != fi or not re.fullmatch(r"\w+", co):
                    bad.append(f"core main_joy_{p}_{n}_n_o -> {co}, framework main_joy{p}_{n}_n_i <- {fi}")
                    continue
                if not re.search(rf"^\s*signal\s+{co}\s*:\s*std_logic\s*;", code, re.M | re.I):
                    bad.append(f"{co} is not a signal of type std_logic")
                elif count(code, co) != 3:
                    bad.append(f"{co} appears {count(code, co)} times, expected its declaration and two associations")
        for x in bad:
            errs.append(f"top_mega65-{b}.vhd: {x}")
        if not bad:
            if b == "r3":
                notes.append("top_mega65-r3.vhd: the ten outputs of framework and of the core are open, framework's "
                             "ten inputs from the core are '1'")
            else:
                notes.append(f"top_mega65-{b}.vhd: core -> signal -> framework for the ten outputs; framework joy_1_* "
                             f"-> fa_*_n_o, joy_2_* -> fb_*_n_o")
    # framework.vhd
    fw = tree["framework"]
    fcode = strip_comments(fw)
    _, db = block(fw, "i_joy_debouncer")
    if db is None:
        errs.append("framework.vhd: i_joy_debouncer not found")
        return errs, notes
    da = assocs(db)
    bad = []
    for p in (1, 2):
        for k, n in enumerate(LINES):
            a = actual(da, f"c64_pull_{p}_n_i", str(k))
            if a != f"main_joy{p}_{n}_n_i":
                bad.append(f"c64_pull_{p}_n_i({k}) => {a}, expected main_joy{p}_{n}_n_i")
            o = actual(da, f"sock_pull_{p}_n_o", str(k))
            if o != f"joy_{p}_{n}_n_o":
                bad.append(f"sock_pull_{p}_n_o({k}) => {o}, expected joy_{p}_{n}_n_o")
            for name in (f"main_joy{p}_{n}_n_i", f"joy_{p}_{n}_n_o"):
                if count(fcode, name) != 2:
                    bad.append(f"{name} appears {count(fcode, name)} times, expected the port and one association")
    if actual(da, "c64_pull_1_n_i") or actual(da, "c64_pull_2_n_i") or actual(da, "sock_pull_1_n_o") or \
       actual(da, "sock_pull_2_n_o"):
        bad.append("a whole vector of c64_pull_* or sock_pull_* is associated besides its bits")
    for x in bad:
        errs.append(f"framework.vhd: {x}")
    if not bad:
        notes.append("framework.vhd: c64_pull_<p>_n_i(k) <= main_joy<p>_<line>_n_i, sock_pull_<p>_n_o(k) => "
                     "joy_<p>_<line>_n_o for up, down, left, right, fire at k = 0 .. 4; each of the twenty names "
                     "only in its port and this association")
    # the associations of i_joy_debouncer in the base commit are all still there and unchanged; the only
    # new ones are the bits of the four new ports
    _, dbb = block(base["framework"], "i_joy_debouncer")
    norm = lambda a: (a[0], a[1], " ".join(a[2].lower().split()))
    ba = collections.Counter(norm(a) for a in assocs(dbb)) if dbb else collections.Counter()
    na = collections.Counter(norm(a) for a in da)
    new_ports = ("c64_pull_1_n_i", "c64_pull_2_n_i", "sock_pull_1_n_o", "sock_pull_2_n_o")
    bad = []
    if not ba:
        bad.append("i_joy_debouncer not found in the base commit")
    for f, r, a in sorted((ba - na).elements(), key=str):
        bad.append(f"the association {f}{'(' + r + ')' if r else ''} => {a} of the base commit is missing or changed")
    for f, r, a in sorted((na - ba).elements(), key=str):
        if not ((f in new_ports and r is not None) or (f == "g_guard" and r is None and a == "96")):
            bad.append(f"new association {f}{'(' + r + ')' if r else ''} => {a}: only the bits of the four new ports "
                       f"(and G_GUARD => 96) may be added")
    for x in bad:
        errs.append(f"framework.vhd: {x}")
    if not bad:
        notes.append(f"framework.vhd: the {sum(ba.values())} associations of i_joy_debouncer of the base commit (clock, "
                     f"reset, port switcher, on/off, pins, lines to the core, Amiga settings, MEGA key, paddles, "
                     f"CLK_FREQ) are unchanged; the {sum((na - ba).values())} new ones are the bits of the four new ports")
    # the drivers of what i_joy_debouncer is connected to: every line of framework.vhd that names a signal of
    # the associations of the base commit, or a source of the clock domain crossing behind them, is as in
    # the base commit; in the board files the same for the inputs of framework that reach the debouncer
    # and for the signals connected to them
    names = set()
    for f, r, a in ba:
        names |= {w for w in re.findall(r"[A-Za-z]\w*", a) if w.lower() not in ("not", "and", "or", "open")}
    names |= {"qnice_csr_joy1_on", "qnice_csr_joy2_on", "qnice_flip_joyports_i"}
    def lines_of(text, nm):             # whitespace and the comma that ends an association do not count
        return collections.Counter(" ".join(l.split()).rstrip(",").rstrip() for l in strip_comments(text).splitlines()
                                   if re.search(rf"\b{nm}\b", l, re.I))
    drv = []
    fw_in = {p.lower() for p in re.findall(r"^\s*(\w+)\s*:\s*in\b", strip_comments(base["framework"]), re.M | re.I)}
    for nm in sorted(names):
        lb, ln = lines_of(base["framework"], nm), lines_of(fw, nm)
        added, removed = ln - lb, lb - ln
        # a new association that only reads an input port of framework (the clock of a new instance, for
        # example) cannot change what reaches i_joy_debouncer
        if nm.lower() in fw_in:
            added = collections.Counter({l: n for l, n in added.items()
                                         if not re.fullmatch(rf"\w+ => {nm}", l, re.I)})
        if added or removed:
            diff = sorted(added.elements()) or sorted(removed.elements())
            drv.append(f"framework.vhd: the lines that name {nm} differ from the base commit: {diff[0]!r}")
    ports = [p for p in names if re.search(rf"^\s*{p}\s*:\s*in\b", strip_comments(base["framework"]), re.M | re.I)]
    for b in BOARDS:
        _, fbb = block(base[b], "i_framework")
        fab = assocs(fbb) if fbb else []
        bnames = set(ports)
        for p in ports:
            a = actual(fab, p.lower())
            if a and re.fullmatch(r"\w+", a):
                bnames.add(a)
        for nm in sorted(bnames):
            if lines_of(base[b], nm) != lines_of(tree[b], nm):
                drv.append(f"top_mega65-{b}.vhd: the lines that name {nm} differ from the base commit")
    errs += drv
    if not drv:
        notes.append(f"framework.vhd: the lines that name the {len(names)} signals of the associations of the base "
                     f"commit and the sources of the crossing ({', '.join(sorted(n for n in names if n.startswith(('main_csr', 'main_flip', 'qnice', 'main_rst'))))}, ...) "
                     f"are as in the base commit; in the four board files also the lines of the {len(ports)} inputs of "
                     f"framework among them and of their signals")
    # the value of G_GUARD that ships: not mapped by framework.vhd (or 96), the default of the entity 96
    g = actual(da, "g_guard")
    if g is not None and g != "96":
        errs.append(f"framework.vhd: i_joy_debouncer maps G_GUARD => {g}, expected no mapping or 96")
    if not re.search(r"^\s*G_GUARD\s*:\s*in\s+natural\s*:=\s*96\s*;?\s*$", strip_comments(tree["debouncer"]), re.M | re.I):
        errs.append("debouncer.vhd: the default of G_GUARD is not 96")
    elif g is None or g == "96":
        notes.append("framework.vhd maps no G_GUARD" + (" other than 96" if g else "") + "; the default of G_GUARD in "
                     "debouncer.vhd is 96 (the value that ships)")
    # async_reg
    dcode = strip_comments(tree["debouncer"])
    if not (re.search(r'attribute\s+async_reg\s+of\s+pins_d\s*:\s*signal\s+is\s+"true"\s*;', dcode, re.I) and
            re.search(r'attribute\s+async_reg\s+of\s+live_n\s*:\s*signal\s+is\s+"true"\s*;', dcode, re.I)):
        errs.append("debouncer.vhd: the synchronizer stages pins_d and live_n do not both carry async_reg")
    else:
        notes.append("debouncer.vhd: pins_d and live_n carry async_reg (GHDL ignores it, Vivado uses it)")
    return errs, notes


def run_checks(tree, base, ghdl, build):
    g = Ghdl(ghdl, build)
    e1, n1 = ghdl_checks(tree, base, g)
    e2, n2 = static_checks(tree, base)
    return e1, e2, n1 + n2


# --------------------------------------------------------------------------------------------------
# mutants: name, file, [(old, new), ...]

def mutants():
    F = "framework"
    ms = [
        ("fw_up_down_exchanged", F, [("         c64_pull_1_n_i(0)    => main_joy1_up_n_i,\n         c64_pull_1_n_i(1)    => main_joy1_down_n_i,",
                                      "         c64_pull_1_n_i(0)    => main_joy1_down_n_i,\n         c64_pull_1_n_i(1)    => main_joy1_up_n_i,")]),
        ("fw_ports_exchanged", F, [("         c64_pull_2_n_i(4)    => main_joy2_fire_n_i,", "         c64_pull_2_n_i(4)    => main_joy1_fire_n_i,"),
                                   ("         c64_pull_1_n_i(4)    => main_joy1_fire_n_i,", "         c64_pull_1_n_i(4)    => main_joy2_fire_n_i,")]),
        ("fw_pins_left_right", F, [("         sock_pull_1_n_o(2)   => joy_1_left_n_o,\n         sock_pull_1_n_o(3)   => joy_1_right_n_o,",
                                    "         sock_pull_1_n_o(2)   => joy_1_right_n_o,\n         sock_pull_1_n_o(3)   => joy_1_left_n_o,")]),
        ("fw_sockets_exchanged", F, [("         sock_pull_2_n_o(0)   => joy_2_up_n_o,", "         sock_pull_2_n_o(0)   => joy_1_up_n_o,"),
                                     ("         sock_pull_1_n_o(0)   => joy_1_up_n_o,", "         sock_pull_1_n_o(0)   => joy_2_up_n_o,")]),
        ("fw_one_bit_missing", F, [("         c64_pull_2_n_i(4)    => main_joy2_fire_n_i,\n", "")]),
        ("fw_inputs_not_connected", F, [("""         c64_pull_1_n_i(0)    => main_joy1_up_n_i,
         c64_pull_1_n_i(1)    => main_joy1_down_n_i,
         c64_pull_1_n_i(2)    => main_joy1_left_n_i,
         c64_pull_1_n_i(3)    => main_joy1_right_n_i,
         c64_pull_1_n_i(4)    => main_joy1_fire_n_i,
""", "")]),
        ("fw_direct_assignment_kept", F, [("      ); -- i_joy_debouncer\n", "      ); -- i_joy_debouncer\n\n   joy_1_up_n_o    <= main_joy1_up_n_i;\n")]),
        ("fw_output_open_and_direct", F, [("         sock_pull_2_n_o(3)   => joy_2_right_n_o,", "         sock_pull_2_n_o(3)   => open,"),
                                          ("      ); -- i_joy_debouncer\n", "      ); -- i_joy_debouncer\n\n   joy_2_right_n_o <= main_joy2_right_n_i;\n")]),
        ("fw_input_also_used", F, [("      ); -- i_joy_debouncer\n", "      ); -- i_joy_debouncer\n\n   joy_1_fire_n_o_unused <= main_joy2_up_n_i;\n"),
                                   ("signal main_flip_joyports     : std_logic;", "signal main_flip_joyports     : std_logic;\nsignal joy_1_fire_n_o_unused : std_logic;")]),
        ("r6_pin_exchanged", "r6", [("      joy_2_left_n_o          => fb_left_n_o,", "      joy_2_left_n_o          => fb_right_n_o,"),
                                    ("      joy_2_right_n_o         => fb_right_n_o,", "      joy_2_right_n_o         => fb_left_n_o,")]),
        ("r5_pin_open", "r5", [("      joy_1_fire_n_o          => fa_fire_n_o,", "      joy_1_fire_n_o          => open,")]),
        ("r4_core_to_other_signal", "r4", [("         main_joy_1_down_n_o     => main_joy1_down_n_out,", "         main_joy_1_down_n_o     => main_joy1_up_n_out,")]),
        ("r3_output_connected", "r3", [("      main_joy2_up_n_i        => '1',", "      main_joy2_up_n_i        => main_joy2_up_n,")]),
        ("main_keyboard_output_exchanged", "main", [("      joy_2_up_n_o    => joy_2_up_n_o,", "      joy_2_up_n_o    => joy_2_down_n_o,"),
                                                     ("      joy_2_down_n_o  => joy_2_down_n_o,", "      joy_2_down_n_o  => joy_2_up_n_o,")]),
        ("mega65_output_exchanged", "mega65", [("         joy_1_fire_n_o         => main_joy_1_fire_n_o,", "         joy_1_fire_n_o         => main_joy_2_fire_n_o,"),
                                               ("         joy_2_fire_n_o         => main_joy_2_fire_n_o,", "         joy_2_fire_n_o         => main_joy_1_fire_n_o,")]),
        ("keyboard_output_twice", "keyboard", [("   joy_2_fire_n_o  <= cia1_pao_i(4) when joy_out_seen = '1' else '1';",
                                                "   joy_2_fire_n_o  <= cia1_pao_i(4) when joy_out_seen = '1' else '1';\n   joy_2_fire_n_o  <= '1';")]),
        ("async_reg_missing", "debouncer", [('attribute async_reg of live_n : signal is "true";', "")]),
        ("fw_debouncer_reset_tied", F, [("         reset_n              => not main_rst_i,", "         reset_n              => '1',")]),
        ("fw_debouncer_joy2_on_tied", F, [("         joy_2_on             => main_csr_joy2_on,", "         joy_2_on             => '1',")]),
        ("fw_debouncer_guard_mapped", F, [("         CLK_FREQ             => CORE_CLK_SPEED\n",
                                           "         CLK_FREQ             => CORE_CLK_SPEED,\n         G_GUARD              => 64\n")]),
        ("guard_default_64", "debouncer", [("   G_GUARD            : in natural := 96", "   G_GUARD            : in natural := 64")]),
        ("fw_cdc_joy_on_swapped", F, [("         dest_out(3)                => main_csr_joy1_on,\n         dest_out(4)                => main_csr_joy2_on,",
                                       "         dest_out(3)                => main_csr_joy2_on,\n         dest_out(4)                => main_csr_joy1_on,")]),
        ("r6_main_rst_tied", "r6", [("      main_rst_i              => main_rst,", "      main_rst_i              => '0',")]),
        ("fw_joy2_on_driver_changed", F, [
            ("         dest_out(4)                => main_csr_joy2_on,", "         dest_out(4)                => main_csr_joy2_on_unused,"),
            ("signal main_csr_joy1_on       : std_logic;", "signal main_csr_joy1_on       : std_logic;\nsignal main_csr_joy2_on_unused : std_logic;"),
            ("   -- Clock domain crossing: QNICE to CORE, the four paddle values",
             "   main_csr_joy2_on <= '1';\n\n   -- Clock domain crossing: QNICE to CORE, the four paddle values")]),
        ("fw_flip_driver_changed", F, [
            ("         dest_out(5)                => main_flip_joyports,", "         dest_out(5)                => main_flip_unused,"),
            ("signal main_csr_joy1_on       : std_logic;", "signal main_csr_joy1_on       : std_logic;\nsignal main_flip_unused       : std_logic;"),
            ("   -- Clock domain crossing: QNICE to CORE, the four paddle values",
             "   main_flip_joyports <= '0';\n\n   -- Clock domain crossing: QNICE to CORE, the four paddle values")]),
        ("r4_main_rst_from_other_signal", "r4", [("         main_rst_o              => main_rst,            -- CORE's reset, synchronized",
                                                  "         main_rst_o              => open,                -- CORE's reset, synchronized")]),
    ]
    return ms


# equivalent changes that the checks have to accept
EQUIVALENTS = [
    ("fw_guard_mapped_96", "framework", [("         CLK_FREQ             => CORE_CLK_SPEED\n",
                                          "         CLK_FREQ             => CORE_CLK_SPEED,\n         G_GUARD              => 96\n")]),
]


def apply(text, reps, name):
    for old, new in reps:
        if text.count(old) != 1:
            raise SystemExit(f"mutant {name}: the text to replace is found {text.count(old)} times: {old!r}")
        text = text.replace(old, new)
    return text


def main():
    mode, repo, build, ghdl, base_rev = sys.argv[1:6]
    tree = load_tree(repo)
    base = load_base(repo, base_rev)
    if mode == "check":
        e1, e2, notes = run_checks(tree, base, ghdl, build)
        for n in notes:
            print("  " + n)
        for e in e1 + e2:
            print("  FAIL: " + e)
        return 0 if not (e1 or e2) else 1
    if mode == "mutants":
        jobs = int(sys.argv[6])
        ms = mutants()
        # every replacement has to apply before anything runs
        for name, key, reps in ms:
            apply(tree[key], reps, name)

        def one(m):
            name, key, reps = m
            t = dict(tree)
            t[key] = apply(tree[key], reps, name)
            e1, e2, _ = run_checks(t, base, ghdl, os.path.join(build, "mut_" + name))
            return name, e1, e2
        bad = 0
        with ThreadPoolExecutor(jobs) as ex:
            for name, e1, e2 in ex.map(one, ms):
                if not e1 and not e2:
                    print(f"  mutant {name}: SURVIVED")
                    bad += 1
                else:
                    by = []
                    if e1:
                        by.append("GHDL: " + e1[0])
                    if e2:
                        by.append("static: " + e2[0])
                    print(f"  mutant {name}: rejected by " + "; ".join(by)[:300])
                sys.stdout.flush()
        print(f"  {len(ms)} wiring mutants, {len(ms) - bad} rejected")
        for name, key, reps in EQUIVALENTS:
            t = dict(tree)
            t[key] = apply(tree[key], reps, name)
            e1, e2, _ = run_checks(t, base, ghdl, os.path.join(build, "eq_" + name))
            if e1 or e2:
                print(f"  equivalent {name}: REJECTED: " + (e1 + e2)[0][:200])
                bad += 1
            else:
                print(f"  equivalent {name}: accepted")
        return 0 if bad == 0 else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
