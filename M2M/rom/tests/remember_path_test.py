#!/usr/bin/env python3
"""
Headless test of the path of the active folder of the remembered files
(GitHub issue #32), see doc/developers/menu.md, section "Remembered files".

The file browser knows no path: SELECT_FILE changes the folder of HANDLE_DEV
step by step (DIRBROWSE_READ with the start path of config.vhd, with "/"
after a failure, with the name of a subfolder or with ".."), and VD_NEXT_DISK
jumps into the folder of a disk image by its start cluster. remember.asm
follows every change (RMB$CD_PATH, RMB$ROOT, RMB$NXT_DIR) and builds the
record of a mounted file from that path (RMB$NOTE).

The script cuts the real code out of the sources on every run:

  * selectfile.asm (SELECT_FILE, FB_INIT, FB_RE_INIT, SHOW_DIR, SELECT_LINE)
    with its hooks at _S_CD_AND_READ and _S_ERR_PNF
  * dirbrowse.asm and llist.asm (included as they are)
  * the release part of remember.asm
  * VD_NEXT_DISK of vdrives.asm with its hook at _VDNX_READ

and runs it in the QNICE emulator with the real FAT32 library of the Monitor
on FAT32 images (option -a of the emulator, next_disk_test.Image) with nested
folders, long names, names of exactly the lengths around the limit of 255
characters, and names with a character below 0x20 and one above 0x7F (the
FAT32 library keeps the low byte of each UTF-16 unit of a long name: U+0105
becomes 0x05 and U+00E4 becomes 0xE4). The keys of the file browser come
from a script, a stub of HANDLE_MOUNTING mounts like the real one (it opens
the file with the handle of the drive, calls RMB$NOTE and fills VD_NXT_INFO).

An independent Python model computes the list of every folder, the record
after every mount, the path of the folder and its state (exact, too long with
the number of levels, unknown) after every step and the next disk image. After
every mount the testbed opens the record as an absolute path with f32_fopen
and compares the start cluster with the mounted file: the path round-trips
through the same conversion of the FAT32 library.

A second build replaces RMB$CD_PATH by a RET: the file browser must return
the same registers, SP, list, browser stack and active folder in every step,
so the path code changes nothing in the browser. Then mutants of the path
code and of the hooks; each must be caught.

Usage:  python3 remember_path_test.py [--keep] [--no-mutants]
Needs:  the QNICE assembler, emulator and monitor.out, see README.md.

done by sy2002 in 2026 and licensed under GPL v3
"""

import concurrent.futures
import functools
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import warnings_test as W           # noqa: E402  (registers in RAM, extraction, mutants)
import next_disk_test as ND         # noqa: E402  (FAT32 image with long file names)

ROM = W.ROM
SELECTFILE = os.path.join(ROM, "selectfile.asm")
REMEMBER = os.path.join(ROM, "remember.asm")
STRINGS = os.path.join(ROM, "strings.asm")
DIRBROWSE = os.path.join(ROM, "dirbrowse.asm")
DIRBROWSE_VARS = os.path.join(ROM, "dirbrowse_vars.asm")
REMEMBER_VARS = os.path.join(ROM, "remember_vars.asm")

MAXLEN = 255                        # characters of a path (RMB_PATH_SIZE - 1)
# the stack of the file browser as START_SHELL reserves it
B_STACK_SIZE = int(re.search(r"^B_STACK_SIZE\s+\.EQU\s+(\d+)",
                             open(os.path.join(W.COREDIR, "m2m-rom.asm")).read(), re.M).group(1))
F, D = ND.F, ND.D

# Names around the limit, built from nested folders of about 60 characters:
# "/c64/L1/L2/L3" has 187 characters, L4 makes a folder of exactly 255, L4B
# one of 256; in L3 the files F67 and F68 make records of exactly 255 and 256
# characters.
def _name(stem, n, ext=""):
    s = stem + " " + "x" * n
    return s[:n - len(ext)] + ext


L1 = _name("First level folder with a long name", 60)
L2 = _name("Second level folder with a long name", 60)
L3 = _name("Third level folder with a long name", 60)
L4 = _name("Fourth level: the path has exactly 255", 67)
L4B = _name("Fourth level: the path has 256 characters", 68)
F67 = _name("File with a record of 255 characters", 67, ".d64")
F68 = _name("File with a record of 256 characters", 68, ".d64")
SPECIAL_DIR = "Disks \u0105 and \u00e4"            # 0x05 and 0xE4 on the card
SPECIAL_FILE = "Game \u0105\u00e4 Side 1.d64"
assert len("/c64/%s/%s/%s" % (L1, L2, L3)) == 187
assert len("/c64/%s/%s/%s/%s" % (L1, L2, L3, L4)) == MAXLEN
assert len("/c64/%s/%s/%s/%s" % (L1, L2, L3, L4B)) == MAXLEN + 1
assert len("/c64/%s/%s/%s/%s" % (L1, L2, L3, F67)) == MAXLEN

TREE1 = [
    F("ROOT.D64"),
    D("c64", [
        F("top.d64"),
        D("Games", [
            F("Adventure Disk 1.d64"),
            F("Adventure Disk 2.d64"),
            D(SPECIAL_DIR, [F(SPECIAL_FILE), F("Plain.d64")]),
            D("Deeper Folder With A Long Name", [
                D("Even Deeper Folder", [F("deep.d64"), F("deeper.d81")]),
            ]),
        ]),
        D(L1, [D(L2, [D(L3, [
            F(F67), F(F68),
            D(L4, [F("a.d64"), D("Sub", [F("b.d64"), F("b2.d64"), D("Sub2", [F("c.d64")])])]),
            D(L4B, [F("d.d64")]),
        ])])]),
    ]),
]
TREE2 = [                           # no /c64: the browser starts in the root
    F("Top.d64"),
    D("Disks", [F("Inner.d64"), D("More", [F("Last.d64")])]),
]

ST_EXACT, ST_LONG, ST_UNKNOWN = 0, 1, 2


def low(s):
    """A name as the FAT32 library returns it: the low byte of each unit."""
    return "".join(chr(ord(c) & 0xFF) for c in s)


def upper(s):
    """STR$TO_UPPER: only a to z."""
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def _isanum(s):
    return len(s) > 0 and all(c in "\x01\x02" or c.isdigit() for c in s)


