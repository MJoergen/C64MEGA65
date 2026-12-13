#!/usr/bin/env python3
"""Propeller 1 (P8X32A) PASM disassembler for .binary images (data in, text out; nothing is executed).
usage: pasm_dis.py <file.binary> [start_offset_hex [org_hex [count]]]
Without arguments beyond the file it dumps the header and decodes every long of the object linearly."""
import struct, sys

OPS = {
 0b000000: ('WRBYTE','RDBYTE'), 0b000001: ('WRWORD','RDWORD'), 0b000010: ('WRLONG','RDLONG'),
 0b000011: ('HUBOP','HUBOP'), 0b000100: ('MUL?','MUL?'), 0b000101: ('MULS?','MULS?'), 0b000110: ('ENC?','ENC?'), 0b000111: ('ONES?','ONES?'),
 0b001000: ('ROR','ROR'), 0b001001: ('ROL','ROL'), 0b001010: ('SHR','SHR'), 0b001011: ('SHL','SHL'),
 0b001100: ('RCR','RCR'), 0b001101: ('RCL','RCL'), 0b001110: ('SAR','SAR'), 0b001111: ('REV','REV'),
 0b010000: ('MINS','MINS'), 0b010001: ('MAXS','MAXS'), 0b010010: ('MIN','MIN'), 0b010011: ('MAX','MAX'),
 0b010100: ('MOVS','MOVS'), 0b010101: ('MOVD','MOVD'), 0b010110: ('MOVI','MOVI'), 0b010111: ('JMP','JMPRET'),
 0b011000: ('TEST','AND'), 0b011001: ('TESTN','ANDN'), 0b011010: ('OR','OR'), 0b011011: ('XOR','XOR'),
 0b011100: ('MUXC','MUXC'), 0b011101: ('MUXNC','MUXNC'), 0b011110: ('MUXZ','MUXZ'), 0b011111: ('MUXNZ','MUXNZ'),
 0b100000: ('ADD','ADD'), 0b100001: ('CMP','SUB'), 0b100010: ('ADDABS','ADDABS'), 0b100011: ('SUBABS','SUBABS'),
 0b100100: ('SUMC','SUMC'), 0b100101: ('SUMNC','SUMNC'), 0b100110: ('SUMZ','SUMZ'), 0b100111: ('SUMNZ','SUMNZ'),
 0b101000: ('MOV','MOV'), 0b101001: ('NEG','NEG'), 0b101010: ('ABS','ABS'), 0b101011: ('ABSNEG','ABSNEG'),
 0b101100: ('NEGC','NEGC'), 0b101101: ('NEGNC','NEGNC'), 0b101110: ('NEGZ','NEGZ'), 0b101111: ('NEGNZ','NEGNZ'),
 0b110000: ('CMPS','CMPS'), 0b110001: ('CMPSX','CMPSX'), 0b110010: ('ADDX','ADDX'), 0b110011: ('CMPX','SUBX'),
 0b110100: ('ADDS','ADDS'), 0b110101: ('SUBS','SUBS'), 0b110110: ('ADDSX','ADDSX'), 0b110111: ('SUBSX','SUBSX'),
 0b111000: ('CMPSUB','CMPSUB'), 0b111001: ('DJNZ','DJNZ'), 0b111010: ('TJNZ','TJNZ'), 0b111011: ('TJZ','TJZ'),
 0b111100: ('WAITPEQ','WAITPEQ'), 0b111101: ('WAITPNE','WAITPNE'), 0b111110: ('WAITCNT','WAITCNT'), 0b111111: ('WAITVID','WAITVID'),
}
COND = ['NEVER','IF_NC_AND_NZ','IF_NC_AND_Z','IF_NC','IF_C_AND_NZ','IF_NZ','IF_C_NE_Z','IF_NC_OR_NZ',
        'IF_C_AND_Z','IF_C_EQ_Z','IF_Z','IF_NC_OR_Z','IF_C','IF_C_OR_NZ','IF_C_OR_Z','']
