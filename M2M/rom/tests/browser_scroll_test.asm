; ****************************************************************************
; MiSTer2MEGA65 (M2M) QNICE ROM
;
; Testbed for the file browser: how SELECT_FILE draws and scrolls the list
;
; Like strrom_sim_test.asm, this testbed does not run in the QNICE emulator,
; which has no video RAM: browser_scroll_test.py builds it as a
; self-contained RELEASE-style ROM (QNICE Monitor at 0x0000, exactly like
; m2m-rom.asm) and runs it on the real QNICE CPU inside the real
; M2M/vhdl/qnice_wrapper.vhd in a simulation (browser_scroll_tb.vhd), with the
; video RAM of the on-screen menu wired like in framework.vhd.
;
; The firmware contains the real SELECT_FILE, SHOW_DIR and SELECT_LINE of
; ../selectfile.asm, the real ../screen.asm and ../llist.asm, SAVE_DEVSEL and
; RESTORE_DEVSEL of ../tools.asm, FRAME_FULLSCR of ../shell.asm and the
; strings of ../strings.asm that the browser uses. browser_scroll_test.py
; copies them into browser_scroll_code.asm on every build, as they are, or
; changed for the reference build and the mutants. Everything else that
; SELECT_FILE needs is a stub below:
;
; * DIRBROWSE_READ builds the list of the current session on the heap, with
;   the layout of _DIRBR_NEWELM in ../dirbrowse.asm: NEXT, PREV, DATA_SIZE,
;   the name (directories with < and >), the zero terminator, the directory
;   flag and the start cluster (low word, high word).
; * KEYB$GETKEY hands out the keys of the script of the session, one per
;   call; KEYB$SCAN_ACC does nothing.
; * HANDLE_IO, which the browser calls at the start of every round of its
;   input loop, reports the state of the browser: its registers R1 to R7,
;   the stack pointer, the register bank, the internal cursor, the selected
;   device and 4k window. Then the testbench dumps the video RAM.
; * WAIT_FOR_SD, WAIT1SEC, CUSTOM_MSG and FILTER_FILES do nothing, FATAL
;   ends the simulation.
;
; browser_scroll_test.py generates browser_scroll_fixtures.asm: the cases of
; the direct test of SCR$SCROLLINNER, the sessions, the lists and the key
; scripts. A session draws the frame like the Shell does before the browser
; runs (FRAME_FULLSCR), either starts afresh (FB_RE_INIT, a new list and a
; start position on the stack of the browser) or continues where the last
; session left the browser, runs SELECT_FILE until the script ends with
; Return or Run/Stop and reports the values that SELECT_FILE returns.
;
; Reporting: the testbench provides two ports in the address range of the
; UART that the real UART ignores (see the architecture sim of bus_uart in
; browser_scroll_tb.vhd). Each word that is written to TB_P_LOG or TB_P_MARK
; becomes a line of the simulation output; markers structure the output. The
; second word of M2M$CFD_DATA requests a dump of the video RAM and the first
; word ends the simulation: 0x600D after the last session, 0xDEAD otherwise.
;
; done by sy2002 in 2026 and licensed under GPL v3
; ****************************************************************************

#define RELEASE
#include "../main.asm"

; ----------------------------------------------------------------------------
; Constants
; ----------------------------------------------------------------------------

; Ports of the testbench
TB_P_LOG        .EQU 0xFF11                     ; log port: data
TB_P_MARK       .EQU 0xFF12                     ; log port: markers

; Markers
TB_MK_START     .EQU 0xA000
TB_MK_SI        .EQU 0x5C00                     ; + number of the case
TB_MK_SESSION   .EQU 0x5E00                     ; + number of the session
TB_MK_READ      .EQU 0xD1D0                     ; DIRBROWSE_READ
TB_MK_SNAP      .EQU 0x5A00                     ; HANDLE_IO: input loop
TB_MK_RET       .EQU 0x7E70                     ; SELECT_FILE returned
TB_MK_END       .EQU 0xE0D0
TB_MK_OVER      .EQU 0x0E00                     ; the script ran out of keys
TB_MK_FATAL     .EQU 0xFA7A