def _compare(a, b):
    """_DIRBR_COMPARE on the low bytes: folders first, case insensitive."""
    a, b = upper(a), upper(b)
    if a.startswith("<"):
        a = a.replace("<", "\x01").replace(">", "\x02")
    if b.startswith("<"):
        b = b.replace("<", "\x01").replace(">", "\x02")
    if _isanum(a) and _isanum(b) and len(a) != len(b):
        return -1 if len(a) < len(b) else 1
    return (a > b) - (a < b)


# ---------------------------------------------------------------------------
# The model of the card, of the file browser and of the path
# ---------------------------------------------------------------------------
class Card:
    def __init__(self, root):
        self.root = root
        self.parent = {}
        self._walk(root, None)

    def _walk(self, node, parent):
        self.parent[id(node)] = parent
        for ch in node.get("children", []):
            if ch["dir"]:
                self._walk(ch, node)

    def child(self, node, name):
        for ch in node["children"]:
            if ch["dir"] and upper(low(ch["name"])) == upper(name):
                return ch
        return None

    def cd(self, node, path):
        """f32_cd: the new folder, or None (then the folder stays)."""
        cur = self.root if path.startswith("/") else node
        for seg in [s for s in path.split("/") if s]:
            if seg == ".":
                if cur is self.root:
                    return None
            elif seg == "..":
                if cur is self.root:
                    return None
                cur = self.parent[id(cur)]
            else:
                cur = self.child(cur, seg)
                if cur is None:
                    return None
        return cur

    def listing(self, node):
        """The list of the browser: (data, is_dir, node)."""
        items = []
        if node is not self.root:
            items.append(("<..>", True, self.parent[id(node)]))
        for ch in node["children"]:
            data = "<%s>" % low(ch["name"]) if ch["dir"] else low(ch["name"])
            items.append((data, ch["dir"], ch))
        return sorted(items, key=functools.cmp_to_key(lambda x, y: _compare(x[0], y[0])))


class PathModel:
    """RMB_FOLDER, RMB_FLD_ST and RMB_FLD_DEEP"""
    def __init__(self):
        self.text, self.st, self.deep = "", ST_UNKNOWN, 0

    def root(self):
        self.text, self.st, self.deep = "", ST_EXACT, 0

    def down(self, name):
        if self.st == ST_LONG:
            self.deep += 1
        elif self.st == ST_EXACT:
            if len(self.text) + 1 + len(name) <= MAXLEN:
                self.text += "/" + name
            else:
                self.st, self.deep = ST_LONG, 1

    def up(self):
        if self.st == ST_LONG:
            self.deep -= 1
            if self.deep == 0:
                self.st = ST_EXACT
        elif self.st == ST_EXACT:
            k = self.text.rfind("/")
            if k >= 0:
                self.text = self.text[:k]

    def cd_path(self, path):
        if path.startswith("/"):
            self.root()
        for seg in [s for s in path.split("/") if s]:
            if seg == ".":
                continue
            if seg == "..":
                self.up()
            else:
                self.down(seg)

    def set_from_record(self, rec):
        self.text, self.st, self.deep = rec[:rec.rfind("/")], ST_EXACT, 0

    def line(self):
        return "@FLD %04X %04X %s" % (self.st, self.deep, hexs(self.text))


def hexs(s):
    return "".join("%02X" % ord(c) for c in s)


# ---------------------------------------------------------------------------
# Sessions: operations of the testbed and their expected output
# ---------------------------------------------------------------------------
KEY = dict(UP=0x0001, DOWN=0x0002, LEFT=0x0004, RIGHT=0x0008, RETURN=0x0010, RUNSTOP=0x0040)


def make_sessions():
    """Two cards. Each operation is (op, args) and is played by the testbed
    and by the model in play()."""
    s1 = [
        ("dirstart", "/c64"),
        ("browse", ["Games", "Adventure Disk 1.d64"]),
        ("browse", [SPECIAL_DIR, SPECIAL_FILE]),           # the browser continues in this folder
        ("browse", ["..", "Deeper Folder With A Long Name", "Even Deeper Folder", "deep.d64"]),
        ("next",),                                          # same folder, the next image
        ("browse", ["..", "..", "..", "<cancel>"]),         # cancel in /c64
        ("next",),                                          # jump by cluster into Even Deeper Folder
        ("browse", ["..", "..", "..", "..", "ROOT.D64"]),  # up to the root
        ("reinit",),
        ("browse", [L1, L2, L3, L4, "a.d64"]),              # folder of exactly 255: record too long
        ("browse", ["Sub", "b.d64"]),                       # too long, one level
        ("browse", ["Sub2", "c.d64"]),                      # too long, two levels
        ("browse", ["..", "..", "a.d64"]),                  # back to exact, record still too long
        ("browse", ["..", F67]),                            # record of exactly 255
        ("browse", [F68]),                                  # record of 256: empty
        ("browse", [L4B, "d.d64"]),                         # folder of 256: too long at once
        ("browse", ["..", "..", "..", "..", "top.d64"]),    # back to exact
        ("browse", [L1, L2, L3, L4, "Sub", "b.d64"]),       # mount from a too long folder
        ("browse", ["..", "..", "..", "..", "..", "Games", "<cancel>"]),
        ("next",),                                          # empty record: the folder is unknown
        ("browse", ["..", "..", "..", "..", "..", "Games", "Adventure Disk 2.d64"]),  # unknown
        ("reinit",),
        ("browse", ["Games", "Adventure Disk 2.d64"]),      # exact again from the start path
        ("dirstart", "//c64//Games/"),
        ("reinit",),
        ("browse", [SPECIAL_DIR, "Plain.d64"]),
        ("dirstart", "/c64/./Games/../Games/" + SPECIAL_DIR),
        ("reinit",),
        ("browse", ["Plain.d64"]),
        ("dirstart", "/c64"),
        ("remount",),
        ("browse", ["Games", "Adventure Disk 1.d64"]),
        ("cdpath", "a/b"),                                  # the path code alone
        ("cdpath", ".."),
        ("cdpath", "./c/./"),
        ("cdpath", "/x//y/../z"),
        ("cdpath", ".."),
        ("cdpath", ".."),
        ("cdpath", ".."),                                   # the root stays the root
        ("cdpath", ""),
        ("cdpath", "/" + "w" * 254),                        # exactly 255
        ("cdpath", "v"),
        ("cdpath", "u/t"),
        ("cdpath", "../.."),
        ("cdpath", ".."),
        ("cdpath", ".."),
        ("setrec", ""),
        ("nxtdir",),                                        # empty record: unknown
        ("cdpath", "k"),
        ("cdpath", ".."),
        ("cdpath", "/k"),
        ("setrec", "/c64/Games/Adventure Disk 2.d64"),
        ("nxtdir",),
        ("setrec", "/ROOT.D64"),
        ("nxtdir",),
        ("root",),
    ]
    s2 = [
        ("dirstart", "/c64"),
        ("browse", ["Disks", "Inner.d64"]),                 # /c64 does not exist: the root
        ("browse", ["More", "Last.d64"]),
        ("reinit",),
        ("browse", ["Top.d64"]),
        ("dirstart", "/c64/missing"),
        ("reinit",),
        ("browse", ["Disks", "More", "Last.d64"]),
    ]
    return [("card1", TREE1, s1), ("card2", TREE2, s2)]


