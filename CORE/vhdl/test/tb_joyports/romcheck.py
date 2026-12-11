#!/usr/bin/env python3
# --------------------------------------------------------------------------------------------------
# Bi-directional joystick ports (GitHub issue #98): the model of the interrupt of the KERNAL in
# tb_chain.vhd against the ROM of the core, used by run.sh
#
#   romcheck.py static   <mif> <tb_chain.vhd>            the static checks below
#   romcheck.py selftest <mif> <tb_chain.vhd>            changed copies of tb_chain.vhd that the
#                                                         static checks have to reject
#   romcheck.py trace    <mif> <trace> ...               the executed instructions of runs of the part
#                                                         kernal (G_TRACE) against the ROM
#
# The procedures scnkey and irq of tb_chain.vhd translate the interrupt of the KERNAL instruction by
# instruction. Every instruction is one statement ins(16#<address>#, <cycles>), ins_sta(16#<address>#,
# <register>, <value>) or ins_ldc(16#<address>#, <register>, <variable>, <name>) with a comment
# "--ROM $<address> <bytes> <mnemonic> [(taken) | (not taken)]".
#
# Static checks (the ROM: CORE/C64_MiSTerMEGA65/rtl/roms/std_C64.mif, the KERNAL at offset $2000):
#   * every statement in the two procedures that takes cycles or accesses the CIA is marked, except the
#     one line of the interrupt sequence of the 6502 ("--6502 interrupt sequence")
#   * the bytes of a marked line are those of the ROM at its address, as many as the instruction has;
#     the address argument of the statement is the address of the marker
#   * the cycles of the statement are those of the 6502: a branch 2 when not taken, 3 when taken, 4 when
#     taken to another page; LDA (zp),Y by ind_cycles of the bench; an access to the CIA (ins_sta,
#     ins_ldc) on an instruction with absolute addressing, of 4 cycles, to the register of its operand
#     ($DC00: C_PRA, $DC01: C_PRB)
#   * flow: within a straight piece of code (marked lines with only assignments between them) every
#     marked line is the successor of the one before it (the next address, the target of a taken
#     branch or a jump, the routine behind a vector of the KERNAL); every marked line is the successor
#     of some marked line (the entry $FF48 excepted), and the successor of every marked line is marked
#   * operands: the value of a comparison with an immediate operand (CMP, CPX, CPY) is the value of the
#     next condition of the bench; a value that the bench stores to the CIA, and a constant that it
#     assigns after a load of an immediate value or after a store, is the value of the register as the
#     ROM loads it in the same straight piece of code
#   * every constant C_ROM_<address> holds the bytes of the ROM at that address
# Trace check: every interrupt starts at $FF48 and ends with RTI; every executed instruction is the
# successor of the one before it on the 6502 (a branch taken exactly when it took more than 2 cycles),
# with the cycles of the marker.
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

import re
import sys

# opcode: (length, cycles); a branch has length 2 and the cycles of its outcome
OPS = {0x48: (1, 3), 0x68: (1, 4), 0x8a: (1, 2), 0x98: (1, 2), 0xa8: (1, 2), 0xaa: (1, 2), 0xba: (1, 2),
       0x38: (1, 2), 0xc8: (1, 2), 0xca: (1, 2), 0x88: (1, 2), 0xe8: (1, 2), 0x0a: (1, 2), 0x2a: (1, 2),
       0x4a: (1, 2), 0x60: (1, 6), 0x40: (1, 6), 0xa9: (2, 2), 0xa0: (2, 2), 0xa2: (2, 2), 0xc9: (2, 2),
       0xc0: (2, 2), 0xe0: (2, 2), 0x29: (2, 2), 0x09: (2, 2), 0x49: (2, 2), 0xe9: (2, 2), 0x85: (2, 3),
       0x84: (2, 3), 0x86: (2, 3), 0xa5: (2, 3), 0xa4: (2, 3), 0xa6: (2, 3), 0xc4: (2, 3), 0xe6: (2, 5),
       0xb1: (2, 5), 0x8d: (3, 4), 0x8c: (3, 4), 0x8e: (3, 4), 0xad: (3, 4), 0xac: (3, 4), 0xae: (3, 4),
       0xcd: (3, 4), 0xec: (3, 4), 0x0d: (3, 4), 0x2c: (3, 4), 0xce: (3, 6), 0xbd: (3, 4), 0x9d: (3, 5),
       0x4c: (3, 3), 0x6c: (3, 5), 0x20: (3, 6)}
