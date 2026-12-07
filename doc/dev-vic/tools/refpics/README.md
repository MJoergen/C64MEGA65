# Measurements in VICE's reference pictures

Small scripts (Python 3 with Pillow) that read the reference pictures of VICE's test `split-tests/modesplit` (`modesplit.prg.png` for the 6569, `modesplit.prg-8565.png`, `modesplit.prg-8565early.png`, `modesplit.prg-ntsc.png`, `modesplit.prg-8562.png`; from https://svn.code.sf.net/p/vice-emu/code/testprogs/VICII/split-tests/modesplit/references/). They map the colors to color indices and print rows or the positions of color regions, so that the pixel at which a mode write takes effect can be compared between chip types and with the VIC-II model of the core.

| Script | Use |
|---|---|
| `ecmwidth.py <png> <first row> <last row>` | prints the rows as color indices |
| `ecmregion.py <png> <first row> <last row>` | start, end and width of the region with the ECM background per row |
| `region2.py`, `runs.py`, `rle.py` | runs of one color per row (black regions of the illegal modes, multicolor region) |
| `imgdiff.py <png a> <png b>` | pixels that differ between two pictures |

Run them with `python3 -I`. The pictures are not part of this folder.
