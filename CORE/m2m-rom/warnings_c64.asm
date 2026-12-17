; ****************************************************************************
; C64 for MEGA65 QNICE ROM
;
; Warning windows (issue #213): the core specific part. Decides which
; selection in the menu needs a warning and contains the texts. The window
; itself, its keys and the box "Do not show this warning again" are in
; M2M/rom/warnings.asm.
;
; The warnings are numbered by the constants C64_FLAG_WARN_* (OPTM_FLAG_WARN_*
; in config.vhd), which are also the invisible settings that remember the box:
;
;   REU       The simulated REU while the hardware slot is selected
;   REU_CRT   The simulated REU together with a simulated cartridge
;   RRNET     The simulated RR-Net
;   JIFFYDOS  JiffyDOS as Kernal
;   SID       A stereo SID whose right SID port is DE00 or DF00
;   HDMI_RAW  HDMI Frame Sync: Raw
;   IEC       IEC: Use hardware port
;
; Each warning belongs to a state of the settings. The window is shown at the
; moment when a selection in the menu leads to this state, i.e. if the state
; is true after the selection and was not true before. So switching something
; off never shows a window, and neither do the settings that are loaded from
; the config file when the core starts.
;
; There is one more case: Loading the first .crt file while the simulated REU
; is on, see _WRNP_CRT.
;
; done by sy2002 in 2026 and licensed under GPL v3
; ****************************************************************************

#ifndef RELEASE

; If the firmware runs in RAM (see RELEASE in m2m-rom.asm), then there is no
; room for the warning windows: their texts alone need more than 3500 words.
; The Shell works without them, i.e. each selection is applied right away.
WARN_INIT       RET
WARN_PRE        AND     0xFFFB, SR              ; clear Carry: go on
                RET

#else

WARN_NUM        .EQU 7                          ; amount of warnings

; ----------------------------------------------------------------------------
; WARN_INIT: Initialize the variables (call once when the firmware starts)
; ----------------------------------------------------------------------------

WARN_INIT       INCRB
                MOVE    WARN_REU_CRT_OK, R0
                MOVE    0, @R0
                DECRB
                RET

; ----------------------------------------------------------------------------
; WARN_PRE: Show a warning window if the selection in the menu needs one
;
; Call it from OSM_SEL_PRE, before anything else happens. At this time
; menu.asm has already changed OPTM_IR_STDSEL, the selected state of all menu
; items on the heap, but M2M$CFM_DATA still has the state from before the
; selection.
;
; Some settings reset the C64 (see OSM_SEL_POST). main.vhd ignores this reset
; while a virtual drive holds unsaved data, so if there is such data, the user
; needs to wait until it is saved (WARN$WAIT).
;
; Input:  R8, R9, R10: as in OSM_SEL_PRE
; Output: Carry=1: The user left a window: cancel the selection
;         Carry=0: Go on; if there was a window, then the menu is visible
;                  again, except if the mount code uses the screen next or
;                  in the invisible session of a keyboard shortcut
;         R8..R12: unchanged
; ----------------------------------------------------------------------------

WARN_PRE        SYSCALL(enter, 1)

                MOVE    R8, R0                  ; R0: selected menu group
                MOVE    R10, R2                 ; R2: key: Return or Space
                XOR     R3, R3                  ; R3: 1=selection resets the
                                                ; C64 right away
                XOR     R4, R4                  ; R4: number of the warning
                                                ; (WARN_NUM: none)
                XOR     R5, R5                  ; R5: 1=there was a window
                XOR     R6, R6                  ; R6: 1=do not show again

                CMP     C64_OPTM_G_MOUNT_CRT, R0
                RBRA    _WRNP_CRT, Z

                ; the groups that reset the C64, as in OSM_SEL_POST
                CMP     C64_OPTM_G_KERNAL_MODES, R0
                RBRA    _WRNP_RST, Z
                CMP     C64_OPTM_G_EXP_PORT, R0
                RBRA    _WRNP_RST, Z
                CMP     C64_OPTM_G_REU, R0
                RBRA    _WRNP_RST, Z
                CMP     C64_OPTM_G_SIM_RRNET, R0
                RBRA    _WRNP_FIND, !Z
_WRNP_RST       MOVE    1, R3

                ; find the warning whose state is true after the selection
                ; but was not true before
_WRNP_FIND      MOVE    1, R7
                RSUB    _WRN_STATE, 1
                RBRA    _WRNP_NEXT, !C
                XOR     R7, R7
                RSUB    _WRN_STATE, 1
                RBRA    _WRNP_SHOW, !C          ; found
_WRNP_NEXT      ADD     1, R4
                CMP     WARN_NUM, R4
                RBRA    _WRNP_FIND, !Z
                RBRA    _WRNP_WAIT, 1           ; no warning

                ; CRT:%s - If "Use hardware slot" is selected, then OSM_SEL_PRE
                ; is going to switch to "Simulate cartridge", which resets the
                ; C64, with and without a REU. If the simulated REU is on, then
                ; the state REU_CRT is about to become true:
                ;
                ; a) "Use hardware slot" is selected: The combination is new.
                ; b) "Simulate cartridge" is selected, but no .crt is loaded:
                ;    The settings come from the config file and this is the
                ;    first .crt after the start of the core, so the user has
                ;    not seen the warning. Once it has been confirmed, it is
                ;    not shown again (WARN_REU_CRT_OK).
                ;
                ; Space on a loaded .crt unloads it: no warning.
