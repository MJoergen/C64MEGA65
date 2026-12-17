#!/usr/bin/env python3
"""
Headless test of the config file with the invisible settings ("flags",
OPTM_FLAGS in config.vhd, issue #213; doc/dev-warnings/SPEC.md section 4).

The flags follow the menu items: flag n is bit OPTM_SIZE + n of M2M$CFM_DATA
and byte OPTM_SIZE + n of the config file, which has OPTM_SIZE + OPTM_FLAGS
bytes. The script cuts the real code out of the sources on every run:

  * the load path of HELP_MENU_INIT (case a: the config file, case b: the
    factory defaults), from "Case (a)" up to _HLP_S3 (M2M/rom/options.asm)
  * ROSM_REM_OLD, ROSM_CHANGES, ROSM_SAVE (M2M/rom/options.asm)
  * M2M$GET_SETTING and M2M$SET_SETTING (M2M/rom/tools.asm)

and runs it in the QNICE emulator with the real FAT32 library of the Monitor
on a FAT32 image (option -a of the emulator) that holds the config file
/c64/c64mega65-<version>.cfg. The hardware is modelled as in
warnings_test.py: M2M$CFM_ADDR/M2M$CFM_DATA with 32 banks of 16 bits, the
config device of config.vhd in the 4k window (SAVE_SETTINGS, the name of the
config file, the tables of the factory defaults, of the mount lines and of
the CRT/ROM lines; behind the last menu item every table holds 1, so a read
beyond the last item changes the result), a trap behind every write through
a register. Before every start the banks hold a pattern, as garbage from
before.

An independent model of section 4 of the specification computes the banks
after every start, the result of ROSM_CHANGES and the bytes of the config
file after every save; the script reads the config file back from the image.
Scenarios: a new file made by M2M/tools/make_config.sh auto (first byte
0xFF: factory defaults, all flags 0, saved later), a change of a flag alone
leads to a save, the saved bytes, the flags after a restart, a change of a
mount line alone does not lead to a save, files of the old size OPTM_SIZE
and of OPTM_SIZE + OPTM_FLAGS + 1 (corrupt: factory defaults, nothing is
saved), no config file, a file with set flags, SAVE_SETTINGS off, a flag
byte with the value 2 (fatal, as every other byte). Then mutants of the
extracted code; each must be caught.

Usage:  python3 config_file_test.py [--keep] [--no-mutants]
Needs:  the QNICE assembler, emulator and monitor.out, see README.md.

done by sy2002 in 2026 and licensed under GPL v3
"""

import concurrent.futures
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import warnings_test as W           # noqa: E402  (hardware model, extraction, instrumentation)
import next_disk_test as ND         # noqa: E402  (FAT32 image with long file names)

REPO = W.REPO
STRINGS = os.path.join(W.ROM, "strings.asm")
MAKE_CONFIG_DIR = os.path.join(REPO, "M2M", "tools")
PATTERN = 0xA5C3                    # the banks before a start


