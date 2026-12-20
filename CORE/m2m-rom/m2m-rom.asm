; ****************************************************************************
; Commodore 64 for MEGA65 (C64MEGA65) QNICE ROM
;
; Main program that is used to build m2m-rom.rom by make_rom.sh.
; The ROM is loaded by qnice.vhd
;
; The execution starts at the label START_FIRMWARE. This file includes the
; Shell of M2M and adds the callbacks that make it a C64.
; Details: doc/developers/firmware.md, section "The callbacks of the core"
;
; done by sy2002 in 2023 - 2026 and licensed under GPL v3
; ****************************************************************************

; If the define RELEASE is defined, then the ROM will be a self-contained and
; self-starting ROM that includes the Monitor (QNICE "operating system") and
; jumps to START_FIRMWARE. In this case it is assumed, that the firmware is
; located in ROM and the variables are located in RAM.
;
; If RELEASE is not defined, then it is assumed that we are in the develop and
; debug mode so that the firmware runs in RAM and can be changed/loaded using
; the standard QNICE Monitor mechanisms such as "M/L" or QTransfer. All strings
; are part of the firmware then, and there is no room for the warning windows
; (warnings_c64.asm).
; Details: doc/developers/firmware.md, section "Firmware in RAM"

#define RELEASE

; ----------------------------------------------------------------------------
; Firmware: M2M system
; ----------------------------------------------------------------------------

; main.asm is mandatory, so always include it
; It jumps to START_FIRMWARE (see below) after the QNICE "operating system"
; called "Monitor" has been included and initialized
#include "../../M2M/rom/main.asm"

; The C64 core uses the Shell of MiSTer2MEGA65
#include "../../M2M/rom/shell.asm"

; ----------------------------------------------------------------------------
; Firmware: Main Code
; ----------------------------------------------------------------------------

START_FIRMWARE  RSUB    P1581_OSM_INIT, 1
                RSUB    WARN_INIT, 1
                RBRA    START_SHELL, 1

; ----------------------------------------------------------------------------
; Core specific callback functions: Submenus
; ----------------------------------------------------------------------------

