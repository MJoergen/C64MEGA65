#!/usr/bin/env bash
# probe runs (MODE 1) on the variant builds: which edge each variant samples
W=${CARTPORT_SIM_WORK:?set CARTPORT_SIM_WORK to the work folder}
R="--max-stack-alloc=0 --ieee-asserts=disable"
cd $W/build/B1 && ./tb_tr $R -gMODE=1 -gTEST=12 -gTAG=s1_t12 -gLOG_C0=0 -gLOG_C1=200 -gLOG_Y0=50 -gLOG_Y1=51 > s1_t12.log 2>&1 &
cd $W/build/B2 && ./tb_tr $R -gMODE=1 -gTEST=12 -gTAG=s1_t12 -gLOG_C0=0 -gLOG_C1=200 -gLOG_Y0=50 -gLOG_Y1=51 > s1_t12.log 2>&1 &
cd $W/build/B3 && ./tb_tr $R -gMODE=1 -gTEST=12 -gTAG=s1_t12 -gLOG_C0=0 -gLOG_C1=200 -gLOG_Y0=50 -gLOG_Y1=51 > s1_t12.log 2>&1 &
cd $W/build/P1 && ./tb_tr $R -gMODE=1 -gTEST=11 -gTAG=s1_t11 -gLOG_C0=0 -gLOG_C1=400 > s1_t11.log 2>&1 &
cd $W/build/P2 && ./tb_tr $R -gMODE=1 -gTEST=11 -gTAG=s1_t11 -gLOG_C0=0 -gLOG_C1=400 > s1_t11.log 2>&1 &
wait
cd $W/build/D1 && ./tb_tr $R -gMODE=1 -gTEST=13 -gTAG=s1_t13 -gLOG_C0=190 -gLOG_C1=1125 -gLOG_Y0=50 -gLOG_Y1=60 > s1_t13.log 2>&1 &
cd $W/build/P1 && ./tb_tr $R -gMODE=1 -gTEST=12 -gTAG=s1_t12 -gLOG_C0=0 -gLOG_C1=200 -gLOG_Y0=50 -gLOG_Y1=51 > s1_t12.log 2>&1 &
cd $W/build/P2 && ./tb_tr $R -gMODE=1 -gTEST=12 -gTAG=s1_t12 -gLOG_C0=0 -gLOG_C1=200 -gLOG_Y0=50 -gLOG_Y1=51 > s1_t12.log 2>&1 &
cd $W/build/P1 && ./tb_tr $R -gMODE=1 -gTEST=13 -gTAG=s1_t13 -gLOG_C0=190 -gLOG_C1=1125 -gLOG_Y0=50 -gLOG_Y1=60 > s1_t13.log 2>&1 &
cd $W/build/P2 && ./tb_tr $R -gMODE=1 -gTEST=13 -gTAG=s1_t13 -gLOG_C0=190 -gLOG_C1=1125 -gLOG_Y0=50 -gLOG_Y1=60 > s1_t13.log 2>&1 &
wait
echo PROBES DONE
