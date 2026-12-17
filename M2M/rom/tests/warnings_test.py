#!/usr/bin/env python3
"""
Headless test of the warning windows (C64MEGA65 issue #213).

Specification: doc/dev-warnings/SPEC.md. The script cuts the real code out of
the sources on every run and runs it in the QNICE emulator:

  * M2M/rom/warnings.asm             WARN$OPEN, WARN$ASK, WARN$WAIT, texts
  * CORE/m2m-rom/warnings_c64.asm    WARN_INIT, WARN_PRE, the C64 texts
                                     (the RELEASE branch; the testbed
                                     defines RELEASE)
  * OPTM_CB_SEL                      (M2M/rom/options.asm)
  * OSM_SEL_PRE, OSM_SEL_POST        (CORE/m2m-rom/m2m-rom.asm)
  * M2M$GET_SETTING, M2M$SET_SETTING, M2M$FORCE_MENU, SAVE_DEVSEL and
    RESTORE_DEVSEL                   (M2M/rom/tools.asm)
  * VD_ANY_DIRTY                     (M2M/rom/vdrives.asm)
  * CRTROM_G_ID                      (M2M/rom/crts-and-roms.asm)
  * all of screen.asm and keyboard.asm, FRAME_FULLSCR (shell.asm),
    STRROM$OPEN and STRROM$CLOSE (strrom.asm)
  * all of menu.asm: every selection runs through the real OPTM_RUN, so the
    selected states on the heap (OPTM_IR_STDSEL) are changed by menu.asm
    before the callback, as in the Shell. The menu is the menu of
    config.vhd; its dependency feature is off, and the menu starts at the
    level and on the line of the selection.

The hardware is modelled in RAM: the register addresses of the M2M devices
(M2M$CSR, M2M$OSM_XY, M2M$OSM_DXDY, M2M$KEYBOARD, M2M$CFM_ADDR, M2M$CFM_DATA,
M2M$RAMROM_DEV, M2M$RAMROM_4KWIN, the 4k window) and IO$CYC_MID move into a
copy of sysdef.asm. Behind every instruction of the extracted code that
writes to memory through a register the script inserts a call of a trap
routine, which acts like the hardware: a write to M2M$CFM_ADDR shows the
selected bank of the 32 banks of 16 bits in M2M$CFM_DATA, a write to
M2M$CFM_DATA goes into that bank, a write into the 4k window goes into the
character or attribute RAM of the screen that M2M$RAMROM_DEV selects, the
selection SYS_INFO/SYS_BOARD shows the name of the board in the window, and
every write to M2M$CSR is printed. The trap restores all registers and the
flags. The stubs: HANDLE_IO (advances the cycle counter, sets the keyboard
word from a script of the case and prints a hash of the screen if it
changed), VD_DRV_READ (unsaved data of a drive until a given call of
HANDLE_IO), RESET_CORE, HANDLE_MOUNTING, HANDLE_HELP, the CRT/ROM and virtual
drive lookups, LOAD_HDMI_FILTER, FATAL and the screen functions of the menu.
Wrappers around WARN_PRE, WARN$ASK, WARN$WAIT, WARN_INIT and OPTM_CB_SEL
check the register contract (R0 to R12, stack pointer, register bank) and
print the result; wrappers around KEYB$GETKEY (in warnings.asm), OPTM_SHOW
and OSM_SEL_POST print a line per call.

An independent Python model, written from SPEC.md (rules 1 to 3, the notes,
the keys, the flags, cancelling) and from section 2.4 of
doc/dev-scroll/SPEC.md (the key scanner), computes the complete trace of
every case, including the screen: the characters and the attributes of the
window are rendered from the texts of the sources and compared as a hash,
and in some cases as a complete dump. Then the script applies mutants to the
extracted code; each one must make the comparison fail.

The static checks: the flags are numbered 0..6 without a gap, make_rom.sh
exports them correctly, WARN_NUM equals OPTM_FLAGS, every text line has at
most 42 characters, the text ends in line 17 at the latest, the title is in
line 2 and is the one of the table in SPEC.md, and on the complete screen of
every window with every note the text touches neither the frame nor the
separator. In addition the stubs of the
firmware without RELEASE are checked, and that this firmware still
assembles and fits into the RAM.

Usage:  python3 warnings_test.py [--keep] [--no-mutants] [--full] [-v]
        --keep        keep the work folder with the testbed and the traces
        --no-mutants  skip the mutants
        --full        rule 1 on the product of all its settings, with one
                      item of each class of equivalent items (much longer)
        JOBS=n        parallel emulator runs (default 4, at most 6)
Needs:  the QNICE assembler, emulator and monitor.out, see README.md.

done by sy2002 in 2026 and licensed under GPL v3
"""

import concurrent.futures
import itertools
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
QNICE = os.path.join(REPO, "M2M", "QNICE")
ASM = os.path.join(QNICE, "assembler", "asm")
EMU = os.path.join(QNICE, "emulator", "qnice")
MON = os.path.join(QNICE, "monitor", "monitor.out")
QSYSDEF = os.path.join(QNICE, "dist_kit", "sysdef.asm")
MONDEF = os.path.join(QNICE, "dist_kit", "monitor.def")

ROM = os.path.join(REPO, "M2M", "rom")
WARN = os.path.join(ROM, "warnings.asm")
OPTIONS = os.path.join(ROM, "options.asm")
TOOLS = os.path.join(ROM, "tools.asm")
VDRIVES = os.path.join(ROM, "vdrives.asm")
CRTROM = os.path.join(ROM, "crts-and-roms.asm")
SCREEN = os.path.join(ROM, "screen.asm")
SHELL = os.path.join(ROM, "shell.asm")
STRROM = os.path.join(ROM, "strrom.asm")
KEYBOARD = os.path.join(ROM, "keyboard.asm")
MSYSDEF = os.path.join(ROM, "sysdef.asm")
COREDIR = os.path.join(REPO, "CORE", "m2m-rom")
CORE = os.path.join(COREDIR, "m2m-rom.asm")
WARN_C64 = os.path.join(COREDIR, "warnings_c64.asm")
MAKE_ROM = os.path.join(COREDIR, "make_rom.sh")
CONFIG = os.path.join(REPO, "CORE", "vhdl", "config.vhd")
GLOBALS_VHD = os.path.join(REPO, "CORE", "vhdl", "globals.vhd")
SPEC = os.path.join(REPO, "doc", "dev-warnings", "SPEC.md")

sys.path.insert(0, HERE)
from menu_test import config_groups, config_items   # noqa: E402  (parsers of config.vhd)

JOBS = max(1, min(6, int(os.environ.get("JOBS", "4"))))

# ---------------------------------------------------------------------------
# The hardware model: fixed RAM addresses (the program starts at 0x8000, the
# case tables at TABLE_ORG, the stack of the emulator below 0xFEEB)
# ---------------------------------------------------------------------------
TABLE_ORG = 0xC000
TABLE_END = 0xE000
WIN = 0xE000                    # M2M$RAMROM_DATA: the 4k window
WIN_END = 0xE600                # the screen has 45 x 33 = 1485 characters
CHR = 0xE600                    # character RAM of the screen
ATR = 0xEC00                    # attribute RAM of the screen
REGS = 0xF200
HW = {                          # symbol: address
    "M2M$CSR": REGS + 0, "M2M$OSM_XY": REGS + 1, "M2M$OSM_DXDY": REGS + 2,
    "M2M$KEYBOARD": REGS + 3, "M2M$CFM_ADDR": REGS + 4, "M2M$CFM_DATA": REGS + 5,
    "M2M$RAMROM_DEV": REGS + 6, "M2M$RAMROM_4KWIN": REGS + 7,
    "M2M$RAMROM_DATA": WIN, "M2M$SYS_BOARD_REV": WIN + 8, "M2M$CFG_SAVEOSDCFG": WIN + 0x0F,
}
CYC = REGS + 8                  # IO$CYC_MID
CFMB = REGS + 0x20              # the 32 banks of M2M$CFM_DATA


def fail_setup(msg):
    print("FAIL: " + msg)
    print("RESULT: FAIL (setup)")
    sys.exit(1)


def read(path):
    return open(path, encoding="latin-1").read()


# ---------------------------------------------------------------------------
# Constants: exported by the part of make_rom.sh that writes osm_const.asm
# and globals.asm (run in a work folder), and read from the VHDL
# ---------------------------------------------------------------------------
def export_consts(work):
    """Runs the part of make_rom.sh that generates osm_const.asm and
    globals.asm in work/CORE/m2m-rom (../vhdl points to the real CORE/vhdl)
    and returns {name: value} and the paths of both files."""
    text = read(MAKE_ROM)
    a = text.find("# C64 specific: Generate osm_const.asm")
    b = text.find("# M2M framework: Generate shell_fhandles.asm")
    if a < 0 or b < a:
        fail_setup("make_rom.sh: the generation of osm_const.asm and globals.asm is not found")
    d = os.path.join(work, "CORE", "m2m-rom")
    os.makedirs(d, exist_ok=True)
    if not os.path.exists(os.path.join(work, "CORE", "vhdl")):
        os.symlink(os.path.join(REPO, "CORE", "vhdl"), os.path.join(work, "CORE", "vhdl"))
    open(os.path.join(d, "part.sh"), "w").write(text[a:b])
    r = subprocess.run(["bash", "part.sh"], cwd=d, capture_output=True, text=True)
    if r.returncode != 0:
        fail_setup("make_rom.sh (part) failed: " + r.stdout + r.stderr)
    out = {}
    for f in ("osm_const.asm", "globals.asm"):
        for line in open(os.path.join(d, f)):
            m = re.match(r"^(\S+)\s+\.EQU\s+(\S+)", line)
            if m:
                out[m.group(1)] = int(m.group(2), 0)
    return out, os.path.join(d, "osm_const.asm"), os.path.join(d, "globals.asm")


def vhdl_natural(text, name):
    m = re.search(r"constant\s+%s\s*:\s*natural\s*:=\s*(\d+)" % re.escape(name), text)
    return int(m.group(1)) if m else None


def asm_equ(path, name):
    m = re.search(r"^%s\s+\.EQU\s+(\S+)" % re.escape(name), read(path), re.M)
    if not m:
        fail_setup("%s not found in %s" % (name, path))
    return int(m.group(1), 0)


# ---------------------------------------------------------------------------
# The menu of config.vhd
# ---------------------------------------------------------------------------
class Menu:
    def __init__(self):
        cfg = re.sub(r"--[^\n]*", "", read(CONFIG))
        self.n = vhdl_natural(cfg, "OPTM_SIZE")
        entries, vals, errs = config_groups(cfg)
        if errs or vals is None or len(vals) != self.n:
            fail_setup("cannot read OPTM_GROUPS of config.vhd (%s)" % errs)
        g = {}
        for m in re.finditer(r"constant\s+(OPTM_G_\w+)\s*:\s*integer\s*:=\s*(16#[0-9A-Fa-f]+#|\d+)", cfg):
            v = m.group(2)
            g[m.group(1)] = int(v[3:-1], 16) if v.startswith("16#") else int(v)
        self.g = g
        # the group words as the Shell reads them through the config window:
        # bits 15, 14, 12 and 7..0 (SEL_OPTM_GROUPS in config.vhd)
        self.words = [v & 0xD0FF for v in vals]
        self.stdsel = [1 if v & g["OPTM_G_STDSEL"] else 0 for v in vals]
        self.items = config_items(cfg)
        # menu level (region) of every line: submenus are numbered from 1 in
        # the order of their openers; an opener belongs to its parent
        self.region, stack, cnt = [], [0], 0
        for w in self.words:
            sub, gid = w & 0x4000, w & 0xFF
            if sub and gid != 0xFF:
                self.region.append(stack[-1])
                cnt += 1
                stack.append(cnt)
            elif sub:
                self.region.append(stack[-1])
                stack.pop()
            else:
                self.region.append(stack[-1])

    def members(self, gid):
        return [i for i, w in enumerate(self.words) if w & 0xFF == gid and not w & 0x4000]


# ---------------------------------------------------------------------------
# Extraction of the real code
# ---------------------------------------------------------------------------
def cut(path, start, end=None, through=None):
    """Lines from the one matching start up to (excluding) the one matching
    end, or up to (including) the first one matching through."""
    lines = read(path).split("\n")
    s = next((i for i, l in enumerate(lines) if re.match(start, l)), None)
    if s is None:
        fail_setup("cannot find %r in %s" % (start, path))
    for i in range(s + 1, len(lines)):
        if end and re.match(end, lines[i]):
            return "\n".join(lines[s:i]) + "\n"
        if through and re.match(through, lines[i]):
            return "\n".join(lines[s:i + 1]) + "\n"
    fail_setup("cannot find the end of %r in %s" % (start, path))


def equ_lines(path, pattern):
    got = [l for l in read(path).split("\n") if re.match(pattern, l)]
    if not got:
        fail_setup("no %r in %s" % (pattern, path))
    return "\n".join(got) + "\n"


def real_code():
    sep = r"^; -{10}"
    return {
        "warn": read(WARN),
        "warn_c64": read(WARN_C64),
        "cbsel": cut(OPTIONS, r"^OPTM_CB_SEL\s+SYSCALL\(enter, 1\)", end=sep),
        "pre": cut(CORE, r"^OSM_SEL_PRE\s+INCRB", end=sep),
        "post": cut(CORE, r"^OSM_SEL_POST\s+INCRB", through=r"^\s+RET\b"),
        "p1581": equ_lines(CORE, r"^P1581_\w+\s+\.EQU"),
        "tools": cut(TOOLS, r"^M2M\$GET_SETTING\s+INCRB", end=r"^; WAIT1SEC"),
        "devsel": cut(TOOLS, r"^SAVE_DEVSEL\s+INCRB", end=sep),
        "vdany": cut(VDRIVES, r"^VD_ANY_DIRTY\s+INCRB", end=r"^; Return the menu group ID"),
        "vddc": cut(VDRIVES, r"^_VDD_C0\s", through=r"^\s+RET\b"),
        "crtgid": cut(CRTROM, r"^CRTROM_G_ID\s+INCRB", end=sep),
        "crmn": cut(CRTROM, r"^_CRMN_C0\s", through=r"^\s+RET\b"),
        "screen": read(SCREEN),
        "frame": cut(SHELL, r"^FRAME_FULLSCR\s+SYSCALL\(enter, 1\)", through=r"^\s+RET\b"),
        "strrom": cut(STRROM, r"^STRROM\$OPEN\s+INCRB", through=r"^STRROM\$TAB_END"),
        "keyboard": read(KEYBOARD),
    }


# calls that go through a wrapper or stub of the testbed: part, old, new,
# number of occurrences in the real code
RENAMES = [
    ("pre", "RSUB    WARN_PRE, 1", "RSUB    TB_PRE, 1", 1),
    ("cbsel", "RSUB    OSM_SEL_POST, 1", "RSUB    TB_POST, 1", 1),
    ("cbsel", "RSUB    OPTM_SHOW, 1", "RSUB    TB_SHOW, 1", 1),
    ("warn_c64", "RSUB    OPTM_SHOW, 1", "RSUB    TB_SHOW, 1", 1),
    ("warn_c64", "RSUB    WARN$ASK, 1", "RSUB    TB_ASK, 1", 1),
    ("warn_c64", "RSUB    WARN$WAIT, 1", "RSUB    TB_WAIT, 1", 1),
    ("warn", "RSUB    KEYB$GETKEY, 1", "RSUB    TB_GETKEY, 1", 2),
]

WRITE_OPS = {"MOVE", "ADD", "ADDC", "SUB", "SUBC", "SHL", "SHR", "SWAP", "NOT", "AND", "OR", "XOR"}
INSTR = re.compile(r"^(?P<label>[A-Za-z_$][\w$]*)?(?P<sp>\s+)(?P<op>[A-Z]+)\s+(?P<args>[^;]*?)\s*(?:;.*)?$")
DEST = re.compile(r"^@(?P<pre>--)?R(?P<reg>\d+)(?P<post>\+\+)?$")


def instrument(text, traps):
    """Inserts a call of a trap routine behind every instruction that writes
    to memory through one of the registers R0 to R12. traps collects the
    names of the trap entries that are needed."""
    out = []
    for line in text.split("\n"):
        out.append(line)
        m = INSTR.match(line)
        if not m or m.group("op") not in WRITE_OPS:
            continue
        args = [a.strip() for a in m.group("args").split(",")]
        d = DEST.match(args[-1].upper().replace("SP", "R13"))
        if not d:
            continue
        reg = int(d.group("reg"))
        if reg > 12:
            continue
        mode = "P" if d.group("post") else ("D" if d.group("pre") else "N")
        name = "_TBW_R%d_%s" % (reg, mode)
        traps.add((name, reg, mode))
        out.append("                RSUB    %s, 1" % name)
    return "\n".join(out)


def instrument_all(code):
    """instrument() for every part of code: returns ({part: text}, traps)."""
    traps = set()
    return {k: instrument(v, traps) for k, v in code.items()}, traps


def trap_entries(traps):
    out = []
    for name, reg, mode in sorted(traps):
        out.append("%-15s MOVE    SR, @--SP" % name)
        out.append("                MOVE    R0, @--SP")
        if reg != 0:
            out.append("                MOVE    R%d, R0" % reg)
        if mode == "P":
            out.append("                SUB     1, R0")
        out.append("                RBRA    _TBW_COMMON, 1")
    return "\n".join(out)


def sysdef_copies(work):
    """Copies of both sysdef files with the hardware registers in RAM."""
    m = read(MSYSDEF)
    for sym, addr in HW.items():
        pat = re.compile(r"^(%s\s+\.EQU\s+)0x[0-9A-Fa-f]+" % re.escape(sym), re.M)
        if len(pat.findall(m)) != 1:
            fail_setup("M2M/rom/sysdef.asm: %s is not defined exactly once" % sym)
        m = pat.sub(r"\g<1>0x%04X" % addr, m)
    q = read(QSYSDEF)
    pat = re.compile(r"^(IO\$CYC_MID\s+\.EQU\s+)0x[0-9A-Fa-f]+", re.M)
    if len(pat.findall(q)) != 1:
        fail_setup("dist_kit/sysdef.asm: IO$CYC_MID is not defined exactly once")
    q = pat.sub(r"\g<1>0x%04X" % CYC, q)
    pm, pq = os.path.join(work, "m2m_sysdef_tb.asm"), os.path.join(work, "qnice_sysdef_tb.asm")
    open(pm, "w").write(m)
    open(pq, "w").write(q)
    return pm, pq


def build_code(code, strict=True):
    """Applies the renames and the instrumentation. Returns (text of the
    extracted code, set of traps) or raises ValueError."""
    code = dict(code)
    for part, old, new, n in RENAMES:
        c = code[part].count(old)
        if strict and c != n:
            raise ValueError("%s: %r found %d times, expected %d" % (part, old, c, n))
        code[part] = code[part].replace(old, new)
    traps = set()
    order = ["warn", "warn_c64", "cbsel", "pre", "post", "tools", "devsel", "vdany", "vddc",
             "crtgid", "crmn", "screen", "frame", "strrom", "keyboard"]
    body = []
    for k in order:
        body.append("; ---- real code: %s ----" % k)
        body.append(instrument(code[k], traps))
    return code["p1581"] + "\n".join(body), traps