class Player:
    """Plays the operations on the model and writes the assembler table."""
    def __init__(self, tree, ops):
        self.card = Card({"name": "", "dir": True, "children": tree})
        self.ops = ops
        self.path = PathModel()
        self.ad = None                  # active folder of HANDLE_DEV
        self.dir_start = "/c64"
        self.fb_folder = None           # folder of the list of the browser (FB_HEAD)
        self.rec = ""                   # record of slot 0
        self.mounted = None             # mounted file node and its folder
        self.mounted_folder = None
        self.out = []
        self.words = []                 # the table of operations
        self.strings = []               # (label, text)

    def string(self, text):
        label = "TB_S%d" % len(self.strings)
        self.strings.append((label, text))
        return label

    def mount(self, node, name):
        """HANDLE_MOUNTING: the file is opened in the active folder, RMB$NOTE"""
        self.mounted, self.mounted_folder = node, self.ad
        if self.path.st == ST_EXACT and len(self.path.text) + 1 + len(name) <= MAXLEN:
            self.rec = self.path.text + "/" + name
        else:
            self.rec = ""
        self.out.append("@REC " + hexs(self.rec))
        self.out.append(self.path.line())
        self.out.append("@RT %04X" % (1 if self.rec else 0))

    def browse(self, steps):
        """SELECT_FILE: keys for each step, the expected return line"""
        keys = []
        if self.fb_folder is None:              # a new list from the start path
            new = self.card.cd(self.ad, self.dir_start)
            self.path.cd_path(self.dir_start)
            if new is None:                     # not found: the root
                self.path.root()
                new = self.card.root
            self.ad = new
        else:
            self.ad = self.fb_folder
        for step in steps:
            lst = self.card.listing(self.ad)
            keys.append(KEY["LEFT"])            # the first entry, then down
            if step == "<cancel>":
                keys.append(KEY["RUNSTOP"])
                break
            names = [d for d, _, _ in lst]
            want = "<%s>" % low(step) if "<%s>" % low(step) in names else low(step)
            k = names.index(want)
            keys += [KEY["DOWN"]] * k
            keys.append(KEY["RETURN"])
            data, is_dir, node = lst[k]
            if is_dir:
                if data == "<..>":
                    self.path.up()
                else:
                    self.path.down(data[1:-1])
                self.ad = node
            else:
                self.fb_folder = self.ad
                self.out.append("@RET 0000")
                self.mount(node, data)
                return keys
        self.fb_folder = self.ad
        self.out.append("@RET 0002")
        return keys

    def next_disk(self):
        """VD_NEXT_DISK: the next image in the folder of the mounted one"""
        folder = self.mounted_folder
        lst = self.card.listing(folder)
        files = [i for i, (_, d, _) in enumerate(lst) if not d]
        cur = next(i for i in files if lst[i][2] is self.mounted)
        nxt = files[(files.index(cur) + 1) % len(files)]
        if not (self.ad is folder and self.fb_folder is folder):
            # _VDNX_READ: the folder by its cluster, the path from the record
            if self.rec:
                self.path.set_from_record(self.rec)
            else:
                self.path.st = ST_UNKNOWN
        self.ad = folder
        self.fb_folder = folder
        self.mount(lst[nxt][2], lst[nxt][0])
        self.out.append("@NEXT 0000")

    def play(self):
        self.ad = self.card.root                # TB_REMOUNT at the start
        self.path.root()
        self.out.append("@MNT 0000")
        self.out.append(self.path.line())
        for op in self.ops:
            kind = op[0]
            if kind == "dirstart":
                self.dir_start = low(op[1])
                self.words.append("OP_DIRSTART, %s" % self.string(op[1]))
            elif kind == "browse":
                keys = self.browse(op[1])
                label = "TB_K%d" % len(self.strings)
                self.strings.append((label, keys))
                self.words.append("OP_BROWSE, %s" % label)
            elif kind == "next":
                self.next_disk()
                self.words.append("OP_NEXT, 0")
            elif kind == "reinit":
                self.fb_folder = None
                self.words.append("OP_REINIT, 0")
            elif kind == "remount":
                self.fb_folder = None
                self.ad = self.card.root
                self.path.root()
                self.out.append("@MNT 0000")
                self.out.append(self.path.line())
                self.words.append("OP_REMOUNT, 0")
            elif kind == "cdpath":
                self.path.cd_path(low(op[1]))
                self.out.append(self.path.line())
                self.words.append("OP_CDPATH, %s" % self.string(op[1]))
            elif kind == "root":
                self.path.root()
                self.out.append(self.path.line())
                self.words.append("OP_ROOT, 0")
            elif kind == "setrec":
                self.rec = low(op[1])
                self.words.append("OP_SETREC, %s" % self.string(op[1]))
            elif kind == "nxtdir":
                if self.rec:
                    self.path.set_from_record(self.rec)
                else:
                    self.path.st = ST_UNKNOWN
                self.out.append(self.path.line())
                self.words.append("OP_NXTDIR, 0")
        self.words.append("OP_END, 0")
        return self.out


