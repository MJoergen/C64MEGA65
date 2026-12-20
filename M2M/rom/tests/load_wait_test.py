#!/usr/bin/env python3
"""
Emulator test: loading a CRT/ROM (a .prg or a .crt of the C64 core) waits
until the virtual drives have saved their data (C64MEGA65 issue #275,
HANDLE_MOUNTING in M2M/rom/shell.asm, WARN$WAIT in M2M/rom/warnings.asm).

The C64 core resets the C64 when it loads a CRT/ROM. A drive that still holds
unsaved data would lose it, or the core would drop the reset. So the Shell
calls HANDLE_IO once (a write that a drive has handed in becomes unsaved data)
and asks VD_ANY_DIRTY. With unsaved data the release firmware opens the window
"Please wait" (WARN$WAIT with the text WRN_WAIT_LOAD) until everything is
saved, then it draws the empty window of the progress bar and loads. Space,
Run/Stop and Enter leave the window like Run/Stop in the file browser. The
firmware without RELEASE waits without a window. If HANDLE_IO noticed a new SD
card, the Shell mounts it and opens the file browser again. A preselected file
(HM_PRESELECT, the restore of the remembered files) skips the file browser
once and waits in the same way; after a new SD card the browser opens and
nothing is loaded by that name. Mounting a disk image does exactly what it did
before.

The script cuts the real code out of the sources on every run: HANDLE_MOUNTING
and LOAD_IMAGE (shell.asm), all of warnings.asm and keyboard.asm, VD_ANY_DIRTY
(vdrives.asm) and the wait of WARN_PRE (CORE/m2m-rom/warnings_c64.asm). The
keyboard register, the cycle counter, M2M$CSR, the device selection and the 4k
window are moved into RAM by copies of the sysdef files. Stubs print a line
for every call into the rest of the Shell, the core and the SD card: every
call of HANDLE_IO (which also plays the keys of the case and can report a new
SD card), the file browser, the screen functions, the writes to the CRT/ROM
device. The stub of SCR$PRINTSTR prints the text and what the window shows in
the attribute RAM (the title color of WARN$OPEN). The hooks of the remembered
files (RMB$ROOT, RMB$NOTE, RMB$TELL_DUE, RMB$FORGET) print nothing and return
at once: mount_reject_test.py tests them. A drive holds unsaved data from one
call of HANDLE_IO up to another one.

Three testbeds run: the release firmware, the firmware without RELEASE (no
warnings.asm), and HANDLE_MOUNTING and LOAD_IMAGE of the base commit BASE
(git show). An independent model computes the trace of the first two. The
cases without unsaved data before a CRT/ROM (F2) and all cases of disk images
(F8) are also compared with the base firmware: the same trace, apart from the
one new call of HANDLE_IO before a CRT/ROM. The expected texts of the windows
come from the specification of the fix (WRN_WAIT_LOAD) and from the base
commit (WRN_WAIT). After every case the testbed scans the keyboard once more
and reads a key, as the menu does next: a key that was pressed in the window
must not reach it.

The testbeds stub PREP_LOAD_IMAGE and HANDLE_CRTROM_M, and for a .crt the
reset comes while HANDLE_CRTROM_M polls the parser. So a static check runs on
the preprocessed release firmware with the call graph of bankdepth_test.py:
nothing that HANDLE_MOUNTING can reach from the end of the wait up to and
including LOAD_IMAGE calls HANDLE_IO. The two exits of that stretch, back to
the menu and back to the file browser, load nothing and are not followed.

Then the MUTANTS (on the code of the testbeds) and the STATIC_MUTANTS (on the
preprocessed firmware) must each make a comparison or the check fail.

Usage:  python3 load_wait_test.py [--keep] [--no-mutants] [-v]
        --keep        keep the work folder with the testbeds and the traces
        --no-mutants  skip the mutants
        -v            print the traces of the real code
Needs:  the QNICE assembler, emulator and monitor.out (see README.md), git
        with the history up to BASE.

done by sy2002 in 2026 and licensed under GPL v3
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
QNICE = os.path.join(REPO, "M2M", "QNICE")
ASM = os.path.join(QNICE, "assembler", "asm")
EMU = os.path.join(QNICE, "emulator", "qnice")
MON = os.path.join(QNICE, "monitor", "monitor.out")
QSYSDEF = os.path.join(QNICE, "dist_kit", "sysdef.asm")
MONDEF = os.path.join(QNICE, "dist_kit", "monitor.def")

ROM = os.path.join(REPO, "M2M", "rom")
SHELL = "M2M/rom/shell.asm"
WARN = "M2M/rom/warnings.asm"
KEYBOARD = "M2M/rom/keyboard.asm"
VDRIVES = "M2M/rom/vdrives.asm"
WARN_C64 = "CORE/m2m-rom/warnings_c64.asm"
MENU = os.path.join(ROM, "menu.asm")
MSYSDEF = os.path.join(ROM, "sysdef.asm")

BASE = "70db9bcd"        # develop before the fix of issue #275

# The text of the new window, as the specification of the fix gives it (the
# title is in line 2 of the window, so the text starts with a line feed)
WRN_WAIT_LOAD_SPEC = ("\n Please wait\n\n"
                      " Loading this file resets the C64, but a\n"
                      " drive is still saving its disk image to\n"
                      " the SD card. A reset is only possible\n"
                      " when everything is saved.\n\n"
                      " This takes a few seconds. The file is\n"
                      " loaded as soon as it is done.\n\n"
                      " Space, Run/Stop or Enter: Go back without\n"
                      " loading the file.")


def fail_setup(msg):
    print("FAIL: " + msg)
    print("RESULT: FAIL (setup)")
    sys.exit(1)


def source(rel, rev=None):
    """A file of the repository: of today, or of the commit rev."""
    if rev is None:
        return open(os.path.join(REPO, rel), encoding="latin-1").read()
    r = subprocess.run(["git", "show", "%s:%s" % (rev, rel)], cwd=REPO, capture_output=True)
    if r.returncode != 0:
        fail_setup("git show %s:%s failed (a clone with history is needed): %s"
                   % (rev, rel, r.stderr.decode(errors="replace").strip()))
    return r.stdout.decode("latin-1")


def equ(path, name):
    for line in open(path, encoding="latin-1"):
        m = re.match(r"^%s\s+\.EQU\s+(0x[0-9A-Fa-f]+|\d+)" % re.escape(name), line)
        if m:
            return int(m.group(1), 0)
    fail_setup("no %s in %s" % (name, path))


def cut(text, start, end=None, through=None, what=""):
    """Lines from the one matching start up to (excluding) the one matching
    end, or up to (including) the first one matching through."""
    lines = text.split("\n")
    s = next((i for i, l in enumerate(lines) if re.match(start, l)), None)
    if s is None:
        fail_setup("cannot find %r in %s" % (start, what))
    for i in range(s + 1, len(lines)):
        if end and re.match(end, lines[i]):
            return "\n".join(lines[s:i]) + "\n"
        if through and re.match(through, lines[i]):
            return "\n".join(lines[s:i + 1]) + "\n"
    fail_setup("cannot find the end of %r in %s" % (start, what))


def asm_string(text, label):
    """The value of a string that starts at label (.ASCII_P lines up to the
    first .ASCII_W)."""
    lines = text.split("\n")
    s = next((i for i, l in enumerate(lines) if re.match(r"^%s\s" % re.escape(label), l)), None)
    if s is None:
        fail_setup("string %s not found" % label)
    out = ""
    for l in lines[s:]:
        m = re.search(r"\.ASCII_([PW])\s+\"((?:[^\"\\]|\\.)*)\"", l)
        if not m:
            fail_setup("string %s: unexpected line %r" % (label, l))
        out += m.group(2).replace("\\n", "\n")
        if m.group(1) == "W":
            return out
    fail_setup("string %s has no end" % label)


KEY_SELECT = equ(MENU, "OPTM_KEY_SELECT")
KEY = {k: equ(MSYSDEF, "M2M$KEY_" + k) for k in ("RETURN", "SPACE", "RUNSTOP", "LEFT", "UP", "DOWN", "F13")}
LEAVE = (KEY["SPACE"], KEY["RUNSTOP"], KEY["RETURN"])
CTX = [equ(MSYSDEF, "CTX_MOUNT_DISKIMG"), equ(MSYSDEF, "CTX_LOAD_ROM")]
CSR_STATUS = equ(MSYSDEF, "CRTROM_CSR_STATUS")
CSR_LDNG = equ(MSYSDEF, "CRTROM_CSR_ST_LDNG")
COL_TTLE = equ(MSYSDEF, "M2M$SA_COL_TTLE")
VRAM_ATTR = equ(MSYSDEF, "M2M$VRAM_ATTR")
FDH_SIZE = equ(QSYSDEF, "FAT32$FDH_STRUCT_SIZE")
DEV_SIZE = equ(QSYSDEF, "FAT32$DEV_STRUCT_SIZE")

# The hardware in RAM: registers and the 4k window
REGS = 0xF200
HW = {"M2M$KEYBOARD": REGS + 0, "M2M$RAMROM_DEV": REGS + 1, "M2M$RAMROM_4KWIN": REGS + 2,
      "M2M$CSR": REGS + 3, "M2M$RAMROM_DATA": 0xE000}
CYC = REGS + 8                           # IO$CYC_MID
DX, DY = 45, 33                          # the screen: the window covers it
SCR_N = DX * DY
PATTERN = 0x0077                         # FRAME_FULLSCR fills the window with it
WARN_Y_TITLE = 2

# The testbed: two virtual drives, two CRT/ROMs (0 = .prg, 1 = .crt), menu
# line slots of SLOT_DX words; CRT/ROM id i uses slot 2 + 3 + i
VDRIVES_BUFS = [0x0101, 0x0102]
CRTROM_MAN_DEV = [0x0104, 0x0103]
VDRIVES_NUM, OPTM_SCOUNT, SLOT_DX = 2, 3, 20
NSLOTS = VDRIVES_NUM + OPTM_SCOUNT + len(CRTROM_MAN_DEV)
CTX_DATA = 0x00D7
STEP = 3                                 # IO$CYC_MID per call of HANDLE_IO
GUARD = 200                              # reads of the dirty flags without HANDLE_IO: a hang
FILES = {"TEST.PRG": 4, "GOOD.CRT": 6, "DISK1.D64": 5, "DISK2.D64": 3}
TYPE_D64 = 1                             # image type that PREP_LOAD_IMAGE returns for a disk
RUNSTOP = None
NEVER = 0x7FFF                           # a call of HANDLE_IO that never comes

# A case: kind HM = HANDLE_MOUNTING, F9 = the wait of WARN_PRE. Options:
#   mode, id     0 = virtual drive, 1 = CRT/ROM; drive or CRT/ROM id
#   direct       OPTM_DIRECT (invisible session of a keyboard shortcut)
#   script       what the file browser returns one call after the other
#   ldf, mnt     load flags of the CRT/ROMs, mount status of the drives
#   held, newk   KEYB_PRESSED, KEYB_NEWKEYS as the file browser leaves them
#   sdc          the call of HANDLE_IO that reports a new SD card (0: none)
#   dirty        per drive (from, until): unsaved data from that call of
#                HANDLE_IO up to the call before until (0 = already now)
#   keys         (call of HANDLE_IO, keys held from then on)
#   pre          the file in HM_PRESELECT (the restore of the remembered
#                files, "Next disk"), None: the file browser picks it
#   base         also compared with the base firmware
#   note         what the case shows
HM, F9 = 1, 2


def case(kind=HM, mode=1, id=0, direct=0, script=("TEST.PRG",), ldf=(0, 0), mnt=(0, 0), held=0, newk=0,
         sdc=0, dirty=((0, 0), (0, 0)), keys=(), pre=None, base=False, note=""):
    return dict(kind=kind, mode=mode, id=id, direct=direct, script=list(script), ldf=list(ldf), mnt=list(mnt),
                held=held, newk=newk, sdc=sdc, dirty=[tuple(d) for d in dirty], keys=list(keys), pre=pre,
                base=base, note=note)


R, SP, RS, LT = KEY["RETURN"], KEY["SPACE"], KEY["RUNSTOP"], KEY["LEFT"]
D0 = lambda f, u: ((f, u), (0, 0))       # noqa: E731  unsaved data in drive 0
D1 = lambda f, u: ((0, 0), (f, u))       # noqa: E731  unsaved data in drive 1

CASES_RELEASE = [
    # F2: nothing to save: no window, the same as before plus one call of HANDLE_IO
    case(note="F2 .prg, nothing to save", base=True, held=R),
    case(id=1, script=["GOOD.CRT"], ldf=(0, 1), direct=1, base=True, note="F2 .crt over a .crt, direct mode"),
    case(id=1, script=[RUNSTOP], base=True, note="Run/Stop in the file browser"),
    # F1: a write that a drive hands in at the first call of HANDLE_IO counts
    case(dirty=D0(1, 2), note="F1 drive 8 gets unsaved data at the first HANDLE_IO"),
    # F3: the window, closes by itself, then the load
    case(id=1, script=["GOOD.CRT"], dirty=D1(0, 6), note="F3 .crt waits for drive 9"),
    case(dirty=((0, 3), (2, 7)), note="F3 both drives, one after the other"),
    case(direct=1, dirty=D0(0, 4), ldf=(1, 0), note="F3 direct mode"),
    # F3/F4: keys that do not leave the window
    case(held=R, keys=[(1, R), (4, 0)], dirty=D0(0, 8), note="F4 Return held from the file browser"),
    case(newk=SP, dirty=D0(0, 5), note="F4 Space pressed in the file browser, not read"),
    case(keys=[(3, LT), (4, 0), (5, KEY["F13"]), (6, 0)], dirty=D0(0, 8), note="F4 other keys"),
    case(keys=[(5, SP)], dirty=D0(0, 5), note="F4 Space in the call that saves the data"),
    case(keys=[(3, SP | RS)], dirty=D0(0, NEVER), note="F4 Space and Run/Stop at once: Run/Stop is void"),
    # F4: leave with Space, Run/Stop, Return
    case(keys=[(3, SP)], dirty=D0(0, NEVER), note="F4 Space, nothing loaded"),
    case(id=1, script=["GOOD.CRT"], ldf=(0, 1), keys=[(2, RS)], dirty=D1(0, NEVER),
         note="F4 Run/Stop, .crt loaded before"),
    case(ldf=(1, 0), direct=1, keys=[(2, R)], dirty=D0(0, NEVER), note="F4 Return, .prg loaded before, direct"),
    case(id=1, script=["GOOD.CRT"], direct=1, keys=[(2, SP)], dirty=D0(0, NEVER), note="F4 Space, direct"),
    case(held=R, keys=[(1, R), (3, 0), (5, R)], dirty=D0(0, NEVER), note="F4 Return held, released, pressed"),
    # F6: a new SD card
    case(sdc=1, script=["TEST.PRG", RUNSTOP], note="F6 new SD card, nothing to save"),
    case(id=1, script=["GOOD.CRT", "GOOD.CRT"], sdc=4, dirty=D1(0, 6), note="F6 new SD card while waiting"),
    case(sdc=3, keys=[(4, SP)], dirty=D0(0, NEVER), note="F6 new SD card, then Space"),
    # F8: disk images, also while the other drive holds unsaved data
    case(mode=0, id=1, script=["DISK2.D64"], mnt=(1, 0), dirty=D0(0, NEVER), base=True,
         note="F8 drive 9 while drive 8 is dirty"),
    case(mode=0, id=0, script=["DISK1.D64"], mnt=(1, 1), dirty=D1(0, NEVER), base=True,
         note="F8 drive 8 again while drive 9 is dirty"),
    case(mode=0, id=1, script=["DISK1.D64"], direct=1, base=True, note="F8 drive 9, nothing to save, direct"),
    case(mode=0, id=0, script=[RUNSTOP], dirty=D1(0, NEVER), base=True, note="F8 Run/Stop"),
    case(mode=0, id=0, script=[], mnt=(1, 0), dirty=D0(0, NEVER), base=True,
         note="F8 drive 8 dirty: no file browser"),
    # F9: the wait of WARN_PRE before a setting
    case(kind=F9, dirty=D0(0, 4), note="F9 WARN_PRE waits"),
    case(kind=F9, keys=[(2, SP)], dirty=D1(0, NEVER), note="F9 WARN_PRE, Space"),
    # F10: a preselected .crt, as the restore of the remembered files loads it in its invisible session
    case(id=1, pre="GOOD.CRT", script=[], direct=1, base=True, note="F10 preselected, nothing to save: no browser"),
    case(id=1, pre="GOOD.CRT", script=[], direct=1, dirty=D0(0, 5), note="F10 preselected, waits for drive 8"),
    case(id=1, pre="GOOD.CRT", script=[], direct=1, keys=[(2, SP)], dirty=D0(0, NEVER),
         note="F10 preselected, Space: nothing loaded"),
    case(id=1, pre="GOOD.CRT", script=[], direct=1, ldf=(0, 1), keys=[(3, RS)], dirty=D1(0, NEVER),
         note="F10 preselected, Run/Stop: nothing loaded"),
    case(id=1, pre="GOOD.CRT", script=[], direct=1, keys=[(2, R)], dirty=D0(0, NEVER),
         note="F10 preselected, Return: nothing loaded"),
    case(id=1, pre="GOOD.CRT", script=[RUNSTOP], direct=1, sdc=1,
         note="F10 preselected, new SD card at the first HANDLE_IO: browser"),
    case(id=1, pre="GOOD.CRT", script=["GOOD.CRT"], direct=1, sdc=3, dirty=D0(0, 5),
         note="F10 preselected, new SD card while waiting: the browser picks the file"),
]

CASES_NOREL = [
    case(dirty=D0(0, 6), keys=[(2, SP), (3, 0)], note="F5 waits without a window, keys are ignored"),
    case(id=1, script=["GOOD.CRT"], dirty=D1(1, 3), note="F5 F1 a write handed in"),
    case(base=True, note="F5 nothing to save"),
    case(sdc=3, script=["TEST.PRG", RUNSTOP], dirty=D0(0, 5), note="F5 F6 new SD card while waiting"),
    case(mode=0, id=1, script=["DISK2.D64"], dirty=D0(0, NEVER), base=True, note="F5 F8 disk image"),
]


# ---------------------------------------------------------------------------
# Extraction of the real code
# ---------------------------------------------------------------------------
def real_code(rev=None):
    shell = source(SHELL, rev)
    code = {
        "hm": cut(shell, r"^HANDLE_MOUNTING\s+SYSCALL\(enter, 1\)", end=r"^; Load a disk or CRT/ROM image",
                  what=SHELL),
        "li": cut(shell, r"^LOAD_IMAGE\s+SYSCALL\(enter, 1\)", end=r"^; -{10}", what=SHELL),
        "warn": source(WARN, rev),
        "kbd": source(KEYBOARD, rev),
        "vdany": cut(source(VDRIVES, rev), r"^VD_ANY_DIRTY\s+INCRB", end=r"^; Return the menu group ID",
                     what=VDRIVES),
        "vddc": cut(source(VDRIVES, rev), r"^_VDD_C0\s", through=r"^\s+RET\b", what=VDRIVES),
        "wpre": cut(source(WARN_C64, rev), r"^_WRNP_WAIT\s", through=r"^\s+MOVE\s+1, R5\b", what=WARN_C64),
    }
    return code


def sysdef_copies(work):
    """Copies of both sysdef files with the hardware registers in RAM."""
    m = open(MSYSDEF, encoding="latin-1").read()
    for sym, addr in HW.items():
        pat = re.compile(r"^(%s\s+\.EQU\s+)0x[0-9A-Fa-f]+" % re.escape(sym), re.M)
        if len(pat.findall(m)) != 1:
            fail_setup("M2M/rom/sysdef.asm: %s is not defined exactly once" % sym)
        m = pat.sub(r"\g<1>0x%04X" % addr, m)
    q = open(QSYSDEF, encoding="latin-1").read()
    pat = re.compile(r"^(IO\$CYC_MID\s+\.EQU\s+)0x[0-9A-Fa-f]+", re.M)
    if len(pat.findall(q)) != 1:
        fail_setup("dist_kit/sysdef.asm: IO$CYC_MID is not defined exactly once")
    q = pat.sub(r"\g<1>0x%04X" % CYC, q)
    pm, pq = os.path.join(work, "m2m_sysdef_tb.asm"), os.path.join(work, "qnice_sysdef_tb.asm")
    open(pm, "w").write(m)
    open(pq, "w").write(q)
    # the monitor entry points, except the stubbed file system functions
    md = os.path.join(work, "monitor_tb.def")
    open(md, "w").write("".join(l for l in open(MONDEF)
                                if not re.match(r"^(f32_fopen|f32_mnt_sd|f32_fread)\s", l)))
    return pm, pq, md


TESTBED = r"""
{release}
#include "{qsysdef}"
#include "{mondef}"
#include "{msysdef}"