# ---------------------------------------------------------------------------
# The testbed
#
# A case table is a separate .out file at TABLE_ORG. A record:
#   0xCA5E, id, kind (0 = end of the table, 1 = a selection in the menu,
#   2 = WARN_INIT), and for kind 1:
#   target line, menu level, menu key, 22 banks of M2M$CFM_DATA (the banks
#   22..31 are 0x5A00 + bank number), OPTM_DIRECT, HM_KEYREAD,
#   WARN_REU_CRT_OK, CRTROM_MAN_LDF[0], CRTROM_MAN_LDF[1], CRTROM_AUT_LDF[0],
#   revision digit of the board, VDRIVES_NUM, 4 x the first call of
#   HANDLE_IO from which the drive has no unsaved data, IO$CYC_MID at the
#   start, ticks per call of HANDLE_IO, KEYB_PRESSED, KEYB_NEWKEYS,
#   KEYB_CDN_T, KEYB_CDN_N, KEYB_CUP_T, KEYB_CUP_N, 1 = dump the screen,
#   M2M$CSR, n, n pairs (first call of HANDLE_IO, keys pressed from then
#   on, high active)
# ---------------------------------------------------------------------------
TESTBED = r"""
#define RELEASE
#include "{qsysdef}"
#include "{mondef}"
#include "{msysdef}"
#include "{osm_const}"
#include "{globals}"

TB_MAGIC        .EQU    0xCA5E
TB_TABLE        .EQU    {table}
TB_WIN          .EQU    {win}
TB_WIN_END      .EQU    {win_end}
TB_CHR          .EQU    {chr}
TB_ATR          .EQU    {atr}
TB_CFMB         .EQU    {cfmb}
TB_SCR_N        .EQU    {scr_n}
TB_N            .EQU    {n}

                .ORG    0x8000

; ----------------------------------------------------------------------------
; Driver
; ----------------------------------------------------------------------------
START           MOVE    S_BEGIN, R8
                SYSCALL(puts, 1)

                ; the geometry of the screen (SCR$INIT reads it from the
                ; hardware)
                MOVE    SCR$SYS_DX, R0
                MOVE    {dx}, @R0
                MOVE    SCR$SYS_DY, R0
                MOVE    {dy}, @R0
                MOVE    SCR$OSM_M_X, R0
                MOVE    0, @R0
                MOVE    SCR$OSM_M_Y, R0
                MOVE    0, @R0
                MOVE    SCR$OSM_M_DX, R0
                MOVE    {dx}, @R0
                MOVE    SCR$OSM_M_DY, R0
                MOVE    {dy}, @R0
                MOVE    SCR$OSM_O_X, R0
                MOVE    {o_x}, @R0
                MOVE    SCR$OSM_O_Y, R0
                MOVE    {o_y}, @R0
                MOVE    SCR$OSM_O_DX, R0
                MOVE    {o_dx}, @R0
                MOVE    SCR$OSM_O_DY, R0
                MOVE    {o_dy}, @R0

                MOVE    HEAP, R8                ; the menu
                MOVE    {o_x}, R9
                MOVE    {o_y}, R10
                MOVE    {o_dx}, R11
                MOVE    {o_dy}, R12
                RSUB    OPTM_INIT, 1
                MOVE    OPTM_ICOUNT, R0
                MOVE    TB_N, @R0
                MOVE    CRTROM_MAN_NUM, R0
                MOVE    2, @R0
                MOVE    M2M$RAMROM_DEV, R0
                MOVE    M2M$VRAM_DATA, @R0
                MOVE    M2M$RAMROM_4KWIN, R0
                MOVE    0, @R0

                MOVE    TB_PTR, R0
                MOVE    TB_TABLE, @R0

_CASE           MOVE    TB_PTR, R0
                MOVE    @R0, R0
                CMP     TB_MAGIC, @R0++
                RBRA    _BADTAB, !Z
                MOVE    @R0++, R1               ; R1: id
                MOVE    @R0++, R2               ; R2: kind
                CMP     0, R2
                RBRA    _DONE, Z
                MOVE    S_C, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                CMP     2, R2
                RBRA    _KIND2, Z
                CMP     1, R2
                RBRA    _BADTAB, !Z

                MOVE    TB_TARGET, R3
                MOVE    @R0++, @R3
                MOVE    OPTM_MENULEVEL, R3
                MOVE    @R0++, @R3
                MOVE    TB_MKEY, R3
                MOVE    @R0++, @R3

                MOVE    TB_CFMB, R3             ; banks 0..21 of the table
                MOVE    22, R4
_C_B1           MOVE    @R0++, @R3++
                SUB     1, R4
                RBRA    _C_B1, !Z
                MOVE    22, R4                  ; banks 22..31: a pattern
_C_B2           MOVE    R4, R5
                OR      0x5A00, R5
                MOVE    R5, @R3++
                ADD     1, R4
                CMP     32, R4
                RBRA    _C_B2, !Z
                MOVE    M2M$CFM_ADDR, R3        ; the register shows bank 0
                MOVE    0, @R3
                MOVE    M2M$CFM_DATA, R3
                MOVE    TB_CFMB, R4
                MOVE    @R4, @R3

                MOVE    TB_CFMB, R3             ; the selected states of the
                MOVE    TB_STDSEL, R4           ; menu: the bits of the banks
                XOR     R5, R5
                MOVE    1, R6
_C_S1           MOVE    @R3, R7
                AND     R6, R7
                RBRA    _C_S2, Z
                MOVE    1, R7
_C_S2           MOVE    R7, @R4++
                ADD     1, R5
                CMP     TB_N, R5
                RBRA    _C_S4, Z
                AND     0xFFFD, SR
                SHL     1, R6
                RBRA    _C_S1, !Z
                ADD     1, R3
                MOVE    1, R6
                RBRA    _C_S1, 1

_C_S4           MOVE    OPTM_DIRECT, R3
                MOVE    @R0++, @R3
                MOVE    HM_KEYREAD, R3
                MOVE    @R0++, @R3
                MOVE    WARN_REU_CRT_OK, R3
                MOVE    @R0++, @R3
                MOVE    CRTROM_MAN_LDF, R3
                MOVE    @R0++, @R3++
                MOVE    @R0++, @R3
                MOVE    CRTROM_AUT_LDF, R3
                MOVE    @R0++, @R3
                MOVE    TB_BOARD, R3
                MOVE    @R0++, @R3
                MOVE    VDRIVES_NUM, R3
                MOVE    @R0++, @R3
                MOVE    TB_UNTIL, R3
                MOVE    @R0++, @R3++
                MOVE    @R0++, @R3++
                MOVE    @R0++, @R3++
                MOVE    @R0++, @R3
                MOVE    IO$CYC_MID, R3
                MOVE    @R0++, @R3
                MOVE    TB_STEP, R3
                MOVE    @R0++, @R3
                MOVE    KEYB_PRESSED, R3
                MOVE    @R0++, @R3
                MOVE    KEYB_NEWKEYS, R3
                MOVE    @R0++, @R3
                MOVE    KEYB_CDN_T, R3
                MOVE    @R0++, @R3
                MOVE    KEYB_CDN_N, R3
                MOVE    @R0++, @R3
                MOVE    KEYB_CUP_T, R3
                MOVE    @R0++, @R3
                MOVE    KEYB_CUP_N, R3
                MOVE    @R0++, @R3
                MOVE    TB_DUMP, R3
                MOVE    @R0++, @R3
                MOVE    M2M$CSR, R3
                MOVE    @R0++, @R3
                MOVE    @R0++, R4               ; R4: amount of script entries
                MOVE    TB_SCNT, R3
                MOVE    R4, @R3
                MOVE    TB_SPTR, R3
                MOVE    R0, @R3
                ADD     R4, R0
                ADD     R4, R0
                MOVE    TB_PTR, R3              ; the next case
                MOVE    R0, @R3

                MOVE    TB_IO, R3               ; the state of every case
                MOVE    0, @R3
                MOVE    TB_KB, R3
                MOVE    0, @R3
                RSUB    TB_KBD_UPDATE, 1
                MOVE    TB_VDIRTY, R3
                MOVE    0, @R3
                MOVE    TB_LASTH, R3
                MOVE    0x5555, @R3++
                MOVE    0xAAAA, @R3
                MOVE    M2M$OSM_XY, R3
                MOVE    {o_xy}, @R3
                MOVE    M2M$OSM_DXDY, R3
                MOVE    {o_dxdy}, @R3
                MOVE    SF_CONTEXT_DATA, R3
                MOVE    0x5C5C, @R3
                MOVE    TB_MGK, R3
                MOVE    0, @R3
                MOVE    TB_CHR, R3              ; the screen before: a pattern
                MOVE    TB_ATR, R4
                MOVE    TB_SCR_N, R5
_C_V1           MOVE    0x0077, @R3++
                MOVE    0x0077, @R4++
                SUB     1, R5
                RBRA    _C_V1, !Z

                MOVE    TB_TARGET, R8           ; run the menu: the cursor
                MOVE    @R8, R8                 ; starts on the target line
                MOVE    0x0B0B, R9
                MOVE    0x0A0A, R10
                MOVE    0x0B1B, R11
                MOVE    0x0C1C, R12
                RSUB    OPTM_RUN, 1

                MOVE    R8, R0
                MOVE    S_R, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RSUB    TB_DUMPALL, 1
                RBRA    _CASE, 1

                ; WARN_INIT
_KIND2          MOVE    TB_PTR, R3
                MOVE    R0, @R3
                MOVE    WARN_REU_CRT_OK, R3
                MOVE    0x1234, @R3
                MOVE    0x1010, R0
                MOVE    0x1111, R1
                MOVE    0x1212, R2
                MOVE    0x1313, R3
                MOVE    0x1414, R4
                MOVE    0x1515, R5
                MOVE    0x1616, R6
                MOVE    0x1717, R7
                MOVE    0x1818, R8
                MOVE    0x1919, R9
                MOVE    0x1A1A, R10
                MOVE    0x1B1B, R11
                MOVE    0x1C1C, R12
                RSUB    TB_INITW, 1
                MOVE    S_I, R8
                SYSCALL(puts, 1)
                MOVE    WARN_REU_CRT_OK, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RBRA    _CASE, 1

_BADTAB         MOVE    S_BADTAB, R8
                SYSCALL(puts, 1)
_DONE           MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; the state after a case
TB_DUMPALL      SYSCALL(enter, 1)
                MOVE    S_E, R8                 ; all banks of M2M$CFM_DATA
                SYSCALL(puts, 1)
                MOVE    TB_CFMB, R0
                MOVE    32, R1
_TDA_1          MOVE    @R0++, R8
                RSUB    PRHEX, 1
                SUB     1, R1
                RBRA    _TDA_1, !Z
                SYSCALL(crlf, 1)

                MOVE    S_P, R8                 ; the selected states, packed
                SYSCALL(puts, 1)
                MOVE    TB_STDSEL, R0
                XOR     R1, R1                  ; R1: item
                XOR     R2, R2                  ; R2: word
                MOVE    1, R3                   ; R3: mask
                XOR     R4, R4                  ; R4: values other than 0, 1
_TDA_2          MOVE    @R0++, R5
                CMP     0, R5
                RBRA    _TDA_4, Z
                CMP     1, R5
                RBRA    _TDA_3, Z
                ADD     1, R4
_TDA_3          OR      R3, R2
_TDA_4          ADD     1, R1
                CMP     TB_N, R1
                RBRA    _TDA_5, Z
                AND     0xFFFD, SR
                SHL     1, R3
                RBRA    _TDA_2, !Z
                MOVE    R2, R8
                RSUB    PRHEX, 1
                XOR     R2, R2
                MOVE    1, R3
                RBRA    _TDA_2, 1
_TDA_5          MOVE    R2, R8
                RSUB    PRHEX, 1
                MOVE    R4, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)

                MOVE    S_V, R8                 ; variables and registers
                SYSCALL(puts, 1)
                MOVE    TB_VLIST, R0
_TDA_6          MOVE    @R0++, R1
                CMP     0, R1
                RBRA    _TDA_7, Z
                MOVE    @R1, R8
                RSUB    PRHEX, 1
                RBRA    _TDA_6, 1
_TDA_7          MOVE    CRTROM_MAN_LDF, R1
                MOVE    @R1++, R8
                RSUB    PRHEX, 1
                MOVE    @R1, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RSUB    TB_SCREEN, 1
                SYSCALL(leave, 1)
                RET

TB_VLIST        .DW     HM_KEYREAD, WARN_REU_CRT_OK, OPTM_DIRECT, OPTM_MENULEVEL
                .DW     TB_IO, IO$CYC_MID, SF_CONTEXT_DATA, KEYB_PRESSED
                .DW     KEYB_NEWKEYS, M2M$CSR, M2M$OSM_XY, M2M$OSM_DXDY, 0

; print a blank and R8 as four hex digits; keeps all registers
PRHEX           MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET

; print the string R8, then R9 and the number of the call of HANDLE_IO;
; keeps all registers
PRTAG_IO        MOVE    R8, @--SP
                SYSCALL(puts, 1)
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    TB_IO, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                RET

; ----------------------------------------------------------------------------
; The screen: print a hash of the characters and the attributes if they
; changed since the last time (and with TB_DUMP all lines of the screen)
; ----------------------------------------------------------------------------
TB_SCREEN       SYSCALL(enter, 1)
                MOVE    TB_VDIRTY, R0
                CMP     0, @R0
                RBRA    _TSC_RET, Z
                MOVE    0, @R0
                MOVE    TB_CHR, R8
                RSUB    TB_HASH, 1
                MOVE    R8, R1                  ; R1: hash of the characters
                MOVE    TB_ATR, R8
                RSUB    TB_HASH, 1
                MOVE    R8, R2                  ; R2: hash of the attributes
                MOVE    TB_LASTH, R0
                CMP     @R0++, R1
                RBRA    _TSC_1, !Z
                CMP     @R0, R2
                RBRA    _TSC_RET, Z
_TSC_1          MOVE    TB_LASTH, R0
                MOVE    R1, @R0++
                MOVE    R2, @R0
                MOVE    S_S, R8
                SYSCALL(puts, 1)
                MOVE    TB_IO, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    R1, R8
                RSUB    PRHEX, 1
                MOVE    R2, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    TB_DUMP, R0
                CMP     0, @R0
                RBRA    _TSC_RET, Z
                MOVE    TB_CHR, R8
                MOVE    S_DC, R9
                RSUB    TB_DUMPSCR, 1
                MOVE    TB_ATR, R8
                MOVE    S_DA, R9
                RSUB    TB_DUMPSCR, 1
_TSC_RET        SYSCALL(leave, 1)
                RET

; hash over TB_SCR_N words at R8: h = rotl(h, 1) + word; result in R8
TB_HASH         INCRB
                XOR     R0, R0
                MOVE    TB_SCR_N, R1
_THA_1          MOVE    R0, R2
                AND     0xFFFB, SR
                SHR     15, R2
                AND     0xFFFD, SR
                SHL     1, R0
                OR      R2, R0
                ADD     @R8++, R0
                SUB     1, R1
                RBRA    _THA_1, !Z
                MOVE    R0, R8
                DECRB
                RET

; print the screen at R8 line by line, each line starting with the string R9
TB_DUMPSCR      SYSCALL(enter, 1)
                MOVE    R8, R0
                MOVE    R9, R2
                XOR     R1, R1                  ; R1: line
_TDS_1          MOVE    R2, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                MOVE    {dx}, R3
_TDS_2          MOVE    @R0++, R8
                RSUB    PRHEX, 1
                SUB     1, R3
                RBRA    _TDS_2, !Z
                SYSCALL(crlf, 1)
                ADD     1, R1
                CMP     {dy}, R1
                RBRA    _TDS_1, !Z
                SYSCALL(leave, 1)
                RET

; ----------------------------------------------------------------------------
; The trap behind every write through a register in the extracted code. The
; entries push SR and R0 and load R0 with the address of the write
; ----------------------------------------------------------------------------
{trap_entries}

_TBW_COMMON     MOVE    R1, @--SP
                MOVE    R2, @--SP
                MOVE    R8, @--SP
                MOVE    R9, @--SP
                CMP     TB_WIN, R0
                RBRA    _TBW_REG, N             ; below the window
                CMP     TB_WIN_END, R0
                RBRA    _TBW_REG, !N            ; above the window
                MOVE    R0, R1                  ; R1: offset in the window
                SUB     TB_WIN, R1
                MOVE    M2M$RAMROM_4KWIN, R2
                CMP     0, @R2
                RBRA    _TBW_BADW, !Z
                MOVE    M2M$RAMROM_DEV, R2
                MOVE    @R2, R2
                CMP     M2M$VRAM_DATA, R2
                RBRA    _TBW_W1, !Z
                ADD     TB_CHR, R1
                RBRA    _TBW_W2, 1
_TBW_W1         CMP     M2M$VRAM_ATTR, R2
                RBRA    _TBW_BADW, !Z
                ADD     TB_ATR, R1
_TBW_W2         MOVE    @R0, @R1
                MOVE    TB_VDIRTY, R1
                MOVE    1, @R1
                RBRA    _TBW_RET, 1
_TBW_BADW       MOVE    S_BADW, R8              ; a write into another device
                SYSCALL(puts, 1)
                MOVE    M2M$RAMROM_DEV, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    M2M$RAMROM_4KWIN, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    @R0, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RBRA    _TBW_RET, 1

_TBW_REG        CMP     M2M$CSR, R0
                RBRA    _TBW_R1, !Z
                MOVE    S_W, R8                 ; M2M$CSR: print it
                SYSCALL(puts, 1)
                MOVE    @R0, R8
                RSUB    PRHEX, 1
                MOVE    M2M$OSM_XY, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    M2M$OSM_DXDY, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    TB_IO, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RBRA    _TBW_RET, 1
_TBW_R1         CMP     M2M$CFM_ADDR, R0
                RBRA    _TBW_R2, !Z
                MOVE    @R0, R1                 ; select a bank: the data
                AND     31, R1                  ; register shows it
                ADD     TB_CFMB, R1
                MOVE    M2M$CFM_DATA, R2
                MOVE    @R1, @R2
                RBRA    _TBW_RET, 1
_TBW_R2         CMP     M2M$CFM_DATA, R0
                RBRA    _TBW_R3, !Z
                MOVE    M2M$CFM_ADDR, R1        ; write into the selected bank
                MOVE    @R1, R1
                AND     31, R1
                ADD     TB_CFMB, R1
                MOVE    @R0, @R1
                RBRA    _TBW_RET, 1
_TBW_R3         CMP     M2M$RAMROM_DEV, R0
                RBRA    _TBW_R4, Z
                CMP     M2M$RAMROM_4KWIN, R0
                RBRA    _TBW_RET, !Z
_TBW_R4         RSUB    TB_MAPWIN, 1
_TBW_RET        MOVE    @SP++, R9
                MOVE    @SP++, R8
                MOVE    @SP++, R2
                MOVE    @SP++, R1
                MOVE    @SP++, R0
                MOVE    @SP++, SR
                ABRA    @SP++, 1

; the device SYS_INFO with the window SYS_BOARD shows the name of the board,
; every other selection shows 0xEEEE in the first 16 words of the window
TB_MAPWIN       INCRB
                MOVE    TB_WIN, R0
                MOVE    16, R1
_TMW_1          MOVE    0xEEEE, @R0++
                SUB     1, R1
                RBRA    _TMW_1, !Z
                MOVE    M2M$RAMROM_DEV, R0
                CMP     M2M$SYS_INFO, @R0
                RBRA    _TMW_RET, !Z
                MOVE    M2M$RAMROM_4KWIN, R0
                CMP     M2M$SYS_BOARD, @R0
                RBRA    _TMW_RET, !Z
                MOVE    TB_BOARDNAME, R0
                MOVE    TB_WIN, R1
_TMW_2          MOVE    @R0++, @R1++
                CMP     0, @R0
                RBRA    _TMW_2, !Z
                MOVE    TB_BOARD, R0            ; the revision digit
                MOVE    TB_WIN, R1
                ADD     8, R1
                MOVE    @R0, @R1
                ADD     1, R1
                MOVE    0, @R1
_TMW_RET        DECRB
                RET

TB_BOARDNAME    .ASCII_W "MEGA65_R?"

; ----------------------------------------------------------------------------
; Wrappers: TB_SAVE stores R0 to R12, the stack pointer at the entry of the
; wrapper and SR into the block at R0 (the original R0 is on the stack)
; ----------------------------------------------------------------------------
TB_SAVE         MOVE    SR, @--SP
                MOVE    R1, @--SP
                MOVE    R0, R1
                MOVE    SP, R0
                ADD     3, R0
                MOVE    @R0, @R1++              ; R0
                MOVE    @SP, @R1++              ; R1
                MOVE    R2, @R1++
                MOVE    R3, @R1++
                MOVE    R4, @R1++
                MOVE    R5, @R1++
                MOVE    R6, @R1++
                MOVE    R7, @R1++
                MOVE    R8, @R1++
                MOVE    R9, @R1++
                MOVE    R10, @R1++
                MOVE    R11, @R1++
                MOVE    R12, @R1++
                ADD     1, R0
                MOVE    R0, @R1++               ; SP at the entry of the wrapper
                MOVE    SP, R0
                ADD     1, R0
                MOVE    @R0, @R1                ; SR
                MOVE    @SP++, R1
                MOVE    @SP++, SR
                ABRA    @SP++, 1

; compare the two blocks at R10 (before) and R10 + 15 (after): R8 = tag,
; R9 = mask of the registers R0..R12 that must be unchanged (bit n = Rn),
; bit 13 = stack pointer, bit 14 = register bank. Prints one BAD line per
; difference; keeps all registers and the flags
TB_CMP          MOVE    SR, @--SP
                INCRB
                MOVE    R10, R0
                MOVE    R10, R1
                ADD     15, R1
                XOR     R2, R2                  ; R2: slot
                MOVE    1, R3                   ; R3: bit of the slot
_TCM_1          MOVE    @R0++, R4
                MOVE    @R1++, R5
                CMP     14, R2
                RBRA    _TCM_2, !Z
                SWAP    R4, R4                  ; the bank of SR
                AND     0x00FF, R4
                SWAP    R5, R5
                AND     0x00FF, R5
_TCM_2          MOVE    R9, R6
                AND     R3, R6
                RBRA    _TCM_3, Z
                CMP     R4, R5
                RBRA    _TCM_3, Z
                MOVE    R8, R7
                MOVE    S_BAD, R8
                SYSCALL(puts, 1)
                MOVE    R7, R8
                SYSCALL(puts, 1)
                MOVE    R2, R8
                RSUB    PRHEX, 1
                MOVE    R4, R8
                RSUB    PRHEX, 1
                MOVE    R5, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    R7, R8
_TCM_3          ADD     1, R2
                AND     0xFFFD, SR
                SHL     1, R3
                CMP     15, R2
                RBRA    _TCM_1, !Z
                DECRB
                MOVE    @SP++, SR
                ABRA    @SP++, 1

{wrappers}

; KEYB$GETKEY in the windows: print every key
TB_GETKEY       RSUB    KEYB$GETKEY, 1
                CMP     0, R8
                RBRA    _TGK_RET, Z
                MOVE    R9, @--SP
                MOVE    R8, R9
                MOVE    S_K, R8
                RSUB    PRTAG_IO, 1
                MOVE    R9, R8
                MOVE    @SP++, R9
_TGK_RET        RET

TB_SHOW         MOVE    R8, @--SP
                MOVE    S_SHOW, R8
                SYSCALL(puts, 1)
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                RSUB    OPTM_SHOW, 1
                RET

TB_POST         MOVE    R8, @--SP
                MOVE    R9, @--SP
                MOVE    R8, R9
                MOVE    S_POST, R8
                SYSCALL(puts, 1)
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    @SP, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    @SP++, R9
                MOVE    @SP++, R8
                RBRA    OSM_SEL_POST, 1

; ----------------------------------------------------------------------------
; Stubs
; ----------------------------------------------------------------------------

; HANDLE_IO: the next call; advances the cycle counter, sets the keyboard
; and prints the screen if it changed
HANDLE_IO       INCRB
                MOVE    R8, R7
                MOVE    TB_IO, R0
                ADD     1, @R0
                MOVE    IO$CYC_MID, R1
                MOVE    TB_STEP, R2
                ADD     @R2, @R1
                RSUB    TB_KBD_UPDATE, 1
                RSUB    TB_SCREEN, 1
                MOVE    R7, R8
                DECRB
                RET

; the keys of the script from the current call of HANDLE_IO on
TB_KBD_UPDATE   INCRB
_TKU_1          MOVE    TB_SCNT, R0
                CMP     0, @R0
                RBRA    _TKU_2, Z
                MOVE    TB_SPTR, R1
                MOVE    @R1, R2
                MOVE    TB_IO, R3
                MOVE    @R3, R3
                CMP     @R2, R3                 ; first call > current call?
                RBRA    _TKU_2, N               ; yes: not yet
                ADD     1, R2
                MOVE    TB_KB, R4
                MOVE    @R2++, @R4
                MOVE    R2, @R1
                SUB     1, @R0
                RBRA    _TKU_1, 1
_TKU_2          MOVE    TB_KB, R4
                NOT     @R4, R5                 ; M2M$KEYBOARD is low active
                MOVE    M2M$KEYBOARD, R4
                MOVE    R5, @R4
                DECRB
                RET

; VD_DRV_READ: R8 = drive, R9 = register -> R8; a drive has unsaved data up
; to the call of HANDLE_IO before TB_UNTIL[drive]
VD_DRV_READ     INCRB
                CMP     VD_CACHE_DIRTY, R9
                RBRA    _VDR_1, Z
                MOVE    R8, R0
                MOVE    S_BADVD, R8
                SYSCALL(puts, 1)
                SYSCALL(crlf, 1)
                MOVE    R0, R8
_VDR_1          MOVE    TB_UNTIL, R0
                ADD     R8, R0
                MOVE    @R0, R0
                MOVE    TB_IO, R1
                MOVE    @R1, R1
                XOR     R8, R8
                CMP     R0, R1                  ; TB_UNTIL > call?
                RBRA    _VDR_2, !N
                MOVE    1, R8
_VDR_2          DECRB
                RET

RESET_CORE      MOVE    R8, @--SP
                MOVE    R9, @--SP
                MOVE    S_RESET, R8
                MOVE    0, R9
                RSUB    PRTAG_IO, 1
                MOVE    @SP++, R9
                MOVE    @SP++, R8
                RET

HANDLE_MOUNTING MOVE    R8, @--SP
                MOVE    R8, @--SP
                MOVE    S_MOUNT, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                RSUB    PRHEX, 1
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    R10, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                RET

LOAD_HDMI_FILTER MOVE   R8, @--SP
                MOVE    S_FILTER, R8
                SYSCALL(puts, 1)
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                RET

HANDLE_HELP     AND     0xFFFB, SR              ; not a help item
                RET
VD_ACTIVE       OR      0x0004, SR              ; there are virtual drives
                RET
VD_DRVNO        AND     0xFFFB, SR              ; no mount line of a drive
                RET
CRTROM_ACTIVE   OR      0x0004, SR
                RET

; CRTROM_M_NO: R8 = group word -> C=1 and R8 = CRT/ROM id (0 = PRG, 1 = CRT)
CRTROM_M_NO     INCRB
                MOVE    R8, R0
                AND     0x00FF, R0
                CMP     C64_OPTM_G_LOAD_PRG, R0
                RBRA    _CMN_PRG, Z
                CMP     C64_OPTM_G_MOUNT_CRT, R0
                RBRA    _CMN_CRT, Z
                AND     0xFFFB, SR
                DECRB
                RET
_CMN_PRG        XOR     R8, R8
                OR      0x0004, SR
                DECRB
                RET
_CMN_CRT        MOVE    1, R8
                OR      0x0004, SR
                DECRB
                RET

; CRTROM_M_GI: R8 = CRT/ROM id -> C=1, R8 = group word, R9 = menu line
CRTROM_M_GI     INCRB
                CMP     2, R8
                RBRA    _CGI_OK, N
                MOVE    0xEEEE, R8
                MOVE    0xEEEE, R9
                AND     0xFFFB, SR
                DECRB
                RET
_CGI_OK         MOVE    TB_CRTGW, R0
                ADD     R8, R0
                MOVE    TB_CRTLN, R9
                ADD     R8, R9
                MOVE    @R9, R9
                MOVE    @R0, R8
                OR      0x0004, SR
                DECRB
                RET
TB_CRTGW        .DW     {prg_word}, {crt_word}
TB_CRTLN        .DW     {prg_line}, {crt_line}

FATAL           MOVE    R8, R0
                MOVE    S_FATAL, R8
                SYSCALL(puts, 1)
                MOVE    R9, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    R0, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; the menu: screen functions that do nothing and a scripted key feed
TB_FP_NOP       RET
TB_CBSHOW       RET
TB_MGETKEY      INCRB
                MOVE    R8, R7
                MOVE    S_M, R8
                SYSCALL(puts, 1)
                MOVE    OPTM_CUR_SEL, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    TB_MGK, R0
                ADD     1, @R0
                CMP     1, @R0
                RBRA    _TMG_1, !Z
                MOVE    TB_MKEY, R8
                MOVE    @R8, R8
                DECRB
                RET
_TMG_1          CMP     2, @R0
                RBRA    _TMG_2, Z
                MOVE    S_X, R8
                SYSCALL(puts, 1)
                SYSCALL(crlf, 1)
_TMG_2          MOVE    OPTM_KEY_CLOSE, R8
                DECRB
                RET

; ----------------------------------------------------------------------------
; Strings
; ----------------------------------------------------------------------------
S_BEGIN         .ASCII_W "== BEGIN ==\n"
S_DONE          .ASCII_W "DONE\n"
S_BADTAB        .ASCII_W "BAD TABLE\n"
S_BLANK         .ASCII_W " "
S_C             .ASCII_W "C"
S_R             .ASCII_W "R"
S_I             .ASCII_W "I"
S_E             .ASCII_W "E"
S_P             .ASCII_W "P"
S_V             .ASCII_W "V"
S_S             .ASCII_W "S"
S_DC            .ASCII_W "DC"
S_DA            .ASCII_W "DA"
S_W             .ASCII_W "W"
S_K             .ASCII_W "K"
S_M             .ASCII_W "M"
S_X             .ASCII_W "X"
S_BAD           .ASCII_W "BAD "
S_BADW          .ASCII_W "BADW"
S_BADVD         .ASCII_W "BADVD"
S_SHOW          .ASCII_W "SHOW"
S_POST          .ASCII_W "POST"
S_RESET         .ASCII_W "RESET"
S_MOUNT         .ASCII_W "MOUNT"
S_FILTER        .ASCII_W "FILTER"
S_FATAL         .ASCII_W "FATAL"
{wrapper_strings}
ERR_FATAL_TG    .ASCII_W "M2M$GET_SETTING: Illegal index.\n"
ERR_FATAL_TS    .ASCII_W "M2M$SET_SETTING: Illegal index.\n"

; ----------------------------------------------------------------------------
; The menu: the initialization record is at HEAP, as in the Shell
; ----------------------------------------------------------------------------
HEAP            .DW     TB_FP_NOP, TB_FP_NOP, TB_FP_NOP, TB_FP_NOP
                .DW     TB_FP_NOP, TB_FP_NOP, TB_MGETKEY
                .DW     TB_CBSEL, TB_CBSHOW, FATAL
                .DW     0x0072, 0, 0x0073, 0
                .DW     TB_N, TB_ITEMS, TB_GROUPS, TB_STDSEL, TB_LINES, 0
TB_ITEMS
{items}
TB_GROUPS
{groups}
TB_LINES
{lines}

; ----------------------------------------------------------------------------
; The real code
; ----------------------------------------------------------------------------
{code}

#include "{menu}"
#include "{menu_vars}"
#include "{screen_vars}"
#include "{keyboard_vars}"

; ----------------------------------------------------------------------------
; Variables
; ----------------------------------------------------------------------------
OPTM_ICOUNT     .BLOCK  1
OPTM_DIRECT     .BLOCK  1
SF_CONTEXT_DATA .BLOCK  1
HM_KEYREAD      .BLOCK  1
WARN_REU_CRT_OK .BLOCK  1
VDRIVES_NUM     .BLOCK  1
CRTROM_MAN_NUM  .BLOCK  1
CRTROM_MAN_LDF  .BLOCK  2
CRTROM_AUT_LDF  .BLOCK  4
TB_PTR          .BLOCK  1
TB_TARGET       .BLOCK  1
TB_MKEY         .BLOCK  1
TB_MGK          .BLOCK  1
TB_BOARD        .BLOCK  1
TB_UNTIL        .BLOCK  4
TB_STEP         .BLOCK  1
TB_DUMP         .BLOCK  1
TB_SCNT         .BLOCK  1
TB_SPTR         .BLOCK  1
TB_IO           .BLOCK  1
TB_KB           .BLOCK  1
TB_VDIRTY       .BLOCK  1
TB_LASTH        .BLOCK  2
{wrapper_blocks}
TB_STDSEL       .BLOCK  512
TB_END
"""

