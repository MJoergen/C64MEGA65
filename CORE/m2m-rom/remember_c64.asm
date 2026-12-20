; ****************************************************************************
; C64 for MEGA65 QNICE ROM
;
; Remembered files (GitHub issue #32): the core specific part. The C64 has
; three slots: the disk images of drive 8 and drive 9 and the .crt of the line
; CRT:%s. The machinery is in M2M/rom/remember.asm.
;
; The order of the restore at the start: first the disks of the drives whose
; "Unmount on reset" is off, then the .crt, then the disks of the drives whose
; "Unmount on reset" is on. Loading a .crt resets the C64, and this reset
; unmounts the drives that have "Unmount on reset" on. The cartridge starts
; with the disks of the first step in place (GEOS needs this).
; Details: doc/developers/menu.md, section "Remembered files"
;
; done by sy2002 in 2026 and licensed under GPL v3
; ****************************************************************************

#ifndef RELEASE

; The firmware in RAM has no room for the remembered files (remember.asm):
; the switches do nothing
RMB_C64_POST    RET

#else

RMB_C64_CRT     .EQU 2                          ; the slot of the .crt

; The drives: drive number, switch "Disk in drive n", the two Disk Image
; modes and "Unmount on reset". The row of a drive is its slot.
RMB_C64_DRV     .DW     0, C64_OSM_RMB_DRV8
                .DW     C64_OSM_DRV8_IMG_MNT, C64_OSM_DRV8_IMG_ALW
                .DW     C64_OSM_DRV8_UNMOUNT
                .DW     1, C64_OSM_RMB_DRV9
                .DW     C64_OSM_DRV9_IMG_MNT, C64_OSM_DRV9_IMG_ALW
                .DW     C64_OSM_DRV9_UNMOUNT

; ----------------------------------------------------------------------------
; RMB_SLOT callback: What is in a slot?
;
; Input:  R8: slot (0 .. RMB_FILES - 1)
; Output: R8: mode: 0 = virtual drive, 1 = CRT/ROM
;         R9: drive or CRT/ROM number
;         R10: menu index of the switch of the slot
;         R11: 1 = the device is there: the drive is in one of the Disk Image
;              modes, the Expansion Port simulates a cartridge; else 0
;         R12: step of the restore at the start (1, 2 or 3)
; ----------------------------------------------------------------------------

RMB_SLOT        INCRB
                MOVE    R8, R0                  ; R0: slot
                CMP     RMB_C64_CRT, R0
                RBRA    _RMBS_CRT, Z

                MOVE    R0, R1                  ; R1: row of the drive
                ADD     R0, R1
                ADD     R0, R1
                ADD     R0, R1
                ADD     R0, R1
                ADD     RMB_C64_DRV, R1
                MOVE    @R1++, R2               ; R2: drive number
                MOVE    @R1++, R3               ; R3: switch
                MOVE    @R1++, R8               ; Disk Image: If mounted
                RSUB    M2M$GET_SETTING, 1
                MOVE    R9, R4
                MOVE    @R1++, R8               ; Disk Image: Always
                RSUB    M2M$GET_SETTING, 1
                OR      R9, R4                  ; R4: the drive is there
                MOVE    @R1, R8                 ; Unmount on reset
                RSUB    M2M$GET_SETTING, 1
                MOVE    1, R12                  ; off: before the .crt
                CMP     0, R9
                RBRA    _RMBS_DRV, Z
                MOVE    3, R12                  ; on: behind the .crt
_RMBS_DRV       XOR     R8, R8                  ; virtual drive
                MOVE    R2, R9
                MOVE    R3, R10
                MOVE    R4, R11
                DECRB
                RET

_RMBS_CRT       MOVE    C64_OPTM_G_MOUNT_CRT, R8
                RSUB    CRTROM_G_ID, 1          ; R8: CRT/ROM id of the .crt
                MOVE    R8, R1
                MOVE    C64_OSM_SIM_CRT, R8
                RSUB    M2M$GET_SETTING, 1      ; R9: 1 = Simulate cartridge
                MOVE    R9, R11
                MOVE    1, R8                   ; CRT/ROM
                MOVE    R1, R9
                MOVE    C64_OSM_RMB_CRT, R10
                MOVE    2, R12                  ; between the drives
                DECRB
                RET

; ----------------------------------------------------------------------------
; RMB_SLOT_TEXT callback: Print a text that names a slot in the window that
; appears when its file cannot be restored (SCR$PRINTSTR at the cursor).
;
; Input:  R8: slot
;         R9: 0 = the title: "\n" and the line of the title
;             1 = the end of the first line and the start of the second one
;                 of "The core remembers this ... it when it starts"
;             2 = why PREP_LOAD_IMAGE refused the file
; Output: All registers stay unchanged
; ----------------------------------------------------------------------------

RMB_SLOT_TEXT   SYSCALL(enter, 1)
                MOVE    R8, R0                  ; R0: slot
                CMP     RMB_C64_CRT, R0
                RBRA    _RMBTX_DRV, !Z

                CMP     1, R9                   ; the .crt
                RBRA    _RMBTX_C1, Z
                CMP     2, R9
                RBRA    _RMBTX_C2, Z
                MOVE    RMB_C64_T_CRT, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _RMBTX_RET, 1
_RMBTX_C1       MOVE    RMB_C64_W_CRT, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _RMBTX_RET, 1
_RMBTX_C2       MOVE    RMB_C64_R_CRT, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _RMBTX_RET, 1

_RMBTX_DRV      CMP     1, R9                   ; a drive
                RBRA    _RMBTX_D1, Z
                CMP     2, R9
                RBRA    _RMBTX_D2, Z
                MOVE    RMB_C64_T_DRV, R8
                RSUB    SCR$PRINTSTR, 1
                MOVE    RMB_C64_N8, R8          ; "8" or "9"
                ADD     R0, R8
                ADD     R0, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _RMBTX_RET, 1
_RMBTX_D1       MOVE    RMB_C64_W_DISK, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _RMBTX_RET, 1
_RMBTX_D2       MOVE    RMB_C64_R_DISK, R8
                RSUB    SCR$PRINTSTR, 1

_RMBTX_RET      SYSCALL(leave, 1)
                RET

RMB_C64_N8      .ASCII_W "8"                    ; slot 0 and slot 1 (drive
RMB_C64_N9      .ASCII_W "9"                    ; 8 and 9): two words each

; ----------------------------------------------------------------------------
; RMB_C64_POST: Call it from OSM_SEL_POST. If one of the three switches was
; switched, the Shell drops the record of an empty slot (off) or says that
; the file in the slot cannot be remembered (on).
;
; Input:  R8, R9: as in OSM_SEL_POST
; Output: All registers stay unchanged
; ----------------------------------------------------------------------------

RMB_C64_POST    INCRB
                MOVE    R8, R0                  ; R0: selected menu group
                XOR     R1, R1                  ; R1: slot
                CMP     C64_OPTM_G_RMB_DRV8, R0
                RBRA    _RMBCP_GO, Z
                MOVE    1, R1
                CMP     C64_OPTM_G_RMB_DRV9, R0
                RBRA    _RMBCP_GO, Z
                MOVE    RMB_C64_CRT, R1
                CMP     C64_OPTM_G_RMB_CRT, R0
                RBRA    _RMBCP_RET, !Z
_RMBCP_GO       MOVE    R1, R8
                RSUB    RMB$SWITCH, 1           ; R9: on or off
                MOVE    R0, R8
_RMBCP_RET      DECRB
                RET

; make_rom.sh stores these strings in the string ROM (see strrom.asm): their
; labels are handles. A line has at most 42 characters.
;STRROM_BEGIN
RMB_C64_T_DRV   .ASCII_W "\n Cannot mount the disk image of drive "
RMB_C64_T_CRT   .ASCII_W "\n Cannot load the cartridge"
RMB_C64_W_DISK  .ASCII_W "disk image and\n mounts"
RMB_C64_W_CRT   .ASCII_W "cartridge and\n loads"
RMB_C64_R_DISK  .ASCII_W " The file is not a valid disk image."
RMB_C64_R_CRT   .ASCII_W " The file is too large."
;STRROM_END

#endif
