#!/usr/bin/env python3
"""
Regression test for the way the file browser of the Shell draws and scrolls
its list (SELECT_FILE, SHOW_DIR and SELECT_LINE in M2M/rom/selectfile.asm,
SCR$SCROLLINNER and the other routines of M2M/rom/screen.asm; specification:
doc/dev-scroll/SPEC.md, section 3).

The browser scrolls a list by one line with _SCROLL_1LN: SCR$SCROLLINNER
moves the characters of the page by one line in the video RAM and clears the
row that becomes free, and SHOW_DIR prints the one entry that appears. Every
other scroll clears the page and prints all entries again (_S_DRAW_DIRLIST).
The claim under test: after any sequence of keys the screen is exactly what
a complete redraw shows.

The QNICE emulator has no video RAM, so this test runs on simulated hardware
like strrom_sim_test.py: it builds browser_scroll_test.asm as a
self-contained RELEASE-style ROM (QNICE Monitor at 0x0000) with the real
browser and screen routines and stubs for everything else, and simulates the
real QNICE CPU inside the real qnice_wrapper.vhd, with the video RAM of the
on-screen menu wired like in framework.vhd (browser_scroll_tb.vhd). The
firmware reports the state of the browser at the start of every round of its
input loop, i.e. after every key, and the testbench dumps both planes of the
complete video RAM through the port of the video output at that moment.

The parts of the test:

    * Differential test. The firmware is built twice from the same sources:
      as it is, and as a reference in which every scroll ends at the complete
      redraw (a copy of selectfile.asm without the two branches to
      _SCROLL_1LN). Both run the same sessions; after every key they must
      agree on both planes of the complete video RAM, SCR$CUR_X and
      SCR$CUR_Y, the selected device and 4k window, the registers R1 to R7 of
      the browser, its stack pointer and register bank, and at the end of a
      session on what SELECT_FILE returns, the absolute index that it leaves
      on its stack and the stack pointer of the caller.
    * Model. An independent Python model computes the screen (frame, names
      with the directory characters, the ellipsis of long names, empty rows,
      the attribute of the selected row and of all other rows, the rest of
      the video RAM) and the registers of the browser for every key from the
      list and the keys, and both builds are compared with it. It covers
      the four cursor keys, Return on a file, Run/Stop and keys that the
      browser ignores, and the start in the middle of a list; the scripts
      contain nothing else (no Return on a directory, no change of the SD
      card).
    * Direct test of SCR$SCROLLINNER: the complete video RAM is filled with a
      pattern in which every cell differs, the routine is called for several
      geometries and both directions, and every cell of both planes, all
      registers, two more register banks, the words below the stack pointer,
      the internal cursor and the selected device and window are compared
      with the contract of section 3.2 of the specification.
    * Mutants: deliberate defects in SCR$SCROLLINNER and _SCROLL_1LN, built
      and run like the real code; the test must notice every one of them.
    * Cost: in a run of all jobs the real build has to need clearly fewer
      clock cycles than the reference build (COST_LIMIT), because being
      cheaper than a complete redraw is what the one-line path is for.

The sessions use the geometry of the core (45 x 33 characters, 31 rows),
lists of 30, 31, 32, 33, 62, 63 and 100 entries with names of 1 character,
typical names, names of exactly the row width, one more and far longer,
directories and neighbors that differ in length, and key scripts that scroll
every line in both directions, page through the lists (including the page
scrolls by exactly one entry), press keys that are ignored, walk randomly
and end with Return on a file or with Run/Stop, after which the next session
continues where the browser was left. A few sessions use windows with 1, 2
and 3 rows, and lists of 5, 6 and 8 entries, to reach the branches for small
screens.

Usage:

    python3 browser_scroll_test.py [--jobs N] [--more] [--sim ghdl|nvc]
                                   [--no-mutants] [--job N] [--keep]

The work is split into five jobs (job 0 is the job of the mutants: the
direct test, the windows of 1 to 3 rows and the lists of 32 and 33 entries)
and every job runs in both builds; the simulations run in parallel (--jobs,
at most 5, default 5 or half the logical processors). --more adds random
walks of about 2,000 keys, --job runs only the given jobs, --keep keeps the
work directory with the output of every simulation.

The test needs the QNICE assembler built for the host platform (AGENTS.md,
section 7) and nvc or ghdl; it uses nvc if it is installed, because nvc
simulates this design several times faster. Skips (exit code 0) when no
simulator is installed. Ends with "RESULT: PASS" or "RESULT: FAIL".

done by sy2002 in 2026 and licensed under GPL v3
"""

import argparse
import concurrent.futures
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ROM_SRC = os.path.join(REPO, "M2M", "rom")
QASM = os.path.join(REPO, "M2M", "QNICE", "assembler", "qasm")
QASM2ROM = os.path.join(REPO, "M2M", "QNICE", "assembler", "qasm2rom")
WRAPPER_VHDL = os.path.join(REPO, "M2M", "vhdl", "qnice_wrapper.vhd")
GLOBALS_VHDL = os.path.join(REPO, "CORE", "vhdl", "globals.vhd")
M2M_ROM = os.path.join(REPO, "CORE", "m2m-rom", "m2m-rom.asm")
SYSDEF = os.path.join(ROM_SRC, "sysdef.asm")

FW = "browser_scroll_test"              # the testbed firmware
TB = "browser_scroll_tb"                # the testbench
CODE = "browser_scroll_code.asm"        # generated: the code under test
FIXTURES = "browser_scroll_fixtures.asm"  # generated: cases, lists, scripts

MAX_JOBS = 5
COST_LIMIT = 0.75                       # clock cycles of the real build in a
                                        # run of all jobs, as a share of the
                                        # reference build (0.42 in the default
                                        # run, 0.56 with --more)
QUIET_LIMIT = 120                       # seconds without output until a
                                        # simulation is considered stuck

# the QNICE SoC and what qnice_wrapper.vhd needs, in analysis order (without
# sd_spi.vhd and byte_bram.vhd, which only the replaced SD card controller
# needs); the same list as in strrom_sim_test.py
VHDL = [
    "M2M/vhdl/QNICE/qnice_globals.vhd",
    "M2M/QNICE/vhdl/tools.vhd",
    "M2M/QNICE/vhdl/cpu_constants.vhd",
    "M2M/QNICE/vhdl/alu_shifter.vhd",
    "M2M/QNICE/vhdl/alu.vhd",
    "M2M/QNICE/vhdl/register_file.vhd",
    "M2M/QNICE/vhdl/qnice_cpu.vhd",
    "M2M/QNICE/vhdl/block_rom.vhd",         # patched, see VHDL_PATCHES
    "M2M/QNICE/vhdl/block_ram.vhd",
    "M2M/QNICE/vhdl/fifo.vhd",
    "M2M/QNICE/vhdl/basic_uart.vhd",
    "M2M/QNICE/vhdl/bus_uart.vhd",
    "M2M/QNICE/vhdl/EAE.vhd",
    "M2M/QNICE/vhdl/sdcard.vhd",            # idle stub, see SDCARD_STUB
    "M2M/QNICE/vhdl/cycle_counter.vhd",     # patched, see VHDL_PATCHES
    "M2M/vhdl/QNICE/qnice_mmio.vhd",
    "M2M/vhdl/QNICE/sdmux.vhd",
    "M2M/vhdl/QNICE/qnice.vhd",
    "M2M/vhdl/av_pipeline/video_modes_pkg.vhd",
    "M2M/vhdl/controllers/HDMI/types_pkg.vhd",
    "CORE/vhdl/globals.vhd",
    "CORE/vhdl/config.vhd",
    "M2M/vhdl/tdp_ram.vhd",
    "M2M/vhdl/2port2clk_ram.vhd",
    "M2M/vhdl/2port2clk_ram_byteenable.vhd",
    "M2M/vhdl/qnice2hyperram.vhd",
    "M2M/vhdl/controllers/M65/mouse_input.vhdl",
    "M2M/vhdl/qnice_wrapper.vhd",
]

# two QNICE-FPGA files use syntax that ghdl and nvc reject in VHDL-2008 mode
# (Vivado accepts it); the test analyzes patched copies, the sources stay
# untouched
VHDL_PATCHES = {
    "block_rom.vhd": [(r"file\s+rom_file\s*:\s*text\s+is\s+in\s+rom_file_name;",
                       "file rom_file : text open read_mode is rom_file_name;")],
    "cycle_counter.vhd": [(r"(\n(\s*)when \"11\" => [^\n]*\n)",
                           "\\1\\2when others => null;\n")],
}

# The SD card controller is not involved and its SPI state machine trips a
# simulation-only range check while it idles without a card, so the test
# replaces it by an idle stub that keeps the real entity declaration of
# sdcard.vhd (a changed port list still fails to elaborate).
SDCARD_STUB = """
architecture stub of sdcard is
begin
   data_out <= (others => '0');
   sd_reset <= '1';
   sd_clk   <= '0';
   sd_mosi  <= '1';
end architecture stub;
"""


class TestError(Exception):
    """The test cannot be built or run; this is a failure, too."""


def read_text(path):
    with open(path, encoding="latin-1") as f:
        return f.read()


def h4(value):
    return "%04X" % (value & 0xFFFF)


def equ(path, name):
    m = re.search(r"^%s\s+\.EQU\s+(0x[0-9A-Fa-f]+|\d+)" % re.escape(name),
                  read_text(path), re.M)
    if not m:
        raise TestError("no constant %s in %s" % (name, path))
    return int(m.group(1), 0)


def vhdl_constant(path, name, kind):
    """Value of a simple constant of a VHDL file."""
    rx = {"natural": r":\s*natural\s*:=\s*(\d+)\s*;",
          "string": r":\s*string\s*:=\s*\"([^\"]*)\"\s*;"}[kind]
    m = re.search(r"constant\s+%s\s*%s" % (re.escape(name), rx),
                  read_text(path))
    if not m:
        raise TestError("cannot read the constant %s from %s: the test "
                        "expects a plain %s" % (name, path, kind))
    return int(m.group(1)) if kind == "natural" else m.group(1)