# wrappers: name, real routine, tag, mask of the registers that must stay
# unchanged (bit n = Rn, 13 = SP, 14 = register bank), and how to print the
# result: "c" = Carry, "c8" = Carry and R8 if Carry = 1, "" = nothing
ALL_REGS = (1 << 15) - 1
WRAPPERS = [
    ("TB_PRE", "WARN_PRE", "PRE", ALL_REGS, "c"),
    ("TB_ASK", "WARN$ASK", "ASK", ALL_REGS & ~(1 << 8), "c8"),
    ("TB_WAIT", "WARN$WAIT", "WAIT", ALL_REGS, "c"),
    ("TB_CBSEL", "OPTM_CB_SEL", "CB", ALL_REGS, ""),
    ("TB_INITW", "WARN_INIT", "INIT", ALL_REGS, ""),
]


def wrappers_asm():
    out, strs, blocks = [], [], []
    for name, real, tag, mask, res in WRAPPERS:
        s = "S_T_" + tag
        blk = name + "_SV"
        strs.append('%-15s .ASCII_W "%s"' % (s, tag))
        blocks.append("%-15s .BLOCK  15" % blk)
        blocks.append("%-15s .BLOCK  15" % (name + "_SB"))
        out += ["%-15s MOVE    R0, @--SP" % name,
                "                MOVE    %s, R0" % blk,
                "                RSUB    TB_SAVE, 1",
                "                MOVE    @SP++, R0",
                "                RSUB    %s, 1" % real,
                "                MOVE    R0, @--SP",
                "                MOVE    %s, R0" % (name + "_SB"),
                "                RSUB    TB_SAVE, 1",
                "                MOVE    @SP++, R0",
                "                MOVE    R8, @--SP",
                "                MOVE    R9, @--SP",
                "                MOVE    R10, @--SP",
                "                MOVE    SR, @--SP",
                "                MOVE    %s, R10" % blk,
                "                MOVE    0x%04X, R9" % mask]
        if res == "c8":     # R8 is unchanged if the window was left
            out += ["                MOVE    @SP, R8",
                    "                AND     0x0004, R8",
                    "                RBRA    %s_1, !Z" % name,
                    "                OR      0x0100, R9",
                    "%-15s MOVE    %s, R8" % (name + "_1", s),
                    "                RSUB    TB_CMP, 1"]
        else:
            out += ["                MOVE    %s, R8" % s,
                    "                RSUB    TB_CMP, 1"]
        out += ["                MOVE    %s, R8" % s,
                "                SYSCALL(puts, 1)"]
        if res in ("c", "c8"):
            out += ["                MOVE    @SP, R8",
                    "                AND     0x0004, R8",
                    "                AND     0xFFFB, SR",
                    "                SHR     2, R8",
                    "                RSUB    PRHEX, 1"]
        if res == "c8":
            out += ["                CMP     0, R8",
                    "                RBRA    %s_2, Z" % name,
                    "                MOVE    SP, R8",
                    "                ADD     3, R8",
                    "                MOVE    @R8, R8",
                    "                RSUB    PRHEX, 1",
                    "%-15s MOVE    R0, R0" % (name + "_2")]
        out += ["                SYSCALL(crlf, 1)",
                "                MOVE    @SP++, SR",
                "                MOVE    @SP++, R10",
                "                MOVE    @SP++, R9",
                "                MOVE    @SP++, R8",
                "                RET", ""]
    return "\n".join(out), "\n".join(strs), "\n".join(blocks)


# ---------------------------------------------------------------------------
# The model, part 1: data of the sources (texts, key codes, colors)
# ---------------------------------------------------------------------------
def asm_strings(path):
    """label -> words of the string as qasm stores it (\\n = CR LF, \\t = TAB,
    .ASCII_P continues on the next .ASCII line, .ASCII_W ends with 0)."""
    out, cur, buf = {}, None, []
    for line in read(path).split("\n"):
        m = re.match(r'^([A-Za-z_$][\w$]*)?\s+\.ASCII_([PW])\s+"([^"]*)"', line)
        if not m:
            cur = None
            continue
        if m.group(1):
            cur, buf = m.group(1), []
        if cur is None:
            continue
        s, i = m.group(3), 0
        while i < len(s):
            if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "n":
                buf += [13, 10]
                i += 2
            elif s[i] == "\\":
                raise ValueError("%s: unexpected escape in %r" % (path, s))
            else:
                buf.append(ord(s[i]))
                i += 1
        if m.group(2) == "W":
            out[cur] = buf + [0]
            cur = None
    return out