_WRNP_CRT       MOVE    C64_OPTM_G_MOUNT_CRT, R8
                RSUB    CRTROM_G_ID, 1          ; R8: CRT/ROM id of the .crt
                RBRA    _WRNP_OK, !C
                MOVE    CRTROM_MAN_LDF, R1
                ADD     R8, R1
                MOVE    @R1, R1                 ; R1: 1=.crt is loaded
                CMP     1, R1
                RBRA    _WRNP_CRT_1, !Z
                CMP     OPTM_KEY_SELALT, R2     ; Space: unload
                RBRA    _WRNP_OK, Z

_WRNP_CRT_1     XOR     R7, R7                  ; state before the selection
                MOVE    C64_OSM_SIM_CRT, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNP_CRT_2, C
                MOVE    1, R3                   ; hardware slot: reset
_WRNP_CRT_2     MOVE    WARN_NUM, R4            ; R4: no warning..
                MOVE    C64_OSM_SIM_REU, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNP_WAIT, !C          ; ..if the REU is off
                MOVE    C64_FLAG_WARN_REU_CRT, R4
                CMP     1, R3
                RBRA    _WRNP_SHOW, Z           ; case a)
                CMP     1, R1                   ; case b)
                RBRA    _WRNP_OK, Z
                MOVE    WARN_REU_CRT_OK, R8
                CMP     1, @R8
                RBRA    _WRNP_OK, Z

                ; show the warning, except if the user does not want to see
                ; it any more
_WRNP_SHOW      MOVE    OPTM_ICOUNT, R8
                MOVE    @R8, R8
                ADD     R4, R8                  ; R8: invisible setting
                RSUB    M2M$GET_SETTING, 1
                CMP     1, R9
                RBRA    _WRNP_WAIT, Z
                RSUB    WARN$OPEN, 1
                RSUB    _WRN_TEXT, 1
                RSUB    WARN$ASK, 1
                RBRA    _WRNP_CANCEL, !C
                MOVE    1, R5
                MOVE    R8, R6

                ; the C64 is about to be reset: wait for unsaved data
_WRNP_WAIT      CMP     0, R3
                RBRA    _WRNP_GO, Z
                RSUB    VD_ANY_DIRTY, 1
                RBRA    _WRNP_GO, !C
                RSUB    WARN$WAIT, 1
                RBRA    _WRNP_CANCEL, !C
                MOVE    1, R5

                ; the selection is valid: remember what the user decided
_WRNP_GO        CMP     0, R6
                RBRA    _WRNP_GO_1, Z
                MOVE    OPTM_ICOUNT, R8
                MOVE    @R8, R8
                ADD     R4, R8
                MOVE    1, R9
                RSUB    M2M$SET_SETTING, 1
_WRNP_GO_1      CMP     0, R5                   ; was there a window?
                RBRA    _WRNP_OK, Z             ; no
                CMP     C64_FLAG_WARN_REU_CRT, R4
                RBRA    _WRNP_GO_2, !Z
                MOVE    WARN_REU_CRT_OK, R8
                MOVE    1, @R8
