; Build wrapper: the old write-cache check of ROSM_SAVE (upstream M2M issue
; #58), which hangs for two or more clean vdrives.
; See rosm_save_test.asm and rosm_save_test.py.
;
; done by sy2002 in 2026 and licensed under GPL v3

#define TESTMODE 1
#include "rosm_save_test.asm"
