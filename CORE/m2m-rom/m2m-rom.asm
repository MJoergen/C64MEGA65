; ****************************************************************************
; Commodore 64 for MEGA65 (C64MEGA65) QNICE ROM
;
; Main program that is used to build m2m-rom.rom by make-rom.sh.
; The ROM is loaded by qnice.vhd
;
; The execution starts at the label START_FIRMWARE.
;
; done by sy2002 in 2026 and licensed under GPL v3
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

#define RELEASE

; ----------------------------------------------------------------------------
; Firmware: M2M system
; ----------------------------------------------------------------------------

; main.asm is the mandatory, so always include it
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
;   The M2M$RAMROM window must show M2M$CFG_OPTM_GROUPS of M2M$CONFIG (the
;   caller OPTM_CB_SHOW in options.asm selects it right before the call): the
;   Volume branch walks the groups array through it via OPTM_SUMM_SCAN.
; Output:
;   R8: 0, if no custom SUBMENU_SUMMARY, else:
;       string pointer to completely new headline (do not modify/re-use R8)
;   R9, R10: unchanged
;
; Custom semantics for the "Model: %s" submenu (the one that contains the
; PAL/NTSC machine-mode group): on top of PAL or NTSC, also show the active
; turbo mode and turbo speed, so the user sees the speed-up at a glance without
; entering the submenu:
;
;   no turbo (Off) -> "Model: PAL"          (standard semantics: PAL or NTSC)
;   turbo active   -> "Model: PAL C128 2x"  (machine, turbo mode, turbo speed,
;                                            separated by a single space each)
;
; The Model submenu is recognized by its flat menu index C64_OSM_MODEL, and the
; live selection is read at the fixed indices C64_OSM_MACHINE_PAL / _NTSC,
; C64_OSM_TURBO_OFF / _C128 / _SMART and C64_OSM_TURBO_2X / _3X / _4X. These all
; come from osm_const.asm, which make_rom.sh regenerates from config.vhd plus
; mega65.vhd and which menu_test.py verifies, so reordering the menu cannot
; silently break this callback. Every other submenu returns R8 = 0 (standard
; semantics). The labels (PAL/NTSC/...) are read from the live OPTM_ITEMS so
; that renaming a menu item in config.vhd needs no change here either.
;
; Custom semantics for the "Kernal: %s submenu": Show "JiffyDOS <drive>", if
; either the 1541 or the 1581 JiffyDOS ROM is available and show
; "Jiffy 1541+1581" if both are available.
;
; Custom semantics for the "Volume: %s" submenu (issue #247): while one of the
; four stereo SID setups is selected, append a short tag of the Stereo Mix
; that is nested in the Volume submenu: "Volume: 80% Wide". The tags are
; Stereo (for Full Stereo), Wide, Narrow and Mono, because the full labels do
; not fit the 25-column OSM. A mono SID drives both channels with the same
; signal, so the Stereo Mix is inaudible then and the line keeps the standard
; semantics: "Volume: 80%".

SUBMENU_SUMMARY MOVE    R9, @--SP               ; save the contract registers
                MOVE    R10, @--SP              ; R9 / R10 across the helper and
                INCRB                           ; M2M$RPL_S calls below

                MOVE    R8, R0                  ; R0: original string (Model: %s)

                ; is this the "Model: %s" opener? its flat index == C64_OSM_MODEL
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
                ; build "<machine> <turbo mode> <turbo speed>" into SS_VALUE,
                ; bounded by SS_VALUE_LEN so an over-long (e.g. future-renamed)
                ; label can never overflow the buffer - it only truncates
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

                ; splice the value into the original " ... %s" string; this way
                ; the "Model: "/"Kernal: " prefix is kept in config.vhd, not
                ; hardcoded here. Shared by the Model and Kernal branches: the
                ; caller leaves the built value in SS_VALUE and the original
                ; opener string (with %s) in R0.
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

                ; "Kernal: %s" opener. R0 still holds the opener string and R9
                ; the flat index. When JiffyDOS is the live selection and jd-c64
                ; loaded, render which JiffyDOS drive ROMs are installed instead
                ; of the plain radio label; the tags reflect ROM provisioning
                ; (CRTROM_AUT_LDF), not the live engine (only the 1541 or the
                ; 1581 runs at a time) and not real external IEC drives.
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

                ; both drive ROMs -> compact "Jiffy 1541+1581" (fits the 25-col
                ; OSM, unlike the full "JiffyDOS 1541+1581")
                CMP     0, R3
                RBRA    _SS_K_NOT_BOTH, Z
                CMP     0, R4
                RBRA    _SS_K_NOT_BOTH, Z
                MOVE    SS_K_BOTH, R9           ; "Jiffy 1541+1581"
                MOVE    R6, R10
                RSUB    _SS_APPEND_STR, 1
                RBRA    _SS_K_DONE, 1

_SS_K_NOT_BOTH  MOVE    R3, R5                  ; neither drive ROM? (cannot
                ADD     R4, R5                  ; normally happen: boot gate would
                CMP     0, R5                   ; have reverted; guards a runtime
                RBRA    _SS_DEFAULT, Z          ; JiffyDOS pick with no drive ROM)

                ; exactly one drive ROM: reuse "JiffyDOS" from its menu line so
                ; the word itself costs no extra ROM, then append the drive tag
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

                ; "Volume: %s" opener (issue #247). R0 still holds the opener
                ; string, R9 the flat index and R10 the end-of-menu marker
                ; (both untouched so far)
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

                ; the selected volume line, found exactly like the standard
                ; semantics do it (OPTM_CB_SHOW in options.asm), so that both
                ; forms of the line always show the same percentage; the
                ; M2M$RAMROM window still shows the groups array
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

                ; build "<volume> <tag>" into SS_VALUE, bounded like above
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

; Helper for SUBMENU_SUMMARY: append the leading-space-trimmed label of one
; menu line to a destination buffer (no zero terminator is added). The copy is
; bounded by the destination limit, so it can never overflow the buffer.
; CAUTION: a label appended here must not contain a literal backslash (0x5C),
; because that is the first byte of the "\n" line separator in OPTM_ITEMS and is
; therefore treated here as end-of-label.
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

; Helper for SUBMENU_SUMMARY: append a zero-terminated literal string to a
; destination buffer (no terminator added). Bounded by the destination limit,
; so it can never overflow the buffer. Companion to _SS_APPEND_LABEL, which
; copies from an OPTM_ITEMS menu line; this one copies a plain string literal.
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

                ; does this file have a supported disk-image extension?
                ; (.D64 for the 1541, .D81 for the 1581 -- intentionally NOT .G64,
                ; see doc/path-to-d81.md section 12)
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

                ; A .crt cartridge is staged into the SIMCRT HyperRAM pool, which borders the
                ; D81 mount buffer (see C_HMAP_VD0 in globals.vhd). Reject an oversized .crt so
                ; it cannot stream past the pool into the disk-image staging area. .prg files
                ; and ROM images do not use that pool, so they pass through unchecked. The
                ; ceiling C64_CRT_MAX_SIZE_HI/LO is auto-generated by make_rom.sh from
                ; globals.vhd C_CRT_MAX_SIZE = (C_HMAP_VD0 - C_HMAP_CRT) * 8192, so it always
                ; tracks the HyperRAM map (no manual sync needed on a retune).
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

_PREP_LI_CRT_BIG MOVE   1, R8                   ; lo > 0x6000 -> .crt too big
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

                ; not a valid D64: is it a valid D81 (exactly 819200 bytes)?
                ; 819200 decimal = 0x000C8000 hex (lo word 0x8000, hi word 0x000C).
                ; Only this exact size is accepted -- error-info variants (e.g. 822400
                ; bytes) would feed the 1581 a wrong geometry, so they are rejected.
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
; C64 (GitHub issue #153): Space on "CRT:" unloads the .crt, the equivalent
; of pulling a cartridge out of the expansion port, and the menu line shows
; "<Load>" again. While "Simulate cartridge" is active, the C64 is held in
; reset during the unload and then restarts without the cartridge. While
; "Use hardware slot" is active, the C64 does not see the .crt: it is just
; unloaded and the C64 keeps running. Space on "PRG:" still opens the file
; browser like Return. OSM_SEL_PRE makes sure that Space on a loaded .crt
; does not switch the expansion port to "Simulate cartridge".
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

                ; "Simulate cartridge": hold the C64 in reset, unload, then
                ; RESET_CORE keeps the reset active for its minimum length and
                ; releases it. So the C64 never runs while the cartridge
                ; disappears, and the soft reset puts cartridge.vhd into its
                ; neutral state.
                ;
                ; main.vhd drops the reset while a virtual drive still has
                ; unsaved data (prevent_reset). So if a drive is dirty, release
                ; the reset again and ignore Space: the drive shows "<Saving>"
                ; and Space works again as soon as the data is saved. The check
                ; comes after the reset is asserted: once the reset is active,
                ; the simulated drives are in reset, too, and cannot start a
                ; new write, so a clean result here stays clean.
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
; Called right before the core is being started. At this point, the core
; is ready to run, settings are loaded (if the core uses settings) and the
; core is still held in reset (if RESET_KEEP is on). So at this point in time,
; you can execute tasks that change the run-state of the core.
;
; Input: None
; Output:
;   R8: 0=OK, else pointer to string with error message
;   R9: 0=OK, else error code
PREP_START      INCRB

                ; Apply the saved HDMI Filter selection. At this point the
                ; framework has already loaded its own default into the
                ; ascal polyphase RAM (LANCZOS2_12 + SCAN_BR_110_80 via
                ; M2M/rom/filters.asm:LOAD_ASCAL_FLT), and HELP_MENU_INIT has
                ; populated M2M$CFM_DATA from the saved SD config. We now
                ; overwrite the framework default with whatever the user
                ; chose -- before the core un-resets and the first frame
                ; reaches HDMI, so no glitch is visible. The default
                ; selection in config.vhd is "Scanlines", which loads the
                ; same pair as the framework default, so first-time users
                ; (or anyone with an empty config) see the V1 CRT-emulation
                ; look bit-identically.
                RSUB    LOAD_HDMI_FILTER, 1

                ; ------------------------------------------------------------
                ; JiffyDOS gate plus debug-console status report
                ; ------------------------------------------------------------
                ; JiffyDOS needs a JiffyDOS C64 Kernal (jd-c64.bin) plus at
                ; least one JiffyDOS drive DOS: the 1541 (jd-c1541.bin) and/or
                ; the 1581 (jd-c1581.bin). All three are optional auto-load ROMs
                ; (globals.vhd); CRTROM_AUT_LDF[i] is 1 when ROM i has loaded:
                ;   [0] = jd-c64    [1] = jd-c1541    [2] = jd-c1581
                ;
                ; When JiffyDOS is the selected Kernal we print a per-component
                ; status block to the debug console and then keep JiffyDOS if
                ; jd-c64 AND (jd-c1541 OR jd-c1581) loaded. Otherwise we revert
                ; the LIVE Kernal to Standard for this session only. A missing
                ; drive ROM degrades to its standard DOS (the 1541 and 1581
                ; custom ROM slots are INITFILEd with the stock DOS), so every
                ; ROM combination still boots a working C64 and a working drive.
                ;
                ; M2M$SET_SETTING writes only the in-memory M2M$CFM_DATA mirror,
                ; not the SD config file (tools.asm), so the saved JiffyDOS
                ; preference survives a transient missing-ROM boot.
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

                ; revert: print the disabled verdict (PRE + reason + SUF, shared
                ; by both revert paths) then clear the live JiffyDOS bit and set
                ; Standard.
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

; _JD_RPT_LINE helper (for the PREP_START JiffyDOS status report):
;
; Print one component status line. The three lines share the "JiffyDOS" and
; "standard (jd-...not found)" fragments through this helper instead of storing
; one full string per component, which keeps the report cheap in ROM.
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

; RESET_CORE helper:
;
; Pulses M2M$CSR bit 0 ("Reset the MiSTer core") long enough to satisfy the
; 32-cycle minimum at reset_soft_i (see RESET SEMANTICS in main.vhd).
; A bare OR/AND pair would only be a few QNICE cycles wide and, after the
; 2-stage CDC in framework.vhd, fall short of that floor. The delay loop
; widens the pulse to >= 64 main_clk cycles, comfortably above the limit.
;
; Semantics: M2M$CSR_RESET is a strict subset of a short MEGA65 reset-button
; press: soft-reset the C64 only, no AV-pipeline / HyperRAM touch, no cart
; eject. To exit a cart, hold the MEGA65 reset button for at least 1.5 s or
; unload it with Space on the CRT line of the OSM (UNLOAD_CRTROM).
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
; Called from HANDLE_IO in every iteration of the main loop and of all
; blocking wait loops - see the M2M-UPSTREAM core-io-hook contract in
; M2M/rom/shell.asm.
;
; Input/Output: none; all registers are preserved
HANDLE_CORE_IO  SYSCALL(enter, 1)

                ; HANDLE_IO is also called while the menu is closed and from
                ; browser/help wait loops. Keep those common paths cheap and
                ; never poll diagnostics when the live line cannot be seen.
                ; Invalidating the cached state makes the first visible poll
                ; repaint the freshly copied static menu text when needed.
                MOVE    OPTM_FOREGROUND, R0
                CMP     0, @R0                  ; options menu owns surface?
                RBRA    _HCIO_1581_HIDE, Z
                MOVE    OPTM_MENULEVEL, R0
                CMP     0, @R0                  ; physical-drive line visible?
                RBRA    _HCIO_1581_HIDE, !Z

                ; Which drive (if any) is backed by the internal 1581? Since
                ; issue #93 EITHER drive 8 or drive 9 can be, chosen in the
                ; "Drive Settings" submenu (at most one at a time, enforced in
                ; OSM_SEL_POST). The selected-state array is ordinary QNICE RAM
                ; and cheaper than reading M2M$CFM_DATA. When neither drive is
                ; in "Internal 1581" mode, both live-status lines are hidden by
                ; their dependencies and no diagnostic MMIO poll is needed.
                ; R6/R7 stay live until the update at the end: R6 = per-drive
                ; status string table, R7 = flat index of the live-status line.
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

                ; When the 1581-backed drive changed (8 -> 9 or 9 -> 8), the
                ; cached coarse state refers to the OTHER line: invalidate so
                ; the new line is repainted immediately.
_HCIO_1581_DRV  MOVE    P1581_OSM_LDRV, R0
                CMP     @R0, R7                 ; same line as last time?
                RBRA    _HCIO_1581_TMR, Z
                MOVE    R7, @R0
                MOVE    P1581_OSM_LAST, R0
                MOVE    P1581_OS_INVALID, @R0

                ; IO$CYC_MID advances at about 763 Hz. Poll once per eight
                ; changes, about 95 Hz. The invalid state bypasses the timer so
                ; opening or returning to the main menu updates immediately.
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

                ; One diagnostic-device selection and two word reads. The pure
                ; classifier gives a write (Writing or Format) precedence over
                ; a read, a read over head movement, then motor, and finally
                ; the defensive image-busy state.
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

                ; Neither drive is in "Internal 1581" mode: both status lines
                ; are hidden by their dependencies, so there is nothing to
                ; paint. Invalidate the cached state so a future activation
                ; repaints (the heap copy of a status line can hold a stale
                ; busy label from before its drive left the 1581 mode).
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

                ; Patch and paint only the fixed-width label behind the
                ; selection marker. OPTM_LIVE_TEXT preserves the heap copy,
                ; selector and highlight attributes without a full redraw
                ; (and skips the painting when the line is hidden).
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
; framework when OSM_SELECTED is called, so you are not able to change the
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

                ; HDMI Filter selection changed: re-push the matching (H, V)
                ; coefficient pair into the ascal polyphase RAM. NO core
                ; reset -- only the coefficient RAM content changes; the C64
                ; keeps running. The user sees the new filter from the next
                ; frame.
                CMP     C64_OPTM_G_HDMI_FILTER, R8
                RBRA    _OSM_SP_FILTER, Z

                ; NOTE: the "steal" (selecting Internal 1581 for one drive
                ; switches the other drive to Disk Image: If mounted) lives in
                ; OSM_SEL_PRE, not here: it must clear the other drive BEFORE
                ; the framework applies the new selection (see _OSM_PRE_STEAL).

                ; Auto-soft-reset the core when the user changes a setting
                ; that requires a clean restart:
                ;   * Kernal mode
                ;   * Expansion port mode (HW slot vs. simulated cartridge)
                ;   * Simulated 1750 REU
                ;   * Simulated RR-Net
                ;
                ; This is a soft reset (M2M$CSR_RESET is a strict subset of
                ; a short MEGA65 reset-button press), so a loaded cartridge
                ; persists and re-autostarts after the reset. To exit a
                ; cart, hold the MEGA65 reset button for at least 1.5 s or
                ; unload it with Space on the CRT line (UNLOAD_CRTROM).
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

; Physical internal 1581 diagnostic device (issues #90 and #244). Its device id
; is C_DEV_C64_PHYS1581 = 0x0108 (globals.vhd) and physical_1581_diag.vhd exposes
; the live controller state at word offset RM_CTRL_STATE = 0x04. That word is
; nonzero in the read-FSM phase (bits 15..12), the step-FSM phase (bits 11..10)
; or the motor-on bit (bit 3) while, and only while, the physical drive is
; actually accessing the medium: all three are held at 0 whenever no drive is
; backed by the physical mechanism (the controller resets its FSMs and clears
; motor-on when it is not in physical mode). So P1581_BUSY_MASK is a clean
; physical-drive busy flag that is meaningful without any extra RTL and
; naturally reads idle in disk-image mode. Read via the standard
; M2M$RAMROM_DEV / _4KWIN / _DATA window.
;
; Since diag map v8 (issue #244) bits 15..12 carry a write code instead of the
; read phase while a write operation is active or the writer is still busy:
; bit 15 is set, bit 14 = 1 for a Write Track (format), 0 for a Write Sector,
; bits 13..12 = the coarse write phase. So 0x8xxx..0xBxxx = Writing, 0xCxxx..
; 0xFxxx = Format, and the busy mask (bits 15..10 and 3) already covers every
; write without a change of its value.
;
; Word offset RM_IMG_DRIVE = 0x28 is the mirror image for the OTHER direction:
; bit 0 is set while ANY simulated (disk image) drive is active (drive LEDs,
; covering both the 1541 and the 1581 image engines of both drives 8 and 9,
; see img_drive_busy in main.vhd) or still holds unsaved data in a dirty
; write-back cache. A drive whose mode is "Internal 1581" has its LED masked
; out of this bit in main.vhd (the LED then shows PHYSICAL activity, which
; RM_CTRL_STATE already gates), so apart from a not-yet-flushed cache it reads
; idle in physical mode. It is the gate for mode changes in the Drive Settings
; submenu, because the image drives can WRITE and a switch mid-write
; or with a dirty cache would lose data (maintainer decision 2026-07-12: the
; idle-gate must be symmetric).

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

; Classify the two words used by the symmetric idle gate. Physical activity
; has priority so that the label explains what the internal mechanism does;
; a write code (bit 15) comes ahead of the read phase.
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

; Per-drive tables mapping a valid P1581_OS_* state to its zero-terminated,
; 23-character label (the idle labels equal the static "n:Internal 1581" menu
; lines in config.vhd, so painting them is a visual no-op). Indexed directly
; by HANDLE_CORE_IO; either drive 8 or drive 9 can be the internal 1581
; (issue #93).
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
; Additional output: R8=OSM_SEL_CANCEL: cancel the selection. The framework
; restores the state from before the selection, redraws the menu (except in
; the invisible session of a keyboard shortcut) and does nothing else; in
; particular it does not call OSM_SEL_POST.
OSM_SEL_PRE     INCRB

                ; Warning windows (issue #213): Some settings have side
                ; effects that the user needs to confirm. This comes before
                ; everything else, because nothing is allowed to change if the
                ; user leaves the window.
                RSUB    WARN_PRE, 1
                RBRA    _OSM_PRE_START, !C
                MOVE    OSM_SEL_CANCEL, R8
                XOR     R9, R9
                DECRB
                RET

_OSM_PRE_START
                ; Symmetric idle-gate for the per-drive mode radio groups of
                ; the "Drive Settings" submenu (issues #90 and #93): ignore an
                ; attempt to change the mode of drive 8 or 9 while EITHER the
                ; physical internal 1581 or an image drive is mid-access (or
                ; an image drive still holds unsaved data). This covers
                ; entering and leaving "Internal 1581" as well as switching a
                ; busy image drive to "Off". The handler is _OSM_PRE_MODE, at
                ; the end of this callback.
                CMP     C64_OPTM_G_DRV8_MODE, R8
                RBRA    _OSM_PRE_MODE, Z
                CMP     C64_OPTM_G_DRV9_MODE, R8
                RBRA    _OSM_PRE_MODE, Z

                ; Automatically switch to "Simulate cartridge" if the user
                ; chooses to load a software cartridge. When the previous
                ; mode was "Use hardware slot" we additionally soft-reset
                ; the core: otherwise the running C64 would see the HW
                ; expansion port silently disappear under it and stay hung
                ; while the file selector is open. The sw_cartridge_wrapper
                ; will issue its own reset once the .crt has been loaded.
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
                RSUB    RESET_CORE, 1           ; HW slot just decoupled;
                                                ; park the C64 in clean reset
                RBRA    _OSM_SEL_PRE_R, 1       ; do not fall into _OSM_PRE_MODE

                ; Idle-gate handler for the OPTM_G_DRV8_MODE / OPTM_G_DRV9_MODE
                ; radio groups. On entry R8 holds the group id and R9 the
                ; requested new item. menu.asm has already flipped the
                ; on-screen marker and the OPTM_IR_STDSEL heap, but the OSM
                ; bits that main.vhd turns into the drive mode are only written
                ; by the framework AFTER this callback returns (the
                ; OPTM_IR_STDSEL -> M2M$CFM_DATA copy in OPTM_CB_SEL). So a
                ; revert done here is still in time to keep the hardware bits
                ; unchanged.
                ;
                ; Symmetric idle-gate: a mode change is only allowed while BOTH
                ; sides of a potential source switch are quiet. Read the
                ; physical-1581 control-state word (busy while the internal
                ; drive reads, steps or spins) and the image-drive word (busy
                ; while a simulated drive is active or a dirty write-back cache
                ; is not yet flushed -- the image drives can WRITE, so
                ; switching away mid-access would lose data). Each side
                ; naturally reads idle while the other one is the active
                ; source, so checking both words gates both directions with one
                ; code path. If either is busy, force the radio group back to
                ; its previous item: M2M$FORCE_MENU both repaints the markers
                ; and rewrites M2M$CFM_DATA, and the framework then re-copies
                ; the (reverted) OPTM_IR_STDSEL over the same bits, so neither
                ; the menu nor the core ever sees the flip.
_OSM_PRE_MODE   MOVE    R8, R7                  ; R7: the mode group id
                MOVE    R9, R4                  ; R4: the requested new item
                MOVE    C64_OSM_DRV8_IMG_MNT, R0 ; R0: first item of drive 8
                MOVE    P1581_IMGBSY_D8, R6      ; R6: busy bit of THIS drive
                CMP     C64_OPTM_G_DRV8_MODE, R7
                RBRA    _OSM_PRE_MODE0, Z
                MOVE    C64_OSM_DRV9_IMG_MNT, R0 ; first item of drive 9
                MOVE    P1581_IMGBSY_D9, R6

                ; Find the OLD selected item of the group: R1 = its flat
                ; index, R5 = its ordinal (0..3). The four radio items sit at
                ; consecutive flat indices; M2M$CFM_DATA is only updated after
                ; this callback, so M2M$GET_SETTING still sees the previous
                ; selection.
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
                RBRA    _OSM_SEL_PRE_R, 1        ; defensive: nothing selected:
                                                 ; cannot judge nor revert

                ; The gate, scoped to this drive (hardware-testing finding:
                ; a global gate lets lingering physical activity of drive 9
                ; e.g. the 1581 DOS re-spinning the motor after every reset of
                ; a reset storm -- permanently veto harmless drive-8 mode
                ; changes):
                ;  (a) the PHYSICAL mechanism only gates changes that enter
                ;      or leave "Internal 1581" (radio item 2);
                ;  (b) the image side only gates with THIS own bit of the drv
                ;      (engine activity or dirty write cache).
_OSM_PRE_MODE2  MOVE    M2M$RAMROM_DEV, R2
                MOVE    P1581_DIAG_DEV, @R2      ; select the diag device
                MOVE    M2M$RAMROM_4KWIN, R2
                MOVE    0, @R2                   ; register-bank window 0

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

                ; Both sides idle: the change is allowed. If the user just
                ; selected "Internal 1581" (radio item 2) for one drive while
                ; the OTHER drive is still in that mode, switch the other
                ; drive to "Disk Image: If mounted" NOW, i.e. BEFORE the
                ; framework applies the new selection to M2M$CFM_DATA (there
                ; is only ONE physical mechanism, issue #93). This
                ; clear-before-set ordering guarantees that the hardware never
                ; sees both phys-mode bits at once and that the physical-1581
                ; controller passes through a disabled window on every drive
                ; steal, re-arming its conservative disk-change latch (the
                ; switch sequencer in main.vhd guarantees the same gap in
                ; hardware, independent of this ordering). M2M$GET_SETTING
                ; still reads the PRE-change state here, which is exactly
                ; what the check needs.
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
; Core specific constants and strings
; ----------------------------------------------------------------------------

; auto-generated file that constains the menu indexes from mega65.vhd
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

; JiffyDOS status report, printed to the debug console by PREP_START when
; JiffyDOS is the selected Kernal. The component value ("JiffyDOS") and the
; "standard (jd-<name>.bin not found)" fragments are shared by _JD_RPT_LINE
; across all three lines; the two revert verdicts share PRE and SUF. This keeps
; the report cheaper in ROM than one full string per case.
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

; On-screen "Kernal: %s" summary tags built by SUBMENU_SUMMARY (_SS_TRY_KERNAL).
; The single-drive cases reuse the " JiffyDOS" menu label for the word itself,
; so only the drive tags and the compact both-drives form cost ROM here. The
; both-drives form is shortened to "Jiffy 1541+1581" (15 chars) so the rendered
; line " Kernal: Jiffy 1541+1581" (24) fits the 25-column OSM width clamp; the
; full "JiffyDOS 1541+1581" would be 27 and get truncated.
SS_K_BOTH       .ASCII_W "Jiffy 1541+1581"
SS_KT_1541      .ASCII_W " 1541"
SS_KT_1581      .ASCII_W " 1581"

; On-screen "Volume: %s" summary of SUBMENU_SUMMARY (_SS_TRY_VOLUME, issue
; #247): the four stereo SID setups (zero-terminated; flat index 0 is the
; menu headline, so it cannot be one of them) and the Stereo Mix tags. The
; longest line, " Volume: 100% Narrow" (20), fits the 25-column OSM width.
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

; Table of the disk-image extensions the file browser shows in the mount-drive
; context (0-terminated). Intentionally excludes .G64 (1541 real-GCR, out of
; scope -- see doc/path-to-d81.md section 12).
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

; LOAD_HDMI_FILTER: Read the saved HDMI Filter selection from M2M$CFM_DATA
; and configure ascal accordingly. Called from PREP_START (boot) and
; OSM_SEL_POST (runtime). Eight options, single-select: exactly one of the
; C64_OSM_HDMI_FLT_* bits is set at any time -- OPTM_G_STDSEL in config.vhd
; guarantees a default ("Scanlines") if the saved SD config file is missing
; or empty.
;
; Two execution shapes, both encoded in HDMI_FLT_TABLE rows
; (OSM_bit, ASCAL_MODE_word, H_label, V_label):
;
;   * Native modes (No Filter / Sharp Bilinear / Bicubic) -> write the
;                  matching mode word (NEAREST / SBILINEAR / BICUBIC) to
;                  M2M$ASCAL_MODE. The H/V labels are 0 sentinels: we skip
;                  the polyphase RAM write entirely and let ascal run its
;                  built-in scaler datapath.
;   * Polyphase modes (Smooth / Lanczos / Scanlines / CRT (S-Video) /
;                  CRT (Composite)) -> write POLYPHASE then push the
;                  (H_label, V_label) pair into the ascal polyphase RAM
;                  via M2M$LOAD_POLYPHASE.
;
; This routine assumes ASCAL_USAGE=1 (AUSE_CUSTOM) in config.vhd, which
; tells ASCAL_INIT to clear M2M$CSR bit 11 and leave M2M$ASCAL_MODE
; writable. If a future core sets ASCAL_USAGE back to 2 (AUSE_AUTO), the
; mode writes below silently no-op.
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

                ; Defensive fallback: no bit set. Force Scanlines preset
                ; (polyphase mode + Lanczos2_12 / Scan_Br_110_80).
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
                ; HSRC is checked first: on a BRAM row the H column is unused
                ; and holds 0, which would otherwise look like the native-mode
                ; sentinel and skip the polyphase write altogether.
                CMP     0, R4                   ; H in the video-filter BRAM?
                RBRA    _LHF_BRAM, !Z           ; yes -> stream it into ascal
                CMP     0, R8                   ; native-mode sentinel?
                RBRA    _LHF_RET, Z             ; yes -> done, no RAM write
                RBRA    _LHF_GO, 1              ; no -> H and V are ROM pointers

                ; H lives in the video-filter BRAM: stream it into the ascal
                ; polyphase RAM. This runs once per filter selection and is not
                ; performance critical, so it copies word by word rather than
                ; buffering a blob in QNICE RAM, which would cost 256 words of
                ; a RAM budget that has far less slack than it looks.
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

                ; V still lives in the Shell ROM: copy it the framework way.
                ; R0 holds the table pointer, so use R6 for the device register.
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

; _LHF_STREAM Copy one 256-word coefficient blob from the video-filter BRAM
;             (C_DEV_C64_VFILTERS) straight into the ascal polyphase RAM, one
;             word at a time, flipping the QNICE device select between the two.
;
;             M2M$LOAD_POLYPHASE cannot do this for us: it takes ordinary
;             memory pointers and claims the 4K window for the ascal device
;             itself, and only one device can be selected at a time. The blob
;             sits at slot * 0x100 inside window 0, matching the layout in
;             ../vhdl/video_filters.vhd and the generator in make_rom.sh.
;
;             M2M$RAMROM_4KWIN is a single global register, not per device, so
;             it is set once; only the device select alternates in the loop.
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

; Filter table: (OSM_bit, ASCAL_MODE_word, H_label, V_label) per option, in
; OPTM_ITEMS display order. The first three rows use ascal native modes
; (NEAREST / SBILINEAR / BICUBIC); their H and V are 0 sentinels so the
; dispatcher skips the polyphase RAM write for them. The remaining five
; rows all select polyphase (mode 100) and provide real coefficient table
; labels.
;
; See M2M/video_filters/README.md for per-blob perceptual notes and
; CORE/vhdl/config.vhd for the OPTM_ITEMS / OPTM_GROUPS structure.
HDMI_FLT_TABLE  .DW C64_OSM_HDMI_FLT_NO_FILTER,     M2M$ASCAL_NEAREST,   0,                   0,                C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_SHARP,         M2M$ASCAL_SBILINEAR, 0,                   0,                C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_BICUBIC,       M2M$ASCAL_BICUBIC,   0,                   0,                C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_SMOOTH,        M2M$ASCAL_POLYPHASE, 0,                   C64_FLT_SAME,     C64_FLT_GS_SHARP
                .DW C64_OSM_HDMI_FLT_LANCZOS,       M2M$ASCAL_POLYPHASE, LANCZOS2_12,         LANCZOS2_12,      C64_FLT_ROM
                .DW C64_OSM_HDMI_FLT_SCANLINES,     M2M$ASCAL_POLYPHASE, LANCZOS2_12,         SCAN_BR_110_80,   C64_FLT_ROM

                ; As long as we are not supporting the full filter and
                ; post-processing chain of MiSTer:
                ;
                ; Both CRT rows reuse SCAN_BR_110_80 as the V file (same as
                ; Scanlines mode). CRT_Sim_*_V is a deep ~40% mid-phase plateau
                ; designed to be combined with the MiSTer gamma LUT + shadow mask;
                ; M2M V2.1 supports neither, so standalone the plateau crushes
                ; bright C64 content into a dark band. The Composite vs S-Video
                ; character lives entirely in the H file (Composite has heavy
                ; horizontal blur, S-Video has mild softening), so swapping only
                ; the V file preserves the perceptual distinction while restoring
                ; near-unity mean brightness.
                .DW C64_OSM_HDMI_FLT_CRT_SVIDEO,    M2M$ASCAL_POLYPHASE, 0,                   SCAN_BR_110_80,   C64_FLT_CRT_SVID
                .DW C64_OSM_HDMI_FLT_CRT_COMPOSITE, M2M$ASCAL_POLYPHASE, 0,                   SCAN_BR_110_80,   C64_FLT_CRT_COMP

; Coefficient blob sources for the 5 polyphase options.
;
; LANCZOS2_12 and SCAN_BR_110_80 stay in the Shell ROM: they are linked via the
; M2M framework file M2M/rom/filters.asm (included from M2M/rom/shell.asm) and
; M2M/rom/gencfg.asm calls LOAD_ASCAL_FLT for them at boot, so they cannot be
; removed without touching the framework.
;
; The three core-only blobs moved into the video-filter BRAM
; (../vhdl/video_filters.vhd, generated as ../vhdl/video_filters.rom by
; make_rom.sh), which freed 768 words of Shell ROM. Their HSRC values below are
; slot + 1, because 0 means "H is an ordinary memory pointer".
C64_FLT_ROM         .EQU 0x0000     ; H column is a memory pointer (or 0 = native)
C64_FLT_GS_SHARP    .EQU 0x0001     ; BRAM slot 0: GS_Sharpness_050
C64_FLT_CRT_COMP    .EQU 0x0002     ; BRAM slot 1: CRT_Sim_Composite_H
C64_FLT_CRT_SVID    .EQU 0x0003     ; BRAM slot 2: CRT_Sim_SVideo_H
C64_FLT_SAME        .EQU 0xFFFF     ; V column: use the same staged blob as H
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

; Scratch buffers for the custom SUBMENU_SUMMARY callback above (Model, Kernal
; and Volume).
; They are written and consumed within a single OPTM_SHOW pass (the line is
; drawn immediately after the callback returns), so a single static set is safe.
SS_VALUE_LEN    .EQU 24                         ; capacity of SS_VALUE (words)
SS_LINE_LEN     .EQU 32                         ; capacity of SS_LINE (words)
SS_VALUE        .BLOCK SS_VALUE_LEN             ; built %s value, e.g. "PAL C128 2x"
SS_LINE         .BLOCK SS_LINE_LEN              ; full custom line "Model: PAL C128 2x"

; Live internal-1581 OSM status state used by HANDLE_CORE_IO.
P1581_OSM_LAST  .BLOCK 1                        ; last displayed coarse state
P1581_OSM_TICK  .BLOCK 1                        ; last IO$CYC_MID value observed
P1581_OSM_LDRV  .BLOCK 1                        ; status line of the drive that
                                                ; was last updated (flat menu
                                                ; index; 0 = none) -- either
                                                ; drive 8 or 9 can be the
                                                ; internal 1581 (issue #93)

; Warning windows (warnings_c64.asm): 1=the user confirmed the warning REU_CRT
; since the core has been started, so loading a .crt does not show it again
WARN_REU_CRT_OK .BLOCK 1

; ----------------------------------------------------------------------------
; Heap and Stack: Need to be located in RAM after the variables
; ----------------------------------------------------------------------------

; The On-Screen-Menu uses the heap for several data structures. This heap
; is located before the main system heap in memory.
; You need to deduct MENU_HEAP_SIZE from the actual heap size below.
; Example: If your HEAP_SIZE would be 30208, then you write 30208-5760=24448
; instead, but when doing the sanity check calculations, you use 30208
;
; 5760 words comfortably fit the current menu: 333 items, 20 submenus and a
; 3487-character OPTM_ITEMS string give budget 1 = 22 + 3487 + 4*333 = 4841
; words (record header + item string + the groups/stdsel/lines/dependency
; arrays, one word per item each). Budget 2 = (2 * VDRIVES_NUM + submenus +
; CRTROM_MAN_NUM) * OSM width = 26 x 27 = 702 words for the "%s" replacement
; strings and one parking slot per virtual drive (see HELP_MENU). It does
; NOT depend on the item count: it grows by one OSM width (27 words) per
; submenu and per manually loadable CRT/ROM and by two OSM widths per virtual
; drive. Peak use is 4841 + 702 = 5543, leaving 217 words of
; headroom (see LOG_HEAP1/LOG_HEAP2 on the serial console for the live
; numbers). The Keyboard Shortcuts submenu (#142) added 102 items and 7
; submenus, the Input Devices section with the submenus Mouse and Paddles
; (#190, #193) 22 items and 2 submenus, the two switches "MEGA+left = right"
; of the Mouse submenu (#190) 2 items, the sections HDMI Frame Sync and HDMI
; Options of the HDMI submenu (#184) 8 items. Keep this as small as it safely
; can be: every word reserved here is one word less for the (sorted) file
; browser heap.
;
; The OPTM_ITEMS string is read through a 4K window of config.vhd, so it must
; stay below 4096 characters (3487 now).
MENU_HEAP_SIZE  .EQU 5760

#ifndef RELEASE

; heap for storing the sorted structure of the current directory entries
; this needs to be the last variable before the monitor variables as it is
; only defined as "BLOCK 1" to avoid a large amount of null-values in
; the ROM file
HEAP_SIZE       .EQU 1408                       ; 7168 - 5760 = 1408
HEAP            .BLOCK 1

; in RELEASE mode: 24k of heap which leads to a better user experience
; when it comes to folders with a lot of files
#else

HEAP_SIZE       .EQU 24448                      ; 30208 - 5760 = 24448
HEAP            .BLOCK 1
 
; The monitor variables use 22 words, round to 32 for being safe and subtract
; it from FF00 because this is at the moment the highest address that we
; can use as RAM: 0xFEE0
; The stack starts at 0xFEE0 (search var VAR$STACK_START in m2m-rom.lis to
; calculate the address). To see, if there is enough room for the stack
; given the HEAP_SIZE do this calculation: Add 30208 words to HEAP which
; is currently 0x82A2 (the core-specific buffers and status words above sit
; just before it) and subtract the result from 0xFEE0. This yields currently a
; stack size of 1598, which is more than 1.5k words and therefore sufficient.
; Mind the menu: OPTM_RUN and OPTM_SHOW each reserve one stack word per menu
; line (333 lines today), so a much larger menu needs a larger stack.

                .ORG    0xFEE0                  ; @TODO: automate calculation
#endif

; STACK_SIZE: Size of the global stack and should be a minimum of 768 words
; after you subtract B_STACK_SIZE.
; B_STACK_SIZE: Size of local stack of the the file- and directory browser. It
; should also have a minimum size of 768 words. If you are not using the
; Shell, then B_STACK_SIZE is not used.
STACK_SIZE      .EQU    1536
B_STACK_SIZE    .EQU    768

#include "../../M2M/rom/main_vars.asm"
