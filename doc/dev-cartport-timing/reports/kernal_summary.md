# TeensyROM Kernal replacement on our RTL: results (2026-12-06)

A behavioral TeensyROM Kernal Replace attached to the real RTL in simulation. Files in `../kernal/`: `gen2/` (bench generator: the `tb_vicdma` bench of the repo plus the TeensyROM model and a port model), `jobs_all.txt` (the runs and their parameters), `runjobs.sh` (runs them and writes one log per run), `eval.py` (`python3 -I eval.py sw|act|k3|k1` prints the summaries; the environment variable `CARTPORT_KERNAL_WORK` has to point to the folder that holds the logs in `runs/`).

RTL: branch reu1764 @ 48350ef, submodule 98492d1, unchanged. TeensyROM source: `Source/Teensy/MinimalBoot/Common/IO_Handlers/IOH_KernalReplace.c` of the TeensyROM repository at commit e182a53.

## How the TeensyROM replaces the KERNAL

In every CPU read of `$E000-$FFFF` it pulls /GAME low in mid-cycle and drives its own byte. It must know whether the KERNAL is banked in (HIRAM), which is not visible on the bus, so after each write to `$00/$01` it runs a "sense":

- Skoe sense (default on everything but a C128): pull /GAME and /EXROM low, drive A14 low over the CPU's address, look at /ROMH about 43 ns later.
- DMA sense (chosen automatically only on a C128; forced by the serial command `tx2` in a `Dbg_SerTimChg` build, source comment at `KSenseMode`): steal one cycle with /DMA, read `$A000` as bus master with /GAME and /EXROM low, look at /ROMH 250 ns after driving the address.

## Results

- Skoe sense on our core: /ROMH never answers, whatever HIRAM is (PAL 179 of 179 senses with HIRAM = 1 read "RAM", NTSC 186 of 186). The TeensyROM therefore never serves its image; the C64 keeps running its own KERNAL. Cause: the FPGA drives the address pins through transceivers and the core's PLA logic uses the internal address, so nobody sees the overdriven A14 (42 ns of address fight per sense). A stand-in PLA that sees the port's A14 makes the same bench pass (positive control).
- DMA sense on our core, as written: correct in every run. PAL 991 of 991 with HIRAM = 1 and 990 of 990 with HIRAM = 0, NTSC 850 of 850 each, including senses that had to wait for a badline, /DMA asserted 0 to 310 ns after the PHI2 fall and released up to 300 ns late, and fast / slow port delays. /ROMH is valid 143 ns (PAL) / 140 ns (NTSC) before the TeensyROM samples it and stays at least 200 ns. No write into the C64 RAM, no I/O select, RAM unchanged, one stolen cycle per sense (more only while the VIC holds the bus).
- Serving the KERNAL bytes: with the TeensyROM's timing (interrupt latency 30 to 50 ns) the CPU latched the cartridge's byte in every read. /GAME may go low up to 392 ns (PAL) / 377 ns (NTSC) after the PHI2 rise (the TeensyROM does it at 180 to 215 ns) and must stay low until 425 ns (PAL) / 408 ns (NTSC); the TeensyROM releases it at 431 to 456 ns: margin 7 to 32 ns PAL, 23 to 46 ns NTSC. The one failing corner (fastest port delays, latency 30 ns, margin -0.1 ns) passes as soon as the released /GAME line rises as slowly as an open-collector line really does. The FPGA and the cartridge drive the data pins against each other for 11 to 45 ns at the start of each such read (the FPGA mirrors the internal byte until it sees /GAME), and the core's /ROMH follows /GAME by 52 to 82 ns at the pins (a real PLA: about 25 ns).
- Hazard found on the way (variant `k1_pal_rwhold`): if R/W stays low after the port is released at the start of a DMA (the FPGA holds R/W low until two ticks after the PHI2 fall of a write cycle, and a /DMA sampled before that releases the pin while it is low), a master that never drives R/W high (the TeensyROM in a DMA read) makes the core write `$FF` into the C64 RAM. With the normal port model (the pull-up wins within about 100 ns) this never happened; it needs a transceiver whose bus hold keeps the line low for about 0.8 us.
- On WIP-V6-A24X3 (commit da996b2): the DMA sense is correct in every run as well (PAL 991 + 990, NTSC 850 + 850), the Skoe sense still never answers, and the hazard above is gone: with R/W held low for 3 us after a release, 388 of 388 senses are correct and no false write occurs (WIP-V6-A24X2: 11 of 388 and 754 false writes), because A24X3 hands the control lines over at their inactive levels.

## Answering the Skoe sense in the core

Not realistic: the answer would have to be at the pin within about 40 ns of /EXROM, i.e. on a path around the registered inputs and outputs, and the core would have to know that A14 is being pulled low, which it cannot see while it drives the line.