OPTM_KEY_SELECT .EQU    {key_select}
OPTM_KEY_SELALT .EQU    {key_selalt}
TB_SCR_N        .EQU    {scr_n}
TB_PATTERN      .EQU    {pattern}
TB_GUARD        .EQU    {guard}

                .ORG    0x8000

; ----------------------------------------------------------------------------
; Driver: one record per case (see CASES in the script), 0xFFFF ends the list
; ----------------------------------------------------------------------------
START           MOVE    S_BEGIN, R8
                SYSCALL(puts, 1)
                MOVE    SCR$SYS_DX, R0          ; the geometry of the screen
                MOVE    {dx}, @R0
                MOVE    SCR$OSM_M_DX, R0
                MOVE    {dx}, @R0
                MOVE    SCR$OSM_M_DY, R0
                MOVE    {dy}, @R0
                MOVE    CASES, R6

_CASE           MOVE    @R6++, R0               ; R0: kind
                CMP     0xFFFF, R0
                RBRA    _DONE, Z
                MOVE    @R6++, R7               ; R7: number of the case
                MOVE    @R6++, R1               ; R1: mode
                MOVE    @R6++, R2               ; R2: id
                MOVE    @R6++, R3               ; R3: key
                MOVE    OPTM_DIRECT, R4
                MOVE    @R6++, @R4
                MOVE    TB_SCRPOS, R4
                MOVE    @R6++, @R4
                MOVE    CRTROM_MAN_LDF, R4
                MOVE    @R6++, @R4++
                MOVE    @R6++, @R4
                MOVE    TB_MNT, R4
                MOVE    @R6++, @R4++
                MOVE    @R6++, @R4
                MOVE    TB_HELD, R4
                MOVE    @R6++, @R4
                MOVE    TB_NEWK, R4
                MOVE    @R6++, @R4
                MOVE    TB_SDC, R4
                MOVE    @R6++, @R4
                MOVE    TB_DIRTY, R4
                MOVE    @R6++, @R4++
                MOVE    @R6++, @R4++
                MOVE    @R6++, @R4++
                MOVE    @R6++, @R4
                MOVE    TB_KEYS, R4
                MOVE    @R6++, @R4
                MOVE    HM_PRESELECT, R4
                MOVE    @R6++, @R4

                MOVE    TB_IO, R4               ; the state at the start
                MOVE    0, @R4
                MOVE    TB_DRD, R4
                MOVE    0, @R4
                MOVE    IO$CYC_MID, R4
                MOVE    0, @R4
                MOVE    M2M$KEYBOARD, R4        ; low active: no key
                MOVE    0xFFFF, @R4
                MOVE    KEYB_PRESSED, R4
                MOVE    TB_HELD, R5
                MOVE    @R5, @R4
                MOVE    KEYB_NEWKEYS, R4
                MOVE    TB_NEWK, R5
                MOVE    @R5, @R4
                MOVE    KEYB_CDN_T, R4
                MOVE    0, @R4++
                MOVE    0, @R4++
                MOVE    0, @R4++
                MOVE    0, @R4
                MOVE    SD_CHANGED, R4
                MOVE    0, @R4
                MOVE    HM_KEYREAD, R4
                MOVE    0, @R4
                MOVE    HANDLE_DEV, R4          ; the SD card is mounted
                MOVE    1, @R4
                MOVE    FB_LASTCALLER, R4
                MOVE    0xFFFF, @R4
                MOVE    M2M$RAMROM_DEV, R4
                MOVE    0x5A5A, @R4
                MOVE    M2M$RAMROM_4KWIN, R4
                MOVE    0x5A5A, @R4
                RSUB    TB_SLOTS, 1

                MOVE    S_CASE, R8
                SYSCALL(puts, 1)
                MOVE    R7, R8
                RSUB    PRHEX, 1
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    R1, R8
                RSUB    PRHEX, 1
                MOVE    R2, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)

                CMP     {f9}, R0
                RBRA    _CASE_F9, Z

                MOVE    TB_SP, R4               ; for FATAL and the SP check
                MOVE    SP, @R4
                MOVE    TB_SR, R4
                MOVE    SR, @R4
                MOVE    R2, R8
                MOVE    R3, R9
                MOVE    R1, R10
                MOVE    0xB11B, R11
                MOVE    0xC12C, R12
                RSUB    HANDLE_MOUNTING, 1
                MOVE    SR, R5                  ; R5: SR after the call
                MOVE    SAVE, R4
                MOVE    R8, @R4++
                MOVE    R9, @R4++
                MOVE    R10, @R4++
                MOVE    R11, @R4++
                MOVE    R12, @R4++
                MOVE    SP, @R4

                MOVE    S_REGS, R8
                SYSCALL(puts, 1)
                MOVE    SAVE, R4
                MOVE    5, R3