_WRNP_GO_2      CMP     C64_OPTM_G_MOUNT_CRT, R0
                RBRA    _WRNP_OK, Z             ; file browser comes next
                MOVE    OPTM_DIRECT, R8         ; invisible session of a..
                CMP     0, @R8                  ; ..keyboard shortcut?
                RBRA    _WRNP_OK, !Z            ; yes: no menu
                RSUB    OPTM_SHOW, 1
                RSUB    SCR$OSM_O_ON, 1

_WRNP_OK        SYSCALL(leave, 1)
                AND     0xFFFB, SR              ; clear Carry: go on
                RET

_WRNP_CANCEL    SYSCALL(leave, 1)
                OR      0x0004, SR              ; set Carry: cancel
                RET

; ----------------------------------------------------------------------------
; Helper functions: They work in the register bank of WARN_PRE
; ----------------------------------------------------------------------------

; Is the state of a warning true?
;
; Input:  R0: selected menu group
;         R4: number of the warning
;         R7: 1=after the selection, 0=before the selection
; Output: Carry=1: yes; R8 and R9 are changed
_WRN_STATE      CMP     C64_FLAG_WARN_REU, R4
                RBRA    _WRNS_REU, Z
                CMP     C64_FLAG_WARN_REU_CRT, R4
                RBRA    _WRNS_REU_CRT, Z
                CMP     C64_FLAG_WARN_RRNET, R4
                RBRA    _WRNS_RRNET, Z
                CMP     C64_FLAG_WARN_JIFFYDOS, R4
                RBRA    _WRNS_JIFFYDOS, Z
                CMP     C64_FLAG_WARN_SID, R4
                RBRA    _WRNS_SID, Z
                CMP     C64_FLAG_WARN_HDMI_RAW, R4
                RBRA    _WRNS_HDMI_RAW, Z
                CMP     C64_FLAG_WARN_IEC, R4
                RBRA    _WRNS_NO, !Z

                MOVE    C64_OSM_IEC, R8
                RBRA    _WRN_GET, 1

_WRNS_REU       MOVE    C64_OSM_SIM_REU, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNS_NO, !C
                MOVE    C64_OSM_EXP_PORT_HW, R8
                RBRA    _WRN_GET, 1

_WRNS_REU_CRT   MOVE    C64_OSM_SIM_REU, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNS_NO, !C
                MOVE    C64_OSM_SIM_CRT, R8
                RBRA    _WRN_GET, 1

_WRNS_RRNET     MOVE    C64_OSM_RRNET_OFF, R8   ; every other item is "On"
                RSUB    _WRN_GET, 1
                RBRA    _WRNS_NO, C
                RBRA    _WRNS_YES, 1

_WRNS_JIFFYDOS  MOVE    C64_OSM_KERNAL_JIFFY, R8
                RBRA    _WRN_GET, 1

                ; The right SID port only matters for a stereo SID. Selecting
                ; another port always leads to a new state, also from DE00 to
                ; DF00, because other devices use the new address.
_WRNS_SID       CMP     0, R7                   ; before the selection?
                RBRA    _WRNS_SID_1, !Z         ; no
                CMP     C64_OPTM_G_SID_PORT, R0
                RBRA    _WRNS_NO, Z
_WRNS_SID_1     RSUB    _WRN_STEREO, 1
                RBRA    _WRNS_NO, !C
                MOVE    C64_OSM_STEREO_R_DE00, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNS_YES, C
                MOVE    C64_OSM_STEREO_R_DF00, R8
                RBRA    _WRN_GET, 1

                ; PAL and NTSC each have their own group and remember their
                ; own choice. Only a selection in the group counts, so that
                ; switching between PAL and NTSC does not show the window.
_WRNS_HDMI_RAW  MOVE    C64_OSM_HDMI_RAW, R8
                CMP     C64_OPTM_G_HDMI_FF, R0
                RBRA    _WRN_GET, Z
                MOVE    C64_OSM_HDMI_RAW_NTSC, R8
                CMP     C64_OPTM_G_HDMI_FF_NTSC, R0
                RBRA    _WRN_GET, Z

_WRNS_NO        AND     0xFFFB, SR              ; clear Carry
                RET
_WRNS_YES       OR      0x0004, SR              ; set Carry
                RET