# Constants of the firmware, read from the sources
KEY_UP = equ(SYSDEF, "M2M$KEY_UP")
KEY_DOWN = equ(SYSDEF, "M2M$KEY_DOWN")
KEY_LEFT = equ(SYSDEF, "M2M$KEY_LEFT")
KEY_RIGHT = equ(SYSDEF, "M2M$KEY_RIGHT")
KEY_RETURN = equ(SYSDEF, "M2M$KEY_RETURN")
KEY_RUNSTOP = equ(SYSDEF, "M2M$KEY_RUNSTOP")
KEY_SPACE = equ(SYSDEF, "M2M$KEY_SPACE")
KEY_HELP = equ(SYSDEF, "M2M$KEY_HELP")
KEY_F1 = equ(SYSDEF, "M2M$KEY_F1")
COL_STD = equ(SYSDEF, "M2M$SA_COL_STD")
COL_INV = equ(SYSDEF, "M2M$SA_COL_STD_INV")
DIR_L = equ(SYSDEF, "M2M$DIR_L")
DIR_R = equ(SYSDEF, "M2M$DIR_R")
FC = {name: equ(SYSDEF, "M2M$FC_" + name)
      for name in ("TL", "SH", "TR", "SV", "BL", "BR")}
VRAM_DATA = equ(SYSDEF, "M2M$VRAM_DATA")
VRAM_ATTR = equ(SYSDEF, "M2M$VRAM_ATTR")
B_STACK_SIZE = equ(M2M_ROM, "B_STACK_SIZE")

# Markers, mirrored from browser_scroll_test.asm
MK_START, MK_SI, MK_SESSION, MK_READ = 0xA000, 0x5C00, 0x5E00, 0xD1D0
MK_SNAP, MK_RET, MK_END, MK_OVER, MK_FATAL = 0x5A00, 0x7E70, 0xE0D0, 0x0E00, \
    0xFA7A
FRESH, CONT = 1, 2
SPILL = 16
CHUNK = 64                              # words per line of a dump
ROM_LINES = 0x7000                      # the firmware ROM ends at 0x7000

NVC_BIN = shutil.which("nvc")
GHDL_BIN = shutil.which("ghdl") or (
    "/usr/local/bin/ghdl" if os.path.exists("/usr/local/bin/ghdl") else None)


# ---------------------------------------------------------------------------
# The code under test, copied from the sources
# ---------------------------------------------------------------------------

def cut(text, start, end=None, through=None, where=""):
    """Lines from the one matching start up to (excluding) the one matching
    end, or up to (including) the first one matching through."""
    lines = text.split("\n")
    s = next((i for i, l in enumerate(lines) if re.match(start, l)), None)
    if s is None:
        raise TestError("cannot find %r in %s" % (start, where))
    for i in range(s + 1, len(lines)):
        if end and re.match(end, lines[i]):
            return "\n".join(lines[s:i]) + "\n"
        if through and re.match(through, lines[i]):
            return "\n".join(lines[s:i + 1]) + "\n"
    raise TestError("cannot find the end of %r in %s" % (start, where))


# the strings of strings.asm that SELECT_FILE and SHOW_DIR use
STRINGS = ["NEWLINE", "FN_ROOT_DIR", "FN_UPDIR", "FN_ELLIPSIS", "LOG_STR_CD",
           "LOG_STR_ITM_AMT", "STR_INITWAIT", "STR_SPACE", "WRN_MAXFILES",
           "WRN_EMPTY_BRW", "ERR_BROWSE_UNKN", "ERR_FATAL_ITER",
           "ERR_FATAL_BSTCK"]


def string_lines(text, name):
    """The lines of the string with the given label, up to its .ASCII_W."""
    lines = text.split("\n")
    s = next((i for i, l in enumerate(lines)
              if re.match(re.escape(name) + r"\s", l)), None)
    if s is None:
        raise TestError("cannot find the string %s in strings.asm" % name)
    for i in range(s, len(lines)):
        if re.search(r"\.ASCII_W\s", lines[i]):
            return "\n".join(lines[s:i + 1]) + "\n"
        if i > s and not re.match(r"\s+\.ASCII_P\s", lines[i]):
            break
    raise TestError("cannot find the end of the string %s in strings.asm"
                    % name)


def real_code():
    """The parts of the Shell that the testbed contains, as they are."""
    def src(name):
        return read_text(os.path.join(ROM_SRC, name))
    tools = src("tools.asm")
    strings = src("strings.asm")
    return {
        "selectfile": src("selectfile.asm"),
        "screen": src("screen.asm"),
        "devsel": cut(tools, r"SAVE_DEVSEL\s", through=r"\s+RET\b",
                      where="tools.asm")
                  + cut(tools, r"RESTORE_DEVSEL\s", through=r"\s+RET\b",
                        where="tools.asm"),
        "frame": cut(src("shell.asm"), r"FRAME_FULLSCR\s",
                     through=r"\s+RET\b", where="shell.asm"),
        "strings": "".join(string_lines(strings, name) for name in STRINGS),
    }


def render_code(parts):
    out = ["; AUTOGENERATED by browser_scroll_test.py - DO NOT EDIT", ""]
    for name in ("screen", "devsel", "frame", "selectfile", "strings"):
        out += ["; ---- %s" % name, parts[name]]
    return "\n".join(out) + "\n"


RX_BRANCH_1LN = re.compile(r"^[ \t]+RBRA[ \t]+_SCROLL_1LN,[ \t]*Z\b[^\n]*\n",
                           re.M)


def reference_code(parts):
    """selectfile.asm without the two branches to _SCROLL_1LN: every scroll
    ends at the complete redraw _S_DRAW_DIRLIST."""
    text, n = RX_BRANCH_1LN.subn("", parts["selectfile"])
    if n != 2:
        raise TestError("the reference build needs exactly two branches "
                        "\"RBRA _SCROLL_1LN, Z\" in selectfile.asm, found %d: "
                        "adapt reference_code()" % n)
    return dict(parts, selectfile=text)


# ---------------------------------------------------------------------------
# Jobs: what one simulation runs
# ---------------------------------------------------------------------------

class Session:
    """One call of SELECT_FILE: mode FRESH (FB_RE_INIT, the list, the
    absolute index pos on the stack of the browser) or CONT (continue where
    the last session left the browser), the height of the window (0 = the
    one of the core) and the keys."""

    def __init__(self, mode, lst, keys, dy=0, pos=0, name=""):
        self.mode, self.lst, self.keys = mode, lst, list(keys)
        self.dy, self.pos, self.name = dy, pos, name

    def draws(self, rows, width, ref):
        """Estimated clock cycles of the drawing of the session: the first
        draw and every scroll, in the reference build always a complete
        redraw."""
        b = Browser(self.lst, rows, self.pos)
        cost = draw_cost(self.lst, b.head, rows, width)
        for key in self.keys:
            head = b.head
            b.key(key)
            if b.head - head in (1, -1) and not ref:
                row = b.head if b.head < head else b.head + rows - 1
                cost += COST_SCROLL + COST_ROW + COST_CHAR * min(
                    len(self.lst[row][0]), width)
            elif b.head != head:
                cost += draw_cost(self.lst, b.head, rows, width)
        return cost


class Job:
    def __init__(self, number, name):
        self.number, self.name = number, name
        self.si_cases = []              # (dx, dy, r8, seed)
        self.sessions = []
        self.lists = []                 # lists of (name, is_dir), by identity
        self.cost = 0                   # estimated clock cycles

    def add(self, session):
        if session.mode == FRESH and not any(l is session.lst
                                             for l in self.lists):
            self.lists.append(session.lst)
        self.sessions.append(session)

    def list_label(self, lst):
        return "TB_LIST_%d" % next(i for i, l in enumerate(self.lists)
                                   if l is lst)

    def fixtures(self):
        out = ["; AUTOGENERATED by browser_scroll_test.py - DO NOT EDIT", "",
               "B_STACK_SIZE    .EQU %d" % B_STACK_SIZE, "",
               "TB_SI_CASES"]
        for dx, dy, r8, seed in self.si_cases:
            out.append("                .DW     0x%s, 0x%s, 0x%s, 0x%s"
                       % (h4(dx), h4(dy), h4(r8), h4(seed)))
        out += ["                .DW     0", "", "TB_SESSION_TAB"]
        for i, s in enumerate(self.sessions):
            lst = self.list_label(s.lst) if s.mode == FRESH else "0"
            out.append("                .DW     %d, %s, %d, %d, TB_SCRIPT_%d"
                       % (s.mode, lst, s.dy, s.pos, i))
        out += ["                .DW     0", ""]
        for i, lst in enumerate(self.lists):
            out += ["TB_LIST_%d       .DW     %d" % (i, len(lst))]
            for name, is_dir in lst:
                out.append("                .DW     %d" % int(is_dir))
                for k in range(0, len(name), 60):
                    out.append('                .ASCII_%s "%s"'
                               % ("W" if k + 60 >= len(name) else "P",
                                  name[k:k + 60]))
            out.append("")
        for i, s in enumerate(self.sessions):
            out.append("TB_SCRIPT_%d" % i)
            for k in range(0, len(s.keys), 16):
                out.append("                .DW     " + ", ".join(
                    "0x" + h4(key) for key in s.keys[k:k + 16]))
            out += ["                .DW     0", ""]
        return "\n".join(out) + "\n"


# ---------------------------------------------------------------------------
# Building the firmware
# ---------------------------------------------------------------------------

