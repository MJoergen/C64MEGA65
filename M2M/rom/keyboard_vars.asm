; ****************************************************************************
; MiSTer2MEGA65 (M2M) QNICE ROM
;
; Variables for Keyboard Controller (keyboard.asm): Need to be located in RAM
;
; originally made for gbc4mega65 by sy2002 in 2021
; adpoted for MiSTer2MEGA65 by sy2002 in 2021 and licensed under GPL v3
; ****************************************************************************

; each key represented by one bit in these two words
KEYB_PRESSED    .BLOCK 1                        ; currently pressed
KEYB_NEWKEYS    .BLOCK 1                        ; newly pressed since last..
                                                ; ..call of KEYB_GETKEY

; typematic repeat variables: two words per repeating key (expected to be a
; consecutive block of four words overall starting with KEYB_CDN_T, and the
; _N word of a key needs to follow its _T word directly)
;   _T: value of IO$CYC_MID when the key did its last step
;   _N: 0 = key is not held, otherwise the index of the interval of the
;       repeat profile (see keyboard.asm) that runs right now
KEYB_CDN_T      .BLOCK 1                        ; cursor down
KEYB_CDN_N      .BLOCK 1
KEYB_CUP_T      .BLOCK 1                        ; cursor up
KEYB_CUP_N      .BLOCK 1