; Is a stereo SID selected, i.e. none of the two mono SIDs?
;
; Input:  R7: 1=after the selection, 0=before the selection
; Output: Carry=1: yes; R8 and R9 are changed
_WRN_STEREO     MOVE    C64_OSM_MONO_6581, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNS_NO, C
                MOVE    C64_OSM_MONO_8580, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNS_NO, C
                RBRA    _WRNS_YES, 1

; Is a menu item selected?
;
; Input:  R7: 1=after the selection, 0=before the selection
;         R8: index of the menu item
; Output: Carry=1: yes; R8 and R9 are changed
_WRN_GET        CMP     0, R7
                RBRA    _WRNG_BEFORE, Z
                MOVE    HEAP, R9
                ADD     OPTM_IR_STDSEL, R9
                ADD     @R9, R8
                MOVE    @R8, R9
                RBRA    _WRNG_1, 1
_WRNG_BEFORE    RSUB    M2M$GET_SETTING, 1
_WRNG_1         CMP     0, R9
                RBRA    _WRNS_NO, Z
                RBRA    _WRNS_YES, 1

; Print the text of a warning. If the settings lead to a special problem, then
; there is an additional note below the text.
;
; Input:  R4: number of the warning
; Output: None; R7, R8 and R9 are changed
_WRN_TEXT       MOVE    1, R7                   ; state after the selection

                CMP     C64_FLAG_WARN_REU, R4
                RBRA    _WRNT_REU, Z
                CMP     C64_FLAG_WARN_REU_CRT, R4
                RBRA    _WRNT_REU_CRT, Z
                CMP     C64_FLAG_WARN_RRNET, R4
                RBRA    _WRNT_RRNET, Z
                CMP     C64_FLAG_WARN_JIFFYDOS, R4
                RBRA    _WRNT_JIFFYDOS, Z
                CMP     C64_FLAG_WARN_SID, R4
                RBRA    _WRNT_SID, Z
                CMP     C64_FLAG_WARN_HDMI_RAW, R4
                RBRA    _WRNT_HDMI_RAW, Z

                ; IEC: show which drive numbers the core uses right now
                MOVE    WRN_IEC_1, R8
                RSUB    SCR$PRINTSTR, 1
                MOVE    C64_OSM_DRV8_OFF, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_IEC_9, C          ; drive 8 is off
                MOVE    C64_OSM_DRV9_OFF, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_IEC_8, C          ; only drive 8 is on
                MOVE    WRN_IEC_89, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _WRNT_IEC, 1
_WRNT_IEC_8     MOVE    WRN_IEC_8, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _WRNT_IEC, 1
_WRNT_IEC_9     MOVE    C64_OSM_DRV9_OFF, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_IEC_0, C          ; both drives are off
                MOVE    WRN_IEC_9, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _WRNT_IEC, 1
_WRNT_IEC_0     MOVE    WRN_IEC_0, R8           ; nothing to change
                RSUB    SCR$PRINTSTR, 1
                RET
_WRNT_IEC       MOVE    WRN_IEC_2, R8
                RSUB    SCR$PRINTSTR, 1
                RET

                ; REU: the second SID might use the same addresses
_WRNT_REU       MOVE    WRN_REU, R8
                RSUB    SCR$PRINTSTR, 1
_WRNT_REU_SID   RSUB    _WRN_STEREO, 1
                RBRA    _WRNT_RET, !C
                MOVE    C64_OSM_STEREO_R_DF00, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_RET, !C
                MOVE    WRN_N_SID_DF00, R8
                RSUB    SCR$PRINTSTR, 1
                RET

                ; REU and simulated cartridge: On R3 and R3A, the scaler for
                ; HDMI uses the HyperRAM, too
_WRNT_REU_CRT   MOVE    WRN_REU_CRT, R8
                RSUB    SCR$PRINTSTR, 1
                MOVE    M2M$RAMROM_DEV, R8
                MOVE    M2M$SYS_INFO, @R8
                MOVE    M2M$RAMROM_4KWIN, R8
                MOVE    M2M$SYS_BOARD, @R8
                MOVE    M2M$SYS_BOARD_REV, R8
                CMP     '3', @R8
                RBRA    _WRNT_REU_SID, !Z
                MOVE    WRN_N_R3, R8
                RSUB    SCR$PRINTSTR, 1
                RBRA    _WRNT_REU_SID, 1

                ; RR-Net: the second SID might use the same addresses
