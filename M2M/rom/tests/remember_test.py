#!/usr/bin/env python3
"""
Headless test of the remembered files (GitHub issue #32), see
doc/developers/menu.md, section "Remembered files": the rule of what is
remembered and the restore at the start of the core with its window.

The script cuts the real code out of the sources on every run and runs it in
the QNICE emulator with the real FAT32 library of the Monitor on a FAT32
image (option -a):

  * M2M/rom/remember.asm             all of it (the testbed defines RELEASE)
  * CORE/m2m-rom/remember_c64.asm    RMB_SLOT, RMB_SLOT_TEXT, RMB_C64_POST
  * M2M/rom/warnings.asm             WARN$OPEN and the key helpers of the
                                     windows (and WARN$ASK for WARN_PRE)
  * CORE/m2m-rom/warnings_c64.asm    WARN_PRE: no window while RMB_AUTO is set
  * PREP_LOAD_IMAGE                  (CORE/m2m-rom/m2m-rom.asm)
  * M2M$GET_SETTING, M2M$SET_SETTING, WORD2HEXSTR, SAVE_DEVSEL and
    RESTORE_DEVSEL                   (M2M/rom/tools.asm)
  * all of screen.asm, FRAME_FULLSCR, SELECT_LINE, CRTROM_G_ID,
    STRROM$OPEN/CLOSE and strings.asm

The hardware is modelled in RAM as in warnings_test.py: the M2M registers,
the 4k window, the screen and the banks of M2M$CFM_DATA (the menu state) are
variables, and a trap behind every instruction that writes through a register
acts like the hardware. Stubs replace SC$SESSION and SC$PRESS_IN (the
invisible menu session and the mount code of HANDLE_MOUNTING: a script says
for every call what the mount or load does), the key scanner (keys from a
script; the scenarios "real keys" use the real keyboard.asm instead, and
HANDLE_IO sets M2M$KEYBOARD from a script), HANDLE_IO, VD_MOUNTED, the
status of the CRT/ROM device, VD_MENGRP, CRTROM_M_GI and FB_RE_INIT. The
testbed wraps f32_cd and f32_fopen to inject other errors of the FAT32
library, and f32_fwrite to see what RMB$WRITE saves. Static checks on the sources: the texts of the windows, and the
places of the calls of RMB$INIT, RMB$RESTORE and RMB_C64_POST.

Every scenario is a list of steps that a driver runs one after the other: a
mount noted by RMB$NOTE, a Space (RMB$FORGET), a switch (RMB_C64_POST), the
restore (RMB$RESTORE) with keys for its window, a save (RMB$DIRTY, RMB$WRITE,
RMB$SAVED), and dumps of the state (the records, also the memory behind their
zero, the dirty flags, the path of the folder, VD_NXT_INFO, the counters
of sessions, calls of FB_RE_INIT and writes to M2M$CSR) and of the screen. An
independent model in Python computes the expected trace. The SD card log of
the emulator (QNICE_SD_LOG) shows that nothing reads the card when nothing is
to be restored. Then mutants of the extracted code; each must be caught.

Usage:  python3 remember_test.py [--keep] [--no-mutants]
Needs:  the QNICE assembler, emulator and monitor.out, see README.md.

done by sy2002 in 2026 and licensed under GPL v3
"""

import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import warnings_test as W           # noqa: E402  (hardware model, extraction)
import next_disk_test as ND         # noqa: E402  (FAT32 images with long names)

REPO = W.REPO
ROM = W.ROM
REMEMBER = os.path.join(ROM, "remember.asm")
REMEMBER_VARS = os.path.join(ROM, "remember_vars.asm")
STRINGS = os.path.join(ROM, "strings.asm")
SELECTFILE = os.path.join(ROM, "selectfile.asm")
REMEMBER_C64 = os.path.join(W.COREDIR, "remember_c64.asm")
SCREEN_VARS = os.path.join(ROM, "screen_vars.asm")

DX, DY = 45, 33                     # the screen of the full-screen window
JOBS = W.JOBS

# ---------------------------------------------------------------------------
# The testbed: a driver runs the steps of a scenario from the table TB_OPS
# (see Step below), the real code, the stubs and the hardware model
# ---------------------------------------------------------------------------
STUB_KEYS = r"""; the keys of the windows come from the script TB_KEYPTR
KEYB$SCAN       INCRB
                MOVE    TB_KEYN, R0
                ADD     1, @R0
                DECRB
                RET
KEYB$GETKEY     INCRB
                MOVE    TB_KEYN, R0
                ADD     1, @R0
                MOVE    TB_IOCNT, R0            ; a wait loop calls HANDLE_IO
                MOVE    TB_IOGK, R1             ; before every key (AGENTS.md
                CMP     @R0, @R1                ; rule 21)
                RBRA    _TBK_IO, !Z
                MOVE    S_NOIO, R8
                SYSCALL(puts, 1)
_TBK_IO         MOVE    @R0, @R1
                MOVE    TB_KEYPTR, R0
                MOVE    @R0, R1
                MOVE    @R1++, R8
                CMP     TB_KEY_END, R8
                RBRA    _TBK_STUCK, Z
                MOVE    R1, @R0
                CMP     TB_KEY_DUMP, R8
                RBRA    _TBK_RET, !Z
                RSUB    TB_SCRDUMP, 1
                XOR     R8, R8
_TBK_RET        DECRB
                RET
_TBK_STUCK      MOVE    S_STUCK, R8             ; a window waits for a key
                SYSCALL(puts, 1)                ; that the script does not have
                RSUB    TB_SCRDUMP, 1
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

"""

STUB_KEYS_VARS = """KEYB_PRESSED    .BLOCK  1
KEYB_NEWKEYS    .BLOCK  1"""

# HANDLE_IO with the real key scanner: the next state of M2M$KEYBOARD from the
# keyboard script, and IO$CYC_MID one tick later. A pair with bit 15 set in
# its keys dumps the screen when it starts.
REAL_KEYS_HIO = r"""                MOVE    TB_KS_PTR, R0
                MOVE    @R0, R1
                RBRA    _TBH_RET, Z             ; no script
                MOVE    TB_KS_LEFT, R2
                CMP     0, @R2
                RBRA    _TBH_1, !Z
                CMP     0xFFFF, @R1             ; the next pair
                RBRA    _TBH_STUCK, Z
                MOVE    @R1++, R3
                MOVE    R3, R4
                AND     0x7FFF, R4              ; bit 15: dump the screen
                NOT     R4, R4                  ; low active
                MOVE    M2M$KEYBOARD, R5
                MOVE    R4, @R5
                MOVE    @R1++, @R2
                MOVE    R1, @R0
                AND     0x8000, R3
                RBRA    _TBH_1, Z
                RSUB    TB_SCRDUMP, 1
_TBH_1          SUB     1, @R2
                MOVE    IO$CYC_MID, R0
                ADD     1, @R0
                RBRA    _TBH_RET, 1
_TBH_STUCK      MOVE    S_STUCK, R8
                SYSCALL(puts, 1)
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)
_TBH_RET
"""