; Session modes
TB_FRESH        .EQU 1                          ; FB_RE_INIT, new list
TB_CONT         .EQU 2                          ; continue where it was left

TB_SPILL        .EQU 16                         ; words below the stack
                                                ; pointer that are watched

; ----------------------------------------------------------------------------
; Main program
; ----------------------------------------------------------------------------

                ; The register file of the simulated CPU starts undefined, so
                ; the idiom XOR Rx, Rx would yield X instead of 0 as on the
                ; hardware: clear R0..R7 of all 64 register banks of the M2M
                ; QNICE (SHADOW_REGFILE_SIZE in qnice_globals.vhd) from bank
                ; 63 down to bank 0, and R8..R12
START_FIRMWARE  MOVE    64, R8
_TB_RB          SUB     1, R8                   ; R8: bank 63 .. 0
                MOVE    R8, R9
                SWAP    R9, R9                  ; bank number to the high byte
                AND     0x00FF, SR              ; select the bank
                OR      R9, SR
                MOVE    0, R0
                MOVE    0, R1
                MOVE    0, R2
                MOVE    0, R3
                MOVE    0, R4
                MOVE    0, R5
                MOVE    0, R6
                MOVE    0, R7
                CMP     0, R8
                RBRA    _TB_RB, !Z
                MOVE    0, R9
                MOVE    0, R10
                MOVE    0, R11
                MOVE    0, R12

                MOVE    TB_P_MARK, R0
                MOVE    TB_MK_START, @R0

                RSUB    SCR$INIT, 1             ; size of the screen from the
                                                ; sysinfo device and config.vhd
                MOVE    SCR$OSM_M_DX, R0        ; remember the geometry
                MOVE    TB_DX, R1
                MOVE    @R0, @R1
                MOVE    SCR$OSM_M_DY, R0
                MOVE    TB_DY, R1
                MOVE    @R0, @R1

                ; the variables of the browser, initialized like shell.asm
                ; does it
                MOVE    M2M$CSR, R8             ; get active SD card
                MOVE    @R8, R8
                AND     M2M$CSR_SD_ACTIVE, R8
                MOVE    SD_ACTIVE, R9
                MOVE    R8, @R9
                MOVE    SD_CHANGED, R9
                MOVE    0, @R9
                RSUB    FB_INIT, 1
                MOVE    FB_HEAP, R8
                MOVE    TB_HEAP, @R8
                MOVE    0, @--SP
                MOVE    0, @--SP
                MOVE    FB_STACK_INIT, R8
                MOVE    SP, @R8
                MOVE    FB_STACK, R8
                MOVE    SP, @R8
                SUB     B_STACK_SIZE, SP
                MOVE    SF_CONTEXT, R8
                MOVE    0, @R8

                ; direct test of SCR$SCROLLINNER
                MOVE    TB_SI_CASES, R0
                XOR     R1, R1                  ; R1: number of the case
_TB_SI_LOOP     CMP     0, @R0                  ; end of the table?
                RBRA    _TB_SESSIONS, Z
                MOVE    R0, R8
                MOVE    R1, R9
                RSUB    TB$SI_CASE, 1
                ADD     4, R0
                ADD     1, R1
                RBRA    _TB_SI_LOOP, 1

                ; sessions of the browser
_TB_SESSIONS    MOVE    SCR$OSM_M_DX, R0        ; geometry of the core again
                MOVE    TB_DX, R1
                MOVE    @R1, @R0
                MOVE    TB_SESSION_TAB, R0
                XOR     R1, R1                  ; R1: number of the session
_TB_SES_LOOP    CMP     0, @R0                  ; end of the table?
                RBRA    _TB_END, Z
                MOVE    R0, R8
                MOVE    R1, R9
                RSUB    TB$SESSION, 1
                ADD     5, R0
                ADD     1, R1
                RBRA    _TB_SES_LOOP, 1

_TB_END         MOVE    TB_P_MARK, R0
                MOVE    TB_MK_END, @R0
                MOVE    0x600D, R1

_TB_HALT        MOVE    M2M$CFD_ADDR, R0        ; R1: result
                MOVE    0, @R0
                MOVE    M2M$CFD_DATA, R0
                MOVE    R1, @R0
                HALT