_WRNT_RRNET     MOVE    WRN_RRNET, R8
                RSUB    SCR$PRINTSTR, 1
                RSUB    _WRN_STEREO, 1
                RBRA    _WRNT_RET, !C
                MOVE    C64_OSM_STEREO_R_DE00, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_RET, !C
                MOVE    WRN_N_SID_DE00, R8
                RSUB    SCR$PRINTSTR, 1
                RET

                ; JiffyDOS: CRTROM_AUT_LDF[0] is 1 if /c64/jd-c64.bin has been
                ; loaded (see PREP_START)
_WRNT_JIFFYDOS  MOVE    WRN_JIFFYDOS, R8
                RSUB    SCR$PRINTSTR, 1
                MOVE    CRTROM_AUT_LDF, R8
                CMP     0, @R8
                RBRA    _WRNT_RET, !Z
                MOVE    WRN_N_JIFFYDOS, R8
                RSUB    SCR$PRINTSTR, 1
                RET

                ; second SID: the REU or RR-Net might be switched on
_WRNT_SID       MOVE    WRN_SID, R8
                RSUB    SCR$PRINTSTR, 1
                MOVE    C64_OSM_STEREO_R_DF00, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_SID_DE00, !C
                MOVE    C64_OSM_SIM_REU, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_RET, !C
                MOVE    WRN_N_REU, R8
                RSUB    SCR$PRINTSTR, 1
                RET
_WRNT_SID_DE00  MOVE    C64_OSM_RRNET_OFF, R8
                RSUB    _WRN_GET, 1
                RBRA    _WRNT_RET, C
                MOVE    WRN_N_RRNET, R8
                RSUB    SCR$PRINTSTR, 1
                RET

_WRNT_HDMI_RAW  MOVE    WRN_HDMI_RAW, R8
                RSUB    SCR$PRINTSTR, 1

_WRNT_RET       RET

; ----------------------------------------------------------------------------
; Texts
;
; A line has at most 43 characters including the space at its beginning. The
; title is in line 2, the text including its note has the 15 lines 4 to 18
; (see M2M/rom/warnings.asm). There is a test that checks this:
; M2M/rom/tests/warnings_test.py
; ----------------------------------------------------------------------------

; make_rom.sh stores these strings in the string ROM (see strrom.asm): their
; labels are handles, so pass them only to SCR$PRINTSTR
;STRROM_BEGIN
WRN_REU         .ASCII_P "\n Simulated 1750 REU 512KB\n\n"
                .ASCII_P " The simulated REU is stable and works. But\n"
                .ASCII_P " most C64 software was never made for a REU\n"
                .ASCII_P " and can crash or misbehave while it is on.\n"
                .ASCII_P " So do not forget to switch it off again.\n\n"
                .ASCII_P " The same is true for a cartridge in the\n"
                .ASCII_P " hardware slot: There are great uses for it\n"
                .ASCII_P " together with a REU, but many cartridges\n"
                .ASCII_P " can fail, and a real REU must not be in\n"
                .ASCII_P " the slot at the same time.\n\n"
                .ASCII_W " The C64 will be reset.\n"
WRN_REU_CRT     .ASCII_P "\n REU and simulated cartridge\n\n"
                .ASCII_P " The simulated REU works together with a\n"
                .ASCII_P " simulated cartridge (.crt file). But most\n"
                .ASCII_P " cartridges and most C64 programs were not\n"
                .ASCII_P " made for a REU: They can crash, misbehave\n"
                .ASCII_P " or lose features, for example saving. Use\n"
                .ASCII_P " both only if the cartridge supports a REU.\n\n"
                .ASCII_W " The C64 will be reset.\n"
WRN_RRNET       .ASCII_P "\n Simulated RR-Net\n\n"
                .ASCII_P " RR-Net connects the C64 to your network\n"
                .ASCII_P " via the Ethernet port of the MEGA65.\n\n"
                .ASCII_P " It uses the addresses DE02 to DE0F of the\n"
                .ASCII_P " Expansion Port, and MK3 also has a ROM at\n"
                .ASCII_P " 8000. Many real and simulated cartridges\n"
                .ASCII_P " use the same addresses and can fail while\n"
                .ASCII_P " RR-Net is on. So switch it on for network\n"
                .ASCII_P " software only.\n\n"
                .ASCII_W " The C64 will be reset.\n"
