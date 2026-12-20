# Firmware tests

The tests in this folder check the Shell, the firmware of QNICE that draws the
on-screen menu and the file browser and talks to the SD card. They run the
real assembly code on your computer: no MEGA65, no JTAG cable, no Vivado. How
the firmware works: [firmware.md](../../../doc/developers/firmware.md) and
[menu.md](../../../doc/developers/menu.md); how we test the rest of the core:
[testing.md](../../../doc/developers/testing.md). There are three kinds of
tests:

* **Emulator tests.** Most tests run in the QNICE emulator. A Python runner
  cuts the routines under test out of the sources (or includes the whole
  file), links them against stubs that print a line for every call into the
  hardware or into other parts of the Shell, runs the program and compares
  the output with what an independent Python model expects: the test program
  prints, the runner decides. Then it applies mutants, small defects in a copy
  of the code. Every mutant must make the comparison fail.
* **Simulations.** The emulator has no M2M devices, no video RAM and no menu
  register. Three tests therefore simulate the real QNICE CPU inside the real
  `M2M/vhdl/qnice_wrapper.vhd` (or `qnice.vhd`) with GHDL or nvc.
* **Static checks** of the sources and of the build output.

```text
   ../*.asm  --cut-->  testbed.asm + stubs  --asm-->  .out  --qnice -b-->  output
                                                                             |
   Python model of the intended behavior  ------------>  expected  --compare-+
```

## Setup

The binaries of QNICE are not in git, so every clone has to build its own,
for its own platform. If you built the tool chain with `make-toolchain.sh`
([doc/developers.md](../../../doc/developers.md)), you are done. Otherwise
these four parts are all that the tests need (a few seconds; the Monitor has
to come before the emulator):

```bash
cd M2M/QNICE
cc assembler/qasm.c -o assembler/qasm
cc assembler/qasm2rom.c -o assembler/qasm2rom -std=c99
( cd monitor && ./compile_and_distribute.sh )
( cd emulator && bash make.bash )
```

After copying a clone to another computer, check `file M2M/QNICE/assembler/qasm`
and build again if the platform does not match.