_PRSAVE         MOVE    @R4++, R8
                RSUB    PRHEX, 1
                SUB     1, R3
                RBRA    _PRSAVE, !Z
                MOVE    S_SP, R8                ; SP difference
                SYSCALL(puts, 1)
                MOVE    @R4, R8
                MOVE    TB_SP, R3
                SUB     @R3, R8
                RSUB    PRHEX, 1
                MOVE    S_BANK, R8              ; register bank difference
                SYSCALL(puts, 1)
                MOVE    TB_SR, R3
                MOVE    R5, R8
                XOR     @R3, R8
                AND     0xFF00, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RBRA    _CASE_END, 1

                ; FATAL returns here with the SP and the register bank of the
                ; driver
_FATALRET       MOVE    S_REGSF, R8
                SYSCALL(puts, 1)
                SYSCALL(crlf, 1)
                RBRA    _CASE_END, 1

_CASE_F9        RSUB    TB_F9, 1

_CASE_END       RSUB    TB_STATE, 1
                RBRA    _CASE, 1

_DONE           MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; the state after a case: calls of HANDLE_IO, load flags, mount status,
; SD_CHANGED, HANDLE_DEV, keyboard, HM_KEYREAD, 1 if HM_PRESELECT is still
; set, the menu line slots
TB_STATE        INCRB
                MOVE    S_IOCOUNT, R8
                SYSCALL(puts, 1)
                MOVE    TB_IO, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    S_STATE, R8
                SYSCALL(puts, 1)
                MOVE    TB_VLIST, R0
_TST_1          MOVE    @R0++, R1
                CMP     0, R1
                RBRA    _TST_2, Z
                MOVE    @R1, R8
                RSUB    PRHEX, 1
                RBRA    _TST_1, 1
_TST_2          XOR     R8, R8                  ; the address of a name is not
                MOVE    HM_PRESELECT, R1        ; known to the model: 0 or 1
                CMP     0, @R1
                RBRA    _TST_5, Z
                MOVE    1, R8
_TST_5          RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    S_AFTER, R8             ; what the menu reads next:
                SYSCALL(puts, 1)                ; one scan, one key
                RSUB    KEYB$SCAN, 1
                RSUB    KEYB$GETKEY, 1
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    TB_SLOTLIST, R0         ; the slots of the drives and
                XOR     R2, R2                  ; of the CRT/ROMs
_TST_3          MOVE    @R0++, R8
                CMP     0xFFFF, R8
                RBRA    _TST_4, Z
                RSUB    TB_SLOTADR, 1
                MOVE    R8, R1
                MOVE    S_SLOT, R8
                SYSCALL(puts, 1)
                MOVE    R2, R8
                RSUB    PRHEX, 1
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                SYSCALL(puts, 1)
                MOVE    {slot_dx}, R3
                SUB     1, R3
                ADD     R3, R1
                MOVE    @R1, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                ADD     1, R2
                RBRA    _TST_3, 1
_TST_4          DECRB
                RET

TB_VLIST        .DW     CRTROM_MAN_LDF, CRTROM_MAN_LDF_1, TB_MNT, TB_MNT_1, SD_CHANGED
                .DW     HANDLE_DEV, KEYB_PRESSED, KEYB_NEWKEYS, HM_KEYREAD, 0

; the slots of the menu lines: the old names before every case
TB_SLOTS        INCRB
                MOVE    TB_SLOTLIST, R0
                MOVE    TB_OLDNAMES, R1
_TSL_1          MOVE    @R0++, R8
                CMP     0xFFFF, R8
                RBRA    _TSL_3, Z
                RSUB    TB_SLOTADR, 1
                MOVE    R8, R2
                MOVE    @R1++, R3
                MOVE    R2, R4
_TSL_2          MOVE    @R3++, @R4++
                CMP     0, @R3
                RBRA    _TSL_2, !Z
                MOVE    0, @R4
                MOVE    {slot_dx}, R4
                SUB     1, R4
                ADD     R2, R4
                MOVE    1, @R4                  ; the %s is replaced flag
                RBRA    _TSL_1, 1
_TSL_3          DECRB
                RET

TB_SLOTLIST     .DW     {slot_d0}, {slot_d1}, {slot_c0}, {slot_c1}, 0xFFFF
TB_OLDNAMES     .DW     S_OLDD0, S_OLDD1, S_OLDC0, S_OLDC1

; R8: number of a slot -> R8: its address in TB_HEAP
TB_SLOTADR      INCRB
                MOVE    R8, R0
                MOVE    TB_HEAP, R8
_TSA_1          CMP     0, R0
                RBRA    _TSA_2, Z
                ADD     {slot_dx}, R8
                SUB     1, R0
                RBRA    _TSA_1, 1
_TSA_2          DECRB
                RET

; print a blank and R8 as four hex digits; keeps all registers
PRHEX           MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET

; print the string R8; keeps all registers
PRSTR           MOVE    R8, @--SP
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                RET

; print the string R8 and a line feed; keeps all registers
PRLINE          MOVE    R8, @--SP
                SYSCALL(puts, 1)
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                RET

; print a blank and the name of the file handle in R8; keeps all registers
PRHID           INCRB
                MOVE    R8, R0
                MOVE    TB_HANDLES, R1
                MOVE    TB_HNAMES, R2
                MOVE    5, R3
_PHL            CMP     @R1++, R0
                RBRA    _PHF, Z
                ADD     1, R2
                SUB     1, R3
                RBRA    _PHL, !Z
                MOVE    S_HUNK, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                DECRB
                RET
_PHF            MOVE    @R2, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                DECRB
                RET

; R8: file name -> R8: its size or 0xFFFF
FINDFILE        INCRB
                MOVE    R8, R0
                MOVE    R9, R3
                MOVE    R10, R4
                MOVE    TB_FILES, R1
_FF_LOOP        MOVE    @R1++, R2
                CMP     0, R2
                RBRA    _FF_NONE, Z
                MOVE    R0, R8
                MOVE    R2, R9
                SYSCALL(strcmp, 1)
                CMP     0, R10
                RBRA    _FF_HIT, Z
                ADD     1, R1
                RBRA    _FF_LOOP, 1
_FF_HIT         MOVE    @R1, R8
                RBRA    _FF_RET, 1
_FF_NONE        MOVE    0xFFFF, R8
_FF_RET         MOVE    R3, R9
                MOVE    R4, R10
                DECRB
                RET

; ----------------------------------------------------------------------------
; The wait of WARN_PRE (warnings_c64.asm): R3 = 1 (the setting resets the
; core), R5 = 0 (no window so far), R8 = a text that is not the right one
; ----------------------------------------------------------------------------
TB_F9           INCRB
                MOVE    1, R3
                XOR     R5, R5
                MOVE    S_DUMMY, R8
{wpre}
_WRNP_GO        MOVE    S_GO, R8
                SYSCALL(puts, 1)
                MOVE    R5, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                DECRB
                RET
_WRNP_CANCEL    MOVE    S_CANCEL, R8
                RSUB    PRLINE, 1
                DECRB
                RET

; ----------------------------------------------------------------------------
; Stubs
; ----------------------------------------------------------------------------

; HANDLE_IO: counts the call, advances the cycle counter, sets the keys of
; the case, reports a new SD card at the call TB_SDC, prints "IO <call>"
HANDLE_IO       INCRB
                MOVE    TB_IO, R0
                ADD     1, @R0
                MOVE    @R0, R1                 ; R1: number of this call
                MOVE    TB_DRD, R0
                MOVE    0, @R0
                MOVE    IO$CYC_MID, R0
                ADD     {step}, @R0
                MOVE    TB_KEYS, R2             ; R2: pairs (call, keys)
                MOVE    @R2, R2
                XOR     R3, R3                  ; R3: keys, high active