class Data:
    def __init__(self, consts):
        self.c = consts
        self.menu = Menu()
        k = {n: asm_equ(MSYSDEF, "M2M$KEY_" + n) for n in
             ("UP", "DOWN", "LEFT", "RIGHT", "RETURN", "SPACE", "RUNSTOP", "HELP", "F1", "F3",
              "F9", "F11", "F13", "SHIFT")}
        self.key = k
        self.col = {n: asm_equ(MSYSDEF, "M2M$" + n) for n in
                    ("SA_COL_STD", "SA_COL_STD_INV", "SA_COL_TTLE", "FC_TL", "FC_SH", "FC_TR", "FC_SV",
                     "FC_BL", "FC_BR", "NC_SH", "NC_VE_LEFT", "NC_VE_RIGHT", "DIR_L", "DIR_R")}
        self.optm_key = {n: asm_equ(os.path.join(ROM, "menu.asm"), "OPTM_KEY_" + n)
                         for n in ("SELECT", "SELALT", "CLOSE")}
        self.cancel = asm_equ(MSYSDEF, "OSM_SEL_CANCEL")
        # the repeat profile of KEYB$SCAN (data of keyboard.asm): L, I(1)..I(L)
        m = re.search(r"^KEYB_REP_STD\s+\.DW\s+(\d+)\s*\n\s+\.DW\s+([\d, ]+)", read(KEYBOARD), re.M)
        self.rep = [int(x) for x in m.group(2).split(",")]
        if int(m.group(1)) != len(self.rep):
            fail_setup("KEYB_REP_STD: the length does not match")
        s = asm_strings(WARN)
        s.update(asm_strings(WARN_C64))
        self.s = s
        gv = read(GLOBALS_VHD)
        self.dx = vhdl_natural(gv, "VGA_DX") // vhdl_natural(gv, "FONT_DX")
        self.dy = vhdl_natural(gv, "VGA_DY") // vhdl_natural(gv, "FONT_DY")
        # the main menu at the right edge of the screen (any fixed geometry
        # works: it only appears in the trace of M2M$OSM_XY and _DXDY)
        self.o = (self.dx - 27, 0, 27, 31)
        self.flags = sorted((v, n[len("C64_FLAG_"):]) for n, v in consts.items() if n.startswith("C64_FLAG_"))


