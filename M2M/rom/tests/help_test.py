#!/usr/bin/env python3
"""
Test of the built-in help pages ("About & Help", HELP_* in config.vhd).

1. The pages. A GHDL bench reads them out of the real config.vhd at the
   addresses that WHS_PAGE_GET (M2M/rom/whs.asm) uses. The script places the
   characters on the screen like SCR$PRINTSTR (M2M/rom/screen.asm) and checks:

   * layout: one empty character between the text and the frame on all four
     sides, also for the welcome screen; one title line per page, with "=="
     and the page number; no lines of dashes; the footer in the same line on
     every page
   * content: the menu items that the pages mention exist, at the place in
     the menu that the pages give (NAMES); the default shortcut keys, the
     defaults of the drives, the folder and the file names are right

   It cannot know whether a sentence is true: if a feature changes, read the
   page about it.

2. Other versions. The same checks with the version names of VERSIONS in
   place of CORE_VERSION: the first page shows the version and the name of
   the config file, and both have to follow CORE_VERSION without an edit. No
   page may still show the old version then.

3. The title color. The script cuts _WHS_TITLE out of whs.asm and runs it in
   the QNICE emulator on every page and on a few made-up pages. The devices
   are in RAM, and behind every write through a register a trap acts like the
   hardware: the 4k window shows the device and the window that are selected,
   and the attribute RAM gets a write only while it is selected. One line of
   the screen has to get the title color, the first one with "==", and the
   registers, the device and the 4k window have to be as before the call.
   Static checks: WHS_SHOW_PAGES calls _WHS_TITLE after the screen was
   cleared and before the page is printed, and SCR$PRINTSTR, whose rules for
   new lines _WHS_TITLE follows, is the one that this test knows.

Then it applies mutants to config.vhd, to _WHS_TITLE and to its call; each
one must be caught.

Usage:  python3 help_test.py [--show] [--no-mutants]
        --show prints the pages
Needs:  ghdl (or the path of it in the environment variable GHDL) and the
        QNICE assembler, emulator and monitor.out, see README.md

done by sy2002 in 2026 and licensed under GPL v3
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

import menu_test as M
import warnings_test as W           # instrumentation of the extracted code

CONFIG = os.path.join(M.REPO, "CORE", "vhdl", "config.vhd")
GLOBALS = os.path.join(M.REPO, "CORE", "vhdl", "globals.vhd")
WHS = os.path.join(M.REPO, "M2M", "rom", "whs.asm")
SCREEN = os.path.join(M.REPO, "M2M", "rom", "screen.asm")
PRINTSTR = "bfff70f3a995fea4"           # see check_printstr
EMULATOR = os.path.join(W.QNICE, "emulator", "qnice")
MONITOR = os.path.join(W.QNICE, "monitor", "monitor.out")
GHDL = os.environ.get("GHDL") or shutil.which("ghdl")

# The window has 45 x 33 characters including the frame (SHELL_M_DXDY)
DX, DY = 45, 33
FIRST_LINE, LAST_LINE, LAST_COL = 2, DY - 3, DX - 3
VERSIONS = ("V0", "WIP-V0-A00X00")      # a short and a long one that no core has
GUIDE = "https://c64.mega65.org"

# What the pages say without quotes, and the menu lines that it stands for:
# the names of the submenus and the line, separated by " > "
NAMES = {
    "8:<Mount Drive>": ["8"],
    "PRG:<Load>": ["PRG"],
    "CRT:<Load>": ["CRT"],
    "Drive Settings": ["Drive Settings"],
    "If mounted": ["Drive Settings > Disk Image: If mounted"],
    "Internal 1581": ["Drive Settings > Internal 1581"],
    "Simulate 1750 REU 512KB": ["Simulate 1750 REU 512KB"],
    "Model > Turbo mode": ["Model > Turbo mode", "Model > C128", "Model > Smart"],
    "Model > PAL or NTSC": ["Model > PAL", "Model > NTSC"],
    "HDMI Display Mode": ["HDMI > HDMI Display Mode"],
    "HDMI Frame Sync": ["HDMI > HDMI Frame Sync"],
    "Flicker-free": ["HDMI > Flicker-free"],
    "Raw": ["HDMI > Raw 50.1 Hz", "HDMI > Raw 59.8 Hz"],
    "15 kHz modes": ["VGA > Retro 15 kHz mode"],
    "SID": ["SID"],
    "L: 6581 R: 8580": ["SID > L: 6581 R: 8580"],
    "Volume > Stereo > Wide Stereo": ["Volume > Stereo > Wide Stereo"],
    "Kernal > JiffyDOS": ["Kernal > JiffyDOS"],
    "Advanced Settings > Keyboard Shortcuts": ["Advanced Settings > Keyboard Shortcuts"],
    "Advanced Settings > RR-Net": ["Advanced Settings > RR-Net"],
    "Advanced Settings > Remember": ["Advanced Settings > Remember"],
    "GEOS clock": ["Advanced Settings > GEOS Real-Time-Clock"],
    "Amiga mouse": ["Advanced Settings > Mouse > Port %d: Amiga" % n for n in (1, 2)],
    "Atari CX30 paddles": ["Advanced Settings > Paddles > Port %d: Atari CX30" % n for n in (1, 2)],
}

BENCH = """
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

entity help_tb is
end entity help_tb;

architecture sim of help_tb is
   signal clk  : std_logic := '0';
   signal addr : std_logic_vector(27 downto 0) := (others => '0');
   signal data : std_logic_vector(15 downto 0);
