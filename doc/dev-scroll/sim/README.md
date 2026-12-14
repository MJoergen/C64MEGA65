# Simulation scenarios of issue #273

The scripts and scenarios with which the numbers of `../STATUS.md` were measured. They run with the full-system simulation of `doc/dev-a22x3/sim/` (its `README.md` describes the tool set and the layout of the work folder): copy the files of this folder into the copy of that tool set (`<work>/out/A/sim`, the scenarios into its `scenarios/`), and put each firmware to measure into `<work>/roms/<name>/` (`m2m-rom.rom`, `m2m-strings.rom` and `m2m-rom.lis` of a `CORE/m2m-rom/make_rom.sh` run).

```
python3 make_sd_long.py 120            # sd/card_long120.blk: /c64 with the config file and 120 entries
python3 make_sd_long.py 400
python3 gen_e1.py                      # scenarios/e1.stim
QSYS_WATCH="_OPTMGK_LOOP,HANDLE_IO"        python3 sim.py run b1 OLD273 --sim nvc --sd sd/card_long120.blk
QSYS_WATCH="_S_INPUT_LOOP,_S_DRAW_DIRLIST" python3 sim.py run b2 OLD273 --sim nvc --sd sd/card_long120.blk
QSYS_WATCH="_OPTMGK_LOOP,HANDLE_IO"        python3 sim.py run s1 NEW273 --sim nvc --sd sd/card_long120.blk
QSYS_WATCH="_S_INPUT_LOOP,_SCROLL_1LN"     python3 sim.py run s2 NEW273 --sim nvc --sd sd/card_long400.blk
QSYS_WATCH="_S_INPUT_LOOP,_S_DRAW_DIRLIST" python3 sim.py run e1 OLD273 --sim nvc --sd sd/card_long120.blk
QSYS_WATCH="_S_INPUT_LOOP,_S_DRAW_DIRLIST" python3 sim.py run e1 NEW273 --sim nvc --sd sd/card_long120.blk
python3 steps.py ../runs/s2/NEW273_nvc
python3 compare_dumps.py ../runs/e1/OLD273_nvc ../runs/e1/NEW273_nvc
```

`OLD273` and `NEW273` stand for the ROM sets of the firmware before and after the change. The label `_SCROLL_1LN` exists in the new firmware only.

| Scenario | Content | What it gave |
|---|---|---|
| `b1` | menu: 20 ms without a key, three single cursor steps | the time of one pass of the key loop of the menu and of a step (run it with either firmware) |
| `b2` | file browser, 120 entries: 20 ms without a key, single cursor steps and pages | the time of one pass of the key loop of the file browser, of a step and of the redraw of the page (run it with either firmware) |
| `s1` | menu at real time: cursor down held for 900 ms, a tap of 150 ms, cursor up held for 330 ms | the step times of the menu (new firmware) |
| `s2` | file browser at real time, 400 entries: cursor down held for 4 s, cursor up for 600 ms, a tap of 100 ms | the step times through the whole acceleration, the cost of a one-line scroll, the passes of the key loop while a key is held (new firmware) |
| `e1` (generated) | file browser, 120 entries: 208 single keys with a dump of the video RAM after each | the dumps of the old and of the new firmware are identical |

The scenarios switch the cycle counter to real time (`cycspeed 1`) before they hold a key: the key repeat is measured with that counter. A simulated second takes about seven minutes on an idle computer (nvc), the boot is 0.72 s, and `s2` simulates 6.2 s.

`steps.py` lists the steps of every phase in which a key is held, with the distance of two steps in counts of `IO$CYC_MID`, which are the numbers of the repeat profiles in `M2M/rom/keyboard.asm`, and the passes of the watched loop between two dumps. `compare_dumps.py` compares the video RAM dumps of two runs. The old speed of the key repeat follows from the pass times: 32768 passes until the first repeat and 4096 between two repeats.
