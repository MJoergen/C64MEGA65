# Virtual TeensyROM on the real RTL: results (2026-12-06)

A behavioral TeensyROM, timed in nanoseconds as its firmware is, attached to the real RTL in simulation. Files in `../sim/`: `stage1_tick_table.md` (measured tick table with evidence), `runs/windows_*.json` (sweeps), `tools/mk_tables.py <variant> <PAL|NTSC>` (prints the tables below; the environment variable `CARTPORT_SIM_WORK` has to point to the folder that holds `runs/`), `bench/` (generator of the bench: the `tb_vicdma` bench of the repo plus the TeensyROM and a port model), `tools/mk_vicdma_variant.py` (the text substitution of the what-if variants).

RTL: branch reu1764 @ 48350ef, submodule 98492d1, unchanged. Model defaults: FPGA clock edge to cartridge pin 12 ns, cartridge pin to FPGA input register 8 ns, TeensyROM interrupt latency 40 ns (PHI2 rise to its time reference), 10 ns for its polled fall reference, handler delay H from its select read to its data at the port (30 ns ROM image, 130 ns plain I/O register, 170 ns slow handler). "Memory" M: how long a released line keeps a '0' before the pull-up wins. All values in ns, in the TeensyROM's own terms (the value of its knob).

## Tick table (stage 1), measured

One C64 cycle = 32 clock ticks (31.718 ns PAL, 30.556 ns NTSC); "edge k" = the clock edge at which tick k begins (tick 0 = start of the PHI2-low half).

- PHI2 at the port: rises at edge 17, falls at edge 31 (high 444 / 428 ns, low 571 / 550 ns).
- Address, R/W, /ROML, /ROMH, /IO1, /IO2 of a CPU cycle: from edge 17 (the same edge as the PHI2 rise) until edge 1 of the next cycle.
- Write data: from edge 16 until edge 1 of the next cycle.
- CPU read from a cartridge: the pin sample of edge 31 (the very edge that launches the PHI2 fall) is what the CPU latches.
- VIC-II fetch from a cartridge in the PHI2-low half (Ultimax): VIC address on the port from edge 2, /ROMH from edge 1 or 2; the pin sample of edge 15 is what the VIC latches (16 ticks = 507 / 489 ns after the PHI2 fall edge). In the PHI2-high half (badline): the sample of edge 31.
- /DMA is evaluated from the pin samples of edges 1 and 9. A DMA write into the C64 RAM uses the pin samples (address, data, R/W) of edge 28. DMA read data is on the pins from edge 17.

## Windows of the TeensyROM knobs on our core, RTL as written (release value in brackets)

| Knob | PAL window | NTSC window | Depends on a released bus keeping its value? |
| --- | --- | --- | --- |
| nS_RWnReady (135) | 0 .. 220 (I/O read), .. 320 (ROM read) | 0 .. 203 / 303 | no |
| nS_PLAprop (178) | 0 .. 354 (ROM), .. 254 (I/O register), .. 214 (slow handler) | 0 .. 337 / 237 / 197 | no |
| nS_DataSetup (221) | 0 .. 467 | 0 .. 448 | no |
| nS_DataHold (390) | from 379 with M = 0 (289 with M = 90) | from 362 (272) | no: the release value passes with M = 0, by 11 ns PAL and 28 ns NTSC (1 ns / 18 ns with a latency of 30 ns) |
| nS_VICDHold (370) | from 472 with M = 0, 412 with M = 60, 382 with M = 90, 352 with M = 120 | from 453 / 393 / 363 / 333 | YES: needs 102 ns (PAL) / 83 ns (NTSC) of memory at the release value; fails at M = 90 in PAL |
| nS_VICStart (220) | 86 .. 455, but only where nS_VICDHold passes | 82 .. 414 | follows nS_VICDHold |
| nS_DMAAssert (40) | 0 .. 1400 (cap) | same | no |
| nS_DMASetup (454 / 430) | 370 .. 573 (M = 90) | 343 .. 542 | lower edge follows nS_DMADataHold |
| nS_DMADataSetup (390 / 404) | 107 .. 555 | 111 .. 541 | no |
| nS_DMADataHold (430 / 424) | from 436 with M = 0 (346 with M = 90) .. 549 | from 427 (337) .. 536 | yes, slightly: needs 6 ns (PAL) / 3 ns (NTSC) of memory |

Sensitivity (PAL): the edges move by at most +-5 ns over port delays of 8..16 ns out and 5..12 ns in and a fall-reference lag of 5..15 ns; the CPU-half edges move 1:1 with the TeensyROM's interrupt latency.

For comparison, the document's real machines: nS_PLAprop late edge 254..258 (PAL), 214..222 (NTSC); nS_VICStart late edge 280 (NTSC C64), 295..305 (C128, C64 Ultimate NTSC), above 310 (PAL); nS_VICDHold lower side never found (clean down to 250: a real C64's bus keeps the byte).

## What-if variants (bench-only text substitutions)

VIC-half cartridge byte taken from an earlier pin sample and held until the VIC latches it (nothing else changed):

| Sample edge | nS_VICDHold lower edge with M = 0, PAL / NTSC | Memory needed at the release value 370 | nS_VICStart upper edge, PAL / NTSC |
| --- | --- | --- | --- |
| 15 (today) | 472 / 453 | 102 / 83 ns | 455 / 414 |
| 12 | 377 / 362 | 7 ns / none | 360 / 323 |
| 11 | 345 / 331 | none (25 / 39 ns to spare) | 328 / 292 |
| 10 | 313 / 301 | none | 296 / 262 |

(Edge 13 was not simulated; by interpolation about 409 / 392, i.e. 39 / 22 ns of memory needed.) The REU regression `CORE/vhdl/test/tb_vicdma/run.sh` passes with the edge-12 variant applied to `main.vhd`, on WIP-V6-A24X2 and on WIP-V6-A24X3 (there together with `tb_cartport`), as expected: the change only acts on VIC fetches from a hardware cartridge in Ultimax mode.

PHI2 rising one / two ticks earlier (PAL): nS_PLAprop upper edges +31 / +63 ns (385/285/245 and 417/317/277), but nS_DataHold then needs 410 / 442 with M = 0, i.e. CPU reads start to depend on 20 / 52 ns of bus memory. The VIC half does not change.

DMA write data taken from a one tick older sample: gains only 10 ns (426 / 417 with M = 0), because R/W and the address are released right after the data and are still sampled at edge 28.

## Not covered

A port-delay sweep for NTSC and statistics of the time both sides drive a line.