# ---------------------------------------------------------------------------
# The testbed
# ---------------------------------------------------------------------------
TESTBED = r"""
#include "{qsysdef}"
#include "{mondef}"
#include "{msysdef}"
#include "{globals}"

HEAP_SIZE       .EQU    0x2800
TB_HEAP         .EQU    0xB800                  ; fixed: the same lists in every build
B_STACK_SIZE    .EQU    {bstack}
OP_END          .EQU    0
OP_DIRSTART     .EQU    1
OP_BROWSE       .EQU    2
OP_NEXT         .EQU    3
OP_REINIT       .EQU    4
OP_REMOUNT      .EQU    5
OP_CDPATH       .EQU    6
OP_ROOT         .EQU    7
OP_SETREC       .EQU    8
OP_NXTDIR       .EQU    9

                .ORG    0x8000

START           MOVE    S_BEGIN, R8
                SYSCALL(puts, 1)
                MOVE    TB_END, R0              ; the program has to end below
                CMP     TB_HEAP, R0             ; the heap
                RBRA    TB_FITS, N
                MOVE    S_LAYOUT, R8
                RBRA    TB_FAIL_1, 1
TB_FITS
                MOVE    SCR$OSM_M_DX, R0        ; geometry of the window
                MOVE    45, @R0
                MOVE    SCR$OSM_M_DY, R0
                MOVE    33, @R0
                MOVE    SCR$ILX, R0
                MOVE    1, @R0

                ; as START_SHELL, VD_INIT and HANDLE_MOUNTING do it
                MOVE    HANDLE_DEV, R8
                MOVE    0, @R8
                MOVE    SD_CHANGED, R8
                MOVE    0, @R8
                MOVE    FB_LASTCALLER, R8       ; drive 0, mode 0
                MOVE    0, @R8
                RSUB    FB_INIT, 1
                MOVE    FB_HEAP, R8
                MOVE    TB_HEAP, @R8
                MOVE    0, @--SP
                MOVE    0, @--SP
                MOVE    FB_STACK_INIT, R8
                MOVE    SP, @R8
                MOVE    FB_STACK, R8
                MOVE    SP, @R8
                SUB     B_STACK_SIZE, SP
                MOVE    VD_SDGEN, R8
                MOVE    0, @R8
                MOVE    HM_PRESELECT, R8
                MOVE    0, @R8
                MOVE    VD_NXT_INFO, R8
                MOVE    0, @R8++
                MOVE    0, @R8++
                MOVE    0, @R8++
                MOVE    0, @R8
                MOVE    CONFIG_FILE, R8
                MOVE    0, @R8
                RSUB    RMB$INIT, 1
                RSUB    TB_REMOUNT, 1

                MOVE    TB_OPS, R0
TB_LOOP         MOVE    @R0++, R1               ; R1: operation
                MOVE    @R0++, R2               ; R2: argument
                CMP     OP_END, R1
                RBRA    TB_DONE, Z
                CMP     OP_DIRSTART, R1
                RBRA    TB_L1, !Z
                MOVE    R2, R8                  ; the start path of config.vhd
                MOVE    M2M$RAMROM_DATA, R9     ; in the window of the config
                SYSCALL(strcpy, 1)              ; device
                RBRA    TB_LOOP, 1
TB_L1           CMP     OP_BROWSE, R1
                RBRA    TB_L2, !Z
                MOVE    R2, R8
                RSUB    TB_BROWSE, 1
                RBRA    TB_LOOP, 1
TB_L2           CMP     OP_NEXT, R1
                RBRA    TB_L3, !Z
                XOR     R8, R8                  ; drive 0
                RSUB    VD_NEXT_DISK, 1
                MOVE    R8, R3
                MOVE    S_NEXT, R8
                SYSCALL(puts, 1)
                MOVE    R3, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RBRA    TB_LOOP, 1
TB_L3           CMP     OP_REINIT, R1
                RBRA    TB_L4, !Z
                RSUB    FB_RE_INIT, 1
                RBRA    TB_LOOP, 1
TB_L4           CMP     OP_REMOUNT, R1
                RBRA    TB_L5, !Z
                RSUB    TB_REMOUNT, 1
                RBRA    TB_LOOP, 1
TB_L5           CMP     OP_CDPATH, R1
                RBRA    TB_L6, !Z
                MOVE    R2, R9
                RSUB    RMB$CD_PATH, 1
                RSUB    TB_PRFLD, 1
                RBRA    TB_LOOP, 1
TB_L6           CMP     OP_ROOT, R1
                RBRA    TB_L7, !Z
                RSUB    RMB$ROOT, 1
                RSUB    TB_PRFLD, 1
                RBRA    TB_LOOP, 1
TB_L7           CMP     OP_SETREC, R1
                RBRA    TB_L8, !Z
                MOVE    R2, R8
                MOVE    RMB_RECORDS, R9
                SYSCALL(strcpy, 1)
                RBRA    TB_LOOP, 1
TB_L8           CMP     OP_NXTDIR, R1
                RBRA    TB_FAIL, !Z
                XOR     R8, R8
                RSUB    RMB$NXT_DIR, 1
                RSUB    TB_PRFLD, 1
                RBRA    TB_LOOP, 1

TB_FAIL         MOVE    S_BADOP, R8
TB_FAIL_1       SYSCALL(puts, 1)
TB_DONE         MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; mount the SD card again as _HM_SDCHANGED and _HM_SDUNMOUNTED do it
TB_REMOUNT      SYSCALL(enter, 1)
                MOVE    HANDLE_DEV, R8
                MOVE    0, @R8
                RSUB    FB_RE_INIT, 1
                MOVE    SD_CHANGED, R0
                MOVE    0, @R0
                MOVE    1, R9
                SYSCALL(f32_mnt_sd, 1)
                RSUB    RMB$ROOT, 1
                MOVE    VD_SDGEN, R10
                ADD     1, @R10
                MOVE    R9, R0
                MOVE    S_MNT, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RSUB    TB_PRFLD, 1
                SYSCALL(leave, 1)
                RET

; one session of the file browser with the keys at R8
TB_BROWSE       SYSCALL(enter, 1)
                MOVE    TB_KEYP, R0
                MOVE    R8, @R0
                MOVE    SF_CONTEXT, R0          ; as HANDLE_MOUNTING
                MOVE    CTX_MOUNT_DISKIMG, @R0
                MOVE    0xA10A, R10             ; must come back unchanged
                MOVE    0xB11B, R11
                MOVE    0xC12C, R12
                RSUB    SELECT_FILE, 1
                MOVE    R8, R0                  ; R0: name
                MOVE    R9, R1                  ; R1: status
                MOVE    R10, R2
                MOVE    R11, R3
                MOVE    R12, R4
                MOVE    SP, R5
                MOVE    S_RET, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    S_REGS, R8              ; what the browser gives back
                SYSCALL(puts, 1)
                MOVE    R2, R8
                RSUB    PRHEX, 1
                MOVE    R3, R8
                RSUB    PRHEX, 1
                MOVE    R4, R8
                RSUB    PRHEX, 1
                MOVE    R5, R8
                RSUB    PRHEX, 1
                MOVE    FB_HEAD, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    HANDLE_DEV, R8          ; the active folder
                ADD     FAT32$DEV_AD_1STCLUS_LO, R8
                MOVE    @R8++, R9
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    FB_STACK, R6            ; the browser stack, top first
                MOVE    @R6, R6
                MOVE    FB_STACK_INIT, R7
                MOVE    @R7, R7
                ADD     2, R7
TB_BR_STK       CMP     R6, R7
                RBRA    TB_BR_STKE, Z
                MOVE    @R6++, R8
                RSUB    PRHEX, 1
                RBRA    TB_BR_STK, 1
TB_BR_STKE      SYSCALL(crlf, 1)
                CMP     0, R1
                RBRA    TB_BR_RET, !Z
                MOVE    R0, R8
                RSUB    TB_MOUNT, 1
TB_BR_RET       SYSCALL(leave, 1)
                RET

; HANDLE_MOUNTING after a file was chosen: LOAD_IMAGE opens it with the file
; handle of the drive in the active folder, then the hook RMB$NOTE, then the
; folder of the image for VD_NEXT_DISK (VD_NXT_INFO)
TB_MOUNT        SYSCALL(enter, 1)
                MOVE    R8, R2                  ; R2: name of the file
                MOVE    HANDLE_DEV, R8
                MOVE    VD0_FH, R9
                MOVE    R2, R10
                XOR     R11, R11
                SYSCALL(f32_fopen, 1)
                CMP     0, R10
                RBRA    TB_MO_1, Z
                MOVE    S_OPENERR, R8
                SYSCALL(puts, 1)
                MOVE    R10, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
TB_MO_1         XOR     R8, R8                  ; drive 0
                XOR     R9, R9                  ; virtual drive
                MOVE    R2, R10
                RSUB    RMB$NOTE, 1
                MOVE    VD_NXT_INFO, R1
                MOVE    VD_SDGEN, R0
                MOVE    @R0, @R1++
                MOVE    HANDLE_DEV, R0
                ADD     FAT32$DEV_AD_1STCLUS_LO, R0
                MOVE    @R0++, @R1++
                MOVE    @R0, @R1++
                MOVE    FB_STACK, R0
                MOVE    @R0, @R1

                MOVE    S_REC, R8               ; the record
                SYSCALL(puts, 1)
                MOVE    RMB_RECORDS, R8
                RSUB    PRSTR, 1
                SYSCALL(crlf, 1)
                RSUB    TB_PRFLD, 1

                ; round trip: the record opened from the root is the file
                XOR     R8, R8
                MOVE    RMB_RECORDS, R0
                CMP     0, @R0
                RBRA    TB_MO_RT, Z
                MOVE    SP, R1                  ; the stack that f32_fopen
                SUB     1200, R1                ; needs: fill 1200 words..
TB_MO_F         MOVE    0x5A5A, @R1++
                CMP     SP, R1
                RBRA    TB_MO_F, !Z
                MOVE    HANDLE_DEV, R8
                MOVE    TB_FH, R9
                MOVE    R0, R10
                XOR     R11, R11
                SYSCALL(f32_fopen, 1)
                MOVE    SP, R1                  ; ..and find the lowest word
                SUB     1200, R1                ; that it changed
TB_MO_S         CMP     0x5A5A, @R1++
                RBRA    TB_MO_S, Z
                MOVE    SP, R8
                SUB     R1, R8
                ADD     1, R8
                MOVE    R8, R1
                MOVE    S_STK, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                XOR     R8, R8
                CMP     0, R10
                RBRA    TB_MO_RT, !Z
                MOVE    TB_FH, R0
                ADD     FAT32$FDH_START_CLUS_LO, R0
                MOVE    VD0_FH, R1
                ADD     FAT32$FDH_START_CLUS_LO, R1
                CMP     @R0++, @R1++
                RBRA    TB_MO_RT, !Z
                CMP     @R0, @R1
                RBRA    TB_MO_RT, !Z
                MOVE    1, R8
TB_MO_RT        MOVE    R8, R1
                MOVE    S_RT, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                SYSCALL(leave, 1)
                RET

; HANDLE_MOUNTING for VD_NEXT_DISK: the preselected file is used once
HANDLE_MOUNTING SYSCALL(enter, 1)
                MOVE    HM_PRESELECT, R0
                MOVE    @R0, R8
                MOVE    0, @R0
                RSUB    TB_MOUNT, 1
                SYSCALL(leave, 1)
                RET

TB_PRFLD        SYSCALL(enter, 1)
                MOVE    S_FLD, R8
                SYSCALL(puts, 1)
                MOVE    RMB_FLD_ST, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    RMB_FLD_DEEP, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    RMB_FOLDER, R8
                RSUB    PRSTR, 1
                SYSCALL(crlf, 1)
                SYSCALL(leave, 1)
                RET

PRHEX           MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET

; a string as two hex digits per character, behind a blank
PRSTR           SYSCALL(enter, 1)
                MOVE    R8, R0
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
PRSTR_1         MOVE    @R0++, R1
                RBRA    PRSTR_2, Z
                MOVE    R1, R2
                AND     0xFFFB, SR              ; clear Carry
                SHR     4, R2
                AND     0x000F, R2
                ADD     TB_HEXD, R2
                MOVE    @R2, R8
                SYSCALL(putc, 1)
                AND     0x000F, R1
                ADD     TB_HEXD, R1
                MOVE    @R1, R8
                SYSCALL(putc, 1)
                RBRA    PRSTR_1, 1
PRSTR_2         SYSCALL(leave, 1)
                RET
TB_HEXD         .ASCII_P "0123456789ABCDEF"

; ----------------------------------------------------------------------------
; Stubs
; ----------------------------------------------------------------------------

; KEYB$GETKEY: the next key of the script; the end of the script ends the run
KEYB$GETKEY     INCRB
                MOVE    TB_KEYP, R0
                MOVE    @R0, R1
                MOVE    @R1, R8
                RBRA    _KGK_OVER, Z
                ADD     1, @R0
                DECRB
                RET
_KGK_OVER       MOVE    S_OVER, R8
                SYSCALL(puts, 1)
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

KEYB$SCAN_ACC   RET
KEYB$SCAN       RET
HANDLE_IO       RET
WAIT_FOR_SD     RET
WAIT1SEC        RET
FILTER_FILES    XOR     R8, R8                  ; show every file
                RET
CUSTOM_MSG      XOR     R8, R8
                RET
SCR$CLRINNER    RET
SCR$PRINTSTR    RET
SCR$PRINTSTRXY  RET
SCR$GOTOXY      RET
SCR$SCROLLINNER RET
SCR$OSM_OFF     RET
SCR$OSM_M_ON    RET
SCR$OSM_O_ON    RET
FRAME_FULLSCR   RET
OPTM_SHOW       RET
WARN$OPEN       RET
_WARN_KEYS_INIT RET
_WARN_KEYS_DONE RET
WORD2HEXSTR     RET
VD_MOUNTED      OR      0x0004, SR              ; drive 0 is mounted
                RET
PREP_LOAD_IMAGE XOR     R8, R8                  ; every image is accepted
                RET
M2M$GET_SETTING XOR     R9, R9                  ; the switches are off
                RET

; RMB_SLOT (core): slot 0 = drive 0, slot 1 = drive 1, slot 2 = CRT/ROM 1
RMB_SLOT        XOR     R12, R12
                ADD     1, R12                  ; step 1
                MOVE    1, R11                  ; the device is there
                XOR     R10, R10                ; switch: menu index 0
                MOVE    R8, R9
                XOR     R8, R8
                CMP     2, R9
                RBRA    _RMBSL_RET, !Z
                MOVE    1, R8
                MOVE    1, R9
_RMBSL_RET      RET

; what this test must never reach
SAVE_DEVSEL     RBRA    TB_UNEXP, 1             ; only the restore uses them
RESTORE_DEVSEL  RBRA    TB_UNEXP, 1
TB_UNEXP        MOVE    S_UNEXP, R8
                SYSCALL(puts, 1)
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)
RMB_SLOT_TEXT   RBRA    TB_UNEXP, 1
SC$SESSION      RBRA    TB_UNEXP, 1
SC$PRESS_IN     RBRA    TB_UNEXP, 1
VD_MENGRP       RBRA    TB_UNEXP, 1
CRTROM_M_GI     RBRA    TB_UNEXP, 1
CRTROM_CSR_R    RBRA    TB_UNEXP, 1
FATAL           MOVE    R8, R0
                MOVE    S_FATAL, R8
                SYSCALL(puts, 1)
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

S_BEGIN         .ASCII_W "\n== BEGIN ==\n"
S_DONE          .ASCII_W "\n@DONE\n"
S_BADOP         .ASCII_W "\n@BADOP\n"
S_LAYOUT        .ASCII_W "\n@LAYOUT: the testbed runs into the heap\n"
S_OVER          .ASCII_W "\n@OVER\n"
S_UNEXP         .ASCII_W "\n@UNEXPECTED\n"
S_FATAL         .ASCII_W "\n@FATAL"
S_MNT           .ASCII_W "\n@MNT"
S_RET           .ASCII_W "\n@RET"
S_REGS          .ASCII_W "\n@REGS"
S_NEXT          .ASCII_W "\n@NEXT"
S_REC           .ASCII_W "\n@REC"
S_FLD           .ASCII_W "\n@FLD"
S_RT            .ASCII_W "\n@RT"
S_OPENERR       .ASCII_W "\n@OPENERR"
S_STK           .ASCII_W "\n#STK"
S_BLANK         .ASCII_W " "
#include "{strings}"

; ----------------------------------------------------------------------------
; The real code
; ----------------------------------------------------------------------------
{sel}
{rmb}
{vdnx}
#include "{dirbrowse}"

; ----------------------------------------------------------------------------
; The operations
; ----------------------------------------------------------------------------
TB_OPS
{ops}
{strs}

; ----------------------------------------------------------------------------
; Variables
; ----------------------------------------------------------------------------
TB_KEYP         .BLOCK  1
TB_MUTP         .BLOCK  1
HANDLE_DEV      .BLOCK  FAT32$DEV_STRUCT_SIZE
CONFIG_FILE     .BLOCK  FAT32$FDH_STRUCT_SIZE
VD0_FH          .BLOCK  FAT32$FDH_STRUCT_SIZE
TB_FH           .BLOCK  FAT32$FDH_STRUCT_SIZE
HNDL_VD_FILES   .DW     VD0_FH, VD0_FH
SD_CHANGED      .BLOCK  1
SD_ACTIVE       .BLOCK  1
FB_HEAP         .BLOCK  1
FB_STACK        .BLOCK  1
FB_STACK_INIT   .BLOCK  1
FB_MAINSTACK    .BLOCK  1
FB_HEAD         .BLOCK  1
FB_LASTCALLER   .BLOCK  1
SF_CONTEXT      .BLOCK  1
SF_CONTEXT_DATA .BLOCK  1
OPTM_DIRECT     .BLOCK  1
HM_PRESELECT    .BLOCK  1
VD_SDGEN        .BLOCK  1
VD_NXT_INFO     .BLOCK  8
SCRATCH_HEX     .BLOCK  5
SCR$CUR_X       .BLOCK  1
SCR$CUR_Y       .BLOCK  1
SCR$ILX         .BLOCK  1
SCR$OSM_M_DX    .BLOCK  1
SCR$OSM_M_DY    .BLOCK  1
SCR$SYS_DX      .BLOCK  1
CRTROM_MAN_LDF  .BLOCK  2
CRTROM_MAN_DEV  .BLOCK  2
#include "{dirbrowse_vars}"
#include "{remember_vars}"
TB_END          .BLOCK  1
"""


