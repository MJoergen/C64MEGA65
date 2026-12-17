#!/usr/bin/env python3
"""
Test of the built-in help pages ("About & Help", HELP_* in config.vhd).

A GHDL bench reads the pages out of the real config.vhd at the addresses that
WHS_PAGE_GET (M2M/rom/whs.asm) uses. The script places the characters on the
screen like SCR$PRINTSTR (M2M/rom/screen.asm) and checks:

  * layout: one empty character between the text and the frame on all four
    sides, also with a version name of VERSION_MAX characters and also for the
    welcome screen; title line with page number, lines behind the headings,
    footer in the same line
  * content: the menu items that the pages mention exist, at the place in the
    menu that the pages give (NAMES); the default shortcut keys, the defaults
    of the drives, the folder and the file names are right

It cannot know whether a sentence is true: if a feature changes, read the page
about it. Then it applies mutants to config.vhd; each one must be caught.

Usage:  python3 help_test.py [--show] [--no-mutants]
        --show prints the pages
Needs:  ghdl (or the path of it in the environment variable GHDL)

done by sy2002 in 2026 and licensed under GPL v3
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

import menu_test as M

CONFIG = os.path.join(M.REPO, "CORE", "vhdl", "config.vhd")
GLOBALS = os.path.join(M.REPO, "CORE", "vhdl", "globals.vhd")
GHDL = os.environ.get("GHDL") or shutil.which("ghdl")

# The window has 45 x 33 characters including the frame (SHELL_M_DXDY)
FIRST_COL, LAST_COL = 2, 42
FIRST_LINE, LAST_LINE = 2, 30
VERSION_MAX = 13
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


def check(config):
    """Returns the help pages as lists of lines and the list of errors"""
    err, screens = [], []
    menu, std = read_menu(config)
    version = constant(config, "CORE_VERSION")
    raw = read_pages(config)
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
            width = len(line.rstrip())
            if version in line:
                width += max(0, VERSION_MAX - len(version))
            if line[0] != " " or width > LAST_COL or not FIRST_LINE <= y <= LAST_LINE:
                bad(y, "touches the frame")
            if re.search(r"---|===", line) and \
                    (width != LAST_COL or not re.match(r" \S.* (-+|=+ \d+/\d+)$", line)):
                bad(y, "line behind the heading")
        if num == 0:
            continue
        last = len(raw) - 1
        titles = [line for line in lines if "===" in line]
        if len(titles) != 1 or not titles[0].endswith(" %d/%d" % (num, last)):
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


# (description, old text, new text) in config.vhd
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
    ("a heading whose line is too short", '" Drive LED --', '" Drive LED -'),
    ("two pages in the wrong order", "(HELP_1_START, HELP_2_START, HELP_3_START,",
     "(HELP_1_START, HELP_3_START, HELP_2_START,"),
    ("a page that is cut off", "HELP_5'length, HELP_6'length,", "HELP_5'length, HELP_5'length,"),
    ("a page that cannot be reached", "(page_count    => 7,", "(page_count    => 6,"),
    ("a menu item in quotes has a new name", '" Flip joystick ports\\n"', '" Swap joystick ports\\n"'),
    ("a menu item in NAMES has a new name", '" Smart\\n"', '" Clever\\n"'),
    ("a submenu has a new name", '" Kernal: %s\\n"', '" ROM: %s\\n"'),
    ("a menu item is in another submenu", ('" Turbo mode\\n"', '" HDMI Options\\n"'),
     ('" HDMI Options\\n"', '" Turbo mode\\n"')),
    ("a path that does not exist", '" Kernal > JiffyDOS ----', '" Model > JiffyDOS -----'),
    ("angle brackets that are printed as arrows", '" User\'s guide: ', '" <Guide>: '),
    ("another folder", "The config file must be in /c64 ", "The config file must be in /c65 "),
    ("another text for an empty drive", '"<Mount Drive>"', '"<Mount Disk>"'),
    ("another default for F9", "OPTM_G_SC_F9         + OPTM_G_STDSEL,", "OPTM_G_SC_F9,"),
    ("page 2 says another default for F12", '" F12 (Shift+F11)    Load PRG\\n"', '" F12 (Shift+F11)    Load CRT\\n"'),
    ("a reset keeps the disk of drive 8 by default",
     "OPTM_G_DRV8_UNMOUNT  + OPTM_G_SINGLESEL + OPTM_G_STDSEL,", "OPTM_G_DRV8_UNMOUNT  + OPTM_G_SINGLESEL,"),
    ("another name of the config file", '"/c64/c64mega65-"', '"/c64/c64core-"'),
    ("the link to the user's guide is gone", GUIDE, "https://mega65.org"),
]


def mutate():
    src = open(CONFIG, encoding="latin-1").read()
    work, survived = tempfile.mkdtemp(prefix="help_test_"), 0
    try:
        for name, old, new in MUTANTS:
            olds, news = ([old], [new]) if isinstance(old, str) else (old, new)
            if any(src.count(o) != 1 for o in olds):
                print("SETUP ERROR (%s matches): %s" % ([src.count(o) for o in olds], name))
                survived += 1
                continue
            path, text = os.path.join(work, "config.vhd"), src
            for n, o in enumerate(olds):        # in two steps, so that two texts can change places
                text = text.replace(o, "@%d@" % n)
            for n, t in enumerate(news):
                text = text.replace("@%d@" % n, t)
            with open(path, "w", encoding="latin-1") as f:
                f.write(text)
            try:
                _, err = check(path)
            except RuntimeError as e:
                print("SETUP ERROR (%s): %s" % (e, name))
                survived += 1
                continue
            print("%s %s%s" % ("KILLED  " if err else "SURVIVED", name,
                               ": " + err[0][:100] if err else ""))
            survived += not err
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return survived


def main():
    if not GHDL:
        sys.exit("ghdl not found")
    pages, err = check(CONFIG)
    if "--show" in sys.argv:
        for lines in pages:
            print("+" + "-" * 43 + "+")
            for line in lines[1:] + [""]:
                print("|" + line.ljust(43) + "|")
        print("+" + "-" * 43 + "+")
    for e in err:
        print("FAIL: " + e)
    survived = 0 if err or "--no-mutants" in sys.argv else mutate()
    if err or survived:
        sys.exit("HELP TEST: FAIL")
    print("HELP TEST: OK (%d pages, %d characters)" % (len(pages), sum(
        len("\\n".join(lines[1:])) for lines in pages)))


if __name__ == "__main__":
    main()