; ----------------------------------------------------------------------------
; One session of the browser
; Input: R8: record of the session (mode, list, rows + 2, position, script)
;        R9: number of the session
; ----------------------------------------------------------------------------

TB$SESSION      SYSCALL(enter, 1)

                MOVE    R8, R0
                MOVE    TB_P_MARK, R1           ; (never read a port: a read
                MOVE    TB_MK_SESSION, R2       ; of 0xFF12 waits for the
                ADD     R9, R2                  ; receiver of the UART)
                MOVE    R2, @R1

                ; height of the window: 0 = the one of the core
                MOVE    SCR$OSM_M_DY, R2
                MOVE    TB_DY, R3
                MOVE    @R3, @R2
                MOVE    R0, R3
                ADD     2, R3
                CMP     0, @R3
                RBRA    _TB_SES_1, Z
                MOVE    @R3, @R2

_TB_SES_1       RSUB    FRAME_FULLSCR, 1        ; as the Shell does it

                CMP     TB_FRESH, @R0
                RBRA    _TB_SES_2, !Z
                RSUB    FB_RE_INIT, 1           ; no list, empty stack
                MOVE    R0, R3                  ; the list of this session
                ADD     1, R3
                MOVE    TB_LIST, R4
                MOVE    @R3, @R4
                MOVE    R0, R3                  ; start position: the
                ADD     3, R3                   ; absolute index on top of
                MOVE    FB_STACK, R4            ; the stack of the browser
                MOVE    @R4, R4
                MOVE    @R3, @R4

_TB_SES_2       MOVE    R0, R3                  ; the script of this session
                ADD     4, R3
                MOVE    TB_KEY, R4
                MOVE    @R3, @R4

                MOVE    SP, R5                  ; R5: stack pointer before
                RSUB    SELECT_FILE, 1

                MOVE    TB_P_MARK, R1           ; report what it returns
                MOVE    TB_MK_RET, @R1
                MOVE    TB_P_LOG, R1
                MOVE    R8, @R1
                MOVE    R9, @R1
                MOVE    SP, @R1                 ; must be R5
                MOVE    R5, @R1
                MOVE    FB_HEAD, R2
                MOVE    @R2, @R1
                MOVE    FB_STACK, R2
                MOVE    @R2, R2
                MOVE    R2, @R1                 ; stack of the browser and..
                MOVE    @R2, @R1                ; ..the absolute index on it
                CMP     0, R9                   ; a file name?
                RBRA    _TB_SES_3, !Z
                MOVE    R8, R2                  ; the name and its terminator
_TB_SES_N       MOVE    @R2++, R3
                MOVE    R3, @R1
                RBRA    _TB_SES_N, !Z
_TB_SES_3       RSUB    TB$VDUMP, 1             ; the screen after the return

                SYSCALL(leave, 1)
                RET

; ----------------------------------------------------------------------------
; One case of the direct test of SCR$SCROLLINNER
; Input: R8: record of the case (DX, DY, R8 of the call, seed of the pattern)
;        R9: number of the case
;
; Fills the complete video RAM (2048 words, both planes) with a pattern in
; which every cell is different, sets the geometry, dumps the video RAM,
; calls SCR$SCROLLINNER with known values in all registers, in two more
; register banks and in the words below the stack pointer, reports all of
; them, the selected device and window and the internal cursor, and dumps
; the video RAM again.
; ----------------------------------------------------------------------------

TB$SI_CASE      SYSCALL(enter, 1)

                MOVE    TB_P_MARK, R0
                MOVE    TB_MK_SI, R1
                ADD     R9, R1
                MOVE    R1, @R0

                MOVE    R8, R0
                MOVE    SCR$OSM_M_DX, R1
                MOVE    @R0++, @R1
                MOVE    SCR$OSM_M_DY, R1
                MOVE    @R0++, @R1
                MOVE    TB_SI_DIR, R1
                MOVE    @R0++, @R1
                MOVE    @R0, R3                 ; R3: seed

                ; word of cell i: seed + 40503 x i (odd, so all 65536 words
                ; differ); the low byte goes to the characters, the high
                ; byte to the attributes
                MOVE    M2M$RAMROM_4KWIN, R0
                MOVE    0, @R0
                MOVE    M2M$RAMROM_DEV, R0
                MOVE    M2M$VRAM_DATA, @R0
                MOVE    M2M$RAMROM_DATA, R1
                MOVE    2048, R2
                MOVE    R3, R4
