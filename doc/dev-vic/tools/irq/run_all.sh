#!/bin/bash
# Sequential queue of all H4 runs (JOBS = 1). Usage: run_all.sh <I-folder>
# Each run: nvc elaborates tb_irq with generics and runs it; log per run in $I/logs.
I=$1; cd $I; mkdir -p logs
run() { # name lib generics...
  N=$1; W=$I/$2; shift 2
  G=""; for x in "$@"; do G="$G -g$x"; done
  S=$(date +%s)
  nvc --std=2008 --ieee-warnings=off -L $W --work=work:$W/work -e tb_irq $G -gG_OUT=$I/logs/$N.log -r > $I/logs/$N.out 2>&1
  echo "$N exit=$? secs=$(( $(date +%s) - S )) $(grep SUMMARY $I/logs/$N.log | cut -c1-60)" >> $I/logs/QUEUE.txt
}
# Q2: start reset, U start values (simulation) vs '0' (FPGA)
run q2_u_start20   w_h4u G_NOWR=1 G_START=20 G_ENL=16 G_FRAMES=2
run q2_z_start20   w_h4z G_NOWR=1 G_START=20 G_ENL=16 G_FRAMES=2
run q2_u_start100  w_h4u G_NOWR=1 G_START=6310 G_ENL=120 G_FRAMES=2
run q2_z_start100  w_h4z G_NOWR=1 G_START=6310 G_ENL=120 G_FRAMES=2
# Q2: KERNAL-like init, then a core-aligned reset at several raster positions, then $D01A=1 without ack
run q2_k_l100      w_h4z G_NOWR=2 G_RF=0 G_RL=100 G_RC=10 G_RLEN=40 G_ENL=110 G_FRAMES=2
run q2_k_l0        w_h4z G_NOWR=2 G_RF=1 G_RL=0 G_RC=30 G_RLEN=10 G_ENL=20 G_FRAMES=3
run q2_k_l311      w_h4z G_NOWR=2 G_RF=0 G_RL=311 G_RC=60 G_RLEN=10 G_ENL=20 G_FRAMES=2
run q2_k_ntsc_l100 w_h4z G_NTSC=true G_NOWR=2 G_RF=0 G_RL=100 G_RC=10 G_RLEN=40 G_ENL=110 G_FRAMES=2
run q2_k_ntsc_l262 w_h4z G_NTSC=true G_NOWR=2 G_RF=0 G_RL=262 G_RC=62 G_RLEN=10 G_ENL=20 G_FRAMES=2
# Q1: random lockstep, Fix 1 vs Fix 1 + H4 (both with '0' start values)
run q1_pal_300     w_h4z G_SEED1=11 G_SEED2=13 G_PWR=300 G_FRAMES=20
run q1_ntsc_300    w_h4z G_NTSC=true G_SEED1=17 G_SEED2=19 G_PWR=300 G_FRAMES=15
run q1_pal_040     w_h4z G_SEED1=23 G_SEED2=29 G_PWR=40 G_FRAMES=10
run q1_pal_rst     w_h4z G_SEED1=31 G_SEED2=37 G_PWR=300 G_PRST=3000 G_RSTLEN=40 G_RSTALIGN=1 G_FRAMES=8
run q1_f2_pal      w_f2z G_SEED1=41 G_SEED2=43 G_PWR=300 G_FRAMES=6
run q1_f2_ntsc     w_f2z G_NTSC=true G_SEED1=47 G_SEED2=53 G_PWR=300 G_FRAMES=4
run q1_pal_rstasync w_h4z G_SEED1=59 G_SEED2=61 G_PWR=300 G_PRST=100 G_RSTLEN=64 G_RSTALIGN=0 G_FRAMES=5
echo ALLDONE >> $I/logs/QUEUE.txt