_HIO_K          CMP     0xFFFF, @R2
                RBRA    _HIO_K2, Z
                CMP     @R2, R1                 ; that call is still to come?
                RBRA    _HIO_K2, N
                ADD     1, R2
                MOVE    @R2++, R3
                RBRA    _HIO_K, 1
_HIO_K2         NOT     R3, R3
                MOVE    M2M$KEYBOARD, R2
                MOVE    R3, @R2
                MOVE    TB_SDC, R2              ; a new SD card?
                CMP     @R2, R1
                RBRA    _HIO_P, !Z
                MOVE    SD_CHANGED, R2
                MOVE    1, @R2
_HIO_P          MOVE    S_IO, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                DECRB
                RET

; VD_DRV_READ: only VD_CACHE_DIRTY; a drive holds unsaved data from call
; "from" of HANDLE_IO up to the call before "until"; stops the run if the
; flags are read TB_GUARD times without a call of HANDLE_IO
VD_DRV_READ     INCRB
                MOVE    TB_DRD, R0
                ADD     1, @R0
                CMP     TB_GUARD, @R0
                RBRA    _VDR_0, !Z
                MOVE    S_HANG, R8
                RSUB    PRLINE, 1
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)
_VDR_0          CMP     VD_CACHE_DIRTY, R9
                RBRA    _VDR_1, Z
                MOVE    S_VDRD, R8
                RSUB    PRLINE, 1
_VDR_1          MOVE    TB_DIRTY, R0
                ADD     R8, R0
                ADD     R8, R0
                MOVE    TB_IO, R1
                MOVE    @R1, R1
                XOR     R2, R2
                CMP     @R0++, R1               ; from > call: saved
                RBRA    _VDR_RET, N
                CMP     @R0, R1                 ; until > call: unsaved
                RBRA    _VDR_RET, !N
                MOVE    1, R2
_VDR_RET        MOVE    R2, R8
                DECRB
                RET

; SELECT_FILE: the keyboard as the file browser leaves it, then the next
; entry of the script: a file name or 0xFFFF (Run/Stop)
SELECT_FILE     INCRB
                MOVE    TB_HELD, R0
                MOVE    KEYB_PRESSED, R1
                MOVE    @R0, @R1
                MOVE    TB_NEWK, R0
                MOVE    KEYB_NEWKEYS, R1
                MOVE    @R0, @R1
                MOVE    TB_SCRPOS, R0
                MOVE    @R0, R1
                MOVE    @R1++, R2               ; R2: entry
                MOVE    R1, @R0
                CMP     0, R2
                RBRA    _SF_END, Z
                MOVE    S_SELECT, R8
                SYSCALL(puts, 1)
                CMP     0xFFFF, R2
                RBRA    _SF_STOP, Z
                MOVE    R2, R8
                RSUB    PRLINE, 1
                XOR     R9, R9                  ; R9: 0 = file selected
                DECRB
                RET
_SF_STOP        MOVE    S_RUNSTOP, R8
                RSUB    PRLINE, 1
                XOR     R8, R8
                MOVE    2, R9                   ; R9: 2 = Run/Stop
                DECRB
                RET
_SF_END         MOVE    S_SEND, R8
                RSUB    PRLINE, 1
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

f32_mnt_sd      MOVE    R8, @--SP
                MOVE    1, @R8                  ; mounted
                MOVE    S_SDMOUNT, R8
                RSUB    PRLINE, 1
                MOVE    @SP++, R8
                XOR     R9, R9
                RET

; f32_fopen (monitor): the size of the file goes into the file handle, the
; read position is 0
f32_fopen       INCRB
                MOVE    R8, R0                  ; R0: device handle
                MOVE    R9, R1                  ; R1: file handle
                MOVE    R10, R2                 ; R2: file name
                MOVE    R11, R3
                MOVE    S_FOPEN, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHID, 1
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    R2, R8
                RSUB    PRLINE, 1
                MOVE    R2, R8
                RSUB    FINDFILE, 1
                MOVE    R1, R4
                ADD     FAT32$FDH_SIZE_LO, R4
                MOVE    R8, @R4
                MOVE    R1, R4
                ADD     FAT32$FDH_SIZE_HI, R4
                MOVE    0, @R4
                MOVE    R1, R4
                ADD     FAT32$FDH_ACCESS_LO, R4
                MOVE    0, @R4
                MOVE    R1, R4
                ADD     FAT32$FDH_ACCESS_HI, R4
                MOVE    0, @R4
                XOR     R10, R10
                MOVE    R0, R8
                MOVE    R1, R9
                MOVE    R3, R11
                DECRB
                RET

; f32_fread (monitor): the next byte of the file or FAT32$EOF
f32_fread       INCRB
                MOVE    R8, R0
                ADD     FAT32$FDH_ACCESS_LO, R0
                MOVE    R8, R1
                ADD     FAT32$FDH_SIZE_LO, R1
                MOVE    FAT32$EOF, R10
                CMP     @R0, @R1
                RBRA    _FR_RET, Z
                MOVE    @R0, R9
                ADD     0x41, R9
                ADD     1, @R0
                XOR     R10, R10
_FR_RET         DECRB
                RET

; PREP_LOAD_IMAGE (core): accepts every file
PREP_LOAD_IMAGE INCRB
                MOVE    R8, R0
                MOVE    R9, R1
                MOVE    R10, R2
                MOVE    S_PREP, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHID, 1
                MOVE    R1, R8
                RSUB    PRHEX, 1
                MOVE    R2, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                XOR     R8, R8
                XOR     R9, R9
                CMP     {ctx_disk}, R1
                RBRA    _PLI_RET, !Z
                MOVE    {type_d64}, R9
_PLI_RET        MOVE    R2, R10
                DECRB
                RET

; HANDLE_CRTROM_M: R8 = device, R9 = CRT/ROM id, R10 = file handle
HANDLE_CRTROM_M INCRB
                MOVE    R8, R0
                MOVE    R9, R1
                MOVE    R10, R2
                MOVE    S_PARSE, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    R1, R8
                RSUB    PRHEX, 1
                MOVE    R2, R8
                RSUB    PRHID, 1
                SYSCALL(crlf, 1)
                MOVE    CRTROM_MAN_LDF, R3      ; loaded
                ADD     R1, R3
                MOVE    1, @R3
                XOR     R8, R8
                XOR     R9, R9
                MOVE    R2, R10
                DECRB
                RET

; VD_STROBE_IM: R8 = drive, R9/R10 = size, R11 = read-only, R12 = type
VD_STROBE_IM    INCRB
                MOVE    R8, R0
                MOVE    S_STROBE, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    R10, R8
                RSUB    PRHEX, 1
                MOVE    R11, R8
                RSUB    PRHEX, 1
                MOVE    R12, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    TB_MNT, R1
                ADD     R0, R1
                MOVE    0, @R1
                MOVE    R9, R2
                OR      R10, R2
                RBRA    _VSI_RET, Z
                MOVE    1, @R1
_VSI_RET        MOVE    R0, R8
                DECRB
                RET

VD_MOUNTED      INCRB
                MOVE    TB_MNT, R0
                ADD     R8, R0
                AND     0xFFFB, SR
                CMP     0, @R0
                RBRA    _VDM_RET, Z
                OR      0x0004, SR
_VDM_RET        DECRB
                RET

; menu index of a drive: 10 + drive, of a CRT/ROM: 40 + id
VD_MENGRP       MOVE    R8, R9
                ADD     10, R9
                OR      0x0004, SR
                RET
CRTROM_M_GI     MOVE    R8, R9
                ADD     40, R9
                OR      0x0004, SR
                RET

OPTM_SET        INCRB
                MOVE    R8, R0
                MOVE    S_OSET, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    R9, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    R0, R8
                DECRB
                RET

; CRTROM_CSR_W: R8 = device, R9 = register, R10 = value
CRTROM_CSR_W    INCRB
                MOVE    R8, R0
                MOVE    S_CSRW, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    R10, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    R0, R8
                DECRB
                RET

UNLOAD_CRTROM   MOVE    R8, @--SP
                MOVE    S_UNLD, R8
                RSUB    PRLINE, 1
                MOVE    @SP++, R8
                AND     0xFFFB, SR
                RET

WORD2HEXSTR     MOVE    R8, @--SP
                MOVE    S_ERRCODE, R8
                SYSCALL(puts, 1)
                MOVE    @SP, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                MOVE    0, @R9
                RET

; SCR$PRINTSTR: "PRINT" and every character as four hex digits, then what
; the window shows (TB_ATTRSUM); keeps all registers
SCR$PRINTSTR    INCRB
                MOVE    R8, R0
                MOVE    R8, R1
                MOVE    S_PRINT, R8
                SYSCALL(puts, 1)
_SPS_1          MOVE    @R1++, R8
                CMP     0, R8
                RBRA    _SPS_2, Z
                SYSCALL(puthex, 1)
                RBRA    _SPS_1, 1
_SPS_2          SYSCALL(crlf, 1)
                RSUB    TB_ATTRSUM, 1
                MOVE    R0, R8
                DECRB
                RET

; the selected device and 4k window, then the cells of the window that
; differ from the pattern of FRAME_FULLSCR: amount, first and last offset,
; OR and AND of their values
TB_ATTRSUM      INCRB
                MOVE    S_ATTR, R8
                SYSCALL(puts, 1)
                MOVE    M2M$RAMROM_DEV, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    M2M$RAMROM_4KWIN, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    M2M$RAMROM_DATA, R0
                XOR     R1, R1                  ; R1: offset
                XOR     R2, R2                  ; R2: amount
                MOVE    0xFFFF, R3              ; R3: first
                XOR     R4, R4                  ; R4: last
                XOR     R5, R5                  ; R5: OR
                MOVE    0xFFFF, R6              ; R6: AND
_TAS_1          MOVE    @R0++, R7
                CMP     TB_PATTERN, R7
                RBRA    _TAS_2, Z
                ADD     1, R2
                CMP     0xFFFF, R3
                RBRA    _TAS_3, !Z
                MOVE    R1, R3
_TAS_3          MOVE    R1, R4
                OR      R7, R5
                AND     R7, R6
_TAS_2          ADD     1, R1
                CMP     TB_SCR_N, R1
                RBRA    _TAS_1, !Z
                MOVE    R2, R8
                RSUB    PRHEX, 1
                MOVE    R3, R8
                RSUB    PRHEX, 1
                MOVE    R4, R8
                RSUB    PRHEX, 1
                MOVE    R5, R8
                RSUB    PRHEX, 1
                MOVE    R6, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                DECRB
                RET

; FRAME_FULLSCR: "FRAME", and the window shows the pattern
FRAME_FULLSCR   INCRB
                MOVE    M2M$RAMROM_DATA, R0
                MOVE    TB_SCR_N, R1