_TB_SI_F1       MOVE    R4, @R1++
                ADD     40503, R4
                SUB     1, R2
                RBRA    _TB_SI_F1, !Z
                MOVE    M2M$VRAM_ATTR, @R0
                MOVE    M2M$RAMROM_DATA, R1
                MOVE    2048, R2
                MOVE    R3, R4
_TB_SI_F2       MOVE    R4, R5
                SWAP    R5, R5
                MOVE    R5, @R1++
                ADD     40503, R4
                SUB     1, R2
                RBRA    _TB_SI_F2, !Z

                MOVE    SCR$CUR_X, R0           ; internal cursor
                MOVE    0x1234, @R0
                MOVE    SCR$CUR_Y, R0
                MOVE    0x2345, @R0

                RSUB    TB$VDUMP, 1             ; the video RAM before

                ; the two register banks above this one
                INCRB
                MOVE    0xB100, R0
                MOVE    0xB101, R1
                MOVE    0xB102, R2
                MOVE    0xB103, R3
                MOVE    0xB104, R4
                MOVE    0xB105, R5
                MOVE    0xB106, R6
                MOVE    0xB107, R7
                INCRB
                MOVE    0xB200, R0
                MOVE    0xB201, R1
                MOVE    0xB202, R2
                MOVE    0xB203, R3
                MOVE    0xB204, R4
                MOVE    0xB205, R5
                MOVE    0xB206, R6
                MOVE    0xB207, R7
                DECRB
                DECRB

                ; the words below the stack pointer
                MOVE    SP, R0
                MOVE    TB_SPILL, R1
_TB_SI_S1       MOVE    R1, @--R0
                ADD     0x5100, @R0
                SUB     1, R1
                RBRA    _TB_SI_S1, !Z

                ; another device and window
                MOVE    M2M$RAMROM_DEV, R0
                MOVE    M2M$VRAM_ATTR, @R0
                MOVE    M2M$RAMROM_4KWIN, R0
                MOVE    3, @R0

                MOVE    TB_SP, R8               ; stack pointer before
                MOVE    SP, @R8
                MOVE    TB_SI_DIR, R8
                MOVE    @R8, R8
                MOVE    0xA000, R0
                MOVE    0xA001, R1
                MOVE    0xA002, R2
                MOVE    0xA003, R3
                MOVE    0xA004, R4
                MOVE    0xA005, R5
                MOVE    0xA006, R6
                MOVE    0xA007, R7
                MOVE    0xA009, R9
                MOVE    0xA00A, R10
                MOVE    0xA00B, R11
                MOVE    0xA00C, R12

                RSUB    SCR$SCROLLINNER, 1

                MOVE    R0, @--SP               ; the slot of the return
                MOVE    TB_SAVE, R0             ; address
                MOVE    SR, @R0++
                MOVE    R1, @R0++
                MOVE    R2, @R0++
                MOVE    R3, @R0++
                MOVE    R4, @R0++
                MOVE    R5, @R0++
                MOVE    R6, @R0++
                MOVE    R7, @R0++
                MOVE    R8, @R0++
                MOVE    R9, @R0++
                MOVE    R10, @R0++
                MOVE    R11, @R0++
                MOVE    R12, @R0++
                MOVE    M2M$RAMROM_DEV, R1
                MOVE    @R1, @R0++
                MOVE    M2M$RAMROM_4KWIN, R1
                MOVE    @R1, @R0++
                MOVE    @SP++, @R0++            ; R0
                MOVE    SP, @R0++

                MOVE    TB_P_LOG, R1            ; report
                MOVE    TB_SAVE, R0
                MOVE    17, R2