TESTBED = r"""
#define RELEASE
#include "{qsysdef}"
#include "{mondef}"
#include "{msysdef}"
#include "{osm_const}"
#include "{globals}"

TB_WIN          .EQU    {win}
TB_WIN_END      .EQU    {win_end}
TB_CHR          .EQU    {chr}
TB_ATR          .EQU    {atr}
TB_CFMB         .EQU    {cfmb}
TB_KEY_DUMP     .EQU    0xD00D                  ; key script: dump the screen
TB_KEY_END      .EQU    0xFFFF                  ; key script: end

                .ORG    0x8000

; ----------------------------------------------------------------------------
; Driver
; ----------------------------------------------------------------------------
START           MOVE    S_BEGIN, R8
                SYSCALL(puts, 1)
                MOVE    SCR$SYS_DX, R0          ; the geometry of the screen
                MOVE    {dx}, @R0
                MOVE    SCR$SYS_DY, R0
                MOVE    {dy}, @R0
                MOVE    SCR$OSM_M_X, R0
                MOVE    0, @R0
                MOVE    SCR$OSM_M_Y, R0
                MOVE    0, @R0
                MOVE    SCR$OSM_M_DX, R0
                MOVE    {dx}, @R0
                MOVE    SCR$OSM_M_DY, R0
                MOVE    {dy}, @R0
                MOVE    SCR$OSM_O_X, R0
                MOVE    10, @R0
                MOVE    SCR$OSM_O_Y, R0
                MOVE    1, @R0
                MOVE    SCR$OSM_O_DX, R0
                MOVE    27, @R0
                MOVE    SCR$OSM_O_DY, R0
                MOVE    31, @R0
                MOVE    OPTM_ICOUNT, R0
                MOVE    {n}, @R0
                MOVE    CRTROM_MAN_NUM, R0
                MOVE    2, @R0
                MOVE    CRTROM_MAN_DEV, R0
                MOVE    0x0103, @R0++
                MOVE    0x0104, @R0
                MOVE    FB_STACK_INIT, R0
                MOVE    0xD000, @R0
                MOVE    M2M$KEYBOARD, R0        ; nothing pressed
                MOVE    0xFFFF, @R0

                MOVE    TB_OPS, R7              ; R7: next step
_TB_NEXT        MOVE    @R7++, R6               ; R6: the step
                RBRA    _TB_DONE, Z
                MOVE    TB_JUMP, R0
                ADD     R6, R0
                MOVE    @R0, R0
                ASUB    R0, 1
                RBRA    _TB_NEXT, 1
_TB_DONE        MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)

TB_JUMP         .DW     0, TB_INIT, TB_REC, TB_SET, TB_MNT_S, TB_CRT_S, TB_CD
                .DW     TB_ROOT, TB_NOTE, TB_FORGET, TB_POST, TB_RESTORE
                .DW     TB_KEYS, TB_PRESS, TB_KBD, TB_CFG, TB_DUMP, TB_WPRE
                .DW     TB_SDCHG, TB_POKE, TB_SCREEN, TB_TELLDUE, TB_KSCRIPT
                .DW     TB_KSCAN, TB_KEYCHK, TB_SAVEOP, TB_RAWREC

; 1: a start of the core: the variables as START_SHELL leaves them
TB_INIT         RSUB    RMB$INIT, 1
{keyb_init}
                XOR     R0, R0
                MOVE    HANDLE_DEV, R1
                MOVE    R0, @R1
                MOVE    SD_CHANGED, R1
                MOVE    R0, @R1
                MOVE    HM_PRESELECT, R1
                MOVE    R0, @R1
                MOVE    OPTM_DIRECT, R1
                MOVE    R0, @R1
                MOVE    VD_SDGEN, R1
                MOVE    R0, @R1
                MOVE    VD_NXT_INFO, R1
                MOVE    8, R2
_TBI_1          MOVE    R0, @R1++
                SUB     1, R2
                RBRA    _TBI_1, !Z
                MOVE    TB_VARS, R1             ; the counters and the state
                MOVE    TB_VARS_N, R2           ; of the stubs
_TBI_2          MOVE    R0, @R1++
                SUB     1, R2
                RBRA    _TBI_2, !Z
                MOVE    CONFIG_FILE, R1         ; a config file is in use
                MOVE    1, @R1
                MOVE    CRTROM_MAN_LDF, R1
                MOVE    R0, @R1++
                MOVE    R0, @R1
                MOVE    HM_KEYREAD, R1
                MOVE    R0, @R1
                RET

; 2: slot, string: a record as RMB$READ leaves it
TB_REC          MOVE    @R7++, R8
                RSUB    _RMB_REC, 1
                MOVE    R8, R9
                MOVE    @R7++, R8
                SYSCALL(strcpy, 1)
                RET

; 3: index, value: a bit of the menu state
TB_SET          MOVE    @R7++, R8
                MOVE    @R7++, R9
                RSUB    M2M$SET_SETTING, 1
                RET

; 4: drive, 0/1: a disk image is mounted
TB_MNT_S        MOVE    TB_MNT, R0
                ADD     @R7++, R0
                MOVE    @R7++, @R0
                RET

; 5: load flag and parse status of the .crt (CRT/ROM 1)
TB_CRT_S        MOVE    CRTROM_MAN_LDF, R0
                ADD     1, R0
                MOVE    @R7++, @R0
                MOVE    TB_PARSE, R0
                MOVE    @R7++, @R0
                RET

; 6: path: the file browser changes the folder (SELECT_FILE)
TB_CD           MOVE    @R7++, R9
                RSUB    RMB$CD_PATH, 1
                RET

; 7: HANDLE_DEV is mounted again (HANDLE_MOUNTING)
TB_ROOT         RSUB    RMB$ROOT, 1
                RET

; 8: number, mode, name: a mount or load succeeded, as in HANDLE_MOUNTING:
; RMB$NOTE while the full-screen window of the load is on the screen, then
; the window is hidden and RMB$TELL_DUE runs at the exit (_HM_SDMOUNTED7)
TB_NOTE         RSUB    FRAME_FULLSCR, 1
                MOVE    @R7++, R8
                MOVE    @R7++, R9
                MOVE    @R7++, R10
                RSUB    TB_REGS_IN, 1
                RSUB    TB_NOTE_CHK, 1
                RSUB    TB_REGS_OUT, 1
                RSUB    SCR$OSM_OFF, 1
                RSUB    TB_REGS_IN, 1
                RSUB    RMB$TELL_DUE, 1
                RSUB    TB_REGS_OUT, 1
                RET

; RMB$NOTE must neither wait (HANDLE_IO, key scanner) nor draw: the drive
; still has its old image while it runs
TB_NOTE_CHK     INCRB
                MOVE    TB_COUNTERS, R0
                MOVE    TB_CNT_SAVE, R1
                MOVE    4, R2
_TBNC_1         MOVE    @R0++, @R1++
                SUB     1, R2
                RBRA    _TBNC_1, !Z
                RSUB    RMB$NOTE, 1
                MOVE    TB_COUNTERS, R0
                MOVE    TB_CNT_SAVE, R1
                MOVE    4, R2
_TBNC_2         CMP     @R0++, @R1++
                RBRA    _TBNC_BAD, !Z
                SUB     1, R2
                RBRA    _TBNC_2, !Z
                DECRB
                RET
_TBNC_BAD       MOVE    R8, R0
                MOVE    S_NOTESIDE, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                DECRB
                RET

; 22: the keyboard script of the real key scanner: (keys, calls of HANDLE_IO)
; pairs, high active, 0xFFFF at the end; 23: a scan of the main loop;
; 24: what the next one who reads a key gets
TB_KSCRIPT      MOVE    TB_KS_PTR, R0
                MOVE    @R7++, @R0
                MOVE    TB_KS_LEFT, R0
                MOVE    0, @R0
                RET
TB_KSCAN        RSUB    KEYB$SCAN, 1
                RET
TB_KEYCHK       RSUB    KEYB$SCAN, 1
                RSUB    KEYB$GETKEY, 1
                MOVE    R8, R0
                MOVE    S_KEY, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                RET

; 21: an exit of HANDLE_MOUNTING without a mount (_HM_SDMOUNTED7)
TB_TELLDUE      RSUB    TB_REGS_IN, 1
                RSUB    RMB$TELL_DUE, 1
                RSUB    TB_REGS_OUT, 1
                RET

; 9: number, mode: Space emptied a drive or unloaded a CRT/ROM
TB_FORGET       MOVE    @R7++, R8
                MOVE    @R7++, R9
                RSUB    TB_REGS_IN, 1
                RSUB    RMB$FORGET, 1
                RSUB    TB_REGS_OUT, 1
                RET

; 10: group, index, value: a switch in the menu: OPTM_CB_SEL writes the bit,
; then OSM_SEL_POST calls RMB_C64_POST
TB_POST         MOVE    @R7++, R10              ; group
                MOVE    @R7++, R8               ; index
                MOVE    @R7++, R9               ; value
                RSUB    M2M$SET_SETTING, 1
                MOVE    R10, R8
                MOVE    0x5A5A, R10
                RSUB    TB_REGS_IN, 1
                RSUB    RMB_C64_POST, 1
                RSUB    TB_REGS_OUT, 1
                RET

; 11: the restore at the start; the selection of the device window stays
TB_RESTORE      MOVE    M2M$RAMROM_DEV, R0
                MOVE    0x0A5A, @R0
                MOVE    M2M$RAMROM_4KWIN, R0
                MOVE    0x0123, @R0
                MOVE    0x1111, R8
                MOVE    0x2222, R9
                MOVE    0x3333, R10
                RSUB    TB_REGS_IN, 1
                RSUB    RMB$RESTORE, 1
                RSUB    TB_REGS_OUT, 1
                MOVE    M2M$RAMROM_DEV, R0
                CMP     0x0A5A, @R0
                RBRA    _TBRS_BAD, !Z
                MOVE    M2M$RAMROM_4KWIN, R0
                CMP     0x0123, @R0
                RBRA    _TBRS_RET, Z
_TBRS_BAD       MOVE    S_DEVSEL, R8
                SYSCALL(puts, 1)
_TBRS_RET       RET

; 12: keys for the windows; 13: what the mount code does at each call
TB_KEYS         MOVE    TB_KEYPTR, R0
                MOVE    @R7++, @R0
                RET
TB_PRESS        MOVE    TB_PRESSPTR, R0
                MOVE    @R7++, @R0
                RET

; 14: M2M$KEYBOARD (low active); 15: first word of CONFIG_FILE
TB_KBD          MOVE    M2M$KEYBOARD, R0
                MOVE    @R7++, @R0
                RET
TB_CFG          MOVE    CONFIG_FILE, R0
                MOVE    @R7++, @R0
                RET

; 17: WARN_PRE for "CRT:" with Return: Carry 1 = a window cancelled it
TB_WPRE         MOVE    C64_OPTM_G_MOUNT_CRT, R8
                MOVE    1, R9
                MOVE    OPTM_KEY_SELECT, R10
                RSUB    TB_REGS_IN, 1
                RSUB    WARN_PRE, 1
                MOVE    S_WPRE0, R8
                RBRA    _TBWP_1, !C
                MOVE    S_WPRE1, R8
_TBWP_1         SYSCALL(puts, 1)
                MOVE    C64_OPTM_G_MOUNT_CRT, R8
                MOVE    1, R9
                MOVE    OPTM_KEY_SELECT, R10
                RSUB    TB_REGS_OUT, 1
                RET

; 18: SD_CHANGED; 19: address, value
TB_SDCHG        MOVE    SD_CHANGED, R0
                MOVE    @R7++, @R0
                RET
TB_POKE         MOVE    @R7++, R0
                MOVE    @R7++, @R0
                RET

; 20: the screen right now
TB_SCREEN       RSUB    TB_SCRDUMP, 1
                RET

; 25: a save as ROSM_SAVE does it: RMB$DIRTY, RMB$WRITE (f32_fwrite writes
; into TB_WBUF), RMB$SAVED. Prints the Carry of RMB$DIRTY, the number of
; bytes, and per record the number of bytes that are not zero behind its
; first zero byte and the bytes up to it
TB_SAVEOP       MOVE    TB_WCNT, R0
                MOVE    0, @R0
                RSUB    TB_REGS_IN, 1
                RSUB    RMB$DIRTY, 1
                MOVE    SR, R3                  ; R3: the Carry
                RSUB    TB_REGS_OUT, 1
                MOVE    S_SAVE, R8
                SYSCALL(puts, 1)
                MOVE    R3, R8
                SHR     2, R8
                AND     1, R8
                RSUB    PRHEX, 1
                MOVE    0x1234, R8              ; the file handle
                RSUB    TB_REGS_IN, 1
                RSUB    RMB$WRITE, 1
                RSUB    TB_REGS_OUT, 1
                MOVE    TB_WCNT, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                MOVE    TB_WBUF, R2             ; R2: the record
                MOVE    3, R3                   ; R3: records left
_TBSV_REC       XOR     R5, R5                  ; R5: 1 = behind the zero
                XOR     R1, R1                  ; R1: bytes not zero there
                MOVE    R2, R4
                MOVE    256, R0
_TBSV_B         CMP     0, @R4++
                RBRA    _TBSV_NZ, !Z
                MOVE    1, R5
                RBRA    _TBSV_N, 1
_TBSV_NZ        CMP     0, R5
                RBRA    _TBSV_N, Z
                ADD     1, R1
_TBSV_N         SUB     1, R0
                RBRA    _TBSV_B, !Z
                MOVE    S_W, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                RSUB    PRHEX, 1
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    R2, R8
                RSUB    PRSTR, 1
                MOVE    R4, R2
                SUB     1, R3
                RBRA    _TBSV_REC, !Z
                RSUB    TB_REGS_IN, 1
                RSUB    RMB$SAVED, 1
                RSUB    TB_REGS_OUT, 1
                RET

; 26: slot: the first 24 words of its record as they are in the memory, also
; behind a zero
TB_RAWREC       MOVE    S_RAW, R8
                SYSCALL(puts, 1)
                MOVE    @R7++, R8
                RSUB    _RMB_REC, 1
                MOVE    R8, R0
                MOVE    24, R1
_TBRW_1         MOVE    @R0++, R8
                RSUB    PRHEX, 1
                SUB     1, R1
                RBRA    _TBRW_1, !Z
                SYSCALL(crlf, 1)
                RET

; The register contract: R8..R12 and the register bank stay as they are
TB_REGS_IN      MOVE    TB_SAVE, R0
                MOVE    R8, @R0++
                MOVE    R9, @R0++
                MOVE    R10, @R0++
                MOVE    0x7B7B, R11
                MOVE    R11, @R0++
                MOVE    0x7C7C, R12
                MOVE    R12, @R0++
                MOVE    SR, R1
                AND     0xFF00, R1
                MOVE    R1, @R0
                RET
TB_REGS_OUT     INCRB
                MOVE    TB_SAVE, R0
                CMP     @R0++, R8
                RBRA    _TBRO_BAD, !Z
                CMP     @R0++, R9
                RBRA    _TBRO_BAD, !Z
                CMP     @R0++, R10
                RBRA    _TBRO_BAD, !Z
                CMP     @R0++, R11
                RBRA    _TBRO_BAD, !Z
                CMP     @R0++, R12
                RBRA    _TBRO_BAD, !Z
                DECRB
                MOVE    SR, R1                  ; (the bank of the caller)
                AND     0xFF00, R1
                MOVE    TB_SAVE, R0
                ADD     5, R0
                CMP     @R0, R1
                RBRA    _TBRO_RET, Z
                INCRB
_TBRO_BAD       MOVE    S_REGS, R8
                SYSCALL(puts, 1)
                DECRB
_TBRO_RET       RET

; 16: the state
TB_DUMP         INCRB
                MOVE    S_S, R8
                SYSCALL(puts, 1)
                MOVE    TB_DUMPLIST, R0         ; address, offset, 1 = as 0/1
_TBD_1          MOVE    @R0++, R1
                RBRA    _TBD_2, Z
                ADD     @R0++, R1
                MOVE    @R1, R8
                CMP     0, @R0++
                RBRA    _TBD_1B, Z
                CMP     0, R8
                RBRA    _TBD_1B, Z
                MOVE    1, R8
_TBD_1B         RSUB    PRHEX, 1
                RBRA    _TBD_1, 1
_TBD_2          SYSCALL(crlf, 1)
                MOVE    S_F, R8                 ; the path of the folder
                SYSCALL(puts, 1)
                MOVE    RMB_FOLDER, R8
                RSUB    PRSTR, 1
                XOR     R2, R2                  ; the records
_TBD_3          MOVE    S_R, R8
                SYSCALL(puts, 1)
                MOVE    R2, R8
                RSUB    _RMB_REC, 1
                RSUB    PRSTR, 1
                ADD     1, R2
                CMP     RMB_FILES, R2
                RBRA    _TBD_3, !Z
                DECRB
                RET

; DIRTY0..2 NOTED AUTO PRESEL HM_PRESELECT HM_KEYREAD FLD_ST FLD_DEEP SDGEN
; NXT0[0] NXT0[1] NXT0[3] NXT1[0] NXT1[1] NXT1[3] MNT0 MNT1 LDF1 PARSE SESS
; FBRE CSRW VWR TOLD CFGSTART SD_CHANGED SHOW PRESSN PEND IOCNT OSM
TB_DUMPLIST     .DW     RMB_DIRTY, 0, 0, RMB_DIRTY, 1, 0, RMB_DIRTY, 2, 0
                .DW     RMB_NOTED, 0, 0, RMB_AUTO, 0, 0, RMB_PRESEL, 0, 1
                .DW     HM_PRESELECT, 0, 1, HM_KEYREAD, 0, 0
                .DW     RMB_FLD_ST, 0, 0, RMB_FLD_DEEP, 0, 0, VD_SDGEN, 0, 0
                .DW     VD_NXT_INFO, 0, 0, VD_NXT_INFO, 1, 0, VD_NXT_INFO, 3, 0
                .DW     VD_NXT_INFO, 4, 0, VD_NXT_INFO, 5, 0, VD_NXT_INFO, 7, 0
                .DW     TB_MNT, 0, 0, TB_MNT, 1, 0, CRTROM_MAN_LDF, 1, 0
                .DW     TB_PARSE, 0, 0, TB_SESS, 0, 0, TB_FBRE, 0, 0
                .DW     TB_CSRW_SET, 0, 0, TB_VWR_SET, 0, 0, RMB_TOLD_SD, 0, 0
                .DW     RMB_CFG_START, 0, 0, SD_CHANGED, 0, 0, TB_SHOW, 0, 0
                .DW     TB_PRESSN, 0, 0, RMB_PEND, 0, 0, TB_IOCNT, 0, 0
                .DW     M2M$CSR, 0, 1, 0

; a string as 4 hex digits per character, "-" if it is empty
PRSTR           INCRB
                MOVE    R8, R0
                CMP     0, @R0
                RBRA    _PRS_1, !Z
                MOVE    S_EMPTY, R8
                SYSCALL(puts, 1)
                RBRA    _PRS_RET, 1
_PRS_1          MOVE    @R0++, R8
                RBRA    _PRS_RET, Z
                SYSCALL(puthex, 1)
                RBRA    _PRS_1, 1
_PRS_RET        SYSCALL(crlf, 1)
                DECRB
                RET

PRHEX           MOVE    R8, @--SP
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                SYSCALL(puthex, 1)
                RET

; The screen: the characters of the lines 1 to 31, columns 1 to 43, and the
; attribute in column 1 of each of these lines
TB_SCRDUMP      SYSCALL(enter, 1)
                MOVE    S_SCR, R8
                SYSCALL(puts, 1)
                MOVE    1, R1                   ; R1: line
_TBSD_1         MOVE    S_L, R8
                SYSCALL(puts, 1)
                MOVE    R1, R8
                MOVE    {dx}, R9
                SYSCALL(mulu, 1)
                ADD     1, R10                  ; R10: offset of column 1
                MOVE    R10, R2
                ADD     TB_CHR, R2
                MOVE    43, R3
_TBSD_2         MOVE    @R2++, R8
                SYSCALL(puthex, 1)
                SUB     1, R3
                RBRA    _TBSD_2, !Z
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                ADD     TB_ATR, R10
                MOVE    @R10, R8
                SYSCALL(puthex, 1)
                SYSCALL(crlf, 1)
                ADD     1, R1
                CMP     32, R1
                RBRA    _TBSD_1, !Z
                MOVE    S_OSM, R8               ; is the window visible?
                SYSCALL(puts, 1)
                MOVE    M2M$CSR, R8
                MOVE    @R8, R8
                AND     M2M$CSR_OSM, R8
                RSUB    PRHEX, 1
                MOVE    M2M$OSM_XY, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    M2M$OSM_DXDY, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                SYSCALL(crlf, 1)
                SYSCALL(leave, 1)
                RET

; ----------------------------------------------------------------------------
; The trap behind every write through a register
; ----------------------------------------------------------------------------
{trap_entries}

_TBW_COMMON     MOVE    R1, @--SP
                MOVE    R2, @--SP
                CMP     TB_WIN, R0
                RBRA    _TBW_REG, N             ; below the window
                CMP     TB_WIN_END, R0
                RBRA    _TBW_REG, !N            ; above the window
                MOVE    R0, R1                  ; R1: offset in the window
                SUB     TB_WIN, R1
                MOVE    M2M$RAMROM_4KWIN, R2
                CMP     0, @R2
                RBRA    _TBW_BADW, !Z
                MOVE    M2M$RAMROM_DEV, R2
                MOVE    @R2, R2
                CMP     M2M$VRAM_DATA, R2
                RBRA    _TBW_W1, !Z
                ADD     TB_CHR, R1
                RBRA    _TBW_W2, 1
_TBW_W1         CMP     M2M$VRAM_ATTR, R2
                RBRA    _TBW_BADW, !Z
                ADD     TB_ATR, R1
_TBW_W2         MOVE    @R0, @R1
                MOVE    TB_VWR_SET, R1
                MOVE    1, @R1
                MOVE    TB_VWRN, R1
                ADD     1, @R1
                RBRA    _TBW_RET, 1
_TBW_BADW       MOVE    R8, @--SP               ; a write into another device
                MOVE    S_BADW, R8
                SYSCALL(puts, 1)
                MOVE    @SP++, R8
                RBRA    _TBW_RET, 1
_TBW_REG        CMP     M2M$CSR, R0
                RBRA    _TBW_R1, !Z
                MOVE    TB_CSRW_SET, R1
                MOVE    1, @R1
                MOVE    TB_CSRWN, R1
                ADD     1, @R1
                RBRA    _TBW_RET, 1
_TBW_R1         CMP     M2M$CFM_ADDR, R0
                RBRA    _TBW_R2, !Z
                MOVE    @R0, R1                 ; select a bank: the data
                AND     31, R1                  ; register shows it
                ADD     TB_CFMB, R1
                MOVE    M2M$CFM_DATA, R2
                MOVE    @R1, @R2
                RBRA    _TBW_RET, 1
_TBW_R2         CMP     M2M$CFM_DATA, R0
                RBRA    _TBW_RET, !Z
                MOVE    M2M$CFM_ADDR, R1        ; write into the selected bank
                MOVE    @R1, R1
                AND     31, R1
                ADD     TB_CFMB, R1
                MOVE    @R0, @R1
_TBW_RET        MOVE    @SP++, R2
                MOVE    @SP++, R1
                MOVE    @SP++, R0
                MOVE    @SP++, SR
                ABRA    @SP++, 1

; ----------------------------------------------------------------------------
; Stubs
; ----------------------------------------------------------------------------

; SC$SESSION: runs the routine R8 with R9 in R8 like HELP_MENU does
SC$SESSION      INCRB
                MOVE    R8, R0
                MOVE    S_SESS, R8
                SYSCALL(puts, 1)
                MOVE    TB_SESS, R1
                ADD     1, @R1
                MOVE    OPTM_DIRECT, R1
                MOVE    1, @R1
                MOVE    R9, R8
                ASUB    R0, 1
                MOVE    OPTM_DIRECT, R1
                MOVE    0, @R1
                MOVE    R8, R0
                MOVE    S_SESSEND, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                DECRB
                RET

; SC$PRESS_IN: the mount code (HANDLE_MOUNTING) on the line of the group R8.
; The script TB_PRESSPTR says what happens: 1 = the preselected file is
; loaded, 2 = (folder, name) the user picks this file in the file browser,
; 3 = nothing (Run/Stop in the file browser), 4 = the parser of the .crt
; fails, 5 = the write cache is dirty (HM_PRESELECT stays), 6 = the line is
; not selected, 7 = like 1, and the SD card changed (SD_CHANGED), 8 = like
; 1, but the drive is not mounted afterwards (vdrives.vhd ignores the strobe
; while the C64 is in reset), 9 = like 3, with a call of HANDLE_IO (a key
; can change meanwhile), 10 = like 2, but the drive is not mounted
; afterwards or the parser of the .crt fails after the note. Prints
; "@P group RMB_AUTO outcome" and the preselected name.
SC$PRESS_IN     SYSCALL(enter, 1)
                MOVE    R8, R0                  ; R0: group
                XOR     R1, R1                  ; R1: number
                XOR     R2, R2                  ; R2: mode
                CMP     C64_OPTM_G_MOUNT_8, R0
                RBRA    _TBP_1, Z
                MOVE    1, R1
                CMP     C64_OPTM_G_MOUNT_9, R0
                RBRA    _TBP_1, Z
                MOVE    1, R2
_TBP_1          MOVE    TB_PRESSN, R3
                ADD     1, @R3
                MOVE    TB_PRESSPTR, R3
                MOVE    @R3, R4
                MOVE    @R4++, R5               ; R5: outcome
                MOVE    R4, @R3
                MOVE    S_P, R8
                SYSCALL(puts, 1)
                MOVE    R0, R8
                RSUB    PRHEX, 1
                MOVE    RMB_AUTO, R8
                MOVE    @R8, R8
                RSUB    PRHEX, 1
                MOVE    R5, R8
                RSUB    PRHEX, 1
                MOVE    S_BLANK, R8
                SYSCALL(puts, 1)
                MOVE    HM_PRESELECT, R8
                MOVE    @R8, R6                 ; R6: preselected name
                MOVE    R6, R8
                RBRA    _TBP_2, !Z
                MOVE    S_ZERO, R8
_TBP_2          RSUB    PRSTR, 1
                CMP     9, R5                   ; 9: like 3, and time passes:
                RBRA    _TBP_N9, !Z             ; one call of HANDLE_IO
                RSUB    HANDLE_IO, 1
                MOVE    3, R5
_TBP_N9         CMP     6, R5
                RBRA    _TBP_NOSEL, Z
                CMP     5, R5
                RBRA    _TBP_RET1, Z
                RSUB    FRAME_FULLSCR, 1        ; the window of HANDLE_MOUNTING
                MOVE    HM_PRESELECT, R3        ; used once
                MOVE    0, @R3
                CMP     3, R5
                RBRA    _TBP_RET1, Z
                CMP     4, R5
                RBRA    _TBP_PARSE, Z
                CMP     2, R5
                RBRA    _TBP_BRW, Z
                CMP     10, R5
                RBRA    _TBP_LOAD, !Z
_TBP_BRW        MOVE    @R4++, R9               ; 2: the folder of the file
                RSUB    RMB$CD_PATH, 1          ; browser and the name
                MOVE    @R4++, R6
                MOVE    TB_PRESSPTR, R3
                MOVE    R4, @R3
_TBP_LOAD       CMP     7, R5                   ; 7: the load worked and the
                RBRA    _TBP_LOAD1, !Z          ; SD card changed meanwhile
                MOVE    SD_CHANGED, R3
                MOVE    1, @R3
_TBP_LOAD1      MOVE    R1, R8                  ; the load worked
                MOVE    R2, R9
                MOVE    R6, R10
                RSUB    TB_NOTE_CHK, 1
                CMP     0, R2
                RBRA    _TBP_CRT, !Z
                CMP     8, R5                   ; 8: vdrives.vhd ignored the
                RBRA    _TBP_NXT, Z             ; strobe (C64 in reset)
                CMP     10, R5
                RBRA    _TBP_NXT, Z
                MOVE    TB_MNT, R3              ; a drive: mounted, and
                ADD     R1, R3                  ; VD_NXT_INFO as HANDLE_MOUNTING
                MOVE    1, @R3                  ; writes it
_TBP_NXT        MOVE    R1, R3
                ADD     R3, R3
                ADD     R3, R3
                ADD     VD_NXT_INFO, R3
                MOVE    VD_SDGEN, R4
                MOVE    @R4, @R3++
                MOVE    HANDLE_DEV, R4
                ADD     FAT32$DEV_AD_1STCLUS_LO, R4
                MOVE    @R4++, @R3++
                MOVE    @R4, @R3++
                MOVE    FB_STACK, R4
                MOVE    @R4, @R3
                RBRA    _TBP_RET1, 1
_TBP_CRT        CMP     10, R5                  ; 10: the parser fails
                RBRA    _TBP_PARSE, Z
                MOVE    CRTROM_MAN_LDF, R3      ; the .crt is loaded
                ADD     R1, R3
                MOVE    1, @R3
                MOVE    TB_PARSE, R3
                MOVE    CRTROM_CSR_PT_OK, @R3
                RBRA    _TBP_RET1, 1
_TBP_PARSE      MOVE    CRTROM_MAN_LDF, R3      ; status OK, the parser failed
                ADD     R1, R3
                MOVE    1, @R3
                MOVE    TB_PARSE, R3
                MOVE    CRTROM_CSR_PT_ERR, @R3
_TBP_RET1       RSUB    SCR$OSM_OFF, 1          ; the exit of HANDLE_MOUNTING:
                RSUB    RMB$TELL_DUE, 1         ; the window of RMB$NOTE
                MOVE    1, R8
                RBRA    _TBP_RET, 1
_TBP_NOSEL      XOR     R8, R8
_TBP_RET        MOVE    R8, @--SP
                SYSCALL(leave, 1)
                MOVE    @SP++, R8
                RET

{keyb}
HANDLE_IO       INCRB
                MOVE    TB_IOCNT, R0
                ADD     1, @R0
                MOVE    TB_IOCNTX, R0
                ADD     1, @R0
{hio_keys}                DECRB
                RET

; the FAT32 calls of the restore: an error code in TB_CDERR or TB_FOERR is
; returned once instead of the real call
f32_cd          MOVE    R0, @--SP
                MOVE    TB_CDERR, R0
                CMP     0, @R0
                RBRA    _TBCD_REAL, Z
                MOVE    @R0, R9
                MOVE    0, @R0
                MOVE    @SP++, R0
                RET
_TBCD_REAL      MOVE    @SP++, R0
                ABRA    {real_cd}, 1
f32_fopen       MOVE    R0, @--SP
                MOVE    TB_FOERR, R0
                CMP     0, @R0
                RBRA    _TBFO_REAL, Z
                MOVE    @R0, R10
                MOVE    0, @R0
                MOVE    @SP++, R0
                RET
_TBFO_REAL      MOVE    @SP++, R0
                ABRA    {real_fopen}, 1

; f32_fwrite of RMB$WRITE: the bytes go into TB_WBUF
f32_fwrite      INCRB
                MOVE    TB_WCNT, R0
                MOVE    @R0, R1
                ADD     1, @R0
                CMP     TB_WBUF_N, R1
                RBRA    _TBFW_RET, !N
                ADD     TB_WBUF, R1
                MOVE    R9, @R1
_TBFW_RET       XOR     R9, R9                  ; no error
                DECRB
                RET

; Carry = drive R8 is mounted; R8 unchanged
VD_MOUNTED      INCRB
                MOVE    TB_MNT, R0
                ADD     R8, R0
                AND     0xFFFB, SR
                CMP     0, @R0
                RBRA    _TBVM_RET, Z
                OR      0x0004, SR
_TBVM_RET       DECRB
                RET

; the parse status of the CRT/ROM device
CRTROM_CSR_R    MOVE    0x7777, R10
                CMP     CRTROM_CSR_PARSEST, R9
                RBRA    _TBCR_RET, !Z
                MOVE    TB_PARSE, R10
                MOVE    @R10, R10
_TBCR_RET       RET

; the lines of the drives and of the CRT/ROMs: group (with flags) and index
VD_MENGRP       MOVE    M2M$RAMROM_DEV, R9      ; the config device, like
                MOVE    M2M$CONFIG, @R9         ; the real routine
                MOVE    M2M$RAMROM_4KWIN, R9
                MOVE    M2M$CFG_OPTM_GROUPS, @R9
                MOVE    R8, R9
                ADD     2, R9
                ADD     R8, R9
                MOVE    C64_OPTM_G_MOUNT_8, R10
                ADD     R8, R10
                MOVE    R10, R8
                OR      0x8800, R8
                OR      0x0004, SR
                RET
CRTROM_M_GI     MOVE    M2M$RAMROM_DEV, R9      ; the config device, like
                MOVE    M2M$CONFIG, @R9         ; the real routine
                MOVE    M2M$RAMROM_4KWIN, R9
                MOVE    M2M$CFG_OPTM_GROUPS, @R9
                MOVE    R8, R9
                ADD     27, R9
                CMP     0, R8
                RBRA    _TBGI_1, !Z
                MOVE    C64_OPTM_G_LOAD_PRG, R8
                OR      0x8000, R8
                OR      0x0004, SR
                RET
_TBGI_1         MOVE    C64_OPTM_G_MOUNT_CRT, R8
                OR      0x8000, R8
                OR      0x0004, SR
                RET

FB_RE_INIT      INCRB
                MOVE    TB_FBRE, R0
                ADD     1, @R0
                DECRB
                RET
OPTM_SHOW       INCRB
                MOVE    TB_SHOW, R0
                ADD     1, @R0
                DECRB
                RET
VD_ANY_DIRTY    AND     0xFFFB, SR
                RET
OPTM_SET        RET
RESET_CORE      RET
FATAL           MOVE    R8, R0
                MOVE    S_FATAL, R8
                SYSCALL(puts, 1)
                MOVE    R9, R8
                RSUB    PRHEX, 1
                MOVE    S_DONE, R8
                SYSCALL(puts, 1)
                SYSCALL(exit, 1)
FATAL_IDX       RBRA    FATAL, 1

S_BEGIN         .ASCII_W "\n== BEGIN ==\n"
S_DONE          .ASCII_W "\n@DONE\n"
S_S             .ASCII_W "\n@S"
S_F             .ASCII_W "@F "
S_R             .ASCII_W "@R "
S_P             .ASCII_W "\n@P"
S_SCR           .ASCII_W "\n@SCR\n"
S_L             .ASCII_W "@L "
S_OSM           .ASCII_W "@OSM"
S_KEY           .ASCII_W "\n@KEY"
S_NOIO          .ASCII_W "\n@KEY WITHOUT HANDLE_IO\n"
S_SESS          .ASCII_W "\n@SESSION\n"
S_SESSEND       .ASCII_W "\n@SESSEND\n"
S_WPRE0         .ASCII_W "\n@WPRE 0\n"
S_WPRE1         .ASCII_W "\n@WPRE 1\n"
S_REGS          .ASCII_W "\n@REGS CHANGED\n"
S_NOTESIDE      .ASCII_W "\n@NOTE WAITS OR DRAWS\n"
S_DEVSEL        .ASCII_W "\n@DEVSEL CHANGED\n"
S_STUCK         .ASCII_W "\n@STUCK\n"
S_FATAL         .ASCII_W "\n@FATAL"
S_BADW          .ASCII_W "\n@BADWRITE\n"
S_EMPTY         .ASCII_W "-"
S_SAVE          .ASCII_W "\n@SAVE"
S_W             .ASCII_W "@W"
S_RAW           .ASCII_W "\n@RAW"
S_ZERO          .DW     0
S_BLANK         .ASCII_W " "

; ----------------------------------------------------------------------------
; The real code
; ----------------------------------------------------------------------------
{code}

; ----------------------------------------------------------------------------
; Data of the scenario
; ----------------------------------------------------------------------------
TB_OPS
{ops}
{data}

; ----------------------------------------------------------------------------
; Variables
; ----------------------------------------------------------------------------
#include "{screen_vars}"
#include "{remember_vars}"
{keyb_vars}
OPTM_ICOUNT     .BLOCK  1
OPTM_DIRECT     .BLOCK  1
HM_KEYREAD      .BLOCK  1
HM_PRESELECT    .BLOCK  1
VD_SDGEN        .BLOCK  1
VD_NXT_INFO     .BLOCK  8
SD_CHANGED      .BLOCK  1
FB_STACK_INIT   .BLOCK  1
FB_STACK        .BLOCK  1
SCRATCH_HEX     .BLOCK  5
WARN_REU_CRT_OK .BLOCK  1
CRTROM_MAN_NUM  .BLOCK  1
CRTROM_MAN_LDF  .BLOCK  2
CRTROM_MAN_DEV  .BLOCK  2
CRTROM_AUT_LDF  .BLOCK  4
HEAP            .BLOCK  1
TB_SAVE         .BLOCK  6
TB_KEYPTR       .BLOCK  1
TB_PRESSPTR     .BLOCK  1
TB_VARS                                         ; TB_INIT clears from here..
TB_MNT          .BLOCK  2
TB_PARSE        .BLOCK  1
TB_SESS         .BLOCK  1
TB_FBRE         .BLOCK  1
TB_CSRW_SET     .BLOCK  1
TB_VWR_SET      .BLOCK  1
TB_SHOW         .BLOCK  1
TB_PRESSN       .BLOCK  1
TB_IOCNT        .BLOCK  1
TB_IOGK         .BLOCK  1                       ; TB_IOCNT at the last key
TB_CDERR        .BLOCK  1
TB_FOERR        .BLOCK  1
TB_KS_PTR       .BLOCK  1                       ; keyboard script (real keys)
TB_KS_LEFT      .BLOCK  1                       ; ..up to here
TB_VARS_N       .EQU    15
TB_COUNTERS                                     ; sampled around RMB$NOTE
TB_KEYN         .BLOCK  1
TB_VWRN         .BLOCK  1
TB_CSRWN        .BLOCK  1
TB_IOCNTX       .BLOCK  1
TB_CNT_SAVE     .BLOCK  4
HANDLE_DEV      .BLOCK  FAT32$DEV_STRUCT_SIZE
CONFIG_FILE     .BLOCK  FAT32$FDH_STRUCT_SIZE
_DIRBR_FH       .BLOCK  FAT32$FDH_STRUCT_SIZE
TB_WCNT         .BLOCK  1
TB_WBUF_N       .EQU    768
TB_WBUF         .BLOCK  768
TB_END          .BLOCK  1
"""