_FRM_1          MOVE    TB_PATTERN, @R0++
                SUB     1, R1
                RBRA    _FRM_1, !Z
                MOVE    R8, R0
                MOVE    S_FRAME, R8
                RSUB    PRLINE, 1
                MOVE    R0, R8
                DECRB
                RET

SCR$PRINTSTRXY  INCRB
                MOVE    R8, R0
                MOVE    S_PRINTXY, R8
                SYSCALL(puts, 1)
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    R10, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    R0, R8
                DECRB
                RET

SCR$GOTOXY      INCRB
                MOVE    R8, R0
                MOVE    S_GOTOXY, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    R9, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    R0, R8
                DECRB
                RET

OPTM_SHOW       MOVE    R8, @--SP
                MOVE    S_SHOW, R8
                RBRA    _TB_PRRET, 1
SCR$OSM_OFF     MOVE    R8, @--SP
                MOVE    S_OSMOFF, R8
                RBRA    _TB_PRRET, 1
SCR$OSM_O_ON    MOVE    R8, @--SP
                MOVE    S_OSMON, R8
                RBRA    _TB_PRRET, 1
SCR$OSM_M_ON    MOVE    R8, @--SP
                MOVE    S_OSMMON, R8
                RBRA    _TB_PRRET, 1
SCR$CLRINNER    MOVE    R8, @--SP
                MOVE    S_CLRINNER, R8
                RBRA    _TB_PRRET, 1
FB_RE_INIT      MOVE    R8, @--SP
                MOVE    S_FBRE, R8
                RBRA    _TB_PRRET, 1
VD_MNT_ST_SET   MOVE    R8, @--SP
                MOVE    S_MNTST, R8
_TB_PRRET       RSUB    PRLINE, 1
                MOVE    @SP++, R8
                RET

; _OPTM_GK_MNT: "GK_MNT <OPTM_DIRECT>"
_OPTM_GK_MNT    MOVE    R8, @--SP
                MOVE    S_GKMNT, R8
                SYSCALL(puts, 1)
                MOVE    OPTM_DIRECT, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    @SP++, R8
                RET

