# Reference file

`vicii-chip-model.c` is an unchanged copy of `vice/src/viciisc/vicii-chip-model.c` from VICE, the Versatile Commodore Emulator, as mirrored at https://github.com/VICE-Team/svn-mirror (branch `main`, commit `72b2ec50a890083ab94f228015bf18904d01298d`, 2026-12-06). It is licensed under the GNU General Public License, version 2 or later; see its header.

`compare.py` reads the cycle tables `cycle_tab_pal` (MOS 6569) and `cycle_tab_ntsc` (MOS 6567R8) from it. The semantics that `compare.py` adds on top of the tables (sprite DMA on and off, idle fetches, the BA delay of CPU-half accesses, line 0) follow `vicii-cycle.c` and `vicii-fetch.c` of the same directory.
