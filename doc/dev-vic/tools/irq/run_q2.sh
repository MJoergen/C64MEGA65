#!/bin/bash
# Queue 2 (bench v2 with the VICE x64sc reference model). Usage: run_q2.sh <I-folder>
I=$1; cd $I; mkdir -p logs2
run() { N=$1; W=$I/$2; shift 2
  G=""; for x in "$@"; do G="$G -g$x"; done
  S=$(date +%s)
  nvc --std=2008 --ieee-warnings=off -L $W --work=work:$W/work -e tb_irq $G -gG_OUT=$I/logs2/$N.log -r > $I/logs2/$N.out 2>&1
  echo "$N exit=$? secs=$(( $(date +%s) - S ))" >> $I/logs2/QUEUE.txt
}
# rasterirq_hold emulation: $D012 := line + 1 written in cycle G_RC of every line 19..39, no acknowledge
run hold_pal_c63   w2_h4z G_NOWR=3 G_RC=63 G_FRAMES=1
run hold_pal_c62   w2_h4z G_NOWR=3 G_RC=62 G_FRAMES=1
run hold_pal_c01   w2_h4z G_NOWR=3 G_RC=1 G_FRAMES=1
run hold_ntsc_c65  w2_h4z G_NTSC=true G_NOWR=3 G_RC=65 G_FRAMES=1
run hold_f2_pal_c63 w2_f2z G_NOWR=3 G_RC=63 G_FRAMES=1
# random lockstep with VICE model
run r_pal_300      w2_h4z G_SEED1=11 G_SEED2=13 G_PWR=300 G_FRAMES=20
run r_ntsc_300     w2_h4z G_NTSC=true G_SEED1=17 G_SEED2=19 G_PWR=300 G_FRAMES=12
run r_pal_040      w2_h4z G_SEED1=23 G_SEED2=29 G_PWR=40 G_FRAMES=8
run r_pal_rst      w2_h4z G_SEED1=31 G_SEED2=37 G_PWR=300 G_PRST=3000 G_RSTLEN=40 G_RSTALIGN=1 G_FRAMES=6
run r_f2_pal       w2_f2z G_SEED1=41 G_SEED2=43 G_PWR=300 G_FRAMES=5
run r_f2_ntsc      w2_f2z G_NTSC=true G_SEED1=47 G_SEED2=53 G_PWR=300 G_FRAMES=3
run r_pal_rstasync w2_h4z G_SEED1=59 G_SEED2=61 G_PWR=300 G_PRST=100 G_RSTLEN=64 G_RSTALIGN=0 G_FRAMES=4
echo ALLDONE >> $I/logs2/QUEUE.txt