The simulations need [GHDL](https://github.com/ghdl/ghdl), and
`browser_scroll_test.py` prefers [nvc](https://github.com/nickg/nvc), which is
several times faster on that design. Without a simulator these tests print
`SKIP` and end with exit code 0, so check the output when you rely on them.

The asm wrapper of QNICE copies its output to the clipboard (`pbcopy` or
`xclip`). Without a desktop, put no-op scripts of these names first in `PATH`.

## Running the tests

All of them, one after the other, with one line per test:

```bash
python3 CORE/vhdl/test/suites.py all-fw fw
```

`all-fw` names the folder of the logs (in the temporary folder of the
system), `JOBS=4` in front gives the simulations four processes. This takes
about ten minutes, most of it `browser_scroll_test.py`.

A single test runs from anywhere in the repository, for example
`python3 M2M/rom/tests/keyrepeat_test.py`. A runner that passes ends with exit
code 0 and says `RESULT: PASS`, `PASS` or `OK` in its last lines. Many have
`--keep` (keep the work folder with the testbed and the traces) and
`--no-mutants`; the header of each script lists its options.

Many tests assemble in this folder, and the asm wrapper of QNICE uses a fixed
temporary file. Do not run two of them at the same time in the same clone.
`menu_test.py mutate` changes source files of the Shell while it runs and
restores them at the end: do not edit anything while it runs.

Which tests to run after which change:
[firmware.md](../../../doc/developers/firmware.md), section "How to test a
change". The whole group is cheap enough to run before every commit to the
firmware.

## The tests

Times are from an Apple M5 Max with the default number of jobs.

| Test | What it checks | Time | Needs |
|---|---|---|---|
| `menu_test.py run` | the menu engine of `menu.asm`, `menu_struct.asm` and `optm_deps.asm`: structure, submenus, dependencies, navigation, live texts, against the golden model (five testbeds) | 15 s | emulator |
| `menu_test.py verify` | `config.vhd` and `mega65.vhd` against the golden model: `OPTM_SIZE`, `OPTM_DY`, every line, every `C_MENU_*` constant, the invisible settings, the menu heap, the size of the config file | 2 s | GHDL for the decoder bench of `config.vhd` (optional) |
| `menu_test.py mutate` | that `run` and `verify` catch defects in the menu code, in `config.vhd`, `mega65.vhd` and the model | 18 min | emulator, GHDL |
| `summary_test.py` | the `%s` summaries of the C64 menu (`Model:`, `Kernal:`, `Volume:`) | 1 s | emulator |
| `cfm_test.py` | the register of the menu state (`M2M$CFM_ADDR`, `M2M$CFM_DATA`), the settings and their change detection | 10 s | GHDL |
| `rosm_save_test.py` | the loop over the virtual drives in `ROSM_SAVE` | 10 s | emulator |
| `config_file_test.py` | the invisible settings and the records of the remembered files in the config file | 16 s | emulator, git history |
| `help_test.py` | the help pages behind `About & Help`: margins, title lines, the menu items, keys and file names they mention, other values of `CORE_VERSION`, the title color of `_WHS_TITLE` | 1 min | emulator, GHDL |
| `warnings_test.py` | the warning windows in front of settings with side effects | 1.5 min | emulator |
| `shortcuts_test.py` | the keyboard shortcuts F9 to F14 | 1 s | emulator |
| `next_disk_test.py` | "Next disk": which image of the folder comes next | 1 s | emulator |
| `mount_reject_test.py` | a file that the core rejects changes neither the drive nor its menu line; `HM_KEYREAD`; the hooks of the remembered files | 2 s | emulator |
| `load_wait_test.py` | loading a `.prg` or a `.crt` waits until the drives have saved their data (window "Please wait", Space, Run/Stop, Enter, a new SD card, the firmware without `RELEASE`), also for a preselected file (`HM_PRESELECT`, the restore of the remembered files); disk images as before; nothing between the end of the wait and the reset calls `HANDLE_IO` (static, with the call graph of `bankdepth_test.py`) | 20 s | emulator, `cc`, git history |
| `remember_path_test.py` | the path of the active folder of the remembered files: the real file browser, "Next disk" and the records that they produce, round trip through the FAT32 library | 12 s | emulator |
| `remember_test.py` | the remembered files (issue #32): what changes a record, the switches, the small windows, the restore at the start with its order, its reasons and the four answers of its window, the emergency exit with Run/Stop, no warning window during the restore | 5 min | emulator |
| `saving_text_test.py` | the menu line of a drive while it shows `<Saving>` | 10 s | emulator |
| `hidden_redraw_test.py` | no redraw of the menu in an invisible shortcut session | 1 s | emulator |
| `crt_unload_test.py` | unloading a `.crt` with Space; the remembered `.crt` is forgotten only when it is really unloaded | 30 s | emulator |
| `jiffy_test.py` | the JiffyDOS report and the Kernal summary | 1 s | emulator |
| `keyrepeat_test.py` | the key repeat of cursor up and cursor down | 10 s | emulator |
| `browser_scroll_test.py` | how the file browser draws and scrolls its list | 4 to 6 min | nvc or GHDL |
| `strrom_test.py` | the string ROM build of `make_rom.sh`: every handle, the layout, every use of a handle | 13 s | assembler |
| `strrom_tool_test.py` | `M2M/tools/asm_strrom.sh` with 55 small programs, broken ones included | 5 s | assembler |
| `strrom_sim_test.py` | the string ROM device, `STRROM$OPEN`, `STRROM$CLOSE` and the routines that print a handle | 20 s | GHDL |
| `bankdepth_test.py` | the register bank depth of the Shell: the deepest call chain against the 64 banks of the hardware | 1 s | `cc` |
| `stack_room_test.py` | the memory layout of both builds against the general stack and the stack of the file browser: the room that `STACK_SIZE` asks for, and 64 words above the deepest chains that we know (a file or folder name of 255 characters); needs `make_rom.sh` first | 3 s | assembler |

Every runner explains in its header what it checks, how it works and what a
failure means. Three testbeds have no runner:

* `llist_test.asm` sorts 500 strings with `llist.asm` and prints them
  unsorted, ascending and descending (see "Running a testbed by hand").
* `dirbrowse_test.asm` reads a directory with `dirbrowse.asm`. It runs in the
  emulator with an SD card image (option `-a`, see below) and asks for a path.
* `keyboard_test.asm` needs the MEGA65: the emulator has no M2M keyboard and
  no screen of the on-screen menu.

The folder `fullsystem/` runs the whole firmware on the simulated QNICE system,
with scripted key presses and an SD card image. A scenario takes minutes, but it
sees the whole menu, the SD card, the stack and the register banks of the real
CPU: [fullsystem/README.md](fullsystem/README.md).

## Running a testbed by hand

```bash
( cd M2M/rom/tests && ../../QNICE/assembler/asm llist_test.asm )
M2M/QNICE/emulator/qnice -b 0x8000 \
    M2M/QNICE/monitor/monitor.out M2M/rom/tests/llist_test.out < /dev/null
```

`-b` loads the `.out` files, sets the stack pointer like the cold start of the
Monitor does, starts at the given address and runs until `HALT`, an error,
CTRL-C or the end of the input (exit codes 0, 1, 130). A program that uses
`SYSCALL` needs `monitor.out`. A program that runs away and never reads the
input spins forever, so a script needs a timeout. `-a` followed by a file name
attaches an SD card image; if the environment variable `QNICE_SD_LOG` names a
file, the emulator writes one line per block access into it
(`M2M/QNICE/test_programs/fat32_chain.py` builds card images in Python and
judges a run by that log). If `qnice -h` does not mention `-b`, the emulator
is older than the tests: build it again. The emulator has 256 register banks, the hardware
64: only `bankdepth_test.py` notices when the firmware nests too deep.

## Writing a new test

A testbed starts at `0x8000`, includes the code under test, feeds it fixed
data, prints the results with `SYSCALL(puthex, 1)` or `SYSCALL(puts, 1)` and
ends with `SYSCALL(exit, 1)`. This one checks `M2M$CHK_EXT` of `../tools.asm`:

```text
#include "../../QNICE/dist_kit/sysdef.asm"
#include "../../QNICE/dist_kit/monitor.def"

                .ORG    0x8000

                MOVE    NAME, R8                ; "GAME.D64" ends with ".D64"..
                MOVE    EXT_D64, R9
                RSUB    CHECK, 1
                MOVE    NAME, R8                ; ..but not with ".CRT"
                MOVE    EXT_CRT, R9
                RSUB    CHECK, 1
                SYSCALL(exit, 1)                ; back to the Monitor: the run ends

CHECK           RSUB    M2M$CHK_EXT, 1          ; the routine under test
                MOVE    SR, R8                  ; print the Carry flag (bit 2)
                AND     0x0004, R8
                SYSCALL(puthex, 1)
                SYSCALL(crlf, 1)
                RET

NAME            .ASCII_W "GAME.D64"
EXT_D64         .ASCII_W ".D64"
EXT_CRT         .ASCII_W ".CRT"

#include "chk_ext_code.asm"                     ; cut out of ../tools.asm
```

`tools.asm` needs many symbols of the Shell, so the runner cuts the routine
out of it on every run, and the test always checks the code of today:

```python
#!/usr/bin/env python3
import os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
QNICE = os.path.join(HERE, "..", "..", "QNICE")

src = open(os.path.join(HERE, "..", "tools.asm")).read()
code = src[src.index("M2M$CHK_EXT     INCRB"):src.index("; M2M$RPL_S")]
open(os.path.join(HERE, "chk_ext_code.asm"), "w").write(code)

subprocess.run([os.path.join(QNICE, "assembler", "asm"), "chk_ext_test.asm"],
               cwd=HERE, check=True, capture_output=True)
r = subprocess.run([os.path.join(QNICE, "emulator", "qnice"), "-b", "0x8000",
                    os.path.join(QNICE, "monitor", "monitor.out"),
                    os.path.join(HERE, "chk_ext_test.out")],
                   stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   timeout=30)
got = r.stdout.split("QMON>")[0].split()
print("RESULT: PASS" if got == ["0004", "0000"] else "RESULT: FAIL %s" % got)
```

The Monitor prints its prompt `QMON>` after the exit, so the runner cuts it
off. A real test computes the expected output with a model of its own instead
of a constant, checks that the registers of the caller survive, and applies
mutants. Some rules that save time:

* No apostrophes and no unpaired double quotes in comments: the asm wrapper
  runs the C preprocessor, which takes them for character constants.
* Generated files (`.out`, `.lis`, cut code, fixtures) belong into
  `.gitignore` or into a temporary folder; a test that may run next to
  another one should assemble in a folder of its own.
* Add the new test to `CORE/vhdl/test/suites.py`, to the table above and to
  [testing.md](../../../doc/developers/testing.md).

## When the menu changes

The golden model in `menu_test.py` describes the C64 menu a second time, in
Python, and the tests compare `config.vhd`, `mega65.vhd` and the firmware with
it. So every change of the menu is made twice.

1. Change `OPTM_ITEMS` and `OPTM_GROUPS` in `CORE/vhdl/config.vhd`.
2. Make the same change in `V6_MENU` at the top of `menu_test.py`: one tuple
   `(label, group name or None, [flags])` per line of the menu, in the same
   order. The flags are the `OPTM_G_*` names without the prefix (`STDSEL`,
   `LINE`, `HEADLINE`, `SINGLESEL`, ...); a submenu starts with a line that
   has `OPEN` instead of the flag list and ends with a line with `CLOSE`.
   A new group gets its number in the dict `G`.
3. A menu bit that `mega65.vhd` reads gets an entry in the table `C_MENU`:
   name of the constant, group and position within the group. The model
   computes the index, you never type it.
4. `python3 M2M/rom/tests/menu_test.py vhdl` prints the size and the height of
   the menu and every `C_MENU_*` constant. A new line moves the bits of all
   lines behind it: take over `OPTM_SIZE`, `OPTM_DY` and the constants.
5. `python3 M2M/rom/tests/menu_test.py verify` has to pass. It also checks
   the menu heap, `MENU_HEAP_SIZE` in `CORE/m2m-rom/m2m-rom.asm`, and the
   numbers in the comments above it and at the stack there: update them.
   Enlarge the heap only when `verify` asks for it, every word of it is taken
   from the file browser. `stack_room_test.py` fails when the longer menu
   leaves the general stack too little room.
6. `python3 M2M/rom/tests/menu_test.py run`. The key scripts `nav_script()`
   and `nav4_script()` walk through the C64 menu. If a walk ends on another
   line now, adapt the script; `until(key, line)` presses a key until the
   cursor is on the given line.
7. Run the tests that read the menu as well: `summary_test.py`,
   `warnings_test.py`, `config_file_test.py`, and the bench
   `CORE/vhdl/test/tb_hdmi_raw_menu`. `volume_indices()`,
   `osm_scaling_range()` and `rrnet_range()` in `menu_test.py` read groups of
   the model; adapt them when you change these groups.

How the menu is defined and what the flags mean:
[doc/developers/menu.md](../../../doc/developers/menu.md).