class Firmware:
    """Builds the testbed with the given code and fixtures in a directory of
    its own (the asm wrapper of QNICE uses a fixed temporary file name, so
    the test calls the preprocessor and the assembler itself)."""

    def __init__(self, directory, code, fixtures):
        self.dir = directory
        os.makedirs(directory, exist_ok=True)
        with open(os.path.join(directory, CODE), "w") as f:
            f.write(code)
        with open(os.path.join(directory, FIXTURES), "w") as f:
            f.write(fixtures)
        cpp = shutil.which("cc") or shutil.which("gcc")
        if not cpp:
            raise TestError("neither cc nor gcc found: the C preprocessor is "
                            "needed to assemble the firmware")
        res = subprocess.run([cpp, "-xc", "-E", "-I", directory,
                              os.path.join(HERE, FW + ".asm")],
                             capture_output=True, timeout=120)
        if res.returncode != 0:
            raise TestError("the C preprocessor failed:\n"
                            + res.stderr.decode("latin-1")[-2000:])
        src = os.path.join(directory, "fw.asm")
        with open(src, "wb") as f:
            f.write(b"\n".join(l for l in res.stdout.split(b"\n")
                               if not l.startswith(b"#")) + b"\n")
        out = os.path.join(directory, "fw.out")
        res = subprocess.run([QASM, src, out], cwd=directory,
                             capture_output=True, timeout=120)
        if res.returncode != 0 or not os.path.exists(out):
            raise TestError("the assembler failed:\n" + (
                res.stdout + res.stderr).decode("latin-1")[-3000:])
        rom = os.path.join(directory, "fw.rom")
        res = subprocess.run([QASM2ROM, out, rom], capture_output=True,
                             timeout=120)
        if res.returncode != 0 or not os.path.exists(rom):
            raise TestError("qasm2rom failed:\n" + (
                res.stdout + res.stderr).decode("latin-1")[-3000:])
        lis = read_text(os.path.join(directory, "fw.lis"))
        tail = lis[min(lis.index(n) for n in ("EQU-list:", "Label-list:")
                       if n in lis):]
        self.sym = {m.group(1): int(m.group(2), 16) for m in
                    re.finditer(r"(\S+)\s*:\s*0x([0-9A-Fa-f]{4})\b", tail)}
        self.rom_words = 0
        for number, line in enumerate(read_text(out).split("\n")):
            if not line.strip():
                continue
            addr = int(line.split()[0], 16)
            if addr == number == self.rom_words:
                self.rom_words += 1
        if self.rom_words > 0x7000:
            raise TestError("the firmware of the test has %d words, the ROM "
                            "ends at 0x7000" % self.rom_words)
        with open(rom) as f:
            self.rom = "\n".join(f.read().split("\n")[:self.rom_words]) + "\n"


# ---------------------------------------------------------------------------
# The simulator
# ---------------------------------------------------------------------------