begin
   dut : entity work.config port map (clk_i => clk, address_i => addr, data_o => data);

   -- prints one line per page: the codes of its characters; first the welcome
   -- screen (page set 0), then the help pages (page set 1)
   read_proc : process
      variable l      : line;
      variable pages  : natural;
      variable offset : natural;

      procedure rd(set, page, word : natural) is
      begin
         addr <= std_logic_vector(to_unsigned(16#1000# + 16#100# * set + page, 16) & to_unsigned(word, 12));
         clk  <= '1'; wait for 10 ns;
         clk  <= '0'; wait for 10 ns;
      end procedure rd;
   begin
      for set in 0 to 1 loop
         rd(set, 0, 4095);
         pages := to_integer(unsigned(data));
         for page in 0 to pages - 1 loop
            offset := 0;
            loop
               rd(set, page, offset);
               exit when unsigned(data) = 0 or offset = 4094;
               write(l, integer'image(to_integer(unsigned(data))) & " ");
               offset := offset + 1;
            end loop;
            writeline(output, l);
         end loop;
      end loop;
      wait;
   end process read_proc;
end architecture sim;
"""


# ---------------------------------------------------------------------------
# 1. The pages
# ---------------------------------------------------------------------------

def read_pages(config):
    """The welcome screen and the help pages as QNICE reads them: one string each"""
    work = tempfile.mkdtemp(prefix="help_test_")
    try:
        bench = os.path.join(work, "help_tb.vhd")
        with open(bench, "w") as f:
            f.write(BENCH)
        opts = ["--std=08", "--workdir=" + work]
        for step in (["-a"] + opts + [config, bench], ["-e"] + opts + ["help_tb"],
                     ["-r"] + opts + ["help_tb"]):
            r = subprocess.run([GHDL] + step, cwd=work, capture_output=True,
                               text=True, timeout=120)
            if r.returncode:
                raise RuntimeError("ghdl: " + (r.stdout + r.stderr)[-600:])
        return ["".join(chr(int(c)) for c in line.split())
                for line in r.stdout.splitlines()]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def read_menu(config):
    """The menu lines with the submenus they are in ("Model > Turbo mode"),
    and the default line of each menu group"""
    src = re.sub(r"--[^\n]*", "", open(config, encoding="latin-1").read())
    labels = M.config_items(src).split("\\n")
    _, words, errors = M.config_groups(src)
    if errors:
        raise RuntimeError("; ".join(errors))
    lines, std, path = set(), {}, []
    for label, word in zip(labels, words):
        name = re.sub(r": *%s$", "", label.strip())
        lines.add(" > ".join(path + [name]))
        if word & M.F_STDSEL:
            std[word & 0xFF] = name
        if word & M.SUBMENU:
            if word & 0xFF == M.F_CLOSE:
                path.pop()
            else:
                path.append(name)
    return lines, std


def constant(path, name):
    """A string constant of a VHDL file; CORE_VERSION is the only name in it"""
    src = open(path, encoding="latin-1").read()
    text = re.search(r"constant\s+" + name + r"\s*:\s*string\s*:=([^;]*);", src).group(1)
    if "CORE_VERSION" in text:
        text = text.replace("CORE_VERSION", '"' + constant(path, "CORE_VERSION") + '"')
    return "".join(re.findall(r'"([^"]*)"', text))


def check_pages(config, raw=None):
    """Returns the help pages as lists of lines and the list of errors"""
    err, screens = [], []
    menu, std = read_menu(config)
    version = constant(config, "CORE_VERSION")
    raw = raw or read_pages(config)
    for num, text in enumerate(raw):            # 0 = welcome screen
        # line 1 is the first line inside the frame, and so is column 1
        lines = [""] + text.split("\\n")
        screens.append(lines)

        def bad(y, what):
            err.append("%s, line %d: %s: %r" % ("page %d" % num if num else "welcome screen",
                                                y, what, lines[y]))

        for y, line in enumerate(lines):
            if not line:
                continue
            if not all(32 <= ord(c) < 127 and c != "\\" for c in line):
                bad(y, "unexpected character")
            if line[0] != " " or len(line) > LAST_COL or not FIRST_LINE <= y <= LAST_LINE:
                bad(y, "touches the frame")
            if "---" in line:
                bad(y, "a line of dashes")
        titles = [line for line in lines if "==" in line]
        if num == 0:
            if titles:
                err.append("welcome screen: a line with ==: %r" % titles)
            continue
        last = len(raw) - 1
        if len(titles) != 1 or len(titles[0]) != LAST_COL or \
                not re.match(r" \S.*[^ =] =+ %d/%d$" % (num, last), titles[0]):
            err.append("page %d: title line or page number: %r" % (num, titles))
        foot = ("Cursor right: Next page " if num == 1 else
                "Cursor left: Previous page" if num == last else "Cursor left/right: Page")
        if len(lines) != LAST_LINE + 1 or lines[LAST_LINE - 1] or \
                not re.match(" " + foot + " +Space: Close$", lines[-1]):
            err.append("page %d: footer: %r" % (num, lines[-2:]))
    pages = screens[1:]
    if len(pages) < 2:
        return pages, err + ["there are no help pages"]

    # menu items: everything in quotes and the table NAMES
    text = " ".join(line.strip() for lines in pages for line in lines)
    if 'LOAD"*",8,1' not in text:
        err.append('LOAD"*",8,1 is missing')
    items = {line.split(" > ")[-1] for line in menu}
    for name in re.findall(r'"([^"]+)"', text.replace('LOAD"*",8,1', "")):
        if name not in items:
            err.append("not in the menu: %r" % name)
    rest = text
    for name, lines in NAMES.items():
        if name not in text:
            err.append("not on the pages, remove it from NAMES: %r" % name)
        err += ["%r is on the pages, but %r is not in the menu" % (name, line)
                for line in lines if line not in menu]
        rest = rest.replace(name, "")
    if re.search("[<>]", rest):                 # printed as arrows
        err.append("< or > that is not in NAMES: %r" % re.search(".{0,20}[<>].{0,20}", rest).group(0))
    for const, name in (("OPTM_S_MOUNT", "8:"), ("OPTM_S_CRTROM", "PRG:"), ("OPTM_S_CRTROM", "CRT:")):
        if name + constant(config, const) not in text:
            err.append("%s does not show %s" % (name, const))

    # defaults: shortcut keys ("F13 / F14   Volume down / up" stands for two
    # keys, "F10 (Shift+F9)   Load CRT" for F10) and the settings of the drives
    keys = {}
    for line in pages[1]:
        m = re.match(r" F(9|1[0-4])(?: / F(1[0-4])| \(.*?\))?  +(.*)$", line)
        if m:
            what = re.sub(r" \(.*\)$", "", m.group(3)).split(" / ")
            keys["SC_F" + m.group(1)] = what[0]
            if m.group(2):
                keys["SC_F" + m.group(2)] = what[0].rsplit(" ", 1)[0] + " " + what[-1]
    for key in ("SC_F%d" % n for n in range(9, 15)):
        if not keys.get(key) or keys[key] != std.get(M.G[key]):
            err.append("%s: the page says %r, the default is %r" % (key, keys.get(key), std.get(M.G[key])))
    for phrase, group, default in (
            ("Drive 9 is off until you select a mode", "DRV9_MODE", "Off"),
            ('A reset ejects the disks. To keep them, switch off "Unmount on reset"', "DRV8_UNMOUNT", "Unmount on reset"),
            ('A reset ejects the disks. To keep them, switch off "Unmount on reset"', "DRV9_UNMOUNT", "Unmount on reset")):
        if phrase not in text:
            err.append("not on the pages, adapt this test: %r" % phrase)
        elif std.get(M.G[group]) != default:
            err.append("%r is on the pages, but the default is %r" % (phrase, std.get(M.G[group])))

    # folder, files and the link to the user's guide
    first = " ".join(line.strip() for line in pages[0])
    folder, cfg = constant(config, "DIR_START"), constant(config, "CFG_FILE")
    for what in (" " + cfg.replace(folder + "/", "") + " ",
                 "Commodore 64 for MEGA65 " + version + " ", GUIDE):
        if what not in first:
            err.append("page 1 does not have %r" % what)
    for num, lines in enumerate(pages, 1):
        err += ["page %d: the folder is %s: %r" % (num, folder, line) for line in lines
                for path in re.findall(r" (/\w+)", line) if path != folder]
    if text.count(" " + folder) < 2:
        err.append("the folder %s is not on the pages" % folder)
    for rom in ("JIFFY_DOS_C64", "JIFFY_DOS_C1541", "JIFFY_DOS_C1581"):
        name = constant(GLOBALS, rom).replace(folder + "/", "")
        if " " + name + " " not in text:
            err.append("not on the pages: %s" % name)
    return pages, err


# ---------------------------------------------------------------------------
# 2. Other versions
# ---------------------------------------------------------------------------

def check_versions(config):
    """check_pages with other values of CORE_VERSION; a version that is fixed
    text stays on its page"""
    src, err = open(config, encoding="latin-1").read(), []
    rx = re.compile(r'(constant\s+CORE_VERSION\s*:\s*string\s*:=\s*")[^"]*(")')
    if len(rx.findall(src)) != 1:
        return ["CORE_VERSION not found in config.vhd"]
    real = constant(config, "CORE_VERSION")
    work = tempfile.mkdtemp(prefix="help_test_")
    try:
        path = os.path.join(work, "config.vhd")
        for version in VERSIONS:
            with open(path, "w", encoding="latin-1") as f:
                f.write(rx.sub(lambda m: m.group(1) + version + m.group(2), src))
            raw = read_pages(path)
            found = check_pages(path, raw)[1]
            if real not in version:
                found += ["%s still shows %s" % ("page %d" % n if n else "the welcome screen", real)
                          for n, text in enumerate(raw) if real in text]
            err += ["with CORE_VERSION %s: %s" % (version, e) for e in found]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return err


# ---------------------------------------------------------------------------
# 3. The title color
# ---------------------------------------------------------------------------

# Made-up pages: "\\n" is a backslash and an n, as in the strings of config.vhd
PAGES_FW = [
    "",
    "==",
    " a=b\\n =\\n = =\\n Title ==",
    "\\n" * (DY - 3) + " last line ==",
    "\\n" * (DY - 2) + " in the frame ==",
    " CR and LF\r\n Title == 1/1",
    " CR and n\rn\\\n Title ==",
    " a backslash is printed with its character: \\==",
    " =\\= and =\r=\\n\\\\n ==",
    " ends with a backslash \\",
    " no title = here\\n nor = = here",
    " the first one ==\\n not this one ==",
]

TESTBED = r"""
#include "{qsysdef}"
#include "{mondef}"

; The devices in RAM: the 4k window shows the page, as the config device does;
; TB_ATR is the attribute RAM of the screen and TB_COPY a copy of the page
M2M$RAMROM_DEV      .EQU 0xB000
M2M$RAMROM_4KWIN    .EQU 0xB001
SCR$SYS_DX          .EQU 0xB002
SCR$SYS_DY          .EQU 0xB003
TB_BADW             .EQU 0xB004     ; writes into the window that are wrong
TB_PTR              .EQU 0xB005     ; next entry of TB_CASES
TB_SP               .EQU 0xB006
TB_SR               .EQU 0xB007
TB_PDEV             .EQU 0xB008     ; device and 4k window that show the..
TB_PSEL             .EQU 0xB009     ; ..page of this case
M2M$RAMROM_DATA     .EQU 0xC000
TB_WIN_END          .EQU 0xD000
TB_ATR              .EQU 0xD000
TB_ATR_SIZE         .EQU 0x0800
TB_COPY             .EQU 0xE000
M2M$VRAM_ATTR       .EQU {vram_attr}
M2M$SA_COL_TTLE     .EQU {col_ttle}
M2M$CONFIG          .EQU {config}
TB_STD              .EQU {col_std}

                .ORG    0x8000

                MOVE    SCR$SYS_DX, R0
                MOVE    {dx}, @R0
                MOVE    SCR$SYS_DY, R0
                MOVE    {dy}, @R0
                MOVE    TB_PTR, R0
                MOVE    TB_CASES, @R0

TB_NEXT         MOVE    TB_PTR, R0
                MOVE    @R0, R1
                MOVE    @R1++, R2               ; R2: page of this case
                RBRA    TB_END, Z
                MOVE    TB_PDEV, R3             ; its device and 4k window
                MOVE    @R1++, @R3
                MOVE    TB_PSEL, R3
                MOVE    @R1++, @R3
                MOVE    R1, @R0

                ; the copy of the page: zeros, then the page
                MOVE    TB_COPY, R4
                MOVE    0x1000, R5
TB_CLR          MOVE    0, @R4++
                SUB     1, R5
                RBRA    TB_CLR, !Z
                MOVE    TB_COPY, R4
TB_CPY          MOVE    @R2++, @R4++
                RBRA    TB_CPY, !Z

                MOVE    TB_ATR, R3
                MOVE    TB_ATR_SIZE, R5
TB_ATRCLR       MOVE    TB_STD, @R3++
                SUB     1, R5
                RBRA    TB_ATRCLR, !Z

                MOVE    TB_PDEV, R3             ; the page is selected
                MOVE    M2M$RAMROM_DEV, R4
                MOVE    @R3, @R4
                MOVE    TB_PSEL, R3
                MOVE    M2M$RAMROM_4KWIN, R4
                MOVE    @R3, @R4
                RSUB    TB_MAPWIN, 1
                MOVE    TB_BADW, R3
                MOVE    0, @R3

                ; the call, with known values in all registers
                MOVE    TB_SP, R3
                MOVE    SP, @R3
                MOVE    TB_SR, R3
                MOVE    SR, @R3
                MOVE    0x1100, R0
                MOVE    0x1101, R1
                MOVE    0x1102, R2
                MOVE    0x1103, R3
                MOVE    0x1104, R4
                MOVE    0x1105, R5
                MOVE    0x1106, R6
                MOVE    0x1107, R7
                MOVE    M2M$RAMROM_DATA, R8
                MOVE    0x2209, R9
                MOVE    0x220A, R10
                MOVE    0x220B, R11
                MOVE    0x220C, R12
                RSUB    _WHS_TITLE, 1
                CMP     0x1100, R0
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1101, R1
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1102, R2
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1103, R3
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1104, R4
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1105, R5
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1106, R6
                RBRA    TB_REGS_BAD, !Z
                CMP     0x1107, R7
                RBRA    TB_REGS_BAD, !Z
                CMP     M2M$RAMROM_DATA, R8
                RBRA    TB_REGS_BAD, !Z
                CMP     0x2209, R9
                RBRA    TB_REGS_BAD, !Z
                CMP     0x220A, R10
                RBRA    TB_REGS_BAD, !Z
                CMP     0x220B, R11
                RBRA    TB_REGS_BAD, !Z
                CMP     0x220C, R12
                RBRA    TB_REGS_BAD, !Z
                MOVE    TB_SP, R0
                CMP     SP, @R0
                RBRA    TB_REGS_BAD, !Z
                MOVE    TB_SR, R0               ; the register bank
                MOVE    @R0, R0
                XOR     SR, R0
                AND     0xFF00, R0
                RBRA    TB_REGS_BAD, !Z
                XOR     R6, R6                  ; R6: 0 = all as before
                RBRA    TB_COUNT, 1
TB_REGS_BAD     MOVE    1, R6

                ; the cells of the attribute RAM that changed
TB_COUNT        MOVE    TB_ATR, R0
                XOR     R1, R1                  ; R1: index of the cell
                XOR     R2, R2                  ; R2: amount of changed cells
                MOVE    0xFFFF, R3              ; R3: first of them
                MOVE    0xFFFF, R4              ; R4: last of them
                XOR     R5, R5                  ; R5: not the title color
TB_CNT_1        CMP     TB_STD, @R0
                RBRA    TB_CNT_3, Z
                ADD     1, R2
                CMP     0xFFFF, R3
                RBRA    TB_CNT_2, !Z
                MOVE    R1, R3
TB_CNT_2        MOVE    R1, R4
                CMP     M2M$SA_COL_TTLE, @R0
                RBRA    TB_CNT_3, Z
                ADD     1, R5
TB_CNT_3        ADD     1, R0
                ADD     1, R1
                CMP     TB_ATR_SIZE, R1
                RBRA    TB_CNT_1, !Z

                ; one line per case
                MOVE    S_T, R8
                SYSCALL(puts, 1)
                MOVE    R6, R8                  ; registers
                RSUB    PRHEX, 1
                MOVE    M2M$RAMROM_DEV, R8      ; selected device and window
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    M2M$RAMROM_4KWIN, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    TB_BADW, R8             ; wrong writes
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    R2, R8                  ; changed cells: amount, ..
                RSUB    PRHEX, 1
                MOVE    R3, R8                  ; .. first, ..
                RSUB    PRHEX, 1
                MOVE    R4, R8                  ; .. last, ..
                RSUB    PRHEX, 1
                MOVE    R5, R8                  ; .. with another value
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RBRA    TB_NEXT, 1

TB_END          MOVE    S_END, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

; print a blank and R8 as four hex digits; keeps all registers
PRHEX           MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET

S_T             .ASCII_W "T"
S_BLANK         .ASCII_W " "
S_END           .ASCII_W "END\n"

; ----------------------------------------------------------------------------
; The 4k window shows what is selected: the page (TB_PDEV, TB_PSEL), the
; attribute RAM (M2M$VRAM_ATTR, window 0), or nothing. Keeps all registers.
; ----------------------------------------------------------------------------
TB_MAPWIN       MOVE    R0, @--SP
                MOVE    R1, @--SP
                MOVE    R2, @--SP
                MOVE    R3, @--SP
                MOVE    R4, @--SP
                MOVE    M2M$RAMROM_DATA, R0     ; R0: runs through the window
                MOVE    0x1000, R2              ; R2: words to go
                MOVE    M2M$RAMROM_DEV, R1
                MOVE    @R1, R1                 ; R1: selected device
                MOVE    M2M$RAMROM_4KWIN, R3
                MOVE    @R3, R3                 ; R3: selected window
                MOVE    TB_PDEV, R4
                CMP     @R4, R1
                RBRA    _TBM_ATR, !Z
                MOVE    TB_PSEL, R4
                CMP     @R4, R3
                RBRA    _TBM_ATR, !Z
                MOVE    TB_COPY, R4             ; the page
_TBM_PAGE       MOVE    @R4++, @R0++
                SUB     1, R2
                RBRA    _TBM_PAGE, !Z
                RBRA    _TBM_RET, 1
_TBM_ATR        CMP     M2M$VRAM_ATTR, R1
                RBRA    _TBM_NONE, !Z
                CMP     0, R3
                RBRA    _TBM_NONE, !Z
                MOVE    TB_ATR, R4              ; the attribute RAM..
                MOVE    TB_ATR_SIZE, R2
_TBM_ATR_1      MOVE    @R4++, @R0++
                SUB     1, R2
                RBRA    _TBM_ATR_1, !Z
                MOVE    0x1000, R2              ; ..and nothing behind it
                SUB     TB_ATR_SIZE, R2
_TBM_NONE       MOVE    0, @R0++
                SUB     1, R2
                RBRA    _TBM_NONE, !Z
_TBM_RET        MOVE    @SP++, R4
                MOVE    @SP++, R3
                MOVE    @SP++, R2
                MOVE    @SP++, R1
                MOVE    @SP++, R0
                RET

; ----------------------------------------------------------------------------
; The trap behind every write through a register in the extracted code. The
; entries push SR and R0 and load R0 with the address of the write. After a
; write to the device or to the window register, the window shows what is
; selected now. A write into the window reaches the attribute RAM if it is
; selected, with the 4k window 0; every other write into the window is
; counted in TB_BADW and has no effect.
; ----------------------------------------------------------------------------
{trap_entries}

_TBW_COMMON     MOVE    R1, @--SP
                MOVE    R2, @--SP
                CMP     M2M$RAMROM_DEV, R0
                RBRA    _TBW_MAP, Z
                CMP     M2M$RAMROM_4KWIN, R0
                RBRA    _TBW_MAP, Z
                CMP     M2M$RAMROM_DATA, R0
                RBRA    _TBW_RET, N             ; below the window
                CMP     TB_WIN_END, R0
                RBRA    _TBW_RET, !N            ; above the window
                MOVE    R0, R1
                SUB     M2M$RAMROM_DATA, R1     ; R1: offset in the window
                MOVE    M2M$RAMROM_4KWIN, R2
                CMP     0, @R2
                RBRA    _TBW_BAD, !Z
                MOVE    M2M$RAMROM_DEV, R2
                CMP     M2M$VRAM_ATTR, @R2
                RBRA    _TBW_BAD, !Z
                CMP     TB_ATR_SIZE, R1
                RBRA    _TBW_BAD, !N            ; behind the attribute RAM
                ADD     TB_ATR, R1
                MOVE    @R0, @R1
                RBRA    _TBW_RET, 1
_TBW_BAD        MOVE    TB_BADW, R2
                ADD     1, @R2
_TBW_MAP        RSUB    TB_MAPWIN, 1
_TBW_RET        MOVE    @SP++, R2
                MOVE    @SP++, R1
                MOVE    @SP++, R0
                MOVE    @SP++, SR
                ABRA    @SP++, 1

; ----------------------------------------------------------------------------
; _WHS_TITLE of M2M/rom/whs.asm
; ----------------------------------------------------------------------------
{code}

; ----------------------------------------------------------------------------
; The pages
; ----------------------------------------------------------------------------
; per case: the page, its device and its 4k window
TB_CASES
{cases}
                .DW     0
{pages}
"""


def title_line(text):
    """The line of the screen that gets the title color: the first one in
    which SCR$PRINTSTR prints two "=" next to each other, or None"""
    line, before, i = 1, "", 0
    while i < len(text):
        c, i = text[i], i + 1
        if c in "\\\r":                         # a new line, or two characters are printed
            if i == len(text):
                return None
            c, i, before = text[i], i + 1, ""
            if c in "n\n":
                line += 1
                if line > DY - 2:
                    return None
                continue
        if c == "=" and before == "=":
            return line
        before = c
    return None


def title_code():
    """_WHS_TITLE as it is in whs.asm"""
    m = re.search(r"^_WHS_TITLE\b.*?^_WHS_TL_RET\b[^\n]*\n[^\n]*\bRET\b[^\n]*\n",
                  open(WHS).read(), re.S | re.M)
    if not m:
        raise RuntimeError("_WHS_TITLE not found in M2M/rom/whs.asm")
    return m.group(0)


def check_title(raw, code=None):
    """Runs _WHS_TITLE (or a mutant of it) on the pages raw and on PAGES_FW"""
    for tool in (W.ASM, EMULATOR, MONITOR):
        if not os.path.exists(tool):
            raise RuntimeError("%s is missing: build the QNICE tools, see README.md" % tool)
    texts = list(raw) + PAGES_FW
    # device and 4k window of each page: the real ones for the real pages; the
    # made-up pages are on two devices, with a window of their own each
    config = W.asm_equ(W.MSYSDEF, "M2M$CONFIG")
    where = [(config, 0x1000 if n == 0 else 0x1100 + n - 1) if n < len(raw) else
             ((config, 0x0007)[n % 2], 0x1200 + n) for n in range(len(texts))]
    traps = set()
    code = W.instrument(code or title_code(), traps)
    pages = "\n".join("TB_P%d\n%s" % (n, W.dw_lines([ord(c) for c in text] + [0]))
                      for n, text in enumerate(texts))
    src = TESTBED.format(
        qsysdef=W.QSYSDEF, mondef=W.MONDEF, dx=DX, dy=DY,
        vram_attr="0x%04X" % W.asm_equ(W.MSYSDEF, "M2M$VRAM_ATTR"),
        col_ttle="0x%04X" % W.asm_equ(W.MSYSDEF, "M2M$SA_COL_TTLE"),
        col_std="0x%04X" % W.asm_equ(W.MSYSDEF, "M2M$SA_COL_STD"),
        config="0x%04X" % config,
        trap_entries=W.trap_entries(traps), code=code,
        cases="\n".join("                .DW     TB_P%d, 0x%04X, 0x%04X" % (n, dev, sel)
                        for n, (dev, sel) in enumerate(where)),
        pages=pages)
    work = tempfile.mkdtemp(prefix="help_test_")
    try:
        env = dict(os.environ, QNICE_ASM_NO_ROM="1")
        for tool in ("pbcopy", "xclip"):        # the asm wrapper pipes into one of them
            with open(os.path.join(work, tool), "w") as f:
                f.write("#!/bin/sh\ncat > /dev/null\n")
            os.chmod(os.path.join(work, tool), 0o755)
        env["PATH"] = work + os.pathsep + env.get("PATH", "")
        with open(os.path.join(work, "title.asm"), "w") as f:
            f.write(src)
        r = subprocess.run([W.ASM, "title.asm"], cwd=work, capture_output=True, text=True,
                           timeout=300, env=env)
        out = os.path.join(work, "title.out")
        if not os.path.exists(out) or "rror" in r.stdout:
            return ["_WHS_TITLE: assembly failed: " + (r.stdout + r.stderr)[-300:]]
        if max(int(l.split()[0], 16) for l in open(out) if l.strip()) >= 0xB000:
            return ["_WHS_TITLE: the testbed is too large"]
        try:
            r = subprocess.run([EMULATOR, "-b", "0x8000", MONITOR, out], cwd=work, timeout=120,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True)
        except subprocess.TimeoutExpired:
            return ["_WHS_TITLE: the emulator does not come back"]
    finally:
        shutil.rmtree(work, ignore_errors=True)
    got = [l.split()[1:] for l in r.stdout.splitlines() if l.startswith("T ")]
    if "END" not in r.stdout or len(got) != len(texts):
        return ["_WHS_TITLE: %d of %d results: %r" % (len(got), len(texts), r.stdout[-200:])]
    err = []
    for n, (text, result) in enumerate(zip(texts, got)):
        y = title_line(text)
        cells = [DX - 2, y * DX + 1, y * DX + DX - 2, 0] if y else [0, 0xFFFF, 0xFFFF, 0]
        want = ["%04X" % v for v in [0, where[n][0], where[n][1], 0] + cells]
        if result != want:
            what = ("the welcome screen" if n == 0 else "page %d" % n if n < len(raw)
                    else "made-up page %d %r" % (n - len(raw), text[:30]))
            err.append("_WHS_TITLE, %s: title in line %s: got %s, expected %s" %
                       (what, y, " ".join(result), " ".join(want)))
    return err


def check_call(whs=None):
    """WHS_SHOW_PAGES calls _WHS_TITLE at the right place: the screen is
    cleared, R8 points to the page, and the page is not printed yet"""
    m = re.search(r"^(_WHS_SP_0\b.*?)^_WHS_SP_1\b", whs or open(WHS).read(), re.S | re.M)
    if not m:
        return ["WHS_SHOW_PAGES: nothing found between _WHS_SP_0 and _WHS_SP_1"]
    code = [line.split(";")[0].rstrip() for line in m.group(1).split("\n")]
    calls = [c.group(1) for c in (re.search(r"\bRSUB\s+([\w$]+)", line) for line in code) if c]
    if calls != ["FRAME_FULLSCR", "WHS_PAGE_GET", "_WHS_TITLE", "SCR$PRINTSTR"]:
        return ["WHS_SHOW_PAGES calls %s between _WHS_SP_0 and _WHS_SP_1" % ", ".join(calls)]
    first = next(n for n, line in enumerate(code) if "WHS_PAGE_GET" in line)
    last = next(n for n, line in enumerate(code) if "SCR$PRINTSTR" in line)
    return ["WHS_SHOW_PAGES changes R8 between WHS_PAGE_GET and SCR$PRINTSTR: " + line.strip()
            for line in code[first + 1:last]
            if re.search(r",\s*@?(--)?R8(\+\+)?$", line) and not re.match(r"\s*CMP\b", line)]


def printstr_rules():
    """The code of SCR$PRINTSTR without comments, as one number"""
    m = re.search(r"^SCR\$PRINTSTR\b.*?^_PS_RET\b", open(SCREEN).read(), re.S | re.M)
    code = [" ".join(line.split(";")[0].split()) for line in m.group(0).split("\n")] if m else []
    return hashlib.sha256("\n".join(c for c in code if c).encode()).hexdigest()[:16]


def check_printstr():
    """_WHS_TITLE and title_line() find the lines of a page as SCR$PRINTSTR
    does. They were written for the SCR$PRINTSTR with this number."""
    if printstr_rules() == PRINTSTR:
        return []
    return ["SCR$PRINTSTR changed: if it starts a new line in another way now, change _WHS_TITLE and "
            "title_line(), too; then set PRINTSTR to %r" % printstr_rules()]


# ---------------------------------------------------------------------------
# Mutants
# ---------------------------------------------------------------------------

# (description, old text, new text) in config.vhd; a tuple of old texts and a
# tuple of new texts lets two texts change places
MUTANTS = [
    ("the welcome screen touches the frame",
     '" back has higher precedence than the\\n"', '" back has a higher precedence than the card\\n"'),
    ("a line that touches the frame",
     '" Enter              Open, mount or load\\n"', '" Enter              Open, mount or load one\\n"'),
    ("a line that starts at the frame", '" User\'s guide:', '"User\'s guide:'),
    ("the last line touches the frame",
     '"\\n Cursor left: Previous page', '"\\n\\n Cursor left: Previous page'),
    ("a version name that is too long for page 1",
     "for MEGA65 \" & CORE_VERSION & \"\\n\" &", "for MEGA65 Version \" & CORE_VERSION & \"\\n\" &"),
    ("a title line that is too short", '"\\n Keys ===', '"\\n Keys =='),
    ("a page without a title line",
     '"\\n Picture ============================= 5/7\\n\\n" &', '"\\n Picture:\\n\\n" &'),
    ("a second line with ==", '" In the menu:\\n"', '" In the menu ==\\n"'),
    ("a subheadline with a line of dashes", '" In the menu:\\n"', '" In the menu ---------\\n"'),
    ("spaces that reach the frame",
     '" Enter              Open, mount or load\\n"', '" Enter              Open, mount or load    \\n"'),
    ("a welcome screen with ==",
     '" Powered by MiSTer2MEGA65\\n\\n\\n" &', '" Powered by MiSTer2MEGA65 ==\\n\\n\\n" &'),
    ("two pages in the wrong order", "(HELP_1_START, HELP_2_START, HELP_3_START,",
     "(HELP_1_START, HELP_3_START, HELP_2_START,"),
    ("a page that is cut off", "HELP_5'length, HELP_6'length,", "HELP_5'length, HELP_5'length,"),
    ("a page that cannot be reached", "(page_count    => 7,", "(page_count    => 6,"),
    ("a menu item in quotes has a new name", '" Flip joystick ports\\n"', '" Swap joystick ports\\n"'),
    ("a menu item in NAMES has a new name", '" Smart\\n"', '" Clever\\n"'),
    ("a submenu has a new name", '" Kernal: %s\\n"', '" ROM: %s\\n"'),
    ("a menu item is in another submenu", ('" Turbo mode\\n"', '" HDMI Options\\n"'),
     ('" HDMI Options\\n"', '" Turbo mode\\n"')),
    ("a path that does not exist", '" Kernal > JiffyDOS:', '" Model > JiffyDOS:'),
    ("angle brackets that are printed as arrows", '" User\'s guide: ', '" <Guide>: '),
    ("another folder", "The config file must be in /c64 ", "The config file must be in /c65 "),
    ("another text for an empty drive", '"<Mount Drive>"', '"<Mount Disk>"'),
    ("another default for F9", "OPTM_G_SC_F9         + OPTM_G_STDSEL,", "OPTM_G_SC_F9,"),
    ("page 2 says another default for F12",
     '" F12 (Shift+F11)    Load PRG\\n"', '" F12 (Shift+F11)    Load CRT\\n"'),
    ("a reset keeps the disk of drive 8 by default",
     "OPTM_G_DRV8_UNMOUNT  + OPTM_G_SINGLESEL + OPTM_G_STDSEL,", "OPTM_G_DRV8_UNMOUNT  + OPTM_G_SINGLESEL,"),
    ("another name of the config file", '"/c64/c64mega65-"', '"/c64/c64core-"'),
    ("the link to the user's guide is gone", GUIDE, "https://mega65.org"),
    # only the other versions catch these two; <version> stands for the value of CORE_VERSION
    ("the name of the config file as fixed text",
     '"    c64mega65-" & CORE_VERSION & ".cfg\\n"', '"    c64mega65-<version>.cfg\\n"'),
    ("the version in the first line as fixed text",
     '"\\n Commodore 64 for MEGA65 " & CORE_VERSION & "\\n" &', '"\\n Commodore 64 for MEGA65 <version>\\n" &'),
    ("the version as fixed text on page 7",
     '" The config file must be in /c64 (page 1).\\n"', '" The file of <version> is in /c64?\\n"'),
    ("the version as fixed text in the welcome screen",
     '"\\n Commodore 64 for MEGA65 " & CORE_VERSION & "\\n\\n" &', '"\\n Commodore 64 for MEGA65 <version>\\n\\n" &'),
]

# (description, old text, new text) in _WHS_TITLE
MUTANTS_FW = [
    ("the color starts in the frame",
     "                ADD     1, R2                   ; ..line that R0 is in\n", ""),
    ("the color reaches the frame on the right",
     "SUB     2, R1                   ; R1: width", "SUB     1, R1                   ; R1: width"),
    ("a title in the frame at the bottom counts",
     "SUB     2, R4                   ; R4: lines", "SUB     1, R4                   ; R4: lines"),
    ("a single = is a title",
     "CMP     '=', @R0                ; two of them", "CMP     '=', R3                 ; two of them"),
    ("backslash and n is no new line", "CMP     'n', R3", "CMP     'm', R3"),
    ("LF is no new line", "CMP     0x000A, R3", "CMP     0x000B, R3"),
    ("CR is not seen", "CMP     0x000D, R3", "CMP     0x000E, R3"),
    ("the line is not counted",
     "_WHS_TL_2A      ADD     R1, R2                  ; next line",
     "_WHS_TL_2A      ADD     0, R2                   ; next line"),
    ("the character behind a backslash is skipped",
     "RBRA    _WHS_TL_3, !Z           ; no: it is printed", "RBRA    _WHS_TL_1, !Z           ; no: it is printed"),
    ("the standard color instead of the title color",
     "MOVE    M2M$SA_COL_TTLE, @R2++", "MOVE    TB_STD, @R2++"),
    ("the attribute RAM is not selected", "                MOVE    M2M$VRAM_ATTR, @R4\n", ""),
    ("the 4k window 0 is not selected", "                MOVE    0, @R6\n", ""),
    ("the device is not selected again",
     "MOVE    R5, @R4                 ; show the page again", "MOVE    R5, R5                  ; show the page again"),
    ("the 4k window is not selected again", "                MOVE    R7, @R6\n", ""),
    ("the registers of the caller are used", ("_WHS_TITLE      INCRB\n", "_WHS_TL_RET     DECRB\n"),
     ("_WHS_TITLE      XOR     R0, R0\n", "_WHS_TL_RET     XOR     R0, R0\n")),
    ("the config device is selected again, whatever was selected",
     "MOVE    R5, @R4                 ; show the page again", "MOVE    M2M$CONFIG, @R4         ; show the page again"),
    ("the page is read while the attribute RAM is selected",
     ("_WHS_TITLE      INCRB\n", "_WHS_TL_RET     DECRB\n"),
     ("_WHS_TITLE      INCRB\n                MOVE    M2M$RAMROM_DEV, R4\n                MOVE    @R4, @--SP\n"
      "                MOVE    M2M$VRAM_ATTR, @R4\n",
      "_WHS_TL_RET     MOVE    M2M$RAMROM_DEV, R4\n                MOVE    @SP++, @R4\n                DECRB\n")),
]

# (description, old text, new text) in whs.asm, for the call of _WHS_TITLE
CALL = "                RSUB    _WHS_TITLE, 1           ; title color for the title\n"
MUTANTS_CALL = [
    ("no call", CALL, ""),
    ("before the screen is cleared", ("_WHS_SP_0       RSUB    FRAME_FULLSCR, 1\n", CALL),
     ("_WHS_SP_0       RSUB    _WHS_TITLE, 1\n                RSUB    FRAME_FULLSCR, 1\n", "")),
    ("after the page is printed", (CALL, "                RSUB    SCR$PRINTSTR, 1         ; show page content\n"),
     ("                RSUB    SCR$PRINTSTR, 1         ; show page content\n", CALL)),
    ("R8 does not point to the page any more", CALL, "                MOVE    R2, R8\n" + CALL),
]


def apply(text, old, new):
    """The text with old replaced by new, or None if old is not there exactly
    once. Tuples are replaced in two steps, so that two texts can change places."""
    olds, news = ([old], [new]) if isinstance(old, str) else (old, new)
    if any(text.count(o) != 1 for o in olds):
        return None
    for n, o in enumerate(olds):
        text = text.replace(o, "@%d@" % n)
    for n, t in enumerate(news):
        text = text.replace("@%d@" % n, t)
    return text


def mutate(raw):
    src = open(CONFIG, encoding="latin-1").read()
    version = constant(CONFIG, "CORE_VERSION")
    work, survived = tempfile.mkdtemp(prefix="help_test_"), 0

    def report(name, err):
        print("%s %s%s" % ("KILLED  " if err else "SURVIVED", name, ": " + err[0][:100] if err else ""))
        return not err

    try:
        path = os.path.join(work, "config.vhd")
        for name, old, new in MUTANTS:
            if isinstance(new, str):
                new = new.replace("<version>", version)
            text = apply(src, old, new)
            if text is None:
                print("SETUP ERROR: %s" % name)
                survived += 1
                continue
            with open(path, "w", encoding="latin-1") as f:
                f.write(text)
            try:
                err = check_pages(path)[1] or check_versions(path)
            except RuntimeError as e:
                print("SETUP ERROR (%s): %s" % (e, name))
                survived += 1
                continue
            survived += report(name, err)
        code = title_code()
        for name, old, new in MUTANTS_FW:
            text = apply(code, old, new)
            if text is None:
                print("SETUP ERROR: %s" % name)
                survived += 1
                continue
            survived += report("_WHS_TITLE: " + name, check_title(raw, text))
        whs = open(WHS).read()
        for name, old, new in MUTANTS_CALL:
            text = apply(whs, old, new)
            if text is None:
                print("SETUP ERROR: %s" % name)
                survived += 1
                continue
            survived += report("the call of _WHS_TITLE: " + name, check_call(text))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return survived


def main():
    if not GHDL:
        sys.exit("ghdl not found")
    raw = read_pages(CONFIG)
    pages, err = check_pages(CONFIG, raw)
    if "--show" in sys.argv:
        for lines in pages:
            print("+" + "-" * (DX - 2) + "+")
            for line in lines[1:] + [""]:
                print("|" + line.ljust(DX - 2) + "|")
        print("+" + "-" * (DX - 2) + "+")
    err += check_versions(CONFIG) + check_title(raw) + check_call() + check_printstr()
    for e in err:
        print("FAIL: " + e)
    survived = 0 if err or "--no-mutants" in sys.argv else mutate(raw)
    if err or survived:
        sys.exit("HELP TEST: FAIL")
    print("HELP TEST: OK (%d pages, %d characters, title in line %s)" % (
        len(pages), sum(len("\\n".join(lines[1:])) for lines in pages),
        ", ".join(str(title_line(text)) for text in raw[1:])))


if __name__ == "__main__":
    main()
