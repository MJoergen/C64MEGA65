# The regression of the internal 1581

The benches of `CORE/vhdl/physical_1581` simulate the 50 MHz clock for up to
1.5 s, so all of them together take about seven and a half core hours. These
scripts run them as a queue of jobs with a limit on how many run at the same
time, and give a verdict per job. They need GHDL 5.1, nvc 1.21, python3 and git
(`jobq.py` calls `script(1)` in its macOS form). `mut_decoder_runner` and
`flux_runner` need nvc; `media_contract_runner` and `mut_diag_runner` use it
when it is there.

```text
T=<repo>/CORE/vhdl/test/regression_1581
D=<absolute path of a new folder outside of the repository>

bash $T/reg_setup.sh <repo> <commit> $D                 # clone, build: REG_SETUP_OK
{ python3 -I $T/reg_queue.py $D; echo END; } > $D/queue # the 30 jobs
echo 4 > $D/slots                                       # jobs at the same time
cd $D && python3 -I $T/jobq.py queue slots status.txt   # the runner (background)
python3 -I $T/reg_check.py $D                           # verdicts, 0 = all passed
```

The regression runs on a clone of a commit, so you can go on editing the tree
while it runs; only the queue scripts and the mutant runners are taken from
`<repo>`. `reg_queue.py $D short units` queues only some sets (its header lists
them). `status.txt` gets a line when a job starts and ends, the logs are in
`$D/b/logs`. Writing 0 into `slots` lets the running jobs finish and starts no
new one.

| Jobs | What they run | Wall time (8 jobs on 8 cores) |
|---|---|---|
| `unit_rdahead`, `diag`, `mech_model`, `ovf` | read-ahead engine, diagnostic device, mechanism model, read FIFO overflow | seconds, `ovf` 7 min |
| `units` | `units.sh`: CRC, MFM decoder and encoder, quantiser A/B, inputs, read FIFO, write FIFO, writer | 9 min |
| `mut_rdahead`, `mut_diag_runner` | the mutants of the read-ahead engine (35) and of the diagnostic device (59, 3 equivalent) | 1 min, 10 min |
| `mut_decoder_runner` | `mutants_mfm_decoder.py`: the tolerance for a weak first sync byte (35, 2 survive on purpose) | 70 min |
| `flux_runner` | `run_flux_benches.sh`: decoder and controller on recorded flux | 20 to 25 min |
| `rdseq_accept_n10_max260`, `sweep_gap*` | `tb_physical_1581_rdseq`: ten sectors within 260 ms, points of the request time sweep | 8 to 23 min |
| `loop_g1` to `loop_g5`, `controller` | `tb_physical_1581_rdahead_loop`, `tb_physical_1581_controller` | 17 to 44 min |
| `media_contract_runner`, `rdahead_ctl_runner` | `run_tb_media_contract.sh` (31 mutants), `run_tb_rdahead_ctl.sh` (18 mutants) | 40 min, 13 min |
| `write_g1_l15` to `write_g7_l15` | `run_tb_write.sh` groups 1 to 7 (group 2 with three DRQ latencies) | 11 to 28 min |

`reg_check.py` passes a job only if its log has the pass line of its kind
(`ALL TESTS PASSED` and `simulation finished` for a bench, `RESULT: PASS` for
a `*_runner`, 35 killed mutants for `mut_rdahead`, `UNITS RESULT: PASS`), no
error or failure report and exit status 0. A write group also needs its line
`group G latency L us: rc=0 ...`, because `run_tb_write.sh` returns the status
of the twin check, which is 0 even when the simulation was killed.

The parts on their own:

```text
bash $T/units.sh <repo> <scratch dir>
python3 $T/../tb_physical_1581_controller/mutants_rdahead.py <repo> <scratch dir> [mutant ...]
SIM=nvc python3 $T/../tb_physical_1581_diag/mutants.py <repo> <scratch dir> [mutant ...]
bash $T/main_diff_check.sh <repo> <base commit> <scratch dir> [tools.vhd of QNICE]
```

`main_diff_check.sh` analyzes `CORE/vhdl/main.vhd` of the base commit and of
the working tree with GHDL, with the entities of `physical_1581` and
`c1581_error_led` in the library. GHDL cannot analyze all of `main.vhd`
(Verilog and framework entities are missing), so it checks that both sides
give the same set of diagnostics.

Not in the queue, because they need the submodules or analyze `main.vhd`:
`tb_drive_led`, the benches of the WD1772 model in
`CORE/C64_MiSTerMEGA65/rtl/iec_drive/` (`tb_fdc1772_physical.sv`,
`tb_fdc1772_image_golden.sv`, `mutants_fdc1772.py`) and the genuine-ROM proofs
in `../rom_emu_1581`. The section
[Testing](../../../../doc/developers/the-1581-book.md#testing) of the 1581 Book
says which of them to run for which change.
