# Tools of the Action Replay record (issue #69)

No VHDL bench of this repository can simulate a `LOAD` from a disk drive: the 1541 of the core is SystemVerilog, and GHDL and nvc are VHDL only. The two tools here close that gap for the logic of the simulated cartridge: VICE records every bus access of the CPU during real loads, and a bench plays the recording into the real RTL and compares every byte that the core gives to the CPU with the byte that VICE gave.

The cartridge image is copyrighted and not in the repository: `Action_Replay_V6.0_6.0_1989_PAL.crt` (sha256 `dffd3d3eea4f91e054671953fcc5bbb42cf9480b8b67fbf28221368db33e6618`) from the archive `Action_Replay_binaries_rr.c64.org_2022-08.rar` of https://rr.pokefinder.org/wiki/Action_Replay. The recordings contain the bytes of the ROMs that the CPU reads and must not be committed either.

## `vice/`: the recording

`ar_trace.patch` adds two logs to VICE 3.10, for the emulator `x64sc` only; without their environment variables the patched emulator behaves like the stock one. `AR_BUS_LOG=<file>` writes one record of 8 bytes per bus access of the 6510 (opcode fetches, dummy accesses, stack and interrupt sequences included) plus the stores that the monitor and its `keybuf` command make from outside, plus the events of the cartridge's freeze button, and dumps the RAM of the C64 and of the cartridge at the first record. `AR_TRACE_LOG=<file>` writes a text line per access of the CPU to the cartridge.

Build (`make_logs.sh` looks for the result in `~/.local/opt/vice-3.10-headless-trace` unless `X64SC` names it): unpack `vice-3.10.tar.gz` (release 3.10.0 of github.com/VICE-Team/svn-mirror, sha256 `8e5bac18cbcb9f192380ad3ef881f8790f5b75c41d7b3da65d831985d864d6d1`), `patch -p1 < ar_trace.patch`, then `./configure --enable-headlessui --disable-html-docs --disable-pdf-docs --without-pulse --without-alsa --without-libcurl --disable-realdevice --prefix=...`, `make`, `make install`. The headless build opens no window.

`make_logs.sh <Action Replay .crt> <output directory>` makes a test disk and records three runs, each from reset on a PAL C64 with a 1541 in true drive emulation, with F7 in the cartridge's start menu (fastloader installed):

| run | what happens | records |
|---|---|---|
| `bus_main` | `LOAD"*",8,1` (7 blocks of BASIC), then `LOAD"PATTERN",8,1` (30 blocks to `$2000`) | 5,924,389 |
| `bus_dir` | `LOAD"$",8`, then `LIST` | 3,101,697 |
| `bus_freeze` | the freeze button, the freezer menu, F3 (RESTART), then `PRINT 1+2` | 1,726,218 |

The runs are repeatable bit for bit (`-seed 1`); sha256 of the three logs: `9b86d9a2...f5fd`, `c1be0a69...8df7`, `30921dda...808f`. The monitor logs `mon_*.log` next to them show the screens: VICE loads both files (`LOADING $0801 $0E37`, `LOADING $2000 $3DC2`).

## `replay/`: the bench

`run_replay.sh <log prefix> <Action Replay .crt>` (for example `run_replay.sh /somewhere/bus_main the.crt`) builds `tb_replay` with GHDL and runs it. `gen_replay.py` splices the bench from the tree: the bench has no CPU and plays the recorded accesses into

- the real `fpga64_buslogic.vhd` (PLA and ROMs of the core) and the real `cartridge.vhd`,
- `cpu_data_in_proc`, `handle_cores_expansion_port_signals_proc`, the instance `cartridge_inst` and the write enables of the cartridge memories, verbatim from `main.vhd`,
- the three RAM instances of `sw_cartridge_wrapper.vhd`, verbatim.

Models: the RAM of the C64, the two outputs of the ROM bank cache (straight from the ROM image, no bank wait), the 6510 port as far as the PLA needs it. The freeze button of the recording becomes the freeze key of `cartridge_inst`, and the cartridge's switch to its freeze mode becomes the CPU's acknowledge of the NMI. Not compared: reads of the I/O chips, of the CPU port and of the open bus (at most 1 in 12 of the reads). `MAIN_VHD`, `CART_VHD` and `WRAPPER_VHD` name other versions of the three files. The generic `G_RESTORE=<record>` presses the Restore key before that record: a real Action Replay does not notice the key, so the recording stays the reference for what follows.

What the bench cannot see: everything that depends on time (the bank waits of the real cache, the turbo modes, interrupts, the VIC-II), and the CPU's own reaction to a wrong byte: after a mismatch the recording continues on the reference's path.

Results (GHDL 5.1.1; "before" is `main.vhd` and `cartridge.vhd` of the commit before the fix):

| log | reads compared | mismatches with the fix | mismatches before |
|---|---|---|---|
| `bus_main` | 5,225,187 | 0 | 372 |
| `bus_dir` | 2,711,892 | 0 | 183 |
| `bus_freeze` | 1,576,890 | 0 | 2 |

With the Restore key pressed at the `READY.` after F7 (`-gG_RESTORE=518586 -gG_LAST=1400000` on `bus_main`, the first `LOAD`): no mismatch in 1,237,442 reads with the fix; 191,301 mismatches with the `cartridge.vhd` of before, the first one `read $87EF reference $02 core $00`: the ROM is not switched in any more.

Every mismatch before the fix is a read of `$9FB9` or `$9FAA`, the two bytes of the cartridge RAM that the cartridge's software writes through `$DFB9` and `$DFAA`; the first one in every log is `read $9FB9 reference $08 core $00` with the register at `$20`.