# the warnings of SPEC.md section 2: name -> title
TITLES = {
    "WARN_REU": "Simulated 1750 REU 512KB",
    "WARN_REU_CRT": "REU and simulated cartridge",
    "WARN_RRNET": "Simulated RR-Net",
    "WARN_JIFFYDOS": "JiffyDOS",
    "WARN_SID": "Second SID at DE00 or DF00",
    "WARN_HDMI_RAW": "HDMI Frame Sync: Raw",
    "WARN_IEC": "IEC: Use hardware port",
}
# at least 0.3 seconds in counts of IO$CYC_MID (65536 cycles of 50 MHz)
T_DONE = -(-3 * 50000000 // (10 * 65536))
# the groups whose selection resets the C64 (SPEC.md section 3)
RESET_GROUPS = ("KERNAL_MODES", "EXP_PORT", "REU", "SIM_RRNET")


# ---------------------------------------------------------------------------
# The model, part 2: the screen
# ---------------------------------------------------------------------------
class Screen:
    """The character and attribute RAM of the screen and SCR$PRINTSTR."""

    def __init__(self, d):
        self.d, self.dx, self.dy = d, d.dx, d.dy
        self.chars = [0] * (d.dx * d.dy)
        self.attrs = [d.col["SA_COL_STD"]] * (d.dx * d.dy)
        c = d.col
        self.put(0, 0, c["FC_TL"])
        self.put(self.dx - 1, 0, c["FC_TR"])
        self.put(0, self.dy - 1, c["FC_BL"])
        self.put(self.dx - 1, self.dy - 1, c["FC_BR"])
        for x in range(1, self.dx - 1):
            self.put(x, 0, c["FC_SH"])
            self.put(x, self.dy - 1, c["FC_SH"])
        for y in range(1, self.dy - 1):
            self.put(0, y, c["FC_SV"])
            self.put(self.dx - 1, y, c["FC_SV"])
        self.x, self.y = 1, 1

    def put(self, x, y, ch):
        self.chars[y * self.dx + x] = ch

    def attr(self, x, y, a):
        self.attrs[y * self.dx + x] = a

    def printstr(self, words, x=None, y=None):
        """The rules of SCR$PRINTSTR: CR LF and backslash n start a new line
        in column 1 (the inner left edge of the frame), < and > are special
        characters of the font, 0 ends the string."""
        if x is not None:
            self.x, self.y = x, y
        addr, i = self.y * self.dx + self.x, 0
        while True:
            ch = words[i]
            i += 1
            if ch in (13, 0x5C):
                nx = words[i]
                i += 1
                if nx in (10, ord("n")):
                    self.x, self.y = 1, self.y + 1
                    addr = self.y * self.dx + self.x
                    continue
                self.chars[addr], self.chars[addr + 1] = ch, nx
                addr += 2
                continue
            if ch == ord("<"):
                ch = self.d.col["DIR_L"]
            elif ch == ord(">"):
                ch = self.d.col["DIR_R"]
            elif ch == 0:
                return
            self.chars[addr] = ch
            addr += 1
            self.x += 1

    def row(self, y):
        return "".join(chr(c) if 32 <= c < 127 else "\x00" for c in self.chars[y * self.dx:(y + 1) * self.dx])

    def hashes(self):
        if getattr(self, "_h", None):
            return self._h
        self._h = self.hashes_new()
        return self._h

    def hashes_new(self):
        def h(ws):
            v = 0
            for w in ws:
                v = (((v << 1) | (v >> 15)) + w) & 0xFFFF
            return v
        return h(self.chars), h(self.attrs)


def text_of(d, w, notes):
    """The labels of the strings of a window: title and text, then the notes
    (SPEC.md section 2, table of the notes)."""
    if w == "WARN_IEC":     # the note about the drives is inside of the text;
        # the advice behind it only makes sense if the core has a drive
        return ["WRN_IEC_1"] + notes + ([] if notes == ["WRN_IEC_0"] else ["WRN_IEC_2"])
    return [{"WARN_REU": "WRN_REU", "WARN_REU_CRT": "WRN_REU_CRT", "WARN_RRNET": "WRN_RRNET",
             "WARN_JIFFYDOS": "WRN_JIFFYDOS", "WARN_SID": "WRN_SID",
             "WARN_HDMI_RAW": "WRN_HDMI_RAW"}[w]] + notes


class Layout:
    """Where the instructions put the names of the keys, the box and the
    hint, found in the rendered instructions (not taken from warnings.asm)."""

    def __init__(self, d):
        sc = Screen(d)
        sc.printstr(d.s["WRN_ASK"], 1, 21)
        self.keys = []
        for name in ("Left", "Right", "Up", "Down"):
            rows = [y for y in range(sc.dy) if re.search(r"\b%s\b" % name, sc.row(y))]
            if len(rows) != 1:
                fail_setup("the instructions name the key %s %d times" % (name, len(rows)))
            y = rows[0]
            x = re.search(r"\b%s\b" % name, sc.row(y)).start()
            # the name with a space on both sides
            self.keys.append((y, x - 1, len(name) + 2))
        rows = [y for y in range(sc.dy) if "[ ]" in sc.row(y)]
        if len(rows) != 1:
            fail_setup("the instructions have %d boxes" % len(rows))
        self.box = (sc.row(rows[0]).index("[ ]") + 1, rows[0])
        self.hint_y = rows[0] + 1


RENDERED = {}


def render(d, lay, kind, labels, k=0, box=0, armed=0):
    """The screen of a window: kind "ask" (with instructions) or "wait"."""
    key = (kind, tuple(labels), k, box, armed)
    if key not in RENDERED:
        RENDERED[key] = render_new(d, lay, kind, labels, k, box, armed)
    return RENDERED[key]


def render_new(d, lay, kind, labels, k, box, armed):
    sc = Screen(d)
    for x in range(1, d.dx - 1):
        sc.attr(x, 2, d.col["SA_COL_TTLE"])
    sc.x, sc.y = 1, 1
    for lab in labels:
        sc.printstr(d.s[lab])
    if kind == "ask":
        sc.put(0, 19, d.col["NC_VE_LEFT"])
        sc.put(d.dx - 1, 19, d.col["NC_VE_RIGHT"])
        for x in range(1, d.dx - 1):
            sc.put(x, 19, d.col["NC_SH"])
        sc.printstr(d.s["WRN_ASK"], 1, 21)
        sc.put(lay.box[0], lay.box[1], 251 if box else 0x20)
        sc.printstr(d.s["WRN_HINT_ENTER" if armed else "WRN_HINT_F13"], 1, lay.hint_y)
        for i, (y, x, n) in enumerate(lay.keys):
            for j in range(n):
                sc.attr(x + j, y, d.col["SA_COL_STD_INV"] if i < k else d.col["SA_COL_STD"])
    return sc


def check_layout(d, lay, labels, title, errors, what):
    """The rules of SPEC.md for the text of a window."""
    sc = Screen(d)
    for lab in labels:
        sc.printstr(d.s[lab])
    for lab in labels:          # every line at most 42 characters (with the space)
        t = "".join(chr(c) for c in d.s[lab] if c not in (0, 10))
        for line in t.split("\r"):
            if len(line) > d.dx - 3:
                errors.append("%s: %s: a line has %d characters: %r" % (what, lab, len(line), line))
    rows = [y for y in range(1, d.dy - 1) if sc.row(y)[1:d.dx - 1].strip("\x00 ")]
    if not rows or rows[0] != 2 or sc.row(2)[1:].rstrip("\x00 ") != " " + title:
        errors.append("%s: the title in line 2 is not %r" % (what, title))
    if rows and rows[-1] > 17:
        errors.append("%s: the text ends in line %d, after line 17" % (what, rows[-1]))
    for y in range(d.dy):
        if sc.chars[y * d.dx] != Screen(d).chars[y * d.dx] or \
                sc.chars[y * d.dx + d.dx - 1] != Screen(d).chars[y * d.dx + d.dx - 1]:
            errors.append("%s: the text overwrites the frame in line %d" % (what, y))


def check_margins(d, sc, kind, errors, what):
    """SPEC.md section 5.1: one empty character between the text and the frame
    on all four sides, and one empty line above and below the separator. sc is
    the complete screen of the window, which the test compares with the screen
    that the firmware draws."""
    def empty(x, y):
        return sc.chars[y * d.dx + x] in (0, 0x20)
    rows = [1, d.dy - 2] + ([18, 20] if kind == "ask" else [])
    for y in rows:
        if not all(empty(x, y) for x in range(1, d.dx - 1)):
            errors.append("%s: line %d is not empty: %r" % (what, y, sc.row(y)))
    for y in range(1, d.dy - 1):
        if kind == "ask" and y == 19:
            continue
        for x in (1, d.dx - 2):
            if not empty(x, y):
                errors.append("%s: column %d is not empty in line %d: %r" % (what, x, y, sc.row(y)))


# ---------------------------------------------------------------------------
# The model, part 3: the key scanner (doc/dev-scroll/SPEC.md section 2.4)
# and a case
# ---------------------------------------------------------------------------
class Case:
    """The inputs of one selection in the menu."""
    id = 0

    def __init__(self, d, target, key, bits, **kw):
        Case.id += 1
        self.id = Case.id
        self.target, self.key = target, key
        self.level = d.menu.region[target]
        self.bits = list(bits)          # 512 bits of M2M$CFM_DATA (only 0..351 are in the table)
        self.direct = kw.get("direct", 0)
        self.hm = kw.get("hm", 0)
        self.ok = kw.get("ok", 0)
        self.ldf = list(kw.get("ldf", (0, 0)))
        self.aut = kw.get("aut", 1)
        self.board = kw.get("board", "6")
        self.vdnum = kw.get("vdnum", 2)
        self.until = list(kw.get("until", (0, 0, 0, 0)))
        self.t0 = kw.get("t0", 1000)
        self.step = kw.get("step", 1)
        self.pressed = kw.get("pressed", 0)
        self.newkeys = kw.get("newkeys", 0)
        self.rep = list(kw.get("rep", (0, 0, 0, 0)))       # CDN_T, CDN_N, CUP_T, CUP_N
        self.dump = kw.get("dump", 0)
        self.csr = kw.get("csr", 0x0144 if not self.direct else 0x0140)
        self.script = sorted(kw.get("script", []))         # (first call, keys)
        self.what = kw.get("what", "")

    def words(self):
        w = [0xCA5E, self.id & 0xFFFF, 1, self.target, self.level, self.key]
        for b in range(22):
            w.append(sum(self.bits[b * 16 + i] << i for i in range(16)))
        w += [self.direct, self.hm, self.ok] + self.ldf + [self.aut, ord(self.board), self.vdnum]
        w += self.until + [self.t0 & 0xFFFF, self.step, self.pressed, self.newkeys] + self.rep
        w += [self.dump, self.csr, len(self.script)]
        for io, k in self.script:
            w += [io, k]
        return w


class InitCase:
    def __init__(self):
        Case.id += 1
        self.id = Case.id
        self.what = "WARN_INIT"

    def words(self):
        return [0xCA5E, self.id & 0xFFFF, 2]


class Model:
    """Computes the expected trace of a case from the specification."""

    def __init__(self, d):
        self.d = d
        self.lay = Layout(d)
        c = d.consts = d.c
        self.I = {n[len("C64_OSM_"):]: v for n, v in c.items() if n.startswith("C64_OSM_")}
        self.G = {n[len("C64_OPTM_G_"):]: v for n, v in c.items() if n.startswith("C64_OPTM_G_")}
        self.F = {"WARN_" + n[len("C64_FLAG_WARN_"):]: v for n, v in c.items()
                  if n.startswith("C64_FLAG_WARN_")}
        self.nflags = c["OPTM_FLAGS"]

    # -- the key scanner ---------------------------------------------------
    def scan(self):
        k, H, C = self.d.key, self.kb, self.t
        self.new |= H & ~self.pressed & 0xFFFF
        self.pressed = H
        for key in (k["DOWN"], k["UP"]):
            if not H & key:
                self.N[key] = 0
            elif self.N[key] == 0:
                self.N[key], self.T[key] = 1, C
            else:
                L = len(self.d.rep)
                i = min(self.N[key], L)
                if (C - self.T[key]) & 0xFFFF >= self.d.rep[i - 1]:
                    self.new |= key
                    self.T[key] = C
                    if self.N[key] < L:
                        self.N[key] += 1

    def getkey(self):
        if not self.new:
            return 0
        b = self.new & -self.new
        self.new &= ~b
        self.emit("K %04X %04X" % (b, self.io))
        return b

    # -- the hardware and the stubs ----------------------------------------
    def emit(self, line):
        self.out.append(line)

    def handle_io(self):
        self.io += 1
        self.t = (self.t + self.case.step) & 0xFFFF
        while self.sp < len(self.case.script) and self.case.script[self.sp][0] <= self.io:
            self.kb = self.case.script[self.sp][1]
            self.sp += 1
        self.flush()

    def flush(self):
        if self.scr is None:
            return
        h = self.scr.hashes()
        if h != self.lasth:
            self.lasth = h
            self.emit("S %04X %04X %04X" % (self.io, h[0], h[1]))
            if self.case.dump:
                for tag, ws in (("DC", self.scr.chars), ("DA", self.scr.attrs)):
                    for y in range(self.d.dy):
                        self.emit(tag + " %04X " % y + " ".join("%04X" % w for w in
                                                              ws[y * self.d.dx:(y + 1) * self.d.dx]))
        self.scr = None

    def csr_write(self):
        self.emit("W %04X %04X %04X %04X" % (self.csr, self.xy, self.dxdy, self.io))

    def osm_off(self):
        self.csr &= 0xFFFB
        self.csr_write()

    def osm_on(self, main):
        d = self.d
        if main:
            self.xy, self.dxdy = 0, (d.dx << 8) | d.dy
        else:
            self.xy, self.dxdy = (d.o[0] << 8) | d.o[1], (d.o[2] << 8) | d.o[3]
        self.csr |= 4
        self.csr_write()

    def dirty(self):
        return any(self.io < self.case.until[i] for i in range(self.case.vdnum))

    # -- the settings --------------------------------------------------------
    def sel(self, idx, after):
        return (self.stdsel if after else self.bits)[idx] == 1

    def state(self, w, after, group):
        I, s = self.I, lambda n: self.sel(I[n], after)
        stereo = not s("MONO_6581") and not s("MONO_8580")
        if w == "WARN_REU":
            return s("SIM_REU") and s("EXP_PORT_HW")
        if w == "WARN_REU_CRT":
            return s("SIM_REU") and s("SIM_CRT")
        if w == "WARN_RRNET":
            return not s("RRNET_OFF")
        if w == "WARN_JIFFYDOS":
            return s("KERNAL_JIFFY")
        if w == "WARN_SID":
            if group == self.G["SID_PORT"] and not after:
                return False            # another port is always a new state
            return stereo and (s("STEREO_R_DE00") or s("STEREO_R_DF00"))
        if w == "WARN_HDMI_RAW":
            if group == self.G["HDMI_FF"]:
                return s("HDMI_RAW")
            if group == self.G["HDMI_FF_NTSC"]:
                return s("HDMI_RAW_NTSC")
            return False
        if w == "WARN_IEC":
            return s("IEC")
        raise ValueError(w)

    def notes(self, w):
        """The notes of SPEC.md section 2 (state after the selection)."""
        I, s = self.I, lambda n: self.sel(I[n], True)
        stereo = not s("MONO_6581") and not s("MONO_8580")
        if w in ("WARN_REU", "WARN_REU_CRT"):
            r3 = ["WRN_N_R3"] if w == "WARN_REU_CRT" and self.case.board == "3" else []
            return r3 + (["WRN_N_SID_DF00"] if stereo and s("STEREO_R_DF00") else [])
        if w == "WARN_RRNET":
            return ["WRN_N_SID_DE00"] if stereo and s("STEREO_R_DE00") else []
        if w == "WARN_SID":
            if s("STEREO_R_DF00") and s("SIM_REU"):
                return ["WRN_N_REU"]
            if s("STEREO_R_DE00") and not s("RRNET_OFF"):
                return ["WRN_N_RRNET"]
            return []
        if w == "WARN_JIFFYDOS":
            return [] if self.case.aut else ["WRN_N_JIFFYDOS"]
        if w == "WARN_IEC":
            d8, d9 = not s("DRV8_OFF"), not s("DRV9_OFF")
            return [{(0, 0): "WRN_IEC_0", (1, 0): "WRN_IEC_8", (0, 1): "WRN_IEC_9",
                     (1, 1): "WRN_IEC_89"}[(d8, d9)]]
        return []

    # -- the windows ---------------------------------------------------------
    def keys_done(self):
        """A key that is still held when a window closes, or that was
        pressed after the last scan, does not reach the menu or the file
        browser that comes next."""
        self.scan()
        self.new = 0

    def window_ask(self, w):
        """SPEC.md section 1. Returns (go on, tick)."""
        d, k = self.d, self.d.key
        labels = text_of(d, w, self.notes(w))
        self.windows.append((w, tuple(labels)))
        st = {"k": 0, "box": 0, "armed": 0}

        def draw():
            self.scr = render(d, self.lay, "ask", labels, st["k"], st["box"], st["armed"])
        self.osm_off()
        draw()
        self.new = 0                    # keys from before the window do not count
        self.hm = 1
        self.osm_on(True)
        seq = [k["LEFT"], k["RIGHT"], k["UP"], k["DOWN"]]
        cursor = k["UP"] | k["DOWN"] | k["LEFT"] | k["RIGHT"]
        while st["k"] < 4:
            self.handle_io()
            self.scan()
            key = self.getkey()
            if key == 0 or key == k["SHIFT"]:
                continue
            if key == k["F13"]:
                st["armed"] = 1
                draw()
                continue
            if st["armed"]:
                st["armed"] = 0
                draw()
                if key == k["RETURN"]:
                    st["box"] ^= 1
                    draw()
                    continue
            if key in (k["SPACE"], k["RUNSTOP"], k["RETURN"]):
                self.keys_done()
                self.osm_off()
                self.emit("ASK 0000")
                return False, 0
            if key == seq[st["k"]]:
                st["k"] += 1
            elif st["k"] > 0 and key == seq[st["k"] - 1]:
                pass                    # the last key once more (repeat)
            elif key & cursor:
                st["k"] = 1 if key == seq[0] else 0
            draw()
        t4 = self.t                     # at least 0.3 s, and no cursor key
        while True:
            self.handle_io()
            if self.kb & cursor:
                continue
            if (self.t - t4) & 0xFFFF < T_DONE:
                continue
            break
        self.keys_done()
        self.osm_off()
        self.emit("ASK 0001 %04X" % st["box"])
        return True, st["box"]

    def window_wait(self):
        """SPEC.md section 3. Returns True if everything was saved."""
        d, k = self.d, self.d.key
        self.windows.append(("WAIT", ()))
        self.new = 0
        self.hm = 1
        self.osm_off()
        self.scr = render(d, self.lay, "wait", ["WRN_WAIT"])
        self.osm_on(True)
        while True:
            self.handle_io()
            if not self.dirty():
                self.keys_done()
                self.osm_off()
                self.emit("WAIT 0001")
                return True
            self.scan()
            key = self.getkey()
            if key in (k["SPACE"], k["RUNSTOP"], k["RETURN"]):
                self.keys_done()
                self.osm_off()
                self.emit("WAIT 0000")
                return False

    # -- WARN_PRE, OSM_SEL_PRE, OPTM_CB_SEL ---------------------------------
    def flag(self, w):
        return self.bits[self.d.menu.n + self.F[w]]

    def warn_pre(self, group, key):
        """SPEC.md sections 2 and 3. Returns False if the selection is
        cancelled."""
        G = self.G
        w, resets, shown, tick = None, False, False, 0
        if group == G["MOUNT_CRT"]:
            loaded = self.case.ldf[1] == 1
            if loaded and key == self.d.optm_key["SELALT"]:
                return True                           # unload
            # from "Use hardware slot" to "Simulate cartridge": new, reset
            resets = not self.bits[self.I["SIM_CRT"]]
            if self.bits[self.I["SIM_REU"]] and (resets or not (loaded or self.ok)):
                w = "WARN_REU_CRT"
        else:
            resets = group in [G[n] for n in RESET_GROUPS]
            found = [x for x in TITLES if self.state(x, True, group) and not self.state(x, False, group)]
            if len(found) > 1:
                raise ValueError("more than one warning: %s" % found)
            w = found[0] if found else None
        if w and not self.flag(w):
            go, tick = self.window_ask(w)
            if not go:
                return False
            shown = True
        if resets and self.dirty():
            if not self.window_wait():
                return False
            shown = True
        if tick:
            self.bits[self.d.menu.n + self.F[w]] = 1
        if shown and w == "WARN_REU_CRT":
            self.ok = 1
        if shown and group != G["MOUNT_CRT"] and not self.case.direct:
            self.emit("SHOW")
            self.osm_on(False)
        return True

    def osm_sel_pre(self, group, key):
        ok = self.warn_pre(group, key)
        self.emit("PRE %04X" % (0 if ok else 1))
        if not ok:
            return False
        if group == self.G["MOUNT_CRT"]:
            if key == self.d.optm_key["SELALT"] and self.case.ldf[1] == 1:
                return True
            if not self.bits[self.I["SIM_CRT"]]:
                # M2M$FORCE_MENU: the setting and the menu, then the reset
                for i in self.d.menu.members(self.G["EXP_PORT"]):
                    self.bits[i] = self.stdsel[i] = 0
                self.bits[self.I["SIM_CRT"]] = self.stdsel[self.I["SIM_CRT"]] = 1
                self.emit("RESET 0000 %04X" % self.io)
        return True

    def cb_sel(self, gword, item, key):
        group = gword & 0xFF
        n = self.d.menu.n
        if not self.osm_sel_pre(group, key):
            # cancelled: the selected states from M2M$CFM_DATA, redraw
            self.stdsel = self.bits[:n]
            if not self.case.direct:
                self.emit("SHOW")
                self.osm_on(False)
            self.emit("CB")
            return
        if gword & 0x8000 and group in (self.G["MOUNT_CRT"], self.G["LOAD_PRG"]):
            self.emit("MOUNT %04X %04X 0001" % (1 if group == self.G["MOUNT_CRT"] else 0, key))
        if group != 0xFF:
            self.bits[:n] = self.stdsel[:n]
        self.emit("POST %04X %04X" % (group, item))
        if group == self.G["HDMI_FILTER"]:
            self.emit("FILTER")
        if group in [self.G[x] for x in RESET_GROUPS]:
            self.emit("RESET 0000 %04X" % self.io)
        self.emit("CB")

    # -- one case ------------------------------------------------------------
    def run(self, case):
        d, m = self.d, self.d.menu
        self.case, self.out, self.windows = case, [], []
        self.bits = list(case.bits[:352]) + [(0x5A00 | (b // 16)) >> (b % 16) & 1 for b in range(352, 512)]
        self.stdsel = self.bits[:m.n]
        self.io, self.t, self.sp, self.kb = 0, case.t0 & 0xFFFF, 0, 0
        while self.sp < len(case.script) and case.script[self.sp][0] <= 0:
            self.kb = case.script[self.sp][1]
            self.sp += 1
        self.pressed, self.new = case.pressed, case.newkeys
        k = d.key
        self.N = {k["DOWN"]: case.rep[1], k["UP"]: case.rep[3]}
        self.T = {k["DOWN"]: case.rep[0], k["UP"]: case.rep[2]}
        self.csr = case.csr
        self.xy, self.dxdy = (d.o[0] << 8) | d.o[1], (d.o[2] << 8) | d.o[3]
        self.hm, self.ok = case.hm, case.ok
        self.scr, self.lasth = None, (0x5555, 0xAAAA)
        self.emit("C %04X" % case.id)
        # OPTM_RUN: the cursor is on the target line, the key selects it
        t = case.target
        self.emit("M %04X" % t)
        gw = m.words[t]
        if gw & 0x8000:                     # single-select: toggle
            self.stdsel[t] ^= 1
            self.cb_sel(gw, self.stdsel[t], case.key)
        elif not self.stdsel[t]:            # radio: only a new selection
            members = [i for i, w in enumerate(m.words) if w == gw]
            for i in members:
                self.stdsel[i] = 0
            self.stdsel[t] = 1
            self.cb_sel(gw, members.index(t), case.key)
        self.emit("M %04X" % t)
        self.emit("R %04X" % t)
        banks = [sum(self.bits[b * 16 + i] << i for i in range(16)) for b in range(32)]
        self.emit("E " + " ".join("%04X" % v for v in banks))
        packed = [sum(self.stdsel[w * 16 + i] << i for i in range(16) if w * 16 + i < m.n)
                  for w in range((m.n + 15) // 16)]
        self.emit("P " + " ".join("%04X" % v for v in packed) + " 0000")
        self.emit("V " + " ".join("%04X" % v for v in (
            self.hm, self.ok, case.direct, case.level, self.io, self.t, 0x5C5C, self.pressed,
            self.new, self.csr, self.xy, self.dxdy, case.ldf[0], case.ldf[1])))
        self.flush()
        return self.out


# ---------------------------------------------------------------------------
# Assemble and run
# ---------------------------------------------------------------------------
def dw_lines(words, per=12):
    return "\n".join("                .DW     " + ", ".join("0x%04X" % w for w in words[i:i + per])
                     for i in range(0, len(words), per))


class Bench:
    def __init__(self, work, d, paths):
        self.work, self.d, self.paths = work, d, paths
        self.env = dict(os.environ)
        nb = os.path.join(work, "bin")      # the asm wrapper pipes into pbcopy or xclip
        os.makedirs(nb, exist_ok=True)
        for tool in ("pbcopy", "xclip"):
            p = os.path.join(nb, tool)
            open(p, "w").write("#!/bin/sh\ncat > /dev/null\n")
            os.chmod(p, 0o755)
        self.env["PATH"] = nb + os.pathsep + self.env.get("PATH", "")
        self.env["QNICE_ASM_NO_ROM"] = "1"

    def assemble(self, code, name, strict=True):
        """Assembles in a folder of its own (the asm wrapper uses a fixed
        temporary file in the current folder). Returns the path of the .out
        file or raises ValueError."""
        d, m = self.d, self.d.menu
        text, traps = build_code(code, strict)
        wr, wstr, wblk = wrappers_asm()
        crt = m.members(d.c["C64_OPTM_G_MOUNT_CRT"])
        prg = m.members(d.c["C64_OPTM_G_LOAD_PRG"])
        o = d.o
        src = TESTBED.format(
            qsysdef=self.paths["qsysdef"], mondef=MONDEF, msysdef=self.paths["msysdef"],
            osm_const=self.paths["osm_const"], globals=self.paths["globals"],
            menu=os.path.join(ROM, "menu.asm"), menu_vars=os.path.join(ROM, "menu_vars.asm"),
            screen_vars=os.path.join(ROM, "screen_vars.asm"),
            keyboard_vars=os.path.join(ROM, "keyboard_vars.asm"),
            table="0x%04X" % TABLE_ORG, win="0x%04X" % WIN, win_end="0x%04X" % WIN_END,
            chr="0x%04X" % CHR, atr="0x%04X" % ATR, cfmb="0x%04X" % CFMB,
            scr_n=d.dx * d.dy, n=m.n, dx=d.dx, dy=d.dy,
            o_x=o[0], o_y=o[1], o_dx=o[2], o_dy=o[3],
            o_xy="0x%04X" % ((o[0] << 8) | o[1]), o_dxdy="0x%04X" % ((o[2] << 8) | o[3]),
            trap_entries=trap_entries(traps), wrappers=wr, wrapper_strings=wstr, wrapper_blocks=wblk,
            prg_word="0x%04X" % m.words[prg[0]], crt_word="0x%04X" % m.words[crt[0]],
            prg_line=prg[0], crt_line=crt[0],
            items="\n".join("                .DW     0x005C, 0x006E" for _ in range(m.n))
                  + "\n                .DW     0x0000",
            groups=dw_lines(m.words), lines=dw_lines([0] * m.n), code=text)
        folder = os.path.join(self.work, name)
        os.makedirs(folder, exist_ok=True)
        open(os.path.join(folder, name + ".asm"), "w").write(src)
        r = subprocess.run([ASM, name + ".asm"], cwd=folder, capture_output=True, text=True,
                           timeout=300, env=self.env)
        out = os.path.join(folder, name + ".out")
        if not os.path.exists(out) or "assemble:" in r.stdout or "rror" in r.stdout:
            raise ValueError("assembly failed: " + (r.stdout + r.stderr)[-1500:])
        top = max(int(l.split()[0], 16) for l in open(out) if l.strip())
        if top >= TABLE_ORG:
            raise ValueError("the testbed ends at 0x%04X, above the case tables at 0x%04X" % (top, TABLE_ORG))
        return out

    def tables(self, cases):
        """Splits the cases into tables that fit between TABLE_ORG and
        TABLE_END. Returns a list of (path, cases)."""
        out, cur, size = [], [], 0
        room = TABLE_END - TABLE_ORG - 3

        def flush():
            words = []
            for c in cur:
                words += c.words()
            words += [0xCA5E, 0, 0]
            p = os.path.join(self.work, "table_%04d.out" % len(out))
            with open(p, "w") as f:
                for i, w in enumerate(words):
                    f.write("0x%04X 0x%04X\n" % (TABLE_ORG + i, w & 0xFFFF))
            out.append((p, list(cur)))
        for c in cases:
            n = len(c.words())
            if n > room:
                raise ValueError("case %d does not fit into a table" % c.id)
            if size + n > room:
                flush()
                cur, size = [], 0
            cur.append(c)
            size += n
        if cur:
            flush()
        return out

    def run_table(self, tb_out, table, expected, stop_early, timeout=600):
        """Runs one table. Returns None if the trace equals expected, else
        (index of the first difference, the trace)."""
        p = subprocess.Popen([EMU, "-b", "0x8000", MON, tb_out, table], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        watchdog = threading.Timer(timeout, p.kill)
        watchdog.start()
        got, started, i, diff = [], False, 0, None
        deadline = time.time() + timeout
        try:
            for line in p.stdout:
                line = line.rstrip("\r\n")
                if not started:
                    if line == "== BEGIN ==":
                        started = True
                    continue
                if not line:
                    continue
                got.append(line)
                if diff is None and (i >= len(expected) or line != expected[i]):
                    diff = i
                if diff is not None:
                    if stop_early:
                        break
                    # keep a few lines for the report
                    if len(got) > i + 8:
                        break
                i += 1
                if line == "DONE" or time.time() > deadline:
                    break
        finally:
            watchdog.cancel()
            p.kill()
            p.wait()
        if diff is None and len(got) < len(expected):
            diff = len(got)
        if diff is None:
            return None
        return diff, got


def describe_diff(diff, expected, cases):
    i, got = diff
    case = "?"
    for j in range(min(i, len(expected) - 1), -1, -1):
        if expected[j].startswith("C "):
            cid = int(expected[j].split()[1], 16)
            case = next(("%d (%s)" % (c.id, c.what) for c in cases if c.id & 0xFFFF == cid), str(cid))
            break
    lines = ["first difference in case %s at trace line %d:" % (case, i)]
    for j in range(max(0, i - 6), min(i, len(expected))):
        lines.append("      %s" % expected[j][:150])
    lines.append("  exp %s" % (expected[i][:150] if i < len(expected) else "<end>"))
    lines.append("  got %s" % (got[i][:150] if i < len(got) else "<end>"))
    for j in range(i + 1, min(len(got), i + 4)):
        lines.append("  got %s" % got[j][:150])
    return "\n".join(lines)


def run_all(bench, tb_out, tabs, expected, stop_early, jobs=JOBS):
    """Runs all tables in parallel. Returns a list of (table index, diff)."""
    res = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = {ex.submit(bench.run_table, tb_out, p, expected[k], stop_early): k
                for k, (p, _) in enumerate(tabs)}
        for f in concurrent.futures.as_completed(futs):
            r = f.result()
            if r is not None:
                res.append((futs[f], r))
                if stop_early:
                    for g in futs:
                        g.cancel()
    return sorted(res)


# ---------------------------------------------------------------------------
# The cases
# ---------------------------------------------------------------------------
HATCH = 40000           # every script ends with Run/Stop, Space and Enter here, so no case can hang


def timeline(intervals):
    """intervals: (first call, first call after, keys). Returns the script:
    a list of (first call, keys held from then on)."""
    pts = sorted({a for a, b, k in intervals} | {b for a, b, k in intervals} | {0})
    out, last = [], None
    for p in pts:
        keys = 0
        for a, b, k in intervals:
            if a <= p < b:
                keys |= k
        if keys != last:
            out.append((p, keys))
            last = keys
    return out


class Gen:
    def __init__(self, d, model, full=False):
        self.d, self.m, self.full = d, model, full
        self.k = d.key
        self.n = d.menu.n
        self.rnd = random.Random(213)
        g = model.G
        mem = d.menu.members
        self.grp = {"exp": mem(g["EXP_PORT"]), "rrnet": mem(g["SIM_RRNET"]),
                    "kernal": mem(g["KERNAL_MODES"]), "sid": mem(g["SID_SETUP"]),
                    "port": mem(g["SID_PORT"]), "hp": mem(g["HDMI_FF"]), "hn": mem(g["HDMI_FF_NTSC"]),
                    "mach": mem(g["MACHINE_MODE"]), "drv8": mem(g["DRV8_MODE"]),
                    "drv9": mem(g["DRV9_MODE"])}
        self.single = {"reu": model.I["SIM_REU"], "iec": model.I["IEC"]}
        self.cases = []
        K = self.k
        self.seq = [K["LEFT"], K["RIGHT"], K["UP"], K["DOWN"]]

    # -- helpers -------------------------------------------------------------
    def taps(self, keys, start=5, gap=7, hold=3):
        return [(start + i * gap, start + i * gap + hold, k) for i, k in enumerate(keys)]

    def script(self, intervals, hatch=True):
        if hatch:
            intervals = intervals + [(HATCH, HATCH + 3, self.k["RUNSTOP"]), (HATCH + 10, HATCH + 13, self.k["SPACE"]),
                                     (HATCH + 20, HATCH + 23, self.k["RETURN"])]
        return timeline(intervals)

    def bits(self, sel, flags=0):
        b = list(self.d.menu.stdsel) + [0] * (512 - self.n)
        for name, v in sel.items():
            if name in self.single:
                b[self.single[name]] = v
            else:
                for i in self.grp[name]:
                    b[i] = 0
                b[v] = 1
        for i in range(self.m.nflags):
            b[self.n + i] = (flags >> i) & 1
        return b

    def random_sel(self):
        s = {k: self.rnd.choice(v) for k, v in self.grp.items()}
        s["reu"] = self.rnd.randint(0, 1)
        s["iec"] = self.rnd.randint(0, 1)
        return s

    def add(self, target, sel, flags=0, key=None, **kw):
        if key is None:
            key = self.d.optm_key["SELECT"]
        c = Case(self.d, target, key, self.bits(sel, flags), **kw)
        self.cases.append(c)
        return c

    def predict(self, target, sel):
        """The warning of rule 1 that a selection shows (None if there is
        none), from the state functions of the model."""
        m, menu = self.m, self.d.menu
        bits = self.bits(sel)
        stdsel = bits[:self.n]
        gw = menu.words[target]
        if gw & 0x8000:
            stdsel[target] ^= 1
        elif stdsel[target]:
            return None
        else:
            for i, w in enumerate(menu.words):
                if w == gw:
                    stdsel[i] = 0
            stdsel[target] = 1
        m.bits, m.stdsel = bits, stdsel
        found = [x for x in TITLES if m.state(x, True, gw & 0xFF) and not m.state(x, False, gw & 0xFF)]
        return found[0] if found else None

    def trial(self, case):
        """The trace of the model for a case that is not added."""
        Case.id -= 1
        self.m.run(case)
        return self.m.out

    def go(self, start=5):
        return self.taps(self.seq, start)

    # -- rule 1 --------------------------------------------------------------
    def rule1(self):
        """Every selection in the groups of rule 1 on the product of the
        settings that its warnings and their notes read; the other settings
        are random. With a window: once with the box of the warning clear
        (go on, go back, tick and go on, in turn) and once with it set."""
        K, G = self.k, self.grp
        reu, iec = self.single["reu"], self.single["iec"]
        boards = ["3", "4", "5", "6"]
        rr2 = G["rrnet"][:2]        # Off and one of the On items: the SID only reads "Off"
        plans = [
            (G["exp"], [("reu", [0, 1]), ("exp", G["exp"]), ("sid", G["sid"]), ("port", G["port"]),
                        ("board", ["3", "6"])]),
            ([reu], [("reu", [0, 1]), ("exp", G["exp"]), ("sid", G["sid"]), ("port", G["port"]),
                     ("board", ["3", "6"])]),
            (G["rrnet"], [("rrnet", G["rrnet"]), ("sid", G["sid"]), ("port", G["port"])]),
            (G["kernal"], [("kernal", G["kernal"]), ("aut", [0, 1])]),
            (G["sid"], [("sid", G["sid"]), ("port", G["port"]), ("reu", [0, 1]), ("rrnet", rr2)]),
            (G["port"], [("sid", G["sid"]), ("port", G["port"]), ("reu", [0, 1]), ("rrnet", rr2)]),
            (G["hp"], [("hp", G["hp"]), ("hn", G["hn"]), ("mach", G["mach"])]),
            (G["hn"], [("hp", G["hp"]), ("hn", G["hn"]), ("mach", G["mach"])]),
            (G["mach"], [("hp", G["hp"]), ("hn", G["hn"]), ("mach", G["mach"])]),
            ([iec], [("iec", [0, 1]), ("drv8", G["drv8"]), ("drv9", G["drv9"])]),
        ]
        if self.full:
            # the product of all settings of rule 1, with one item of each
            # class of items that are the same for every warning and note:
            # RR-Net Off/On, Kernal JiffyDOS or not, mono or stereo SID, SID
            # port DE00, DF00 or another, Frame Sync Raw or not
            every = [("reu", [0, 1]), ("exp", G["exp"]), ("rrnet", rr2), ("kernal", [G["kernal"][0], G["kernal"][3]]),
                     ("sid", [G["sid"][0], G["sid"][5]]), ("port", G["port"][:1] + G["port"][2:4]),
                     ("hp", G["hp"][1:]), ("hn", G["hn"][1:]), ("mach", G["mach"]), ("iec", [0, 1])]
            plans = [(t, every) for t, _ in plans]
        n = 0
        for targets, dims in plans:
            for target in targets:
                for vals in itertools.product(*[v for _, v in dims]):
                    n += 1
                    sel = self.random_sel()
                    extra = {"board": self.rnd.choice(boards), "aut": self.rnd.randint(0, 1)}
                    for (name, _), v in zip(dims, vals):
                        (extra if name in ("board", "aut") else sel)[name] = v
                    key = self.d.optm_key["SELALT" if n % 5 == 0 else "SELECT"]
                    flags = self.rnd.randint(0, 127)
                    kw = dict(board=extra["board"], aut=extra["aut"], key=key,
                              direct=1 if n % 7 == 0 else 0, t0=self.rnd.randint(0, 65535),
                              step=self.rnd.choice([1, 1, 2, 5]))
                    w = self.predict(target, sel)
                    what = "rule 1: line %d, %s" % (target, ", ".join("%s=%s" % kv for kv in sorted(sel.items())))
                    if not w:
                        self.add(target, sel, flags, what=what + ", no window", **kw)
                        continue
                    f = 1 << self.m.F[w]
                    v = n % 3
                    keys = [self.go(), self.taps([[K["RETURN"], K["SPACE"], K["RUNSTOP"]][n % 9 // 3]]),
                            self.taps([K["F13"], K["RETURN"]]) + self.go(20)][v]
                    self.add(target, sel, flags & ~f, script=self.script(keys),
                             what=what + ", %s, box clear, %s" % (w, ["go on", "go back", "tick"][v]), **kw)
                    self.add(target, sel, flags | f, what=what + ", %s, box set" % w, **kw)

    # -- rule 2 --------------------------------------------------------------
    def rule2(self):
        """The line CRT: REU, mode, loaded or not, Return or Space, confirmed
        before or not, box, visible menu or invisible session, unsaved data,
        board; every window once with each of three scripts."""
        K = self.k
        crt = self.d.menu.members(self.m.G["MOUNT_CRT"])[0]
        n = 0
        for reu, exp, ldf, key, ok, flag, direct, dirty, board in itertools.product(
                (0, 1), self.grp["exp"], (0, 1), ("SELECT", "SELALT"), (0, 1), (0, 1), (0, 1), (0, 1), ("3", "5")):
            n += 1
            sel = self.random_sel()
            sel.update(reu=reu, exp=exp)
            flags = self.rnd.randint(0, 127) & ~(1 << self.m.F["WARN_REU_CRT"])
            flags |= flag << self.m.F["WARN_REU_CRT"]
            v = n % 3
            keys = [self.go(), self.taps([[K["SPACE"], K["RUNSTOP"], K["RETURN"]][n % 9 // 3]]),
                    self.taps([K["F13"], K["RETURN"]]) + self.go(20)][v]
            kw = dict(key=self.d.optm_key[key], ok=ok, direct=direct, board=board, ldf=(self.rnd.randint(0, 1), ldf),
                      step=self.rnd.choice([1, 3]), t0=self.rnd.randint(0, 65535), script=self.script(keys))
            what = "rule 2: REU=%d mode=%d loaded=%d %s confirmed=%d box=%d direct=%d dirty=%d R%s, %s" % (
                reu, exp, ldf, key, ok, flag, direct, dirty, board, ["go on", "go back", "tick"][v])
            if dirty:
                pk = dict(kw)
                del pk["key"]
                probe = Case(self.d, crt, self.d.optm_key[key], self.bits(sel, flags), **pk)
                self.trial(probe)
                end = self.m.io
                kw["until"] = (end + [9, 0xFFFF, 4][v], 0, 0, 0)
                if v == 1:      # go back in the second window, if there is one
                    kw["script"] = self.script(keys + [(end + 6, end + 9, K["SPACE"])])
            self.add(crt, sel, flags, what=what, **kw)

    # -- rule 3 --------------------------------------------------------------
    def rule3(self):
        """Selections that reset the C64 while virtual drives hold unsaved
        data: in both directions, with and without a warning before, saved
        after some calls of HANDLE_IO, cancelled with each key, unrelated
        keys, the tick of a warning that is cancelled in the second window."""
        K, G, I = self.k, self.grp, self.m.I
        base = dict(sid=G["sid"][0], port=G["port"][0], rrnet=G["rrnet"][0], kernal=G["kernal"][0],
                    exp=G["exp"][0], reu=0)
        moves = [   # (target, settings before, description)
            (I["SIM_REU"], dict(), "REU on, hardware slot"),
            (I["SIM_REU"], dict(reu=1), "REU off"),
            (I["SIM_REU"], dict(exp=G["exp"][1]), "REU on, simulated cartridge"),
            (G["exp"][1], dict(), "Simulate cartridge, REU off"),
            (G["exp"][1], dict(reu=1), "Simulate cartridge, REU on"),
            (G["exp"][0], dict(exp=G["exp"][1], reu=1), "Use hardware slot, REU on"),
            (G["kernal"][3], dict(), "JiffyDOS"),
            (G["kernal"][1], dict(), "Games System"),
            (G["kernal"][0], dict(kernal=G["kernal"][3]), "back to Standard"),
            (G["rrnet"][1], dict(), "RR-Net MK2"),
            (G["rrnet"][2], dict(rrnet=G["rrnet"][1]), "RR-Net MK2 to MK3"),
            (G["rrnet"][0], dict(rrnet=G["rrnet"][3]), "RR-Net off"),
            (I["IEC"], dict(), "IEC on: no reset"),
            (G["sid"][2], dict(port=G["port"][3]), "stereo SID at DF00: no reset"),
        ]
        dirty_sets = [  # (VDRIVES_NUM, drives with unsaved data)
            (0, ()), (1, ()), (1, (0,)), (2, (0,)), (2, (1,)), (2, (0, 1)), (3, (2,)), (3, (0, 1, 2)), (2, ())]
        n = 0
        for target, before, desc in moves:
            for vdnum, drives in dirty_sets:
                for mode in ("saved", "back", "back, two keys", "unrelated", "box", "tick back", "direct back"):
                    n += 1
                    sel = dict(base)
                    sel.update(before)
                    w = self.predict(target, sel)
                    flags = 0
                    if mode == "box" and w:
                        flags = 1 << self.m.F[w]
                    first = self.go() if mode != "tick back" else self.taps([K["F13"], K["RETURN"]]) + self.go(20)
                    kw = dict(vdnum=vdnum, step=self.rnd.choice([1, 2, 7]), t0=self.rnd.randint(0, 65535),
                              direct=1 if mode == "direct back" else 0)
                    probe = Case(self.d, target, self.d.optm_key["SELECT"], self.bits(sel, flags),
                                 script=self.script(first if w and not flags else []), **kw)
                    self.trial(probe)
                    end = self.m.io if w and not flags else 0
                    polls = [1, 2, 3, 37][n % 4]
                    until = [0, 0, 0, 0]
                    for dr in drives:
                        until[dr] = end + polls + dr if mode in ("saved", "unrelated", "box") else 0xFFFF
                    keys = list(first) if w and not flags else []
                    if mode in ("back", "back, two keys", "tick back", "direct back"):
                        lk = [K["SPACE"], K["RUNSTOP"], K["RETURN"]][n % 3]
                        keys.append((end + 2 + n % 4, end + 5 + n % 4, lk))
                    if mode == "back, two keys":    # both are new in the same scan
                        uk = [K["RETURN"], K["SPACE"], K["HELP"], K["F13"], K["DOWN"]][n % 5]
                        keys.append((end + 2 + n % 4, end + 5 + n % 4, uk))
                    if mode == "unrelated":
                        for i, uk in enumerate((K["LEFT"], K["F13"], K["HELP"], K["DOWN"], K["SHIFT"])):
                            keys.append((end + 1 + i, end + 2 + i, uk))
                    self.add(target, sel, flags, script=self.script(keys), until=until, **kw,
                             what="rule 3: %s, %d drives, unsaved: %s, %s" % (desc, vdnum, drives, mode))

    # -- the keys of a window --------------------------------------------------
    def keys(self, nrandom):
        """WARN$ASK on the window of IEC (no reset): every key at every
        position of the sequence, repeats, held keys, several keys at once,
        Shift, F13 and Enter, keys from before the window, the minimum time
        and the wrap-around of IO$CYC_MID, random scripts."""
        K, iec = self.k, self.m.I["IEC"]
        seq = self.seq
        allkeys = [K[x] for x in ("UP", "DOWN", "LEFT", "RIGHT", "RETURN", "SPACE", "RUNSTOP", "HELP", "F1", "F3",
                                  "F9", "F11", "F13", "SHIFT")] + [0x4000, 0x8000]
        sel = self.random_sel()
        sel["iec"] = 0

        def add(intervals, what, **kw):
            self.add(iec, sel, 0, script=self.script(intervals), what="keys: " + what, **kw)

        for pos in range(4):
            for wk in allkeys:
                add(self.taps(seq[:pos] + [wk] + seq), "key %04X after %d keys of the sequence" % (wk, pos))
        for pos in range(4):
            for lk in ("RETURN", "SPACE", "RUNSTOP"):
                add(self.taps(seq[:pos] + [K[lk]]), "%s after %d keys" % (lk, pos))
        for hold, gap in ((1, 2), (3, 7), (50, 60), (1, 1000)):
            add(self.taps(seq, 5, gap, hold), "the sequence, held %d, every %d calls" % (hold, gap))
        add(self.taps([s for s in seq for _ in (0, 1)]), "every key twice")
        add(self.taps([seq[0], seq[0], seq[0], seq[1], seq[1], seq[2], seq[2], seq[2], seq[3]]), "repeats")
        add(self.taps([seq[0], seq[1], seq[0], seq[1], seq[2], seq[3]]), "left after right restarts")
        add(self.taps([seq[0], seq[1], seq[2], seq[1], seq[0], seq[1], seq[2], seq[3]]), "right after up")
        add(self.taps([seq[0], seq[1], seq[2], seq[2], seq[3]]), "up twice")
        add(self.taps([seq[1], seq[2], seq[3]] + seq), "a wrong start")
        add(self.taps(seq[:2]) + [(20, 420, seq[2])] + self.taps([seq[3]], 430), "up held for 400 calls")
        add(self.taps(seq[:3]) + [(30, 1030, seq[3])], "down held for 1000 calls at the end")
        add([(5, 405, seq[0])] + self.taps(seq[1:], 410), "left held for 400 calls")
        add(self.taps(seq[:3]) + [(30, 300, seq[2])] + self.taps([seq[3]], 320), "up held again")
        add(self.taps(seq[:1]) + [(20, 230, seq[1] | seq[2])] + self.taps(seq[2:], 240), "right and up at once")
        add([(5, 8, seq[0] | seq[1] | seq[2] | seq[3])] + self.taps(seq, 20), "all four at once")
        add([(5, 8, seq[0] | K["SPACE"])], "left and space at once")
        add([(5, 8, K["RETURN"] | K["F13"])] + self.go(20), "F13 and Enter at once")
        add(self.taps([K["F13"], K["RETURN"]]) + self.go(20), "tick")
        add(self.taps([K["F13"], K["RETURN"], K["F13"], K["RETURN"]]) + self.go(40), "tick and untick")
        add(self.taps([K["F13"], K["F13"], K["RETURN"]]) + self.go(40), "F13 twice, Enter")
        add(self.taps([K["F13"], K["SHIFT"], K["RETURN"]]) + self.go(40), "F13, Shift, Enter")
        for x in ("F1", "HELP", "LEFT", "F11", "UP"):
            add(self.taps([K["F13"], K[x], K["RETURN"]]) + self.go(40), "F13, %s, Enter" % x)
        add(self.taps([K["F13"], K["SPACE"]]), "F13, Space")
        add(self.taps(seq[:2] + [K["F13"], K["RETURN"]] + seq[2:]), "tick in the middle")
        add(self.taps(seq[:3] + [K["F13"]] + seq[3:]), "F13 before the last key")
        add([(1, 400, K["SHIFT"])] + self.go(), "Shift held")
        add([(5, 9, K["SHIFT"] | K["F13"])] + self.taps([K["RETURN"]], 12) + self.go(20), "Shift and F13 at once")
        add([(0, 10, K["RETURN"])] + self.go(20), "Enter from the selection held", pressed=K["RETURN"])
        add([(0, 10, K["SPACE"])] + self.go(20), "Space from the selection held", pressed=K["SPACE"])
        add(self.go(), "Enter and Space pressed before", newkeys=K["RETURN"] | K["SPACE"] | K["RUNSTOP"])
        add([(0, 3, K["RETURN"])] + self.go(20), "Enter not seen before")
        add([(0, 300, K["UP"])] + self.go(310), "up held and repeating before", pressed=K["UP"],
            rep=(0, 0, 900, 2))
        add([(0, 300, K["DOWN"])] + self.go(310), "down held before", pressed=K["DOWN"], rep=(990, 1, 0, 0))
        add([(0, 50, K["LEFT"])] + self.taps(seq[1:], 60), "left held before", pressed=K["LEFT"])
        for step in (1, 2, 7, 57, 114, 228, 229, 230, 1000, 40000):
            add(self.go(), "time: %d ticks per call" % step, step=step)
        for t0 in (65535 - 300, 65535 - 254, 65535 - 30, 65535, 0):
            add(self.go(), "time: start at %d" % t0, t0=t0)
            add(self.go(), "time: start at %d, 3 ticks per call" % t0, t0=t0, step=3)
        add(self.taps(seq[:3]) + [(26, 27, seq[3])], "down for one call only")
        add(self.taps(seq[:3]) + [(26, 27, seq[3]), (28, 600, seq[0])], "left held after the last key")
        add(self.taps(seq[:3]) + [(26, 27, seq[3]), (28, 600, K["SPACE"])], "space held after the last key")
        add(self.taps(seq) + [(200, 300, K["RETURN"])], "Enter pressed before the window closes, held after")
        add(self.taps(seq) + [(240, 260, K["F1"])], "F1 pressed and released during the last 0.3 s")
        add(self.taps(seq[:2]) + [(20, 30, K["RUNSTOP"] | K["F13"])], "Run/Stop and F13 at once")
        # random scripts
        weights = [(k, 6) for k in seq] + [(K["RETURN"], 1), (K["SPACE"], 1), (K["RUNSTOP"], 1), (K["F13"], 2),
                                           (K["SHIFT"], 1), (K["HELP"], 1), (K["F1"], 1), (0x4000, 1)]
        pool = [k for k, w in weights for _ in range(w)]
        for i in range(nrandom):
            ivs, t = [], self.rnd.randint(0, 5)
            for _ in range(self.rnd.randint(2, 14)):
                k = self.rnd.choice(pool)
                if self.rnd.random() < 0.15:
                    k |= self.rnd.choice(pool)
                hold = self.rnd.choice([1, 1, 2, 3, 5, 20, 300])
                ivs.append((t, t + hold, k))
                t += self.rnd.choice([0, 1, 2, 3, 6, 15, 260])
            if self.rnd.random() < 0.7:
                ivs += self.go(t + 1)
            add(ivs, "random %d" % i, step=self.rnd.choice([1, 1, 2, 3, 13, 77, 229]),
                t0=self.rnd.randint(0, 65535),
                pressed=self.rnd.choice([0, 0, 0, K["RETURN"], K["SPACE"] | K["UP"]]),
                newkeys=self.rnd.choice([0, 0, K["RETURN"], K["LEFT"]]))

    # -- the screens ------------------------------------------------------------
    def screens(self):
        """Every window with every note, dumped completely, and the states of
        the keys and the box."""
        K, G, I = self.k, self.grp, self.m.I
        mono, stereo = G["sid"][0], G["sid"][2]
        d4, d5, de, df = G["port"][0], G["port"][1], G["port"][2], G["port"][3]
        rr_off, rr_on = G["rrnet"][0], G["rrnet"][1]
        go = self.script(self.go())
        plans = [
            (I["SIM_REU"], dict(reu=0, exp=G["exp"][0], sid=mono), {}, "REU"),
            (I["SIM_REU"], dict(reu=0, exp=G["exp"][0], sid=stereo, port=df), {}, "REU, DF00"),
            (I["SIM_REU"], dict(reu=0, exp=G["exp"][1], sid=stereo, port=df), dict(board="3"), "REU+CRT, R3"),
            (I["SIM_REU"], dict(reu=0, exp=G["exp"][1], sid=stereo, port=df), dict(board="6"), "REU+CRT, DF00"),
            (I["SIM_REU"], dict(reu=0, exp=G["exp"][1], sid=stereo, port=de), dict(board="4"), "REU+CRT"),
            (rr_on, dict(rrnet=rr_off, sid=stereo, port=d5), {}, "RR-Net"),
            (rr_on, dict(rrnet=rr_off, sid=stereo, port=de), {}, "RR-Net, DE00"),
            (G["kernal"][3], dict(kernal=G["kernal"][0]), dict(aut=1), "JiffyDOS"),
            (G["kernal"][3], dict(kernal=G["kernal"][0]), dict(aut=0), "JiffyDOS, no jd-c64.bin"),
            (df, dict(sid=stereo, port=d4, reu=0, rrnet=rr_on), {}, "SID DF00"),
            (df, dict(sid=stereo, port=d4, reu=1, rrnet=rr_off), {}, "SID DF00, REU"),
            (de, dict(sid=stereo, port=d4, reu=1, rrnet=rr_on), {}, "SID DE00, RR-Net"),
            (de, dict(sid=stereo, port=d4, reu=1, rrnet=rr_off), {}, "SID DE00"),
            (G["hp"][2], dict(hp=G["hp"][1]), {}, "HDMI Raw PAL"),
            (G["hn"][2], dict(hn=G["hn"][1]), {}, "HDMI Raw NTSC"),
        ]
        for a, b in ((0, 0), (0, 3), (3, 0), (3, 3)):
            plans.append((I["IEC"], dict(iec=0, drv8=G["drv8"][a], drv9=G["drv9"][b]), {},
                          "IEC, drive 8 %s, drive 9 %s" % ("off" if a == 3 else "on", "off" if b == 3 else "on")))
        for target, sel, kw, what in plans:
            s = self.random_sel()
            s.update(sel)
            self.add(target, s, 0, script=go, dump=1, what="screen: " + what, **kw)
        s = self.random_sel()
        s.update(kernal=G["kernal"][0])
        self.add(G["kernal"][1], s, 0, script=self.script(self.taps([K["SPACE"]], 30)), until=(0xFFFF, 0, 0, 0),
                 dump=1, what="screen: Please wait")
        s = self.random_sel()
        s["iec"] = 0
        self.add(I["IEC"], s, 0, dump=1, what="screen: the states of the keys and of the box",
                 script=self.script(self.taps([K["F13"], K["RETURN"], K["F13"]] + self.seq[:3] + [K["F13"], K["RETURN"],
                                               K["F13"], K["RETURN"], self.seq[3]])))

    # -- other selections ------------------------------------------------------
    def others(self, count):
        """Selections in groups without a warning: the same code as before."""
        G, menu = self.m.G, self.d.menu
        skip = {G["DRV8_MODE"], G["DRV9_MODE"], 0xFF, 0}
        lines = [i for i, w in enumerate(menu.words) if not w & 0x4000 and w & 0xFF not in skip]
        warn_groups = {G[x] for x in ("EXP_PORT", "REU", "SIM_RRNET", "KERNAL_MODES", "SID_SETUP", "SID_PORT",
                                      "HDMI_FF", "HDMI_FF_NTSC", "MACHINE_MODE", "IEC", "MOUNT_CRT")}
        lines = [i for i in lines if menu.words[i] & 0xFF not in warn_groups]
        for i in range(count):
            t = self.rnd.choice(lines)
            sel = self.random_sel()
            self.add(t, sel, self.rnd.randint(0, 127), key=self.d.optm_key[self.rnd.choice(["SELECT", "SELALT"])],
                     what="other: line %d" % t, direct=self.rnd.randint(0, 1))


# ---------------------------------------------------------------------------
# Static checks
# ---------------------------------------------------------------------------
def static_checks(d, model, errors):
    cfg = re.sub(r"--[^\n]*", "", read(CONFIG))
    flags = {m.group(1): int(m.group(2)) for m in
             re.finditer(r"^constant\s+OPTM_FLAG_(\w+)\s*:\s*natural\s*:=\s*(\d+)", cfg, re.M)}
    nflags = vhdl_natural(cfg, "OPTM_FLAGS")
    if sorted(flags.values()) != list(range(nflags or 0)):
        errors.append("config.vhd: the flags OPTM_FLAG_* are not numbered 0..OPTM_FLAGS-1 without a gap: %s"
                      % sorted(flags.items(), key=lambda kv: kv[1]))
    exported = {n[len("C64_FLAG_"):]: v for n, v in d.c.items() if n.startswith("C64_FLAG_")}
    if exported != flags:
        errors.append("make_rom.sh exports the flags as %s, config.vhd has %s" % (exported, flags))
    if d.c.get("OPTM_FLAGS") != nflags:
        errors.append("make_rom.sh exports OPTM_FLAGS = %s, config.vhd has %s" % (d.c.get("OPTM_FLAGS"), nflags))
    if vhdl_natural(cfg, "OPTM_SIZE") + (nflags or 0) > 512:
        errors.append("OPTM_SIZE + OPTM_FLAGS is more than 512")
    # the testbed calls WARN_INIT itself: the firmware has to do it as well
    start = re.search(r"^START_FIRMWARE\b.*?\bRBRA\s+START_SHELL,\s*1", read(CORE), re.M | re.S)
    if not start or not re.search(r"^[^;\n]*\bRSUB\s+WARN_INIT,\s*1", start.group(0), re.M):
        errors.append("m2m-rom.asm: START_FIRMWARE does not call WARN_INIT before it jumps to START_SHELL")
    wn = re.search(r"^WARN_NUM\s+\.EQU\s+(\S+)", read(WARN_C64), re.M)
    if not wn or int(wn.group(1), 0) != nflags:
        errors.append("warnings_c64.asm: WARN_NUM is %s, OPTM_FLAGS is %s" % (wn and wn.group(1), nflags))
    # the table of SPEC.md section 2: the flags and the titles
    sec2 = re.search(r"^## 2\..*?(?=^\*\*Rule 1)", read(SPEC), re.M | re.S)
    spec = {m.group(1): m.group(2).strip() for m in
            re.finditer(r"^\|\s*`(WARN_\w+)`\s*\|\s*([^|]+?)\s*\|", sec2.group(0) if sec2 else "", re.M)}
    if spec != TITLES:
        errors.append("SPEC.md section 2 has the warnings %s, the test knows %s" % (spec, TITLES))
    if sorted(flags) != sorted(TITLES):
        errors.append("the flags of config.vhd %s are not the warnings of SPEC.md %s" % (sorted(flags), sorted(TITLES)))
    # every window with every note: line length, title in line 2, end of the
    # text in line 17, empty characters between the text and the lines
    notes = {"WARN_REU": [[], ["WRN_N_SID_DF00"]],
             "WARN_REU_CRT": [[], ["WRN_N_R3"], ["WRN_N_SID_DF00"], ["WRN_N_R3", "WRN_N_SID_DF00"]],
             "WARN_RRNET": [[], ["WRN_N_SID_DE00"]], "WARN_JIFFYDOS": [[], ["WRN_N_JIFFYDOS"]],
             "WARN_SID": [[], ["WRN_N_REU"], ["WRN_N_RRNET"]], "WARN_HDMI_RAW": [[]],
             "WARN_IEC": [["WRN_IEC_0"], ["WRN_IEC_8"], ["WRN_IEC_9"], ["WRN_IEC_89"]]}
    n = 0
    for w, variants in notes.items():
        for nt in variants:
            n += 1
            what = "%s %s" % (w, nt)
            check_layout(d, Layout(d), text_of(d, w, nt), TITLES[w], errors, what)
            for k, box, armed in ((0, 0, 0), (4, 1, 1)):
                check_margins(d, render(d, Layout(d), "ask", text_of(d, w, nt), k, box, armed), "ask", errors, what)
    check_layout(d, Layout(d), ["WRN_WAIT"], "Please wait", errors, "the window of rule 3")
    check_margins(d, render(d, Layout(d), "wait", ["WRN_WAIT"]), "wait", errors, "the window of rule 3")
    for lab in ("WRN_ASK", "WRN_HINT_F13", "WRN_HINT_ENTER"):
        t = "".join(chr(c) for c in d.s[lab] if c not in (0, 10))
        for line in t.split("\r"):
            if len(line) > d.dx - 3:
                errors.append("%s: a line has %d characters" % (lab, len(line)))
    if len(d.s["WRN_HINT_F13"]) != len(d.s["WRN_HINT_ENTER"]):
        errors.append("the two hints have different lengths: one does not overwrite the other")
    sc = Screen(d)
    sc.printstr(d.s["WRN_ASK"], 1, 21)
    last = max(y for y in range(sc.dy) if sc.row(y)[1:d.dx - 1].strip("\x00 "))
    if Layout(d).hint_y >= d.dy - 1 or last >= d.dy - 1:
        errors.append("the instructions do not fit above the frame")
    return n + 1


# ---------------------------------------------------------------------------
# Without RELEASE: the stubs of warnings_c64.asm and the size of the firmware
# ---------------------------------------------------------------------------
STUB_TB = r"""
#include "{qsysdef}"
#include "{mondef}"
                .ORG    0x8000
                MOVE    S_BEGIN, R8
                SYSCALL(puts, 1)
                MOVE    0x1234, R8
                MOVE    WARN_REU_CRT_OK, R0
                MOVE    R8, @R0
                MOVE    0x1010, R0
                MOVE    0x1111, R1
                MOVE    0x1212, R2
                MOVE    0x1313, R3
                MOVE    0x1414, R4
                MOVE    0x1515, R5
                MOVE    0x1616, R6
                MOVE    0x1717, R7
                MOVE    0x1818, R8
                MOVE    0x1919, R9
                MOVE    0x1A1A, R10
                MOVE    0x1B1B, R11
                MOVE    0x1C1C, R12
                MOVE    SP, R13
                MOVE    R13, @--SP
                MOVE    SP, R13
                OR      0x0004, SR              ; Carry set before the call
                RSUB    WARN_PRE, 1
                RSUB    TB_PRINT, 1
                OR      0x0004, SR
                RSUB    WARN_INIT, 1
                RSUB    TB_PRINT, 1
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; print Carry, R0..R12, the stack pointer and WARN_REU_CRT_OK
TB_PRINT        MOVE    SR, @--SP
                MOVE    R8, @--SP
                MOVE    R8, @--SP
                MOVE    SP, R8
                ADD     2, R8
                MOVE    @R8, R8
                AND     0x0004, R8
                SYSCALL(puthex, 1)
                MOVE    @SP++, R8
                RSUB    PH, 1
                MOVE    R0, R8
                RSUB    PH, 1
                MOVE    R1, R8
                RSUB    PH, 1
                MOVE    R2, R8
                RSUB    PH, 1
                MOVE    R3, R8
                RSUB    PH, 1
                MOVE    R4, R8
                RSUB    PH, 1
                MOVE    R5, R8
                RSUB    PH, 1
                MOVE    R6, R8
                RSUB    PH, 1
                MOVE    R7, R8
                RSUB    PH, 1
                MOVE    R9, R8
                RSUB    PH, 1
                MOVE    R10, R8
                RSUB    PH, 1
                MOVE    R11, R8
                RSUB    PH, 1
                MOVE    R12, R8
                RSUB    PH, 1
                MOVE    SP, R8
                ADD     3, R8
                RSUB    PH, 1
                MOVE    WARN_REU_CRT_OK, R8
                MOVE    @R8, R8
                RSUB    PH, 1
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                MOVE    @SP++, SR
                RET
PH              MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET
S_BEGIN         .ASCII_W "== BEGIN ==\n"
S_DONE          .ASCII_W "DONE\n"
S_BLANK         .ASCII_W " "
WARN_REU_CRT_OK .BLOCK  1

{stub}
"""


def nonrelease_checks(bench, errors):
    """The firmware without RELEASE: the two stubs of warnings_c64.asm return
    Carry = 0 and change nothing else, and the whole firmware assembles and
    leaves room for its heap (7168 words) and stack (1536 words) below 0xFEE0."""
    text = read(WARN_C64)
    m = re.search(r"^#ifndef RELEASE\n(.*?)^#else\n", text, re.M | re.S)
    if not m:
        errors.append("warnings_c64.asm: no #ifndef RELEASE ... #else branch")
        return
    work = bench.work
    open(os.path.join(work, "stub_tb.asm"), "w").write(
        STUB_TB.format(qsysdef=QSYSDEF, mondef=MONDEF, stub=m.group(1)))
    r = subprocess.run([ASM, "stub_tb.asm"], cwd=work, capture_output=True, text=True, env=bench.env)
    out = os.path.join(work, "stub_tb.out")
    if not os.path.exists(out) or "assemble:" in r.stdout:
        errors.append("the stubs without RELEASE do not assemble: " + r.stdout[-500:])
        return
    r = subprocess.run([EMU, "-b", "0x8000", MON, out], stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=60)
    lines = [l.strip() for l in r.stdout.replace("\r", "").split("\n") if l.strip()]
    try:
        lines = lines[lines.index("== BEGIN ==") + 1:lines.index("DONE")]
    except ValueError:
        errors.append("the stub testbed did not run: %r" % r.stdout[-300:])
        return
    regs = "1818 1010 1111 1212 1313 1414 1515 1616 1717 1919 1A1A 1B1B 1C1C"
    if len(lines) != 2 or not re.match(r"^0000 %s [0-9A-F]{4} 1234$" % regs, lines[0]) \
            or not re.match(r"^0004 %s [0-9A-F]{4} 1234$" % regs, lines[1]) \
            or lines[0].split()[-2] != lines[1].split()[-2]:
        errors.append("the stubs without RELEASE: expected WARN_PRE to return Carry 0, WARN_INIT to keep the "
                      "Carry, and both to keep all registers, the stack pointer and WARN_REU_CRT_OK, got %r"
                      % lines)
    # the firmware without RELEASE: a copy of CORE/m2m-rom with RELEASE off
    d = os.path.join(work, "CORE", "m2m-rom")
    for f in os.listdir(COREDIR):
        if f.endswith(".asm") and f not in ("osm_const.asm", "globals.asm", "shell_fhandles.asm",
                                            "shell_fh_ptrs.asm"):
            shutil.copy(os.path.join(COREDIR, f), os.path.join(d, f))
    if not os.path.exists(os.path.join(work, "M2M")):
        os.symlink(os.path.join(REPO, "M2M"), os.path.join(work, "M2M"))
    src = read(os.path.join(d, "m2m-rom.asm"))
    if len(re.findall(r"^#define RELEASE\s*$", src, re.M)) != 1:
        errors.append("m2m-rom.asm: no single \"#define RELEASE\"")
        return
    open(os.path.join(d, "debug.asm"), "w").write(re.sub(r"^#define RELEASE\s*$", "", src, flags=re.M))
    r = subprocess.run([ASM, "debug.asm"], cwd=d, capture_output=True, text=True, env=bench.env, timeout=300)
    lis = os.path.join(d, "debug.lis")
    if not os.path.exists(os.path.join(d, "debug.out")) or "assemble:" in r.stdout:
        errors.append("the firmware without RELEASE does not assemble: " + r.stdout[-800:])
        return
    heap = None
    for line in open(lis, errors="replace"):
        mm = re.match(r"^\d+\s+([0-9A-F]{4})\s+[0-9A-F]{4}\s+HEAP\s+\.BLOCK", line)
        if mm:
            heap = int(mm.group(1), 16)
    if heap is None:
        errors.append("the firmware without RELEASE: HEAP not found in the listing")
    elif heap + 7168 + 1536 > 0xFEE0:
        errors.append("the firmware without RELEASE: HEAP at 0x%04X + 7168 + 1536 words is above 0xFEE0 "
                      "by %d words" % (heap, heap + 7168 + 1536 - 0xFEE0))
    else:
        return "HEAP at 0x%04X, %d words left below 0xFEE0" % (heap, 0xFEE0 - heap - 7168 - 1536)


# ---------------------------------------------------------------------------
# Mutants of the extracted code: (name, part, old, new) or (name, part,
# [(old, new), ...]); each must make the comparison fail
# ---------------------------------------------------------------------------
MUTANTS = [
    # warnings.asm: the keys
    ("ask_osm_on_after_leave", "warn", "_WARNA_LEAVE    RSUB    _WARN_KEYS_DONE, 1\n                RSUB    SCR$OSM_OFF, 1",
     "_WARNA_LEAVE    RSUB    _WARN_KEYS_DONE, 1\n                MOVE    R0, R0"),
    ("ask_last_key_restarts", "warn", "CMP     @R3, R8                 ; the last key once more?\n"
     "                RBRA    _WARNA_KEY, Z           ; yes: ignore it",
     "CMP     @R3, R8                 ; the last key once more?\n                MOVE    R0, R0"),
    ("ask_any_key_restarts", "warn", "AND     WARN_CRSR_MASK, R4\n                RBRA    _WARNA_KEY, Z           ; yes: ignore it",
     "AND     WARN_CRSR_MASK, R4\n                MOVE    R0, R0"),
    ("ask_wrong_key_not_first", "warn", "RSUB    _WARN_MARKS, 1          ; ..might be the first key\n"
     "                RBRA    _WARNA_4, 1", "RSUB    _WARN_MARKS, 1\n                RBRA    _WARNA_KEY, 1"),
    ("ask_no_release_wait", "warn", "AND     WARN_CRSR_MASK, R5      ; cursor key still pressed?\n"
     "                RBRA    _WARNA_DONE, !Z", "AND     WARN_CRSR_MASK, R5\n                MOVE    R0, R0"),
    ("ask_no_min_time", "warn", "RBRA    _WARNA_DONE, N", "MOVE    R0, R0"),
    ("ask_min_time_228", "warn", "WARN_T_DONE     .EQU 229", "WARN_T_DONE     .EQU 228"),
    ("ask_min_time_signed", "warn", "RBRA    _WARNA_DONE, N", "RBRA    _WARNA_DONE, V"),
    ("ask_release_any_key", "warn", "AND     WARN_CRSR_MASK, R5      ; cursor key still pressed?",
     "AND     0x007F, R5"),
    ("ask_f13_stays_armed", "warn", "XOR     R2, R2\n                CMP     M2M$KEY_RETURN, R8",
     "CMP     M2M$KEY_RETURN, R8"),
    ("ask_no_tick", "warn", "XOR     1, R1                   ; change the box", "MOVE    1, R1"),
    ("ask_tick_lost", "warn", "MOVE    @SP++, R8\n                OR      0x0004, SR              ; set Carry: go on",
     "MOVE    @SP++, R8\n                XOR     R8, R8\n                OR      0x0004, SR"),
    ("ask_shift_is_a_key", "warn", "CMP     M2M$KEY_SHIFT, R8       ; Shift is not a key", "CMP     0x7777, R8"),
    ("ask_old_keys_count", "warn", "_WARN_KEYS_INIT INCRB\n                MOVE    KEYB_NEWKEYS, R0\n"
     "                MOVE    0, @R0", "_WARN_KEYS_INIT INCRB\n                MOVE    KEYB_NEWKEYS, R0\n"
     "                MOVE    @R0, @R0"),
    ("no_hm_keyread", "warn", "MOVE    HM_KEYREAD, R0\n                MOVE    1, @R0",
     "MOVE    HM_KEYREAD, R0\n                MOVE    @R0, @R0"),
    ("leave_no_runstop", "warn", "CMP     M2M$KEY_RUNSTOP, R8", "CMP     0x7777, R8"),
    ("leave_f13_return", "warn", "_WARNA_2        RSUB    _WARN_BOX, 1            ; show the old hint again",
     "_WARNA_2        RBRA    _WARNA_KEY, 1"),
    ("keys_done_no_scan", "warn", "_WARN_KEYS_DONE INCRB\n                RSUB    KEYB$SCAN, 1",
     "_WARN_KEYS_DONE INCRB"),
    ("keys_done_new_kept", "warn", "RSUB    KEYB$SCAN, 1\n                MOVE    KEYB_NEWKEYS, R0\n"
     "                MOVE    0, @R0\n                DECRB", "RSUB    KEYB$SCAN, 1\n                DECRB"),
    ("keys_done_missing_at_wait_leave", "warn",
     "RSUB    _WARN_KEYS_DONE, 1\n                RSUB    SCR$OSM_OFF, 1\n                SYSCALL(leave, 1)\n"
     "                AND     0xFFFB, SR              ; clear Carry: leave\n                RET\n\n_WARNW_DONE",
     "RSUB    SCR$OSM_OFF, 1\n                SYSCALL(leave, 1)\n"
     "                AND     0xFFFB, SR              ; clear Carry: leave\n                RET\n\n_WARNW_DONE"),
    ("keys_done_missing_at_go", "warn", "RSUB    _WARN_KEYS_DONE, 1\n                RSUB    SCR$OSM_OFF, 1\n"
     "                MOVE    R1, @--SP", "RSUB    SCR$OSM_OFF, 1\n                MOVE    R1, @--SP"),
    # warnings.asm: the screen
    ("mark_up_column", "warn", ".DW     M2M$KEY_UP,    24, 4", ".DW     M2M$KEY_UP,    25, 4"),
    ("marks_one_ahead", "warn", "RBRA    _WARN_MARKS_2, N        ; yes", "RBRA    _WARN_MARKS_2, !Z"),
    ("title_not_colored", "warn", "MOVE    M2M$SA_COL_TTLE, R11", "MOVE    M2M$SA_COL_STD, R11"),
    ("box_check_mark", "warn", "WARN_BOX_ON     .DW     251, 0", "WARN_BOX_ON     .DW     250, 0"),
    ("separator_char", "warn", "MOVE    M2M$NC_SH, R11", "MOVE    M2M$FC_SH, R11"),
    ("hint_not_updated", "warn", "_WARN_BOX_2     MOVE    WRN_HINT_ENTER, R8", "_WARN_BOX_2     MOVE    WRN_HINT_F13, R8"),
    # warnings.asm: WARN$WAIT
    ("wait_never_done", "warn", "RBRA    _WARNW_DONE, !C", "MOVE    R0, R0"),
    ("wait_no_leave", "warn", "RSUB    _WARN_IS_LEAVE, 1\n                RBRA    _WARNW_LOOP, !C\n",
     "RSUB    _WARN_IS_LEAVE, 1\n                RBRA    _WARNW_LOOP, !C\n"
     "                OR      0x0004, SR\n                RBRA    _WARNW_DONE, 1\n"),
    # warnings_c64.asm: rule 1
    ("rule1_after_only", "warn_c64", "XOR     R7, R7\n                RSUB    _WRN_STATE, 1\n"
     "                RBRA    _WRNP_SHOW, !C          ; found", "RBRA    _WRNP_SHOW, 1"),
    ("rule1_reu_mode", "warn_c64", "_WRNS_REU       MOVE    C64_OSM_SIM_REU, R8\n                RSUB    _WRN_GET, 1\n"
     "                RBRA    _WRNS_NO, !C\n                MOVE    C64_OSM_EXP_PORT_HW, R8",
     "_WRNS_REU       MOVE    C64_OSM_SIM_REU, R8\n                RSUB    _WRN_GET, 1\n"
     "                RBRA    _WRNS_NO, !C\n                MOVE    C64_OSM_SIM_REU, R8"),
    ("rule1_rrnet_inverted", "warn_c64", "RSUB    _WRN_GET, 1\n                RBRA    _WRNS_NO, C\n"
     "                RBRA    _WRNS_YES, 1\n\n_WRNS_JIFFYDOS", "RSUB    _WRN_GET, 1\n                RBRA    _WRNS_YES, C\n"
     "                RBRA    _WRNS_NO, 1\n\n_WRNS_JIFFYDOS"),
    ("rule1_sid_8580_stereo", "warn_c64", "MOVE    C64_OSM_MONO_8580, R8\n                RSUB    _WRN_GET, 1\n"
     "                RBRA    _WRNS_NO, C", "MOVE    C64_OSM_MONO_8580, R8"),
    ("rule1_sid_de00_ignored", "warn_c64", "MOVE    C64_OSM_STEREO_R_DE00, R8\n                RSUB    _WRN_GET, 1\n"
     "                RBRA    _WRNS_YES, C", "MOVE    C64_OSM_STEREO_R_DE00, R8"),
    ("rule1_sid_port_change", "warn_c64", "CMP     C64_OPTM_G_SID_PORT, R0\n                RBRA    _WRNS_NO, Z",
     "CMP     C64_OPTM_G_SID_PORT, R0"),
    ("rule1_hdmi_ntsc_group", "warn_c64", "MOVE    C64_OSM_HDMI_RAW_NTSC, R8\n                CMP     C64_OPTM_G_HDMI_FF_NTSC, R0",
     "MOVE    C64_OSM_HDMI_RAW, R8\n                CMP     C64_OPTM_G_HDMI_FF_NTSC, R0"),
    ("rule1_hdmi_any_group", "warn_c64", "CMP     C64_OPTM_G_HDMI_FF, R0\n                RBRA    _WRN_GET, Z",
     "CMP     C64_OPTM_G_HDMI_FF, R0\n                RBRA    _WRN_GET, 1"),
    ("rule1_iec_missing", "warn_c64", "CMP     C64_FLAG_WARN_IEC, R4\n                RBRA    _WRNS_NO, !Z",
     "RBRA    _WRNS_NO, 1"),
    ("before_from_heap", "warn_c64", "_WRNG_BEFORE    RSUB    M2M$GET_SETTING, 1", "_WRNG_BEFORE    MOVE    R0, R0"),
    ("box_ignored", "warn_c64", "CMP     1, R9\n                RBRA    _WRNP_WAIT, Z", "CMP     1, R9"),
    ("flag_always_saved", "warn_c64", "_WRNP_GO        CMP     0, R6\n                RBRA    _WRNP_GO_1, Z",
     "_WRNP_GO        CMP     0, R6"),
    ("flag_of_next_warning", "warn_c64", "MOVE    @R8, R8\n                ADD     R4, R8\n                MOVE    1, R9",
     "MOVE    @R8, R8\n                ADD     R4, R8\n                ADD     1, R8\n                MOVE    1, R9"),
    ("tick_saved_on_cancel", "warn_c64", "_WRNP_CANCEL    SYSCALL(leave, 1)",
     "_WRNP_CANCEL    CMP     0, R6\n                RBRA    _WRNP_CANCEL_M, Z\n"
     "                MOVE    OPTM_ICOUNT, R8\n                MOVE    @R8, R8\n                ADD     R4, R8\n"
     "                MOVE    1, R9\n                RSUB    M2M$SET_SETTING, 1\n_WRNP_CANCEL_M  SYSCALL(leave, 1)"),
    # warnings_c64.asm: rules 2 and 3
    ("rule3_never", "warn_c64", "RSUB    VD_ANY_DIRTY, 1\n                RBRA    _WRNP_GO, !C",
     "RSUB    VD_ANY_DIRTY, 1\n                RBRA    _WRNP_GO, 1"),
    ("rule3_every_group", "warn_c64", "XOR     R3, R3                  ; R3: 1=selection resets the",
     "MOVE    1, R3"),
    ("rule3_no_rrnet", "warn_c64", "CMP     C64_OPTM_G_SIM_RRNET, R0\n                RBRA    _WRNP_FIND, !Z",
     "RBRA    _WRNP_FIND, 1"),
    ("rule3_cancel_ignored", "warn_c64", "RSUB    WARN$WAIT, 1\n                RBRA    _WRNP_CANCEL, !C",
     "RSUB    WARN$WAIT, 1"),
    ("rule2_ok_ignored", "warn_c64", "MOVE    WARN_REU_CRT_OK, R8\n                CMP     1, @R8\n"
     "                RBRA    _WRNP_OK, Z", "MOVE    WARN_REU_CRT_OK, R8"),
    ("rule3_crt_line_never", "warn_c64", "MOVE    1, R3                   ; hardware slot: reset",
     "MOVE    0, R3"),
    ("rule3_crt_line_only_with_reu", "warn_c64", "RBRA    _WRNP_WAIT, !C          ; ..if the REU is off",
     "RBRA    _WRNP_OK, !C"),
    ("rule3_crt_line_confirms", "warn_c64", "_WRNP_CRT_2     MOVE    WARN_NUM, R4",
     "_WRNP_CRT_2     MOVE    C64_FLAG_WARN_REU_CRT, R4"),
    ("rule2_case_a_as_b", "warn_c64", "RBRA    _WRNP_SHOW, Z           ; case a)", "MOVE    R0, R0"),
    ("rule2_space_unload_warns", "warn_c64", "CMP     OPTM_KEY_SELALT, R2     ; Space: unload\n"
     "                RBRA    _WRNP_OK, Z", "CMP     OPTM_KEY_SELALT, R2"),
    ("rule2_reu_off_warns", "warn_c64", "RBRA    _WRNP_WAIT, !C          ; ..if the REU is off", "MOVE    R0, R0"),
    ("rule2_loaded_warns", "warn_c64", "CMP     1, R1                   ; case b)\n"
     "                RBRA    _WRNP_OK, Z", "CMP     1, R1"),
    ("ok_not_set", "warn_c64", "MOVE    WARN_REU_CRT_OK, R8\n                MOVE    1, @R8",
     "MOVE    WARN_REU_CRT_OK, R8\n                MOVE    0, @R8"),
    ("redraw_missing", "warn_c64", "RSUB    OPTM_SHOW, 1\n                RSUB    SCR$OSM_O_ON, 1", "MOVE    R0, R0"),
    ("redraw_before_browser", "warn_c64", "CMP     C64_OPTM_G_MOUNT_CRT, R0\n"
     "                RBRA    _WRNP_OK, Z             ; file browser comes next", "MOVE    R0, R0"),
    ("redraw_invisible", "warn_c64", "RBRA    _WRNP_OK, !Z            ; yes: no menu", "MOVE    R0, R0"),
    ("init_no_clear", "warn_c64", "MOVE    WARN_REU_CRT_OK, R0\n                MOVE    0, @R0",
     "MOVE    WARN_REU_CRT_OK, R0\n                MOVE    @R0, @R0"),
    ("pre_r10_lost", "warn_c64", "_WRNP_OK        SYSCALL(leave, 1)", "_WRNP_OK        SYSCALL(leave, 1)\n"
     "                XOR     R10, R10"),
    # warnings_c64.asm: the notes
    ("note_r3_digit", "warn_c64", "CMP     '3', @R8", "CMP     '4', @R8"),
    ("note_r3_hides_sid", "warn_c64", "MOVE    WRN_N_R3, R8\n                RSUB    SCR$PRINTSTR, 1\n"
     "                RBRA    _WRNT_REU_SID, 1", "MOVE    WRN_N_R3, R8\n                RSUB    SCR$PRINTSTR, 1\n"
     "                RET"),
    ("note_iec_advice_when_off", "warn_c64", "RSUB    SCR$PRINTSTR, 1\n                RET\n"
     "_WRNT_IEC       MOVE", "RSUB    SCR$PRINTSTR, 1\n_WRNT_IEC       MOVE"),
    ("note_r3_no_device", "warn_c64", "MOVE    M2M$RAMROM_DEV, R8\n                MOVE    M2M$SYS_INFO, @R8",
     "MOVE    M2M$RAMROM_DEV, R8"),
    ("note_iec_8_9_swapped", "warn_c64", "RBRA    _WRNT_IEC_8, C          ; only drive 8 is on",
     "RBRA    _WRNT_IEC_9, C"),
    ("note_jiffy_inverted", "warn_c64", "CMP     0, @R8\n                RBRA    _WRNT_RET, !Z",
     "CMP     0, @R8\n                RBRA    _WRNT_RET, Z"),
    ("note_before_state", "warn_c64", "_WRN_TEXT       MOVE    1, R7", "_WRN_TEXT       XOR     R7, R7"),
    ("note_sid_rrnet_missing", "warn_c64", "MOVE    WRN_N_RRNET, R8\n                RSUB    SCR$PRINTSTR, 1",
     "MOVE    WRN_N_RRNET, R8"),
    # OPTM_CB_SEL and OSM_SEL_PRE
    ("cancel_no_restore", "cbsel", "MOVE    R9, @R1++", "ADD     1, R1"),
    ("cancel_redraw_invisible", "cbsel", "RBRA    _OPTMC_CANCEL_2, !Z     ; yes: no redraw", "MOVE    R0, R0"),
    ("cancel_no_redraw", "cbsel", "RSUB    OPTM_SHOW, 1\n                RSUB    SCR$OSM_O_ON, 1\n_OPTMC_CANCEL_2",
     "MOVE    R0, R0\n_OPTMC_CANCEL_2"),
    ("cancel_applies", "cbsel", "RBRA    _OPTMC_CANCEL, Z", "RBRA    _OPTMC_START, Z"),
    ("pre_cancel_zero", "pre", "MOVE    OSM_SEL_CANCEL, R8", "MOVE    0, R8"),
    # the helpers
    ("setting_flags_out_of_range", "tools", "ADD     OPTM_FLAGS, R0\n                CMP     R0, R8",
     "CMP     R0, R8"),
    ("vd_any_dirty_drive0_only", "vdany", "ADD     1, R3\n                RBRA    _VDAD_1, 1",
     "MOVE    R2, R3\n                RBRA    _VDAD_1, 1"),
]
# Mutants that cannot be caught, because the firmware behaves the same with
# them in every reachable state:
#  - _OPTMC_CANCEL copies one menu item less (the last line of the menu, Close,
#    never changes) or starts at item 1 (the first line is a headline)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def apply_mutant(code, m):
    name, part = m[0], m[1]
    pairs = m[2] if isinstance(m[2], list) else [(m[2], m[3])]
    text = code[part]
    for old, new in pairs:
        if text.count(old) != 1:
            raise ValueError("mutant %s: pattern found %d times: %r" % (name, text.count(old), old[:60]))
        text = text.replace(old, new)
    out = dict(code)
    out[part] = text
    return out


def main():
    args = sys.argv[1:]
    keep, full, verbose = "--keep" in args, "--full" in args, "-v" in args
    mutants = "--no-mutants" not in args
    for tool in (ASM, EMU, MON):
        if not os.path.exists(tool):
            fail_setup("missing %s (see README.md: build the QNICE toolchain first)" % tool)
    t_start = time.time()
    work = tempfile.mkdtemp(prefix="warnings_test.")
    fails = 0
    try:
        consts, oc, gl = export_consts(work)
        pm, pq = sysdef_copies(work)
        d = Data(consts)
        model = Model(d)
        bench = Bench(work, d, dict(qsysdef=pq, msysdef=pm, osm_const=oc, globals=gl))

        errors = []
        n_layouts = static_checks(d, model, errors)
        for e in errors:
            print("FAIL: static: " + e)
        fails += len(errors)
        if not errors:
            print("PASS: static: flags 0..%d without a gap, exported by make_rom.sh, WARN_NUM = OPTM_FLAGS, "
                  "the warnings and titles of SPEC.md, %d windows: lines of at most %d characters, title in "
                  "line 2, text up to line 17, no text touches the frame or the separator" % (
                      model.nflags - 1, n_layouts, d.dx - 3))

        errors = []
        info = nonrelease_checks(bench, errors)
        for e in errors:
            print("FAIL: without RELEASE: " + e)
        fails += len(errors)
        if not errors:
            print("PASS: without RELEASE: WARN_INIT and WARN_PRE return Carry 0 and change nothing else; "
                  "the firmware assembles, %s" % info)

        gen = Gen(d, model, full)
        gen.screens()
        gen.keys(3000 if full else 400)
        gen.rule3()
        gen.rule2()
        gen.rule1()
        gen.others(400 if full else 60)
        gen.cases.append(InitCase())
        cases = list(gen.cases)
        # every table gets cases of all scenarios, so that a mutant is caught
        # in one of the first tables
        random.Random(7).shuffle(cases)
        cases.insert(0, cases.pop(next(i for i, c in enumerate(cases) if isinstance(c, InitCase))))
        exp_case = {}
        for c in cases:
            exp_case[c.id] = model.run(c) if isinstance(c, Case) else ["C %04X" % c.id, "INIT", "I 0000"]
        tabs = bench.tables(cases)
        expected = []
        for _, cs in tabs:
            e = []
            for c in cs:
                e += exp_case[c.id]
            expected.append(e + ["DONE"])
        windows = sum(1 for c in cases for l in exp_case[c.id] if l.startswith("ASK "))
        waits = sum(1 for c in cases for l in exp_case[c.id] if l.startswith("WAIT "))
        print("INFO: %d cases in %d tables, %d warning windows and %d windows of rule 3 (model: %.1f s)"
              % (len(cases), len(tabs), windows, waits, time.time() - t_start))

        code = real_code()
        t0 = time.time()
        tb = bench.assemble(code, "tb")
        res = run_all(bench, tb, tabs, expected, stop_early=False)
        groups = {}
        for c in cases:
            k = c.what.split(":")[0]
            groups[k] = groups.get(k, 0) + 1
        if res:
            fails += 1
            for k, r in res[:3]:
                print("FAIL: real code, table %d: %s" % (k, describe_diff(r, expected[k], tabs[k][1])))
        else:
            print("PASS: real code, %d cases (%s) equal to the model (%.1f s)" % (
                len(cases), ", ".join("%s %d" % kv for kv in sorted(groups.items())), time.time() - t0))
        if mutants and not res:
            t0 = time.time()
            names = [m[0] for m in MUTANTS]
            if len(set(names)) != len(names):
                print("FAIL: mutant names are not unique")
                fails += 1

            def one(m):
                t1 = time.time()
                try:
                    mc = apply_mutant(code, m)
                    out = bench.assemble(mc, "mut_" + m[0], strict=False)
                except ValueError as e:
                    return m[0], "error", str(e)
                for k in range(len(tabs)):
                    r = bench.run_table(out, tabs[k][0], expected[k], True, timeout=60)
                    if r is not None:
                        i, got = r
                        g = got[i] if i < len(got) else "<end>"
                        return m[0], "caught", "%.0f s, table %d line %d: %s" % (time.time() - t1, k, i, g[:60])
                return m[0], "survived", ""
            with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as ex:
                results = list(ex.map(one, MUTANTS))
            caught = 0
            for name, st, info in results:
                if st == "caught":
                    caught += 1
                    if verbose:
                        print("PASS: mutant %-28s caught (%s)" % (name, info))
                else:
                    fails += 1
                    print("FAIL: mutant %s %s %s" % (name, st, info))
            print("%s: %d of %d mutants caught (%.1f s)" % ("PASS" if caught == len(MUTANTS) else "FAIL",
                                                           caught, len(MUTANTS), time.time() - t0))
    finally:
        if keep:
            print("INFO: work folder %s" % work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    print("INFO: %.1f s" % (time.time() - t_start))
    print("RESULT: PASS" if fails == 0 else "RESULT: FAIL (%d)" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
