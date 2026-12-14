; tb_cpuport (GitHub issue #272): CPU writes to $0000 and $0001 at every position of the raster line
;
; The loop writes the port of the 6510 six times in 29 cycles: twice with STA and four times with
; the two read-modify-write instructions INC and DEC, which write twice each. 29 has no common
; factor with the 63 cycles of a PAL line or the 65 cycles of an NTSC line, so the writes wander
; through all cycles of the line that the CPU gets, and all eight sprites are on at different heights, so
; that they also meet the cycles in which the VIC-II is about to stop the CPU. The values of the
; port do not change, apart from the cycles between the last write of INC and the last write of
; DEC, in which $01 is $38 (all RAM).
;
; Nothing in this program reads the two RAM cells: the screen stays at $0400, the sprite data is
; in the cassette buffer. The bench looks at every one of the writes on the RAM bus.
;
; Start: SYS 49152. Build: cl65 -t none -o portloop.prg portloop.s (cc65 2.19); run.sh compares
; the file with a fresh build if cl65 is installed.
;
; done by sy2002 in 2026 and licensed under GPL v3

        .setcpu "6502"

        .word   start           ; load address of the program file
        .org    $C000

start:  sei
        ldx     #15
:       lda     coords,x        ; positions of the eight sprites
        sta     $d000,x
        dex
        bpl     :-
        ldx     #7
        lda     #$0340 / 64     ; sprite data: the cassette buffer
:       sta     $07f8,x
        dex
        bpl     :-
        lda     #0
        sta     $d010           ; no x position beyond 255
        lda     #$ff
        sta     $d017           ; double height: 42 lines per sprite
        sta     $d015           ; all sprites on

loop:   lda     $01             ; 3 cycles
        sta     $01             ; 3: one write
        lda     $00             ; 3
        sta     $00             ; 3: one write
        inc     $01             ; 5: two writes ($37, then $38)
        dec     $01             ; 5: two writes ($38, then $37)
        nop                     ; 2
        nop                     ; 2
        jmp     loop            ; 3, 29 in all

coords: .byte    40,  50,  70,  80, 100, 110, 130, 140      ; x and y of sprite 0 to 3
        .byte   160, 170, 190, 200, 220, 230, 250,  20      ; x and y of sprite 4 to 7
