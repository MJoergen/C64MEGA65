; ****************************************************************************
; MiSTer2MEGA65 (M2M) QNICE ROM
;
; MiSTer filter management
;
; The file filters.asm needs the environment of shell.asm.
;
; done by sy2002 in 2022 - 2026 and licensed under GPL v3
; ****************************************************************************

; more details: see M2M/video_filters/README.md
#include "../video_filters/lanczos2_12.asm"
#include "../video_filters/Scan_Br_110_80.asm"

; currently, we only support filters with 4 signed 10-bit integers per line,
; 64 lines, i.e. 256 data points
ASCAL_FILTER_LEN    .EQU 0x0100


; Load the default filter pair into the polyphase RAM of ascal: Lanczos2_12
; horizontal and Scan_Br_110_80 vertical (the "Scanlines" of the menu).
; ASCAL_INIT calls it once at start-up. Later the C64 core loads the filter
; that the user selected (PREP_START, OSM_SEL_POST).
; Details: doc/developers/video.md, section "How the filters are loaded"

LOAD_ASCAL_FLT  SYSCALL(enter, 1)
                MOVE    LANCZOS2_12,    R8
                MOVE    SCAN_BR_110_80, R9
                RSUB    M2M$LOAD_POLYPHASE, 1
                SYSCALL(leave, 1)
                RET