BRANCH = {0x10, 0x30, 0x50, 0x70, 0x90, 0xb0, 0xd0, 0xf0}
ACCESS = {0x8d: "A", 0x8e: "X", 0xad: None, 0xae: None, 0xcd: None, 0xec: None}   # absolute, with the
REGS = {0xdc00: "C_PRA", 0xdc01: "C_PRB"}                                             # register stored
VECTORS = {0x028f: 0xeb48, 0x0314: 0xea31}     # set by the KERNAL at its start ($E522, $FD15)
ENTRY = 0xff48
# which registers an instruction leaves unknown (A, X, Y), apart from the loads of immediate values
CHANGES = {0x68: "A", 0x0a: "A", 0x2a: "A", 0x4a: "A", 0x29: "A", 0x09: "A", 0x49: "A", 0xe9: "A",
           0xa5: "A", 0xad: "A", 0xb1: "A", 0xbd: "A", 0x0d: "A", 0xc8: "Y", 0x88: "Y", 0xa4: "Y",
           0xac: "Y", 0xe8: "X", 0xca: "X", 0xa6: "X", 0xae: "X", 0xba: "X"}
CTRL = re.compile(r"^\s*(if\b|elsif\b|else\b|end\s+if\b|loop\b|while\b|end\s+loop\b|exit\b|for\b|"
                  r"begin\b|return\b|scnkey\s*;)")
MARK = re.compile(r"^(.*?)--ROM \$([0-9A-F]{4})((?: [0-9a-f]{2})+)\s+(.*)$")
TIMING = re.compile(r"\b(idle|sta|lda|lda_cmp|ins|ins_sta|ins_ldc)\s*\(")


def load_rom(mif):
    mem = {}
    for line in open(mif):
        m = re.match(r"\s*\[([0-9A-Fa-f]+)\.\.([0-9A-Fa-f]+)\]\s*:\s*([0-9A-Fa-f]+);", line)
        if m:
            for a in range(int(m.group(1), 16), int(m.group(2), 16) + 1):
                mem[a] = int(m.group(3), 16)
            continue
        m = re.match(r"\s*([0-9A-Fa-f]+)\s*:\s*([0-9A-Fa-f]+);", line)
        if m:
            mem[int(m.group(1), 16)] = int(m.group(2), 16)
    return lambda a: mem.get(0x2000 + a - 0xE000)        # the KERNAL from $E000 at offset $2000


def literal(s):
    """the integer of a VHDL literal (decimal or 16#..#), or None"""
    s = s.strip()
    m = re.fullmatch(r"16#([0-9A-Fa-f_]+)#", s)
    if m:
        return int(m.group(1).replace("_", ""), 16)
    if re.fullmatch(r"\d+", s):
        return int(s)
    return None


def target(addr, b):
    return (addr + 2 + (b[1] - 256 if b[1] > 127 else b[1])) & 0xFFFF


def successor(ins):
    """the address that follows the marked line ins, or None (RTS: any return, RTI: the end)"""
    addr, b, rest = ins["addr"], ins["bytes"], ins["rest"]
    op = b[0]
    if op in BRANCH:
        return target(addr, b) if "(taken)" in rest else addr + 2
    if op in (0x4c, 0x20):
        return b[1] | b[2] << 8
    if op == 0x6c:
        return VECTORS.get(b[1] | b[2] << 8, -1)
    if op in (0x60, 0x40):
        return None
    return addr + len(b)