def real_code():
    return {
        "sel": W.read(SELECTFILE),
        "rmb": W.cut(REMEMBER, r"^#ifdef RELEASE\s*$", end=r"^#else\s*$").split("\n", 1)[1],
        "vdnx": W.cut(W.VDRIVES, r"^VD_NEXT_DISK\s+INCRB", through=r"^_VDNX_RET\s"),
    }


def finish_vdnx(text):
    """VD_NEXT_DISK ends with three lines behind _VDNX_RET"""
    lines = W.read(W.VDRIVES).split("\n")
    i = next(k for k, l in enumerate(lines) if re.match(r"^_VDNX_RET\s", l))
    return text + "\n".join(lines[i + 1:i + 4]) + "\n"


def stub_cd(code):
    """The reference build: RMB$CD_PATH does nothing"""
    old = "RMB$CD_PATH     SYSCALL(enter, 1)"
    if code["rmb"].count(old) != 1:
        W.fail_setup("remember.asm: RMB$CD_PATH not found")
    return dict(code, rmb=code["rmb"].replace(old, "RMB$CD_PATH     RET\n_TB_CD_UNUSED   SYSCALL(enter, 1)"))


def asm_tables(player):
    ops = "\n".join("                .DW     " + w for w in player.words)
    strs = []
    for label, text in player.strings:
        if isinstance(text, list):
            words = list(text) + [0]
        else:
            words = [ord(c) for c in low(text)] + [0]
        strs.append(label)
        for k in range(0, len(words), 12):
            strs.append("                .DW     " + ", ".join("0x%04X" % w for w in words[k:k + 12]))
    return ops, "\n".join(strs)


