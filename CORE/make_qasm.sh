#!/usr/bin/env bash
# Build the QNICE assembler for this machine: the binaries are not in git, and
# the OS that compiled them last wins. Called by build_all.sh from CORE.
#
# done by sy2002 in 2026 and licensed under GPL v3
cc ../M2M/QNICE/assembler/qasm.c -o ../M2M/QNICE/assembler/qasm
cc ../M2M/QNICE/assembler/qasm2rom.c -o ../M2M/QNICE/assembler/qasm2rom