; The hooks of the remembered files (GitHub issue #32) return at once and keep
; every register, as the real routines do. mount_reject_test.py and
; remember_test.py test them, and so the traces stay comparable with BASE.
RMB$ROOT
RMB$NOTE
RMB$TELL_DUE
RMB$FORGET      RET

; FATAL: print, then back to the driver with its SP and register bank
FATAL           MOVE    R9, R10
                MOVE    R8, R11
                MOVE    S_FATAL, R8
                SYSCALL(puts, 1)
                MOVE    R11, R8
                SYSCALL(puts, 1)
                MOVE    R10, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    TB_SR, R8
                MOVE    @R8, SR
                MOVE    TB_SP, R8
                MOVE    @R8, SP
                RBRA    _FATALRET, 1

WAIT333MS
SAVE_DEVSEL
RESTORE_DEVSEL  RET

; ----------------------------------------------------------------------------
; The real code
; ----------------------------------------------------------------------------
{hm}
{li}
{warn}
{kbd}
{vdany}
{vddc}

; ----------------------------------------------------------------------------
; Strings
; ----------------------------------------------------------------------------
S_BEGIN         .ASCII_W "== BEGIN ==\n"
S_DONE          .ASCII_W "DONE\n"
S_CASE          .ASCII_W "CASE"
S_REGS          .ASCII_W "REGS"
S_REGSF         .ASCII_W "REGS FATAL"
S_SP            .ASCII_W " SP"
S_BANK          .ASCII_W " BANK"
S_IOCOUNT       .ASCII_W "IOCOUNT"
S_STATE         .ASCII_W "STATE"
S_AFTER         .ASCII_W "AFTER"
S_SLOT          .ASCII_W "SLOT"
S_BLANK         .ASCII_W " "
S_HUNK          .ASCII_W " UNKNOWN"
S_IO            .ASCII_W "IO"
S_HANG          .ASCII_W "HANG: the dirty flags are read without HANDLE_IO"
S_VDRD          .ASCII_W "UNEXPECTED VD_DRV_READ"
S_SELECT        .ASCII_W "SELECT "
S_RUNSTOP       .ASCII_W "RUNSTOP"
S_SEND          .ASCII_W "SCRIPT END"
S_SDMOUNT       .ASCII_W "SDMOUNT"
S_FOPEN         .ASCII_W "FOPEN"
S_PREP          .ASCII_W "PREP"
S_PARSE         .ASCII_W "PARSE"
S_STROBE        .ASCII_W "STROBE"
S_OSET          .ASCII_W "OPTM_SET"
S_CSRW          .ASCII_W "CSRW"
S_UNLD          .ASCII_W "UNLOAD"
S_ERRCODE       .ASCII_W "ERRCODE"
S_PRINT         .ASCII_W "PRINT "
S_ATTR          .ASCII_W "ATTR"
S_FRAME         .ASCII_W "FRAME"
S_PRINTXY       .ASCII_W "PRINTXY"
S_GOTOXY        .ASCII_W "GOTOXY"
S_SHOW          .ASCII_W "SHOW"
S_OSMOFF        .ASCII_W "OSM_OFF"
S_OSMON         .ASCII_W "OSM_ON"
S_OSMMON        .ASCII_W "OSM_M_ON"
S_CLRINNER      .ASCII_W "CLRINNER"
S_FBRE          .ASCII_W "FB_RE_INIT"
S_MNTST         .ASCII_W "MNT_ST_SET"
S_GKMNT         .ASCII_W "GK_MNT"
S_FATAL         .ASCII_W "FATAL "
S_GO            .ASCII_W "WRNP GO"
S_CANCEL        .ASCII_W "WRNP CANCEL"
S_DUMMY         .ASCII_W "DUMMY"
S_HVD0          .ASCII_W " VD0"
S_HVD1          .ASCII_W " VD1"
S_HRM0          .ASCII_W " RM0"
S_HRM1          .ASCII_W " RM1"
S_HSCR          .ASCII_W " SCR"
S_OLDD0         .ASCII_W "OLD8"
S_OLDD1         .ASCII_W "OLD9"
S_OLDC0         .ASCII_W "OLDPRG"
S_OLDC1         .ASCII_W "OLDCRT"

LOG_STR_FILE    .ASCII_W "LOG FILE "
LOG_STR_MOUNT   .ASCII_W "LOG MOUNT "
LOG_STR_LOADOK  .ASCII_W "LOG LOADOK\n"
LOG_STR_ROMOK   .ASCII_W "LOG ROMOK\n"
LOG_STR_SD      .ASCII_W "LOG SD CARD CHANGED\n"
ERR_FATAL_FNF   .ASCII_W "ERR_FATAL_FNF"
ERR_FATAL_LOAD  .ASCII_W "ERR_FATAL_LOAD"
ERR_FATAL_INST  .ASCII_W "ERR_FATAL_INST"
ERR_FATAL_INSTD
ERR_FATAL_INST2
ERR_FATAL_INST3
ERR_FATAL_INST7
ERR_FATAL_INSTA .ASCII_W ""
ERR_MOUNT       .ASCII_W "ERR_MOUNT"
ERR_BROWSE_UNKN .ASCII_W "ERR_BROWSE_UNKN"
ERR_MOUNT_RET
ERR_CODE
NEWLINE
STR_SPACE       .ASCII_W ""

{names}

; ----------------------------------------------------------------------------
; Variables
; ----------------------------------------------------------------------------
TB_HANDLES      .DW     FH_VD0, FH_VD1, FH_RM0, FH_RM1, _DIRBR_FH
TB_HNAMES       .DW     S_HVD0, S_HVD1, S_HRM0, S_HRM1, S_HSCR
HNDL_VD_FILES   .DW     FH_VD0, FH_VD1
HNDL_RM_FILES   .DW     FH_RM0, FH_RM1
FH_VD0          .BLOCK  {fdh_size}
FH_VD1          .BLOCK  {fdh_size}
FH_RM0          .BLOCK  {fdh_size}
FH_RM1          .BLOCK  {fdh_size}
_DIRBR_FH       .BLOCK  {fdh_size}
HANDLE_DEV      .BLOCK  {dev_size}
VDRIVES_BUFS    .DW     {vdrives_bufs}
VDRIVES_NUM     .DW     {vdrives_num}
CRTROM_MAN_DEV  .DW     {crtrom_man_dev}
CRTROM_MAN_4KS  .DW     0x0010, 0x0020
CRTROM_MAN_LDF  .DW     0
CRTROM_MAN_LDF_1 .DW    0
TB_MNT          .DW     0
TB_MNT_1        .DW     0
OPTM_SCOUNT     .DW     {optm_scount}
SCR$OSM_O_DX    .DW     {slot_dx}
SCR$OSM_M_DX    .BLOCK  1
SCR$OSM_M_DY    .BLOCK  1
SCR$SYS_DX      .BLOCK  1
OPTM_HEAP       .DW     TB_HEAP
SD_CHANGED      .BLOCK  1
VD_SDGEN        .DW     0
FB_LASTCALLER   .BLOCK  1
FB_STACK        .DW     0
SF_CONTEXT      .DW     0
SF_CONTEXT_DATA .DW     {ctx_data}
HM_PRESELECT    .DW     0
OPTM_DIRECT     .BLOCK  1
HM_KEYREAD      .BLOCK  1
VD_NXT_INFO     .BLOCK  8
SCRATCH_HEX     .BLOCK  5
SCRATCH_DWORD   .BLOCK  2
LOAD_IMAGE_TYPE .BLOCK  1
KEYB_PRESSED    .BLOCK  1
KEYB_NEWKEYS    .BLOCK  1
KEYB_CDN_T      .BLOCK  1
KEYB_CDN_N      .BLOCK  1
KEYB_CUP_T      .BLOCK  1
KEYB_CUP_N      .BLOCK  1
TB_IO           .BLOCK  1
TB_DRD          .BLOCK  1
TB_HELD         .BLOCK  1
TB_NEWK         .BLOCK  1
TB_SDC          .BLOCK  1
TB_DIRTY        .BLOCK  4
TB_KEYS         .BLOCK  1
TB_SCRPOS       .BLOCK  1
TB_SP           .BLOCK  1
TB_SR           .BLOCK  1
SAVE            .BLOCK  6
TB_FILES
{files}
                .DW     0
{scripts}
{keylists}
CASES
{cases}
                .DW     0xFFFF
TB_HEAP         .BLOCK  {heap_size}
"""


def words(ws):
    return ", ".join("0x%04X" % (w & 0xFFFF) for w in ws)


def slot_of(mode, cid):
    return cid if mode == 0 else VDRIVES_NUM + OPTM_SCOUNT + cid


NAMES = list(FILES)


def label(name):
    return "F_%d" % NAMES.index(name)


def testbed(code, work, cases, release):
    pm, pq, md = sysdef_copies(work)
    scripts, keylists, rows = [], [], []
    for n, c in cases:
        entries = [0xFFFF if s is RUNSTOP else label(s) for s in c["script"]] + [0]
        scripts.append("SCRIPT_%d .DW %s" % (n, ", ".join(e if isinstance(e, str) else "0x%04X" % e
                                                          for e in entries)))
        kl = []
        for call, mask in c["keys"]:
            kl += [call, mask]
        keylists.append("KEYS_%d .DW %s" % (n, words(kl + [0xFFFF])))
        (d0f, d0u), (d1f, d1u) = c["dirty"]
        rows.append("                .DW     %s, SCRIPT_%d, %s, KEYS_%d, %s"
                    % (words([c["kind"], n, c["mode"], c["id"], KEY_SELECT, c["direct"]]), n,
                       words(c["ldf"] + c["mnt"] + [c["held"], c["newk"], c["sdc"], d0f, d0u, d1f, d1u]), n,
                       "0x0000" if c["pre"] is None else label(c["pre"])))
    code = dict(code)
    if not release:
        code["warn"] = "; warnings.asm is not part of the firmware without RELEASE"
        code["wpre"] = ""
    return TESTBED.format(
        release="#define RELEASE" if release else "; no RELEASE: the firmware in RAM",
        qsysdef=pq, mondef=md, msysdef=pm, key_select=KEY_SELECT, key_selalt=equ(MENU, "OPTM_KEY_SELALT"),
        scr_n=SCR_N, pattern="0x%04X" % PATTERN, guard=GUARD, dx=DX, dy=DY, f9=F9, step=STEP,
        slot_dx=SLOT_DX, slot_d0=slot_ref(0, 0), slot_d1=slot_ref(0, 1), slot_c0=slot_ref(1, 0),
        slot_c1=slot_ref(1, 1), ctx_disk="0x%04X" % CTX[0], type_d64=TYPE_D64, fdh_size=FDH_SIZE,
        dev_size=DEV_SIZE, vdrives_bufs=words(VDRIVES_BUFS), vdrives_num=VDRIVES_NUM,
        crtrom_man_dev=words(CRTROM_MAN_DEV), optm_scount=OPTM_SCOUNT, ctx_data="0x%04X" % CTX_DATA,
        names="\n".join('%-15s .ASCII_W "%s"' % (label(f), f) for f in NAMES),
        files="\n".join("                .DW     %s, %d" % (label(f), s) for f, s in FILES.items()),
        scripts="\n".join(scripts), keylists="\n".join(keylists), cases="\n".join(rows),
        heap_size=NSLOTS * SLOT_DX, **code)


def slot_ref(mode, cid):
    return "%d" % slot_of(mode, cid)


# ---------------------------------------------------------------------------
# The model
# ---------------------------------------------------------------------------
OLDNAMES = {(0, 0): "OLD8", (0, 1): "OLD9", (1, 0): "OLDPRG", (1, 1): "OLDCRT"}


def hexstr(text):
    """the words of a string as the assembler stores it: a line feed in the
    source is CR LF"""
    return "".join("%04X" % ord(ch) for ch in text.replace("\n", "\r\n"))


class Model:
    def __init__(self, c, texts, release=True, base=False):
        self.c, self.texts, self.release, self.base = c, texts, release, base
        self.out = []
        self.io = 0
        self.kb = 0                          # keys held now, high active
        self.pressed, self.newk = c["held"], c["newk"]
        self.sd = 0
        self.ldf, self.mnt = list(c["ldf"]), list(c["mnt"])
        self.dev = 1
        self.keyread = 0
        self.pre = c["pre"]                  # HM_PRESELECT
        self.slots = {k: (v, 1) for k, v in OLDNAMES.items()}
        for _, m in c["keys"]:
            assert not m & (KEY["UP"] | KEY["DOWN"]), "the model has no key repeat"

    def emit(self, line):
        self.out.append(line)

    def keys_at(self, call):
        k = 0
        for at, mask in self.c["keys"]:
            if at <= call:
                k = mask
        return k

    def handle_io(self):
        self.io += 1
        self.kb = self.keys_at(self.io)
        if self.io == self.c["sdc"]:
            self.sd = 1
        self.emit("IO %04X" % self.io)

    def dirty(self):
        return any(f <= self.io < u for f, u in self.c["dirty"])

    def drive_dirty(self, d):
        f, u = self.c["dirty"][d]
        return f <= self.io < u

    def scan(self):
        self.newk |= ~self.pressed & self.kb & 0xFFFF
        self.pressed = self.kb

    def getkey(self):
        if not self.newk:
            return 0
        b = self.newk & -self.newk
        self.newk &= ~b
        return b

    def print_text(self, text):
        self.emit("PRINT " + hexstr(text))

    def warn_wait(self, text):
        """WARN$WAIT: True if everything was saved, False if the user left"""
        self.newk, self.keyread = 0, 1
        self.emit("OSM_OFF")                                  # WARN$OPEN
        self.emit("FRAME")
        self.print_text(text)                                 # the title line in the title color
        first, last = WARN_Y_TITLE * DX + 1, WARN_Y_TITLE * DX + DX - 2
        self.emit("ATTR %04X 0000 %04X %04X %04X %04X %04X"
                  % (VRAM_ATTR, last - first + 1, first, last, COL_TTLE, COL_TTLE))
        self.emit("OSM_M_ON")
        while True:
            self.handle_io()
            if not self.dirty():
                ok = True
                break
            self.scan()
            if self.getkey() in LEAVE:
                ok = False
                break
        self.scan()                                           # _WARN_KEYS_DONE
        self.newk = 0
        self.emit("OSM_OFF")
        return ok

    def finish(self):
        if self.c["direct"]:
            self.emit("OSM_OFF")
        else:
            self.emit("SHOW")
            self.emit("OSM_ON")
        self.emit("MNT_ST_SET")

    def back_to_menu(self, mode, cid):
        """_HM_SDMOUNTED2E: like Run/Stop in the file browser"""
        self.emit("OSM_OFF")
        if mode == 1:
            self.emit("OPTM_SET %04X %04X" % (40 + cid, self.ldf[cid]))
        else:
            self.emit("OPTM_SET %04X %04X" % (10 + cid, self.mnt[cid]))
        self.finish()

    def load(self, mode, cid, name):
        own = ("VD%d" if mode == 0 else "RM%d") % cid
        if mode == 0:
            for h in ("SCR", own):
                self.emit("FOPEN %s %s" % (h, name))
                self.emit("PREP %s %04X %04X" % (h, CTX[0], CTX_DATA))
        else:
            self.emit("FOPEN %s %s" % (own, name))
            self.emit("PREP %s %04X %04X" % (own, CTX[1], CTX_DATA))
            self.emit("CSRW %04X %04X %04X" % (CRTROM_MAN_DEV[cid], CSR_STATUS, CSR_LDNG))
        self.emit("PRINTXY 0002 %04X" % (DY - 1))
        self.emit("GOTOXY 0003 %04X" % (DY - 1))
        if mode == 0:
            self.emit("LOG LOADOK")
        else:
            self.emit("LOG ROMOK")
            self.emit("PARSE %04X %04X %s" % (CRTROM_MAN_DEV[cid], cid, own))
            self.ldf[cid] = 1
        self.slots[(mode, cid)] = (name, 0)
        self.emit("OSM_OFF")
        if mode == 0:
            self.emit("STROBE %04X %04X 0000 0000 %04X" % (cid, FILES[name], TYPE_D64))
            self.mnt[cid] = 1
            self.emit("LOG MOUNT %04X" % cid)
        else:
            self.emit("OPTM_SET %04X 0001" % (40 + cid))
            self.emit("GK_MNT %04X" % self.c["direct"])
        self.finish()

    def handle_mounting(self):
        c = self.c
        mode, cid = c["mode"], c["id"]
        script = list(c["script"])
        if mode == 0 and self.mnt[cid]:
            if self.drive_dirty(cid):                         # _HM_MOUNTED: still saving
                self.emit("OPTM_SET %04X 0001" % (10 + cid))
                self.finish()
                return
            self.emit("OPTM_SET %04X 0001" % (10 + cid))      # stays selected, browse
        self.emit("OSM_OFF")                                  # _HM_START_MOUNT
        self.emit("FRAME")
        self.emit("GOTOXY 0001 0001")
        self.emit("OSM_M_ON")
        while True:                                           # _HM_SDMOUNTED2
            if self.pre is not None:                          # _HM_PRESEL: no file browser, once
                name, self.pre = self.pre, None
            else:
                self.keyread = 1
                self.pressed, self.newk = c["held"], c["newk"]   # as the file browser leaves them
                assert script, "case %r: the file browser is called once more than the script has entries" \
                    % c["note"]
                name = script.pop(0)
                if name is RUNSTOP:
                    self.emit("SELECT RUNSTOP")
                    self.back_to_menu(mode, cid)
                    return
                self.emit("SELECT " + name)
            self.emit("LOG FILE " + name)
            if mode == 1 and not self.base:
                self.handle_io()
                if self.dirty():
                    if self.release:
                        if not self.warn_wait(self.texts["WRN_WAIT_LOAD"]):
                            self.back_to_menu(mode, cid)
                            return
                        self.emit("FRAME")
                        self.emit("OSM_M_ON")
                    else:
                        while True:
                            self.handle_io()
                            if not self.dirty():
                                break
                if self.sd:                                   # _HM_SDCHANGED
                    self.emit("LOG SD CARD CHANGED")
                    self.dev = 0
                    self.emit("FB_RE_INIT")
                    self.sd = 0
                    self.emit("SDMOUNT")
                    self.dev = 1
                    continue
            self.load(mode, cid, name)
            return

    def f9(self):
        """the wait of WARN_PRE: VD_ANY_DIRTY without HANDLE_IO before"""
        if not self.dirty():
            self.emit("WRNP GO 0000")
            return
        if self.warn_wait(self.texts["WRN_WAIT"]):
            self.emit("WRNP GO 0001")
        else:
            self.emit("WRNP CANCEL")

    def run(self, n):
        c = self.c
        self.emit("CASE %04X %04X %04X %04X" % (n, c["kind"], c["mode"], c["id"]))
        if c["kind"] == F9:
            self.f9()
        else:
            self.handle_mounting()
            self.emit("REGS %04X %04X %04X B11B C12C SP 0000 BANK 0000" % (c["id"], KEY_SELECT, c["mode"]))
        self.emit("IOCOUNT %04X" % self.io)
        self.emit("STATE " + " ".join("%04X" % v for v in self.ldf + self.mnt + [self.sd, self.dev, self.pressed,
                                                                                  self.newk, self.keyread,
                                                                                  int(self.pre is not None)]))
        self.scan()                                           # what the menu reads next
        self.emit("AFTER %04X" % self.getkey())
        for i, k in enumerate([(0, 0), (0, 1), (1, 0), (1, 1)]):
            name, flag = self.slots[k]
            self.emit("SLOT %04X %s %04X" % (i, name, flag))
        return self.out


def model(cases, texts, release):
    out = ["== BEGIN =="]
    for n, c in cases:
        out += Model(c, texts, release).run(n)
    out.append("DONE")
    return out


# ---------------------------------------------------------------------------
# Assemble, run, compare
# ---------------------------------------------------------------------------
def run(code, work, name, cases, release):
    src = os.path.join(work, name + ".asm")
    open(src, "w").write(testbed(code, work, cases, release))
    for ext in (".out", ".rom"):
        if os.path.exists(os.path.join(work, name + ext)):
            os.remove(os.path.join(work, name + ext))
    r = subprocess.run([ASM, name + ".asm"], cwd=work, capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, QNICE_ASM_NO_ROM="1"))
    out = os.path.join(work, name + ".out")
    if r.returncode != 0 or not os.path.exists(out) or "rror" in r.stdout:
        return None, "assembly failed: " + (r.stdout + r.stderr)[-1500:]
    try:
        r = subprocess.run([EMU, "-b", "0x8000", MON, out], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60, errors="replace")
    except subprocess.TimeoutExpired:
        return None, "emulator timeout"
    lines = [l.rstrip() for l in r.stdout.replace("\r", "").split("\n") if l.strip()]
    if "== BEGIN ==" in lines:
        lines = lines[lines.index("== BEGIN =="):]
    if "DONE" in lines:
        lines = lines[:lines.index("DONE") + 1]
    open(os.path.join(work, name + ".trace"), "w").write("\n".join(lines) + "\n")
    return lines, ""


def compare(got, exp):
    """None if equal, else a short description of the first difference."""
    if got is None:
        return "no output"
    cs = "?"
    for i in range(max(len(got), len(exp))):
        g = got[i] if i < len(got) else "<missing>"
        e = exp[i] if i < len(exp) else "<missing>"
        if e.startswith("CASE"):
            cs = e
        if g.upper() != e.upper():
            return "%s: expected %r, got %r" % (cs, e[:90], g[:90])
    return None


def by_case(lines):
    """{case number: lines of the case without the IO lines and the IO count}"""
    out, cur = {}, None
    for l in lines or []:
        if l.startswith("CASE"):
            cur = int(l.split()[1], 16)
            out[cur] = []
        if cur is not None and not re.match(r"^(IO|IOCOUNT) ", l) and l != "DONE":
            out[cur].append(l)
    return out


def io_lines(lines, n):
    """the IO lines of case n"""
    out, cur = [], None
    for l in lines or []:
        if l.startswith("CASE"):
            cur = int(l.split()[1], 16)
        elif cur == n and l.startswith("IO "):
            out.append(l)
    return out


def compare_base(new, base, cases):
    """F2, F8: the cases marked base give the base trace, apart from the one
    call of HANDLE_IO before a CRT/ROM (no call at all for a disk image)"""
    a, b = by_case(new), by_case(base)
    for n, c in cases:
        if not c["base"]:
            continue
        if n not in a or n not in b:
            return "case %d: missing in the trace of %s" % (n, "today" if n not in a else "BASE")
        if a[n] != b[n]:
            for x, y in zip(a[n] + ["<end>"], b[n] + ["<end>"]):
                if x != y:
                    return "case %d (%s) differs from BASE: %r instead of %r" % (n, c["note"], x[:80], y[:80])
        first = c["pre"] if c["pre"] is not None else (c["script"] or [RUNSTOP])[0]
        want = ["IO 0001"] if c["mode"] == 1 and first is not RUNSTOP else []
        if io_lines(new, n) != want:
            return "case %d (%s): calls of HANDLE_IO %s instead of %s" % (n, c["note"], io_lines(new, n), want)
    return None


# ---------------------------------------------------------------------------
# Static checks of the text of the new window
# ---------------------------------------------------------------------------
def static_checks(code, errors):
    texts = window_texts(code)
    if texts["WRN_WAIT_LOAD"] != WRN_WAIT_LOAD_SPEC:
        errors.append("WRN_WAIT_LOAD differs from the text of the specification")
    lines = texts["WRN_WAIT_LOAD"].split("\n")
    if lines[0] != "" or lines[1] != " Please wait":
        errors.append("WRN_WAIT_LOAD: the title is not in line 2 of the window")
    if len(lines) > 17:
        errors.append("WRN_WAIT_LOAD: the text reaches below line 17 of the window")
    for l in lines:
        if len(l) > 42 or (l and not l.startswith(" ")):
            errors.append("WRN_WAIT_LOAD: the line %r touches the frame" % l)
    m = re.search(r";STRROM_BEGIN(.*);STRROM_END", code["warn"], re.S)
    if not m or not re.search(r"^WRN_WAIT_LOAD\s", m.group(1), re.M):
        errors.append("WRN_WAIT_LOAD is not in the string ROM part of warnings.asm")


# ---------------------------------------------------------------------------
# Static check: no HANDLE_IO from the end of the wait to the reset
# ---------------------------------------------------------------------------
# Routines that the check has to reach, or it does not look where the reset
# happens: the status "loading" of a .prg (LOAD_IMAGE), the poll of the parser
# of a .crt (HANDLE_CRTROM_M), and what lies in between
MUST_REACH = ("FRAME_FULLSCR", "SCR$OSM_M_ON", "LOAD_IMAGE", "PREP_LOAD_IMAGE", "HANDLE_CRTROM_M",
              "CRTROM_CSR_R", "CRTROM_CSR_W", "SCR$PRINTSTR")


def preprocessed():
    """the release firmware after the C preprocessor, as bankdepth_test.py
    reads it"""
    sys.path.insert(0, HERE)
    import bankdepth_test
    pp, _ = bankdepth_test.preprocess(REPO)
    return pp


def no_io_after_wait(pp):
    """(errors, number of reachable routines): HANDLE_IO must not be reachable
    from the instructions of HANDLE_MOUNTING behind its call of WARN$WAIT up to
    and including its call of LOAD_IMAGE. Branches to labels of
    HANDLE_MOUNTING leave this stretch (the user left the window, a new SD
    card) and are not followed: they load nothing."""
    sys.path.insert(0, HERE)
    import bankdepth_test as bd
    items, labels, equs, _ = bd.parse(pp)
    for n in ("HANDLE_MOUNTING", "LOAD_IMAGE", "HANDLE_IO"):
        if n not in labels:
            return ["%s not found in the preprocessed firmware" % n], 0
    hm, li = labels["HANDLE_MOUNTING"], labels["LOAD_IMAGE"]
    calls = lambda name: [i for i in range(hm, li)                                 # noqa: E731
                          if items[i].mnem == "RSUB" and items[i].ops[:1] == [name]]
    waits, loads = calls("WARN$WAIT"), calls("LOAD_IMAGE")
    if len(waits) != 1 or len(loads) != 1 or loads[0] < waits[0]:
        return ["HANDLE_MOUNTING: expected one call of WARN$WAIT and one of LOAD_IMAGE behind it, found %d and %d"
                % (len(waits), len(loads))], 0
    local = {n for n, i in labels.items() if hm <= i < li}
    an = bd.Analyzer(items, labels, equs)
    parent, todo = {}, []
    for i in range(waits[0] + 1, loads[0] + 1):
        it = items[i]
        if it.mnem in ("RSUB", "ASUB", "RBRA", "ABRA") and it.ops and it.ops[0] in labels and \
                it.ops[0] not in local:
            k = an.summary(an.collapse(it.ops[0])).key
            if k not in parent:
                parent[k] = (None, it)
                todo.append(k)
    while todo:
        k = todo.pop()
        for it, ck, _, _ in an.memo[k].calls:
            if ck not in parent:
                parent[ck] = (k, it)
                todo.append(ck)
    names = {k[0] for k in parent}
    errors = []
    for k in parent:
        for it, why in an.memo[k].cut:
            errors.append("the call graph is not complete: %s, %s (%s)" % (k[0], why, it.where()))
    for n in MUST_REACH:
        if n not in names:
            errors.append("the check does not reach %s: the code changed, check what it covers" % n)
    for k in parent:
        if k[0] == "HANDLE_IO":
            chain, c = [], k
            while c is not None:
                up, it = parent[c]
                chain.append("%s (%s)" % (c[0], it.where()))
                c = up
            errors.append("HANDLE_IO is reachable between the end of the wait and the reset: "
                          + " < ".join(chain))
    return errors, len(names)


def insert_before(label, line):
    """static mutant: the preprocessed firmware with line inserted before the
    instruction of label (the preprocessor leaves single blanks)"""
    def mutate(pp):
        rx = re.compile(r"^%s (.*)$" % re.escape(label), re.M)
        if len(rx.findall(pp)) != 1:
            return None
        return rx.sub(lambda m: "%s %s\n %s" % (label, line, m.group(1)), pp)
    return mutate


STATIC_MUTANTS = [
    ("crt_parser_poll_calls_handle_io", insert_before("_HNDLCRTROM_1", "RSUB HANDLE_IO, 1")),
    ("prep_load_image_calls_handle_io", insert_before("PREP_LOAD_IMAGE", "RSUB HANDLE_IO, 1")),
    ("frame_fullscr_calls_handle_io", insert_before("FRAME_FULLSCR", "RSUB HANDLE_IO, 1")),
    ("copy_loop_calls_handle_io", insert_before("_LI_FREAD_NXTB", "RSUB HANDLE_IO, 1")),
]


def window_texts(code):
    """the texts of the windows in the source of today"""
    return {"WRN_WAIT_LOAD": asm_string(code["warn"], "WRN_WAIT_LOAD"),
            "WRN_WAIT": asm_string(code["warn"], "WRN_WAIT")}


def expected_texts():
    """the texts that the windows have to show: WRN_WAIT_LOAD of the
    specification, WRN_WAIT of the base commit"""
    return {"WRN_WAIT_LOAD": WRN_WAIT_LOAD_SPEC, "WRN_WAIT": asm_string(source(WARN, BASE), "WRN_WAIT")}


# ---------------------------------------------------------------------------
# Mutants: each must make a comparison fail
# ---------------------------------------------------------------------------
def replace(part, *pairs):
    def mutate(code):
        text = code[part]
        for old, new in pairs:
            if text.count(old) != 1:
                return None
            text = text.replace(old, new)
        return dict(code, **{part: text})
    return mutate


def remove_block(code):
    """the whole wait removed: from the mode check up to the SD card check"""
    hm, n = re.subn(r"\n[ \t]+; A CRT/ROM resets the core when it is loaded.*?(?=\n[ \t]+; load the disk image)",
                    "\n", code["hm"], flags=re.S)
    return dict(code, hm=hm) if n == 1 else None


I = "\n" + " " * 16      # a new line of code, indented like shell.asm

MUTANTS = [
    ("wait_removed", remove_block),
    ("dirty_branch_inverted", replace("hm", ("RBRA    _HM_SDMOUNTED3S, !C     ; everything is saved",
                                             "RBRA    _HM_SDMOUNTED3S, C"))),
    ("first_handle_io_removed", replace("hm", ("RSUB    HANDLE_IO, 1            ; a write that a drive has..",
                                               "MOVE    R0, R0"))),
    ("wrong_text", replace("hm", ("MOVE    WRN_WAIT_LOAD, R8", "MOVE    WRN_WAIT, R8"))),
    ("no_text", replace("hm", ("MOVE    WRN_WAIT_LOAD, R8", "MOVE    R0, R0"))),
    ("leave_loads_anyway", replace("hm", ("RBRA    _HM_SDMOUNTED2E, !C     ; user left: like Run/Stop",
                                          "RBRA    _HM_SDMOUNTED3S, !C"))),
    ("leave_skips_menu_line", replace("hm", ("RBRA    _HM_SDMOUNTED2E, !C     ; user left: like Run/Stop",
                                             "RBRA    _HM_SDMOUNTED7, !C"))),
    ("leave_skips_redraw", replace("hm", ("RBRA    _HM_SDMOUNTED2E, !C     ; user left: like Run/Stop",
                                          "RBRA    _HM_RET, !C"))),
    ("leave_ignored", replace("hm", ("RBRA    _HM_SDMOUNTED2E, !C     ; user left: like Run/Stop", "MOVE    R0, R0"))),
    ("frame_removed", replace("hm", ("RSUB    FRAME_FULLSCR, 1        ; empty window for the..", "MOVE    R0, R0"))),
    ("osm_m_on_removed", replace("hm", ("RSUB    SCR$OSM_M_ON, 1         ; ..progress bar", "MOVE    R0, R0"))),
    ("sd_check_removed", replace("hm", ("MOVE    SD_CHANGED, R8" + I + "CMP     1, @R8" + I
                                        + "RBRA    _HM_SDCHANGED, Z", "MOVE    R0, R0"))),
    ("sd_check_inverted", replace("hm", ("CMP     1, @R8" + I + "RBRA    _HM_SDCHANGED, Z",
                                         "CMP     1, @R8" + I + "RBRA    _HM_SDCHANGED, !Z"))),
    ("sd_check_only_after_wait", replace("hm", ("RBRA    _HM_SDMOUNTED3S, !C     ; everything is saved",
                                                "RBRA    _HM_SDMOUNTED3L, !C"))),
    ("mode_check_removed", replace("hm", ("CMP     1, R5                   ; CRT/ROM mode?" + I
                                          + "RBRA    _HM_SDMOUNTED3L, !Z     ; no: virtual drive", "MOVE    R0, R0"))),
    ("mode_check_inverted", replace("hm", ("RBRA    _HM_SDMOUNTED3L, !Z     ; no: virtual drive",
                                           "RBRA    _HM_SDMOUNTED3L, Z"))),
    ("handle_io_after_wait", replace("hm", ("RSUB    SCR$OSM_M_ON, 1         ; ..progress bar",
                                            "RSUB    SCR$OSM_M_ON, 1" + I + "RSUB    HANDLE_IO, 1"))),
    ("handle_io_before_load", replace("hm", ("_HM_SDMOUNTED3L MOVE    SP, R6",
                                             "_HM_SDMOUNTED3L RSUB    HANDLE_IO, 1" + I + "MOVE    SP, R6"))),
    ("handle_io_in_load_image", replace("li", ("MOVE    CRTROM_CSR_ST_LDNG, R10",
                                               "MOVE    CRTROM_CSR_ST_LDNG, R10" + I + "RSUB    HANDLE_IO, 1"))),
    ("norel_no_handle_io_in_loop", replace("hm", ("_HM_SDMOUNTED3W RSUB    HANDLE_IO, 1",
                                                  "_HM_SDMOUNTED3W MOVE    R0, R0"))),
    ("norel_loop_inverted", replace("hm", ("RBRA    _HM_SDMOUNTED3W, C", "RBRA    _HM_SDMOUNTED3W, !C"))),
    ("norel_no_loop", replace("hm", ("RBRA    _HM_SDMOUNTED3W, C", "MOVE    R0, R0"))),
    ("warn_wait_ignores_r8", replace("warn", ("RSUB    SCR$PRINTSTR, 1         ; R8: text of the window",
                                              "MOVE    WRN_WAIT, R8" + I + "RSUB    SCR$PRINTSTR, 1"))),
    ("warn_wait_no_text", replace("warn", ("RSUB    SCR$PRINTSTR, 1         ; R8: text of the window",
                                           "MOVE    R0, R0"))),
    ("warn_pre_wrong_text", replace("wpre", ("MOVE    WRN_WAIT, R8", "MOVE    WRN_WAIT_LOAD, R8"))),
    ("warn_pre_no_text", replace("wpre", ("MOVE    WRN_WAIT, R8", "MOVE    R0, R0"))),
    ("first_handle_io_after_check", replace("hm", ("RSUB    HANDLE_IO, 1            ; a write that a drive has.." + I
                                                   + "RSUB    VD_ANY_DIRTY, 1         ; ..handed in counts, too",
                                                   "RSUB    VD_ANY_DIRTY, 1" + I + "RSUB    HANDLE_IO, 1"))),
    ("keys_init_keeps_new_keys", replace("warn", ("_WARN_KEYS_INIT INCRB" + I + "MOVE    KEYB_NEWKEYS, R0" + I
                                                  + "MOVE    0, @R0", "_WARN_KEYS_INIT INCRB"))),
    ("title_not_colored", replace("warn", ("MOVE    M2M$SA_COL_TTLE, R11", "MOVE    M2M$SA_COL_STD, R11"))),
    ("leave_keys_not_done", replace("warn", ("RBRA    _WARNW_LOOP, !C\n\n" + " " * 16 + "RSUB    _WARN_KEYS_DONE, 1",
                                             "RBRA    _WARNW_LOOP, !C\n"))),
    ("saved_keys_not_done", replace("warn", ("_WARNW_DONE     RSUB    _WARN_KEYS_DONE, 1",
                                             "_WARNW_DONE     MOVE    R0, R0"))),
    ("text_changed", replace("warn", ('" Loading this file resets the C64, but a\\n"',
                                      '" Loading this file resets the C64 but a\\n"'))),
    # the preselected name is used up only behind the wait: a new SD card would load it by name
    ("preselect_used_up_after_wait", replace("hm", ("_HM_PRESEL      XOR     @R9, @R9",
                                                    "_HM_PRESEL      MOVE    R9, R9"),
                                             ("_HM_SDMOUNTED3L MOVE    SP, R6",
                                              "_HM_SDMOUNTED3L MOVE    HM_PRESELECT, R6" + I + "MOVE    0, @R6" + I
                                              + "MOVE    SP, R6"))),
    # a preselected file is loaded without the wait (R6 is free from _HM_PRESEL to _HM_SDMOUNTED3L)
    ("no_wait_when_preselected", replace("hm", ("_HM_PRESEL      XOR     @R9, @R9",
                                                "_HM_PRESEL      XOR     @R9, @R9" + I + "MOVE    0xFFFF, R6"),
                                         ("RBRA    _HM_SDMOUNTED3L, !Z     ; no: virtual drive",
                                          "RBRA    _HM_SDMOUNTED3L, !Z     ; no: virtual drive" + I
                                          + "CMP     0xFFFF, R6" + I + "RBRA    _HM_SDMOUNTED3L, Z"))),
]


def run_all(code, work, texts, base_lines, tag):
    """Runs both testbeds of today; returns a list of failures."""
    fails = []
    rel = list(enumerate(CASES_RELEASE))
    norel = [(100 + n, c) for n, c in enumerate(CASES_NOREL)]
    for name, cases, release in (("lw_rel", rel, True), ("lw_norel", norel, False)):
        got, err = run(code, work, "%s_%s" % (name, tag), cases, release)
        diff = compare(got, model(cases, texts, release))
        if diff:
            fails.append("%s: %s %s" % (name, diff, err))
        bdiff = compare_base(got, base_lines[name], cases)
        if bdiff:
            fails.append("%s against BASE: %s" % (name, bdiff))
    return fails


def main():
    keep = "--keep" in sys.argv
    verbose = "-v" in sys.argv
    for tool in (ASM, EMU, MON):
        if not os.path.exists(tool):
            fail_setup("missing %s (see README.md: build the QNICE toolchain first)" % tool)
    work = tempfile.mkdtemp(prefix="load_wait_test.")
    fails = 0
    try:
        code = real_code()
        texts = expected_texts()
        errors = []
        static_checks(code, errors)
        for e in errors:
            print("FAIL: " + e)
        fails += len(errors)
        if not errors:
            print("PASS: static checks of WRN_WAIT_LOAD (text of the specification, layout, string ROM)")
        pp = preprocessed()
        errors, nreach = no_io_after_wait(pp)
        for e in errors:
            print("FAIL: " + e)
        fails += len(errors)
        if not errors:
            print("PASS: no HANDLE_IO from the end of the wait to the reset (%d routines reachable)" % nreach)

        # the base firmware through the same testbeds (model of today not used)
        bcode = real_code(BASE)
        base_lines = {}
        for name, cases, release in (("lw_rel", list(enumerate(CASES_RELEASE)), True),
                                     ("lw_norel", [(100 + n, c) for n, c in enumerate(CASES_NOREL)], False)):
            bcases = [(n, c) for n, c in cases if c["base"]]
            got, err = run(bcode, work, name + "_base", bcases, release)
            if got is None or got[-1:] != ["DONE"]:
                fail_setup("the base firmware does not run in the testbed: %s %s" % (err, (got or [])[-3:]))
            base_lines[name] = got

        res = run_all(code, work, texts, base_lines, "real")
        for f in res:
            print("FAIL: real code: " + f)
        fails += len(res)
        if not res:
            print("PASS: real code, %d cases with RELEASE, %d without, %d compared with BASE %s"
                  % (len(CASES_RELEASE), len(CASES_NOREL),
                     sum(c["base"] for c in CASES_RELEASE + CASES_NOREL), BASE))
        if verbose:
            for name in ("lw_rel_real", "lw_norel_real"):
                print(open(os.path.join(work, name + ".trace")).read())

        if "--no-mutants" not in sys.argv:
            for name, mutate in MUTANTS:
                mcode = mutate(code)
                if mcode is None:
                    print("FAIL: mutant %s: its pattern is not found exactly once: adapt the mutant" % name)
                    fails += 1
                    continue
                if name == "text_changed":
                    errs = []
                    static_checks(mcode, errs)
                    res = errs
                else:
                    res = run_all(mcode, work, texts, base_lines, "mut")
                if any("assembly failed" in r for r in res):
                    print("FAIL: mutant %s does not assemble: %s" % (name, res[0][:300]))
                    fails += 1
                elif res:
                    print("PASS: mutant %-28s caught (%s)" % (name, res[0][:100]))
                else:
                    print("FAIL: mutant %s not caught" % name)
                    fails += 1
            for name, mutate in STATIC_MUTANTS:
                mpp = mutate(pp)
                if mpp is None:
                    print("FAIL: static mutant %s: its pattern is not found exactly once: adapt the mutant" % name)
                    fails += 1
                    continue
                res = [e for e in no_io_after_wait(mpp)[0] if e.startswith("HANDLE_IO is reachable")]
                if res:
                    print("PASS: mutant %-28s caught (%s)" % (name, res[0][:100]))
                else:
                    print("FAIL: static mutant %s not caught" % name)
                    fails += 1
    finally:
        if keep:
            print("work folder: " + work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    print("RESULT: PASS" if fails == 0 else "RESULT: FAIL (%d)" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
