# The RAM under the CPU port

Two test programs from the test suite of VICE for GitHub issue #272. A 6510 write to `$00` or `$01` goes into the port of the CPU; the RAM cell underneath is written, too, but not with the CPU's byte: the 6510 does not drive the data bus in that cycle, so the cell gets what the bus still holds, which is the byte that the VIC-II fetched in the first half of the cycle. The CPU cannot read the two cells (it reads its port), but the VIC-II can show them, and both programs read them back through sprite collisions.

| File | From the VICE test suite | Passed | Failed |
|---|---|---|---|
| `ram0001-test1.prg` | `testprogs/general/ram0001/test1.prg` | green stripe at the top of the border | light red stripe |
| `ef2-inst4a.prg` | `testprogs/general/fuxxortest/ef2-inst4a.prg` | green border after about half a second | red border |

Both are started with `RUN`. `ram0001-test1.prg` works in PAL and in NTSC, `ef2-inst4a.prg` in PAL only (in NTSC it waits forever for a raster line that does not exist there). `ram0001-test1.prg` writes the two cells once per frame in the border, where the VIC-II fetches `$3FFF`, and checks one of them per frame, in turn, so it runs until the C64 is reset. `ef2-inst4a.prg` writes them in two cycles in which the VIC-II fetches sprite pointers and checks once; it is the first test of "instance 4" of Emu-Fuxx0r v2 by Plush (https://csdb.dk/release/?id=55745), a tool that lets a program refuse to run on an emulator.

Both pass in VICE's `x64sc`, the emulator that is the reference for this behavior, and in the simulation of the core (`CORE/vhdl/test/tb_cpuport`). A real C64 stores the VIC-II's byte because nothing drives the data bus during such a write, and the effect is reported to be less clean on some machines (`doc/developers/pla.md`, section "Known differences").

The files are unchanged copies from the repository of the VICE project, https://svn.code.sf.net/p/vice-emu/code/testprogs/general/ (revision 46546), where their sources are (`ram0001/test1.s`, `fuxxortest/ef2-inst4a.asm`). VICE is free software under the GPL, version 2 or later; its folder of test programs states no license of its own, and `ef2-inst4a` is the VICE team's stand-alone version of a test of Emu-Fuxx0r. SHA-256:

```
c1c12d2ea4d1fef9a78115ba19540957b7a6b1f15bccb8ff60c439416d0a8dc7  ram0001-test1.prg
2e4ae4e72364ca2ab766f37f40ffbd178262e7269a8d026511fe8f9af192456d  ef2-inst4a.prg
```

The simulation bench `CORE/vhdl/test/tb_cpuport` runs both on the RTL of the core.