WRN_JIFFYDOS    .ASCII_P "\n JiffyDOS\n\n"
                .ASCII_P " JiffyDOS makes loading and saving a lot\n"
                .ASCII_P " faster (if the drive has JiffyDOS, too).\n"
                .ASCII_P " But it replaces the Kernal of the C64, and\n"
                .ASCII_P " not all software can handle that: Some\n"
                .ASCII_P " games, demos and fast loaders crash or do\n"
                .ASCII_P " not load.\n\n"
                .ASCII_P " If something does not work, then try it\n"
                .ASCII_P " with the standard Kernal first.\n\n"
                .ASCII_W " The C64 will be reset.\n"
WRN_SID         .ASCII_P "\n Second SID at DE00 or DF00\n\n"
                .ASCII_P " These addresses belong to the Expansion\n"
                .ASCII_P " Port. The second SID shares them with:\n\n"
                .ASCII_P "   DE00: RR-Net and many cartridges\n"
                .ASCII_P "   DF00: REU and many cartridges\n\n"
                .ASCII_P " If such a device is active, both of them\n"
                .ASCII_P " react to the same commands: You hear\n"
                .ASCII_P " noise, or the C64 crashes.\n\n"
                .ASCII_W " D420 and D500 do not have this problem.\n"
WRN_HDMI_RAW    .ASCII_P "\n HDMI Frame Sync: Raw\n\n"
                .ASCII_P " Raw sends the picture with the frame rate\n"
                .ASCII_P " of a real C64: PAL 50.1 Hz, NTSC 59.8 Hz.\n"
                .ASCII_P " Not every TV or monitor can show this: The\n"
                .ASCII_P " screen might stay black, and then you do\n"
                .ASCII_P " not see this menu either.\n\n"
                .ASCII_P " If it is still black after five seconds,\n"
                .ASCII_P " press these two keys:\n\n"
                .ASCII_P "     Cursor up and then Enter\n\n"
                .ASCII_P " This switches back to Flicker-free. Do it\n"
                .ASCII_P " before you close the menu, because closing\n"
                .ASCII_W " it saves the setting in the config file.\n"
WRN_IEC_1       .ASCII_P "\n IEC: Use hardware port\n\n"
                .ASCII_P " You can connect disk drives and other IEC\n"
                .ASCII_P " devices to the IEC port of the MEGA65.\n\n"
                .ASCII_P " Each device needs a number of its own. If\n"
                .ASCII_P " two drives have the same number, loading\n"
                .ASCII_W " and saving fail.\n\n"
WRN_IEC_0       .ASCII_P " Both drives of the core are off right now:\n"
                .ASCII_W " your devices can use the numbers 8 and 9.\n"
WRN_IEC_8       .ASCII_W " The core itself has a drive 8 right now.\n"
WRN_IEC_9       .ASCII_W " The core itself has a drive 9 right now.\n"
WRN_IEC_89      .ASCII_W " The core itself has drives 8 and 9.\n"
WRN_IEC_2       .ASCII_P " Give your device another number or switch\n"
                .ASCII_P " off the drive of the core: see Drive\n"
                .ASCII_P " Settings in the menu. In the mode 'Disk\n"
                .ASCII_P " Image: If mounted' a drive of the core is\n"
                .ASCII_W " only there while an image is mounted.\n"
WRN_N_R3        .ASCII_P "\n MEGA65 R3 and R3A: REU, cartridge and HDMI\n"
                .ASCII_P " share one memory chip (HyperRAM). This can\n"
                .ASCII_W " lead to minor glitches.\n"
WRN_N_SID_DF00  .ASCII_P "\n CAUTION: Your second SID is set to DF00,\n"
                .ASCII_W " the address of the REU. Change it first.\n"
WRN_N_SID_DE00  .ASCII_P "\n CAUTION: Your second SID is set to DE00,\n"
                .ASCII_W " the address of RR-Net. Change it first.\n"
WRN_N_REU       .ASCII_W "\n CAUTION: The simulated REU is on.\n"
WRN_N_RRNET     .ASCII_W "\n CAUTION: The simulated RR-Net is on.\n"
WRN_N_JIFFYDOS  .ASCII_P "\n CAUTION: /c64/jd-c64.bin was not found on\n"
                .ASCII_P " your SD card. Without this file the screen\n"
                .ASCII_W " stays black.\n"
;STRROM_END

#endif