def stop_simulation(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass                        # it is gone already


class Simulator:
    """Analyzes and elaborates the design once; runs it for a firmware in a
    directory of its own, because the design opens its ROMs by file names
    that are relative to the working directory."""

    def __init__(self, kind, work):
        self.kind = kind
        self.work = work
        self.lib = os.path.join(work, "lib")
        os.makedirs(self.lib)
        files = []
        for rel in VHDL:
            src = os.path.join(REPO, *rel.split("/"))
            name = os.path.basename(rel)
            text = None
            if name == "sdcard.vhd":
                s = re.search(r"^library.*?^end\s+(entity\s+)?sdcard\s*;",
                              read_text(src), re.S | re.M | re.I)
                if not s:
                    raise TestError("entity sdcard not found in " + src)
                text = s.group(0) + "\n" + SDCARD_STUB
            elif name in VHDL_PATCHES:
                text = read_text(src)
                for rx, rep in VHDL_PATCHES[name]:
                    text, n = re.subn(rx, rep, text)
                    if n == 0:
                        raise TestError("the patch for %s does not apply"
                                        % name)
            if text is not None:
                src = os.path.join(self.lib, name)
                with open(src, "w", encoding="latin-1") as f:
                    f.write(text)
            files.append(src)
        files.append(os.path.join(HERE, TB + ".vhd"))

        # the names of the ROM files, relative to the working directory
        selected = re.search(r"constant\s+QNICE_FIRMWARE\s*:\s*string\s*:=\s*"
                             r"(\w+)\s*;", read_text(GLOBALS_VHDL))
        if not selected:
            raise TestError("cannot read QNICE_FIRMWARE from " + GLOBALS_VHDL)
        self.rom_name = vhdl_constant(GLOBALS_VHDL, selected.group(1),
                                      "string")
        self.strrom_name = vhdl_constant(WRAPPER_VHDL, "C_STRROM_FILE",
                                         "string")
        self.depth = 0
        for name in (self.rom_name, self.strrom_name):
            parts = name.split("/")
            ups = len([p for p in parts if p == ".."])
            if parts[:ups] != [".."] * ups or ".." in parts[ups:]:
                raise TestError("unexpected ROM file name " + name)
            self.depth = max(self.depth, ups)

        if kind == "nvc":
            base = [NVC_BIN, "--std=2008", "--ieee-warnings=off",
                    "--work=work:" + os.path.join(self.lib, "work")]
            steps = [base + ["-a", "--relaxed"] + files, base + ["-e", TB]]
            self.command = base + ["-r", "--exit-severity=failure", TB]
        else:
            opts = ["--std=08", "-frelaxed", "-fsynopsys",
                    "--workdir=" + self.lib]
            version = subprocess.run([GHDL_BIN, "--version"],
                                     capture_output=True,
                                     text=True).stdout.lower()
            if "llvm" in version or "gcc" in version:
                opts.insert(0, "-O2")
            steps = [[GHDL_BIN, "-a"] + opts + files,
                     [GHDL_BIN, "-e"] + opts + ["-o", os.path.join(
                         self.lib, TB), TB]]
            self.command = [os.path.join(self.lib, TB),
                            "--ieee-asserts=disable", "--max-stack-alloc=0"]
        # nvc reads the firmware ROM file at elaboration already (to size
        # the ROM of block_rom.vhd): elaborate with a ROM of the maximum
        # size; every firmware is padded to that size
        elab = self.rundir(os.path.join(self.lib, "elab"), "0" * 16 + "\n")
        for step in steps:
            res = subprocess.run(step, cwd=elab, capture_output=True,
                                 text=True, timeout=1800)
            if res.returncode != 0:
                raise TestError("%s %s failed:\n%s" % (
                    kind, step[len(base) if kind == "nvc" else 1],
                    (res.stdout + res.stderr)[-3000:]))

    def rundir(self, directory, rom):
        """Creates the directory tree in which the ROM file names of the
        design point to the firmware; returns the working directory."""
        run = os.path.join(directory, *["run%d" % i for i in range(self.depth)])
        os.makedirs(run, exist_ok=True)
        lines = rom.count("\n")
        rom += ("0" * 16 + "\n") * (ROM_LINES - lines)
        for name, content in ((self.rom_name, rom), (self.strrom_name, "00\n")):
            path = os.path.normpath(os.path.join(run, name))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        return run

    def start(self, run, errors):
        """Starts the simulation in a session of its own (ghdl -r starts the
        simulation as a child process: stopping it means stopping both)."""
        return subprocess.Popen(self.command, cwd=run, stdout=subprocess.PIPE,
                                stderr=errors, text=True, encoding="latin-1",
                                start_new_session=True)


# ---------------------------------------------------------------------------
# The output of a simulation
# ---------------------------------------------------------------------------

class Record:
    """What the firmware reported after one marker: the words of the log
    port, the characters of the UART and the dumps of the video RAM (each a
    complete image of 2048 words)."""

    def __init__(self, marker):
        self.marker = marker
        self.log = []
        self.uart = []
        self.dumps = []

    def key(self):
        return (self.marker, self.log, self.uart, self.dumps)

    def __eq__(self, other):
        return self.key() == other.key()


class Output:
    """Parses the output of a simulation line by line."""

    def __init__(self, vram_words):
        self.image = [0] * vram_words
        self.records = []
        self.end = None             # the X line, split
        self.junk = []              # lines that are not part of the protocol

    def feed(self, line):
        """Returns the record that the line completed, if any."""
        done = None
        if line.startswith("M "):
            done = self.records[-1] if self.records else None
            self.records.append(Record(int(line[2:], 16)))
        elif line.startswith("X "):
            done = self.records[-1] if self.records else None
            self.end = line.split()
        elif line.startswith("D "):
            parts = line.split()
            base = int(parts[1]) * CHUNK
            for i, word in enumerate(parts[2:]):
                self.image[base + i] = int(word, 16)
        elif not self.records:
            if line.strip():
                self.junk.append(line)
        elif line.startswith("E "):
            self.records[-1].dumps.append(tuple(self.image))
        elif line.startswith("L "):
            self.records[-1].log.append(int(line[2:], 16))
        elif line.startswith("U "):
            self.records[-1].uart.append(int(line[2:], 16) & 0xFF)
        elif line.strip():
            self.junk.append(line)
        return done


# ---------------------------------------------------------------------------
# The model: what the browser must show and hold, derived from the list,
# the geometry and the keys, independently of the firmware
# ---------------------------------------------------------------------------

class Geometry:
    """The screen of the core, from globals.vhd: SCR$INIT reads it from the
    sysinfo device of qnice_wrapper.vhd, where the main window of the Shell
    is the whole screen."""

    def __init__(self):
        dx = vhdl_constant(GLOBALS_VHDL, "VGA_DX", "natural")
        dy = vhdl_constant(GLOBALS_VHDL, "VGA_DY", "natural")
        fx = vhdl_constant(GLOBALS_VHDL, "FONT_DX", "natural")
        fy = vhdl_constant(GLOBALS_VHDL, "FONT_DY", "natural")
        self.dx, self.dy = dx // fx, dy // fy
        self.words = 1
        while self.words < self.dx * self.dy:
            self.words *= 2             # 2 ** VRAM_ADDR_WIDTH


def displayed(name, width):
    """The characters that SHOW_DIR and SCR$PRINTSTR put on a row: a name
    longer than the row ends with an ellipsis, < and > become the directory
    characters of the font."""
    if len(name) > width:
        name = name[:width - 3] + "..."
    return [DIR_L if c == "<" else DIR_R if c == ">" else ord(c)
            for c in name]


def model_screen(geo, dy, lst, head, cursor, rest):
    """The complete video RAM: FRAME_FULLSCR (SCR$CLR and the frame of the
    main window, dy rows high), the entries from index head on in the rows
    of the window, the selected row (cursor) inverted. The words behind the
    screen keep what was there before (rest)."""
    img = list(rest)
    std, inv = COL_STD << 8, COL_INV << 8
    for i in range(geo.dx * geo.dy):
        img[i] = std
    dx = geo.dx
    img[0] = std | FC["TL"]
    img[dx - 1] = std | FC["TR"]
    img[(dy - 1) * geo.dx] = std | FC["BL"]
    img[(dy - 1) * geo.dx + dx - 1] = std | FC["BR"]
    for x in range(1, dx - 1):
        img[x] = std | FC["SH"]
        img[(dy - 1) * geo.dx + x] = std | FC["SH"]
    for y in range(1, dy - 1):
        img[y * geo.dx] = std | FC["SV"]
        img[y * geo.dx + dx - 1] = std | FC["SV"]
    for y in range(1, dy - 1):
        index = head + y - 1
        attr = inv if y - 1 == cursor else std
        chars = displayed(lst[index][0], dx - 2) if index < len(lst) else []
        for x in range(1, dx - 1):
            img[y * geo.dx + x] = attr | (chars[x - 1] if x - 1 < len(chars)
                                          else 0)
    return img


def heap_addresses(lst, base):
    """Address of every element that the DIRBROWSE_READ stub builds, and the
    end of the heap: NEXT, PREV, DATA_SIZE, name, 0, flag, two cluster
    words."""
    out = []
    for name, _ in lst:
        out.append(base)
        base += 3 + len(name) + 1 + 3
    return out, base


class Browser:
    """The state of SELECT_FILE as the code defines it: n (R1), rows (R2),
    the index of the visible head (R3), the selected row (R4), the amount of
    shown entries (R5), the absolute index (R6) and the case (R7). Starts
    from the absolute index pos like _S_BROWSE_START."""

    def __init__(self, lst, rows, pos):
        self.lst, self.n, self.rows = lst, len(lst), rows
        if rows > pos:                          # case 1
            self.head, self.cur, self.case = 0, pos, 0
            self.shown = min(self.n, rows)
        else:                                   # case 2
            self.case = 2
            first = pos // rows * rows
            self.cur = pos % rows
            self.shown = first + rows
            if self.shown > self.n:
                under = self.shown - self.n
                first -= under
                self.cur += under
                self.shown = self.n
            self.head = first
        self.abs = pos
        self.result = None                      # (R9, absolute index)

    def visible(self):
        return min(self.rows, self.n - self.head)

    def scroll(self, amount):
        self.head += amount
        self.abs += amount
        self.shown += amount

    def key(self, key):
        n, rows = self.n, self.rows
        if key == KEY_UP:
            if self.cur > 0:
                self.cur -= 1
                self.abs -= 1
            elif self.shown > rows:
                self.scroll(-1)
        elif key == KEY_DOWN:
            if self.cur == n - 1:
                pass
            elif self.cur == rows - 1:
                if self.shown != n:
                    self.scroll(1)
            else:
                self.cur += 1
                self.abs += 1
        elif key == KEY_LEFT:
            if self.shown - rows <= 0 or self.head == 0:
                self.cur, self.abs = 0, 0
            else:
                self.scroll(-min(self.head, rows))
        elif key == KEY_RIGHT:
            rest = n - self.shown
            if rest == 0:
                self.abs = n - 1
                self.cur = rows - 1 if n > rows else n - 1
            else:
                self.scroll(min(rest, rows))
        elif key == KEY_RETURN:
            if self.lst[self.head + self.cur][1]:
                raise TestError("a script presses Return on a directory")
            self.result = (0, self.abs)
        elif key == KEY_RUNSTOP:
            self.result = (2, self.abs)


# ---------------------------------------------------------------------------
# Lists and key scripts
# ---------------------------------------------------------------------------

WORDS = ["Turrican", "Giana", "Sisters", "Last", "Ninja", "Boulder", "Dash",
         "Maniac", "Mansion", "Paradroid", "Elite", "Impossible", "Mission",
         "Wizball", "Uridium", "Commando", "Katakis", "Armalyte", "Delta",
         "Hawkeye", "Nebulus", "Barbarian", "Bruce", "Lee", "Zak"]
EXTENSIONS = [".D64", ".PRG", ".CRT", ".d81", ".g64", ".T64"]


def make_name(rng, index, length, is_dir):
    """A name of exactly length characters (with < and > for a directory)
    that contains its index, so that every entry is unique."""
    inner = length - 2 if is_dir else length
    if inner <= 3:
        base = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"[index % 26] + "0123456789"[
            index // 26 % 10] + "!"
        text = base[:inner]
    else:
        text = "%02d " % (index % 100)
        while len(text) < inner:
            text += rng.choice(WORDS) + rng.choice([" ", "_", "-", ".", " "])
        text = text[:inner]
        if not is_dir and inner >= 8:
            text = text[:inner - 4] + rng.choice(EXTENSIONS)
    return ("<%s>" % text if is_dir else text), is_dir


def make_list(n, seed, width, dirs=3, light=False):
    """n entries: a few directories, then files; the lengths cycle through
    1 character, typical names, exactly the width of a row, one more, and far
    longer, so that neighbors differ in length (light: mostly typical
    names)."""
    rng = random.Random(seed)
    dir_lengths = [3, width, width + 1, 12, 70]
    file_lengths = [1, 14, width, 2, width + 1, 9, 110, 22, width - 1, 3,
                    60, 17, width + 2, 30, 5]
    if light:
        file_lengths = [8, 1, 12, 6, width + 1, 9, 2, 7, 14, 5, width, 10,
                        11, 3, 13, 6, 120, 8, 9, 4, 10, 2]
    out = []
    for i in range(n):
        if i < dirs:
            out.append(make_name(rng, i, dir_lengths[(i + seed) %
                                                     len(dir_lengths)], True))
        else:
            out.append(make_name(rng, i, file_lengths[(i + seed) %
                                                      len(file_lengths)],
                                 False))
    return out


class Script:
    """Builds the sessions of a chain (one FRESH session and the CONT
    sessions that follow it) with the model, so that a script can ask where
    the browser is."""

    def __init__(self, name, lst, rows, dy=0, pos=0):
        self.name, self.lst, self.rows, self.dy = name, lst, rows, dy
        self.sessions = []
        self.start(FRESH, pos)

    def start(self, mode, pos):
        self.b = Browser(self.lst, self.rows, pos)
        self.keys = []
        self.mode, self.pos = mode, pos

    def press(self, key, times=1):
        for _ in range(times):
            self.keys.append(key)
            self.b.key(key)

    def walk_down_up(self, extra=2):
        """Cursor down to the last entry, then up to the first one, each
        followed by keys that are ignored at that end."""
        self.press(KEY_DOWN, self.b.n - 1 - self.b.abs + extra)
        self.press(KEY_UP, self.b.n - 1 + extra)

    def pages(self, extra=2):
        """Page down to the end and up to the top."""
        while self.b.n - self.b.shown > 0:
            self.press(KEY_RIGHT)
        self.press(KEY_RIGHT, extra)
        while self.b.head > 0:
            self.press(KEY_LEFT)
        self.press(KEY_LEFT, extra)

    def goto(self, index):
        while self.b.abs < index:
            self.press(KEY_DOWN)
        while self.b.abs > index:
            self.press(KEY_UP)

    def random_walk(self, rng, amount):
        keys = [KEY_DOWN] * 40 + [KEY_UP] * 40 + [KEY_RIGHT] * 7 + \
            [KEY_LEFT] * 7 + [KEY_SPACE, KEY_HELP, KEY_F1, 0x8000]
        for _ in range(amount):
            self.press(rng.choice(keys))

    def end(self, how):
        """Ends the session with Run/Stop or with Return on a file (the
        nearest file below the cursor, or above it); the next session
        continues where this one left the browser."""
        if how == "return":
            down = [i for i in range(self.b.abs, self.b.n)
                    if not self.lst[i][1]]
            self.goto(down[0] if down else max(
                i for i in range(self.b.n) if not self.lst[i][1]))
            self.press(KEY_RETURN)
        else:
            self.press(KEY_RUNSTOP)
        self.sessions.append(Session(self.mode, self.lst, self.keys, self.dy,
                                     self.pos, self.name))
        self.start(CONT, self.b.result[1])


def make_jobs(geo, more):
    """Job 0 is the job of the mutants: the direct test of SCR$SCROLLINNER,
    windows of 1, 2 and 3 rows and the lists of 32 and 33 entries. The other
    chains are distributed over the jobs 1 to 4 by their estimated cost."""
    rows = geo.dy - 2
    width = geo.dx - 2
    jobs = [Job(0, "mutant job")]
    j0 = jobs[0]
    # direct test of SCR$SCROLLINNER: the geometry of the core, windows of
    # one and two inner rows, a narrow one and one of a single column; R8 =
    # 1 moves up, everything else down
    seed = 0x1357
    for dx, dy, dirs in ((geo.dx, geo.dy, (1, 0xFFFF, 0, 2)),
                         (geo.dx, 3, (1, 0xFFFF)), (geo.dx, 4, (1, 0xFFFF)),
                         (10, 6, (1, 0xFFFF)), (3, 5, (1, 0xFFFF))):
        for r8 in dirs:
            j0.si_cases.append((dx, dy, r8, seed))
            seed = (seed * 5 + 0x0F1D) & 0xFFFF

    chains = []
    rng = random.Random(273)

    # rows + 1 and rows + 2: scrolls and page scrolls by one and by two
    for n in (rows + 1, rows + 2):
        s = Script("%d entries" % n, make_list(n, n, width), rows)
        s.walk_down_up()
        s.pages()
        s.press(KEY_DOWN, rows + 3)
        s.press(KEY_RIGHT)
        s.press(KEY_UP, rows + 2)
        s.press(KEY_LEFT)
        s.end("runstop")
        s.press(KEY_DOWN)
        s.end("return")
        chains.append((0, s))

    # small windows: 1, 2 and 3 rows
    for small_rows, n in ((1, 5), (2, 6), (3, 8)):
        s = Script("window of %d rows, %d entries" % (small_rows, n),
                   make_list(n, n, width, dirs=2), small_rows,
                   dy=small_rows + 2)
        s.walk_down_up()
        s.pages()
        s.end("runstop")
        s.random_walk(rng, 30)
        s.end("return")
        chains.append((0, s))

    # rows - 1 and rows: nothing scrolls
    for n in (rows - 1, rows):
        s = Script("%d entries" % n, make_list(n, n, width), rows)
        s.walk_down_up()
        s.pages()
        s.press(KEY_SPACE)
        s.press(KEY_HELP)
        s.press(KEY_F1)
        s.press(KEY_RIGHT)
        s.press(KEY_UP, 3)
        s.end("return")
        s.press(KEY_LEFT)
        s.end("runstop")
        chains.append((None, s))

    # 2 x rows, 2 x rows + 1 and about 100 entries: every one-line scroll in
    # both directions (down from the first entry, up from the last one), the
    # pages and mixed sequences. These lists have more typical names and
    # fewer long ones: every scroll of the reference build redraws the page,
    # and the long names are the expensive ones.
    lists = {n: make_list(n, n, width, dirs=4 if n < 100 else 6, light=True)
             for n in (2 * rows, 2 * rows + 1, 100)}
    for n in (2 * rows, 2 * rows + 1, 100):
        lst = lists[n]
        s = Script("%d entries, down" % n, lst, rows)
        s.press(KEY_DOWN, n - 1 + 2)
        s.end("runstop")
        s.pages()
        s.end("return")
        chains.append((None, s))
        s = Script("%d entries, up" % n, lst, rows, pos=n - 1)
        s.press(KEY_UP, n - 1 + 2)
        s.end("runstop")
        # the page scroll by exactly one entry in both directions: the
        # head one entry before the last page, then before the first one
        while s.b.n - s.b.shown > 0:
            s.press(KEY_RIGHT)
        s.press(KEY_RIGHT)
        s.press(KEY_UP, rows)
        s.press(KEY_RIGHT)
        s.press(KEY_LEFT, n // rows + 1)
        s.press(KEY_DOWN, rows)
        s.press(KEY_LEFT)
        s.end("return")
        chains.append((None, s))
    lst100 = lists[100]

    # a start in the middle of the list (case 2 of _S_BROWSE_START) and a
    # mixed sequence
    s = Script("100 entries from 50", lst100, rows, pos=50)
    for key, times in ((KEY_RIGHT, 1), (KEY_UP, 3), (KEY_DOWN, 40),
                       (KEY_LEFT, 1), (KEY_DOWN, 2), (KEY_UP, 33),
                       (KEY_RIGHT, 2), (KEY_DOWN, 5), (KEY_LEFT, 3),
                       (KEY_UP, 2)):
        s.press(key, times)
    s.end("return")
    s.press(KEY_DOWN, 3)
    s.end("runstop")
    chains.append((None, s))

    # seeded random walks over all four cursor keys and a few ignored keys
    walks = [(100, 120, 1), (2 * rows + 1, 100, 2), (rows + 2, 100, 3),
             (rows + 1, 50, 4)]
    if more:
        walks += [(100, 400, 5), (100, 400, 6), (2 * rows, 300, 7),
                  (rows + 1, 200, 8), (75, 400, 9), (2 * rows + 1, 300, 10)]
    for n, amount, seed in walks:
        lst = lst100 if n == 100 else make_list(n, 1000 + seed, width,
                                                 dirs=5)
        s = Script("random walk %d over %d entries" % (seed, n), lst, rows)
        wrng = random.Random(seed)
        s.random_walk(wrng, amount // 2)
        s.end("return")
        s.random_walk(wrng, amount - amount // 2)
        s.end("runstop")
        chains.append((None, s))

    # distribute: job 0 takes its own chains, the others go to the jobs 1 to
    # 4 with the lowest estimated cost so far
    jobs += [Job(i, "job %d" % i) for i in range(1, 5)]
    for target, s in chains:
        if target == 0:
            for session in s.sessions:
                j0.add(session)
    rest = sorted((c for c in chains if c[0] is None),
                  key=lambda c: -chain_cost(c[1], geo, True))
    for _, s in rest:
        job = min(jobs[1:], key=lambda j: j.cost)
        for session in s.sessions:
            job.add(session)
        job.cost += chain_cost(s, geo, True)
    for job in jobs:
        job.cost = [job_cost(job, geo, ref) for ref in (False, True)]
    return jobs


# Estimated costs in clock cycles: they order the simulations and set their
# time limits
COST_SESSION = 120000                   # frame, clear, first draw overhead
COST_KEY = 2000                         # key, report, dump
COST_ROW = 1700                         # an entry printed by SHOW_DIR
COST_CHAR = 220                         # a character printed
COST_CLEAR = 18000                      # SCR$CLRINNER
COST_SCROLL = 18000                     # SCR$SCROLLINNER
COST_SI = 50000                         # a case of the direct test


def draw_cost(lst, head, rows, width):
    return COST_CLEAR + sum(COST_ROW + COST_CHAR * min(len(lst[i][0]), width)
                            for i in range(head, min(head + rows, len(lst))))


def session_cost(session, geo, ref):
    rows = (session.dy or geo.dy) - 2
    width = geo.dx - 2
    return COST_SESSION + len(session.keys) * COST_KEY + session.draws(
        rows, width, ref)


def chain_cost(script, geo, ref):
    return sum(session_cost(s, geo, ref) for s in script.sessions)


def job_cost(job, geo, ref):
    return 200000 + COST_SI * len(job.si_cases) + sum(
        session_cost(s, geo, ref) for s in job.sessions)


# ---------------------------------------------------------------------------
# Running the simulations
# ---------------------------------------------------------------------------

class Run:
    """One simulation: a build (real, reference or a mutant) of a job."""

    def __init__(self, test, build, job, fw, expected=None):
        self.test, self.build, self.job, self.fw = test, build, job, fw
        self.expected = expected        # records that must come, in order
        self.out = Output(test.geo.words)
        self.failure = None             # first difference to the expected
        self.stuck = None
        self.seconds = 0
        self.returncode = None
        self.errors = ""
        self.limit = None               # seconds; default from the cost

    @property
    def name(self):
        return "%s, %s" % (self.build, self.job.name)

    def compare(self, record):
        """Stops a run with expected records at the first difference."""
        i = len(self.out.records) - 2 if self.out.end is None else \
            len(self.out.records) - 1
        if i >= len(self.expected):
            self.failure = "more output than the real build"
        elif record != self.expected[i]:
            exp = self.expected[i]
            recs = self.out.records[:i + 1]
            session = [r.marker - MK_SESSION for r in recs
                       if r.marker & 0xFF00 == MK_SESSION]
            if exp.marker & 0xFF00 == MK_SI:
                place = "direct test case %d" % (exp.marker - MK_SI)
                names = SI_NAMES
            elif exp.marker == MK_SNAP and session:
                k = 0
                for r in reversed(recs[:-1]):
                    if r.marker != MK_SNAP:
                        break
                    k += 1
                place = where(self.job, session[-1], k)
                names = SNAP_NAMES
            else:
                place = "record %d (marker %s)" % (i, h4(record.marker))
                names = RET_NAMES
            if record.marker == MK_FATAL:
                what = "the firmware called FATAL"
            elif record.marker != exp.marker:
                what = "marker %s instead of %s" % (h4(record.marker),
                                                    h4(exp.marker))
            elif record.log != exp.log:
                what = describe_log(record.log, exp.log, names)
            elif record.dumps != exp.dumps and record.dumps and exp.dumps:
                k = next(n for n, (a, b) in enumerate(zip(record.dumps,
                                                          exp.dumps))
                         if a != b) if len(record.dumps) == len(
                             exp.dumps) else 0
                what = "video RAM: " + describe_image(
                    record.dumps[k], exp.dumps[k], self.test.geo)
            else:
                what = "the output differs"
            self.failure = "%s: %s" % (place, what)
        return self.failure is None

    def execute(self, sim, work):
        directory = os.path.join(work, "run_" + re.sub(r"\W+", "_",
                                                       self.name))
        run = sim.rundir(directory, self.fw.rom)
        limit = self.limit or max(300, 4 * self.job.cost[
            self.build == "reference"] / 50000)
        start = time.time()
        active = [start]
        with open(os.path.join(directory, "stderr.txt"), "w") as err:
            proc = sim.start(run, err)
            self.test.processes.append(proc)

            def watchdog():
                while proc.poll() is None:
                    time.sleep(1)
                    if time.time() - active[0] > QUIET_LIMIT:
                        self.stuck = "no output for %d s" % QUIET_LIMIT
                    elif time.time() - start > limit:
                        self.stuck = "not finished after %d s" % limit
                    if self.stuck:
                        stop_simulation(proc)
                        return

            threading.Thread(target=watchdog, daemon=True).start()
            copy = open(os.path.join(directory, "stdout.txt"), "w") \
                if self.test.keep else None
            for line in proc.stdout:
                active[0] = time.time()
                if copy:
                    copy.write(line)
                done = self.out.feed(line.rstrip("\r\n"))
                if done is not None and self.expected is not None and \
                        not self.compare(done):
                    stop_simulation(proc)
                    break
            if copy:
                copy.close()
            proc.stdout.close()
            proc.wait()
        self.returncode = proc.returncode
        self.errors = read_text(os.path.join(directory, "stderr.txt"))
        self.seconds = time.time() - start
        if not self.test.keep:
            shutil.rmtree(directory, ignore_errors=True)
        return self

    def problem(self):
        """Why the run did not end as it should, or None."""
        if self.failure:
            return self.failure
        if self.stuck:
            return "stopped: " + self.stuck
        if self.out.junk:
            return "unexpected output: " + self.out.junk[0][:200]
        if self.out.end is None:
            errors = "\n".join(l for l in self.errors.split("\n")
                               if l.strip())
            return "the simulation ended without a result (exit code %s)%s" \
                % (self.returncode, ":\n" + errors[-1500:] if errors else "")
        markers = [r.marker for r in self.out.records]
        if MK_FATAL in markers:
            r = self.out.records[markers.index(MK_FATAL)]
            return "the firmware called FATAL (R8 = %s, R9 = %s)" % tuple(
                h4(v) for v in (r.log + [0, 0])[:2])
        if MK_OVER in markers:
            return "the browser was still running after the last key of " \
                "the script of session %d" % sum(
                    1 for m in markers[:markers.index(MK_OVER)]
                    if m & 0xFF00 == MK_SESSION)
        if self.out.end[1] != "END":
            return "the simulation ended with " + self.out.end[1]
        if self.expected is not None and \
                len(self.out.records) != len(self.expected):
            return "%d records instead of %d" % (len(self.out.records),
                                                 len(self.expected))
        return None

    def cycles(self):
        return int(self.out.end[2]) if self.out.end and \
            len(self.out.end) > 2 else 0


def run_all(test, runs):
    """Runs the simulations, the most expensive ones first, in at most
    test.parallel processes at a time."""
    runs = sorted(runs, key=lambda r: -r.job.cost[r.build == "reference"])
    with concurrent.futures.ThreadPoolExecutor(test.parallel) as pool:
        futures = [pool.submit(r.execute, test.sim, test.work) for r in runs]
        try:
            for future in concurrent.futures.as_completed(futures):
                r = future.result()
                if test.verbose:
                    print("  %-34s %6.1f million clock cycles in %4d s%s"
                          % (r.name, r.cycles() / 1e6, r.seconds,
                             "" if r.problem() is None else ": " +
                             r.problem().split("\n")[0]))
                    sys.stdout.flush()
        except BaseException:           # for example Ctrl-C
            for proc in test.processes:
                stop_simulation(proc)
            raise
    return runs


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

SNAP_NAMES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "SP - 3",
              "register bank", "SCR$CUR_X", "SCR$CUR_Y", "M2M$RAMROM_DEV",
              "M2M$RAMROM_4KWIN"]
RET_NAMES = ["R8", "R9", "SP", "SP before the call", "FB_HEAD", "FB_STACK",
             "absolute index on the stack of the browser"]
SI_NAMES = ["SR", "R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10",
            "R11", "R12", "M2M$RAMROM_DEV", "M2M$RAMROM_4KWIN", "R0", "SP",
            "SP before the call", "SCR$CUR_X", "SCR$CUR_Y"] + \
    ["stack word SP - %d" % k for k in range(2, SPILL + 1)] + \
    ["R%d two banks above" % k for k in range(8)]


def describe_image(got, exp, geo):
    """First difference of two images of the video RAM, in words."""
    diff = [i for i in range(len(exp)) if got[i] != exp[i]]
    i = diff[0]
    planes = []
    if got[i] & 0xFF != exp[i] & 0xFF:
        planes.append("character %02X instead of %02X" % (got[i] & 0xFF,
                                                         exp[i] & 0xFF))
    if got[i] >> 8 != exp[i] >> 8:
        planes.append("attribute %02X instead of %02X" % (got[i] >> 8,
                                                         exp[i] >> 8))
    return "%d cells differ, the first at row %d column %d (address %d): %s" \
        % (len(diff), i // geo.dx, i % geo.dx, i, ", ".join(planes))


def describe_log(got, exp, names):
    out = []
    for i in range(max(len(got), len(exp))):
        g = h4(got[i]) if i < len(got) else "nothing"
        e = h4(exp[i]) if i < len(exp) else "nothing"
        if g != e:
            out.append("%s = %s instead of %s" % (
                names[i] if i < len(names) else "word %d" % i, g, e))
    return ", ".join(out[:4])


class Walker:
    """Assigns the records of a run to the parts of its job: the cases of
    the direct test, and for every session its records and keys."""

    def __init__(self, run):
        self.run = run
        self.records = run.out.records

    def parts(self):
        recs = self.records
        job = self.run.job
        i = 1 if recs and recs[0].marker == MK_START else 0
        for n, case in enumerate(job.si_cases):
            yield ("si", n, case, recs[i] if i < len(recs) else None)
            i += 1
        for n, session in enumerate(job.sessions):
            group = []
            if i < len(recs) and recs[i].marker == MK_SESSION + n:
                group.append(recs[i])
                i += 1
            while i < len(recs) and recs[i].marker in (MK_READ, MK_SNAP,
                                                       MK_RET):
                group.append(recs[i])
                i += 1
                if group[-1].marker == MK_RET:
                    break
            yield ("session", n, session, group)


def where(job, n, k):
    s = job.sessions[n]
    return "session %d (%s), %s" % (
        n, s.name,
        "before the first key" if k == 0 else "after key %d (%s)" % (
            k, KEY_NAMES.get(s.keys[k - 1], h4(s.keys[k - 1]))))


KEY_NAMES = {KEY_UP: "up", KEY_DOWN: "down", KEY_LEFT: "left",
             KEY_RIGHT: "right", KEY_RETURN: "Return", KEY_RUNSTOP: "Run/Stop",
             KEY_SPACE: "Space", KEY_HELP: "Help", KEY_F1: "F1",
             0x8000: "unknown key"}


def check_differential(real, ref):
    """The real and the reference build must report the same records."""
    job = real.job
    walk_real = list(Walker(real).parts())
    walk_ref = list(Walker(ref).parts())
    for a, b in zip(walk_real, walk_ref):
        if a[0] == "si":
            if a[3] != b[3]:
                return "direct test case %d differs" % a[1]
            continue
        n, ga, gb = a[1], a[3], b[3]
        for k in range(max(len(ga), len(gb))):
            ra = ga[k] if k < len(ga) else None
            rb = gb[k] if k < len(gb) else None
            if ra == rb:
                continue
            if ra is None or rb is None or ra.marker != rb.marker:
                return "session %d: the builds report different steps" % n
            snaps = sum(1 for r in ga[:k] if r.marker == MK_SNAP)
            place = where(job, n, snaps) if ra.marker == MK_SNAP else \
                "session %d, %s" % (n, "return" if ra.marker == MK_RET else
                                    "start")
            names = SNAP_NAMES if ra.marker == MK_SNAP else RET_NAMES
            if ra.log != rb.log:
                return "%s: real %s" % (place, describe_log(ra.log, rb.log,
                                                             names))
            if ra.dumps != rb.dumps:
                return "%s: video RAM of the real build: %s" % (
                    place, describe_image(ra.dumps[0], rb.dumps[0],
                                          real.test.geo))
            return "%s: the output of the UART differs" % place
    if len(walk_real) != len(walk_ref):
        return "the builds report different parts"
    return None


def si_expected(before, dx, dy, r8):
    """SCR$SCROLLINNER on an image: the characters of the inner part move by
    one line, the freed line is cleared, nothing else changes."""
    after = list(before)
    lines = list(range(1, dy - 1))
    if r8 == 1:
        targets = list(zip(lines, lines[1:] + [None]))
    else:
        targets = list(zip(reversed(lines), list(reversed(lines))[1:] +
                           [None]))
    for target, source in targets:
        for x in range(1, dx - 1):
            t = target * dx + x
            ch = before[source * dx + x] & 0xFF if source is not None else 0
            after[t] = (after[t] & 0xFF00) | ch
    return after


def check_model(run):
    """Compares a run with the model. Returns a list of failures."""
    test = run.test
    geo, fw, job = test.geo, run.fw, run.job
    fails = []
    stack_start = fw.sym["VAR$STACK_START"]
    fb_stack = stack_start - 2 - 2      # FB_STACK_INIT - 2 (FB_RE_INIT)
    heap = fw.sym["TB_HEAP"]
    heap_size = fw.sym.get("HEAP_SIZE")
    rest = [0] * geo.words              # the video RAM before a session
    for part in Walker(run).parts():
        if part[0] == "si":
            n, (dx, dy, r8, seed), rec = part[1], part[2], part[3]
            if rec is None or rec.marker != MK_SI + n or len(rec.dumps) != 2:
                fails.append("direct test case %d: no report" % n)
                continue
            before = [(seed + 40503 * i) & 0xFFFF for i in range(geo.words)]
            if list(rec.dumps[0]) != before:
                fails.append("direct test case %d: the pattern was not "
                             "written or read correctly: %s" % (
                                 n, describe_image(rec.dumps[0], before,
                                                   geo)))
                continue
            exp = si_expected(before, dx, dy, r8)
            rest = exp
            if list(rec.dumps[1]) != exp:
                fails.append("direct test case %d (DX %d, DY %d, R8 %s): "
                             "%s" % (n, dx, dy, h4(r8), describe_image(
                                 rec.dumps[1], exp, geo)))
            log = list(rec.log)
            if len(log) > 17:
                log[0] &= 0xFF00                # bank of SR, not the flags
            spb = log[17] if len(log) > 17 else 0
            exp_log = [0x0200] + [0xA000 + k for k in range(1, 8)] + \
                [r8] + [0xA000 + k for k in range(9, 13)] + \
                [VRAM_DATA, 0, 0xA000, spb, spb, 0x1234, 0x2345] + \
                [0x5100 + k for k in range(SPILL - 1, 0, -1)] + \
                [0xB200 + k for k in range(8)]
            if log != exp_log:
                fails.append("direct test case %d (DX %d, DY %d, R8 %s): %s"
                             % (n, dx, dy, h4(r8),
                                describe_log(log, exp_log, SI_NAMES)))
            continue

        n, session, group = part[1], part[2], part[3]
        if not group or group[0].marker != MK_SESSION + n:
            fails.append("session %d: no report" % n)
            break
        rows = (session.dy or geo.dy) - 2
        dy = rows + 2
        lst = session.lst
        addr, end = heap_addresses(lst, heap)
        b = Browser(lst, rows, session.pos)
        uart = []
        snaps = [r for r in group if r.marker == MK_SNAP]
        for r in group:
            uart += r.uart
        exp_uart = [ord(c) for c in "Items in current directory (in hex): "
                    "%04X\n\r" % len(lst)]      # crlf of the Monitor: LF CR
        if uart != exp_uart:
            fails.append("session %d: the UART shows %r" % (
                n, "".join(chr(c) for c in uart)))
        if session.mode == FRESH:
            reads = [r for r in group if r.marker == MK_READ]
            if len(reads) != 1 or reads[0].log != [heap, heap_size, end]:
                fails.append("session %d: DIRBROWSE_READ: %s" % (
                    n, reads[0].log if reads else "not called"))
        elif any(r.marker == MK_READ for r in group):
            fails.append("session %d: DIRBROWSE_READ called although the "
                         "browser continues" % n)
        if len(snaps) != len(session.keys):
            fails.append("session %d: %d rounds of the input loop for %d "
                         "keys" % (n, len(snaps), len(session.keys)))
        for k, snap in enumerate(snaps):
            if k > 0:
                b.key(session.keys[k - 1])
            exp = [b.n, rows, addr[b.head], b.cur, b.shown, b.abs, b.case,
                   stack_start - 6, 0x0400, 1, b.visible() + 1, VRAM_ATTR, 0]
            if snap.log != exp:
                fails.append("%s: %s" % (where(job, n, k), describe_log(
                    snap.log, exp, SNAP_NAMES)))
                break
            img = model_screen(geo, dy, lst, b.head, b.cur, rest)
            if len(snap.dumps) != 1 or list(snap.dumps[0]) != img:
                fails.append("%s: video RAM: %s" % (where(job, n, k), (
                    describe_image(snap.dumps[0], img, geo)
                    if snap.dumps else "no dump")))
                break
        else:
            if snaps:
                b.key(session.keys[len(snaps) - 1])
            rets = [r for r in group if r.marker == MK_RET]
            if not rets or b.result is None:
                fails.append("session %d: SELECT_FILE did not return" % n)
                continue
            ret = rets[0]
            code, index = b.result
            exp = [addr[index] + 3 if code == 0 else 0, code, ret.log[3]
                   if len(ret.log) > 3 else 0, ret.log[3] if len(ret.log) > 3
                   else 0, heap, fb_stack, index]
            if code == 0:
                exp += [ord(c) for c in lst[index][0]] + [0]
            if ret.log != exp:
                fails.append("session %d, return: %s" % (n, describe_log(
                    ret.log, exp, RET_NAMES)))
            img = model_screen(geo, dy, lst, b.head, b.cur, rest)
            if len(ret.dumps) != 1 or list(ret.dumps[0]) != img:
                fails.append("session %d, return: video RAM changed" % n)
    return fails


# ---------------------------------------------------------------------------
# Mutants
# ---------------------------------------------------------------------------

def replace(part, *pairs):
    """A mutant: every old text must occur exactly once in the part."""
    def mutate(parts):
        text = parts[part]
        for old, new in pairs:
            if text.count(old) != 1:
                return None
            text = text.replace(old, new)
        return dict(parts, **{part: text})
    return mutate


I = "\n" + " " * 16      # a new line of code, indented like the sources

# Deliberate defects in SCR$SCROLLINNER and _SCROLL_1LN. Each one must make
# the test fail. Not listed because they cannot be noticed (the behavior is
# the same):
#   * removing one or both branches to _SCROLL_1LN: the scroll then takes the
#     complete redraw, which is the reference build and shows the same;
#   * the last row starting at column 1 instead of SCR$ILX: SCR$ILX is 1
#     whenever the frame starts at column 0, which SCR$CLRINNER,
#     SCR$SCROLLINNER and SELECT_LINE assume as well;
#   * removing the check for a window of one row (CMP 1, R2) in _SCROLL_1LN:
#     SLL$ITERATE by R2 - 1 = 0 elements returns the head, which is then
#     printed at SCR$ILX = 1 on row R2 = 1, the same place as the first row.
MUTANTS = [
    # SCR$SCROLLINNER: geometry and address computations
    ("si_one_line_too_many", replace("screen", (
        "MOVE    @R3, R3                 ; ..2 (frame) minus 1" + I +
        "SUB     3, R3", "MOVE    @R3, R3" + I + "SUB     2, R3"))),
    ("si_one_line_too_few", replace("screen", (
        "MOVE    @R3, R3                 ; ..2 (frame) minus 1" + I +
        "SUB     3, R3", "MOVE    @R3, R3" + I + "SUB     4, R3"))),
    ("si_frame_column_copied", replace("screen", (
        "MOVE    R4, R2                  ; R2: width = DX minus 2 (frame)" +
        I + "SUB     2, R2", "MOVE    R4, R2" + I + "SUB     1, R2"))),
    ("si_one_column_too_few", replace("screen", (
        "MOVE    R4, R2                  ; R2: width = DX minus 2 (frame)" +
        I + "SUB     2, R2", "MOVE    R4, R2" + I + "SUB     3, R2"))),
    ("si_start_in_frame_column", replace("screen", (
        "MOVE    M2M$RAMROM_DATA, R0     ; R0: first char of first line" +
        I + "ADD     R4, R0" + I + "ADD     1, R0",
        "MOVE    M2M$RAMROM_DATA, R0" + I + "ADD     R4, R0"))),
    ("si_wrong_direction", replace("screen", (
        "RBRA    _SCR$SCRLI_D, !Z        ; no: move down",
        "RBRA    _SCR$SCRLI_D, Z"))),
    ("si_attribute_plane", replace("screen", (
        "MOVE    M2M$RAMROM_DEV, R0      ; VRAM: data" + I +
        "MOVE    M2M$VRAM_DATA, @R0" + I + "MOVE    M2M$RAMROM_4KWIN, R0",
        "MOVE    M2M$RAMROM_DEV, R0" + I + "MOVE    M2M$VRAM_ATTR, @R0" + I +
        "MOVE    M2M$RAMROM_4KWIN, R0"))),
    ("si_device_not_selected", replace("screen", (
        "MOVE    M2M$RAMROM_DEV, R0      ; VRAM: data" + I +
        "MOVE    M2M$VRAM_DATA, @R0" + I + "MOVE    M2M$RAMROM_4KWIN, R0",
        "MOVE    M2M$RAMROM_4KWIN, R0"))),
    ("si_window_not_selected", replace("screen", (
        "MOVE    M2M$RAMROM_4KWIN, R0    ; 4k window selector = 0" + I +
        "MOVE    0, @R0\n" + I + "MOVE    SCR$OSM_M_DX, R4        ; R4: DX",
        "MOVE    SCR$OSM_M_DX, R4"))),
    ("si_no_register_bank", replace("screen", (
        "SCR$SCROLLINNER INCRB\n", "SCR$SCROLLINNER MOVE    R0, R0\n"), (
        "_SCR$SCRLI_RET  DECRB\n", "_SCR$SCRLI_RET  MOVE    R0, R0\n"))),
    # SCR$SCROLLINNER: moving up
    ("si_up_source_same_line", replace("screen", (
        "MOVE    R0, R1                  ; R1: source" + I + "ADD     R4, R1",
        "MOVE    R0, R1"))),
    ("si_up_frame_not_skipped", replace("screen", (
        "ADD     2, R0                   ; skip the frame" + I +
        "ADD     2, R1", "ADD     1, R0" + I + "ADD     1, R1"))),
    ("si_up_nothing_moved", replace("screen", (
        "RBRA    _SCR$SCRLI_U3, Z        ; no: only one line",
        "RBRA    _SCR$SCRLI_U3, !Z"))),
    ("si_up_freed_line_kept", replace("screen", (
        "_SCR$SCRLI_U3   MOVE    0, @R0++", "_SCR$SCRLI_U3   ADD     1, R0"))),
    ("si_up_clears_line_above", replace("screen", (
        "_SCR$SCRLI_U3   MOVE    0, @R0++",
        "                SUB     R4, R0\n"
        "_SCR$SCRLI_U3   MOVE    0, @R0++"))),
    # SCR$SCROLLINNER: moving down
    ("si_down_last_line_wrong", replace("screen", (
        "_SCR$SCRLI_D2   ADD     R2, R0", "_SCR$SCRLI_D2   ADD     R4, R0"))),
    ("si_down_frame_not_skipped", replace("screen", (
        "SUB     2, R0                   ; skip the frame" + I +
        "SUB     2, R1", "SUB     1, R0" + I + "SUB     1, R1"))),
    ("si_down_nothing_moved", replace("screen", (
        "RBRA    _SCR$SCRLI_D5, Z        ; no: only one line",
        "RBRA    _SCR$SCRLI_D5, !Z"))),
    ("si_down_freed_line_kept", replace("screen", (
        "_SCR$SCRLI_D5   MOVE    0, @--R0", "_SCR$SCRLI_D5   SUB     1, R0"))),
    ("si_down_one_line_short", replace("screen", (
        "_SCR$SCRLI_D    MOVE    R3, R5", "_SCR$SCRLI_D    MOVE    R3, R5" + I +
        "SUB     1, R5"))),
    # _SCROLL_1LN
    ("s1_page_scroll_takes_it", replace("selectfile", (
        "CMP     1, R10                  ; scroll by one line?" + I +
        "RBRA    _SCROLL_1LN, Z", "CMP     1, R10" + I +
        "RBRA    _SCROLL_1LN, !N"))),
    ("s1_no_scroll", replace("selectfile", (
        "RSUB    SCR$SCROLLINNER, 1      ; move lines, clear new row",
        "MOVE    R0, R0"))),
    ("s1_wrong_direction", replace("selectfile", (
        "_SCROLL_1LN     MOVE    R9, R8",
        "_SCROLL_1LN     XOR     R8, R8" + I + "SUB     R9, R8"))),
    ("s1_entry_after_last_row", replace("selectfile", (
        "MOVE    R2, R10                 ; R10: iterate by R2 - 1 elms." + I +
        "SUB     1, R10", "MOVE    R2, R10"))),
    ("s1_head_on_last_row", replace("selectfile", (
        "CMP     1, R9                   ; new entry on the last row?" + I +
        "RBRA    _SCROLL_1LN_2, !Z       ; no",
        "CMP     1, R9" + I + "RBRA    _SCROLL_1LN_2, 1"))),
    ("s1_row_above_last", replace("selectfile", (
        "MOVE    R2, R12                 ; last row",
        "MOVE    R2, R12" + I + "SUB     1, R12"))),
    ("s1_first_row_column_0", replace("selectfile", (
        "MOVE    1, R8                   ; ..at R8|R12: the head on..",
        "MOVE    0, R8"))),
    ("s1_cursor_y_not_set", replace("selectfile", (
        "MOVE    SCR$CUR_Y, R8           ; SHOW_DIR for R2 lines ends.." + I +
        "MOVE    R2, @R8                 ; ..on the row below the last" + I +
        "ADD     1, @R8", "MOVE    R0, R0"))),
    ("s1_cursor_y_off_by_one", replace("selectfile", (
        "MOVE    R2, @R8                 ; ..on the row below the last" + I +
        "ADD     1, @R8", "MOVE    R2, @R8" + I + "ADD     2, @R8"))),
    ("s1_no_reselect", replace("selectfile", (
        "ADD     1, @R8" + I + "RBRA    _S_SELECT_LOOP, 1       ; reselect "
        "line and continue", "ADD     1, @R8" + I +
        "RBRA    _S_INPUT_LOOP, 1"))),
]


# ---------------------------------------------------------------------------
# The test
# ---------------------------------------------------------------------------

class Test:
    def __init__(self, args, kind):
        self.parallel = args.jobs
        self.more = args.more
        self.keep = args.keep
        self.mutants = not args.no_mutants
        self.only = args.job
        self.kind = kind
        self.verbose = True
        self.processes = []
        self.geo = Geometry()
        self.failures = []

    def fail(self, text):
        self.failures.append(text)
        print("FAIL: " + text)
        sys.stdout.flush()

    def build_all(self, items):
        """items: (directory, code, job); returns the firmwares in order."""
        with concurrent.futures.ThreadPoolExecutor(MAX_JOBS) as pool:
            futures = [pool.submit(self.build_one, *item) for item in items]
            return [f.result() for f in futures]

    def build_one(self, directory, code, job):
        try:
            return Firmware(os.path.join(self.work, directory), code,
                            job.fixtures())
        except TestError as error:
            return error

    def run(self):
        start = time.time()
        geo = self.geo
        parts = real_code()
        reference = reference_code(parts)
        jobs = make_jobs(geo, self.more)
        if self.only:
            jobs = [j for j in jobs if j.number in self.only]
            if not jobs:
                raise TestError("no such job")
            if jobs[0].number != 0:
                self.mutants = False
        lists = {id(s.lst): s.lst for j in jobs for s in j.sessions}
        keys = sum(len(s.keys) for j in jobs for s in j.sessions)
        sessions = sum(len(j.sessions) for j in jobs)
        print("screen: %d x %d characters, %d rows in the window of the "
              "browser, %d words of video RAM" % (geo.dx, geo.dy, geo.dy - 2,
                                                  geo.words))
        print("plan: %d lists (%s entries), %d sessions, %d keys, %d cases of "
              "the direct test, %d jobs, %d mutants%s" % (
                  len(lists), ", ".join(str(n) for n in sorted(
                      set(len(l) for l in lists.values()))), sessions, keys,
                  sum(len(j.si_cases) for j in jobs), len(jobs),
                  len(MUTANTS) if self.mutants else 0,
                  " (--more)" if self.more else ""))
        self.work = tempfile.mkdtemp(prefix="browser_scroll_")
        try:
            print("preparing the simulation with %s ..." % self.kind)
            sys.stdout.flush()
            self.sim = Simulator(self.kind, self.work)
            items = []
            for job in jobs:
                items += [("real%d" % job.number, render_code(parts), job),
                          ("reference%d" % job.number,
                           render_code(reference), job)]
            fws = self.build_all(items)
            for (directory, _, job), fw in zip(items, fws):
                if isinstance(fw, TestError):
                    raise TestError("%s: %s" % (directory, fw))
            print("firmware: %d words; simulating %d jobs x 2 builds in up to "
                  "%d processes, estimated %.0f million clock cycles ..."
                  % (fws[0].rom_words, len(jobs), self.parallel,
                     sum(sum(j.cost) for j in jobs) / 1e6))
            sys.stdout.flush()
            runs = []
            for (directory, _, job), fw in zip(items, fws):
                runs.append(Run(self, "real" if directory.startswith("real")
                                else "reference", job, fw))
            run_all(self, runs)
            ok = {}
            for r in runs:
                problem = r.problem()
                if problem:
                    self.fail("%s: %s" % (r.name, problem))
                ok[(r.build, r.job.number)] = problem is None
            snaps = snaps_ref = compared = 0
            for job in jobs:
                real = next(r for r in runs if r.build == "real" and
                            r.job is job)
                ref = next(r for r in runs if r.build == "reference" and
                           r.job is job)
                if ok[("real", job.number)] and \
                        ok[("reference", job.number)]:
                    diff = check_differential(real, ref)
                    if diff:
                        self.fail("real and reference build, %s: %s"
                                  % (job.name, diff))
                    else:
                        compared += sum(1 for rec in real.out.records
                                        if rec.marker == MK_SNAP)
                for r in (real, ref):
                    if ok[(r.build, job.number)]:
                        fails = check_model(r)
                        for f in fails[:5]:
                            self.fail("model, %s: %s" % (r.name, f))
                        if fails:
                            ok[(r.build, job.number)] = False
                        elif r.build == "real":
                            snaps += sum(1 for rec in r.out.records
                                         if rec.marker == MK_SNAP)
                        else:
                            snaps_ref += sum(1 for rec in r.out.records
                                             if rec.marker == MK_SNAP)
            cycles = [sum(r.cycles() for r in runs if r.build == b)
                      for b in ("real", "reference")]
            print("differential: %d states after a key compared (both planes "
                  "of %d words of video RAM, R1 to R7, SP, register bank, "
                  "SCR$CUR_X/Y, device, window)" % (compared, geo.words))
            print("model: %d states of the real build and %d of the "
                  "reference build match the model, and %d direct test cases "
                  "of SCR$SCROLLINNER in each build" % (
                      snaps, snaps_ref, sum(len(j.si_cases) for j in jobs)))
            print("simulated: %.1f million clock cycles in the real build, "
                  "%.1f million in the reference build"
                  % (cycles[0] / 1e6, cycles[1] / 1e6))
            # The one-line path exists because it is cheap. In a run of all
            # jobs the real build needs about half the clock cycles of the
            # reference build; if it comes close to it, a scroll by one line
            # costs as much as a complete redraw again.
            if not self.only and all(ok.values()) and \
                    cycles[0] > COST_LIMIT * cycles[1]:
                self.fail("cost: the real build needs more than %d %% of the "
                          "clock cycles of the reference build: a scroll by "
                          "one line is not cheaper than a complete redraw"
                          % round(100 * COST_LIMIT))
            if self.mutants:
                if ok[("real", 0)] and ok[("reference", 0)]:
                    self.run_mutants(parts, jobs[0], next(
                        r for r in runs if r.build == "real" and
                        r.job is jobs[0]))
                else:
                    self.fail("mutants: not run, the real build of the "
                              "mutant job failed")
        finally:
            if self.keep:
                print("work directory: " + self.work)
            else:
                shutil.rmtree(self.work, ignore_errors=True)
        print("runtime: %d s" % (time.time() - start))
        return self.failures

    def run_mutants(self, parts, job, real):
        print("mutants: %d, each runs the mutant job (%d sessions, %d keys, "
              "%d direct test cases) until the first difference to the real "
              "build ..." % (len(MUTANTS), len(job.sessions),
                             sum(len(s.keys) for s in job.sessions),
                             len(job.si_cases)))
        sys.stdout.flush()
        start = time.time()
        items, names = [], []
        for name, mutate in MUTANTS:
            mparts = mutate(parts)
            if mparts is None:
                self.fail("mutant %s: its pattern is not found exactly once: "
                          "adapt the mutant" % name)
                continue
            items.append(("mutant_" + name, render_code(mparts), job))
            names.append(name)
        fws = self.build_all(items)
        runs = []
        for name, fw in zip(names, fws):
            if isinstance(fw, TestError):
                self.fail("mutant %s does not assemble: %s"
                          % (name, str(fw)[:300]))
                continue
            r = Run(self, "mutant " + name, job, fw, expected=real.out.records)
            r.limit = 3 * real.seconds + 60
            runs.append(r)
        verbose, self.verbose = self.verbose, False
        run_all(self, runs)
        self.verbose = verbose
        caught = 0
        for r in sorted(runs, key=lambda r: r.build):
            problem = r.problem()
            if problem:
                caught += 1
                print("  %-36s caught: %s" % (r.build[7:], problem.split(
                    "\n")[0][:150]))
            else:
                self.fail("%s not caught" % r.build)
        print("mutants: %d of %d caught in %d s" % (caught, len(MUTANTS),
                                                    time.time() - start))


def stop(signum, frame):
    """SIGTERM ends the test like Ctrl-C: the simulations are stopped and
    the work directory is removed."""
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, stop)
    parser = argparse.ArgumentParser(description="Regression test for the "
                                     "scrolling of the file browser on "
                                     "simulated hardware")
    parser.add_argument("--jobs", type=int,
                        default=max(1, min(MAX_JOBS, (os.cpu_count() or 2)
                                           // 2)),
                        help="simulations that run in parallel, 1 to %d "
                        "(default: %%(default)s)" % MAX_JOBS)
    parser.add_argument("--more", action="store_true",
                        help="longer random walks (about twice the work)")
    parser.add_argument("--sim", choices=["nvc", "ghdl"],
                        help="simulator (default: nvc if installed)")
    parser.add_argument("--no-mutants", action="store_true",
                        help="skip the mutants")
    parser.add_argument("--job", type=int, action="append",
                        help="run only this job (0 is the job of the "
                        "mutants); can be given more than once")
    parser.add_argument("--keep", action="store_true",
                        help="keep the work directory")
    args = parser.parse_args()
    if not 1 <= args.jobs <= MAX_JOBS:
        parser.error("--jobs needs to be between 1 and %d" % MAX_JOBS)
    kind = args.sim or ("nvc" if NVC_BIN else "ghdl" if GHDL_BIN else None)
    if kind is None or (kind == "nvc" and not NVC_BIN) or \
            (kind == "ghdl" and not GHDL_BIN):
        print("BROWSER SCROLL TEST: SKIP (%s not found)"
              % (kind or "nvc and ghdl"))
        return 0
    try:
        for tool in (QASM, QASM2ROM):
            if not os.access(tool, os.X_OK):
                raise TestError("%s is missing: build the QNICE toolchain "
                                "first (AGENTS.md, section 7)" % tool)
        failures = Test(args, kind).run()
    except KeyboardInterrupt:
        print("RESULT: FAIL (interrupted)")
        return 130
    except TestError as error:
        print("FAIL: " + str(error))
        failures = [str(error)]
    print("RESULT: PASS" if not failures else
          "RESULT: FAIL (%d)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