def procedures(text):
    """the lines of the procedures scnkey and irq"""
    out = []
    for name in ("scnkey", "irq"):
        m = re.search(rf"^\s*procedure {name} is\b.*?^\s*end procedure;", text, re.S | re.M)
        if not m:
            return None
        out.append((name, m.group(0).splitlines()))
    return out


def static_check(rom, text):
    errs = []
    procs = procedures(text)
    if procs is None:
        return ["the procedures scnkey and irq not found"], {}
    marked = []
    n_seq = n_ops = 0
    for name, lines in procs:
        prev = None                      # the marked line before, in the same straight piece of code
        regs = {"A": None, "X": None, "Y": None}
        pending = None                   # (what, value): a constant that the next assignment has to have
        cmp_imm = None                   # the immediate value of the last comparison, for the next condition
        n_irq = 0
        for line in lines:
            code = line.split("--", 1)[0]
            m = MARK.match(line)
            if not m:
                if TIMING.search(code):
                    if "--6502 interrupt sequence" in line and re.fullmatch(r"\s*idle\(7\);\s*", code):
                        n_irq += 1
                    elif not re.match(r"\s*procedure\b", code):
                        errs.append(f"{name}: a statement with cycles or an access without a marker: {code.strip()}")
                if CTRL.match(code):
                    if cmp_imm is not None and re.match(r"\s*(if|elsif|exit)\b", code):
                        vals = [literal(x) for x in re.findall(r"16#[0-9A-Fa-f_]+#|\b\d+\b", code)]
                        if cmp_imm not in vals:
                            errs.append(f"{name}: the condition {code.strip()!r} does not compare with "
                                        f"${cmp_imm:02X}, the operand of the comparison before it")
                        cmp_imm = None
                    prev = None
                    regs = {"A": None, "X": None, "Y": None}
                    pending = None
                    continue
                # the constant that the next line of code assigns after a load of an immediate value (to
                # any variable) or after a store (to a variable k_* of the memory of the KERNAL)
                a = re.match(r"\s*(\w+)\s*:=\s*([^;]+);", code)
                if a and pending is not None and (pending[2] or a.group(1).startswith("k_")):
                    v = literal(a.group(2))
                    if v is not None and v <= 255:
                        if v != pending[1]:
                            errs.append(f"{name}: {a.group(1)} := {a.group(2).strip()} after {pending[0]}, "
                                        f"which gives ${pending[1]:02X}")
                        n_ops += 1
                if code.strip():
                    pending = None
                continue
            pre, addr = m.group(1), int(m.group(2), 16)
            b = [int(x, 16) for x in m.group(3).split()]
            rest = m.group(4)
            ins = {"addr": addr, "bytes": b, "rest": rest, "proc": name}
            marked.append(ins)
            where = f"{name} ${addr:04X} ({rest.strip()})"
            if [rom(addr + i) for i in range(len(b))] != b:
                errs.append(f"{where}: the bytes {' '.join('%02x' % x for x in b)} are not in the ROM "
                            f"({' '.join('%02x' % (rom(addr + i) or 0) for i in range(len(b)))})")
                prev = None
                continue
            op = b[0]
            if op not in OPS and op not in BRANCH:
                errs.append(f"{where}: opcode {op:02x} not in the table of the check")
                prev = None
                continue
            length, cyc = (2, None) if op in BRANCH else OPS[op]
            if len(b) != length:
                errs.append(f"{where}: {len(b)} bytes, the instruction has {length}")
            if op in BRANCH:
                if "(not taken)" in rest:
                    cyc = 2
                elif "(taken)" in rest:
                    cyc = 3 + int((addr + 2) >> 8 != target(addr, b) >> 8)
                else:
                    errs.append(f"{where}: a branch without (taken) or (not taken)")
            c = pre.strip()
            s1 = re.fullmatch(r"ins\(16#([0-9A-F]{4})#,\s*(\d+)\);", c)
            s2 = re.fullmatch(r"ins\(16#([0-9A-F]{4})#,\s*ind_cycles\(.*\)\);", c)
            s3 = re.fullmatch(r"ins_sta\(16#([0-9A-F]{4})#,\s*(C_PR[AB]),\s*(.+)\);", c)
            s4 = re.fullmatch(r"ins_ldc\(16#([0-9A-F]{4})#,\s*(C_PR[AB]),\s*(\w+),\s*\"\w+\"\);", c)
            s = s1 or s2 or s3 or s4
            if not s:
                errs.append(f"{where}: no statement ins, ins_sta or ins_ldc on the line: {c!r}")
                prev = None
                continue
            if int(s.group(1), 16) != addr:
                errs.append(f"{where}: the statement names the address ${int(s.group(1), 16):04X}")
            if s1:
                got = int(s1.group(2))
            elif s2:
                got = cyc
                if op != 0xb1:
                    errs.append(f"{where}: ind_cycles on opcode {op:02x}")
            else:
                got = 4
                if op not in ACCESS or len(b) != 3:
                    errs.append(f"{where}: an access to the CIA on an instruction that is not absolute")
                elif REGS.get(b[1] | b[2] << 8) != s.group(2):
                    errs.append(f"{where}: the access goes to {s.group(2)}, the operand is ${b[1] | b[2] << 8:04X}")
                if s3:
                    v = literal(s3.group(3))
                    reg = ACCESS.get(op)
                    if v is not None:
                        n_ops += 1
                        if regs.get(reg) is None:
                            errs.append(f"{where}: stores the constant {s3.group(3)}, but {reg} is not known here")
                        elif v != regs[reg]:
                            errs.append(f"{where}: stores {s3.group(3)}, the ROM stores {reg} = ${regs[reg]:02X}")
            if got != cyc:
                errs.append(f"{where}: {got} cycles in the bench, {cyc} on the 6502")
            # flow within a straight piece of code
            if prev is not None:
                nxt = successor(prev)
                n_seq += 1
                if nxt is not None and nxt != addr:
                    errs.append(f"{where}: follows ${prev['addr']:04X} ({prev['rest'].strip()}), whose successor "
                                f"is ${nxt:04X}")
            prev = ins if op not in (0x60, 0x40) else None
            # registers and the constants that follow
            pending = None
            if op in (0xa9, 0xa2, 0xa0):
                regs[{0xa9: "A", 0xa2: "X", 0xa0: "Y"}[op]] = b[1]
                pending = (f"${addr:04X} (load of ${b[1]:02X})", b[1], True)
            elif op in (0x85, 0x8d, 0x84, 0x8c, 0x86, 0x8e):
                reg = {0x85: "A", 0x8d: "A", 0x84: "Y", 0x8c: "Y", 0x86: "X", 0x8e: "X"}[op]
                if regs[reg] is not None:
                    pending = (f"${addr:04X} (store of {reg})", regs[reg], False)
            elif op == 0xa8:
                regs["Y"] = regs["A"]
            elif op == 0xaa:
                regs["X"] = regs["A"]
            elif op == 0x8a:
                regs["A"] = regs["X"]
            elif op == 0x98:
                regs["A"] = regs["Y"]
            elif op in CHANGES:
                regs[CHANGES[op]] = None
            cmp_imm = b[1] if op in (0xc9, 0xe0, 0xc0) else (None if op in BRANCH or op in CHANGES else cmp_imm)
            if op in (0xc9, 0xe0, 0xc0):
                n_ops += 1
        if name == "irq" and n_irq != 1:
            errs.append(f"irq: {n_irq} lines of the interrupt sequence, expected 1")
    # every marked line has a marked predecessor (the entry excepted), and its successor is marked
    addrs = {i["addr"] for i in marked}
    returns = {i["addr"] + 3 for i in marked if i["bytes"][0] == 0x20}
    succs = set()
    for i in marked:
        nxt = successor(i)
        if nxt is None:
            if i["bytes"][0] == 0x60:
                succs |= returns
            continue
        succs.add(nxt)
        if nxt not in addrs:
            errs.append(f"{i['proc']} ${i['addr']:04X} ({i['rest'].strip()}): its successor ${nxt:04X} is not marked")
    for a in sorted(addrs - succs - {ENTRY}):
        errs.append(f"${a:04X}: no marked line has it as its successor")
    # the tables
    nc = 0
    for name, hexs in re.findall(r"constant C_ROM_([0-9A-F]{4})\s*:\s*string\s*:=\s*\"([0-9a-f]+)\"", text):
        nc += 1
        a = int(name, 16)
        want = "".join("%02x" % (rom(a + i) or 0) for i in range(len(hexs) // 2))
        if hexs != want:
            errs.append(f"constant C_ROM_{name} differs from the ROM")
    if len(marked) < 150 or nc < 5:
        errs.append(f"only {len(marked)} marked lines and {nc} tables")
    return errs, {"lines": len(marked), "branches": sum(1 for i in marked if i["bytes"][0] in BRANCH),
                  "seq": n_seq, "ops": n_ops, "tables": nc}


# changed copies of tb_chain.vhd that the static checks have to reject: name, old text, new text
SELFTEST = [
    ("a branch of 4 cycles with 3", "ins(16#EAFB#, 4);", "ins(16#EAFB#, 3);"),
    ("a wrong byte", "--ROM $EA96 e0 ff", "--ROM $EA96 e0 fe"),
    ("a byte of a table", 'constant C_ROM_EB81 : string := "14', 'constant C_ROM_EB81 : string := "15'),
    ("the comparison with $FF at $EA96 against 254", "         if x = 255 then", "         if x = 254 then"),
    ("the line of $EB26 deleted", None, "ins(16#EB26#"),
    ("an unmarked idle(60) after $EB28", None, "ins(16#EB28#"),
    ("$7E stored at $EB44 instead of $7F", "ins_sta(16#EB44#, C_PRA, 16#7F#);", "ins_sta(16#EB44#, C_PRA, 16#7E#);"),
    ("the address argument of $EB2A wrong", "ins(16#EB2A#, 4);", "ins(16#EB2B#, 4);"),
    ("an access to $DC01 made to C_PRA", 'ins_ldc(16#EA93#, C_PRB,', 'ins_ldc(16#EA93#, C_PRA,'),
    ("two lines exchanged", None, "swap EB2A EB2D"),
]


def mutate(text, name, old, new):
    if name == "the line of $EB26 deleted":
        lines = text.split("\n")
        idx = [i for i, l in enumerate(lines) if new in l]
        if len(idx) != 1:
            return None
        del lines[idx[0]]
        return "\n".join(lines)
    if name == "an unmarked idle(60) after $EB28":
        lines = text.split("\n")
        idx = [i for i, l in enumerate(lines) if new in l]
        if len(idx) != 1:
            return None
        lines.insert(idx[0] + 1, "            idle(60);")
        return "\n".join(lines)
    if name == "two lines exchanged":
        lines = text.split("\n")
        i = [k for k, l in enumerate(lines) if "ins(16#EB2A#" in l]
        j = [k for k, l in enumerate(lines) if "ins(16#EB2D#" in l]
        if len(i) != 1 or len(j) != 1:
            return None
        lines[i[0]], lines[j[0]] = lines[j[0]], lines[i[0]]
        return "\n".join(lines)
    if text.count(old) < 1:
        return None
    return text.replace(old, new, 1)          # the first place (the path of a scan without a key)


def trace_check(rom, paths):
    errs, n_irq, n_ins = [], 0, 0
    seen = set()
    for p in paths:
        prev = None
        stack = []
        for ln, line in enumerate(open(p), 1):
            line = line.strip()
            if line == "IRQ":
                if prev is not None:
                    errs.append(f"{p}:{ln}: a new interrupt before RTI")
                prev, stack = "start", []
                n_irq += 1
                continue
            a, c = line.split()
            addr, cyc = int(a, 16), int(c)
            n_ins += 1
            op = rom(addr)
            if op not in OPS and op not in BRANCH:
                errs.append(f"{p}:{ln}: ${addr:04X}: opcode {op} not known")
                break
            length = 2 if op in BRANCH else OPS[op][0]
            b = [rom(addr + i) for i in range(length)]
            if prev == "start":
                if addr != ENTRY:
                    errs.append(f"{p}:{ln}: the interrupt starts at ${addr:04X}")
            elif prev is None:
                errs.append(f"{p}:{ln}: an instruction after RTI")
            else:
                pa, pb, pc = prev
                po = pb[0]
                if po in BRANCH:
                    t = target(pa, pb)
                    taken = pc > 2
                    want = t if taken else pa + 2
                    wc = 3 + int((pa + 2) >> 8 != t >> 8) if taken else 2
                    if pc != wc:
                        errs.append(f"{p}:{ln}: the branch at ${pa:04X} took {pc} cycles, the 6502 {wc}")
                elif po in (0x4c, 0x20):
                    want = pb[1] | pb[2] << 8
                    if po == 0x20:
                        stack.append(pa + 3)
                elif po == 0x6c:
                    want = VECTORS.get(pb[1] | pb[2] << 8, -1)
                elif po == 0x60:
                    want = stack.pop() if stack else -1
                else:
                    want = pa + len(pb)
                if addr != want:
                    errs.append(f"{p}:{ln}: ${addr:04X} after ${pa:04X}, the 6502 continues at ${want:04X}")
                    if len(errs) > 20:
                        break
            seen.add(addr)
            prev = None if op == 0x40 else (addr, b, cyc)
        if prev is not None:
            errs.append(f"{p}: ends inside an interrupt")
    return errs, n_irq, n_ins, seen


def main():
    mode, mif = sys.argv[1], sys.argv[2]
    rom = load_rom(mif)
    if mode == "static":
        errs, st = static_check(rom, open(sys.argv[3]).read())
        for e in errs[:30]:
            print("    tb_chain.vhd: " + e)
        print(f"  the interrupt of the KERNAL in tb_chain.vhd against std_C64.mif: {st.get('lines', 0)} marked "
              f"instructions ({st.get('branches', 0)} branches), {st.get('seq', 0)} successions in straight code, "
              f"{st.get('ops', 0)} operands, {st.get('tables', 0)} tables: " +
              ("as in the ROM" if not errs else f"{len(errs)} deviations"))
        return 0 if not errs else 1
    if mode == "selftest":
        text = open(sys.argv[3]).read()
        bad = 0
        for name, old, new in SELFTEST:
            t = mutate(text, name, old, new)
            if t is None:
                print(f"    self-test of the ROM check: {name}: the text to change is not found")
                bad += 1
                continue
            errs, _ = static_check(rom, t)
            if not errs:
                print(f"    self-test of the ROM check: {name}: NOT rejected")
                bad += 1
            else:
                print(f"    self-test of the ROM check: {name}: rejected: {errs[0][:150]}")
        print(f"  {len(SELFTEST)} changed copies of tb_chain.vhd, {len(SELFTEST) - bad} rejected by the ROM check")
        return 0 if bad == 0 else 1
    if mode == "trace":
        errs, n_irq, n_ins, seen = trace_check(rom, sys.argv[3:])
        for e in errs[:20]:
            print("    " + e)
        print(f"  trace of the interrupts of the part kernal: {n_irq} interrupts, {n_ins} instructions, "
              f"{len(seen)} different addresses, every one the successor of the one before on the 6502: " +
              ("yes" if not errs and n_irq > 0 else "NO"))
        return 0 if not errs and n_irq > 0 else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
