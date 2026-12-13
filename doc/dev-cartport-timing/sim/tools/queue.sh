#!/usr/bin/env bash
W=${CARTPORT_SIM_WORK:?set CARTPORT_SIM_WORK to the work folder}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
cd "$HERE" || exit 2
until grep -q DONE $W/runs/sweep_pal.log; do sleep 10; done
step() { echo "=== $(date +%H:%M:%S) START $*"; "$@"; echo "=== $(date +%H:%M:%S) END $*"; }
step bash "$HERE/probe_variants.sh"
step python3 -I sweep.py "pal_M0,-1" base
step python3 -I sweep.py ntsc base
for v in B1 B2 B3; do step python3 -I sweep.py "pal_M90,0,-1" $v VICSTART,VICDHOLD; done
step python3 -I sweep.py "ntsc_M0,-1" base
step python3 -I sweep.py "pal_M60,120" base DATAHOLD,VICSTART,VICDHOLD,DMASETUP,DMADATAHOLD,DMADATASETUP
step python3 -I sweep.py "pal_M90,0,-1" D1 DMASETUP,DMADATASETUP,DMADATAHOLD
for v in P1 P2; do step python3 -I sweep.py "pal_M90,0" $v RWNREADY,PLAPROP,DATASETUP,DATAHOLD,VICSTART,VICDHOLD; done
for v in B1 B2 B3; do step python3 -I sweep.py "ntsc_M90,0,-1" $v VICSTART,VICDHOLD; done
step python3 -I sweep.py "ntsc_M60,120" base DATAHOLD,VICSTART,VICDHOLD,DMASETUP,DMADATAHOLD,DMADATASETUP
step python3 -I sweep.py "ntsc_M90,0,-1" D1 DMASETUP,DMADATASETUP,DMADATAHOLD
step python3 -I sweep.py port_pal base
echo "=== QUEUE DONE"