I = "\n" + " " * 16      # a new line of code

# (name, part, old, new): each must make a card differ from the model
MUTANTS = [
    ("up_ignored", "rmb", 'RSUB    _RMB_UP, 1              ; ".."', "MOVE    R0, R0"),
    ("dot_is_a_name", "rmb", 'RBRA    _RMBC_NEXT, Z           ; ".": stay', "RBRA    _RMBC_DOWN, Z"),
    ("dotdot_is_a_name", "rmb", "CMP     0x002E, @R3\n                RBRA    _RMBC_DOWN, !Z",
     "CMP     0x002E, @R3\n                RBRA    _RMBC_DOWN, 1"),
    ("folder_limit_256", "rmb", 'ADD     1, R9                   ; R9: length with "/name"', "MOVE    R9, R9"),
    ("folder_limit_254", "rmb", 'ADD     1, R9                   ; R9: length with "/name"', "ADD     2, R9"),
    ("record_limit_256", "rmb", "ADD     1, R9                   ; R9: length of the path", "MOVE    R9, R9"),
    ("record_limit_254", "rmb", "ADD     1, R9                   ; R9: length of the path", "ADD     2, R9"),
    ("deep_not_decremented", "rmb", "SUB     1, @R1\n                RBRA    _RMBUP_RET, !Z",
     "SUB     0, @R1\n                RBRA    _RMBUP_RET, !Z"),
    ("deep_not_incremented", "rmb", "ADD     1, @R1\n                RBRA    _RMBDN_RET, 1",
     "ADD     0, @R1\n                RBRA    _RMBDN_RET, 1"),
    ("deep_starts_at_0", "rmb", "MOVE    RMB_ST_LONG, @R0        ; no: one level too deep" + I + "MOVE    1, @R1",
     "MOVE    RMB_ST_LONG, @R0" + I + "MOVE    0, @R1"),
    ("absolute_no_reset", "rmb", "RBRA    _RMBC_SEG, !Z" + I + "RSUB    RMB$ROOT, 1", "RBRA    _RMBC_SEG, !Z"),
    ("one_separator_only", "rmb", "ADD     1, R0\n                RBRA    _RMBC_SEG, 1",
     "ADD     1, R0\n                RBRA    _RMBC_1, 1"),
    ("up_at_first_slash", "rmb", "_RMBLS_2        ADD     1, R0\n                RBRA    _RMBLS_1, 1",
     "_RMBLS_2        ADD     1, R0\n                RBRA    _RMBLS_RET, 1"),
    ("nxtdir_keeps_state", "rmb", "MOVE    RMB_FLD_ST, R7\n                MOVE    RMB_ST_UNKNOWN, @R7",
     "MOVE    RMB_FLD_ST, R7"),
    ("nxtdir_with_slash", "rmb", "SUB     R0, R8\n                MOVE    R8, R10",
     "SUB     R0, R8\n                ADD     1, R8\n                MOVE    R8, R10"),
    ("note_ignores_state", "rmb", "CMP     RMB_ST_EXACT, @R0\n                RBRA    _RMBN_NONE, !Z",
     "CMP     RMB_ST_EXACT, @R0"),
    ("note_without_slash", "rmb", "MOVE    0x002F, @R0++\n                MOVE    R6, R8",
     "MOVE    R6, R8"),
    ("down_unknown_counts", "rmb", 'RBRA    _RMBDN_RET, !Z          ; unknown stays unknown',
     "MOVE    R0, R0"),
    ("root_not_exact", "rmb", "MOVE    RMB_FLD_ST, R0\n                MOVE    RMB_ST_EXACT, @R0\n"
     "                MOVE    RMB_FLD_DEEP, R0\n                MOVE    0, @R0\n                DECRB",
     "MOVE    RMB_FLD_ST, R0\n                MOVE    RMB_FLD_DEEP, R0\n                MOVE    0, @R0\n"
     "                DECRB"),
    ("hook_pnf_removed", "sel", "MOVE    FN_ROOT_DIR, R9         ; try root" + I + "RSUB    RMB$CD_PATH, 1",
     "MOVE    FN_ROOT_DIR, R9         ; try root"),
    ("hook_read_removed", "sel", "_S_CD_AND_READ  RSUB    RMB$CD_PATH, 1          ; R9: path for f32_cd" + I +
     "MOVE    FB_HEAP, R10", "_S_CD_AND_READ  MOVE    FB_HEAP, R10"),
    ("hook_after_read", "sel", [
        ("_S_CD_AND_READ  RSUB    RMB$CD_PATH, 1          ; R9: path for f32_cd" + I + "MOVE    FB_HEAP, R10",
         "_S_CD_AND_READ  MOVE    R9, R10" + I + "MOVE    TB_MUTP, R11" + I + "MOVE    R10, @R11" + I +
         "MOVE    FB_HEAP, R10"),
        ("RSUB    DIRBROWSE_READ, 1       ; read directory content",
         "RSUB    DIRBROWSE_READ, 1" + I + "MOVE    R9, @--SP" + I + "MOVE    TB_MUTP, R9" + I +
         "MOVE    @R9, R9" + I + "RSUB    RMB$CD_PATH, 1" + I + "MOVE    @SP++, R9")]),
    ("hook_nxt_removed", "vdnx", "MOVE    R7, R8                  ; its path (GitHub issue #32)" + I +
     "RSUB    RMB$NXT_DIR, 1", "MOVE    R7, R8"),
]