# ---------------------------------------------------------------------------
# The image: next_disk_test.Image with one file of a given content
# ---------------------------------------------------------------------------
class Image(ND.Image):
    def layout(self, node, is_root, parent_clus):
        for ch in node["children"]:
            if ch["dir"]:
                size = self.dir_size(ch, False)
                ch["chain"] = self.alloc(-(-size // ND.CLUS_BYTES))
            else:
                ch["size"] = len(ch["data"])
                ch["chain"] = self.alloc(max(1, -(-len(ch["data"]) // ND.CLUS_BYTES)))
                self.put_chain(ch["chain"], ch["data"])
            ch["cluster"] = ch["chain"][0]
        own = None if is_root else node["cluster"]
        self.put_chain(node["chain"], self.dir_bytes(node, own, None if is_root else parent_clus))
        for ch in node["children"]:
            if ch["dir"]:
                self.layout(ch, False, own)


def make_image(path, cfg_name, data):
    """Builds the image; returns (offset, length) of the config file in it."""
    folder, name = cfg_name.strip("/").split("/")
    d = ND.D(folder.upper(), [])
    if data is not None:
        f = ND.F(name)
        f["data"] = bytes(data)
        d["children"].append(f)
    img = Image()
    img.build(path, [d])
    if data is None:
        return None
    return img.clus_lba(d["children"][0]["cluster"]) * ND.SECTOR, len(data)


def read_file(path, where):
    off, n = where
    with open(path, "rb") as f:
        f.seek(off)
        return list(f.read(n))


# ---------------------------------------------------------------------------
# The testbed
# ---------------------------------------------------------------------------
TESTBED = r"""
#include "{qsysdef}"
#include "{mondef}"
#include "{msysdef}"
#include "{globals}"

TB_WIN          .EQU    {win}
TB_CFMB         .EQU    {cfmb}
TB_N            .EQU    {n}

                .ORG    0x8000

START           MOVE    S_BEGIN, R8
                SYSCALL(puts, 1)
                MOVE    OPTM_ICOUNT, R0
                MOVE    TB_N, @R0
                MOVE    ROSM_FORCE, R0
                MOVE    0, @R0
{steps}
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; a start: the banks hold a pattern, then the load path of HELP_MENU_INIT
TB_START        SYSCALL(enter, 1)
                MOVE    TB_CFMB, R0
                MOVE    32, R1
_TST_1          MOVE    {pattern}, @R0++
                SUB     1, R1
                RBRA    _TST_1, !Z
                MOVE    M2M$CFM_ADDR, R0
                MOVE    0, @R0
                MOVE    M2M$CFM_DATA, R0
                MOVE    {pattern}, @R0
                RSUB    TB_LOAD, 1
                SYSCALL(leave, 1)
                RET

TB_LOAD         SYSCALL(enter, 1)
                MOVE    OPTM_ICOUNT, R7         ; as in HELP_MENU_INIT
                MOVE    @R7, R7
{load}
_HLP_S3         SYSCALL(leave, 1)
                RET

; print the banks and whether the config file is valid
TB_DUMP         SYSCALL(enter, 1)
                MOVE    S_B, R8
                SYSCALL(puts, 1)
                MOVE    TB_CFMB, R0
                MOVE    32, R1
_TDU_1          MOVE    @R0++, R8
                RSUB    PRHEX, 1
                SUB     1, R1
                RBRA    _TDU_1, !Z
                MOVE    CONFIG_FILE, R8
                MOVE    @R8, R8
                CMP     0, R8
                RBRA    _TDU_2, Z
                MOVE    1, R8
_TDU_2          RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                SYSCALL(leave, 1)
                RET

TB_CHG          RSUB    ROSM_CHANGES, 1
                MOVE    R8, @--SP
                MOVE    S_CH0, R8
                RBRA    _TCH_1, !C
                MOVE    S_CH1, R8
_TCH_1          SYSCALL(puts, 1)
                MOVE    @SP++, R8
                RET

PRHEX           MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET

; ----------------------------------------------------------------------------
; The trap behind every write through a register
; ----------------------------------------------------------------------------
{trap_entries}

_TBW_COMMON     MOVE    R1, @--SP
                MOVE    R2, @--SP
                CMP     M2M$CFM_ADDR, R0
                RBRA    _TBW_R2, !Z
                MOVE    @R0, R1
                AND     31, R1
                ADD     TB_CFMB, R1
                MOVE    M2M$CFM_DATA, R2
                MOVE    @R1, @R2
                RBRA    _TBW_RET, 1
_TBW_R2         CMP     M2M$CFM_DATA, R0
                RBRA    _TBW_R3, !Z
                MOVE    M2M$CFM_ADDR, R1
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
_TBW_RET        MOVE    @SP++, R2
                MOVE    @SP++, R1
                MOVE    @SP++, R0
                MOVE    @SP++, SR
                ABRA    @SP++, 1

; the config device: shows the selected window of config.vhd
TB_MAPWIN       INCRB
                MOVE    TB_WIN, R0
                MOVE    {map_n}, R1
_TMW_1          MOVE    0xEEEE, @R0++
                SUB     1, R1
                RBRA    _TMW_1, !Z
                MOVE    M2M$RAMROM_DEV, R0
                CMP     M2M$CONFIG, @R0
                RBRA    _TMW_RET, !Z
                MOVE    M2M$RAMROM_4KWIN, R0
                MOVE    @R0, R0
                MOVE    TB_MAPS, R1
_TMW_2          CMP     0, @R1
                RBRA    _TMW_RET, Z
                CMP     @R1++, R0
                RBRA    _TMW_3, Z
                ADD     2, R1
                RBRA    _TMW_2, 1
_TMW_3          MOVE    @R1++, R2               ; R2: content
                MOVE    @R1, R3                 ; R3: length
                MOVE    TB_WIN, R4
_TMW_4          MOVE    @R2++, @R4++
                SUB     1, R3
                RBRA    _TMW_4, !Z
_TMW_RET        DECRB
                RET

TB_MAPS         .DW     M2M$CFG_GENERAL, TB_C_GEN, 16
                .DW     M2M$CFG_CFG_FILE, TB_C_FILE, {file_n}
                .DW     M2M$CFG_OPTM_STDSEL, TB_C_STDSEL, {map_n}
                .DW     M2M$CFG_OPTM_MOUNT, TB_C_MOUNT, {map_n}
                .DW     M2M$CFG_OPTM_CRTROM, TB_C_CRTROM, {map_n}
                .DW     0
TB_C_GEN        .DW     0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, {save_settings}
TB_C_FILE
{file}
TB_C_STDSEL
{stdsel}
TB_C_MOUNT
{mount}
TB_C_CRTROM
{crtrom}

; ----------------------------------------------------------------------------
; Stubs
; ----------------------------------------------------------------------------
WAIT_FOR_SD     RET
VD_ACTIVE       AND     0xFFFB, SR              ; no virtual drives
                RET
VD_DRV_READ     XOR     R8, R8
                RET
FATAL           MOVE    R8, R0
                MOVE    S_FATAL, R8
                SYSCALL(puts, 1)
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

S_BEGIN         .ASCII_W "\n== BEGIN ==\n"
S_DONE          .ASCII_W "\n@DONE\n"
S_B             .ASCII_W "\n@B"
S_CH0           .ASCII_W "\n@C 0\n"
S_CH1           .ASCII_W "\n@C 1\n"
S_FATAL         .ASCII_W "\n@FATAL\n"
S_BLANK         .ASCII_W " "
#include "{strings}"

; ----------------------------------------------------------------------------
; The real code
; ----------------------------------------------------------------------------
{code}

OPTM_ICOUNT     .BLOCK  1
ROSM_FORCE      .BLOCK  1
CONFIG_DEVH     .BLOCK  FAT32$DEV_STRUCT_SIZE
CONFIG_FILE     .BLOCK  FAT32$FDH_STRUCT_SIZE
OLD_SETTINGS    .BLOCK  M2M$CFM_BANKS
"""


def real_code():
    return {
        "load": W.cut(W.OPTIONS, r"^\s+MOVE\s+LOG_STR_CONFIG, R8", end=r"^_HLP_S3\s"),
        "rosm": W.cut(W.OPTIONS, r"^ROSM_REM_OLD\s+INCRB", end=r"^; For preventing data corruption"),
        "changes": W.cut(W.OPTIONS, r"^ROSM_CHANGES\s+SYSCALL\(enter, 1\)", end=r"^; Save the current state"),
        "save": W.cut(W.OPTIONS, r"^ROSM_SAVE\s+SYSCALL\(enter, 1\)", end=r"^; -{10}"),
        "tools": W.cut(W.TOOLS, r"^M2M\$GET_SETTING\s+INCRB", end=r"^; M2M\$FORCE_MENU"),
    }


MUTANTS = [
    ("load_size_without_flags", "load", "MOVE    R7, R2                  ; filesize = menu size plus..\n"
     "                ADD     OPTM_FLAGS, R2          ; ..invisible settings?", "MOVE    R7, R2"),
    ("load_flags_not_read", "load", "MOVE    @R3, R3                 ; menu items plus invisible..\n"
     "                ADD     OPTM_FLAGS, R3          ; ..settings", "MOVE    @R3, R3"),
    ("load_one_flag_less", "load", "MOVE    @R3, R3                 ; menu items plus invisible..\n"
     "                ADD     OPTM_FLAGS, R3          ; ..settings",
     "MOVE    @R3, R3\n                ADD     OPTM_FLAGS, R3\n                SUB     1, R3"),
    ("load_defaults_not_cleared", "load", "CMP     M2M$CFM_BANKS, R2\n                RBRA    _HLP_S0, !Z",
     "CMP     21, R2\n                RBRA    _HLP_S0, !Z"),
    ("changes_without_flags", "changes", "MOVE    @R5, R5                 ; menu items plus invisible..\n"
     "                ADD     OPTM_FLAGS, R5          ; ..settings", "MOVE    @R5, R5"),
    ("changes_reads_tables", "changes", "RBRA    _ROSMC_COMPARE, !N      ; no: invisible setting",
     "MOVE    R0, R0"),
    ("save_without_flags", "save", "MOVE    @R5, R5                 ; menu items plus invisible..\n"
     "                ADD     OPTM_FLAGS, R5          ; ..settings", "MOVE    @R5, R5"),
    ("save_reads_tables", "save", "RBRA    _ROSMS_4C, !N           ; no: invisible setting", "MOVE    R0, R0"),
    ("save_mount_lines", "save", "RBRA    _ROSMS_4B, !Z           ; it is not: do not ignore",
     "RBRA    _ROSMS_4B, 1"),
    ("rem_old_21_banks", "rosm", "CMP     M2M$CFM_BANKS, R0\n                RBRA    _ROSMRO_LOOP, !Z",
     "CMP     21, R0\n                RBRA    _ROSMRO_LOOP, !Z"),
    ("setting_index_limit", "tools", "ADD     OPTM_FLAGS, R0\n                CMP     R0, R8",
     "ADD     6, R0\n                CMP     R0, R8"),
]


# ---------------------------------------------------------------------------
# The model (SPEC.md section 4)
# ---------------------------------------------------------------------------
class Model:
    def __init__(self, n, nflags, stdsel, mount, crtrom):
        self.n, self.nf = n, nflags
        self.stdsel, self.mount, self.crtrom = stdsel, mount, crtrom
        self.bits = [0] * 512
        self.old = [0] * 512
        self.valid = False
        self.out = []
        self.dead = False

    def start(self, save_settings, file):
        """A start: the config file if it has the right size and does not
        start with 0xFF, else the factory defaults and all flags 0; a file of
        another size counts as corrupt and is never saved."""
        self.bits = [(PATTERN >> (i % 16)) & 1 for i in range(512)]
        size = self.n + self.nf
        self.valid = bool(save_settings and file is not None and len(file) == size)
        if self.valid and file[0] != 0xFF:
            for i in range(size):
                if file[i] not in (0, 1):
                    self.out.append("@FATAL")
                    self.dead = True
                    return
                self.bits[i] = file[i]
        else:
            self.bits = [0] * 512
            for i in range(self.n):
                self.bits[i] = self.stdsel[i]
        self.dump()

    def dump(self):
        banks = [sum(self.bits[b * 16 + i] << i for i in range(16)) for b in range(32)]
        self.out.append("@B " + " ".join("%04X" % v for v in banks) + " %04X" % (1 if self.valid else 0))

    def saved_bit(self, i):
        """The mount lines and the CRT/ROM lines are not saved (0 in the
        file); the flags are."""
        return i >= self.n or not (self.mount[i] or self.crtrom[i])

    def changes(self):
        return any(self.bits[i] != self.old[i] for i in range(self.n + self.nf) if self.saved_bit(i))

    def step(self, op, file):
        if self.dead:
            return file
        if op[0] == "start":
            self.start(op[1], file)
        elif op[0] == "rem":
            if self.valid:
                self.old = list(self.bits)
        elif op[0] == "set":
            self.bits[op[1]] = op[2]
        elif op[0] == "chg":
            self.out.append("@C %d" % (1 if self.changes() else 0))
        elif op[0] == "save":
            if self.valid and self.changes():
                file = [self.bits[i] if self.saved_bit(i) else 0 for i in range(self.n + self.nf)]
        return file


def asm_steps(ops):
    out = []
    for op in ops:
        if op[0] == "start":
            out += ["                RSUB    TB_START, 1", "                RSUB    TB_DUMP, 1"]
        elif op[0] == "rem":
            out.append("                RSUB    ROSM_REM_OLD, 1")
        elif op[0] == "set":
            out += ["                MOVE    %d, R8" % op[1], "                MOVE    %d, R9" % op[2],
                    "                RSUB    M2M$SET_SETTING, 1"]
        elif op[0] == "chg":
            out.append("                RSUB    TB_CHG, 1")
        elif op[0] == "save":
            out.append("                RSUB    ROSM_SAVE, 1")
    return "\n".join(out)


def main():
    args = sys.argv[1:]
    keep, mutants = "--keep" in args, "--no-mutants" not in args
    for tool in (W.ASM, W.EMU, W.MON):
        if not os.path.exists(tool):
            W.fail_setup("missing %s (see README.md: build the QNICE toolchain first)" % tool)
    work = tempfile.mkdtemp(prefix="config_file_test.")
    fails = 0
    try:
        consts, oc, gl = W.export_consts(work)
        pm, pq = W.sysdef_copies(work)
        cfg = re.sub(r"--[^\n]*", "", W.read(W.CONFIG))
        n, nf = W.vhdl_natural(cfg, "OPTM_SIZE"), W.vhdl_natural(cfg, "OPTM_FLAGS")
        _, vals, errs = W.config_groups(cfg)
        if errs or len(vals) != n:
            W.fail_setup("cannot read OPTM_GROUPS of config.vhd")
        # the tables of config.vhd as SEL_OPTM_STDSEL, SEL_OPTM_MOUNT_DRV and
        # SEL_OPTM_CRTROM deliver them: bits 8, 11 and 16 of the group word
        stdsel = [(v >> 8) & 1 for v in vals]
        mount = [(v >> 11) & 1 for v in vals]
        crtrom = [(v >> 16) & 1 for v in vals]
        version = re.search(r'constant\s+CORE_VERSION\s*:\s*string\s*:=\s*"([^"]+)"', cfg).group(1)
        m = re.search(r'constant\s+CFG_FILE\s*:\s*string\s*:=\s*"([^"]*)"\s*&\s*CORE_VERSION\s*&\s*"([^"]*)"', cfg)
        cfg_name = m.group(1) + version + m.group(2)
        bench = W.Bench(work, None, None)

        # a new config file made by make_config.sh auto
        newfile = os.path.join(work, "new.cfg")
        r = subprocess.run(["bash", "make_config.sh", newfile, "auto"], cwd=MAKE_CONFIG_DIR,
                           capture_output=True, text=True)
        made = list(open(newfile, "rb").read()) if os.path.exists(newfile) else []
        if r.returncode != 0 or made != [0xFF] * (n + nf):
            print("FAIL: make_config.sh auto made %d bytes (%s), expected %d bytes 0xFF"
                  % (len(made), sorted(set(made)), n + nf))
            fails += 1
            made = [0xFF] * (n + nf)
        else:
            print("PASS: make_config.sh auto makes %d bytes 0xFF (OPTM_SIZE %d + OPTM_FLAGS %d)" % (n + nf, n, nf))

        rnd = random.Random(4)
        F = lambda k: n + k     # noqa: E731
        mline = next(i for i in range(n) if mount[i])
        reu = consts["C64_OSM_SIM_REU"]
        loaded = [rnd.randint(0, 1) for _ in range(n)] + [1, 0, 1, 0, 1, 0, 1][:nf]
        loaded[0] = 0
        scenarios = [
            ("new file, then flags", True, made, [
                ("start", True), ("rem",), ("chg",), ("save",), ("set", F(3), 1), ("chg",), ("save",),
                ("start", True), ("rem",), ("set", F(0), 1), ("set", F(nf - 1), 1), ("chg",), ("save",),
                ("start", True), ("rem",), ("set", F(3), 0), ("chg",), ("save",), ("start", True),
                ("rem",), ("set", reu, 1), ("chg",), ("save",), ("start", True),
                ("rem",), ("set", mline, 1), ("chg",), ("save",), ("start", True),
                ("rem",), ("set", mline, 1), ("set", F(5), 1), ("chg",), ("save",), ("start", True),
                ("rem",), ("set", F(nf - 1), 0), ("set", F(nf - 1), 1), ("chg",), ("save",), ("start", True)]),
            ("a file with flags", True, loaded, [
                ("start", True), ("rem",), ("chg",), ("set", F(1), 1), ("chg",), ("save",), ("start", True)]),
            ("old size OPTM_SIZE", True, [0] * n, [
                ("start", True), ("rem",), ("set", F(2), 1), ("chg",), ("save",), ("start", True)]),
            ("one byte too long", True, [0] * (n + nf + 1), [
                ("start", True), ("rem",), ("set", F(2), 1), ("save",), ("start", True)]),
            ("no config file", True, None, [("start", True), ("rem",), ("set", F(2), 1), ("save",)]),
            ("SAVE_SETTINGS off", False, loaded, [("start", False), ("rem",), ("set", F(4), 1), ("save",),
                                                  ("start", False)]),
            ("a flag byte 2", True, loaded[:n + 4] + [2] + loaded[n + 5:], [("start", True)]),
        ]

        def run(code, name, sc):
            """Returns (trace, bytes of the config file afterwards) or (None, error)."""
            title, save_settings, data, ops = sc
            text, traps = W.instrument_all(code)
            src = TESTBED.format(
                qsysdef=pq, mondef=W.MONDEF, msysdef=pm, globals=gl, win="0x%04X" % W.WIN,
                cfmb="0x%04X" % W.CFMB, n=n, pattern="0x%04X" % PATTERN, steps=asm_steps(ops),
                load=text["load"], trap_entries=W.trap_entries(traps), map_n=n + 16,
                file_n=len(cfg_name) + 1, save_settings=1 if save_settings else 0,
                file=W.dw_lines([ord(c) for c in cfg_name] + [0]),
                stdsel=W.dw_lines(stdsel + [1] * 16), mount=W.dw_lines(mount + [1] * 16),
                crtrom=W.dw_lines(crtrom + [1] * 16), strings=STRINGS,
                code="\n".join(text[k] for k in ("rosm", "changes", "save", "tools")))
            folder = os.path.join(work, name)
            os.makedirs(folder, exist_ok=True)
            open(os.path.join(folder, "tb.asm"), "w").write(src)
            r = subprocess.run([W.ASM, "tb.asm"], cwd=folder, capture_output=True, text=True, env=bench.env)
            out = os.path.join(folder, "tb.out")
            if not os.path.exists(out) or "assemble:" in r.stdout:
                return None, "assembly failed: " + r.stdout[-800:]
            img = os.path.join(folder, "sd.img")
            where = make_image(img, cfg_name, data)
            try:
                r = subprocess.run([W.EMU, "-a", img, "-b", "0x8000", W.MON, out], stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=300, errors="replace")
            except subprocess.TimeoutExpired:
                return None, "emulator timeout"
            lines = [l.strip() for l in r.stdout.replace("\r", "").split("\n")]
            trace = [l for l in lines if l.startswith("@")]
            return trace, (read_file(img, where) if where else None)

        def expect(sc):
            title, save_settings, data, ops = sc
            model = Model(n, nf, stdsel, mount, crtrom)
            file = list(data) if data is not None else None
            for op in ops:
                file = model.step(op, file)
            return model.out + ["@DONE"], file

        code = real_code()
        with concurrent.futures.ThreadPoolExecutor(max_workers=W.JOBS) as ex:
            results = list(ex.map(lambda k: run(code, "s%d" % k, scenarios[k]), range(len(scenarios))))
        for sc, (trace, file) in zip(scenarios, results):
            exp_trace, exp_file = expect(sc)
            if trace is None:
                print("FAIL: %s: %s" % (sc[0], file))
                fails += 1
                continue
            diff = next((i for i in range(max(len(trace), len(exp_trace)))
                         if i >= len(trace) or i >= len(exp_trace) or trace[i] != exp_trace[i]), None)
            if diff is not None:
                print("FAIL: %s: trace line %d: expected %r, got %r" % (
                    sc[0], diff, exp_trace[diff][:150] if diff < len(exp_trace) else "<end>",
                    trace[diff][:150] if diff < len(trace) else "<end>"))
                fails += 1
            elif file != exp_file:
                bad = [i for i in range(len(exp_file or [])) if file is None or file[i] != exp_file[i]]
                print("FAIL: %s: the config file differs at the bytes %s" % (sc[0], bad[:10]))
                fails += 1
            else:
                print("PASS: %s: %d starts, %d results of ROSM_CHANGES, the config file %s" % (
                    sc[0], sum(1 for op in sc[3] if op[0] == "start"), sum(1 for op in sc[3] if op[0] == "chg"),
                    "as expected (%d bytes)" % len(file) if file is not None else "does not exist"))

        if mutants and not fails:
            def one(mut):
                try:
                    mc = W.apply_mutant(code, mut)
                except ValueError as e:
                    return mut[0], str(e)
                for k, sc in enumerate(scenarios):
                    got = run(mc, "m_%s_%d" % (mut[0], k), sc)
                    if got != expect(sc):
                        return mut[0], None if got[0] is not None or "assembly" not in str(got[1]) \
                            else got[1]
                return mut[0], "not caught"
            with concurrent.futures.ThreadPoolExecutor(max_workers=W.JOBS) as ex:
                res = list(ex.map(one, MUTANTS))
            for name, err in res:
                if err:
                    print("FAIL: mutant %s: %s" % (name, err[:300]))
                    fails += 1
            caught = sum(1 for _, err in res if not err)
            print("%s: %d of %d mutants caught" % ("PASS" if caught == len(MUTANTS) else "FAIL",
                                                  caught, len(MUTANTS)))
    finally:
        if keep:
            print("INFO: work folder %s" % work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    print("RESULT: PASS" if fails == 0 else "RESULT: FAIL (%d)" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
