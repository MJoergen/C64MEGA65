# Turbo mode benches (issue #87)

The real C64 core (`fpga64_sid_iec.vhd` with T65, VIC-II, PLA and ROMs) runs a test program in the turbo modes C128 and Smart at 2x, 3x and 4x, with a simulated and with a hardware cartridge. The bench compares the working tree with a baseline: the core without the turbo, with the Expansion Port of this tree (`main.vhd` of `c1ddab15`, submodule `98492d1` with the VIC-II of `1d3585b`), taken with `git show`. How the turbo works: `doc/developers/turbo.md`.

## How to run

```
CORE/vhdl/test/tb_turbo/run.sh [baseline|d6048db|new|smart|static|all] [--keep]
```

* `baseline`: the core bench on the baseline, plus the latency mutants. The baseline has no clean-cycle rule, so in turbo the faults of F2, (b) and (c) of the table below must show there; the set passes when they do.
* `d6048db`: the baseline against the baseline plus upstream commit `d6048db` (S8).
* `new`: the core bench on the working tree, plus the latency mutants. F2 must be gone, and with the turbo `Off` the trace of every clock must equal the one of the baseline (I1).
* `smart`: the bench of the Smart detector. `static`: GHDL analysis of the working tree against the baseline, no new diagnostics. `all` (default): everything, about two minutes with `JOBS=4`.

Ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`. Needs nvc (the core bench uses external names, which GHDL 5.1 cannot elaborate), GHDL for `static`, python3 and a clone with history. Environment: `NVC`, `GHDL`, `JOBS` (default 2, at most 4), `MAIN` and `CORE_VHD` (another `main.vhd` and core bench, for mutants: change both in the same way).

## The core bench

`tb_turbo_core.vhd` rebuilds the data paths of `mega65.vhd` and `main.vhd` with their real latencies: RAM, ROMs and the bank cache of simulated cartridges answer one clock after the address. A turbo access samples four clocks after the address, so a source may have up to three register stages; the mutants `mut_ram3` (must pass), `mut_ram4` and `mut_crt4` (must fail) show that the read check sees stale data. CIA and SID are register stubs (`tb_turbo_stubs.vhd`) with the bus timing of `mos6526.v`.

The cartridge glue of `main.vhd` (port registers, `cart_quiet_proc`, the pins of `handle_hardware_expansion_proc`, `exp_port_we`, `cpu_data_in_proc`, the turbo gating) is copied into the bench between `-- [main.vhd copy begin]` and `-- [main.vhd copy end]`. `run.sh` fails if a block does not appear in the current `main.vhd` (comments and whitespace aside), and also checks it against the baseline `main.vhd`, with `exp_port_we` read as `c64_ram_we`. Change both together. `run.sh` patches every source set in the same way: two fixes for the simulator, and the `ramDout` assignment of issue #272 for the baseline, which is older.

The cartridge model drives its ROM byte only after the pins were stable for the access time (150 ns, or 250 ns), the inverted byte before. `gen_cart.py` builds the test program, an Ultimax cartridge with nine phases: RAM loop, I/O chips, `$D030`, DMA, the ROMs of the C64, cartridge ROM and the Ultimax unmapped area, the fingerprint of the EF3 menu, code from ROMH. `evaluate.py` holds the scenarios (modes, speeds, R3 with the EF3 detection and R6, PAL and NTSC, resets while an access waits, the display on with badlines and VIC-II fetches from ROMH) and the checks:

| Check | What |
|---|---|
| S1 | RAM loop: 1, 2, 3 or 4 accesses per C64 cycle |
| S2 | I/O chips, color RAM, /IO1 and /IO2 only at `CPUC`, with no CPU access before in that cycle |
| S3 | no CPU access and no turbo in a cycle with a DMA request |
| S4, S5, I6 | `$D030` in C128 mode (also after a reset); a change of the turbo shows within one cycle |
| S6 (F2) | a hardware cartridge access only at `CPUC` of a clean cycle, the pins stable for 13 clocks |
| S7 | reads of a simulated cartridge in turbo give the right data |
| S8 | `cs_io` of upstream `d6048db` is never 1 at a turbo decision, so the commit changes nothing |
| I1 | with the turbo `Off` the trace of every clock equals the baseline |
| (a), I2 | every CPU write to the cartridge is one write cycle at the pins, no phantom writes |
| (b), (c) | a write to `$FF00` is on the pins when PHI2 falls (REU trigger); the EF3 menu is detected on R3 |
| I5 | VIC-II, CIA and SID enables at their fixed states |
| pins | the select rules of `tb_cartsel` and the quiet port in reset, with the turbo on |
| resets | a reset while an access waits leaves no select and no write on the port |
| data | every CPU read against its source, every RAM write reaches the RAM |

## The Smart detector bench

`tb_turbo_smart.vhd` holds a copy of the process between `-- [turbo_smart_iec_detector begin]` and `-- [turbo_smart_iec_detector end]` of `main.vhd`; `run.sh smart` fails if they differ. Idle lines never set `turbo_disk_access`, an edge on any of the three IEC clocks sets it for `clk_main_speed_i / 2` plus one clocks, edges every 0.6 timeouts keep it set. Two mutants must fail.

## Not covered

The timing of real cartridges beyond the access time, the Smart detector with a real drive, and DMA cartridges in turbo (`tb_recirq/run.sh turbo` and `tb_vicdma` cover those).