def run(code, cards, work, name):
    """Returns {card: trace lines} or (None, error)."""
    out = {}
    for cname, tree, ops in cards:
        player = Player(tree, ops)
        player.play()
        o, s = asm_tables(player)
        src = TESTBED.format(
            qsysdef=work.pq, mondef=W.MONDEF, msysdef=work.pm, globals=work.gl,
            strings=STRINGS, sel=code["sel"], rmb=code["rmb"], vdnx=finish_vdnx(code["vdnx"]),
            dirbrowse=DIRBROWSE, dirbrowse_vars=DIRBROWSE_VARS, remember_vars=REMEMBER_VARS,
            ops=o, strs=s, bstack=B_STACK_SIZE)
        folder = os.path.join(work.dir, "%s_%s" % (name, cname))
        os.makedirs(folder, exist_ok=True)
        open(os.path.join(folder, "tb.asm"), "w").write(src)
        r = subprocess.run([W.ASM, "tb.asm"], cwd=folder, capture_output=True, text=True)
        tbo = os.path.join(folder, "tb.out")
        if not os.path.exists(tbo) or "assemble:" in r.stdout:
            return None, "assembly failed: " + r.stdout[-800:]
        img = os.path.join(folder, "sd.img")
        ND.Image().build(img, tree)
        try:
            r = subprocess.run([W.EMU, "-a", img, "-b", "0x8000", W.MON, tbo], stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=300)
        except subprocess.TimeoutExpired:
            return None, "emulator timeout (%s)" % cname
        text = r.stdout.decode("latin-1").replace("\r", "")
        out[cname] = [l.strip() for l in text.split("\n") if l.startswith("@")]
        STACK.extend(int(l.split()[1], 16) for l in text.split("\n") if l.startswith("#STK"))
    return out, ""


