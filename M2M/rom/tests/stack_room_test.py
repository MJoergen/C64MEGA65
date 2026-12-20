#!/usr/bin/env python3
"""
Static check of the two stacks of the Shell against the memory layout at the
end of CORE/m2m-rom/m2m-rom.asm (doc/developers/firmware.md, sections "The
general stack" and "The stack of the file browser"). Nothing checks their
depth while the Shell runs. Right below the stack of the file browser begins
the general stack, and right below that lies the end of the heap of the file
browser, which holds the list of a large directory.

For both builds, the firmware in ROM (RELEASE: the listing of make_rom.sh)
and the firmware in RAM (assembled here in a temporary folder), the test
checks two things:

  layout  HEAP + MENU_HEAP_SIZE + HEAP_SIZE + STACK_SIZE + 2 is not above the
          start of the stack, so that the general stack really gets its
          STACK_SIZE - B_STACK_SIZE words below the stack of the file browser
          (START_SHELL pushes two words before it reserves that stack)
  depth   each stack holds the deepest chains that we know with at least
          MARGIN words to spare

The deepest chains open a file or a folder whose name has 255 characters, the
longest name that FAT32 allows. FAT32$CD_OR_OF copies the path onto the stack
(STR$SPLIT: every folder of the path costs its length plus two words) and
reserves a directory handle and a directory entry there, and FAT32$DIR_LIST
collects a long name on the stack, 13 words for each of its 20 entries. The
full-system simulation measured the chains (M2M/rom/tests/fullsystem,
scenarios lfn_key, lfn_rmb and r2); the constants *_REST hold the words of the
chain that do not depend on the menu or on the name:

  CHAIN_LOAD  the keyboard shortcut "Load CRT" or "Load PRG": SC$PRESS_IN >
              OPTM_RUN (one word per menu line) > HANDLE_MOUNTING >
              LOAD_IMAGE > FAT32$FILE_OPEN of a name of 255 characters
  CHAIN_PATH  the restore of a remembered file: f32_cd with the folder of a
              record of 255 characters that has 124 levels
  CHAIN_REDRAW  a .crt or a .prg loaded from the visible menu: OPTM_SHOW
              redraws the menu below OPTM_RUN, one more word per menu line
  CHAIN_BROWSE  on the stack of the file browser: SELECT_FILE changes into a
              folder whose name has 255 characters (scenario lfn_dir), after
              FB_RE_INIT, which starts that stack two words deeper than
              START_SHELL

    python3 stack_room_test.py

Needs the firmware built by CORE/m2m-rom/make_rom.sh (the listing and the
files that it generates). Prints STACK ROOM TEST OK at the end.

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
COREDIR = os.path.join(REPO, "CORE", "m2m-rom")
ASM = os.path.join(REPO, "M2M", "QNICE", "assembler", "asm")

MARGIN = 64                     # words that the general stack keeps free
LFN_ENTRIES = 20                # long-name entries of a name of 255 characters
SPLIT_NAME = 255 + 2            # STR$SPLIT: one name of 255 characters
SPLIT_PATH = 124 * 3            # STR$SPLIT: 124 folders of one character
LOAD_REST = 26                  # CHAIN_LOAD without OPTM_RUN and FAT32 frames
PATH_REST = 15                  # CHAIN_PATH without the FAT32 frames
REDRAW_REST = 51                # CHAIN_REDRAW without OPTM_RUN and OPTM_SHOW
BROWSE_REST = 8 + 2             # CHAIN_BROWSE without the FAT32 frames, FB_RE_INIT
# the firmware in RAM runs on the stack of the Monitor, which starts at
# 0xFEEB; 0xFEE0 leaves 11 words for the Monitor
RAM_STACK_START = 0xFEE0


def listing_values(lis):
    """Labels and .EQU constants of a qasm listing: {name: value}."""
    text = open(lis, errors="replace").read()
    if "EQU-list:" not in text:
        return {}
    tail = text[text.index("EQU-list:"):]
    return {m.group(1): int(m.group(2), 16)
            for m in re.finditer(r"(?<!\S)([A-Za-z_$][A-Za-z0-9_$.]*)\s*:\s*0x([0-9A-Fa-f]{4})", tail)}


def menu_lines():
    cfg = re.sub(r"--[^\n]*", "", open(os.path.join(REPO, "CORE", "vhdl", "config.vhd")).read())
    m = re.search(r"constant\s+OPTM_SIZE\s*:\s*natural\s*:=\s*(\d+)", cfg)
    return int(m.group(1)) if m else None


def ram_listing(tmp):
    """Assembles the firmware without RELEASE in tmp and returns its listing,
    or None and the output of the assembler."""
    d = os.path.join(tmp, "CORE", "m2m-rom")
    os.makedirs(d)
    for f in os.listdir(COREDIR):
        if f.endswith(".asm"):
            shutil.copy(os.path.join(COREDIR, f), os.path.join(d, f))
    os.symlink(os.path.join(REPO, "M2M"), os.path.join(tmp, "M2M"))
    src = open(os.path.join(d, "m2m-rom.asm")).read()
    if len(re.findall(r"^#define RELEASE\s*$", src, re.M)) != 1:
        return None, "m2m-rom.asm: no single \"#define RELEASE\""
    open(os.path.join(d, "ram.asm"), "w").write(re.sub(r"^#define RELEASE\s*$", "", src, flags=re.M))
    env = dict(os.environ)
    nb = os.path.join(tmp, "bin")               # the asm wrapper pipes into pbcopy or xclip
    os.makedirs(nb)
    for tool in ("pbcopy", "xclip"):
        p = os.path.join(nb, tool)
        open(p, "w").write("#!/bin/sh\ncat > /dev/null\n")
        os.chmod(p, 0o755)
    env["PATH"] = nb + os.pathsep + env.get("PATH", "")
    env["QNICE_ASM_NO_ROM"] = "1"
    r = subprocess.run([ASM, "ram.asm"], cwd=d, capture_output=True, text=True, env=env, timeout=300)
    lis = os.path.join(d, "ram.lis")
    if not os.path.exists(os.path.join(d, "ram.out")) or "assemble:" in r.stdout:
        return None, "the firmware without RELEASE does not assemble: " + r.stdout[-800:]
    return lis, ""


def fat32_frames(v):
    """FAT32$CD_OR_OF and FAT32$DIR_LIST without the copy of the path."""
    return v["FAT32$FDH_STRUCT_SIZE"] + v["FAT32$DE_STRUCT_SIZE"] + 13 * LFN_ENTRIES


def chains(v, lines):
    """The deepest chains in words of the general stack."""
    return {"CHAIN_LOAD": LOAD_REST + lines + SPLIT_NAME + fat32_frames(v),
            "CHAIN_PATH": PATH_REST + SPLIT_PATH + fat32_frames(v),
            "CHAIN_REDRAW": REDRAW_REST + 2 * lines}


def browse_chain(v):
    """The deepest chain in words of the stack of the file browser."""
    return BROWSE_REST + SPLIT_NAME + fat32_frames(v)


def check(build, v, stack_start, lines):
    """Returns (errors, report lines) for one build."""
    errors = []
    heap_end = v["HEAP"] + v["MENU_HEAP_SIZE"] + v["HEAP_SIZE"]
    general = v["STACK_SIZE"] - v["B_STACK_SIZE"]
    top = stack_start - 2 - v["B_STACK_SIZE"]           # SP when the general stack is empty
    spare = stack_start - (heap_end + v["STACK_SIZE"] + 2)
    c = chains(v, lines)
    deepest = max(c.values())
    browse = browse_chain(v)
    report = ["%s: HEAP 0x%04X, the file browser heap ends at 0x%04X; the general stack has %d words "
              "from 0x%04X down, %d words are left in the layout" % (build, v["HEAP"], heap_end, general,
                                                                     top, spare),
              "%s: %s; the deepest goes down to 0x%04X, %d words above the end of the heap"
              % (build, ", ".join("%s %d words" % kv for kv in sorted(c.items())), top - deepest,
                 top - deepest - heap_end),
              "%s: the stack of the file browser has %d words from 0x%04X down; CHAIN_BROWSE %d words, "
              "%d words to spare" % (build, v["B_STACK_SIZE"], stack_start - 2, browse,
                                     v["B_STACK_SIZE"] - browse)]
    if spare < 0:
        errors.append("%s: HEAP 0x%04X + MENU_HEAP_SIZE %d + HEAP_SIZE %d + STACK_SIZE %d + 2 is %d words "
                      "above the start of the stack 0x%04X: make HEAP_SIZE smaller by that"
                      % (build, v["HEAP"], v["MENU_HEAP_SIZE"], v["HEAP_SIZE"], v["STACK_SIZE"], -spare,
                         stack_start))
    if general - deepest < MARGIN:
        errors.append("%s: the general stack (STACK_SIZE %d - B_STACK_SIZE %d = %d words) leaves %d words "
                      "above the deepest chain (%d words), at least %d are required: raise STACK_SIZE "
                      "and make HEAP_SIZE smaller" % (build, v["STACK_SIZE"], v["B_STACK_SIZE"], general,
                                                     general - deepest, deepest, MARGIN))
    if v["B_STACK_SIZE"] - browse < MARGIN:
        errors.append("%s: the stack of the file browser (B_STACK_SIZE %d words) leaves %d words above its "
                      "deepest chain (%d words), at least %d are required: raise B_STACK_SIZE and "
                      "STACK_SIZE and make HEAP_SIZE smaller" % (build, v["B_STACK_SIZE"],
                                                                 v["B_STACK_SIZE"] - browse, browse, MARGIN))
    return errors, report


def self_test(v, stack_start, lines):
    """The check must fail on a layout that is too tight in either way."""
    errors = []
    cases = [("STACK_SIZE too small", dict(v, STACK_SIZE=v["B_STACK_SIZE"] + max(chains(v, lines).values()))),
             ("one variable too many", dict(v, HEAP=v["HEAP"] + (stack_start - 2 - v["STACK_SIZE"] -
                                                                 v["HEAP"] - v["MENU_HEAP_SIZE"] -
                                                                 v["HEAP_SIZE"]) + 1)),
             ("menu too large", None),
             ("B_STACK_SIZE too small", dict(v, B_STACK_SIZE=browse_chain(v) + MARGIN - 1,
                                             STACK_SIZE=v["STACK_SIZE"] - v["B_STACK_SIZE"] +
                                             browse_chain(v) + MARGIN - 1))]
    for name, w in cases:
        if w is None:
            general = v["STACK_SIZE"] - v["B_STACK_SIZE"]
            more = general - max(chains(v, lines).values()) - MARGIN + 1
            e, _ = check("self test", v, stack_start, lines + more)
        else:
            e, _ = check("self test", w, stack_start, lines)
        if not e:
            errors.append("self test: the check does not fail for: " + name)
    return errors


def main():
    errors = []
    lines = menu_lines()
    if lines is None:
        sys.exit("FAIL: OPTM_SIZE not found in CORE/vhdl/config.vhd")
    names = ("HEAP", "MENU_HEAP_SIZE", "HEAP_SIZE", "STACK_SIZE", "B_STACK_SIZE",
             "FAT32$FDH_STRUCT_SIZE", "FAT32$DE_STRUCT_SIZE")

    # the firmware in ROM: the listing of make_rom.sh, which must be up to date
    rom_lis = os.path.join(COREDIR, "m2m-rom.lis")
    if not os.path.exists(rom_lis):
        sys.exit("FAIL: %s not found: run CORE/m2m-rom/make_rom.sh first" % rom_lis)
    newest = max(os.path.getmtime(os.path.join(dp, f))
                 for top in (COREDIR, os.path.join(REPO, "M2M", "rom"))
                 for dp, dn, fn in os.walk(top) if "tests" not in dp.split(os.sep)
                 for f in fn if f.endswith(".asm"))
    if os.path.getmtime(rom_lis) < newest:
        sys.exit("FAIL: m2m-rom.lis is older than the sources: run CORE/m2m-rom/make_rom.sh first")
    builds = [("RELEASE", rom_lis, None)]

    tmp = tempfile.mkdtemp(prefix="stack_room_test.")
    try:
        ram_lis, msg = ram_listing(tmp)
        if ram_lis is None:
            errors.append(msg)
        else:
            builds.append(("not RELEASE", ram_lis, RAM_STACK_START))
        for build, lis, start in builds:
            v = listing_values(lis)
            missing = [n for n in names + (() if start else ("VAR$STACK_START",)) if n not in v]
            if missing:
                errors.append("%s: not found in the listing: %s" % (build, ", ".join(missing)))
                continue
            stack_start = start if start else v["VAR$STACK_START"]
            e, report = check(build, v, stack_start, lines)
            errors += e
            for r in report:
                print(r)
            errors += self_test(v, stack_start, lines)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    for e in errors:
        print("FAIL: " + e)
    if errors:
        print("STACK ROOM TEST FAILED")
        sys.exit(1)
    print("STACK ROOM TEST OK")


if __name__ == "__main__":
    main()
