# Raster interrupt bench

Two complete VIC-II models run in lockstep: Fix 1 and a candidate (Fix 1 plus only the raster interrupt change of Fix 2, or the whole Fix 2). A monitor classifies every setting of the raster interrupt flag and compares both sides with a model of the rule in VICE (`vicii-cycle.c`, lines 472 to 483).

```text
H4 (raster IRQ) lockstep bench - how to run (nvc 1.21, VHDL-2008)

Files
  mkvariants.py   makes f1.vhd (Fix 1), h4.vhd (Fix 1 + only hunk H4), f2.vhd (Fix 1 + Fix 2)
                  and *_z.vhd (rasterIrqDone, rasterMatchPrev, rasterCmp start at '0' as on the FPGA)
                  usage: python3 mkvariants.py <SP>/vic <outdir>
  tb_irq.vhd      two VICs in lockstep: library liba (reference, always Fix 1) and libb (candidate)
  run_all.sh      queue 1 (start-reset and KERNAL-reset experiments, first bench version)
  run_q2.sh       queue 2 (rasterirq_hold emulation and random runs with the VICE x64sc model)

Build one library set (example: Fix 1 vs Fix 1 + H4, '0' start values):
  W=<dir>/w2_h4z
  nvc --std=2008 --work=liba:$W/liba -a f1_z.vhd
  nvc --std=2008 --work=libb:$W/libb -a h4_z.vhd
  nvc --std=2008 -L $W --work=work:$W/work -a tb_irq.vhd
Run (generics are given at elaboration; --ieee-warnings=off must be a GLOBAL option):
  nvc --std=2008 --ieee-warnings=off -L $W --work=work:$W/work -e tb_irq -gG_FRAMES=20 -gG_PWR=300 -gG_OUT=x.log -r
About 30 s per PAL frame.

Generics: G_NTSC, G_SEED1/2, G_FRAMES, G_PWR (write probability per cycle, per mille), G_PRST/G_RSTLEN/G_RSTALIGN
(random resets; ALIGN=1 = reset changes only at the edge ending tick 31 as in fpga64_sid_iec.vhd),
G_NOWR (0 random, 1 start-reset test, 2 KERNAL-like init + reset at G_RF/G_RL/G_RC for G_RLEN cycles,
3 rasterirq_hold emulation with the compare write in cycle G_RC), G_ENL, G_START, G_STARTT.

Log lines
  SUMMARY          set events: common (same clock in both), extraB (candidate only; must be a 2nd+ rise of the
                   compare match within one raster line), onlyA (Fix 1 only), modelA/modelB = clocks where an RTL
                   set event differs from the model of the source argument; IRST divergence onsets with class;
                   clocks with different irq_n and different register read data (do, reads of $D019 in every
                   non-write cycle); state_diverge = rasterY/rasterCmp/ERST differ (must be 0 with '0' start values)
  VICE-SUMMARY     per-cycle VICE x64sc model (vicii-cycle.c 472-483) against both VICs: onsets of IRST differences,
                   classified LINESTART (compare written in the last cycle before a raster line change),
                   FIX1-REMATCH, OTHER
  HOLD             mode 3: IRST of Fix 1, candidate and VICE model at cycle 30 of every line
```