SPR = {0x1F0:'PAR',0x1F1:'CNT',0x1F2:'INA',0x1F3:'INB',0x1F4:'OUTA',0x1F5:'OUTB',0x1F6:'DIRA',0x1F7:'DIRB',
       0x1F8:'CTRA',0x1F9:'CTRB',0x1FA:'FRQA',0x1FB:'FRQB',0x1FC:'PHSA',0x1FD:'PHSB',0x1FE:'VCFG',0x1FF:'VSCL'}
HUB = ['CLKSET','COGID','COGINIT','COGSTOP','LOCKNEW','LOCKRET','LOCKSET','LOCKCLR']

def reg(n):
    return SPR.get(n, '$%03X' % n)

def dis(w):
    op = (w >> 26) & 0x3F
    z = (w >> 25) & 1; c = (w >> 24) & 1; r = (w >> 23) & 1; i = (w >> 22) & 1
    cond = (w >> 18) & 0xF
    d = (w >> 9) & 0x1FF; s = w & 0x1FF
    if cond == 0:
        return 'NOP' if w == 0 else 'NOP?    (cond NEVER, raw %08X)' % w
    name = OPS[op][r]
    src = ('#$%03X' % s) if i else reg(s)
    eff = ''
    if z: eff += ' WZ'
    if c: eff += ' WC'
    if op == 0b010111:      # JMPRET family
        if r == 0:
            if i:   txt = 'JMP     #$%03X' % s
            else:   txt = 'JMP     %s      (indirect; RET if this is a _ret slot)' % reg(s)
        else:
            txt = 'JMPRET  %s, %s   (CALL if D is the _ret slot)' % (reg(d), src)
    elif op == 0b000011:
        if i and s < 8: txt = '%-7s %s' % (HUB[s], reg(d))
        else:           txt = 'HUBOP   %s, %s' % (reg(d), src)
    else:
        txt = '%-7s %s, %s' % (name, reg(d), src)
        # NR/WR deviations worth showing
        natural_r = {0:None,1:None,2:None}.get(op, 1)
        if op in (0b011000,0b011001,0b100001,0b110011): natural_r = None
        if op in (0b110000,0b110001,0b111000,0b111010,0b111011,0b111100,0b111101,0b111110,0b111111):
            natural_r = 0
            if op == 0b111000: natural_r = 1
        if natural_r is not None and r != natural_r:
            eff += ' NR' if r == 0 else ' WR'
    return ('%-13s %s%s' % (COND[cond], txt, eff)).rstrip()

def main():
    fn = sys.argv[1]
    data = open(fn, 'rb').read()
    clkfreq, clkmode, chk, pbase, vbase, dbase, pcurr, dcurr = struct.unpack_from('<IBBHHHHH', data, 0)
    print('; file %s, %d bytes' % (fn, len(data)))
    print('; clkfreq %d Hz, clkmode $%02X, pbase $%04X vbase $%04X dbase $%04X pcurr $%04X dcurr $%04X'
          % (clkfreq, clkmode, pbase, vbase, dbase, pcurr, dcurr))
    objlen, nmeth, nobj = struct.unpack_from('<HBB', data, pbase)
    print('; object at $%04X: length $%04X, methods+1 %d, objects %d' % (pbase, objlen, nmeth, nobj))
    for m in range(nmeth - 1):
        off, loc = struct.unpack_from('<HH', data, pbase + 4 + 4 * m)
        print(';   method %d at object offset $%04X (file $%04X), locals %d' % (m + 1, off, pbase + off, loc))
    start = pbase + 4 + 4 * (nmeth - 1) + 4 * nobj
    org = 0
    count = None
    if len(sys.argv) > 2: start = int(sys.argv[2], 16)
    if len(sys.argv) > 3: org = int(sys.argv[3], 16)
    if len(sys.argv) > 4: count = int(sys.argv[4])
    off = start
    n = 0
    while off + 4 <= len(data) and (count is None or n < count):
        w, = struct.unpack_from('<I', data, off)
        print('%04X  %03X  %08X  %s' % (off, (org + n) & 0x1FF, w, dis(w)))
        off += 4; n += 1

main()
