# The genuine 1581 ROM on an emulated drive

We have no logic analyzer on the floppy bus of the MEGA65. So we let the
genuine 1581 DOS ROM (318045-02) run against models of our hardware and watch
what it does ([The 1581 Book](../../../../doc/developers/the-1581-book.md),
section "How the 1581 DOS uses the WD1772", explains the ROM). The ROM is
`c1581_rom.mif.hex` of the drive in the submodule; a file `c1581.rom` in the
current directory (for example JiffyDOS) wins over it.

| File | What it is |
|---|---|
| `cpu6502.py` | a small NMOS 6502 (documented opcodes) |
| `machine.py` | the drive: RAM, CIA senses, the WD1772 front end as `fdc1772.v` behaves in physical mode; a flat 3 cycles per instruction |
| `wd_write_model.py` | a cycle-exact 6502, a rotating disk and the write path |
| `run_boot.py` | boots the ROM and dumps the trace of the WD1772; start it in this folder |
| `run_proofs.py` | the read path (issue #90), 1 to 2 minutes |
| `run_write_proofs.py` | the write path (issue #244), writes `fixtures/` anew, about 1 minute |
| `run_257_proofs.py` | READY, read-ahead and LEDs (issue #257), 2 to 6 minutes |
| `fixtures/` | sector order of a write-back and the token stream of a format, as the ROM does them |
| `ready_matrix/` | the READY rule against the ROM in many situations, see below |

```text
E=<repo>/CORE/vhdl/test/rom_emu_1581
cd <any folder outside of the repository>
python3 -I -B $E/run_proofs.py          # RESULT: ALL PROOFS PASS
python3 -I -B $E/run_write_proofs.py    # RESULT: ALL WRITE PROOFS PASS
python3 -I -B $E/run_257_proofs.py      # RESULT: ALL 257 PROOFS PASS
```

`run_proofs.py` and `run_write_proofs.py` take `--t1-step-ms=<ms>` and pass at
1.5, 6 and 12 ms per step. At another step time than 1.5 ms the fixtures come
out at another rotational phase: restore them with git afterwards.

| Proofs | What they show |
|---|---|
| P-A, P-B, P-T | self test at `$C343`, boot, a directory track read byte-exact at disk pace; the transfer loop at `$C969` needs at most 34 of the 64 cycles of a byte |
| P-C, P-E, P-D2 | CRC error alone gives job error 5 and a retry, CRC and RNF together would be a silent success (the hole in the table at `$CD5A`); a bad Read Address reply gives error 9 |
| P-D1, P-D3 | a LOST DATA status sends the DOS into the weeds (ROM bug), so our RTL must never let it happen |
| W-FLUSH ... W-LOST | write-back order, P bit, format, write protect, record not found, LOST DATA on write |
| I1 to I6, R1 to R6, L1 to L4 | the READY exam 0.80 to 0.83 s after motor-on and when error 74 comes; ten sectors in about 232 ms with the read-ahead buffer; the power LED blinks every 100 ms while an error is pending |

## `ready_matrix/`

The READY rule of `physical_1581_controller.vhd` against the ROM: a mechanism
that may withhold its index pulses while the head steps, `UI` followed by `$`
15 ms later (the JiffyDOS bus), long seeks, power-on, `UJ` and the bump after
read errors. `h257.py` is the harness. Its parameters: the READY rule (`new`
counts only settled time, `old` falls 500 ms after the last index edge even
while the head steps), the pace of the steps (`rtl` = one step per acknowledge,
`rate` = rate bits of the command, or milliseconds), hold time, head position.

```text
T=<repo>/CORE/vhdl/test/rom_emu_1581/ready_matrix
python3 -I -B $T/exp8_matrix.py new rate 18 39 stopped 400:790:30  # UI and "$"
python3 -I -B $T/exp9_seek.py new rate 18 10 61 12   # a seek over 50 cylinders
bash $T/run_scenarios.sh            # power-on, UJ, bump, seek with a write, disk pulled
bash $T/run_matrix.sh <stock dir> <jd dir> <out dir> [JOBS]   # 1.2 core hours
```

One line per case, `!` marks a failed exam. With `new` no exam fails, the `old`
groups are the red controls. `<jd dir>` holds the JiffyDOS ROM as `c1581.rom`.

## Traps

* The boot needs a fixed budget of about 3 million steps before a test pokes
  RAM. The job queue is empty early in the boot, and a poke then breaks the
  RAM test: the ROM ends up in the blink loop at `$AF13`.
* Read Address replies need a true CCITT CRC over `A1 A1 A1 FE C H R N`. The
  ROM checks it at `$DA63`; a fake CRC gives error 9 on every job.