_TB_SI_R1       MOVE    @R0++, @R1
                SUB     1, R2
                RBRA    _TB_SI_R1, !Z
                MOVE    TB_SP, R0
                MOVE    @R0, @R1
                MOVE    SCR$CUR_X, R0
                MOVE    @R0, @R1
                MOVE    SCR$CUR_Y, R0
                MOVE    @R0, @R1
                MOVE    SP, R0                  ; the words below the slot
                SUB     1, R0                   ; of the return address
                MOVE    TB_SPILL, R2
                SUB     1, R2
_TB_SI_R2       MOVE    @--R0, @R1
                SUB     1, R2
                RBRA    _TB_SI_R2, !Z
                INCRB                           ; the register bank above the
                INCRB                           ; one of SCR$SCROLLINNER
                MOVE    TB_P_LOG, R8
                MOVE    R0, @R8
                MOVE    R1, @R8
                MOVE    R2, @R8
                MOVE    R3, @R8
                MOVE    R4, @R8
                MOVE    R5, @R8
                MOVE    R6, @R8
                MOVE    R7, @R8
                DECRB
                DECRB

                RSUB    TB$VDUMP, 1             ; the video RAM after

                SYSCALL(leave, 1)
                RET

; ----------------------------------------------------------------------------
; Request a dump of the video RAM from the testbench
; ----------------------------------------------------------------------------

TB$VDUMP        INCRB
                MOVE    M2M$CFD_ADDR, R0
                MOVE    1, @R0
                MOVE    M2M$CFD_DATA, R0
                ADD     1, @R0
                DECRB
                RET

; ----------------------------------------------------------------------------
; Stubs of the routines that SELECT_FILE calls
; ----------------------------------------------------------------------------

; Called at the start of every round of the input loop of the browser: report
; R1 to R7 of the browser, the stack pointer (the one of the browser minus 3),
; the register bank, the internal cursor and the selected device and window,
; then dump the video RAM
HANDLE_IO       MOVE    R8, @--SP
                MOVE    R9, @--SP
                MOVE    TB_P_MARK, R8
                MOVE    TB_MK_SNAP, @R8
                MOVE    TB_P_LOG, R8
                MOVE    R1, @R8
                MOVE    R2, @R8
                MOVE    R3, @R8
                MOVE    R4, @R8
                MOVE    R5, @R8
                MOVE    R6, @R8
                MOVE    R7, @R8
                MOVE    SP, @R8
                MOVE    SR, R9
                AND     0xFF00, R9
                MOVE    R9, @R8
                MOVE    SCR$CUR_X, R9
                MOVE    @R9, @R8
                MOVE    SCR$CUR_Y, R9
                MOVE    @R9, @R8
                MOVE    M2M$RAMROM_DEV, R9
                MOVE    @R9, @R8
                MOVE    M2M$RAMROM_4KWIN, R9
                MOVE    @R9, @R8
                RSUB    TB$VDUMP, 1
                MOVE    @SP++, R9
                MOVE    @SP++, R8
                RET

KEYB$SCAN_ACC   RET

; the next key of the script in R8
KEYB$GETKEY     INCRB
                MOVE    TB_KEY, R0
                MOVE    @R0, R1
                MOVE    @R1, R8
                RBRA    _TB_GK_OVER, Z
                ADD     1, @R0
                DECRB
                RET
_TB_GK_OVER     MOVE    TB_P_MARK, R0           ; the browser is still
                MOVE    TB_MK_OVER, @R0         ; running after the last key
                MOVE    0xDEAD, R1
                RBRA    _TB_HALT, 1

; Build the list of the session on the heap
; Input:  R8: device handle, R9: path, R10: heap, R11: size of the heap
; Output: R8: unchanged, R9: amount of entries, R10: head of the list,
;         R11: 0 = OK
DIRBROWSE_READ  INCRB
                MOVE    TB_P_MARK, R0
                MOVE    TB_MK_READ, @R0
                MOVE    TB_P_LOG, R0
                MOVE    R10, @R0
                MOVE    R11, @R0

                MOVE    TB_LIST, R0
                MOVE    @R0, R0                 ; R0: table of the list
                MOVE    @R0++, R1               ; R1: amount of entries
                MOVE    R1, R9
                XOR     R2, R2                  ; R2: previous element
                MOVE    R10, R3                 ; R3: new element
                XOR     R4, R4                  ; R4: head
                XOR     R5, R5                  ; R5: index
                CMP     0, R1
                RBRA    _TB_DR_RET, Z