def real_code():
    sep = r"^; -{10}"
    return {
        "remember": W.read(REMEMBER),
        "remember_c64": W.read(REMEMBER_C64),
        "warn": W.read(W.WARN),
        "warn_c64": W.read(W.WARN_C64),
        "prep": W.cut(W.CORE, r"^PREP_LOAD_IMAGE\s+INCRB", end=r"^; UNLOAD_CRTROM callback function"),
        "prep_data": W.equ_lines(W.CORE, r"^(C64_IMGTYPE_\w+|D64_VARIANT_CNT)\s+\.EQU") +
                     W.equ_lines(W.CORE, r"^D64_STDSIZE_[LH]\s+\.DW"),
        "tools": W.cut(W.TOOLS, r"^M2M\$GET_SETTING\s+INCRB", end=r"^; M2M\$FORCE_MENU"),
        "hex": W.cut(W.TOOLS, r"^WORD2HEXSTR\s+INCRB", through=r"^_WORD2HEXSTR_DG"),
        "devsel": W.cut(W.TOOLS, r"^SAVE_DEVSEL\s+INCRB", end=sep),
        "screen": W.read(W.SCREEN),
        "frame": W.cut(W.SHELL, r"^FRAME_FULLSCR\s+SYSCALL\(enter, 1\)", through=r"^\s+RET\b"),
        "selline": W.cut(SELECTFILE, r"^SELECT_LINE\s+SYSCALL\(enter, 1\)", through=r"^\s+RET\b"),
        "crtgid": W.cut(W.CRTROM, r"^CRTROM_G_ID\s+INCRB", end=sep),
        "crmn": W.cut(W.CRTROM, r"^_CRMN_C0\s", through=r"^\s+RET\b"),
        "strrom": W.cut(W.STRROM, r"^STRROM\$OPEN\s+INCRB", through=r"^STRROM\$TAB_END"),
        "menu_equ": W.equ_lines(os.path.join(ROM, "menu.asm"), r"^(OPTM_KEY_\w+|OPTM_IR_\w+)\s+\.EQU"),
    }


ORDER = ["remember", "remember_c64", "warn", "warn_c64", "prep", "tools", "hex", "devsel",
         "screen", "frame", "selline", "crtgid", "crmn", "strrom"]
NOT_INSTRUMENTED = {"prep_data", "strrom", "menu_equ"}


def build_code(code):
    traps = set()
    body = [code["prep_data"], code["menu_equ"]]
    for k in ORDER:
        body.append("; ---- real code: %s ----" % k)
        body.append(code[k] if k in NOT_INSTRUMENTED else W.instrument(code[k], traps))
    body.append("WRN_WRONG_IMG   .ASCII_W \"wrong image\"")
    body.append("WRN_CRT_TOO_BIG .ASCII_W \"crt too big\"")
    body.append("#include \"%s\"" % STRINGS)
    return "\n".join(body), traps


class Env:
    """Work folder, constants and the sysdef copies, shared by all runs."""
    def __init__(self, work):
        self.work = work
        self.consts, self.osm_const, self.globals = W.export_consts(work)
        self.pm, self.pq = W.sysdef_copies(work)
        cfg = re.sub(r"--[^\n]*", "", W.read(W.CONFIG))
        self.n = W.vhdl_natural(cfg, "OPTM_SIZE")
        # the entries of the Monitor, without f32_cd and f32_fopen: the
        # testbed wraps them to inject errors of the FAT32 library
        mon = W.read(W.MONDEF)
        self.real_cd = int(re.search(r"^f32_cd\s+\.EQU\s+(0x[0-9A-Fa-f]+)", mon, re.M).group(1), 16)
        self.real_fopen = int(re.search(r"^f32_fopen\s+\.EQU\s+(0x[0-9A-Fa-f]+)", mon, re.M).group(1), 16)
        self.mondef = os.path.join(work, "monitor_tb.def")
        open(self.mondef, "w").write("".join(l + "\n" for l in mon.split("\n")
                                             if not re.match(r"^(f32_cd|f32_fopen|f32_fwrite)\s", l)))
        self.env = dict(os.environ)
        self.env["PATH"] = os.path.join(os.path.expanduser("~"), ".local", "opt", "noclip", "bin") + \
            os.pathsep + self.env.get("PATH", "")


def assemble(env, code, ops, data, name, real_keys=False):
    text, traps = build_code(code)
    if real_keys:
        text += "\n; ---- real code: keyboard ----\n" + W.read(W.KEYBOARD)
    src = TESTBED.format(
        qsysdef=env.pq, mondef=env.mondef, msysdef=env.pm, osm_const=env.osm_const, globals=env.globals,
        keyb="" if real_keys else STUB_KEYS, hio_keys=REAL_KEYS_HIO if real_keys else "",
        keyb_init="                RSUB    KEYB$INIT, 1" if real_keys else "",
        keyb_vars=('#include "%s"' % os.path.join(ROM, "keyboard_vars.asm")) if real_keys else STUB_KEYS_VARS,
        real_cd="0x%04X" % env.real_cd, real_fopen="0x%04X" % env.real_fopen,
        win="0x%04X" % W.WIN, win_end="0x%04X" % W.WIN_END, chr="0x%04X" % W.CHR,
        atr="0x%04X" % W.ATR, cfmb="0x%04X" % W.CFMB, dx=DX, dy=DY, n=env.n,
        trap_entries=W.trap_entries(traps), code=text, ops=ops, data=data,
        screen_vars=SCREEN_VARS, remember_vars=REMEMBER_VARS)
    folder = os.path.join(env.work, name)
    os.makedirs(folder, exist_ok=True)
    open(os.path.join(folder, "tb.asm"), "w").write(src)
    r = subprocess.run([W.ASM, "tb.asm"], cwd=folder, capture_output=True, text=True, env=env.env)
    out = os.path.join(folder, "tb.out")
    if not os.path.exists(out) or "assemble:" in r.stdout:
        return None, "assembly failed: " + (r.stdout + r.stderr)[-1500:]
    return folder, None


# ---------------------------------------------------------------------------
# The texts of the windows, read from the sources (the model renders the
# screen with them; static_checks() checks their geometry)
# ---------------------------------------------------------------------------
def asm_strings(path):
    """label -> text of every .ASCII_W/.ASCII_P string (continuation lines
    joined), with the escapes \\n turned into a new line."""
    out, label, parts = {}, None, []
    for line in W.read(path).split("\n"):
        m = re.match(r'^([A-Za-z_$][\w$]*)?\s+\.ASCII_([WP])\s+"((?:[^"\\]|\\.)*)"', line)
        if not m:
            label = None
            continue
        if m.group(1):
            label, parts = m.group(1), []
        if label is None:
            continue
        parts.append(m.group(3))
        if m.group(2) == "W":
            out[label] = "".join(parts).replace("\\n", "\n")
            label = None
    return out