def expected(cards):
    exp = {}
    for cname, tree, ops in cards:
        p = Player(tree, ops)
        exp[cname] = p.play()
    return exp


def compare(got, exp, ignore_regs=True):
    """First difference of the model lines (the @REGS lines have no model:
    they are compared with the reference build), or None."""
    for cname in exp:
        g = [l.rstrip() for l in got.get(cname, []) if not (ignore_regs and l.startswith("@REGS"))]
        g = [l for l in g if l != "@DONE"]
        e = [l.rstrip() for l in exp[cname]]
        for i in range(max(len(g), len(e))):
            a = g[i] if i < len(g) else "<missing>"
            b = e[i] if i < len(e) else "<missing>"
            if a != b:
                return "%s line %d: expected %r, got %r" % (cname, i, b[:120], a[:120])
        if "@DONE" not in got.get(cname, []):
            return "%s: no @DONE" % cname
    return None


def browser_lines(trace):
    return {c: [l for l in ls if l.startswith(("@RET", "@REGS", "@NEXT", "@OVER", "@FATAL"))]
            for c, ls in trace.items()}


class Work:
    pass


STACK = []      # words of the stack that f32_fopen of a record needs (real run)


def main():
    args = sys.argv[1:]
    keep, mutants = "--keep" in args, "--no-mutants" not in args
    for tool in (W.ASM, W.EMU, W.MON):
        if not os.path.exists(tool):
            W.fail_setup("missing %s (see README.md: build the QNICE toolchain first)" % tool)
    work = Work()
    work.dir = tempfile.mkdtemp(prefix="remember_path_test.")
    fails = 0
    try:
        consts, _, work.gl = W.export_consts(work.dir)
        if consts.get("RMB_PATH_SIZE") != MAXLEN + 1:
            W.fail_setup("RMB_PATH_SIZE is %r, this test expects %d" % (consts.get("RMB_PATH_SIZE"), MAXLEN + 1))
        work.pm, work.pq = W.sysdef_copies(work.dir)
        cards = make_sessions()
        exp = expected(cards)
        code = real_code()

        got, err = run(code, cards, work, "real")
        if got is None:
            print("FAIL: real code: " + err)
            fails += 1
        else:
            diff = compare(got, exp)
            nrec = sum(1 for c in exp.values() for l in c if l.startswith("@REC"))
            nfld = sum(1 for c in exp.values() for l in c if l.startswith("@FLD"))
            nrt = sum(1 for c in exp.values() for l in c if l == "@RT 0001")
            if diff:
                print("FAIL: real code: " + diff)
                fails += 1
            else:
                print("PASS: real code: %d records, %d states of the path, %d records opened again from "
                      "the root (2 cards, the real file browser, FAT32 library and VD_NEXT_DISK)"
                      % (nrec, nfld, nrt))
            print("INFO: f32_fopen of a record as an absolute path needs up to %d words of stack"
                  % max(STACK or [0]))
            ref, err = run(stub_cd(code), cards, work, "ref")
            if ref is None:
                print("FAIL: reference build: " + err)
                fails += 1
            elif browser_lines(ref) != browser_lines(got):
                b1, b2 = browser_lines(got), browser_lines(ref)
                c = next(k for k in b1 if b1[k] != b2.get(k))
                i = next(j for j in range(max(len(b1[c]), len(b2[c])))
                         if j >= len(b1[c]) or j >= len(b2[c]) or b1[c][j] != b2[c][j])
                print("FAIL: the file browser differs from the build without the path code: %s line %d: %r, "
                      "without it %r" % (c, i, b1[c][i] if i < len(b1[c]) else None,
                                         b2[c][i] if i < len(b2[c]) else None))
                fails += 1
            else:
                n = sum(len(v) for v in browser_lines(got).values())
                print("PASS: the file browser returns the same status, registers, SP, list, browser stack and "
                      "folder as without the path code (%d lines)" % n)

        if mutants and not fails:
            def one(m):
                """(name, error or None, why it was caught)"""
                try:
                    mc = W.apply_mutant(code, m)
                except ValueError as e:
                    return m[0], str(e), ""
                g, err = run(mc, cards, work, "m_" + m[0])
                if g is None:
                    return (m[0], err, "") if "assembly" in err else (m[0], None, err)
                diff = compare(g, exp)
                return (m[0], None, diff) if diff else (m[0], "not caught", "")
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, W.JOBS)) as ex:
                res = list(ex.map(one, MUTANTS))
            for name, err, why in res:
                if err:
                    print("FAIL: mutant %s: %s" % (name, err[:300]))
                    fails += 1
                else:
                    print("PASS: mutant %-22s caught (%s)" % (name, why[:110]))
            caught = sum(1 for _, err, _ in res if not err)
            print("%s: %d of %d mutants caught" % ("PASS" if caught == len(MUTANTS) else "FAIL",
                                                  caught, len(MUTANTS)))
    finally:
        if keep:
            print("INFO: work folder %s" % work.dir)
        else:
            shutil.rmtree(work.dir, ignore_errors=True)
    print("RESULT: PASS" if fails == 0 else "RESULT: FAIL (%d)" % fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