_TB_DR_LOOP     MOVE    @R0++, R6               ; R6: directory flag
                MOVE    R3, R7                  ; NEXT
                ADD     SLL$NEXT, R7
                MOVE    0, @R7
                MOVE    R3, R7                  ; PREV
                ADD     SLL$PREV, R7
                MOVE    R2, @R7
                CMP     0, R2                   ; NEXT of the previous one
                RBRA    _TB_DR_1, Z
                MOVE    R3, @R2
                RBRA    _TB_DR_2, 1
_TB_DR_1        MOVE    R3, R4                  ; first element: head
_TB_DR_2        MOVE    R3, R7                  ; copy the name
                ADD     SLL$DATA, R7
_TB_DR_3        MOVE    @R0++, @R7++
                RBRA    _TB_DR_3, !Z
                MOVE    R6, @R7++               ; directory flag
                MOVE    R5, @R7++               ; start cluster: index and..
                MOVE    0x00C1, @R7++           ; ..0x00C1
                MOVE    R7, R6                  ; DATA_SIZE
                SUB     R3, R6
                SUB     SLL$OVRHD_SIZE, R6
                MOVE    R3, R2
                ADD     SLL$DATA_SIZE, R2
                MOVE    R6, @R2
                MOVE    R3, R2                  ; R2: previous element
                MOVE    R7, R3                  ; R3: next new element
                ADD     1, R5
                SUB     1, R1
                RBRA    _TB_DR_LOOP, !Z

_TB_DR_RET      MOVE    R4, R10
                XOR     R11, R11
                MOVE    TB_P_LOG, R0
                MOVE    R3, @R0                 ; end of the heap
                DECRB
                RET

WAIT_FOR_SD     RET
WAIT1SEC        RET
FILTER_FILES    XOR     R8, R8
                RET
CUSTOM_MSG      XOR     R8, R8
                RET

FATAL           MOVE    TB_P_MARK, R0
                MOVE    TB_MK_FATAL, @R0
                MOVE    TB_P_LOG, R0
                MOVE    R8, @R0
                MOVE    R9, @R0
                MOVE    0xDEAD, R1
                RBRA    _TB_HALT, 1

; ----------------------------------------------------------------------------
; The real routines of the Shell, copied by browser_scroll_test.py
; ----------------------------------------------------------------------------

#include "../llist.asm"
#include "browser_scroll_code.asm"

; ----------------------------------------------------------------------------
; Cases, sessions, lists and scripts, generated by browser_scroll_test.py
; ----------------------------------------------------------------------------

#include "browser_scroll_fixtures.asm"

; ----------------------------------------------------------------------------
; Variables
; ----------------------------------------------------------------------------

                .ORG    0x8000

#include "../screen_vars.asm"

; variables of the Shell that the browser uses
HANDLE_DEV      .BLOCK 1                        ; only its address is used
SD_ACTIVE       .BLOCK 1
SD_CHANGED      .BLOCK 1
FB_HEAP         .BLOCK 1
FB_STACK        .BLOCK 1
FB_STACK_INIT   .BLOCK 1
FB_MAINSTACK    .BLOCK 1
FB_HEAD         .BLOCK 1
SF_CONTEXT      .BLOCK 1
_SLL_TAIL       .BLOCK 1                        ; ../llist.asm (dirbrowse_vars)

; variables of the testbed
TB_DX           .BLOCK 1                        ; geometry of the core
TB_DY           .BLOCK 1
TB_LIST         .BLOCK 1                        ; list of the session
TB_KEY          .BLOCK 1                        ; next key of the script
TB_SI_DIR       .BLOCK 1                        ; R8 of SCR$SCROLLINNER
TB_SAVE         .BLOCK 17                       ; registers after it
TB_SP           .BLOCK 1                        ; stack pointer before it

; the heap of the browser: the lists of DIRBROWSE_READ
HEAP_SIZE       .EQU 24448
TB_HEAP         .BLOCK 1

                .ORG    0xFEE0

#include "../main_vars.asm"