; SUBMENU_SUMMARY callback function:
;
; Called when displaying the main menu for every %s that is found in the
; "headline" / starting point of any submenu in config.vhd: You are able to
; change the standard semantics when it comes to summarizing the status of the
; very submenu that is meant by the "headline" / starting point.
;
; Input:
;   R8: pointer to the string that includes the "%s"
;   R9: pointer to the menu item within the M2M$CFG_OPTM_GROUPS structure
;  R10: end-of-menu-marker: if R9 == R10: we reached end of the menu structure
;   The 4k window shows M2M$CFG_OPTM_GROUPS of M2M$CONFIG (OPTM_CB_SHOW in
;   options.asm selects it): the Volume branch walks the groups through it.
; Output:
;   R8: 0, if no custom SUBMENU_SUMMARY, else:
;       string pointer to completely new headline (do not modify/re-use R8)
;   R9, R10: unchanged
;
; The C64 core has its own summary for three lines, all others get R8 = 0:
;
;   Model: PAL C128 2x     the machine, plus turbo mode and speed while the
;                          turbo is on
;   Kernal: JiffyDOS 1541  the JiffyDOS drive ROMs that are loaded, and
;                          "Jiffy 1541+1581" for both: the long form does
;                          not fit into the 25 columns of the menu
;   Volume: 80% Wide       plus the Stereo Mix while a stereo SID is selected
;                          (GitHub issue #247); with a mono SID the mix
;                          makes no difference
;
; The lines are found by their flat index (C64_OSM_* of osm_const.asm) and the
; words are taken from OPTM_ITEMS, so moving or renaming an item in config.vhd
; needs no change here.
; Details: doc/developers/menu.md, section "Submenus and the summary in %s"

SUBMENU_SUMMARY MOVE    R9, @--SP               ; save the contract registers
                MOVE    R10, @--SP              ; R9 / R10 across the helper and
                INCRB                           ; M2M$RPL_S calls below

                MOVE    R8, R0                  ; R0: original string (Model: %s)

                ; the line "Model: %s"?
                SUB     M2M$RAMROM_DATA, R9     ; R9: flat index of this opener
                CMP     C64_OSM_MODEL, R9
                RBRA    _SS_TRY_KERNAL, !Z      ; not Model: try the Kernal opener

                MOVE    HEAP, R1                ; R1: live selected-state array,
                ADD     OPTM_IR_STDSEL, R1      ; one 0/1 per menu line
                MOVE    @R1, R1

                ; R3 := flat index of the selected machine mode (PAL or NTSC)
                MOVE    C64_OSM_MACHINE_PAL, R3
                MOVE    R1, R6
                ADD     R3, R6
                CMP     0, @R6                  ; PAL selected?
                RBRA    _SS_MACH_OK, !Z
                MOVE    C64_OSM_MACHINE_NTSC, R3
                MOVE    R1, R6
                ADD     R3, R6
                CMP     0, @R6                  ; NTSC selected?
                RBRA    _SS_DEFAULT, Z          ; neither (cannot happen): guard

                ; turbo mode: "Off" -> standard semantics; C128/Smart -> custom
_SS_MACH_OK     MOVE    R1, R6
                ADD     C64_OSM_TURBO_OFF, R6
                CMP     0, @R6                  ; turbo "Off" selected?
                RBRA    _SS_DEFAULT, !Z         ; yes -> plain PAL/NTSC
                MOVE    C64_OSM_TURBO_C128, R4
                MOVE    R1, R6
                ADD     R4, R6
                CMP     0, @R6                  ; C128 selected?
                RBRA    _SS_TM_OK, !Z
                MOVE    C64_OSM_TURBO_SMART, R4
                MOVE    R1, R6
                ADD     R4, R6
                CMP     0, @R6                  ; Smart selected?
                RBRA    _SS_DEFAULT, Z          ; none (cannot happen): guard

                ; R4: flat index of the selected turbo mode line
                ; turbo speed: 2x / 3x / 4x
_SS_TM_OK       MOVE    C64_OSM_TURBO_2X, R5
                MOVE    R1, R6
                ADD     R5, R6
                CMP     0, @R6
                RBRA    _SS_TS_OK, !Z
                MOVE    C64_OSM_TURBO_3X, R5
                MOVE    R1, R6
                ADD     R5, R6
                CMP     0, @R6
                RBRA    _SS_TS_OK, !Z
                MOVE    C64_OSM_TURBO_4X, R5
                MOVE    R1, R6
                ADD     R5, R6
                CMP     0, @R6
                RBRA    _SS_DEFAULT, Z          ; none (cannot happen): guard

                ; R5: flat index of the selected turbo speed line
                ; build "PAL C128 2x" in SS_VALUE; a label that is too long is
                ; cut at SS_VALUE_LEN
_SS_TS_OK       MOVE    SS_VALUE, R8            ; R8: destination cursor
                MOVE    SS_VALUE, R6            ; R6: write limit; the last word
                ADD     SS_VALUE_LEN, R6        ; is reserved for the terminator
                SUB     1, R6
                MOVE    R3, R9                  ; PAL or NTSC
                MOVE    R6, R10
                RSUB    _SS_APPEND_LABEL, 1
                CMP     R6, R8                 ; one space, if room is left
                RBRA    _SS_SP1, Z
                MOVE    0x0020, @R8
                ADD     1, R8
_SS_SP1         MOVE    R4, R9                  ; C128 or Smart
                MOVE    R6, R10
                RSUB    _SS_APPEND_LABEL, 1
                CMP     R6, R8                 ; one space, if room is left
                RBRA    _SS_SP2, Z
                MOVE    0x0020, @R8
                ADD     1, R8
_SS_SP2         MOVE    R5, R9                  ; 2x, 3x or 4x
                MOVE    R6, R10
                RSUB    _SS_APPEND_LABEL, 1
                MOVE    0, @R8                  ; zero-terminate (R8 <= the limit)

                ; Replace the %s of the original line (R0) by SS_VALUE, so the
                ; text in front of it stays in config.vhd. The Kernal and the
                ; Volume branch end here, too.
_SS_SPLICE      MOVE    R0, R8                  ; R8: source string with %s
                MOVE    SS_LINE, R9             ; R9: target line buffer
                MOVE    SS_VALUE, R10           ; R10: replacement for %s
                MOVE    SCR$OSM_O_DX, R11       ; R11: clamp to the menu width,
                MOVE    @R11, R11
                SUB     2, R11
                CMP     SS_LINE_LEN, R11       ; ..but never past SS_LINE itself
                RBRA    _SS_RPL, N              ; R11 < SS_LINE_LEN: it fits
                MOVE    SS_LINE_LEN, R11        ; else clamp to the buffer size
                SUB     1, R11
_SS_RPL         RSUB    M2M$RPL_S, 1            ; clobbers R0..R7, keeps R8..R12
                MOVE    SS_LINE, R8             ; R8: return the custom string
                RBRA    _SS_RET, 1

                ; The line "Kernal: %s": while JiffyDOS is selected and jd-c64
                ; is loaded, show which JiffyDOS drive ROMs are loaded. This
                ; says nothing about the drive that runs or about real drives
                ; on the IEC port.
_SS_TRY_KERNAL  CMP     C64_OSM_KERNAL, R9      ; the " Kernal: %s" opener?
                RBRA    _SS_TRY_VOLUME, !Z      ; no: try the Volume opener

                MOVE    HEAP, R1                ; R1: live selected-state array
                ADD     OPTM_IR_STDSEL, R1
                MOVE    @R1, R1
                ADD     C64_OSM_KERNAL_JIFFY, R1
                CMP     0, @R1                  ; JiffyDOS radio selected?
                RBRA    _SS_DEFAULT, Z          ; no -> plain radio label

                MOVE    CRTROM_AUT_LDF, R2      ; R2 -> load-flag base
                CMP     0, @R2                  ; jd-c64 (LDF[0]) loaded?
                RBRA    _SS_DEFAULT, Z          ; no -> do not advertise JiffyDOS

                MOVE    R2, R3                  ; R3 = LDF[1] (jd-c1541)
                ADD     1, R3
                MOVE    @R3, R3
                MOVE    R2, R4                  ; R4 = LDF[2] (jd-c1581)
                ADD     2, R4
                MOVE    @R4, R4

                MOVE    SS_VALUE, R8            ; R8: SS_VALUE build cursor
                MOVE    SS_VALUE, R6            ; R6: write limit (reserve term.)
                ADD     SS_VALUE_LEN, R6
                SUB     1, R6

                ; both drive ROMs: the short form "Jiffy 1541+1581"
                CMP     0, R3
                RBRA    _SS_K_NOT_BOTH, Z
                CMP     0, R4
                RBRA    _SS_K_NOT_BOTH, Z
                MOVE    SS_K_BOTH, R9           ; "Jiffy 1541+1581"
                MOVE    R6, R10
                RSUB    _SS_APPEND_STR, 1
                RBRA    _SS_K_DONE, 1

_SS_K_NOT_BOTH  MOVE    R3, R5                  ; no drive ROM at all? Only if
                ADD     R4, R5                  ; the user selects JiffyDOS
                CMP     0, R5                   ; after PREP_START switched it
                RBRA    _SS_DEFAULT, Z          ; off

                ; one drive ROM: "JiffyDOS" from its menu line plus the drive
                MOVE    C64_OSM_KERNAL_JIFFY, R9
                MOVE    R6, R10
                RSUB    _SS_APPEND_LABEL, 1     ; append "JiffyDOS"
                MOVE    SS_KT_1581, R9          ; default tag " 1581"
                CMP     0, R3                   ; jd-c1541 present?
                RBRA    _SS_K_TAG, Z
                MOVE    SS_KT_1541, R9          ; yes -> " 1541"
_SS_K_TAG       MOVE    R6, R10
                RSUB    _SS_APPEND_STR, 1

_SS_K_DONE      MOVE    0, @R8                  ; zero-terminate (R8 <= the limit)
                RBRA    _SS_SPLICE, 1           ; share the Model width-clamp tail

                ; The line "Volume: %s". R0, R9 and R10 are still unchanged.
_SS_TRY_VOLUME  CMP     C64_OSM_VOLUME_OPENER, R9
                RBRA    _SS_DEFAULT, !Z         ; no: another submenu -> default

                MOVE    HEAP, R1                ; R1: live selected-state array
                ADD     OPTM_IR_STDSEL, R1
                MOVE    @R1, R1

                ; is one of the four stereo SID setups selected?
                MOVE    SS_V_SID, R2            ; R2: zero-terminated list of
_SS_V_SID       MOVE    @R2++, R3               ; their flat indices
                RBRA    _SS_DEFAULT, Z          ; none: mono SID -> standard
                ADD     R1, R3
                CMP     0, @R3                  ; this one selected?
                RBRA    _SS_V_SID, Z            ; no: next

                ; R4 := tag of the selected Stereo Mix
                MOVE    SS_V_MIX, R2            ; R2: pairs (flat index, tag),
_SS_V_MIX       MOVE    @R2++, R3               ; zero-terminated
                RBRA    _SS_DEFAULT, Z          ; none (cannot happen): guard
                MOVE    @R2++, R4
                ADD     R1, R3
                CMP     0, @R3                  ; this one selected?
                RBRA    _SS_V_MIX, Z            ; no: next

                ; find the selected volume line in the same way as
                ; OPTM_CB_SHOW, so that both forms show the same percentage
                MOVE    M2M$RAMROM_DATA, R8     ; R8: group word of the opener
                ADD     R9, R8
                MOVE    R10, R9                 ; R9: end-of-menu sentinel
                MOVE    R1, R10                 ; R10: selected-state array
                MOVE    M2M$RAMROM_DATA, R11    ; R11: groups array base
                RSUB    OPTM_SUMM_SCAN, 1       ; destroys R10..R12
                RBRA    _SS_DEFAULT, !C         ; not found: let the standard
                                                ; semantics report it
                MOVE    R8, R5                  ; R5: flat index of the volume
                SUB     M2M$RAMROM_DATA, R5     ; line

                ; build "80% Wide" in SS_VALUE, cut like above
                MOVE    SS_VALUE, R8            ; R8: destination cursor
                MOVE    SS_VALUE, R6            ; R6: write limit; the last word
                ADD     SS_VALUE_LEN, R6        ; is reserved for the terminator
                SUB     1, R6
                MOVE    R5, R9                  ; e.g. "80%"
                MOVE    R6, R10
                RSUB    _SS_APPEND_LABEL, 1
                CMP     R6, R8                  ; one space, if room is left
                RBRA    _SS_V_TAG, Z
                MOVE    0x0020, @R8
                ADD     1, R8
_SS_V_TAG       MOVE    R4, R9                  ; e.g. "Wide"
                MOVE    R6, R10
                RSUB    _SS_APPEND_STR, 1
                MOVE    0, @R8                  ; zero-terminate (R8 <= the limit)
                RBRA    _SS_SPLICE, 1           ; share the width-clamp tail

_SS_DEFAULT     XOR     R8, R8                  ; R8 = 0: use standard semantics

_SS_RET         DECRB
                MOVE    @SP++, R10              ; restore the contract registers
                MOVE    @SP++, R9
                RET

; Helper for SUBMENU_SUMMARY: append the label of a menu line without its
; leading spaces to a buffer, but never beyond the limit. No zero terminator.
; CAUTION: A backslash ends the label, because it starts the "\n" that
; separates the lines of OPTM_ITEMS.
; Input:  R8: destination cursor, R9: flat menu line index,
;        R10: destination limit (one past the last writable word)
; Output: R8: destination cursor advanced past the copied label (R8 <= R10)
;         R9..R12 are destroyed; R0..R7 are preserved
_SS_APPEND_LABEL INCRB
                MOVE    R8, R0                  ; R0: destination cursor
                MOVE    R9, R1                  ; R1: amount of segments to skip
                MOVE    R10, R4                 ; R4: destination limit
                MOVE    HEAP, R2                ; R2: walk ptr into OPTM_ITEMS,
                ADD     OPTM_IR_ITEMS, R2       ; the \n-separated items string
                MOVE    @R2, R2
_SS_AL_SEG      CMP     0, R1                   ; reached the wanted segment?
                RBRA    _SS_AL_TRIM, Z
                MOVE    R2, R8                  ; no: advance to the next "\n"
                MOVE    OPTM_NL, R9
                SYSCALL(strstr, 1)
                CMP     0, R10                  ; no separator (bad/short index)?
                RBRA    _SS_AL_DONE, Z          ; stop safely instead of deref-ing
                MOVE    R10, R2                 ; R10: ptr to the found "\n"
                ADD     2, R2                   ; skip the two \n characters
                SUB     1, R1
                RBRA    _SS_AL_SEG, 1
_SS_AL_TRIM     CMP     0x0020, @R2             ; skip leading spaces
                RBRA    _SS_AL_COPY, !Z
                ADD     1, R2
                RBRA    _SS_AL_TRIM, 1
_SS_AL_COPY     CMP     R4, R0                  ; destination buffer full?
                RBRA    _SS_AL_DONE, Z          ; yes: truncate, do not overflow
                MOVE    @R2, R3                 ; copy until "\n" (0x5C) or zero
                CMP     0x005C, R3
                RBRA    _SS_AL_DONE, Z
                CMP     0, R3
                RBRA    _SS_AL_DONE, Z
                MOVE    R3, @R0
                ADD     1, R0
                ADD     1, R2
                RBRA    _SS_AL_COPY, 1
_SS_AL_DONE     MOVE    R0, R8                  ; return the advanced dest cursor
                DECRB
                RET

; Helper for SUBMENU_SUMMARY: append a zero terminated string to a buffer, but
; never beyond the limit. No zero terminator.
; Input:  R8: destination cursor, R9: source string,
;        R10: destination limit (one past the last writable word)
; Output: R8: destination cursor advanced past the copied string (R8 <= R10)
;         R0..R7 and R9..R12 are preserved
_SS_APPEND_STR  INCRB
                MOVE    R8, R0                  ; R0: destination cursor
                MOVE    R9, R1                  ; R1: source pointer
                MOVE    R10, R2                 ; R2: destination limit
_SS_AS_COPY     CMP     R2, R0                  ; destination buffer full?
                RBRA    _SS_AS_DONE, Z          ; yes: truncate, do not overflow
                MOVE    @R1, R3                 ; copy until the zero terminator
                CMP     0, R3
                RBRA    _SS_AS_DONE, Z
                MOVE    R3, @R0
                ADD     1, R0
                ADD     1, R1
                RBRA    _SS_AS_COPY, 1
_SS_AS_DONE     MOVE    R0, R8                  ; return the advanced dest cursor
                DECRB
                RET

; ----------------------------------------------------------------------------
; Core specific callback functions: File browsing and disk image mounting
; ----------------------------------------------------------------------------

; FILTER_FILES callback function:
;
; Called by the file- and directory browser. Used to make sure that the 
; browser is only showing valid files and directories.
;
;
; Input:
;   R8: Name of the file in capital letters
;   R9: 0=file, 1=directory
;  R10: Context (CTX_* constants in sysdef.asm)
;  R11: Menu group id (see config.vhd) of the menu item that is responsible
;       for triggering FILTER_FILES
; Output:
;   R8: 0=do not filter file, i.e. show file
FILTER_FILES    INCRB
                MOVE    R9, R0
        
                CMP     1, R9                   ; do not filter directories
                RBRA    _FFILES_RET_0, Z

                ; Context: Mount virtual drive
                CMP     CTX_MOUNT_DISKIMG, R10
                RBRA    _FFILES_1, !Z

                ; .D64 for the 1541 and .D81 for the 1581 (no .G64, because
                ; the real GCR mode of the 1541 is not supported)
                MOVE    C64_DISKIMG_EXT, R1     ; R1: 0-terminated table of ext ptrs
_FFILES_DIMG    MOVE    @R1++, R9               ; R9: next extension (0 = end of table)
                RBRA    _FFILES_DOFLT, Z        ; end of table reached: filter it
                RSUB    M2M$CHK_EXT, 1          ; preserves R8/R9/R10 (and our R1)
                RBRA    _FFILES_RET_0, C        ; extension matched: do not filter it
                RBRA    _FFILES_DIMG, 1         ; try the next extension

_FFILES_DOFLT   MOVE    1, R8                   ; no match: filter it
                RBRA    _FFILES_RET, 1

                ; Context: Load cartridge ROM file
_FFILES_1       CMP     CTX_LOAD_ROM, R10
                RBRA    _FFILES_RET_0, !Z       ; do not filter in other CTXs

                ; menu item "PRG:<Load>"
                CMP     C64_OPTM_G_LOAD_PRG, R11
                RBRA    _FFILES_2, !Z
                MOVE    C64_PRGFILE, R9
                RBRA    _FFILES_3, 1

                ; menu item "CRT:<Load>"
_FFILES_2       CMP     C64_OPTM_G_MOUNT_CRT, R11
                RBRA    _FFILES_RET_0, !Z
                MOVE    C64_CRTFILE, R9

                ; does this file have the right file extension?
_FFILES_3       RSUB    M2M$CHK_EXT, 1
                RBRA    _FFILES_DOFLT, !C       ; no: filter it

_FFILES_RET_0   XOR     R8, R8                  ; do not filter

_FFILES_RET     MOVE    R0, R9
                DECRB
                RET

; PREP_LOAD_IMAGE callback function:
;
; Some images need to be parsed, for example to extract configuration data or
; to move the file read pointer to the start position of the actual data.
; Sanity checks ("is this a valid file") can also be implemented here.
; Last but not least: The mount system supports the concept of a 2-bit
; "image type". In case this is used at the core of your choice, make sure
; you return the correct image type.
;
; Do not call HANDLE_IO here: for a .prg or a .crt the Shell has just waited
; until no drive holds unsaved data, and this has to stay true until the C64
; is reset (see _HM_SDMOUNTED3 in HANDLE_MOUNTING, shell.asm).
;
; Input:
;   R8: File handle: You are allowed to modify the read pointer of the handle
;   R9: Context (CTX_* constants in sysdef.asm)
;  R10: Menu group id (see config.vhd) of the menu item that is responsible
;       for triggering PREP_LOAD_IMAGE
; Output:
;   R8: 0=OK, error code otherwise
;   R9: image type if R8=0, otherwise 0 or optional ptr to error msg string
PREP_LOAD_IMAGE INCRB

                ; Context CRT/ROM loading
                CMP     CTX_LOAD_ROM, R9
                RBRA    _PREP_LI_START, !Z      ; not load-rom: disk-image path below

                ; A .crt is copied into the SIMCRT area of the HyperRAM, next
                ; to the disk image of drive 8: reject a .crt that does not
                ; fit, LOAD_IMAGE would overwrite the disk image with it.
                ; make_rom.sh takes C64_CRT_MAX_SIZE_HI/LO from the HyperRAM
                ; map in globals.vhd. .prg files are not checked.
                CMP     C64_OPTM_G_MOUNT_CRT, R10
                RBRA    _PREP_LI_ROM_OK, !Z     ; not a .crt: accept (no size check)

                MOVE    R8, R0
                MOVE    R0, R1
                ADD     FAT32$FDH_SIZE_LO, R0
                MOVE    @R0, R0                 ; R0: file size low word
                ADD     FAT32$FDH_SIZE_HI, R1
                MOVE    @R1, R1                 ; R1: file size high word

                CMP     C64_CRT_MAX_SIZE_HI, R1 ; CMP X,Y: N <=> Y<X, Z <=> Y==X
                RBRA    _PREP_LI_ROM_OK, N      ; hi < max-hi  -> well under the limit
                RBRA    _PREP_LI_CRT_BIG, !Z    ; hi > max-hi  -> too big
                CMP     C64_CRT_MAX_SIZE_LO, R0 ; hi == max-hi: check the low word
                RBRA    _PREP_LI_ROM_OK, N      ; lo < max-lo  -> OK
                RBRA    _PREP_LI_ROM_OK, Z      ; lo == max-lo -> OK (exactly the limit)

_PREP_LI_CRT_BIG MOVE   1, R8                   ; lo > max-lo  -> too big
                MOVE    WRN_CRT_TOO_BIG, R9
                RBRA    _PREP_LI_RET, 1

_PREP_LI_ROM_OK XOR     R8, R8
                XOR     R9, R9
                RBRA    _PREP_LI_RET, 1

                ; Context is disk image loading: We check for valid disk
                ; image sizes as defined in D64_STDSIZE_L and D64_STDSIZE_H
_PREP_LI_START  MOVE    R8, R0
                MOVE    R0, R1

                ADD     FAT32$FDH_SIZE_LO, R0
                MOVE    @R0, R0                 ; R0: low word of file size
                ADD     FAT32$FDH_SIZE_HI, R1
                MOVE    @R1, R1                 ; R1: high word of file size

                ; check if the D64 filesize equals one of the valid variants
                MOVE    D64_VARIANT_CNT, R2     ; R2: amount of valid variants
                MOVE    D64_STDSIZE_L, R3       ; R3: table of valid lo words
                MOVE    D64_STDSIZE_H, R4       ; R4: table of valid hi words

_PREP_LI_CMP    MOVE    @R3++, R5               ; R5: valid lo word
                MOVE    @R4++, R6               ; R6: valid hi word

                CMP     R5, R0                  ; lo word equals table entry?
                RBRA    _PREP_LI_NEXT, !Z       ; no: check next variant
                CMP     R6, R1                  ; hi word equals table entry?
                RBRA    _PREP_LI_OK, Z          ; yes: correct filesize

_PREP_LI_NEXT   SUB     1, R2                   ; next variant
                RBRA    _PREP_LI_CMP, !Z

                ; not a D64: a D81 has exactly 819200 bytes = 0x000C8000.
                ; A D81 with error info (822400 bytes) would give the 1581
                ; a wrong geometry, so we do not accept it.
                CMP     0x8000, R0              ; D81: low word matches?
                RBRA    _PREP_LI_WRONG, !Z      ; no: wrong size
                CMP     0x000C, R1              ; D81: high word matches?
                RBRA    _PREP_LI_WRONG, !Z      ; no: wrong size
                XOR     R8, R8                  ; no errors
                MOVE    C64_IMGTYPE_D81, R9     ; image type: D81 (1581)
                RBRA    _PREP_LI_RET, 1

                ; filesize wrong (neither a valid D64 nor a valid D81)
_PREP_LI_WRONG  MOVE    1, R8                   ; R8: error code
                MOVE    WRN_WRONG_IMG, R9       ; R9: error message (names D64 + D81)
                RBRA    _PREP_LI_RET, 1

                ; filesize correct (valid D64)
_PREP_LI_OK     XOR     R8, R8                  ; no errors
                MOVE    C64_IMGTYPE_D64, R9     ; image type: D64 (1541)

_PREP_LI_RET    DECRB
                RET

; UNLOAD_CRTROM callback function:
;
; Called by the Shell when the user presses Space on the menu line of a
; manually loadable CRT/ROM that is loaded (HANDLE_MOUNTING in shell.asm).
; The core decides what Space means there, and if it unloads, it does so
; itself with CRTROM_M_UNLD (crts-and-roms.asm), because only the core knows
; the side effects, such as a reset.
;
; C64: Space on "CRT:" unloads the .crt, as if the user pulled the cartridge
; out (GitHub issue #153). With "Simulate cartridge" the C64 is held in reset
; meanwhile and restarts without the cartridge. With "Use hardware slot" the
; C64 does not see the .crt anyway and keeps running. Space on "PRG:" opens
; the file browser like Return.
; Details: doc/developers/simulated-cartridges.md,
; section "Unloading with Space"
;
; Input:  R8: CRT/ROM id (the first OPTM_G_LOAD_ROM line in config.vhd is 0)
; Output: Carry=1: Space is handled; the Shell then shows the load status on
;                  the menu line and redraws the menu
;         Carry=0: Space works like Return (file browser)
;         R8, R9: unchanged
UNLOAD_CRTROM   INCRB

                MOVE    R8, R0                  ; R0: CRT/ROM id
                MOVE    R9, R1                  ; R1: save R9
                XOR     R4, R4                  ; R4: 1 = Space is handled

                ; only the .crt can be unloaded
                MOVE    C64_OPTM_G_MOUNT_CRT, R8
                RSUB    CRTROM_G_ID, 1          ; R8: CRT/ROM id of the .crt
                RBRA    _UNLD_RET, !C
                CMP     R0, R8
                RBRA    _UNLD_RET, !Z
                MOVE    1, R4

                ; "Use hardware slot": just unload, no reset
                MOVE    C64_OSM_SIM_CRT, R8
                RSUB    M2M$GET_SETTING, 1      ; R9=1: simulate cartridge
                CMP     1, R9
                RBRA    _UNLD_SIM, Z
                MOVE    R0, R8
                RSUB    CRTROM_M_UNLD, 1
                RBRA    _UNLD_RET, 1

                ; "Simulate cartridge": assert the reset, unload, and let
                ; RESET_CORE release it. So the C64 never runs while the
                ; cartridge disappears, and the reset puts cartridge.vhd back
                ; into its neutral state.
                ;
                ; main.vhd ignores the reset while a virtual drive has unsaved
                ; data (prevent_reset). Then release the reset again and
                ; ignore Space until the drive is done with <Saving>. We check
                ; after asserting the reset: drives in reset cannot start a
                ; new write, so a clean result stays clean.
_UNLD_SIM       MOVE    M2M$CSR, R2
                OR      M2M$CSR_RESET, @R2      ; assert soft reset
                RSUB    VD_ACTIVE, 1            ; R8: amount of vdrives
                RBRA    _UNLD_RESET, !C
                MOVE    R8, R5                  ; R5: amount of vdrives
                XOR     R3, R3                  ; R3: vdrive (not R8, it is
_UNLD_DIRTY     MOVE    R3, R8                  ; overwritten by VD_DRV_READ)
                MOVE    VD_CACHE_DIRTY, R9
                RSUB    VD_DRV_READ, 1          ; R8=1: unsaved data
                CMP     0, R8
                RBRA    _UNLD_KEEP, !Z          ; dirty: ignore Space
                ADD     1, R3
                CMP     R5, R3
                RBRA    _UNLD_DIRTY, !Z

_UNLD_RESET     MOVE    R0, R8
                RSUB    CRTROM_M_UNLD, 1        ; waits for the idle parser
                RSUB    RESET_CORE, 1           ; keep and release the reset
                RBRA    _UNLD_RET, 1

_UNLD_KEEP      AND     M2M$CSR_UN_RESET, @R2   ; release the reset

_UNLD_RET       MOVE    R0, R8                  ; restore R8, R9
                MOVE    R1, R9
                AND     0xFFFB, SR              ; Carry := R4
                CMP     0, R4
                RBRA    _UNLD_RET_C0, Z
                OR      0x0004, SR
_UNLD_RET_C0    DECRB
                RET

; ----------------------------------------------------------------------------
; Core specific callback functions: Custom tasks
; ----------------------------------------------------------------------------

; PREP_START callback function:
;
; Called once at the start of the Shell, after the settings and the ROMs have
; been loaded. RP_SYSTEM_START (gencfg.asm) has already released the reset,
; so the core is running. Keyboard and joysticks are connected to the core
; right after this callback (START_CONNECT in shell.asm).
;
; Input: None
; Output:
;   R8: 0=OK, else pointer to string with error message
;   R9: 0=OK, else error code
PREP_START      INCRB

                ; Apply the HDMI filter of the config file
                RSUB    LOAD_HDMI_FILTER, 1

                ; ------------------------------------------------------------
                ; JiffyDOS check plus status report on the serial console
                ; ------------------------------------------------------------
                ; JiffyDOS needs the C64 Kernal jd-c64.bin and at least one of
                ; the drive ROMs jd-c1541.bin and jd-c1581.bin. All three are
                ; optional ROMs (C_CRTROMS_AUTO in globals.vhd), and
                ; CRTROM_AUT_LDF[i] is 1 if ROM i was loaded:
                ;   [0] = jd-c64    [1] = jd-c1541    [2] = jd-c1581
                ;
                ; If jd-c64 or both drive ROMs are missing, we switch the menu
                ; to the standard Kernal. The drive ROM select follows at
                ; once, but the C64 already runs and fpga64_buslogic.vhd takes
                ; a new Kernal only during a reset, so the C64 keeps the
                ; custom Kernal until the next reset. A single missing drive
                ; ROM is fine: that drive runs its standard DOS.
                ; M2M$SET_SETTING does not write the config file, so the file
                ; keeps JiffyDOS as long as the user saves no other change.
                MOVE    C64_OSM_KERNAL_JIFFY, R8
                RSUB    M2M$GET_SETTING, 1      ; is JiffyDOS the selected Kernal?
                CMP     1, R9
                RBRA    PREP_START_R, !Z        ; no -> nothing to gate, stay silent

                MOVE    JDS_HEADER, R8          ; "JiffyDOS status:"
                SYSCALL(puts, 1)

                ; C64 Kernal component line plus the jd-c64 gate
                MOVE    CRTROM_AUT_LDF, R0      ; R0 -> CRTROM_AUT_LDF base
                MOVE    JDS_L_C64, R8           ; label "  C64 Kernal: "
                MOVE    @R0, R9                 ; R9 = LDF[0] (jd-c64)
                MOVE    JDS_F_C64, R10          ; basename "c64"
                RSUB    _JD_RPT_LINE, 1
                CMP     0, @R0                  ; jd-c64 loaded?
                RBRA    _JD_HAVE_C64, !Z        ; yes -> report the drive ROMs
                MOVE    JDS_R_NOC64, R8         ; no -> reason "no JiffyDOS C64 Kernal"
                RBRA    _JD_REVERT, 1

                ; 1541 component line (R1 keeps LDF[1] for the drive gate below)
_JD_HAVE_C64    MOVE    CRTROM_AUT_LDF, R0
                ADD     1, R0                   ; R0 -> LDF[1] (jd-c1541)
                MOVE    JDS_L_1541, R8          ; label "  1541 DOS  : "
                MOVE    @R0, R9                 ; R9 = LDF[1]
                MOVE    JDS_F_1541, R10         ; basename "c1541"
                RSUB    _JD_RPT_LINE, 1
                MOVE    @R0, R1                 ; R1 = LDF[1]

                ; 1581 component line (accumulate LDF[2] into R1)
                MOVE    CRTROM_AUT_LDF, R0
                ADD     2, R0                   ; R0 -> LDF[2] (jd-c1581)
                MOVE    JDS_L_1581, R8          ; label "  1581 DOS  : "
                MOVE    @R0, R9                 ; R9 = LDF[2]
                MOVE    JDS_F_1581, R10         ; basename "c1581"
                RSUB    _JD_RPT_LINE, 1
                ADD     @R0, R1                 ; R1 = LDF[1] + LDF[2]

                CMP     0, R1                   ; at least one drive ROM present?
                RBRA    _JD_NODRV, Z            ; none -> revert (no drive benefit)
                MOVE    JDS_V_ACTIVE, R8        ; "  -> JiffyDOS active"
                SYSCALL(puts, 1)
                RBRA    PREP_START_R, 1

_JD_NODRV       MOVE    JDS_R_NODRV, R8         ; reason "no drive ROM"

                ; say why, then switch from JiffyDOS to the standard Kernal
_JD_REVERT      MOVE    R8, R0                  ; R0 = reason string
                MOVE    JDS_V_DIS_PRE, R8       ; "  -> JiffyDOS disabled ("
                SYSCALL(puts, 1)
                MOVE    R0, R8                  ; reason
                SYSCALL(puts, 1)
                MOVE    JDS_V_DIS_SUF, R8       ; "), using standard Kernal"
                SYSCALL(puts, 1)
                MOVE    C64_OSM_KERNAL_JIFFY, R8
                XOR     R9, R9
                RSUB    M2M$SET_SETTING, 1      ; clear the JiffyDOS bit
                MOVE    C64_OSM_KERNAL_STD, R8
                MOVE    1, R9
                RSUB    M2M$SET_SETTING, 1      ; set the Standard bit

PREP_START_R    XOR     R8, R8
                XOR     R9, R9

                DECRB
                RET

; Helper for PREP_START: print one line of the JiffyDOS status report. The
; three lines share their pieces of text, which saves ROM.
;
; Input:  R8  = label string, e.g. "  C64 Kernal: "
;         R9  = load flag (0 = ROM not loaded, else loaded)
;         R10 = ROM file basename ("c64" / "c1541" / "c1581"); printed only when
;               R9 = 0, spliced between "standard (jd-" and ".bin not found)"
; Output: none; R0..R7 and R9..R12 preserved (R8 is clobbered)
_JD_RPT_LINE    INCRB
                MOVE    R9, R0                  ; R0 = load flag
                MOVE    R10, R1                 ; R1 = file basename
                SYSCALL(puts, 1)                ; R8 is the label: print it
                CMP     0, R0                   ; ROM loaded?
                RBRA    _JD_RPT_STD, Z          ; no -> "standard (jd-<name>...)"
                MOVE    JDS_V_JIFFY, R8         ; "JiffyDOS"
                SYSCALL(puts, 1)
                RBRA    _JD_RPT_RET, 1
_JD_RPT_STD     MOVE    JDS_STD_PRE, R8         ; "standard (jd-"
                SYSCALL(puts, 1)
                MOVE    R1, R8                  ; "c64" / "c1541" / "c1581"
                SYSCALL(puts, 1)
                MOVE    JDS_STD_SUF, R8         ; ".bin not found)"
                SYSCALL(puts, 1)
_JD_RPT_RET     DECRB
                RET

; RESET_CORE helper: soft reset of the C64
;
; main.vhd needs a soft reset of at least 32 cycles of the core clock. A bare
; OR/AND pair would only be a few QNICE cycles wide, so the delay loop widens
; the pulse to more than 64 cycles of the core clock.
;
; For the C64 it is the same soft reset as a short press of the reset button
; (but HyperRAM and HDMI are not touched): a loaded cartridge stays and starts
; again. To get rid of a cartridge, unload it with Space on the CRT line
; (UNLOAD_CRTROM). Holding the reset button for 1.5 s ends it as well, unless
; the core remembers the cartridge and loads it again when it starts.
; Details: doc/developers/clocks-and-resets.md,
; section "Resets from the Shell"
;
; Input:  none
; Output: none (callers do their own R8/R9 = 0/0 if needed)
RESET_CORE      INCRB
                MOVE    M2M$CSR, R0
                OR      M2M$CSR_RESET, @R0      ; assert soft reset
                MOVE    64, R1                  ; widen pulse to >=32 main_clk
_RC_DELAY       SUB     1, R1                   ; cycles after the 2-FF CDC
                RBRA    _RC_DELAY, !Z
                AND     M2M$CSR_UN_RESET, @R0   ; release soft reset
                DECRB
                RET

; HANDLE_CORE_IO callback function:
;
; Called by HANDLE_IO (shell.asm) in every pass of the main loop and of every
; loop that waits for something, so it has to return quickly. The contract
; is at the call in HANDLE_IO.
;
; The C64 core uses it for the status line of the internal 1581 in the main
; menu: "8:Internal 1581" becomes "8:Internal 1581 Reading" and so on while
; the menu is open.
; Details: doc/developers/menu.md,
; section "Lines that change while the menu is open"
;
; Input/Output: none; all registers are preserved
HANDLE_CORE_IO  SYSCALL(enter, 1)

                ; Nothing to do unless the main menu is visible. Invalidate
                ; the state, so that the line is painted when it shows again.
                MOVE    OPTM_FOREGROUND, R0
                CMP     0, @R0                  ; options menu owns surface?
                RBRA    _HCIO_1581_HIDE, Z
                MOVE    OPTM_MENULEVEL, R0
                CMP     0, @R0                  ; physical-drive line visible?
                RBRA    _HCIO_1581_HIDE, !Z

                ; Which drive is the internal 1581, if any? Drive 8 or 9,
                ; never both (GitHub issue #93, see _OSM_PRE_STEAL). The
                ; selection on the heap is cheaper to read than M2M$CFM_DATA.
                ; R6: labels of the drive, R7: flat index of its status line
                MOVE    OPTM_DATA, R0
                MOVE    @R0, R0
                ADD     OPTM_IR_STDSEL, R0
                MOVE    @R0, R0                 ; R0: selected-state array
                MOVE    P1581_OSM_STR8, R6      ; assume drive 8 first
                MOVE    C64_OSM_DRV8_1581_LN, R7
                MOVE    R0, R1
                ADD     C64_OSM_DRV8_1581, R1
                CMP     0, @R1                  ; drive 8 in 1581 mode?
                RBRA    _HCIO_1581_DRV, !Z      ; yes
                MOVE    P1581_OSM_STR9, R6      ; no: try drive 9
                MOVE    C64_OSM_DRV9_1581_LN, R7
                MOVE    R0, R1
                ADD     C64_OSM_DRV9_1581, R1
                CMP     0, @R1                  ; drive 9 in 1581 mode?
                RBRA    _HCIO_1581_OFF, Z       ; neither: nothing to show

                ; The 1581 moved to the other drive: paint its line at once
_HCIO_1581_DRV  MOVE    P1581_OSM_LDRV, R0
                CMP     @R0, R7                 ; same line as last time?
                RBRA    _HCIO_1581_TMR, Z
                MOVE    R7, @R0
                MOVE    P1581_OSM_LAST, R0
                MOVE    P1581_OS_INVALID, @R0

                ; IO$CYC_MID counts with about 763 Hz: poll at every eighth
                ; count, about 95 Hz. An invalid state is painted at once.
_HCIO_1581_TMR  MOVE    P1581_OSM_LAST, R0
                CMP     P1581_OS_INVALID, @R0
                RBRA    _HCIO_1581_POLL, Z
                MOVE    IO$CYC_MID, R0
                MOVE    @R0, R1
                MOVE    P1581_OSM_TICK, R0
                CMP     @R0, R1
                RBRA    _HCIO_1581_RET, Z       ; same 1.3 ms timer slice
                MOVE    R1, @R0
                AND     P1581_OSM_POLL_MASK, R1
                RBRA    _HCIO_1581_RET, !Z

_HCIO_1581_POLL MOVE    IO$CYC_MID, R0
                MOVE    @R0, R1
                MOVE    P1581_OSM_TICK, R0
                MOVE    R1, @R0

                ; read two words of the diagnostic device and classify them
                MOVE    M2M$RAMROM_DEV, R0
                MOVE    P1581_DIAG_DEV, @R0
                MOVE    M2M$RAMROM_4KWIN, R0
                MOVE    0, @R0
                MOVE    M2M$RAMROM_DATA, R0
                ADD     P1581_RM_CTRL, R0
                MOVE    @R0, R8
                MOVE    M2M$RAMROM_DATA, R0
                ADD     P1581_RM_IMGBSY, R0
                MOVE    @R0, R9
                RSUB    P1581_CLASSIFY, 1
                RBRA    _HCIO_1581_UPDATE, 1

                ; Neither drive is the internal 1581, so both status lines
                ; are hidden. Invalidate the state: the heap copy of a line
                ; can still hold an old label for the next time.
_HCIO_1581_OFF  MOVE    P1581_OSM_LAST, R0
                MOVE    P1581_OS_INVALID, @R0
                MOVE    P1581_OSM_LDRV, R0
                MOVE    0, @R0
                RBRA    _HCIO_1581_RET, 1

_HCIO_1581_UPDATE
                MOVE    P1581_OSM_LAST, R0
                CMP     @R0, R8                 ; coarse state unchanged?
                RBRA    _HCIO_1581_RET, Z
                MOVE    R8, @R0
                ADD     R8, R6                  ; R6: per-drive string table
                MOVE    @R6, R10                ; R10: fixed-width label

                ; paint only the label behind the selection mark, without a
                ; redraw of the menu (nothing is painted while it is hidden)
                MOVE    R7, R8                  ; flat index of the status line
                MOVE    1, R9                   ; skip selection marker
                MOVE    P1581_OSM_LABEL_LEN, R11
                RSUB    OPTM_LIVE_TEXT, 1
                RBRA    _HCIO_1581_RET, 1

_HCIO_1581_HIDE MOVE    P1581_OSM_LAST, R0
                CMP     P1581_OS_INVALID, @R0
                RBRA    _HCIO_1581_RET, Z
                MOVE    P1581_OS_INVALID, @R0

_HCIO_1581_RET
                SYSCALL(leave, 1)
                RET

; Initialize state used by HANDLE_CORE_IO before START_SHELL reaches any wait
; loop that polls HANDLE_IO.
P1581_OSM_INIT  INCRB
                MOVE    P1581_OSM_LAST, R0
                MOVE    P1581_OS_INVALID, @R0
                MOVE    P1581_OSM_LDRV, R0
                MOVE    0, @R0
                MOVE    P1581_OSM_TICK, R0
                MOVE    IO$CYC_MID, R1
                MOVE    @R1, R2
                MOVE    R2, @R0
                DECRB
                RET

; OSM_SEL_POST callback function:
;
; Called each time the user selects something in the on-screen-menu (OSM),
; and while the OSM is still visible. This means, that this callback function
; is called on each press of one of the valid selection keys with the
; exception that pressing a selection key while hovering over a submenu entry
; or exit point does not call this function. All the functionality and
; semantics associated with a certain menu item is already handled by the
; framework when OSM_SEL_POST is called, so you are not able to change the
; basic semantics but you are able to add core specific additional
; "intelligent" semantics and behaviors.
;
; Input:
;   R8: selected menu group (as defined in config.vhd)
;   R9: selected item within menu group
;       in case of single selected items: 0=not selected, 1=selected
;   R10: OPTM_KEY_SELECT (by default means "Return") or
;        OPTM_KEY_SELALT (by default means "Space")
; Output:
;   R8: 0=OK, else pointer to string with error message
;   R9: 0=OK, else error code
OSM_SEL_POST    INCRB

                ; the switches of the remembered files (GitHub issue #32)
                RSUB    RMB_C64_POST, 1

                ; New HDMI filter: load its tables into ascal. No reset, the
                ; C64 keeps running.
                CMP     C64_OPTM_G_HDMI_FILTER, R8
                RBRA    _OSM_SP_FILTER, Z

                ; These settings need a soft reset of the C64 (RESET_CORE):
                ; Kernal, Expansion Port mode, simulated REU, RR-Net.
                ; WARN_PRE (warnings_c64.asm) has the same list.
                CMP     C64_OPTM_G_KERNAL_MODES, R8
                RBRA    _OSM_SP_RESET, Z
                CMP     C64_OPTM_G_EXP_PORT, R8
                RBRA    _OSM_SP_RESET, Z
                CMP     C64_OPTM_G_REU, R8
                RBRA    _OSM_SP_RESET, Z
                CMP     C64_OPTM_G_SIM_RRNET, R8
                RBRA    _OSM_SP_RESET, Z
                RBRA    _OSM_SEL_POST_R, 1

_OSM_SP_FILTER  RSUB    LOAD_HDMI_FILTER, 1
                RBRA    _OSM_SEL_POST_R, 1

_OSM_SP_RESET   RSUB    RESET_CORE, 1

_OSM_SEL_POST_R XOR     R8, R8
                XOR     R9, R9

                DECRB
                RET

; The diagnostic device of the internal 1581 (C_DEV_C64_PHYS1581 in
; globals.vhd, physical_1581_diag.vhd). The Shell reads two of its words for
; the status line (HANDLE_CORE_IO) and for the gate of the drive modes
; (_OSM_PRE_MODE):
;
;   RM_CTRL_STATE  The mechanism works while a bit of P1581_BUSY_MASK is set:
;                  bits 15..12 read phase, or a write code with bit 15 set
;                  (bit 14: Write Track, i.e. format), bits 11..10 step
;                  phase, bit 3 motor. All of them are 0 while no drive is the
;                  internal 1581.
;   RM_IMG_DRIVE   Bit 0: drive 8, bit 1: drive 9 is busy as an image drive
;                  (its LED) or holds unsaved data.
;
; Details: doc/developers/1581-diagnostics.md, section "Register map"

P1581_DIAG_DEV       .EQU 0x0108                ; C_DEV_C64_PHYS1581
P1581_RM_CTRL        .EQU 0x0004                ; RM_CTRL_STATE word offset
P1581_BUSY_MASK      .EQU 0xFC08                ; write | read | step | motor
P1581_RM_IMGBSY      .EQU 0x0028                ; RM_IMG_DRIVE word offset
P1581_IMGBSY_D8      .EQU 0x0001                ; image drive 8 busy or dirty
P1581_IMGBSY_D9      .EQU 0x0002                ; image drive 9 busy or dirty
P1581_IMGBSY_ANY     .EQU 0x0003                ; any image drive busy or dirty

P1581_OS_IDLE        .EQU 0
P1581_OS_MOTOR       .EQU 1
P1581_OS_HEAD        .EQU 2
P1581_OS_READING     .EQU 3
P1581_OS_BUSY        .EQU 4                     ; defensive image-side activity
P1581_OS_WRITING     .EQU 5                     ; Write Sector (diag map v8)
P1581_OS_FORMAT      .EQU 6                     ; Write Track (diag map v8)
P1581_OS_INVALID     .EQU 0xFFFF

P1581_OSM_POLL_MASK  .EQU 0x0007                ; 763 Hz / 8 = about 95 Hz
P1581_OSM_LABEL_LEN  .EQU 23                    ; characters after marker

; Classify the two words for the status line. The mechanism comes first, so
; that the label says what it does: write, read, step, motor, in this order.
;
; Input:  R8 = RM_CTRL_STATE, R9 = RM_IMG_DRIVE
; Output: R8 = P1581_OS_* state, R9 unchanged
P1581_CLASSIFY INCRB
                MOVE    R8, R0
                AND     0x8000, R0              ; write op active?
                RBRA    _P1581_C_WRITE, !Z
                MOVE    R8, R0
                AND     0xF000, R0              ; read FSM active?
                RBRA    _P1581_C_READ, !Z
                MOVE    R8, R0
                AND     0x0C00, R0              ; step FSM active?
                RBRA    _P1581_C_HEAD, !Z
                MOVE    R8, R0
                AND     0x0008, R0              ; motor on?
                RBRA    _P1581_C_MOTOR, !Z
                MOVE    R9, R0
                AND     P1581_IMGBSY_ANY, R0
                RBRA    _P1581_C_BUSY, !Z
                MOVE    P1581_OS_IDLE, R8
                RBRA    _P1581_C_RET, 1
_P1581_C_MOTOR MOVE    P1581_OS_MOTOR, R8
                RBRA    _P1581_C_RET, 1
_P1581_C_HEAD  MOVE    P1581_OS_HEAD, R8
                RBRA    _P1581_C_RET, 1
_P1581_C_READ  MOVE    P1581_OS_READING, R8
                RBRA    _P1581_C_RET, 1
_P1581_C_WRITE MOVE    R8, R0
                MOVE    P1581_OS_WRITING, R8
                AND     0x4000, R0              ; Write Track, i.e. format?
                RBRA    _P1581_C_RET, Z
                MOVE    P1581_OS_FORMAT, R8
                RBRA    _P1581_C_RET, 1
_P1581_C_BUSY  MOVE    P1581_OS_BUSY, R8
_P1581_C_RET   DECRB
                RET

; The labels of the status line, one table per drive, indexed by P1581_OS_*.
; Each label has 23 characters; the idle labels are the lines of config.vhd.
P1581_OSM_STR8
                .DW P1581_OSM8_IDLE, P1581_OSM8_MOTOR, P1581_OSM8_HEAD
                .DW P1581_OSM8_READING, P1581_OSM8_BUSY
                .DW P1581_OSM8_WRITING, P1581_OSM8_FORMAT
P1581_OSM_STR9
                .DW P1581_OSM9_IDLE, P1581_OSM9_MOTOR, P1581_OSM9_HEAD
                .DW P1581_OSM9_READING, P1581_OSM9_BUSY
                .DW P1581_OSM9_WRITING, P1581_OSM9_FORMAT

P1581_OSM8_IDLE    .ASCII_W "8:Internal 1581        "
P1581_OSM8_MOTOR   .ASCII_W "8:Internal 1581 Motor  "
P1581_OSM8_HEAD    .ASCII_W "8:Internal 1581 Head   "
P1581_OSM8_READING .ASCII_W "8:Internal 1581 Reading"
P1581_OSM8_BUSY    .ASCII_W "8:Internal 1581 Busy   "
P1581_OSM8_WRITING .ASCII_W "8:Internal 1581 Writing"
P1581_OSM8_FORMAT  .ASCII_W "8:Internal 1581 Format "
P1581_OSM9_IDLE    .ASCII_W "9:Internal 1581        "
P1581_OSM9_MOTOR   .ASCII_W "9:Internal 1581 Motor  "
P1581_OSM9_HEAD    .ASCII_W "9:Internal 1581 Head   "
P1581_OSM9_READING .ASCII_W "9:Internal 1581 Reading"
P1581_OSM9_BUSY    .ASCII_W "9:Internal 1581 Busy   "
P1581_OSM9_WRITING .ASCII_W "9:Internal 1581 Writing"
P1581_OSM9_FORMAT  .ASCII_W "9:Internal 1581 Format "

; OSM_SEL_PRE callback function:
;
; Identical to the OSM_SEL_POST callback function (see above) but it is being
; called before the functionality and semantics associated with a certain
; menu item has been handled by the framework.
;
; At this time the selection is already changed on the heap (OPTM_IR_STDSEL),
; but not yet in M2M$CFM_DATA: M2M$GET_SETTING returns the old state, and the
; core still sees it, too.
;
; Additional output: R8=OSM_SEL_CANCEL: cancel the selection. The framework
; restores the state from before the selection, redraws the menu (except in
; the invisible session of a keyboard shortcut) and does nothing else; in
; particular it does not call OSM_SEL_POST.
; Details: doc/developers/menu.md, section "The way of a key press"
OSM_SEL_PRE     INCRB

                ; Warning windows (GitHub issue #213) come first: nothing may
                ; change if the user leaves the window.
                RSUB    WARN_PRE, 1
                RBRA    _OSM_PRE_START, !C
                MOVE    OSM_SEL_CANCEL, R8
                XOR     R9, R9
                DECRB
                RET

_OSM_PRE_START
                ; Drive Settings: refuse to change the mode of a drive while
                ; it is busy (GitHub issues #90 and #93), see _OSM_PRE_MODE
                CMP     C64_OPTM_G_DRV8_MODE, R8
                RBRA    _OSM_PRE_MODE, Z
                CMP     C64_OPTM_G_DRV9_MODE, R8
                RBRA    _OSM_PRE_MODE, Z

                ; Automatically switch to "Simulate cartridge" if the user
                ; chooses to load a software cartridge. Coming from the
                ; hardware slot, also reset the C64: otherwise it would hang
                ; while the hardware slot disappears under it and the file
                ; browser is open. sw_cartridge_wrapper resets it once more
                ; when the .crt is loaded.
                CMP     C64_OPTM_G_MOUNT_CRT, R8
                RBRA    _OSM_SEL_PRE_R, !Z

                ; Space on a loaded .crt does not load but unload it (see
                ; UNLOAD_CRTROM), so the expansion port mode stays as it is
                CMP     OPTM_KEY_SELALT, R10    ; Space?
                RBRA    _OSM_PRE_SIMCRT, !Z     ; no
                RSUB    CRTROM_G_ID, 1          ; R8: CRT/ROM id of the .crt
                RBRA    _OSM_PRE_SIMCRT, !C
                MOVE    CRTROM_MAN_LDF, R0
                ADD     R8, R0
                CMP     1, @R0                  ; .crt loaded?
                RBRA    _OSM_SEL_PRE_R, Z       ; yes: Space unloads it

_OSM_PRE_SIMCRT MOVE    C64_OSM_SIM_CRT, R8
                RSUB    M2M$GET_SETTING, 1
                CMP     1, R9                   ; already in sim crt mode?
                RBRA    _OSM_SEL_PRE_R, Z       ; yes, then nothing to do
                MOVE    1, R9                   ; no, then set sim crt mode
                RSUB    M2M$FORCE_MENU, 1
                RSUB    RESET_CORE, 1           ; reset the C64
                RBRA    _OSM_SEL_PRE_R, 1       ; do not fall into _OSM_PRE_MODE

                ; Gate for the drive modes (R8: group, R9: new item). A drive
                ; that changes its mode while it reads or writes, or while it
                ; holds unsaved data, loses data. The core sees the new mode
                ; only after this callback, so if the drive is busy, we put
                ; the old item back with M2M$FORCE_MENU (screen, heap and
                ; M2M$CFM_DATA) and the core never sees the change.
                ; Details: doc/developers/drives.md,
                ; section "Switching a drive to the internal 1581"
_OSM_PRE_MODE   MOVE    R8, R7                  ; R7: the mode group id
                MOVE    R9, R4                  ; R4: the requested new item
                MOVE    C64_OSM_DRV8_IMG_MNT, R0 ; R0: first item of drive 8
                MOVE    P1581_IMGBSY_D8, R6      ; R6: busy bit of THIS drive
                CMP     C64_OPTM_G_DRV8_MODE, R7
                RBRA    _OSM_PRE_MODE0, Z
                MOVE    C64_OSM_DRV9_IMG_MNT, R0 ; first item of drive 9
                MOVE    P1581_IMGBSY_D9, R6

                ; Find the old item of the group: R1 = its flat index,
                ; R5 = its number (0..3). M2M$GET_SETTING still returns the
                ; old state.
_OSM_PRE_MODE0  MOVE    R0, R1
                XOR     R5, R5
_OSM_PRE_MODE1  MOVE    R1, R8
                RSUB    M2M$GET_SETTING, 1
                CMP     1, R9                    ; the old selected item?
                RBRA    _OSM_PRE_MODE2, Z        ; yes
                ADD     1, R1
                ADD     1, R5
                CMP     4, R5                    ; all four items scanned?
                RBRA    _OSM_PRE_MODE1, !Z
                RBRA    _OSM_SEL_PRE_R, 1        ; nothing selected: give up

                ; The gate looks at this drive only. Else the internal 1581
                ; of drive 9, whose DOS spins the motor after every reset,
                ; could block a harmless change of drive 8:
                ;  (a) the mechanism only counts for a change that enters or
                ;      leaves "Internal 1581" (item 2)
                ;  (b) the image side only counts with the bit of this drive
_OSM_PRE_MODE2  MOVE    M2M$RAMROM_DEV, R2
                MOVE    P1581_DIAG_DEV, @R2      ; select the diag device
                MOVE    M2M$RAMROM_4KWIN, R2
                MOVE    0, @R2                   ; 4k window 0

                CMP     2, R4                    ; entering Internal 1581?
                RBRA    _OSM_PRE_MODE3, Z        ; yes: physical gate applies
                CMP     2, R5                    ; leaving Internal 1581?
                RBRA    _OSM_PRE_MODE4, !Z       ; no: image gate only
_OSM_PRE_MODE3  MOVE    M2M$RAMROM_DATA, R2
                ADD     P1581_RM_CTRL, R2        ; -> RM_CTRL_STATE
                MOVE    @R2, R2                  ; R2: control-state word
                AND     P1581_BUSY_MASK, R2      ; write / read / step / motor?
                RBRA    _OSM_PRE_MODEB, !Z       ; physical drive busy: revert

_OSM_PRE_MODE4  MOVE    M2M$RAMROM_DATA, R2
                ADD     P1581_RM_IMGBSY, R2      ; -> RM_IMG_DRIVE
                MOVE    @R2, R2                  ; R2: per-drive busy word
                AND     R6, R2                   ; THIS drive busy or dirty?
                RBRA    _OSM_PRE_STEAL, Z        ; idle: allow the change

_OSM_PRE_MODEB  MOVE    R1, R8                   ; busy: force the old item back
                MOVE    1, R9
                RSUB    M2M$FORCE_MENU, 1
                RBRA    _OSM_SEL_PRE_R, 1

                ; The change is allowed. There is only one mechanism (GitHub
                ; issue #93): if the user selects "Internal 1581" for one
                ; drive while the other drive has it, switch the other drive
                ; to "Disk Image: If mounted" now, before the Shell writes the
                ; new selection. So the core never sees both drives as 1581.
_OSM_PRE_STEAL  CMP     2, R4                   ; "Internal 1581" selected?
                RBRA    _OSM_SEL_PRE_R, !Z      ; no: nothing to do
                MOVE    C64_OSM_DRV9_1581, R0   ; assume drive 8 changed:
                MOVE    C64_OSM_DRV9_IMG_MNT, R1 ; the other drive is 9
                CMP     C64_OPTM_G_DRV8_MODE, R7
                RBRA    _OSM_PRE_STEALB, Z
                MOVE    C64_OSM_DRV8_1581, R0   ; drive 9 changed:
                MOVE    C64_OSM_DRV8_IMG_MNT, R1 ; the other drive is 8
_OSM_PRE_STEALB MOVE    R0, R8                  ; other drive in 1581 mode?
                RSUB    M2M$GET_SETTING, 1
                CMP     1, R9
                RBRA    _OSM_SEL_PRE_R, !Z      ; no: nothing to do
                MOVE    R1, R8                  ; yes: -> Disk Image If mounted
                MOVE    1, R9
                RSUB    M2M$FORCE_MENU, 1
                RBRA    _OSM_SEL_PRE_R, 1

_OSM_SEL_PRE_R  XOR     R8, R8
                XOR     R9, R9

                DECRB
                RET

; ----------------------------------------------------------------------------
; Core specific callback functions: Custom messages
; ----------------------------------------------------------------------------

; CUSTOM_MSG callback function:
;
; Called in various situations where the Shell needs to output a message
; to the end user. The situations and contexts are described in sysdef.asm
;
; Input:
;   R8: Situation (CMSG_* constants in sysdef.asm)
;   R9: Context   (CTX_* constants in sysdef.asm)
; Output:
;   R8: 0=no custom message available, otherwise pointer to string

CUSTOM_MSG      INCRB
                MOVE    R8, R0
                XOR     R8, R8                  ; no custom message

                CMP     CMSG_BROWSENOTHING, R0  ; "no D64" situation?
                RBRA    _CUSTOM_MSG_RET, !Z     ; no: default custom message
                CMP     CTX_MOUNT_DISKIMG, R9   ; trying to mount a disk?
                RBRA    _CUSTOM_MSG_RET, !Z     ; no: default custom message
                MOVE    WRN_NO_D64, R8          ; yes: custom message

_CUSTOM_MSG_RET DECRB
                RET

; ----------------------------------------------------------------------------
; Core specific callback functions: Keyboard shortcuts (issue #142)
; ----------------------------------------------------------------------------

; The SC_KEY callback and its helpers live in their own file so that the
; testbed M2M/rom/tests/shortcuts_test.asm can include them
#include "shortcuts_c64.asm"

; ----------------------------------------------------------------------------
; Warning windows (issue #213): used by OSM_SEL_PRE
; ----------------------------------------------------------------------------

#include "warnings_c64.asm"

; ----------------------------------------------------------------------------
; Remembered files (issue #32): the slots of the C64, used by remember.asm
; ----------------------------------------------------------------------------

#include "remember_c64.asm"

; ----------------------------------------------------------------------------
; Core specific constants and strings
; ----------------------------------------------------------------------------

; auto-generated file that contains the menu indexes from mega65.vhd
#include "osm_const.asm"

; make_rom.sh stores the strings between the markers STRROM_BEGIN and
; STRROM_END in the string ROM instead of in the firmware ROM (see
; M2M/rom/strrom.asm). Their labels are handles and not pointers: Pass them
; only to SYSCALL(puts, 1), LOG_STR, SCR$PRINTSTR, SCR$PRINTSTRXY or FATAL, or
; return them to the Shell as the message of a callback function. Strings that
; are read by other code are located below the STRROM_END marker.
;STRROM_BEGIN

; Warning: We only support exact-size standard D64 and D81 images
WRN_WRONG_IMG   .ASCII_P "\n\nA D64 disk image must be exactly 174848\n"
                .ASCII_P "bytes (35 tracks) or 196608 bytes (40\n"
                .ASCII_P "tracks). A D81 must be exactly 819200 bytes\n"
                .ASCII_W "(error-info variants are not supported).\n"

; Warning: the .crt file is larger than the SIMCRT HyperRAM pool
WRN_CRT_TOO_BIG .ASCII_P "\n\nThis .crt file is too large: it does not\n"
                .ASCII_W "fit into the simulated cartridge memory.\n"

; Warning: Nothing to browse
WRN_NO_D64      .ASCII_P "This core uses D64 and D81 disk images.\n\n"
                .ASCII_P "Please copy at least one D64 or D81 file\n"
                .ASCII_P "to any sub-directory or to the root\n"
                .ASCII_P "directory of this SD card.\n\n"
                .ASCII_P "If you use a folder called /c64, then\n"
                .ASCII_P "the file browser will always start there.\n\n"
                .ASCII_P "You can use long file names and you can\n"
                .ASCII_P "also use nested sub-directories to nicely\n"
                .ASCII_P "order your collection of disk images.\n\n"
                .ASCII_W "Nothing to browse.\n\n"

; The pieces of the JiffyDOS status report that PREP_START prints on the
; serial console
JDS_HEADER      .ASCII_W "JiffyDOS status:\n"
JDS_L_C64       .ASCII_W "  C64 Kernal: "
JDS_L_1541      .ASCII_W "  1541 DOS  : "
JDS_L_1581      .ASCII_W "  1581 DOS  : "
JDS_V_JIFFY     .ASCII_W "JiffyDOS\n"
JDS_STD_PRE     .ASCII_W "standard (jd-"
JDS_STD_SUF     .ASCII_W ".bin not found)\n"
JDS_F_C64       .ASCII_W "c64"
JDS_F_1541      .ASCII_W "c1541"
JDS_F_1581      .ASCII_W "c1581"
JDS_V_ACTIVE    .ASCII_W "  -> JiffyDOS active\n"
JDS_V_DIS_PRE   .ASCII_W "  -> JiffyDOS disabled ("
JDS_R_NOC64     .ASCII_W "no JiffyDOS C64 Kernal"
JDS_R_NODRV     .ASCII_W "no drive ROM"
JDS_V_DIS_SUF   .ASCII_W "), using standard Kernal\n"

;STRROM_END

; On-screen "Kernal: %s" summary tags of SUBMENU_SUMMARY. The word JiffyDOS
; itself comes from the menu line. " Kernal: Jiffy 1541+1581" has 24
; characters and fits into the 25 columns of the menu, the long form would
; not.
SS_K_BOTH       .ASCII_W "Jiffy 1541+1581"
SS_KT_1541      .ASCII_W " 1541"
SS_KT_1581      .ASCII_W " 1581"

; On-screen "Volume: %s" summary of SUBMENU_SUMMARY: the menu lines of the
; four stereo SID setups (zero terminated: index 0 is the headline of the
; menu) and the tags of the Stereo Mix, as short as possible for 25 columns.
SS_V_SID        .DW     C64_OSM_STEREO_L6R6, C64_OSM_STEREO_L6R8
                .DW     C64_OSM_STEREO_L8R6, C64_OSM_STEREO_L8R8, 0
SS_V_MIX        .DW     C64_OSM_STEREO_MIX_FULL, SS_V_T_FULL
                .DW     C64_OSM_STEREO_MIX_WIDE, SS_V_T_WIDE
                .DW     C64_OSM_STEREO_MIX_NARROW, SS_V_T_NARROW
                .DW     C64_OSM_STEREO_MIX_MONO, SS_V_T_MONO, 0
SS_V_T_FULL     .ASCII_W "Stereo"
SS_V_T_WIDE     .ASCII_W "Wide"
SS_V_T_NARROW   .ASCII_W "Narrow"
SS_V_T_MONO     .ASCII_W "Mono"

; C64 specific file extensions (need to be upper case)
C64_IMGFILE_D64 .ASCII_W ".D64"
C64_IMGFILE_G64 .ASCII_W ".G64"
C64_IMGFILE_D81 .ASCII_W ".D81"
C64_CRTFILE     .ASCII_W ".CRT"
C64_PRGFILE     .ASCII_W ".PRG"

; The disk images that the file browser shows for a drive (zero terminated).
; No .G64: the real GCR mode of the 1541 is not supported.
C64_DISKIMG_EXT .DW     C64_IMGFILE_D64, C64_IMGFILE_D81, 0

; C64 disk image types
C64_IMGTYPE_D64 .EQU    0x0000  ; 1541 emulated GCR: D64
C64_IMGTYPE_G64 .EQU    0x0001  ; 1541 real GCR mode: G64, D64
C64_IMGTYPE_D81 .EQU    0x0002  ; 1581: D81

; We currently only support D64 images with 35 tracks (filesize 174,848 bytes)
; or 40 tracks (filesize 196,608 bytes).
; 174848 decimal = 0x0002AB00 hex
; 196608 decimal = 0x00030000 hex
D64_VARIANT_CNT .EQU    2
D64_STDSIZE_L   .DW     0xAB00, 0x0000
D64_STDSIZE_H   .DW     0x0002, 0x0003

; ----------------------------------------------------------------------------
; HDMI Filter dispatch
; ----------------------------------------------------------------------------

; LOAD_HDMI_FILTER: Apply the HDMI filter that is selected in the menu
;
; Called from PREP_START (start-up) and OSM_SEL_POST (the user selected a
; filter). HDMI_FLT_TABLE has one row per item of the menu group:
;
;   No Filter, Sharp Bilinear, Bicubic   built into ascal: only the mode
;   all others                           M2M$ASCAL_POLYPHASE plus a table of
;                                        coefficients for each direction in
;                                        the polyphase RAM of ascal
;
; A table is in the Shell ROM (M2M$LOAD_POLYPHASE or memcpy copy it) or in
; the video filter BRAM (_LHF_STREAM copies it). This needs ASCAL_USAGE =
; AUSE_CUSTOM in config.vhd: then the framework leaves M2M$ASCAL_MODE to us.
; Details: doc/developers/video.md, section "How the filters are loaded"
;
; Input:  None
; Output: R8 = 0, R9 = 0 on success
LOAD_HDMI_FILTER INCRB
                MOVE    HDMI_FLT_TABLE, R0
                MOVE    8, R1                   ; option count

_LHF_LOOP       MOVE    @R0++, R8               ; R8 = OSM bit for this option
                RSUB    M2M$GET_SETTING, 1
                CMP     1, R9                   ; selected?
                RBRA    _LHF_FOUND, Z           ; yes -> apply this row
                ADD     4, R0                   ; no -> skip MODE, H, V, HSRC
                SUB     1, R1
                RBRA    _LHF_LOOP, !Z

                ; no filter selected (should not happen): use Scanlines
                MOVE    M2M$ASCAL_MODE, R2
                MOVE    M2M$ASCAL_POLYPHASE, @R2
                MOVE    LANCZOS2_12,    R8
                MOVE    SCAN_BR_110_80, R9
                RSUB    M2M$LOAD_POLYPHASE, 1
                RBRA    _LHF_RET, 1

_LHF_FOUND      MOVE    @R0++, R3               ; R3 = ASCAL_MODE word
                MOVE    M2M$ASCAL_MODE, R2
                MOVE    R3, @R2                 ; write mode register
                MOVE    @R0++, R8               ; R8 = H label (0 = sentinel)
                MOVE    @R0++, R9               ; R9 = V label (0 = sentinel)
                MOVE    R9, R5                  ; R9 is reused below, keep V
                MOVE    @R0,   R4               ; R4 = HSRC (0 = H is in ROM)
                ; Check HSRC first: the H column of a BRAM row is 0, which
                ; looks like a native mode
                CMP     0, R4                   ; H in the video-filter BRAM?
                RBRA    _LHF_BRAM, !Z           ; yes -> stream it into ascal
                CMP     0, R8                   ; native-mode sentinel?
                RBRA    _LHF_RET, Z             ; yes -> done, no RAM write
                RBRA    _LHF_GO, 1              ; no -> H and V are ROM pointers

                ; H is in the video filter BRAM: copy it word by word. This
                ; only happens when the filter changes, and a buffer would
                ; cost 256 words of the scarce RAM of QNICE.
_LHF_BRAM       SUB     1, R4                   ; R4 = BRAM slot
                MOVE    R4, R8
                MOVE    M2M$ASCAL_PP_HORIZ, R9
                RSUB    _LHF_STREAM, 1          ; H half -> ascal
                CMP     C64_FLT_SAME, R5        ; V = the same blob as H?
                RBRA    _LHF_BRAM_V, !Z         ; no -> V is a ROM pointer
                MOVE    R4, R8                  ; yes -> stream the same slot
                MOVE    M2M$ASCAL_PP_VERT, R9
                RSUB    _LHF_STREAM, 1
                RBRA    _LHF_RET, 1

                ; V is in the Shell ROM (R0 is taken, R6 selects the device)
_LHF_BRAM_V     MOVE    M2M$RAMROM_DEV, R6
                MOVE    M2M$ASCAL_PPHASE, @R6
                MOVE    M2M$RAMROM_4KWIN, R6
                MOVE    0, @R6
                MOVE    R5, R8                  ; R8 = V pointer (Shell ROM)
                MOVE    M2M$RAMROM_DATA, R9
                ADD     M2M$ASCAL_PP_VERT, R9
                MOVE    ASCAL_FILTER_LEN, R10
                SYSCALL(memcpy, 1)
                RBRA    _LHF_RET, 1

_LHF_GO         RSUB    M2M$LOAD_POLYPHASE, 1

_LHF_RET        XOR     R8, R8
                XOR     R9, R9
                DECRB
                RET

; _LHF_STREAM: Copy one table of 256 words from the video filter BRAM
; (C_DEV_C64_VFILTERS) into the polyphase RAM of ascal.
;
; Only one device can be selected at a time, so the loop switches the device
; for every word. M2M$LOAD_POLYPHASE cannot do this: it needs a pointer into
; ordinary memory. Both devices use the 4k window 0, and slot n starts at
; n * 0x100 (CORE/vhdl/video_filters.vhd, make_rom.sh).
;
; Input:  R8 = BRAM slot (0 .. 2)
;         R9 = ascal offset (M2M$ASCAL_PP_HORIZ or M2M$ASCAL_PP_VERT)
; Output: -   (enter/leave preserve R8..R12 for the caller)
_LHF_STREAM     SYSCALL(enter, 1)

                MOVE    M2M$RAMROM_4KWIN, R0    ; both devices use window 0
                MOVE    0, @R0
                MOVE    M2M$RAMROM_DEV, R0      ; R0 = device select register

                MOVE    R8, R1                  ; R1 = source pointer
                SHL     8, R1                   ; slot * 0x100
                ADD     M2M$RAMROM_DATA, R1
                MOVE    M2M$RAMROM_DATA, R2     ; R2 = destination pointer
                ADD     R9, R2
                MOVE    ASCAL_FILTER_LEN, R3    ; R3 = words to go

_LHF_STRM_L     MOVE    VFILTERS_DEV, @R0       ; select the filter BRAM
                MOVE    @R1++, R5               ; read one coefficient
                MOVE    M2M$ASCAL_PPHASE, @R0   ; select the ascal polyphase RAM
                MOVE    R5, @R2++               ; write it
                SUB     1, R3
                RBRA    _LHF_STRM_L, !Z

                SYSCALL(leave, 1)
                RET

; One row per menu item, in the order of OPTM_ITEMS: menu bit, ascal mode,
; horizontal table (H), vertical table (V), where H is (HSRC, C64_FLT_*).
; The native modes have no tables: H and V are 0. M2M/video_filters/README.md
; describes the tables.
HDMI_FLT_TABLE  .DW C64_OSM_HDMI_FLT_NO_FILTER,     M2M$ASCAL_NEAREST,   0,                   0,                C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_SHARP,         M2M$ASCAL_SBILINEAR, 0,                   0,                C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_BICUBIC,       M2M$ASCAL_BICUBIC,   0,                   0,                C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_SMOOTH,        M2M$ASCAL_POLYPHASE, 0,                   C64_FLT_SAME,     C64_FLT_GS_SHARP
                .DW C64_OSM_HDMI_FLT_LANCZOS,       M2M$ASCAL_POLYPHASE, LANCZOS2_12,         LANCZOS2_12,      C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_SCANLINES,     M2M$ASCAL_POLYPHASE, LANCZOS2_12,         SCAN_BR_110_80,   C64_FLT_ROM

                ; As long as we are not supporting the full filter and
                ; post-processing chain of MiSTer: Both CRT rows use
                ; SCAN_BR_110_80 as V. The V tables of the MiSTer CRT filters
                ; need its gamma table and shadow mask, without them the
                ; picture gets much too dark. Composite and S-Video differ in
                ; their H table anyway.
                .DW C64_OSM_HDMI_FLT_CRT_SVIDEO,    M2M$ASCAL_POLYPHASE, 0,                   SCAN_BR_110_80,   C64_FLT_CRT_SVID
                .DW C64_OSM_HDMI_FLT_CRT_COMPOSITE, M2M$ASCAL_POLYPHASE, 0,                   SCAN_BR_110_80,   C64_FLT_CRT_COMP

; Where the H table is (HSRC). LANCZOS2_12 and SCAN_BR_110_80 are in the
; Shell ROM, because LOAD_ASCAL_FLT (M2M/rom/filters.asm) loads them at
; start-up. The three tables that only this core uses are in the video filter
; BRAM (CORE/vhdl/video_filters.vhd, filled by make_rom.sh), which saves 768
; words of Shell ROM. HSRC is the slot + 1, because 0 means "in memory".
C64_FLT_ROM         .EQU 0x0000     ; H column is a memory pointer (or 0 = native)
C64_FLT_GS_SHARP    .EQU 0x0001     ; BRAM slot 0: GS_Sharpness_050
C64_FLT_CRT_COMP    .EQU 0x0002     ; BRAM slot 1: CRT_Sim_Composite_H
C64_FLT_CRT_SVID    .EQU 0x0003     ; BRAM slot 2: CRT_Sim_SVideo_H
C64_FLT_SAME        .EQU 0xFFFF     ; V column: the same BRAM slot as H
VFILTERS_DEV        .EQU 0x010A     ; C_DEV_C64_VFILTERS in ../vhdl/globals.vhd

; This needs to be the last thing before the "Variables" sections starts
END_OF_ROM      .DW 0

; ----------------------------------------------------------------------------
; Variables: Need to be located in RAM
; ----------------------------------------------------------------------------

#ifdef RELEASE
                .ORG    0x8000                  ; RAM starts at 0x8000
#endif

; M2M shell variables
#include "../../M2M/rom/shell_vars.asm"
#include "../../M2M/rom/shortcuts_vars.asm"

; Remembered files (remember.asm): only in a release build, the firmware in
; RAM has no room for their buffers
#ifdef RELEASE
#include "../../M2M/rom/remember_vars.asm"
#endif

; Buffers of SUBMENU_SUMMARY. The menu draws the line right after the callback
; returns, so one set is enough.
SS_VALUE_LEN    .EQU 24                         ; capacity of SS_VALUE (words)
SS_LINE_LEN     .EQU 32                         ; capacity of SS_LINE (words)
SS_VALUE        .BLOCK SS_VALUE_LEN             ; built %s value, e.g. "PAL C128 2x"
SS_LINE         .BLOCK SS_LINE_LEN              ; full custom line "Model: PAL C128 2x"

; Status line of the internal 1581 (HANDLE_CORE_IO)
P1581_OSM_LAST  .BLOCK 1                        ; last displayed coarse state
P1581_OSM_TICK  .BLOCK 1                        ; last IO$CYC_MID value observed
P1581_OSM_LDRV  .BLOCK 1                        ; flat index of the line that
                                                ; was painted last (0 = none)

; Warning windows (warnings_c64.asm): 1=the user confirmed the warning REU_CRT
; since the core has been started, so loading a .crt does not show it again
WARN_REU_CRT_OK .BLOCK 1

; ----------------------------------------------------------------------------
; Heap and Stack: Need to be located in RAM after the variables
; ----------------------------------------------------------------------------

; The On-Screen-Menu uses the heap for several data structures. This heap
; is located before the main system heap in memory.
; You need to deduct MENU_HEAP_SIZE from the actual heap size below.
; Example: If your HEAP_SIZE would be 28437, then you write 28437-5824=22613
; instead, but when doing the sanity check calculations, you use 28437
;
; 5824 words comfortably fit the current menu: 339 items, 20 submenus and a
; 3556-character OPTM_ITEMS string give budget 1 = 22 + 3556 + 4*339 = 4934
; words (record, item string and four arrays of one word per item). Budget 2
; is (2 * VDRIVES_NUM + submenus + CRTROM_MAN_NUM) times the
; OSM width = 26 x 27 = 702 words, for the %s texts and the parking slots of
; the drives (see HELP_MENU). It grows with every submenu, not with the items.
; Peak use is 4934 + 702 = 5636, leaving 188 words of headroom; LOG_HEAP1 and
; LOG_HEAP2 show the numbers on the serial console. menu_test.py verify checks
; every number of this comment. Keep MENU_HEAP_SIZE as small as it safely can
; be: every word here is missing in the heap of the file browser.
;
; The OPTM_ITEMS string is read through a 4K window of config.vhd, so it must
; stay below 4096 characters (3556 now).
MENU_HEAP_SIZE  .EQU 5824

#ifndef RELEASE

; heap for storing the sorted structure of the current directory entries
; this needs to be the last variable before the monitor variables as it is
; only defined as "BLOCK 1" to avoid a large amount of null-values in
; the ROM file
HEAP_SIZE       .EQU 896                        ; 6720 - 5824 = 896
HEAP            .BLOCK 1

; in RELEASE mode: 22k of heap which leads to a better user experience
; when it comes to folders with a lot of files. The heap of the file browser
; ends at HEAP + 28437 = 0xF5C2. Every new variable moves HEAP up, so the
; total has to shrink by its size, or the general stack gets less room.
#else

HEAP_SIZE       .EQU 22613                      ; 28437 - 5824 = 22613
HEAP            .BLOCK 1
 
; The monitor variables use 22 words, round to 32 for being safe and subtract
; it from FF00 because this is at the moment the highest address that we
; can use as RAM: 0xFEE0
; The stack starts at 0xFEE0 (search var VAR$STACK_START in m2m-rom.lis to
; calculate the address). HEAP + 28437 + STACK_SIZE + 2 (START_SHELL pushes
; two words) must not be above 0xFEE0. HEAP is currently 0x86AD, so 28 words
; are left. stack_room_test.py checks this for both builds.
; Details: doc/developers/firmware.md, section "The general stack"

                .ORG    0xFEE0                  ; @TODO: automate calculation
#endif

; STACK_SIZE: the stack of the file browser plus the general stack, which gets
; STACK_SIZE - B_STACK_SIZE words. The deepest chain that we know opens a file
; whose name has 255 characters below OPTM_RUN, which reserves one word per
; menu line (339 lines today): 1162 words.
; B_STACK_SIZE: the stack of the file browser. Its deepest chain changes into a
; folder whose name has 255 characters: 807 words. If you are not using the
; Shell, then B_STACK_SIZE is not used.
; stack_room_test.py fails when fewer than 64 words are left in either stack.
STACK_SIZE      .EQU    2304
B_STACK_SIZE    .EQU    1024

#include "../../M2M/rom/main_vars.asm"
