; ****************************************************************************
; MiSTer2MEGA65 (M2M) QNICE ROM
;
; Warning windows (C64MEGA65 issue #213)
;
; A warning window explains the side effects of a setting before it is
; applied. To go on, the user presses Cursor left, right, up and down one
; after the other, so that nobody does it by accident. Space, Run/Stop and
; Enter go back and nothing changes. F13 and then Enter ticks the box
; "Do not show this warning again".
;
; This file is the machinery. The core decides in OSM_SEL_PRE (m2m-rom.asm)
; which selection needs a warning, and it supplies the text:
;
;   1. WARN$OPEN        Switches the OSM off and draws an empty window
;   2. SCR$PRINTSTR     Prints the text: first "\n", then the title (line 2,
;                       colored by WARN$OPEN), then the lines 4 to 17
;   3. WARN$ASK         Prints the instructions, shows the window and waits
;
; If the user goes on, the OSM is off and the core draws the menu again
; (OPTM_SHOW and SCR$OSM_O_ON), unless something else uses the screen next.
; If the user goes back, OSM_SEL_PRE returns OSM_SEL_CANCEL, and OPTM_CB_SEL
; (options.asm) undoes the selection and draws the menu.
;
; WARN$WAIT is a window of its own: a core can ignore a reset while a virtual
; drive holds unsaved data, so it waits until everything is on the SD card.
; HANDLE_MOUNTING (shell.asm) uses it, too, before it loads a CRT/ROM.
; All windows call HANDLE_IO while they wait, so the drives keep working.
; Details: doc/developers/menu.md, section "Warning windows"
;
; done by sy2002 in 2026 and licensed under GPL v3
; ****************************************************************************

; Lines of the window. The frame uses the lines 0 and 32 and the columns 0 and
; 44; lines and columns are counted like the cursor (SCR$GOTOXY). The text
; keeps one empty character away from the frame and from the separator: the
; columns 1 and 43 and the lines 1, 18, 20 and 31 stay empty.
WARN_Y_TITLE    .EQU 2                          ; title
WARN_Y_LINE     .EQU 19                         ; separator line
WARN_Y_ASK      .EQU 21                         ; first line of WRN_ASK
WARN_Y_KEYS     .EQU 24                         ; names of the four keys
WARN_Y_BOX      .EQU 29                         ; "Do not show again"
WARN_Y_HINT     .EQU 30                         ; how to tick the box
WARN_X_BOX      .EQU 3                          ; inside of the brackets

WARN_T_DONE     .EQU 229                        ; IO$CYC_MID: 0.3 seconds

; The four keys in the order in which they need to be pressed: key code, start
; column and length of the part that is highlighted in the line WARN_Y_KEYS of
; WRN_ASK: the name of the key with a space on both sides
WARN_KEYS       .DW     M2M$KEY_LEFT,   5, 6
                .DW     M2M$KEY_RIGHT, 14, 7
                .DW     M2M$KEY_UP,    24, 4
                .DW     M2M$KEY_DOWN,  31, 6
WARN_KEYS_NUM   .EQU 4
WARN_CRSR_MASK  .EQU 0x000F                     ; bits of the cursor keys in
                                                ; M2M$KEYBOARD

WARN_BOX_OFF    .DW     0x0020, 0               ; content of the box: space
WARN_BOX_ON     .DW     251, 0                  ; check mark of the font

; ----------------------------------------------------------------------------
; WARN$OPEN: Draw an empty warning window
;
; Switches the OSM off, so that the window only becomes visible as a whole
; (WARN$ASK). Afterwards the cursor is in the first line of the window.
;
; Input/Output: None, all registers stay unchanged
; ----------------------------------------------------------------------------

WARN$OPEN       SYSCALL(enter, 1)

                RSUB    SCR$OSM_OFF, 1
                RSUB    FRAME_FULLSCR, 1

                MOVE    1, R8                   ; color of the title
                MOVE    WARN_Y_TITLE, R9
                MOVE    SCR$SYS_DX, R10
                MOVE    @R10, R10
                SUB     2, R10
                MOVE    M2M$SA_COL_TTLE, R11
                MOVE    M2M$VRAM_ATTR, R12
                RSUB    _WARN_FILL, 1

                SYSCALL(leave, 1)
                RET

; ----------------------------------------------------------------------------
; WARN$ASK: Show the window and wait for the decision of the user
;
; Every key of the sequence is highlighted as soon as it is pressed. A wrong
; cursor key starts the sequence again. Pressing the last key once more is
; ignored, because the cursor keys repeat while they are held. After the last
; key of the sequence the window stays until that key is released and for at
; least 0.3 seconds, so that the user sees the feedback and the key does not
; move the cursor of the menu. A key that is still held when the window
; closes does not reach the menu either.
;
; Input:  None
; Output: Carry=1: The user wants to go on
;                  R8: 1=do not show this warning again, else 0
;         Carry=0: The user left the window
;                  R8: unchanged; a tick in the box is void
;         R9..R12: unchanged
;         In both cases the OSM is off
; ----------------------------------------------------------------------------

WARN$ASK        SYSCALL(enter, 1)
                RSUB    _WARN_KEYS_INIT, 1

                ; separator line between the text and the instructions
                MOVE    M2M$VRAM_DATA, R12
                XOR     R8, R8
                MOVE    WARN_Y_LINE, R9
                MOVE    1, R10
                MOVE    M2M$NC_VE_LEFT, R11
                RSUB    _WARN_FILL, 1
                MOVE    SCR$SYS_DX, R8
                MOVE    @R8, R8
                SUB     1, R8
                MOVE    M2M$NC_VE_RIGHT, R11
                RSUB    _WARN_FILL, 1
                MOVE    R8, R10
                SUB     1, R10
                MOVE    1, R8
                MOVE    M2M$NC_SH, R11
                RSUB    _WARN_FILL, 1

                MOVE    1, R8                   ; print the instructions
                MOVE    WARN_Y_ASK, R9
                RSUB    SCR$GOTOXY, 1
                MOVE    WRN_ASK, R8
                RSUB    SCR$PRINTSTR, 1

                XOR     R0, R0                  ; R0: keys of the sequence
                XOR     R1, R1                  ; R1: 1=box is ticked
                XOR     R2, R2                  ; R2: 1=F13 was pressed
                RSUB    _WARN_BOX, 1
                RSUB    SCR$OSM_M_ON, 1

                ; wait for a key
_WARNA_KEY      RSUB    HANDLE_IO, 1            ; IO continues to work
                RSUB    KEYB$SCAN, 1
                RSUB    KEYB$GETKEY, 1
                CMP     0, R8                   ; no key?
                RBRA    _WARNA_KEY, Z
                CMP     M2M$KEY_SHIFT, R8       ; Shift is not a key
                RBRA    _WARNA_KEY, Z

                ; F13 and then Enter ticks or unticks the box. Any other key
                ; after F13 does what it always does.
                CMP     M2M$KEY_F13, R8
                RBRA    _WARNA_1, !Z
                MOVE    1, R2
                RSUB    _WARN_BOX, 1
                RBRA    _WARNA_KEY, 1
_WARNA_1        CMP     0, R2                   ; F13 pressed before?
                RBRA    _WARNA_3, Z             ; no
                XOR     R2, R2
                CMP     M2M$KEY_RETURN, R8
                RBRA    _WARNA_2, !Z
                XOR     1, R1                   ; change the box
                RSUB    _WARN_BOX, 1
                RBRA    _WARNA_KEY, 1
_WARNA_2        RSUB    _WARN_BOX, 1            ; show the old hint again

                ; leave the window?
_WARNA_3        RSUB    _WARN_IS_LEAVE, 1
                RBRA    _WARNA_LEAVE, C

                ; the next key of the sequence?
_WARNA_4        MOVE    WARN_KEYS, R3           ; R3: next key: three words..
                ADD     R0, R3                  ; ..per key
                ADD     R0, R3
                ADD     R0, R3
                CMP     @R3, R8
                RBRA    _WARNA_HIT, Z           ; yes
                CMP     0, R0                   ; sequence not started, yet:..
                RBRA    _WARNA_KEY, Z           ; ..ignore the key
                SUB     3, R3
                CMP     @R3, R8                 ; the last key once more?
                RBRA    _WARNA_KEY, Z           ; yes: ignore it
                MOVE    R8, R4                  ; not a cursor key?
                AND     WARN_CRSR_MASK, R4
                RBRA    _WARNA_KEY, Z           ; yes: ignore it
                XOR     R0, R0                  ; wrong key: start again, it..
                RSUB    _WARN_MARKS, 1          ; ..might be the first key
                RBRA    _WARNA_4, 1

_WARNA_HIT      ADD     1, R0
                RSUB    _WARN_MARKS, 1
                CMP     WARN_KEYS_NUM, R0       ; sequence complete?
                RBRA    _WARNA_KEY, !Z          ; no: next key

                ; wait until the last key is released, at least 0.3 seconds
                MOVE    IO$CYC_MID, R3
                MOVE    @R3, R4                 ; R4: start time
_WARNA_DONE     RSUB    HANDLE_IO, 1
                MOVE    M2M$KEYBOARD, R5        ; low active
                MOVE    @R5, R5
                NOT     R5, R5
                AND     WARN_CRSR_MASK, R5      ; cursor key still pressed?
                RBRA    _WARNA_DONE, !Z
                MOVE    @R3, R5
                SUB     R4, R5                  ; R5: elapsed time
                CMP     WARN_T_DONE, R5         ; 0.3 s > elapsed time?
                RBRA    _WARNA_DONE, N

                RSUB    _WARN_KEYS_DONE, 1
                RSUB    SCR$OSM_OFF, 1
                MOVE    R1, @--SP               ; lift R1 over the leave hump
                SYSCALL(leave, 1)
                MOVE    @SP++, R8
                OR      0x0004, SR              ; set Carry: go on
                RET

_WARNA_LEAVE    RSUB    _WARN_KEYS_DONE, 1
                RSUB    SCR$OSM_OFF, 1
                SYSCALL(leave, 1)
                AND     0xFFFB, SR              ; clear Carry: leave
                RET

; ----------------------------------------------------------------------------
; WARN$WAIT: Wait until no virtual drive holds unsaved data
;
; Shows a window that explains why the user has to wait. It closes by itself.
; Call it if something needs a reset of the core and VD_ANY_DIRTY (vdrives.asm)
; reports unsaved data.
;
; Input:  R8: text of the window: WRN_WAIT (a setting resets the core) or
;             WRN_WAIT_LOAD (loading a file resets the core)
; Output: Carry=1: Everything is saved. This stays true until HANDLE_IO is
;                  called the next time
;         Carry=0: The user left the window
;         R8..R12: unchanged
;         In both cases the OSM is off
; ----------------------------------------------------------------------------

WARN$WAIT       SYSCALL(enter, 1)
                RSUB    _WARN_KEYS_INIT, 1
                RSUB    WARN$OPEN, 1
                RSUB    SCR$PRINTSTR, 1         ; R8: text of the window
                RSUB    SCR$OSM_M_ON, 1

_WARNW_LOOP     RSUB    HANDLE_IO, 1            ; saves the data
                RSUB    VD_ANY_DIRTY, 1
                RBRA    _WARNW_DONE, !C
                RSUB    KEYB$SCAN, 1
                RSUB    KEYB$GETKEY, 1
                RSUB    _WARN_IS_LEAVE, 1
                RBRA    _WARNW_LOOP, !C

                RSUB    _WARN_KEYS_DONE, 1
                RSUB    SCR$OSM_OFF, 1
                SYSCALL(leave, 1)
                AND     0xFFFB, SR              ; clear Carry: leave
                RET

_WARNW_DONE     RSUB    _WARN_KEYS_DONE, 1
                RSUB    SCR$OSM_OFF, 1
                SYSCALL(leave, 1)
                OR      0x0004, SR              ; set Carry: saved
                RET

; ----------------------------------------------------------------------------
; Internal helper functions
; ----------------------------------------------------------------------------

; Prepare the keyboard: keys that were pressed before the window opened do not
; count. HM_KEYREAD (shell_vars.asm) tells the invisible session of a keyboard
; shortcut that the user pressed a key that needs to be kept away from the core.
_WARN_KEYS_INIT INCRB
                MOVE    KEYB_NEWKEYS, R0
                MOVE    0, @R0
                MOVE    HM_KEYREAD, R0
                MOVE    1, @R0
                DECRB
                RET

; Keys that are held when the window closes or that were pressed after the
; last scan do not count for the menu or the file browser that comes next: a
; scan marks the held keys as pressed, and the new keys are discarded.
; Output: All registers stay unchanged, the flags do not
_WARN_KEYS_DONE INCRB
                RSUB    KEYB$SCAN, 1
                MOVE    KEYB_NEWKEYS, R0
                MOVE    0, @R0
                DECRB
                RET

; Is the key in R8 one of those that leave a window?
; Output: Carry=1: yes; all registers stay unchanged
_WARN_IS_LEAVE  CMP     M2M$KEY_SPACE, R8
                RBRA    _WARN_IL_C1, Z
                CMP     M2M$KEY_RUNSTOP, R8
                RBRA    _WARN_IL_C1, Z
                CMP     M2M$KEY_RETURN, R8
                RBRA    _WARN_IL_C1, Z
                AND     0xFFFB, SR              ; clear Carry
                RET
_WARN_IL_C1     OR      0x0004, SR              ; set Carry
                RET

; Highlight the names of the first R0 keys of the sequence and show the others
; in the standard color. Works in the register bank of WARN$ASK: changes R5 to
; R7 and R9 to R12, but not R8
_WARN_MARKS     MOVE    R8, R7                  ; R7: save R8
                MOVE    WARN_KEYS, R5           ; R5: list of keys
                XOR     R6, R6                  ; R6: number of the key
                MOVE    WARN_Y_KEYS, R9
                MOVE    M2M$VRAM_ATTR, R12
_WARN_MARKS_1   ADD     1, R5                   ; skip the key code
                MOVE    @R5++, R8               ; start column
                MOVE    @R5++, R10              ; length
                MOVE    M2M$SA_COL_STD_INV, R11
                CMP     R0, R6                  ; R0 > R6: already pressed?
                RBRA    _WARN_MARKS_2, N        ; yes
                MOVE    M2M$SA_COL_STD, R11
_WARN_MARKS_2   RSUB    _WARN_FILL, 1
                ADD     1, R6
                CMP     WARN_KEYS_NUM, R6
                RBRA    _WARN_MARKS_1, !Z
                MOVE    R7, R8
                RET

; Show the state of the box (R1) and the next step to change it (R2). Works in
; the register bank of WARN$ASK: changes R7, R9 and R10, but not R8
_WARN_BOX       MOVE    R8, R7                  ; R7: save R8
                MOVE    WARN_BOX_OFF, R8
                CMP     0, R1
                RBRA    _WARN_BOX_1, Z
                MOVE    WARN_BOX_ON, R8
_WARN_BOX_1     MOVE    WARN_X_BOX, R9
                MOVE    WARN_Y_BOX, R10
                RSUB    SCR$PRINTSTRXY, 1

                MOVE    1, R9
                MOVE    WARN_Y_HINT, R10
                CMP     0, R2
                RBRA    _WARN_BOX_2, !Z
                MOVE    WRN_HINT_F13, R8
                RSUB    SCR$PRINTSTRXY, 1
                RBRA    _WARN_BOX_3, 1
_WARN_BOX_2     MOVE    WRN_HINT_ENTER, R8
                RSUB    SCR$PRINTSTRXY, 1
_WARN_BOX_3     MOVE    R7, R8
                RET

; Fill a part of a line of the screen with the same value
;
; Input:  R8/R9: start x/y coordinates
;         R10:   amount of characters, at least one
;         R11:   value: character or attribute
;         R12:   device: M2M$VRAM_DATA (characters) or M2M$VRAM_ATTR
; Output: None, all registers stay unchanged
;         The device and the 4k window 0 are selected
_WARN_FILL      SYSCALL(enter, 1)
                MOVE    R8, R0                  ; R0: x
                MOVE    R10, R1                 ; R1: amount
                MOVE    R11, R2                 ; R2: value
                MOVE    SCR$SYS_DX, R8
                MOVE    @R8, R8
                SYSCALL(mulu, 1)                ; R10: y times screen width
                ADD     R0, R10
                ADD     M2M$RAMROM_DATA, R10
                MOVE    M2M$RAMROM_DEV, R3
                MOVE    R12, @R3
                MOVE    M2M$RAMROM_4KWIN, R3
                MOVE    0, @R3
_WARN_FILL_1    MOVE    R2, @R10++
                SUB     1, R1
                RBRA    _WARN_FILL_1, !Z
                SYSCALL(leave, 1)
                RET

; ----------------------------------------------------------------------------
; Strings
; ----------------------------------------------------------------------------

; make_rom.sh stores these strings in the string ROM (see strrom.asm): their
; labels are handles, so pass them only to SCR$PRINTSTR or SCR$PRINTSTRXY.
; A line has at most 42 characters. The position of the names of the four keys
; is defined in WARN_KEYS, and WRN_ASK starts in line WARN_Y_ASK.
;STRROM_BEGIN
WRN_ASK         .ASCII_P " To continue, press these cursor keys one\n"
                .ASCII_P " after the other:\n\n"
                .ASCII_P "     Left     Right     Up     Down\n\n"
                .ASCII_P " Space, Run/Stop or Enter: Go back without\n"
                .ASCII_P " changing anything.\n\n"
                .ASCII_W " [ ] Do not show this warning again"
WRN_HINT_F13    .ASCII_W "     (press F13 and then Enter)"
WRN_HINT_ENTER  .ASCII_W "     (now press Enter)         "
WRN_WAIT        .ASCII_P "\n Please wait\n\n"
                .ASCII_P " This setting resets the C64, but a drive\n"
                .ASCII_P " is still saving its disk image to the SD\n"
                .ASCII_P " card. A reset is only possible when\n"
                .ASCII_P " everything is saved.\n\n"
                .ASCII_P " This takes a few seconds. The setting is\n"
                .ASCII_P " changed as soon as it is done.\n\n"
                .ASCII_P " Space, Run/Stop or Enter: Go back without\n"
                .ASCII_W " changing anything."
WRN_WAIT_LOAD   .ASCII_P "\n Please wait\n\n"
                .ASCII_P " Loading this file resets the C64, but a\n"
                .ASCII_P " drive is still saving its disk image to\n"
                .ASCII_P " the SD card. A reset is only possible\n"
                .ASCII_P " when everything is saved.\n\n"
                .ASCII_P " This takes a few seconds. The file is\n"
                .ASCII_P " loaded as soon as it is done.\n\n"
                .ASCII_P " Space, Run/Stop or Enter: Go back without\n"
                .ASCII_W " loading the file."
;STRROM_END
