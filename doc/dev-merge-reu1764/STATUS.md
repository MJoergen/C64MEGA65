# Merge of `reu1764` into `develop`: WIP-V6-A31

WIP-V6-A31 is WIP-V6-A30 (`develop`) merged with WIP-V6-A24X4 (branch `reu1764`). This is the record of the merge: what was merged and how the conflicts were resolved, what the merge meant for the benches, how the result was verified, and what is open. Everything here is simulated or read; nothing is synthesized and nothing is tested on hardware.

## 1. What is merged

| | Commit | Content |
|---|---|---|
| `develop` before the merge | `ecf158ba` | WIP-V6-A30 |
| `reu1764` | `c1ddab15` | WIP-V6-A24X4: genuine Commodore REUs (issue #259), quiet port in reset for the Kung Fu Flash 2 (issue #233), selects one tick after the address for the Idun cartridge (issue #259) |
| Merge base | `55918e6a` | WIP-V6-A22 |
| Merge commit | `bbdabcf4` | |
| Submodule `CORE/C64_MiSTerMEGA65` | `e6be167` | merge of its `develop` (`1d3585b`) and its `reu1764` (`98492d1`), base `650c6b5`; `882c0ad` on top of it corrects comments |

The submodule commits are on the branch `develop` of `MJoergen/C64_MiSTerMEGA65`. They have to be pushed before the top repository, otherwise a fresh clone cannot check the submodule out. The branches `reu1764` of both repositories stay as they are.

## 2. Conflicts and their resolution

* `CORE/C64_MiSTerMEGA65`: both sides change `rtl/fpga64_sid_iec.vhd`, in different places (`develop`: the turbo decision, `cs_io`, `cpu_cyc`, `cpu_deferred`; `reu1764`: the input `dma_grace` and its term in the bus grant). The submodule merge has no textual conflict and equals git's automatic merge.
* `CORE/vhdl/main.vhd`, three hunks:
  * signal declarations: `exp_port_we` (turbo) and `cart_quiet`, `cart_quiet_q` (quiet port) are all kept;
  * `cart_output_pipeline_proc`: the structure of `reu1764` (the quiet branch, the pin registers `cart_pin_*_n_q`), with `cart_out_rw_q <= not exp_port_we` of the turbo work in the live branch;
  * the data bus direction in `handle_hardware_expansion_proc`: the `cart_quiet_q` branch of `reu1764` first, then the envelope with `exp_port_we` of the turbo work.
* `CORE/vhdl/config.vhd`: the merge commit stays at `WIP-V6-A30`; the bump to `WIP-V6-A31` is a commit of its own.
* `VERSIONS.md`: both entries of "Improvements for 2024+ MEGA65s" (Kung Fu Flash 2, then the joystick ports).
* `doc/inofficial.md`, `tests/README.md`: the rows and sections of A23 to A24X4 between A22X3 and A25, so that both files stay ordered by version.
* `AGENTS.md` and `doc/reset.md` merged without a conflict.

## 3. The benches after the merge

The benches of each branch described the Expansion Port of their own branch, so none of the port benches was valid on the merged tree as it was:

* The generators of `tb_cartquiet` (also used by `tb_cartsel`), `tb_vicdma`, `tb_recirq`, `tb_ef3reset` and `tb_idun` splice named pieces out of `main.vhd` and tie every signal that is read but not driven by a spliced piece to a default, `'1'` for a `std_logic`. `exp_port_we` was new to them: R/W was low at the port in every tick outside a DMA. `tb_cartsel` and `tb_recirq` failed on that; `tb_vicdma` passed, because none of its checks looked at R/W outside a DMA; `tb_ef3reset` refused to generate; `tb_cartport` splices only the DMA processes and was not affected.
* `tb_turbo` holds copies of `main.vhd` blocks, of which the copy of `cart_output_pipeline_proc` no longer matched, and its check I1 compared the trace with the turbo `Off` against the sources of the merge base, whose port has neither the pin registers of the selects nor the quiet port.

What changed (commits `7c76f47e` to `c8980459` on `develop`):

| Bench | Change |
|---|---|
| `tb_cartquiet`, `tb_cartsel` | splice `exp_port_we`, `core_turbo_mode` and `turbo_ef3_pause`; the turbo inputs tied off explicitly and printed; a declared signal whose assignment is missing stops the generator; new checks in every tick after the power-up cycle (`core_cpu_deferred` is `'0'`, `exp_port_we` equals `c64_ram_we`, `turbo_m` is `"000"`); every scenario takes a board suffix; `DUMP=1` writes a port trace |
| `tb_idun`, `tb_ef3reset` | the same splices and ties; a monitor stops the run when the turbo-off invariant is violated |
| `tb_cartport` | new scenario S20: BA falls at tick 1, 5 or 9 under a fetch, a stash and a swap whose last write falls into the second BA-low cycle |
| `tb_vicdma` | the same splices; generics `TURBO_MODE`, `TURBO_SPEED`, `NTSC` (run with `EXTRA`); a CPU stub that loops over a read and a write of `$DE00` (`CPU_LOOP`); check C5 now requires every RAM write of a DMA in tick 28 (it only printed the ticks before); new check C10: R/W is never low at the port in ticks 1 to 16 outside a DMA |
| `tb_recirq` | the same splices; the controller sees CPU accesses in every tick (with the turbo on it lost the ends of iterations); a monitor for accesses that wait; new mode `turbo`: the CMD test at Smart 2x, 3x, 4x and off |
| `tb_turbo` | the copies of the merged `main.vhd` (pipeline with the quiet gate and the pin registers, `cart_quiet_proc`, the quiet branch of the direction logic); the baseline is the tree without the turbo work that has this port, `c1ddab15` with submodule `98492d1` and the VIC-II file of `1d3585b`; every copied block must also appear in the baseline `main.vhd` with `exp_port_we` read as `c64_ram_we`; the cartridge model sees the pins; a new process applies the checks S1 to S4 of `tb_cartsel` in every tick; new scenarios: resets that are triggered on an access that waits for its clean cycle, NTSC, display on (badlines and VIC-II fetches from ROMH) |

No check was removed. One expectation changed by design: in `tb_turbo` the pin time before the data is sampled, counted from the select, is 13 clocks instead of 14 (`doc/dev-idun/README.md`: every time that starts at a select is one tick shorter); counted from the address it is still 14.

## 4. Verification

Four independent reviewers, each on its own copy of the repository at `bbdabcf4`, with the job to find defects: wrong conflict resolutions, semantic conflicts in code that merged without a textual conflict, interactions that neither branch could test, regressions against either parent, checks that cannot fail, untrue comments and documentation. None found a defect that the merge introduced.

### 4.1 The textual merge and everything of `develop` outside the port

* Paths changed only on `develop` (530) equal `ecf158ba`, paths changed only on `reu1764` (162) equal `c1ddab15`, untouched paths (422) equal the base. In the five files with conflicts every line outside the hand-made hunks is the one of git's own merge result, unchanged and in order. The sections of `tests/README.md` are byte for byte those of the two parents.
* The GHDL diagnostics of the merged `main.vhd`, `mega65.vhd` and core files equal those of the base and of each parent (the comparison rejects a mutant). A census of the 374 signals of `main.vhd` shows no signal without a driver, with two drivers or unread that a parent does not show. `entity main` is byte-identical to that of `develop`.
* Firmware: `m2m-rom.rom` and `m2m-strings.rom` built on the merged tree and on `ecf158ba` are identical (`cmp`); `menu_test.py verify`, `bankdepth_test.py` and `strrom_test.py` pass.
* Benches of `develop`, each run on the merged tree and on `ecf158ba` with identical output: `tb_capslock`, `tb_drive_led`, `tb_shortcuts`, `tb_stereo_mix`, `tb_crt_eject`, `tb_crt_cacher`, `tb_ntsc` (`run.sh all`, `run_w1.sh`, `run_w3.sh`), `tb_vic_timing` (60 golden checksums), `tb_joyports --quick --no-mutants`, `doc/dev-input/issue266/run.sh`, `tb_amiga_mouse` (decoder, buttons, keyb), `tb_turbo smart`, `tb_fdc1772_physical.sv +only26`, `tb_fdc1772_image_golden.sv`.
* `tb_rrnet` (`make sim`) passes on the merged tree. It needs the 65C02 core of `MJoergen/65c02` next to the clone and `ca65` and `ld65` of cc65.
* `tb_reu` is written for ModelSim (its VHDL bench instantiates the Verilog module `reu.v`) and was not run: nvc 1.21 does not parse `reu.v`, and the VHDL that Icarus Verilog makes of it (`iverilog -tvhdl`) is wrong (the logical NOT in `if(reset || !cfg)` becomes a bitwise one, so the converted REU never leaves its reset). `reu.v`, `reu_mapper.vhd` and the bench are unchanged by the merge.

### 4.2 The port with the turbo off: the port of `reu1764`

* Direct differential: the port and reset processes of `c1ddab15` spliced next to the merged ones on the same core, 125 outputs compared in every tick, in all nine scenarios of `tb_cartquiet` (9.2 million ticks in the random scenario; resets at every tick of a cycle; PAL and NTSC; hardware slot and "Simulate cartridge"; R3, R4, R6): no mismatch. Port traces of `c1ddab15` on its own core and of the merged tree with the old VIC-II file are byte-identical.
* The turbo-off invariants hold in every tick after the power-up cycle, also around resets and /DMA: `core_cpu_deferred` is `'0'` and `exp_port_we` equals `c64_ram_we`.
* `tb_cartquiet`, `tb_cartsel full` (tick table as in the record: PHI2 rises at the edge into tick 17 and falls into tick 31; /ROML, /IO1 and /IO2 fall only at 18; /ROMH at 2, 3, 18, 19), `tb_idun all` (its five mutants rejected), `tb_ef3reset all` and `negative` (margin 3 to 4 cycles, as in the record) pass; `mutants_cartquiet.py` and `mutants_cartsel.py` leave no survivors besides the documented equivalent ones.
* In NTSC the merged port differs from the port of `reu1764` by design: the VIC-II fix of A29 moves the sprite fetches, and the first difference at the pins is BA.

### 4.3 Hardware DMA and genuine REUs: the DMA path of `reu1764`

* With the turbo off the merged tree runs the DMA path tick for tick like `c1ddab15`: every port output, the DMA interface of the core, the RAM interface, the grace and recharge state. `tb_vicdma` (80,664 cycles, with pixels and fetches), `tb_recirq default` (the real CPU, 395,000 cycles), in NTSC with the VIC-II held equal. The bench that `tb_cartport` generates is byte-identical on both trees.
* `tb_cartport`, `tb_vicdma` in PAL and NTSC, and `tb_recirq` `default`, `controls`, `release` and `variants` pass; `a24x2`, the negative control, fails in the expected way; `mutants_cartport.py`: 34 of 34 mutants rejected. The text substitutions of the variants and controls all apply to the merged text.
* The VIC-II fix of A29 with the DMA logic: with this VIC-II BA falls at tick 5 in the late-enable scenarios (PAL and NTSC, also on a badline) and at tick 1 everywhere else, and rises at tick 1 only. A REC produces such an edge only with a fetch or a swap that writes `$D015` or the Y register of sprite 0 in the cycle before a DMA check. Scenario S20 of `tb_cartport` covers ticks 1, 5 and 9 and passes; a mutant without a grace for a BA that falls between ticks 3 and 14 is rejected by it.
* A DMA cartridge with the turbo on, which neither branch had simulated: `tb_recirq turbo` (the CMD test at Smart 2x, 3x, 4x, display off and on, sprites) and `tb_vicdma` with the turbo and the CPU loop pass. The REC sees the same events as with the turbo off; `cpu_deferred` is never `'1'` in a DMA cycle; 155 DMAs began while a write to `$DE00` waited for its clean cycle, and each such write was performed once, after the DMA; 70 DMAs began right after a turbo cycle. Two mutants show that these benches see the write enable: `exp_port_we <= '1'` and `exp_port_we <= c64_ram_we` are both rejected. A mutant of the core that lets turbo slots run in DMA cycles is rejected by the tightened check C5.
* Outside "hardware slot with /DMA low" `cart_dma_ba_proc` holds its state cleared and `dma_grace` is `'0'` (read): the simulated REU and the simulated cartridges do not see the DMA logic of `reu1764`.

### 4.4 The turbo on the merged port

* `tb_turbo/run.sh all` passes: 1016 of 1016 checks of the core bench, the Smart detector bench, the static comparison.
* I1, the turbo `Off`, per-clock traces identical to the baseline of section 3: 622,546 clocks with a hardware cartridge, 623,954 with a simulated one, 622,546 in NTSC, 657,234 with the display on. The fields include the four select pins, `cart_quiet`, `cart_quiet_q` and `exp_port_we` against `c64_ram_we`.
* The findings that the turbo work fixed are reproduced on the new baseline (cartridge accesses in turbo slots with wrong reads, `$FF00` writes missing at the pins, EF3 not detected) and gone on the merged tree: every cartridge access runs at `CYCLE_CPUC` of a clean cycle, no wrong read, no phantom or missing write, every `$FF00` write is at the pins when PHI2 falls, the EF3 is detected on R3 at every speed.
* The select rule with the turbo on, at 2x, 3x and 4x, C128 and Smart, 150 ns and 250 ns cartridges, PAL and NTSC, R3 and R6: no failure of S1 to S4. Selects of CPU accesses fall only at tick 18 and stay low 15 ticks; no one-tick decode of a CPU access exists that the pin registers could swallow; FPGA and cartridge never drive the data bus together. The select falls 19 ticks after the PHI2 fall with the turbo on and off, so the Kung Fu Flash margins of `doc/dev-idun/README.md` hold.
* The quiet port with the turbo on: 16 resets per run, each triggered on an access that waits (every kind of access; both outcomes, the access never ran or ran before the reset): the port is quiet in every reset tick, no stray select, no phantom or missing write.
* The two resolved places of `main.vhd`: a mutant that takes the R/W pin from `c64_ram_we` is rejected by 23 checks, and so is `exp_port_we` without `cpu_deferred`. A mutant that takes the data bus direction from `c64_ram_we` survives every bench: it differs from the merged text in one tick per waiting write to the Ultimax unmapped area, in which the pins still show the RAM access before it and nothing can collide. The merged text keeps what `develop` had.

### 4.5 Final run on the integrated tree

All adapted benches once more on `4811b3b1` (submodule `882c0ad`), the tree with the bench commits of all four reviewers and the corrected comments: section 7 has the list and the wall times.

## 5. Open: a /DMA that comes late in a cycle

Found by the review, identical on `reu1764`, so older than the merge and not caused by it. Not changed in WIP-V6-A31.

The core takes a /DMA at two points of a cycle, `CYCLE_EXT1` and `CYCLE_EXT5` (`dma_active` in `fpga64_sid_iec.vhd`), which at the pin means up to about tick 9. When a cartridge pulls /DMA later in a cycle:

* the FPGA releases the address pins at once and the cartridge drives its address, but the CPU still completes its own access of that cycle;
* if that access reads the cartridge area (ROML, ROMH, the Ultimax unmapped area), the CPU takes `$00` instead of the byte on the bus, because `cart_in_data` has no source in the DMA branch of `handle_hardware_expansion_proc`: an opcode fetch from cartridge ROM becomes a BRK;
* /ROML or /ROMH still falls for the CPU's address while the pins show the cartridge's address;
* at the end of the hand-over (`C_CART_BA_RECHARGE_TICKS` after /DMA fell) the FPGA drives the data bus for one tick after it released R/W, because `cart_data_oe_o <= cart_in_rw_q` still reads back the FPGA's own level.

On a real C64 /DMA takes AEC and RDY at once: the CPU's address leaves the bus and a read is repeated after the DMA.

Who can hit it: a MOS 8726 REC only if its /DMA after the write to `$DF01` or `$FF00` fell later than tick 9 of the next cycle, and then its first access would fall into a CPU cycle and the transfer would be wrong anyway; the hardware rounds 5 and 6 of issue #259 passed on a genuine 1764, so the REC pulls /DMA early enough (inferred, not measured). At risk are masters that take the bus at any point of a cycle while the CPU reads cartridge ROM or I/O. No such failure is known from hardware.

How to see it: `tb_cartquiet` with the random scenario on R3 (`q3r3`) or with another seed fails check S1 of the select rule (the default, seed 1 on R6, passes); the variants `a10` and `a14` of `tb_recirq variants` show it from the side of the REC (an access that is not served, a CPU access inside the DMA).

A proposed change, not applied: `late_dma_tick14.diff` in this folder (a patch for the submodule) adds a third point at `CYCLE_VIC2` (tick 14) at which a pending /DMA is taken for the CPU half of the same cycle, and clears the turbo slots of that cycle. Simulated with it: a /DMA at ticks 10 and 13 no longer lets the CPU complete a read, and the variants `a10` and `a14` are served. Not covered by it: a /DMA that reaches the pin from tick 14 on, which would need the read to be held as RDY does. Before it could go in: it acts on every DMA source (the simulated REU and the bank wait of the simulated cartridges use the same request), so it has to be limited to the hardware /DMA or shown harmless for the others, and `tb_turbo` and the benches of the simulated REU and cartridges have to run with it. The one tick of data bus drive after the hand-over is a separate change (keep `cart_data_oe_o` low for one more tick), not simulated.

## 6. What is not covered

* Synthesis and hardware. The data bus direction `cart_data_oe_o` now has the longer decode of `exp_port_we` (through `cpu_deferred` and `cs_turbo_eligible`) behind the priority branches that `reu1764` added; the pin has no timing constraint.
* A genuine REU in NTSC with the VIC-II of A29, and the Kung Fu Flash 2 and the Idun with it: simulated only; their hardware confirmations were made with the old VIC-II.
* The turbo in C128 mode together with a DMA cartridge (the DMA benches make no write to `$D030`); the simulated REU and simulated cartridges together with the turbo and a DMA; sprites and a PAL/NTSC switch with its clock change in `tb_turbo`; R4 and R5 as boards of their own (they take the code branches of R3 and R6).
* `tb_reu` (section 4.1).

## 7. Run times

Wall times of the final run on `pxks-1` (Apple M5 Max) with 6 jobs, while other sessions loaded the machine:

| Run | Result | Wall time |
|---|---|---|
| `tb_cartport` | PASS | 3 s |
| `tb_cartsel default` | PASS | 57 s |
| `tb_cartsel full` | PASS | 131 s |
| `tb_cartquiet` (all scenarios) | PASS | 204 s |
| `tb_vicdma` | PASS | 117 s |
| `tb_vicdma` with `EXTRA=-gNTSC=1` | PASS | 80 s |
| `tb_vicdma` with `EXTRA="-gTURBO_MODE=2 -gTURBO_SPEED=2 -gCPU_LOOP=1"` | PASS | 77 s |
| `tb_recirq default` | PASS | 89 s |
| `tb_recirq turbo` | PASS | 106 s |
| `tb_recirq controls` | PASS | 112 s |
| `tb_recirq release` | PASS | 56 s |
| `tb_idun default` | PASS | 25 s |
| `tb_idun all` | PASS | 103 s |
| `tb_ef3reset all` (`EXPECT_QUIET=1`, EasyFlash 3 core `4f72116`) | PASS | 22 s |
| `tb_turbo all` | PASS | 161 s |
| `tb_capslock` | PASS | 16 s |
| `tb_vic_timing` | PASS | 8 s |

Eight of these runs are suites of `doc/dev-a22x3/tools/suites.py` and ran through it (`suites.py final tb_cartport tb_cartsel tb_cartquiet tb_vicdma tb_recirq tb_idun tb_turbo tb_capslock`); the others were started with their runners.