# ---------------------------------------------------------------------------
# The FAT32 image: next_disk_test.Image with files of a given size (only the
# directory entry has the size, PREP_LOAD_IMAGE looks at nothing else)
# ---------------------------------------------------------------------------
class Image(ND.Image):
    def layout(self, node, is_root, parent_clus):
        for ch in node["children"]:
            if ch["dir"]:
                size = self.dir_size(ch, False)
                ch["chain"] = self.alloc(-(-size // ND.CLUS_BYTES))
            else:
                ch["size"] = ch.get("bytes", 100 + len(ch["name"]))
                ch["chain"] = self.alloc(1)
                self.put_chain(ch["chain"], ch["name"].encode("utf-16-le"))
            ch["cluster"] = ch["chain"][0]
        own = None if is_root else node["cluster"]
        self.put_chain(node["chain"], self.dir_bytes(node, own, None if is_root else parent_clus))
        for ch in node["children"]:
            if ch["dir"]:
                self.layout(ch, False, own)


def Fs(name, size):
    f = ND.F(name)
    f["bytes"] = size
    return f


D64, D64_40, D81 = 174848, 196608, 819200
CRT_MAX = 0x002E8000
SPECIAL_DIR = "Sp\u00e9cial \u0105"         # bytes 0xE9 and 0x05 in the path
SPECIAL_FILE = "D\u00e4mon\u0105.d64"         # bytes 0xE4 and 0x05
LONG_DIR = "The Very Long Adventure Game Folder With A Name That Goes On And On"
LONG_SUB = "And Another Folder Level With A Long Name Too"

TREE = [
    Fs("Root.d64", D64_40),
    ND.D("c64", [
        ND.D("games", [
            Fs("Foo.d64", D64),
            ND.D("deep", [ND.D("deeper", [Fs("Disk 1.d64", D64), Fs("Disk 2.d64", D64)])]),
        ]),
        Fs("Bar.d81", D81),
        Fs("bad.d64", 1000),
        ND.D("carts", [Fs("Good.crt", 8192), Fs("Huge.crt", CRT_MAX + 1), Fs("Edge.crt", CRT_MAX)]),
        ND.D(SPECIAL_DIR, [Fs(SPECIAL_FILE, D64)]),
        ND.D(LONG_DIR, [ND.D(LONG_SUB, [Fs("disk.d64", D64)])]),
    ]),
]


def path_bytes(path):
    """The path as the FAT32 library returns it: the low byte of every UTF-16
    code unit of the long names."""
    return [ord(c) & 0xFF for c in path]


def up8(name):
    """Upper case like STR$TO_UPPER of the Monitor (a to z only), on the bytes
    that the FAT32 library returns."""
    return [b - 32 if 0x61 <= b <= 0x7A else b for b in path_bytes(name)]


def tree_lookup(root, path):
    """The node of an absolute path (case insensitive like FAT32) or None."""
    node = root
    for seg in [s for s in path.split("/") if s]:
        if not node["dir"]:
            return None
        hit = [c for c in node["children"] if up8(c["name"]) == up8(seg)]
        if not hit:
            return None
        node = hit[0]
    return node


# ---------------------------------------------------------------------------
# The model: what the Shell remembers, restores and shows
# ---------------------------------------------------------------------------
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT = 0x01, 0x02, 0x04, 0x08
KEY_RETURN, KEY_SPACE, KEY_RUNSTOP, KEY_HELP = 0x10, 0x20, 0x40, 0x80
KEY_DUMP = 0xD00D
KS_DUMP = 0x8000                # keyboard script of the real scanner: dump
COL_STD, COL_INV, COL_TTLE = 0x0B, 0x8B, 0x0E
ERR_DIRNOTFOUND, ERR_FILENOTFOUND = 0xEE19, 0xEE20
FB_STACK_INIT = 0xD000
R_OK, R_NOTFOUND, R_REJECT, R_SD, R_EMPTY = 0, 1, 2, 3, 4
A_AGAIN, A_OTHER, A_NOTNOW, A_FORGET = 0, 1, 2, 3
# outcomes of the stub of SC$PRESS_IN
P_LOAD, P_BROWSE, P_NONE, P_PARSEFAIL, P_DIRTY, P_NOSEL, P_LOAD_SDCHG = 1, 2, 3, 4, 5, 6, 7
P_NOTED_EMPTY, P_NONE_IO, P_BROWSE_EMPTY = 8, 9, 10


class Stuck(Exception):
    """A window waits for a key that the script does not have."""


class Model:
    def __init__(self, c, texts, root, sd_ok=True):
        self.c, self.t, self.root, self.sd_ok = c, texts, root, sd_ok
        self.out = []
        self.bits = {}
        self.sd_used = False

    # --- the menu state and the slots (remember_c64.asm) ---
    def bit(self, i):
        return self.bits.get(i, 0)

    def slot(self, s):
        """mode, number, switch index, device there, step"""
        c = self.c
        if s == 2:
            return 1, 1, c["C64_OSM_RMB_CRT"], self.bit(c["C64_OSM_SIM_CRT"]), 2
        d = "DRV8" if s == 0 else "DRV9"
        there = self.bit(c["C64_OSM_%s_IMG_MNT" % d]) | self.bit(c["C64_OSM_%s_IMG_ALW" % d])
        step = 3 if self.bit(c["C64_OSM_%s_UNMOUNT" % d]) else 1
        return 0, s, c["C64_OSM_RMB_%s" % d], there, step

    def find(self, number, mode):
        for s in range(3):
            m, n, _, _, _ = self.slot(s)
            if (m, n) == (mode, number):
                return s
        return None

    def switch(self, s):
        return self.bit(self.slot(s)[2]) == 1

    def filled(self, s):
        mode, n, _, _, _ = self.slot(s)
        if mode == 0:
            return self.mnt[n] == 1
        return self.ldf == 1 and self.parse == 2

    def group(self, s):
        c = self.c
        return [c["C64_OPTM_G_MOUNT_8"], c["C64_OPTM_G_MOUNT_9"], c["C64_OPTM_G_MOUNT_CRT"]][s]

    # --- a start of the core ---
    def init(self):
        if not hasattr(self, "raw"):             # the memory of the records
            self.raw = [[0] * 256 for _ in range(3)]
        for r in self.raw:                       # RMB$INIT: word 0 only
            r[0] = 0
        self.rec = [[], [], []]
        self.dirty = [0, 0, 0]
        self.fld, self.fst, self.deep = [], 2, 0
        self.noted = self.auto = self.presel = 0
        self.told = self.cfgstart = 0
        self.pend = 0
        self.hm_presel = 0
        self.hm_keyread = 0
        self.sdgen = 0
        self.nxt = [0] * 8
        self.mnt = [0, 0]
        self.ldf = 0
        self.parse = 0
        self.sess = self.fbre = self.csrw = self.vwr = self.show = self.pressn = 0
        self.cfg = 1
        self.sdchg = 0
        self.io = 0
        self.osm = 0
        self.cderr = self.foerr = 0
        self.ks, self.ks_left = None, 0
        if self.real:                            # KEYB$INIT
            self.pressed, self.new = 0xFFFF, 0
            self.typ = {0x02: [0, 0], 0x01: [0, 0]}
        self.mounted = False
        self.ad = 0
        self.direct = 0
        self.scr = [[0] * DX for _ in range(DY)]
        self.atr = [[0] * DX for _ in range(DY)]
        self.cur = (0, 0)

    # --- the path of the folder ---
    def root_path(self):
        self.fld, self.fst, self.deep = [], 0, 0

    def down(self, name):
        if self.fst == 2:
            return
        if self.fst == 1:
            self.deep += 1
        elif len(self.fld) + 1 + len(name) <= 255:
            self.fld = self.fld + [0x2F] + name
        else:
            self.fst, self.deep = 1, 1

    def up(self):
        if self.fst == 1:
            self.deep -= 1
            if self.deep == 0:
                self.fst = 0
        elif self.fst == 0 and 0x2F in self.fld:
            self.fld = self.fld[:len(self.fld) - 1 - self.fld[::-1].index(0x2F)]

    def cd(self, path):
        if path[:1] == [0x2F]:
            self.root_path()
        seg = []
        for b in path + [0x2F]:
            if b != 0x2F:
                seg.append(b)
                continue
            if seg == [0x2E, 0x2E]:
                self.up()
            elif seg and seg != [0x2E]:
                self.down(seg)
            seg = []

    # --- the screen ---
    def osm_off(self):
        self.csrw = 1
        self.osm = 0

    def osm_on(self):
        self.csrw = 1
        self.osm = 1

    def frame(self):
        self.vwr = 1
        self.scr = [[0] * DX for _ in range(DY)]
        self.atr = [[COL_STD] * DX for _ in range(DY)]
        self.cur = (1, 1)

    def clrinner(self):
        self.vwr = 1
        for y in range(1, DY - 1):
            for x in range(1, DX - 1):
                self.scr[y][x] = 0
                self.atr[y][x] = COL_STD
        self.cur = (1, 1)

    def fill_attr(self, y, col):
        self.vwr = 1
        for x in range(1, DX - 1):
            self.atr[y][x] = col

    def prints(self, text, at=None):
        x, y = at if at else self.cur
        for ch in text:
            if ch == "\n":
                x, y = 1, y + 1
                continue
            self.vwr = 1
            self.scr[y][x] = ord(ch)
            x += 1
        if not at:
            self.cur = (x, y)

    def dump_screen(self):
        self.out.append("@SCR")
        for y in range(1, 32):
            self.out.append("@L " + "".join("%04X" % self.scr[y][x] for x in range(1, 44)) +
                            " %04X" % self.atr[y][1])
        # every window waits for its keys with the full-screen window visible
        self.out.append("@OSM 0004 0000 %04X" % (DX << 8 | DY))

    # --- the keys: the script of the stubs, or the real key scanner ---
    def hio(self):
        self.io += 1
        if self.real and self.ks is not None:
            if self.ks_left == 0:
                if not self.ks:
                    raise Stuck()
                self.kb, self.ks_left = self.ks.pop(0)
                if self.kb & KS_DUMP:
                    self.kb &= ~KS_DUMP
                    self.dump_screen()
            self.ks_left -= 1
            self.cyc += 1

    def scan(self):
        """KEYB$SCAN with the repeat profile KEYB_REP_STD (0.3 s, then 38)"""
        cur = self.kb
        self.new |= cur & ~self.pressed & 0xFFFF
        self.pressed = cur
        for k in (0x02, 0x01):
            t = self.typ[k]
            if not cur & k:
                t[1] = 0
            elif t[1] == 0:
                t[0], t[1] = self.cyc, 1
            else:
                interval = [0, 229, 38][min(t[1], 2)]
                if self.cyc - t[0] >= interval:
                    self.new |= k
                    t[0] = self.cyc
                    if 2 > t[1]:
                        t[1] += 1

    def getkey(self):
        for i in range(16):
            if self.new & (1 << i):
                self.new &= ~(1 << i)
                return 1 << i
        return 0

    def keys_init(self):
        if self.real:
            self.new = 0
        self.hm_keyread = 1

    def keys_done(self):
        if self.real:
            self.scan()
            self.new = 0

    def key(self):
        """one turn of a wait loop: HANDLE_IO, KEYB$SCAN, KEYB$GETKEY"""
        if self.real:
            self.hio()
            self.scan()
            return self.getkey()
        if not self.keys:
            raise Stuck()
        self.io += 1
        k = self.keys.pop(0)
        if k == KEY_DUMP:
            self.dump_screen()
            return 0
        return k

    def tell(self, why):
        """_RMB_TELL: the text, then Space"""
        self.keys_init()
        self.keys_done()
        self.clrinner()
        self.prints(self.t["RMB_T_LONG"] if why == 1 else self.t["RMB_T_NOSAVE"])
        while self.key() != KEY_SPACE:
            pass
        self.keys_done()

    def why(self, s):
        if not self.switch(s):
            return 0
        if not self.rec[s]:
            return 1
        if self.cfgstart and not self.cfg and not self.told:
            self.told = 1
            return 2
        return 0

    def drop(self, s):
        if self.rec[s]:
            self.rec[s] = []
            self.raw[s][0] = 0
            self.dirty[s] = 1

    def set_rec(self, s, path):
        self.rec[s] = list(path)
        self.raw[s][:len(path) + 1] = list(path) + [0]

    # --- the hooks ---
    def note_frame(self, number, mode, name):
        """TB_NOTE: like HANDLE_MOUNTING"""
        self.frame()
        self.note(number, mode, name, False)
        self.osm_off()
        self.tell_due()

    def tell_due(self):
        """RMB$TELL_DUE: the window of RMB$NOTE in a full-screen window"""
        w, self.pend = self.pend, 0
        if w:
            self.tell_fs(w)

    def tell_fs(self, w):
        self.osm_off()
        self.frame()
        self.osm_on()
        self.tell(w)
        self.osm_off()

    def note(self, number, mode, name, auto):
        self.pend = 0
        s = self.find(number, mode)
        if s is None:
            return
        self.noted = (s + 1) | (0x8000 if auto else 0)
        if not auto:
            if self.fst == 0 and len(self.fld) + 1 + len(name) <= 255:
                new = self.fld + [0x2F] + name
                if new != self.rec[s]:
                    self.set_rec(s, new)
                    self.dirty[s] = 1
            else:
                self.drop(s)
        self.pend = self.why(s)

    def forget(self, number, mode):
        s = self.find(number, mode)
        if s is not None:
            self.drop(s)

    def post(self, group, idx, val):
        self.bits[idx] = val
        c = self.c
        groups = [c["C64_OPTM_G_RMB_DRV8"], c["C64_OPTM_G_RMB_DRV9"], c["C64_OPTM_G_RMB_CRT"]]
        if group not in groups:
            return
        s = groups.index(group)
        if not self.filled(s):                   # on or off: forget
            self.drop(s)
            return
        if val == 0:
            return
        w = self.why(s)
        if not w:
            return
        self.tell_fs(w)
        if not self.direct:                      # OPTM_SHOW, SCR$OSM_O_ON
            self.show += 1
            self.osm_on()

    # --- the restore ---
    def wanted(self, s):
        return self.switch(s) and bool(self.rec[s]) and self.slot(s)[3] == 1

    def restore(self):
        if not self.cfg:
            return
        self.cfgstart = 1
        if not any(self.wanted(s) for s in range(3)):
            return
        if not (self.kbd & KEY_RUNSTOP):
            self.out.append("Remembered files: Run/Stop held, no restore")
            return
        self.out.append("@SESSION")
        self.sess += 1
        self.direct = 1
        for step in (1, 2, 3):
            for s in range(3):
                if self.wanted(s) and self.slot(s)[4] == step:
                    self.try_slot(s)
        self.direct = 0
        self.out.append("@SESSEND")

    def try_slot(self, s):
        while True:
            reason, code = self.auto_try(s)
            if reason == R_OK:
                return
            while True:
                if not self.rec[s]:              # nothing left to restore
                    return
                a = self.ask(s, reason, code)
                if a == A_AGAIN:
                    break
                if a == A_NOTNOW:
                    return
                if a == A_FORGET:
                    self.drop(s)
                    return
                self.noted = 0
                self.press(s, None)
                if self.done(s):
                    return
                if (self.noted & 0xFF) == s + 1:  # a file was chosen: the
                    reason, code = R_EMPTY, 0     # window names it

    def done(self, s):
        return (self.noted & 0xFF) == s + 1 and self.filled(s)

    def auto_try(self, s):
        mode, number, _, _, _ = self.slot(s)
        if not self.mounted or self.sdchg:
            self.fbre += 1
            self.sdchg = 0
            self.sd_used = True
            self.sdgen += 1
            self.root_path()
            if not self.sd_ok:
                return R_SD, self.sd_err
            self.mounted = True
            self.ad = self.root["cluster"]
        self.fbre += 1
        rec = self.rec[s]
        k = len(rec) - 1 - rec[::-1].index(0x2F)
        folder, name = rec[:k], rec[k + 1:]
        self.sd_used = True
        if self.cderr:                           # an error of f32_cd
            code, self.cderr = self.cderr, 0
            return R_SD, code
        node = tree_lookup(self.root, "".join(map(chr, folder)))
        if node is None or not node["dir"]:
            return R_NOTFOUND, ERR_DIRNOTFOUND
        self.ad = node["cluster"]
        self.fld, self.fst, self.deep = list(folder), 0, 0
        if self.foerr:                           # an error of f32_fopen
            code, self.foerr = self.foerr, 0
            return R_SD, code
        f = [c for c in node["children"] if not c["dir"] and up8(c["name"]) == up8("".join(map(chr, name)))]
        if not f:
            return R_NOTFOUND, ERR_FILENOTFOUND
        size = f[0]["size"]
        if mode == 0 and size not in (D64, D64_40, D81):
            return R_REJECT, 0
        if mode == 1 and size > CRT_MAX:
            return R_REJECT, 0
        self.noted = 0
        self.press(s, name)
        self.hm_presel = 0
        if not self.done(s):
            return R_EMPTY, 0
        if self.noted & 0x8000 and mode == 0:
            self.nxt[4 * number + 3] = (FB_STACK_INIT + 2 - rec.count(0x2F)) & 0xFFFF
        return R_OK, 0

    def press(self, s, presel):
        """the stub of SC$PRESS_IN and what it calls"""
        mode, number, _, _, _ = self.slot(s)
        self.auto = 1 if presel is not None else 0
        self.hm_presel = 1 if presel is not None else 0
        self.pressn += 1
        outcome = self.script.pop(0)
        self.out.append("@P %04X %04X %04X %s" % (
            self.group(s), self.auto, outcome[0],
            "".join("%04X" % b for b in presel) if presel else "-"))
        kind = outcome[0]
        if kind == P_NONE_IO:                    # the user presses a key
            self.hio()                           # while the file loads
            kind = P_NONE
        if kind not in (P_DIRTY, P_NOSEL):
            self.frame()
            self.hm_presel = 0
        if kind in (P_LOAD, P_BROWSE, P_LOAD_SDCHG, P_NOTED_EMPTY, P_BROWSE_EMPTY):
            if kind in (P_BROWSE, P_BROWSE_EMPTY):
                self.cd(outcome[1])
                name, auto = outcome[2], False
            else:
                name, auto = presel, True
            self.note(number, mode, name, auto)
            if mode == 0:
                if kind not in (P_NOTED_EMPTY, P_BROWSE_EMPTY):
                    self.mnt[number] = 1
                self.nxt[4 * number:4 * number + 4] = [self.sdgen, self.ad & 0xFFFF, self.ad >> 16, 0]
            elif kind == P_BROWSE_EMPTY:
                self.ldf, self.parse = 1, 3
            else:
                self.ldf, self.parse = 1, 2
            if kind == P_LOAD_SDCHG:
                self.sdchg = 1
        elif kind == P_PARSEFAIL:
            self.ldf, self.parse = 1, 3
        self.auto = 0
        if kind != P_NOSEL:                      # the exit of HANDLE_MOUNTING
            self.osm_off()
            self.tell_due()

    def ask(self, s, reason, code):
        """_RMB_ASK: the window, the keys, the answer"""
        mode, number, _, _, _ = self.slot(s)
        t = self.t
        self.keys_init()
        self.osm_off()
        self.frame()
        self.fill_attr(2, COL_TTLE)
        if s == 2:
            self.prints(t["RMB_C64_T_CRT"])
        else:
            self.prints(t["RMB_C64_T_DRV"] + "%d" % (8 + number))
        self.prints(t["RMB_T_INTRO1"])
        self.prints(t["RMB_C64_W_CRT"] if s == 2 else t["RMB_C64_W_DISK"])
        self.prints(t["RMB_T_INTRO2"])
        if reason == R_NOTFOUND:
            self.prints(t["RMB_T_NOTFOUND"])
        elif reason == R_REJECT:
            self.prints(t["RMB_C64_R_CRT"] if s == 2 else t["RMB_C64_R_DISK"])
        elif reason == R_SD:
            self.prints(t["RMB_T_SD1"] + "%04X" % code + t["RMB_T_SD2"])
        else:
            self.prints(t["RMB_T_EMPTY"])
        rec = self.rec[s]
        for i in range(0, min(len(rec), 7 * 41), 41):
            for j, b in enumerate(rec[i:i + 41]):
                self.scr[10 + i // 41][2 + j] = b
        self.prints(t["RMB_T_LIST"], at=(1, 19))
        sel = 0
        self.fill_attr(19, COL_INV)
        self.osm_on()
        while True:                              # _RMBK_HELD: until no cursor
            self.hio()                           # key is held (the repeat of
            if not self.kb & (KEY_UP | KEY_DOWN):  # KEYB$SCAN), then drop what
                break                            # the keyboard saw meanwhile
        self.keys_done()
        while True:
            k = self.key()
            if k == KEY_RETURN:
                break
            if k == KEY_RUNSTOP:
                sel = A_NOTNOW
                break
            new = sel - 1 if k == KEY_UP and sel > 0 else sel + 1 if k == KEY_DOWN and sel < 3 else sel
            if k in (KEY_UP, KEY_DOWN) and new != sel:
                self.fill_attr(19 + sel, COL_STD)
                self.fill_attr(19 + new, COL_INV)
                sel = new
        self.keys_done()
        self.osm_off()
        return sel

    def dump(self):
        vals = self.dirty + [self.noted, self.auto, 1 if self.presel else 0, self.hm_presel,
                             self.hm_keyread, self.fst, self.deep, self.sdgen,
                             self.nxt[0], self.nxt[1], self.nxt[3], self.nxt[4], self.nxt[5], self.nxt[7],
                             self.mnt[0], self.mnt[1], self.ldf, self.parse, self.sess, self.fbre,
                             self.csrw, self.vwr, self.told, self.cfgstart, self.sdchg, self.show,
                             self.pressn, self.pend, self.io, self.osm]
        self.out.append("@S " + " ".join("%04X" % (v & 0xFFFF) for v in vals))
        self.out.append("@F " + ("".join("%04X" % b for b in self.fld) if self.fld else "-"))
        for r in self.rec:
            self.out.append("@R " + ("".join("%04X" % b for b in r) if r else "-"))

    def save(self):
        """ROSM_SAVE: RMB$DIRTY, RMB$WRITE, RMB$SAVED"""
        d = any(self.dirty[s] and self.switch(s) for s in range(3))
        self.out.append("@SAVE %04X %04X" % (1 if d else 0, 768))
        for s in range(3):
            r = self.rec[s] if self.switch(s) else []
            self.out.append("@W 0000 " + ("".join("%04X" % b for b in r) if r else "-"))
        self.dirty = [0, 0, 0]

    def rawrec(self, s):
        self.out.append("@RAW " + " ".join("%04X" % w for w in self.raw[s][:24]))


# ---------------------------------------------------------------------------
# Scenarios: every call adds a step to the table of the testbed and runs it
# in the model
# ---------------------------------------------------------------------------
class Scenario:
    def __init__(self, name, c, texts, root, sd_ok=True, real_keys=False):
        self.name, self.c = name, c
        self.real_keys = real_keys
        self.ops, self.data = [], []
        self.m = Model(c, texts, root, sd_ok)
        self.m.real = real_keys
        self.m.kbd = 0xFFFF
        self.m.kb = 0
        self.m.cyc = 0
        self.m.keys, self.m.script = [], []
        self.m.sd_err = 0xEE10
        self.stuck = False
        self.nlabel = 0
        self.sd_ok = sd_ok

    def _label(self, words):
        self.nlabel += 1
        lab = "TB_D%d" % self.nlabel
        self.data.append(lab)
        for i in range(0, len(words), 8):
            self.data.append("                .DW     " + ", ".join("0x%04X" % (w & 0xFFFF) for w in words[i:i + 8]))
        return lab

    def _op(self, *words):
        self.ops.append("                .DW     " + ", ".join(str(w) for w in words))

    def _run(self, f, *args):
        if self.stuck:
            return
        try:
            f(*args)
        except Stuck:
            self.stuck = True
            self.m.out.append("@STUCK")

    def init(self):
        self._op(1)
        self.m.init()

    def set(self, idx, val):
        self._op(3, idx, val)
        self.m.bits[idx] = val

    def mode(self, drive, item):
        """drive 0 or 1 into the mode item 0..3 (If mounted, Always, 1581, Off)"""
        d = "DRV8" if drive == 0 else "DRV9"
        names = ["IMG_MNT", "IMG_ALW", "1581", "OFF"]
        for i, nm in enumerate(names):
            self.set(self.c["C64_OSM_%s_%s" % (d, nm)], 1 if i == item else 0)

    def unmount_on_reset(self, drive, val):
        self.set(self.c["C64_OSM_%s_UNMOUNT" % ("DRV8" if drive == 0 else "DRV9")], val)

    def simcrt(self, val):
        self.set(self.c["C64_OSM_SIM_CRT"], val)
        self.set(self.c["C64_OSM_EXP_PORT_HW"], 1 - val)

    def switch_bit(self, s, val):
        self.set([self.c["C64_OSM_RMB_DRV8"], self.c["C64_OSM_RMB_DRV9"], self.c["C64_OSM_RMB_CRT"]][s], val)

    def rec(self, s, path):
        lab = self._label(path_bytes(path) + [0])
        self._op(2, s, lab)
        self.m.set_rec(s, path_bytes(path))

    def save(self):
        self._op(25)
        if not self.stuck:
            self.m.save()

    def rawrec(self, s):
        self._op(26, s)
        if not self.stuck:
            self.m.rawrec(s)

    def mounted(self, drive, val):
        self._op(4, drive, val)
        self.m.mnt[drive] = val

    def crt(self, ldf, parse):
        self._op(5, ldf, parse)
        self.m.ldf, self.m.parse = ldf, parse

    def cd(self, path):
        lab = self._label(path_bytes(path) + [0])
        self._op(6, lab)
        self.m.cd(path_bytes(path))

    def root(self):
        self._op(7)
        self.m.root_path()

    def note(self, number, mode, name):
        lab = self._label(path_bytes(name) + [0])
        self._op(8, number, mode, lab)
        self._run(self.m.note_frame, number, mode, path_bytes(name))

    def forget(self, number, mode):
        self._op(9, number, mode)
        self.m.forget(number, mode)

    def post(self, s, val):
        c = self.c
        g = [c["C64_OPTM_G_RMB_DRV8"], c["C64_OPTM_G_RMB_DRV9"], c["C64_OPTM_G_RMB_CRT"]][s]
        i = [c["C64_OSM_RMB_DRV8"], c["C64_OSM_RMB_DRV9"], c["C64_OSM_RMB_CRT"]][s]
        self._op(10, g, i, val)
        self._run(self.m.post, g, i, val)

    def post_other(self, group, idx, val):
        self._op(10, group, idx, val)
        self._run(self.m.post, group, idx, val)

    def restore(self):
        self._op(11)
        self._run(self.m.restore)

    def keys(self, keys):
        lab = self._label(list(keys) + [0xFFFF])
        self._op(12, lab)
        self.m.keys = list(keys)

    def press(self, outcomes):
        words, script = [], []
        for o in outcomes:
            if o[0] in (P_BROWSE, P_BROWSE_EMPTY):
                fl = self._label(path_bytes(o[1]) + [0])
                nl = self._label(path_bytes(o[2]) + [0])
                words.append(o[0])
                words.append(("LAB", fl))
                words.append(("LAB", nl))
                script.append((o[0], path_bytes(o[1]), path_bytes(o[2])))
            else:
                words.append(o[0])
                script.append((o[0],))
        self.nlabel += 1
        lab = "TB_D%d" % self.nlabel
        self.data.append(lab)
        self.data.append("                .DW     " + ", ".join(
            w[1] if isinstance(w, tuple) else "%d" % w for w in words + [0]))
        self._op(13, lab)
        self.m.script = script

    def kbd(self, val):
        self._op(14, val)
        self.m.kbd = val
        self.m.kb = ~val & 0xFFFF

    def kscript(self, pairs):
        """the real key scanner: (keys held, for so many calls of HANDLE_IO)"""
        words = []
        for k, n in pairs:
            words += [k, n]
        lab = self._label(words + [0xFFFF])
        self._op(22, lab)
        self.m.ks, self.m.ks_left = [tuple(p) for p in pairs], 0

    def kscan(self):
        self._op(23)
        self.m.scan()

    def keychk(self):
        """what the next reader of a key gets after a window"""
        self._op(24)
        if not self.stuck:
            self.m.scan()
            self.m.out.append("@KEY %04X" % self.m.getkey())

    def cfg(self, val):
        self._op(15, val)
        self.m.cfg = val

    def dump(self):
        self._op(16)
        if not self.stuck:
            self.m.dump()

    def poke(self, label, val, attr):
        self._op(19, label, val)
        setattr(self.m, attr, val)

    def tell_due(self):
        """an exit of HANDLE_MOUNTING without a mount"""
        self._op(21)
        self._run(self.m.tell_due)

    def screen(self):
        self._op(20)
        if not self.stuck:
            self.m.dump_screen()

    def wpre(self, expect):
        """WARN_PRE for CRT: with Return; expect is the Carry (window)"""
        self._op(17)
        if not self.stuck:
            self.m.out.append("@WPRE %d" % expect)

    def program(self):
        return "\n".join(self.ops + ["                .DW     0"]), "\n".join(self.data)

    def expected(self):
        return self.m.out + ["@DONE"]


def run(env, code, sc, img, name):
    """Assemble and run a scenario. Returns the trace or (None, error)."""
    ops, data = sc.program()
    folder, err = assemble(env, code, ops, data, name, sc.real_keys)
    if err:
        return None, err
    log = os.path.join(folder, "sd.log")
    e = dict(env.env)
    e["QNICE_SD_LOG"] = log
    try:
        r = subprocess.run([W.EMU, "-a", img, "-b", "0x8000", W.MON, os.path.join(folder, "tb.out")],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
                           errors="replace", env=e, cwd=folder)
    except subprocess.TimeoutExpired:
        return None, "emulator timeout"
    lines = [l.strip() for l in r.stdout.replace("\r", "").split("\n")]
    trace = [l for l in lines if l.startswith("@") or l.startswith("Remembered files")]
    used = os.path.exists(log) and os.path.getsize(log) > 0
    return trace + ["@SDLOG %d" % (1 if used else 0)], None


def expected(sc):
    return sc.expected() + ["@SDLOG %d" % (1 if sc.m.sd_used else 0)]


def first_diff(got, exp):
    for i in range(max(len(got), len(exp))):
        g = got[i] if i < len(got) else "<end>"
        e = exp[i] if i < len(exp) else "<end>"
        if g != e:
            return i, e, g
    return None


def base(sc, unmount=(1, 1), modes=(0, 3), sim=1):
    """A start of the core: drive 8 "If mounted", drive 9 "Off", Simulate
    cartridge, Unmount on reset on, all switches off"""
    sc.init()
    sc.mode(0, modes[0])
    sc.mode(1, modes[1])
    sc.simcrt(sim)
    sc.unmount_on_reset(0, unmount[0])
    sc.unmount_on_reset(1, unmount[1])
    for s in range(3):
        sc.switch_bit(s, 0)


def scenarios(c, texts, root):
    S = lambda name, sd_ok=True: Scenario(name, c, texts, root, sd_ok)   # noqa: E731
    out = []
    K = c   # noqa: N806

    # --- the rule (SPEC 1.2 and 3.3) ---
    sc = S("rule: mount, the same file, replace, Space, PRG line")
    base(sc)
    sc.switch_bit(0, 1)
    sc.cd("/c64/games")
    sc.note(0, 0, "Foo.d64")                    # remembered, dirty
    sc.dump()
    sc.poke("RMB_DIRTY", 0, "dirty0")
    sc.m.dirty[0] = 0
    sc.note(0, 0, "Foo.d64")                    # the same path: not dirty
    sc.dump()
    sc.cd("..")
    sc.note(0, 0, "Bar.d81")                    # replaced: dirty
    sc.dump()
    sc.forget(0, 0)                             # Space: empty, dirty
    sc.dump()
    sc.poke("RMB_DIRTY", 0, "dirty0")
    sc.m.dirty[0] = 0
    sc.forget(0, 0)                             # already empty: not dirty
    sc.poke("RMB_PEND", 1, "pend")              # a stale window from before
    sc.note(0, 1, "x.prg")                      # the PRG line is no slot, and
    sc.dump()                                   # no stale window
    sc.forget(0, 1)
    sc.cd("carts")
    sc.note(1, 1, "Good.crt")                   # the .crt: slot 2
    sc.cd("/")
    sc.note(1, 0, "Root.d64")                   # drive 9 in the root folder
    sc.dump()
    sc.forget(1, 1)                             # Space on the .crt: only its
    sc.dump()                                   # record
    out.append(sc)

    # the old record starts with the folder of the new path, but the next
    # character is no "/": a different file (/c64_x.d64 in the root folder)
    sc = S("rule: the same folder as a prefix, then no separator")
    base(sc)
    sc.switch_bit(0, 1)
    sc.rec(0, "/c64_x.d64")
    sc.poke("RMB_DIRTY", 0, "dirty0")
    sc.m.dirty[0] = 0
    sc.cd("/c64")
    sc.note(0, 0, "x.d64")                      # /c64/x.d64: new, dirty
    sc.dump()
    sc.save()
    out.append(sc)

    sc = S("rule: switch off, a mount is remembered, no save without the switch")
    base(sc)
    sc.cd("/c64/games/deep/deeper")
    sc.note(0, 0, "Disk 1.d64")                 # switch off: the record stays
    sc.dump()                                   # in RAM, no window
    sc.cd("/c64/" + LONG_DIR + "/" + LONG_SUB)
    sc.note(0, 0, "disk.d64")
    sc.dump()
    out.append(sc)

    # a path that becomes too long and comes back
    sc = S("rule: too long, unknown folder, windows of a mount")
    base(sc)
    sc.switch_bit(0, 1)
    sc.cd("/c64/" + LONG_DIR + "/" + LONG_SUB)
    for i in range(3):
        sc.cd(LONG_SUB + " %d" % i)             # 4 x 46 > 255: too long
    sc.dump()
    sc.keys([0, KEY_RETURN, KEY_DUMP, KEY_SPACE])
    sc.note(0, 0, "x.d64")                      # window: too long
    sc.dump()
    sc.tell_due()                               # another exit: no second window
    sc.dump()
    sc.cd("..")
    sc.cd("..")
    sc.cd("..")                                 # exact again
    sc.cd("..")
    sc.note(0, 0, "Foo.d64")
    sc.dump()
    sc.cd("..")
    sc.cd("../..")
    sc.dump()                                   # up to the root and beyond
    sc.poke("RMB_FLD_ST", 2, "fst")             # unknown folder
    sc.keys([KEY_SPACE])
    sc.note(0, 0, "Foo.d64")
    sc.cd("sub")                                # unknown stays unknown
    sc.dump()
    sc.switch_bit(0, 0)
    sc.note(0, 0, "Foo.d64")                    # switch off: no window
    sc.dump()
    out.append(sc)

    sc = S("rule: the limit of 255 characters")
    base(sc)
    sc.switch_bit(0, 1)
    deep = "/c64/" + LONG_DIR + "/" + LONG_SUB
    sc.cd(deep)
    sc.cd("f" * (255 - len(deep) - 1))          # a folder of 255 characters
    sc.dump()
    sc.keys([KEY_SPACE])
    sc.note(0, 0, "a")                          # 257: refused, window
    sc.cd("..")
    sc.cd("g" * (256 - len(deep) - 1))          # 256: too long
    sc.dump()
    sc.cd("..")
    sc.note(0, 0, "n" * (255 - len(deep) - 1))  # a record of 255 characters
    sc.dump()
    sc.keys([KEY_SPACE])
    sc.note(0, 0, "m" * (256 - len(deep) - 1))  # 256: refused
    sc.dump()
    out.append(sc)

    sc = S("rule: the switches")
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.rec(1, "/c64/Bar.d81")
    sc.rec(2, "/c64/carts/Good.crt")
    sc.switch_bit(0, 1)
    sc.switch_bit(1, 1)
    sc.switch_bit(2, 1)
    sc.mounted(1, 1)
    sc.crt(1, 3)                                # a .crt whose parser failed
    sc.post(0, 0)                               # off, drive empty: dropped
    sc.post(1, 0)                               # off, filled: kept
    sc.post(2, 0)                               # off, parser failed: dropped
    sc.dump()
    sc.post(0, 1)                               # on, empty, no record: nothing
    sc.post(1, 1)                               # on, filled, record: nothing
    sc.dump()
    sc.forget(1, 0)                             # the record of drive 9 empty
    sc.keys([KEY_DUMP, KEY_RETURN, KEY_SPACE])
    sc.post(1, 1)                               # on, filled, no record: window
    sc.dump()
    sc.poke("OPTM_DIRECT", 1, "direct")
    sc.keys([KEY_SPACE])
    sc.post(1, 1)                               # in a session: no OPTM_SHOW
    sc.poke("OPTM_DIRECT", 0, "direct")
    sc.post_other(K["C64_OPTM_G_MOUNT_8"], K["C64_OSM_RMB_CRT"], 1)   # another group
    sc.dump()
    out.append(sc)

    sc = S("rule: noted with the switch off, the drive emptied, then switched on")
    base(sc)
    sc.cd("/c64/games")
    sc.note(0, 0, "Foo.d64")                    # switch off: the record stays
    sc.mounted(0, 1)
    sc.save()                                   # switch off: a zero record
    sc.mounted(0, 0)                            # the hardware unmounts it
    sc.post(0, 1)                               # on, empty: forgotten
    sc.dump()
    sc.rawrec(0)
    sc.save()                                   # dirty: a zero record
    sc.note(0, 0, "Foo.d64")
    sc.mounted(0, 1)
    sc.post(0, 0)                               # off and on again while the
    sc.post(0, 1)                               # drive is filled: kept
    sc.dump()
    sc.save()
    out.append(sc)

    sc = S("rule: RMB_C64_POST and the other groups of the menu")
    base(sc)
    sc.rec(1, "/c64/Bar.d81")
    sc.rec(2, "/c64/carts/Good.crt")
    for s in range(3):
        sc.switch_bit(s, 1)
    sc.mounted(0, 1)                            # filled, no record: "on" would
    for g, i in (("C64_OPTM_G_KERNAL_MODES", "C64_OSM_KERNAL_STD"),  # show a window,
                 ("C64_OPTM_G_HDMI_FILTER", "C64_OSM_HDMI_FLT_SCANLINES"),  # "off"
                 ("C64_OPTM_G_MOUNT_CRT", "C64_OSM_SIM_CRT")):              # drop a record
        sc.post_other(K[g], K[i], 1)
        sc.post_other(K[g], K[i], 0)
        sc.post_other(K[g], K[i], 1)
    sc.dump()
    out.append(sc)

    sc = S("rule: the .crt unloaded while its parser still reports OK")
    base(sc)
    sc.rec(2, "/c64/carts/Good.crt")
    sc.switch_bit(2, 1)
    sc.crt(0, 2)                                # load flag 0: empty
    sc.post(2, 0)
    sc.dump()
    out.append(sc)

    sc = S("rule: the SD card changed: told once")
    base(sc)
    sc.restore()                                # sets RMB_CFG_START, nothing else
    sc.switch_bit(2, 1)
    sc.cfg(0)                                   # ROSM_INTEGRITY stopped saving
    sc.cd("/c64/carts")
    sc.keys([KEY_DUMP, KEY_SPACE])
    sc.note(1, 1, "Good.crt")                   # window: not saved
    sc.dump()
    sc.note(1, 1, "Edge.crt")                   # only once
    sc.crt(1, 2)
    sc.post(2, 1)
    sc.dump()
    out.append(sc)

    sc = S("rule: no config file at the start: never told")
    base(sc)
    sc.cfg(0)
    sc.restore()
    sc.switch_bit(2, 1)
    sc.cd("/c64/carts")
    sc.note(1, 1, "Good.crt")
    sc.dump()
    out.append(sc)

    # --- the restore: nothing to do (SPEC 1.3) ---
    sc = S("restore: nothing to restore touches nothing")
    base(sc, modes=(0, 1))                      # both drives there
    sc.rec(0, "/c64/games/Foo.d64")             # switch off
    sc.rec(2, "/c64/carts/Good.crt")
    sc.switch_bit(1, 1)                         # switch on, no record
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: devices not there")
    base(sc, modes=(2, 3), sim=0)               # 1581, Off, hardware slot
    sc.rec(0, "/c64/games/Foo.d64")
    sc.rec(1, "/c64/Bar.d81")
    sc.rec(2, "/c64/carts/Good.crt")
    for s in range(3):
        sc.switch_bit(s, 1)
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: no config file")
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.switch_bit(0, 1)
    sc.cfg(0)
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: Run/Stop held")
    base(sc, modes=(0, 1))
    sc.rec(0, "/c64/games/Foo.d64")
    sc.rec(1, "/c64/nothere/x.d64")
    sc.rec(2, "/c64/carts/Good.crt")
    for s in range(3):
        sc.switch_bit(s, 1)
    sc.kbd(0xFFFF & ~KEY_RUNSTOP)
    sc.restore()
    sc.dump()
    sc.kbd(0xFFFF)
    out.append(sc)

    # --- the order of the steps (SPEC 1.3): all four combinations ---
    for u8 in (0, 1):
        for u9 in (0, 1):
            sc = S("restore: order, Unmount on reset %d/%d" % (u8, u9))
            base(sc, unmount=(u8, u9), modes=(1, 0))
            sc.rec(0, "/c64/games/deep/deeper/Disk 1.d64")
            sc.rec(1, "/Root.d64")
            sc.rec(2, "/c64/carts/Edge.crt")
            for s in range(3):
                sc.switch_bit(s, 1)
            sc.press([(P_LOAD,), (P_LOAD,), (P_LOAD,)])
            sc.restore()
            sc.dump()
            out.append(sc)

    # --- the reasons of the window (SPEC 1.4) ---
    for title, rec, slot, press, keys in [
        ("folder not found", "/c64/nofolder/Foo.d64", 0, [], [KEY_DUMP, KEY_DOWN, KEY_DOWN, KEY_RETURN]),
        ("file not found", "/c64/games/Nofile.d64", 0, [], [KEY_RUNSTOP]),
        ("disk image refused", "/c64/bad.d64", 0, [], [KEY_DUMP, KEY_RUNSTOP]),
        ("cartridge too large", "/c64/carts/Huge.crt", 2, [], [KEY_DUMP, KEY_RUNSTOP]),
        ("cartridge parser failed", "/c64/carts/Good.crt", 2, [(P_PARSEFAIL,)], [KEY_DUMP, KEY_RUNSTOP]),
        ("nothing loaded", "/c64/games/Foo.d64", 0, [(P_NONE,)], [KEY_DUMP, KEY_RUNSTOP]),
        ("write cache dirty", "/c64/games/Foo.d64", 0, [(P_DIRTY,)], [KEY_RUNSTOP]),
        ("line not selected", "/c64/Bar.d81", 0, [(P_NOSEL,)], [KEY_RUNSTOP]),
        ("folder is a file", "/c64/bad.d64/x.d64", 0, [], [KEY_RUNSTOP]),
        ("file is a folder", "/c64/games/deep", 0, [], [KEY_RUNSTOP]),
    ]:
        sc = S("restore: reason, %s" % title)
        base(sc)
        sc.rec(slot, rec)
        sc.switch_bit(slot, 1)
        sc.press(press)
        sc.keys(keys)
        sc.restore()
        sc.dump()
        out.append(sc)

    sc = S("restore: reason, SD card cannot be read", sd_ok=False)
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.rec(2, "/c64/carts/Good.crt")
    sc.switch_bit(0, 1)
    sc.switch_bit(2, 1)
    sc.keys([KEY_DUMP, KEY_RETURN, KEY_RUNSTOP, KEY_DOWN, KEY_DOWN, KEY_DOWN, KEY_RETURN])
    sc.restore()                                # try again, not now; forget
    sc.dump()
    out.append(sc)

    # --- the answers (SPEC 1.4) ---
    sc = S("restore: try again, fails again, then works")
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.switch_bit(0, 1)
    sc.press([(P_NONE,), (P_NONE,), (P_LOAD,)])
    sc.keys([KEY_RETURN, KEY_DUMP, KEY_RETURN])
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: select another file")
    base(sc)
    sc.rec(0, "/c64/nofolder/Foo.d64")
    sc.switch_bit(0, 1)
    sc.press([(P_NONE,), (P_BROWSE, "/c64", "Bar.d81")])
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_DUMP, KEY_DOWN, KEY_RETURN])
    sc.restore()                                # nothing, window again, then
    sc.dump()                                   # a file in another folder
    out.append(sc)

    sc = S("restore: the load fails and the user picks another file")
    base(sc)
    sc.rec(0, "/c64/games/deep/deeper/Disk 2.d64")
    sc.switch_bit(0, 1)
    sc.press([(P_BROWSE, "/c64/games", "Foo.d64")])
    sc.restore()                                # done, no window, VD_NXT_INFO
    sc.dump()                                   # stays as the mount code left it
    out.append(sc)

    sc = S("restore: select another file for the .crt, then forget")
    base(sc)
    sc.rec(2, "/c64/carts/Huge.crt")
    sc.switch_bit(2, 1)
    sc.press([(P_PARSEFAIL,)])
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_DOWN, KEY_DOWN, KEY_DOWN, KEY_RETURN])
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: the drive was mounted, the mount code did nothing")
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.switch_bit(0, 1)
    sc.mounted(0, 1)
    sc.press([(P_NONE,)])
    sc.keys([KEY_RUNSTOP])
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: noted, but the drive is empty afterwards; try again")
    base(sc)
    sc.rec(0, "/c64/games/deep/deeper/Disk 1.d64")
    sc.switch_bit(0, 1)
    sc.press([(P_NOTED_EMPTY,), (P_LOAD,)])
    sc.keys([KEY_DUMP, KEY_RETURN])             # "found but could not be used"
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: noted, drive empty, select another file left empty")
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.switch_bit(0, 1)
    sc.press([(P_NOTED_EMPTY,), (P_NONE,)])     # nothing chosen: the reason
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_DUMP, KEY_RUNSTOP])
    sc.restore()                                # the window comes back
    sc.dump()
    out.append(sc)

    # Select another file, the user chooses a file, and the slot stays empty
    # all the same (the strobe of the mount was ignored, the parser failed)
    sc = S("restore: select another file, not remembered, the drive stays empty")
    base(sc)
    sc.rec(0, "/c64/nofolder/Foo.d64")
    sc.switch_bit(0, 1)
    too_long = "/c64/%s/%s" % (LONG_DIR, LONG_SUB) + "".join("/%s %d" % (LONG_SUB, i) for i in range(3))
    sc.press([(P_BROWSE_EMPTY, too_long, "x.d64")])
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_DUMP, KEY_SPACE, KEY_RETURN, KEY_RUNSTOP])
    sc.restore()                                # the window of RMB$NOTE, then
    sc.dump()                                   # nothing to restore any more:
    sc.rawrec(0)                                # no window, the record keeps
    sc.save()                                   # its zero
    out.append(sc)

    sc = S("restore: select another file, the drive stays empty: the window names it")
    base(sc)
    sc.rec(0, "/c64/nofolder/Foo.d64")
    sc.switch_bit(0, 1)
    sc.press([(P_BROWSE_EMPTY, "/c64", "Bar.d81")])
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_DUMP, KEY_RUNSTOP])
    sc.restore()                                # the new path, "found but
    sc.dump()                                   # could not be used"; Not now
    sc.save()
    out.append(sc)

    sc = S("restore: select another .crt, its parser fails: the window names it")
    base(sc)
    sc.rec(2, "/c64/carts/Huge.crt")
    sc.switch_bit(2, 1)
    sc.press([(P_BROWSE_EMPTY, "/c64/carts", "Good.crt")])
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_DUMP, KEY_RUNSTOP])
    sc.restore()
    sc.dump()
    out.append(sc)

    # the note of the first "Select another file" must not count for the
    # second one, where the user leaves the file browser
    sc = S("restore: select another file twice, the second time nothing")
    base(sc)
    sc.rec(0, "/c64/nofolder/Foo.d64")
    sc.switch_bit(0, 1)
    sc.poke("TB_FOERR", 0xEE18, "foerr")       # the first f32_fopen: 2nd try
    sc.press([(P_BROWSE_EMPTY, "/c64/games", "Foo.d64"), (P_NONE,)])
    sc.keys([KEY_DOWN, KEY_RETURN, KEY_RETURN, KEY_DUMP, KEY_DOWN, KEY_RETURN, KEY_DUMP, KEY_RUNSTOP])
    sc.restore()                                # not found, another file (still
    sc.dump()                                   # empty), try again: SD error,
    out.append(sc)                              # another file: none, SD error

    sc = S("restore: the highlight stops at both ends")
    base(sc)
    sc.rec(0, "/c64/games/Nofile.d64")
    sc.switch_bit(0, 1)
    sc.keys([KEY_UP, KEY_DUMP] + [KEY_DOWN, KEY_DUMP] * 5 + [KEY_UP, KEY_DUMP] * 5 +
            [KEY_SPACE, KEY_LEFT, KEY_RIGHT, KEY_HELP, 0, KEY_DUMP, KEY_RUNSTOP])
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: special characters and a long path")
    base(sc, modes=(0, 1))
    sc.rec(0, "/c64/%s/%s" % (SPECIAL_DIR, SPECIAL_FILE))
    sc.rec(1, "/c64/%s/%s/missing disk with a long name.d64" % (LONG_DIR, LONG_SUB))
    sc.switch_bit(0, 1)
    sc.switch_bit(1, 1)
    sc.press([(P_LOAD,)])
    sc.keys([KEY_DUMP, KEY_RUNSTOP])
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: a record of 255 characters")
    base(sc)
    deep = "/c64/" + LONG_DIR + "/" + LONG_SUB
    p = deep + "/" + "x" * (255 - len(deep) - 1 - 4) + ".d64"
    sc.rec(0, p)
    sc.switch_bit(0, 1)
    sc.keys([KEY_DUMP, KEY_DOWN, KEY_DOWN, KEY_DOWN, KEY_RETURN])
    sc.restore()                                # not found, forget
    sc.dump()
    out.append(sc)

    sc = S("restore: the SD card changed between two slots")
    base(sc, modes=(0, 0))
    sc.rec(0, "/c64/games/Foo.d64")
    sc.rec(1, "/c64/Bar.d81")
    sc.switch_bit(0, 1)
    sc.switch_bit(1, 1)
    sc.press([(P_LOAD_SDCHG,), (P_LOAD,)])
    sc.restore()
    sc.dump()
    out.append(sc)

    # --- errors of the FAT32 library other than "not found" ---
    sc = S("restore: f32_cd fails with another error, then works")
    base(sc)
    sc.rec(0, "/c64/games/Foo.d64")
    sc.switch_bit(0, 1)
    sc.poke("TB_CDERR", 0xEE17, "cderr")
    sc.press([(P_LOAD,)])
    sc.keys([KEY_DUMP, KEY_RETURN])             # "SD card (error EE17)", again
    sc.restore()
    sc.dump()
    out.append(sc)

    sc = S("restore: f32_fopen fails with another error")
    base(sc)
    sc.rec(2, "/c64/carts/Good.crt")
    sc.switch_bit(2, 1)
    sc.poke("TB_FOERR", 0xEE18, "foerr")
    sc.keys([KEY_DUMP, KEY_RUNSTOP])
    sc.restore()
    sc.dump()
    out.append(sc)

    # --- WARN_PRE: no window while the restore loads ---
    sc = S("WARN_PRE: REU and Simulate cartridge, no .crt loaded")
    base(sc)
    sc.set(K["C64_OSM_SIM_REU"], 1)
    sc.set(K["OPTM_ICOUNT_N"] + K["C64_FLAG_WARN_REU_CRT"], 0)
    sc.poke("RMB_AUTO", 1, "auto")
    sc.wpre(0)                                  # the restore: no window
    sc.dump()
    sc.poke("RMB_AUTO", 0, "auto")
    sc.keys([KEY_SPACE])
    sc.wpre(1)                                  # the user: window, Space
    sc.m.hm_keyread = 1
    sc.m.vwr = sc.m.csrw = 1
    sc.m.io += 1
    sc.dump()
    out.append(sc)

    # --- the real key scanner (keyboard.asm): a key that is held when a
    # window opens or closes is no new key ---
    R = lambda name: Scenario(name, c, texts, root, real_keys=True)   # noqa: E731
    for title, held, ks, press, rec in [
        ("Return", KEY_RETURN, [(KEY_RETURN, 5), (0, 5), (KEY_DOWN, 2), (0, 2), (KEY_DOWN, 2), (0, 2),
                                (KEY_RETURN, 2)], [], "/c64/games/Nofile.d64"),
        # Run/Stop held at the start skips the restore: here it goes down
        # while the file loads (outcome 9 calls HANDLE_IO once)
        ("Run/Stop", 0, [(KEY_RUNSTOP, 5), (0, 3), (KEY_DOWN, 1), (0, 1), (KEY_DOWN, 1), (0, 1),
                         (KEY_DOWN, 1), (0, 1), (KEY_RETURN, 1)], [(P_NONE_IO,)], "/c64/games/Foo.d64"),
        ("Cursor down", KEY_DOWN, [(KEY_DOWN, 3), (0, 3), (KEY_RETURN, 2)], [(P_NONE,), (P_LOAD,)],
         "/c64/games/Foo.d64"),
    ]:
        sc = R("real keys: %s held when the window of the restore opens" % title)
        base(sc)
        sc.rec(0, rec)
        sc.switch_bit(0, 1)
        sc.kbd(0xFFFF)
        sc.kscan()                              # the main loop: no key
        sc.kbd(0xFFFF & ~held)                  # pressed and held
        sc.kscript(ks)
        sc.press(press)
        sc.restore()
        sc.dump()
        sc.keychk()
        out.append(sc)

    # Cursor up and down repeat while they are held (KEYB_REP_STD: 229 ticks
    # of IO$CYC_MID, then every 38; HANDLE_IO is one tick here): a cursor key
    # held from before the window opened must not move the highlight
    second = 763                                # IO$CYC_MID ticks per second
    sc = R("real keys: Cursor down held for a second across the opening of the window")
    base(sc)
    sc.rec(0, "/c64/games/Nofile.d64")
    sc.switch_bit(0, 1)
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kbd(0xFFFF & ~KEY_DOWN)
    sc.kscript([(KEY_DOWN, second // 2), (KEY_DOWN | KS_DUMP, second // 2), (0, 5), (KEY_DOWN, 2),
                (KS_DUMP, 3), (KEY_RETURN, 2)])
    sc.press([(P_BROWSE, "/c64", "Bar.d81")])  # still "Try again" while held,
    sc.restore()                                # one line down, Return: the
    sc.dump()                                   # file browser
    sc.keychk()
    out.append(sc)

    sc = R("real keys: Cursor up held for a second across the opening of the window")
    base(sc)
    sc.rec(0, "/c64/games/Nofile.d64")
    sc.switch_bit(0, 1)
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kbd(0xFFFF & ~KEY_UP)
    sc.kscript([(KEY_UP, second), (0, 3), (KEY_DOWN, 2), (0, 2), (KEY_DOWN, 2), (0, 2), (KEY_UP, 2),
                (KS_DUMP, 2), (KEY_RETURN, 2)])
    sc.press([(P_BROWSE, "/c64", "Bar.d81")])  # down, down, up: "Select
    sc.restore()                                # another file"
    sc.dump()
    out.append(sc)

    sc = R("real keys: Return pressed and released while Cursor down is held")
    base(sc)
    sc.rec(0, "/c64/games/Nofile.d64")
    sc.switch_bit(0, 1)
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kbd(0xFFFF & ~KEY_DOWN)
    sc.kscript([(KEY_DOWN, 100), (KEY_DOWN | KEY_RETURN, 3), (KEY_DOWN, second), (0, 5), (KEY_RUNSTOP, 2)])
    sc.restore()                                # the Return is dropped, the
    sc.dump()                                   # window waits: Run/Stop
    out.append(sc)

    sc = R("real keys: Return still held when Cursor down is released")
    base(sc)
    sc.rec(0, "/c64/games/Nofile.d64")
    sc.switch_bit(0, 1)
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kbd(0xFFFF & ~KEY_DOWN)
    sc.kscript([(KEY_DOWN, 300), (KEY_DOWN | KEY_RETURN, 5), (KEY_RETURN, 5), (0, 5), (KEY_RUNSTOP, 2)])
    sc.restore()                                # the Return is no new key
    sc.dump()
    out.append(sc)

    sc = R("real keys: Space held when the small window opens")
    base(sc)
    sc.switch_bit(0, 1)
    sc.mounted(0, 1)                            # filled, no record: window
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kbd(0xFFFF & ~KEY_SPACE)
    sc.kscript([(KEY_SPACE, 3), (0, 3), (KEY_RETURN, 2), (0, 2), (KEY_SPACE, 2)])
    sc.post(0, 1)
    sc.dump()
    sc.keychk()
    out.append(sc)

    sc = R("real keys: a second key held when the window of the restore closes")
    base(sc)
    sc.rec(0, "/c64/games/Nofile.d64")
    sc.switch_bit(0, 1)
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kscript([(0, 2), (KEY_DOWN, 1), (0, 1), (KEY_DOWN, 1), (0, 1), (KEY_RETURN | KEY_SPACE, 2)])
    sc.restore()                                # Not now with Return, and
    sc.dump()                                   # Space does not reach the next
    sc.keychk()                                 # reader
    out.append(sc)

    sc = R("real keys: a second key held when the small window closes")
    base(sc)
    sc.switch_bit(0, 1)
    sc.mounted(0, 1)
    sc.kbd(0xFFFF)
    sc.kscan()
    sc.kscript([(0, 2), (KEY_SPACE | KEY_RUNSTOP, 2)])
    sc.post(0, 1)
    sc.dump()
    sc.keychk()
    out.append(sc)
    return out


def texts_of_sources():
    t = {}
    t.update(asm_strings(REMEMBER))
    t.update(asm_strings(REMEMBER_C64))
    return t


def run_all(env, code, scs, img_ok, img_bad, prefix):
    def one(k):
        sc = scs[k]
        return run(env, code, sc, img_ok if sc.sd_ok else img_bad, "%s%d" % (prefix, k))
    with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as ex:
        return list(ex.map(one, range(len(scs))))


def main():
    args = sys.argv[1:]
    keep, mutants = "--keep" in args, "--no-mutants" not in args
    for tool in (W.ASM, W.EMU, W.MON):
        if not os.path.exists(tool):
            W.fail_setup("missing %s (see README.md: build the QNICE toolchain first)" % tool)
    work = tempfile.mkdtemp(prefix="remember_test.")
    fails = 0
    try:
        env = Env(work)
        c = dict(env.consts)
        c["OPTM_ICOUNT_N"] = env.n
        texts = texts_of_sources()
        fails += static_checks(texts)
        fails += wiring_checks()
        img_ok = os.path.join(work, "sd.img")
        root = Image().build(img_ok, TREE)
        img_bad = os.path.join(work, "bad.img")
        with open(img_bad, "wb") as f:
            f.truncate(4 * 1024 * 1024)
        scs = scenarios(c, texts, root)
        code = real_code()
        results = run_all(env, code, scs, img_ok, img_bad, "s")
        exps = [expected(sc) for sc in scs]
        for sc, (got, err), exp in zip(scs, results, exps):
            if got is None:
                print("FAIL: %s: %s" % (sc.name, err))
                fails += 1
                continue
            d = first_diff(got, exp)
            if d:
                print("FAIL: %s: trace line %d: expected %r, got %r" % (sc.name, d[0], d[1][:160], d[2][:160]))
                fails += 1
            elif "@STUCK" in exp:
                print("FAIL: %s: the key script of the scenario is too short" % sc.name)
                fails += 1
            else:
                print("PASS: %s (%d lines)" % (sc.name, len(got)))
        if mutants and not fails:
            fails += run_mutants(env, code, scs, exps, img_ok, img_bad)
    finally:
        if keep:
            print("INFO: work folder %s" % work)
        else:
            shutil.rmtree(work, ignore_errors=True)
    print("RESULT: PASS" if fails == 0 else "RESULT: FAIL (%d)" % fails)
    return 1 if fails else 0


def static_checks(texts):
    """The texts of the windows: at most 42 characters per line including
    the space at its start, and the layout of the window of _RMB_ASK: title
    in line 2, three lines of what the core does (4 to 6), the reason in line
    8, the path from line 10 on (7 x 41 characters), the answers from line
    19 on, all inside the frame (lines 1 to 31)."""
    errors = []
    t = texts
    for lab, txt in sorted(t.items()):
        if not (lab.startswith("RMB_T_") or lab.startswith("RMB_C64_")):
            continue
        for line in txt.split("\n"):
            if len(line) > 42:
                errors.append("%s: line %r has %d characters" % (lab, line, len(line)))
    for title in (t["RMB_C64_T_DRV"] + "9", t["RMB_C64_T_CRT"]):
        if not title.startswith("\n ") or "\n" in title[1:] or len(title) - 1 > 42:
            errors.append("title %r: one line, in line 2" % title)
    for what in (t["RMB_C64_W_DISK"], t["RMB_C64_W_CRT"]):
        intro = t["RMB_T_INTRO1"] + what + t["RMB_T_INTRO2"]
        lines = intro.split("\n")
        if len(lines) != 7 or lines[:2] != ["", ""] or lines[-2:] != ["", ""]:
            errors.append("intro %r: lines 4 to 6, then an empty line" % intro)
        errors += ["intro line %r has %d characters" % (l, len(l)) for l in lines if len(l) > 42]
    for lab in ("RMB_T_NOTFOUND", "RMB_T_EMPTY", "RMB_C64_R_DISK", "RMB_C64_R_CRT"):
        if "\n" in t[lab] or len(t[lab]) > 42:
            errors.append("%s: one line of at most 42 characters" % lab)
    sd = t["RMB_T_SD1"] + "EE10" + t["RMB_T_SD2"]
    if len(sd) > 42:
        errors.append("the SD card line %r is too long" % sd)
    if 10 + 7 > 19 - 1 or 7 * 41 < 255:
        errors.append("the path does not fit between line 10 and the answers")
    lst = t["RMB_T_LIST"].split("\n")
    if len(lst) != 7 or 19 + len(lst) - 1 > 31 or lst[4] != "":
        errors.append("the answers and keys: %r" % lst)
    for lab in ("RMB_T_LONG", "RMB_T_NOSAVE"):
        if not t[lab].startswith("\n ") or len(t[lab].split("\n")) > 30:
            errors.append("%s: starts in line 2 inside the frame" % lab)
    for e in errors:
        print("FAIL: static: " + e)
    if not errors:
        print("PASS: static: the texts of the windows: lines of at most 42 characters, the layout of the "
              "window of the restore")
    return len(errors)


# ---------------------------------------------------------------------------
# The calls of the remembered files in the Shell and in the core (static, on
# the sources, like the check of WARN_INIT in warnings_test.py)
# ---------------------------------------------------------------------------
def firmware_sources():
    """{path relative to the repository: text} of every .asm file of the
    Shell and of the core, without the tests"""
    out = {}
    for top in ("M2M/rom", "CORE/m2m-rom"):
        for d, dirs, files in os.walk(os.path.join(REPO, top)):
            dirs[:] = sorted(x for x in dirs if x != "tests")
            for f in sorted(files):
                # __*__.asm are the work files of asm_strrom.sh (make_rom.sh):
                # the preprocessed firmware as one file, not a source
                if f.endswith(".asm") and not (f.startswith("__") and f.endswith("__.asm")):
                    path = os.path.join(d, f)
                    out[os.path.relpath(path, REPO)] = W.read(path)
    return out


def code_lines(text):
    """The lines without their comments (a ";" outside of a string)"""
    out = []
    for line in text.split("\n"):
        q, cut = False, len(line)
        for i, ch in enumerate(line):
            if ch == '"':
                q = not q
            elif ch == ";" and not q:
                cut = i
                break
        out.append(line[:cut].rstrip())
    return out


def wiring_errors(src):
    """RMB$INIT in START_SHELL before HELP_MENU_INIT; RMB$RESTORE behind
    LOG_PREP (after START_CONNECT) and before MAIN_LOOP; RMB_C64_POST as the
    first instruction of OSM_SEL_POST; each of them called once and nowhere
    else (their definitions and the stubs without RELEASE are labels)"""
    errors = []
    uses = {"RMB$INIT": [], "RMB$RESTORE": [], "RMB_C64_POST": []}
    for path, text in sorted(src.items()):
        for n, line in enumerate(code_lines(text)):
            for name in uses:
                for m in re.finditer(r"(?<![\w$])%s(?![\w$])" % re.escape(name), line):
                    if m.start() == 0:
                        continue                        # its definition
                    uses[name].append((path, n, line.strip()))
    want = {"RMB$INIT": ("M2M/rom/shell.asm", "RSUB RMB$INIT, 1"),
            "RMB$RESTORE": ("M2M/rom/shell.asm", "RSUB RMB$RESTORE, 1"),
            "RMB_C64_POST": ("CORE/m2m-rom/m2m-rom.asm", "RSUB RMB_C64_POST, 1")}
    for name, (path, call) in want.items():
        got = [(p, n, " ".join(l.split())) for p, n, l in uses[name]]
        if len(got) != 1 or got[0][0] != path or got[0][2] != call:
            errors.append("%s is called %s, expected once as %r in %s" % (
                name, ", ".join("%s:%d %r" % (p, n + 1, l) for p, n, l in got) or "nowhere", call, path))
    sh = [" ".join(l.split()) for l in code_lines(src["M2M/rom/shell.asm"])]

    def at(prefix, start=0):
        return next((i for i in range(start, len(sh)) if sh[i].startswith(prefix)), None)
    start, main = at("START_SHELL "), at("MAIN_LOOP ")
    init, hmi = at("RSUB RMB$INIT, 1"), at("RSUB HELP_MENU_INIT, 1")
    conn = at("START_CONNECT ")
    logp = at("RSUB LOG_PREP, 1", conn or 0)
    rest = at("RSUB RMB$RESTORE, 1")
    if None in (start, main, init, hmi) or not start < init < hmi < main:
        errors.append("shell.asm: RSUB RMB$INIT, 1 is not in START_SHELL in front of RSUB HELP_MENU_INIT, 1")
    if None in (conn, logp, rest, main) or not conn < logp < rest < main:
        errors.append("shell.asm: RSUB RMB$RESTORE, 1 is not behind RSUB LOG_PREP, 1 of START_CONNECT and in "
                      "front of MAIN_LOOP")
    co = [" ".join(l.split()) for l in code_lines(src["CORE/m2m-rom/m2m-rom.asm"])]
    post = next((i for i, l in enumerate(co) if l.startswith("OSM_SEL_POST ")), None)
    if post is None or co[post] != "OSM_SEL_POST INCRB":
        errors.append("m2m-rom.asm: OSM_SEL_POST INCRB not found")
    else:
        first = next((l for l in co[post + 1:] if l), None)
        if first != "RSUB RMB_C64_POST, 1":
            errors.append("m2m-rom.asm: the first instruction of OSM_SEL_POST is %r, expected "
                          "RSUB RMB_C64_POST, 1" % first)
    return errors


L16 = " " * 16
WIRING_MUTANTS = [
    ("init_missing", "M2M/rom/shell.asm", L16 + "RSUB    RMB$INIT, 1             ; remembered files (#32)\n", ""),
    ("init_behind_help_menu_init", "M2M/rom/shell.asm",
     L16 + "RSUB    RMB$INIT, 1             ; remembered files (#32)\n" + L16 + "RSUB    HELP_MENU_INIT, 1",
     L16 + "RSUB    HELP_MENU_INIT, 1\n" + L16 + "RSUB    RMB$INIT, 1"),
    ("init_also_in_help_menu", "M2M/rom/options.asm", "HELP_MENU       SYSCALL(enter, 1)\n",
     "HELP_MENU       SYSCALL(enter, 1)\n" + L16 + "RSUB    RMB$INIT, 1\n"),
    ("restore_missing", "M2M/rom/shell.asm", L16 + "RSUB    RMB$RESTORE, 1\n", ""),
    ("restore_behind_main_loop", "M2M/rom/shell.asm",
     (L16 + "RSUB    RMB$RESTORE, 1\n", "MAIN_LOOP       RSUB    HANDLE_IO, 1"),
     ("", "MAIN_LOOP       RSUB    HANDLE_IO, 1\n" + L16 + "RSUB    RMB$RESTORE, 1")),
    ("restore_before_start_connect", "M2M/rom/shell.asm",
     (L16 + "RSUB    RMB$RESTORE, 1\n", "START_CONNECT   RSUB    WAIT333MS, 1"),
     ("", L16 + "RSUB    RMB$RESTORE, 1\nSTART_CONNECT   RSUB    WAIT333MS, 1")),
    ("restore_also_in_main_loop", "M2M/rom/shell.asm", L16 + "RSUB    CHECK_DEBUG, 1",
     L16 + "RSUB    RMB$RESTORE, 1\n" + L16 + "RSUB    CHECK_DEBUG, 1"),
    ("post_missing", "CORE/m2m-rom/m2m-rom.asm", L16 + "RSUB    RMB_C64_POST, 1\n", ""),
    ("post_behind_first_cmp", "CORE/m2m-rom/m2m-rom.asm",
     (L16 + "RSUB    RMB_C64_POST, 1\n", L16 + "CMP     C64_OPTM_G_HDMI_FILTER, R8\n"),
     ("", L16 + "CMP     C64_OPTM_G_HDMI_FILTER, R8\n" + L16 + "RSUB    RMB_C64_POST, 1\n")),
    ("post_also_in_sel_pre", "CORE/m2m-rom/m2m-rom.asm", "OSM_SEL_PRE     INCRB\n",
     "OSM_SEL_PRE     INCRB\n" + L16 + "RSUB    RMB_C64_POST, 1\n"),
]


def wiring_checks():
    src = firmware_sources()
    errors = wiring_errors(src)
    for e in errors:
        print("FAIL: static: " + e)
    bad = len(errors)
    for name, path, old, new in WIRING_MUTANTS:
        olds, news = (old, new) if isinstance(old, tuple) else ((old,), (new,))
        text = src[path]
        ok = True
        for o, n in zip(olds, news):
            if text.count(o) != 1:
                print("FAIL: static: mutant %s: its text is found %d times: adapt the mutant" % (name, text.count(o)))
                ok = False
                break
            text = text.replace(o, n)
        if ok and not wiring_errors(dict(src, **{path: text})):
            print("FAIL: static: mutant %s not caught" % name)
            ok = False
        bad += 0 if ok else 1
    if not bad:
        print("PASS: static: RMB$INIT, RMB$RESTORE and RMB_C64_POST are called once, at their places "
              "(%d mutants caught)" % len(WIRING_MUTANTS))
    return bad


# mutants: (name, part, old, new); old must occur exactly once in the part
I = "\n" + " " * 16
MUTANTS = [
    ("note_not_dirty", "remember", "SYSCALL(strcpy, 1)" + I + "MOVE    RMB_DIRTY, R0" + I +
     "ADD     R7, R0" + I + "MOVE    1, @R0", "SYSCALL(strcpy, 1)" + I +
     "MOVE    RMB_DIRTY, R0" + I + "ADD     R7, R0" + I + "MOVE    0, @R0"),
    ("note_no_separator_check", "remember", "_RMBN_CMP2      CMP     0x002F, @R0++" + I +
     "RBRA    _RMBN_NEW, !Z", "_RMBN_CMP2      CMP     0x002F, @R0++"),
    ("note_always_new", "remember", "CMP     0, R10" + I + "RBRA    _RMBN_TELL, Z", "CMP     0, R10"),
    ("note_limit_256", "remember", "ADD     1, R9                   ; R9: length of the path",
     "ADD     0, R9                   ; R9: length of the path"),
    ("note_auto_as_user", "remember", "CMP     @R1, R6" + I + "RBRA    _RMBN_USER, !Z",
     "CMP     @R1, R6" + I + "RBRA    _RMBN_USER, 1"),
    ("note_no_window", "remember", "_RMBN_TELL      MOVE    R7, R8" + I + "RSUB    _RMB_WHY, 1",
     "_RMBN_TELL      MOVE    R7, R8" + I + "XOR     R8, R8"),
    ("note_tells_again", "remember", "MOVE    RMB_PEND, R0" + I + "MOVE    R8, @R0",
     "CMP     0, R8" + I + "RBRA    _RMBN_RET, Z" + I + "RSUB    _RMB_TELL, 1"),
    ("note_no_clear", "remember", "MOVE    RMB_PEND, R0            ; no window due so far" + I + "MOVE    0, @R0",
     "MOVE    RMB_PEND, R0            ; no window due so far"),
    ("tell_due_twice", "remember", "MOVE    0, @R0                  ; only once", "MOVE    R0, R0"),
    ("tell_due_not_visible", "remember", "_RMBTD_RET, Z" + I + "MOVE    0, @R0                  ; only once" + I +
     "RSUB    _RMB_TELL_FS, 1", "_RMBTD_RET, Z" + I + "MOVE    0, @R0                  ; only once" + I +
     "RSUB    _RMB_TELL, 1"),
    ("restore_no_restore_devsel", "remember", "_RMBRS_RET      MOVE    SP, R8" + I + "RSUB    RESTORE_DEVSEL, 1",
     "_RMBRS_RET      MOVE    SP, R8"),
    ("note_unknown_folder_ok", "remember", "CMP     RMB_ST_EXACT, @R0" + I + "RBRA    _RMBN_NONE, !Z",
     "CMP     RMB_ST_EXACT, @R0"),
    ("why_switch_ignored", "remember", "RSUB    _RMB_SWITCH, 1" + I + "RBRA    _RMBY_RET, !C",
     "RSUB    _RMB_SWITCH, 1"),
    ("why_told_twice", "remember", "MOVE    1, @R0" + I + "MOVE    RMB_W_NOSAVE, R6",
     "MOVE    0, @R0" + I + "MOVE    RMB_W_NOSAVE, R6"),
    ("why_no_cfg_start", "remember", "MOVE    RMB_CFG_START, R0       ; was there a config file?" + I +
     "CMP     0, @R0" + I + "RBRA    _RMBY_RET, Z", "MOVE    RMB_CFG_START, R0"),
    ("why_long_text_for_nosave", "remember", "_RMBTL_1        MOVE    RMB_T_NOSAVE, R8",
     "_RMBTL_1        MOVE    RMB_T_LONG, R8"),
    ("drop_not_dirty", "remember", "MOVE    0, @R8" + I + "MOVE    RMB_DIRTY, R0" + I + "ADD     R1, R0" + I +
     "MOVE    1, @R0", "MOVE    0, @R8" + I + "MOVE    RMB_DIRTY, R0" + I + "ADD     R1, R0" + I +
     "MOVE    0, @R0"),
    ("drop_empty_dirty", "remember", "CMP     0, @R8" + I + "RBRA    _RMBDR_RET, Z" + I + "MOVE    0, @R8",
     "MOVE    0, @R8"),
    ("forget_wrong_mode", "remember", "RMB$FORGET      SYSCALL(enter, 1)" + I + "RSUB    _RMB_FIND, 1",
     "RMB$FORGET      SYSCALL(enter, 1)" + I + "XOR     R9, R9" + I + "RSUB    _RMB_FIND, 1"),
    ("switch_empty_kept", "remember", "RSUB    _RMB_DROP, 1            ; empty: forget", "MOVE    R0, R0"),
    ("switch_on_empty_kept", "remember", "RSUB    _RMB_DROP, 1            ; empty: forget",
     "CMP     0, R9" + I + "RBRA    _RMBSW_RET, !Z" + I + "RSUB    _RMB_DROP, 1            ; empty: forget"),
    ("switch_off_filled_dropped", "remember", "RBRA    _RMBSW_RET, Z           ; off and filled: keep it",
     "RSUB    _RMB_DROP, Z" + I + "RBRA    _RMBSW_RET, Z"),
    ("switch_no_redraw", "remember", "RBRA    _RMBSW_RET, !Z" + I + "RSUB    OPTM_SHOW, 1",
     "RBRA    _RMBSW_RET, !Z"),
    ("switch_direct_ignored", "remember", "MOVE    OPTM_DIRECT, R0         ; invisible session?" + I +
     "CMP     0, @R0" + I + "RBRA    _RMBSW_RET, !Z", "MOVE    OPTM_DIRECT, R0"),
    ("filled_parser_ignored", "remember", "CMP     CRTROM_CSR_PT_OK, R10" + I + "RBRA    _RMBFL_RET, !Z",
     "CMP     CRTROM_CSR_PT_OK, R10"),
    ("filled_ldf_ignored", "remember", "CMP     1, @R0" + I + "RBRA    _RMBFL_RET, !Z" + I +
     "MOVE    CRTROM_MAN_DEV, R8", "MOVE    CRTROM_MAN_DEV, R8"),
    ("restore_without_config", "remember", "CMP     0, @R0                  ; is remembered" + I +
     "RBRA    _RMBRS_RET, Z", "CMP     0, @R0                  ; is remembered"),
    ("restore_runstop_ignored", "remember", "AND     M2M$KEY_RUNSTOP, R0" + I + "RBRA    _RMBRS_SESS, !Z",
     "AND     M2M$KEY_RUNSTOP, R0" + I + "RBRA    _RMBRS_SESS, 1"),
    ("restore_always_session", "remember", "CMP     RMB_FILES, R1" + I + "RBRA    _RMBRS_ANY, !Z" + I +
     "RBRA    _RMBRS_RET, 1", "CMP     RMB_FILES, R1" + I + "RBRA    _RMBRS_ANY, !Z" + I + "RBRA    _RMBRS_GO, 1"),
    ("wanted_device_ignored", "remember", "MOVE    R11, R6", "MOVE    1, R6"),
    ("wanted_empty_record", "remember", "CMP     0, @R8" + I + "RBRA    _RMBWT_RET, Z", "CMP     0, @R8"),
    ("session_no_step_3", "remember", "CMP     4, R7" + I + "RBRA    _RMBSS_STEP, !Z",
     "CMP     3, R7" + I + "RBRA    _RMBSS_STEP, !Z"),
    ("session_steps_ignored", "remember", "CMP     R7, R12" + I + "RBRA    _RMBSS_NEXT, !Z",
     "CMP     1, R7" + I + "RBRA    _RMBSS_NEXT, !Z"),
    ("auto_sd_changed_ignored", "remember", "MOVE    SD_CHANGED, R0" + I + "CMP     0, @R0" + I +
     "RBRA    _RMBA_FLD, Z", "MOVE    SD_CHANGED, R0" + I + "CMP     0, @R0" + I + "RBRA    _RMBA_FLD, 1"),
    ("auto_no_fb_re_init", "remember", "_RMBA_FLD       RSUB    FB_RE_INIT, 1", "_RMBA_FLD       MOVE    R0, R0"),
    ("auto_no_sdgen", "remember", "MOVE    VD_SDGEN, R0            ; folders remembered for" + I +
     "ADD     1, @R0", "MOVE    VD_SDGEN, R0            ; folders remembered for"),
    ("auto_mount_error_kept", "remember", "MOVE    HANDLE_DEV, R0          ; the next try mounts again" + I +
     "MOVE    0, @R0", "MOVE    HANDLE_DEV, R0          ; the next try mounts again"),
    ("auto_dir_error_is_sd", "remember", "CMP     FAT32$ERR_DIRNOTFOUND, R9",
     "CMP     FAT32$ERR_FILENOTFOUND, R9"),
    ("auto_file_error_is_sd", "remember", "CMP     FAT32$ERR_FILENOTFOUND, R10",
     "CMP     FAT32$ERR_DIRNOTFOUND, R10"),
    ("auto_name_not_restored", "remember", "MOVE    0x002F, @R3             ; the name again",
     "MOVE    R0, R0"),
    ("auto_prep_ignored", "remember", "RSUB    PREP_LOAD_IMAGE, 1" + I + "CMP     0, R8" + I +
     "RBRA    _RMBA_REJ, !Z", "RSUB    PREP_LOAD_IMAGE, 1"),
    ("auto_no_rmb_auto", "remember", "MOVE    RMB_AUTO, R1" + I + "MOVE    1, @R1",
     "MOVE    RMB_AUTO, R1" + I + "MOVE    0, @R1"),
    ("auto_preselect_kept", "remember", "MOVE    HM_PRESELECT, R0        ; not used, e.g. the write" + I +
     "MOVE    R1, @R0", "MOVE    HM_PRESELECT, R0        ; not used, e.g. the write"),
    ("auto_level_wrong", "remember", "ADD     2, R0                   ; R0: bottom of the stack",
     "ADD     1, R0                   ; R0: bottom of the stack"),
    ("auto_level_for_manual", "remember", "AND     0x8000, R0" + I + "RBRA    _RMBA_OK, Z",
     "AND     0x8000, R0"),
    ("done_noted_ignored", "remember", "CMP     R0, R1" + I + "RBRA    _RMBDO_RET, !Z", "CMP     R0, R1"),
    ("done_filled_ignored", "remember", "RSUB    _RMB_FILLED, 1" + I + "RBRA    _RMBDO_RET, !C",
     "MOVE    R0, R0"),
    ("ask_runstop_forgets", "remember", "_RMBK_STOP      MOVE    RMB_A_NOTNOW, R0",
     "_RMBK_STOP      MOVE    RMB_A_FORGET, R0"),
    ("ask_no_lower_end", "remember", "CMP     RMB_A_FORGET, R0" + I + "RBRA    _RMBK_KEY, Z",
     "CMP     4, R0" + I + "RBRA    _RMBK_KEY, Z"),
    ("ask_no_upper_end", "remember", "CMP     0, R0" + I + "RBRA    _RMBK_KEY, Z", "CMP     0xFFFF, R0" + I +
     "RBRA    _RMBK_KEY, Z"),
    ("ask_reject_as_notfound", "remember", "_RMBK_W1        CMP     RMB_R_REJECT, R6",
     "_RMBK_W1        CMP     0x7777, R6"),
    ("ask_no_title_color", "remember", "RSUB    WARN$OPEN, 1            ; frame and title line",
     "RSUB    FRAME_FULLSCR, 1"),
    ("tell_no_handle_io", "remember", "_RMBTL_KEY      RSUB    HANDLE_IO, 1", "_RMBTL_KEY      MOVE    R0, R0"),
    ("ask_no_handle_io", "remember", "_RMBK_KEY       RSUB    HANDLE_IO, 1", "_RMBK_KEY       MOVE    R0, R0"),
    ("tell_no_keys_done_at_open", "remember", "_RMB_TELL       SYSCALL(enter, 1)" + I +
     "RSUB    _WARN_KEYS_INIT, 1      ; also sets HM_KEYREAD" + I +
     "RSUB    _WARN_KEYS_DONE, 1      ; a held key is no new key",
     "_RMB_TELL       SYSCALL(enter, 1)" + I + "RSUB    _WARN_KEYS_INIT, 1      ; also sets HM_KEYREAD"),
    ("tell_no_keys_done_at_close", "remember", "RBRA    _RMBTL_KEY, !Z" + I + "RSUB    _WARN_KEYS_DONE, 1",
     "RBRA    _RMBTL_KEY, !Z"),
    ("ask_no_keys_done_at_close", "remember", "_RMBK_DONE      RSUB    _WARN_KEYS_DONE, 1",
     "_RMBK_DONE      MOVE    R0, R0"),
    ("ask_no_held_wait", "remember", "RBRA    _RMBK_HELD, !Z", "MOVE    R0, R0"),
    ("ask_no_keys_done_after_held", "remember", "RBRA    _RMBK_HELD, !Z" + I + "RSUB    _WARN_KEYS_DONE, 1",
     "RBRA    _RMBK_HELD, !Z"),
    ("ask_not_visible", "remember", "RSUB    _RMB_MARK, 1" + I + "RSUB    SCR$OSM_M_ON, 1",
     "RSUB    _RMB_MARK, 1"),
    ("ask_not_hidden", "remember", "_RMBK_DONE      RSUB    _WARN_KEYS_DONE, 1" + I + "RSUB    SCR$OSM_OFF, 1",
     "_RMBK_DONE      RSUB    _WARN_KEYS_DONE, 1"),
    ("auto_cd_error_not_found", "remember", "RBRA    _RMBA_NF, Z" + I + "RBRA    _RMBA_SD, 1\n_RMBA_CDOK",
     "RBRA    _RMBA_NF, Z" + I + "RBRA    _RMBA_NF, 1\n_RMBA_CDOK"),
    ("auto_fopen_error_not_found", "remember", "RBRA    _RMBA_NF, Z" + I + "RBRA    _RMBA_SD, 1\n_RMBA_OPEN",
     "RBRA    _RMBA_NF, Z" + I + "RBRA    _RMBA_NF, 1\n_RMBA_OPEN"),
    ("path_40_per_line", "remember", "SUB     4, R3                   ; R3: characters per line",
     "SUB     5, R3                   ; R3: characters per line"),
    ("path_6_lines", "remember", "RMB_PATH_LINES  .EQU 7", "RMB_PATH_LINES  .EQU 6"),
    ("try_other_no_window_again", "remember", "RBRA    _RMBT_RET, C" + I + "MOVE    RMB_NOTED, R0",
     "RBRA    _RMBT_RET, 1" + I + "MOVE    RMB_NOTED, R0"),
    ("try_empty_record_asks", "remember", "CMP     0, @R8" + I + "RBRA    _RMBT_RET, Z", "CMP     0, @R8"),
    ("try_other_noted_kept", "remember", "MOVE    RMB_NOTED, R0" + I + "MOVE    0, @R0" + I + "MOVE    R6, R8",
     "MOVE    R6, R8"),
    ("try_left_named_empty", "remember", "RBRA    _RMBT_ASK, !Z           ; no: the browser was left",
     "MOVE    R0, R0"),
    ("try_chosen_old_reason", "remember", "MOVE    RMB_R_EMPTY, R4", "MOVE    R4, R4"),
    ("try_forget_kept", "remember", "_RMBT_FORGET    MOVE    R7, R8" + I + "RSUB    _RMB_DROP, 1",
     "_RMBT_FORGET    MOVE    R7, R8"),
    ("up_long_stays_long", "remember", "SUB     1, @R1" + I + "RBRA    _RMBUP_RET, !Z",
     "SUB     0, @R1" + I + "RBRA    _RMBUP_RET, !Z"),
    ("down_limit_off_by_one", "remember", "ADD     1, R9                   ; R9: length with \"/name\"",
     "ADD     0, R9                   ; R9: length with \"/name\""),
    ("find_mode_ignored", "remember", "CMP     R1, R8" + I + "RBRA    _RMBFD_2, !Z", "CMP     R1, R8"),
    ("slot_unmount_swapped", "remember_c64", "MOVE    1, R12                  ; off: before the .crt",
     "MOVE    3, R12                  ; off: before the .crt"),
    ("slot_always_not_there", "remember_c64", "OR      R9, R4                  ; R4: the drive is there",
     "MOVE    R4, R4                  ; R4: the drive is there"),
    ("slot_crt_always_there", "remember_c64", "MOVE    R9, R11", "MOVE    1, R11"),
    ("slot_text_drive_9_as_8", "remember_c64", "ADD     R0, R8" + I + "ADD     R0, R8",
     "ADD     R0, R8" + I + "MOVE    R8, R8"),
    ("post_other_groups_to_crt", "remember_c64", "CMP     C64_OPTM_G_RMB_CRT, R0" + I + "RBRA    _RMBCP_RET, !Z",
     "CMP     C64_OPTM_G_RMB_CRT, R0"),
    ("post_drives_swapped", "remember_c64", "MOVE    1, R1" + I + "CMP     C64_OPTM_G_RMB_DRV9, R0",
     "MOVE    0, R1" + I + "CMP     C64_OPTM_G_RMB_DRV9, R0"),
    ("warn_pre_no_bypass", "warn_c64", "MOVE    RMB_AUTO, R0" + I + "CMP     0, @R0" + I + "RBRA    _WRNP_OK, !Z",
     "MOVE    RMB_AUTO, R0"),
]


def run_mutants(env, code, scs, exps, img_ok, img_bad):
    def one(mut):
        name, part, old, new = mut
        if code[part].count(old) != 1:
            return name, "its text is found %d times: adapt the mutant" % code[part].count(old)
        mc = dict(code)
        mc[part] = code[part].replace(old, new)
        for k, sc in enumerate(scs):
            got, err = run(env, mc, sc, img_ok if sc.sd_ok else img_bad, "m_%s_%d" % (name, k))
            if got is None and err and err.startswith("assembly"):
                return name, err[:300]
            if got != exps[k]:
                shutil.rmtree(os.path.join(env.work, "m_%s_%d" % (name, k)), ignore_errors=True)
                return name, None
            shutil.rmtree(os.path.join(env.work, "m_%s_%d" % (name, k)), ignore_errors=True)
        return name, "not caught"
    with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as ex:
        res = list(ex.map(one, MUTANTS))
    bad = 0
    for name, err in res:
        if err:
            print("FAIL: mutant %s: %s" % (name, err))
            bad += 1
    print("%s: %d of %d mutants caught" % ("PASS" if not bad else "FAIL", len(MUTANTS) - bad, len(MUTANTS)))
    return bad


if __name__ == "__main__":
    sys.exit(main())
