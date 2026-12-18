# Replay of VICE bus logs against the simulated Action Replay

The bench one folder up runs the real CPU, but no disk drive: the 1541 of the
core is SystemVerilog, and GHDL and nvc only know VHDL. So a `LOAD` with the
fastloader of the cartridge cannot be simulated there. Instead, VICE records
every bus access of its CPU during real loads, and a VHDL bench plays the
recording into the real RTL and compares every byte that the core gives to the
CPU with the byte that VICE gave.

You need the cartridge image of `../README.md`. The recordings contain the ROM
bytes that the CPU reads, so they are copyrighted as well: never commit them.

## Recording: a patched VICE

`ar_trace.patch` adds two logs to `x64sc` of VICE 3.10. Without their
environment variables the patched emulator behaves like the stock one.

* `AR_BUS_LOG=<file>`: 8 bytes per bus access of the 6510 (u32 clock, u16
  address, u8 data, u8 flags), including dummy accesses and the stores that
  the monitor makes, plus the events of the freeze button. The RAM of the C64
  and of the cartridge at the first record go into two more files.
* `AR_TRACE_LOG=<file>`: one text line per access of the CPU to the cartridge
  (`../vice_de00_nodrive.txt` was made like this).

Build: unpack `vice-3.10.tar.gz` (release 3.10.0 of
github.com/VICE-Team/svn-mirror), `patch -p1 < ar_trace.patch`, then
`./configure --enable-headlessui --disable-html-docs --disable-pdf-docs
--without-pulse --without-alsa --without-libcurl --disable-realdevice
--prefix=...`, `make`, `make install`.

`make_logs.sh <.crt> <output folder>` makes a test disk and records three runs,
each from reset on a PAL C64 with a 1541 in true drive emulation and with F7
in the start menu of the cartridge (fastloader on). It finds the patched
emulator in `~/.local/opt/vice-3.10-headless-trace` unless `X64SC` names it.
The runs are repeatable bit for bit, and so are the numbers of reads below.

| Log | What happens | Reads compared |
|---|---|---|
| `bus_main` | `LOAD"*",8,1` (7 blocks of BASIC), then `LOAD"PATTERN",8,1` (30 blocks to `$2000`) | 5,225,187 |
| `bus_dir` | `LOAD"$",8`, then `LIST` | 2,711,892 |
| `bus_freeze` | the freeze button, the freezer menu, F3 (RESTART), then `PRINT 1+2` | 1,576,890 |

## Replay: the bench

```text
run_replay.sh <log prefix> <.crt> [generics]
run_replay.sh /somewhere/bus_main Action_Replay_V6.0_6.0_1989_PAL.crt
```

`gen_replay.py` builds `tb_replay` from `tb_replay.vhd.in`: the real
`fpga64_buslogic.vhd` and `cartridge.vhd`, and, cut out of `main.vhd`,
`cpu_data_in_proc`, `handle_cores_expansion_port_signals_proc`, the instance
`cartridge_inst` and the write enables of the cartridge memories, plus the
three RAM instances of `sw_cartridge_wrapper.vhd`. Models: the RAM of the C64,
the outputs of the ROM bank cache (straight from the ROM image, no bank wait),
and the 6510 port as far as the PLA needs it. Reads of the I/O chips, of the
CPU port and of the open bus are not compared.

A good run ends with `0 mismatches` in the `REPLAY:` line and `RESULT: PASS`;
`bus_freeze` takes about a minute, `bus_main` a few minutes. `MAIN_VHD`,
`CART_VHD` and `WRAPPER_VHD` select other versions of the three files.
`-gG_RESTORE=<record>` presses the Restore key before that record (a real
Action Replay does not notice it, so the recording stays the reference), and
`-gG_LAST=<record>` stops early.

The bench cannot see anything that depends on time (the bank waits of the real
cache, turbo, interrupts, the VIC-II), and after a mismatch the recording goes
on along the path of VICE, not along the path that the core would take.
