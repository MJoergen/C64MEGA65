#!/usr/bin/env python3
"""Evaluates the tb_recirq runs (GitHub issue #259).

usage: eval.py <builddir> <mode> <tag> [<tag> ...]

For every run: <tag>.log (events of the bench: REL/S/END per iteration, EV of the REC model, POKE,
TRAP, STAT), <tag>.trc (one line per C64 cycle: 32-tick masks of the port lines, the CPU's pins) and
<tag>.args (the generics of the run). Checks, per iteration of the test and over the whole run:

  R   result: $FA = 0 and $FC = $F0 in every iteration
  C   the CPU's bus cycles against a software model of the 6502 that runs the same memory image:
      every completed cycle (address, R/W, written data, read data from RAM/ROM), every stalled
      cycle (the read is held), no CPU cycle while the core serves a DMA cycle; interrupts are taken
      where the 6502 rule (IRQ low and I clear at the end of the second-to-last cycle of an
      instruction) says, and nowhere else
  P1  /IO2 at the pins: low exactly in ticks 18..31 (+ tick 0 of the next cycle) of the cycles in
      which the CPU completes an access to $DFxx (one tick after the address, issue #259), and in no
      other tick; register 0 read condition
      (/IO2 low, R/W high, A4..A0 = 0) exactly in the two status reads of the iteration
  P2  the interrupt routine runs exactly once per part and stores $D0 (part 1) and $F0 (part 2)
  P3  the REC's register writes are the CPU's writes, in order, none hidden; every REC access is
      served by the core in that cycle with the right data; no CPU cycle between the command write
      and the DMA, none lost after it
  P4  no bus fight; no line released from a driven low; DMA cycles served without a REC access
      touch no I/O address
  P5  every /IRQ low is answered by the interrupt sequence; latency to the sequence and to the
      status read

Runs named <group><digit> are reported together (the three shards of a sweep), with the coverage:
where the command writes, the REC's accesses and the status reads fell relative to the badline
stalls (block position = cycles after the first BA-low cycle of the last badline, 0..42 = BA low).
A per-iteration record goes to iterations_<group>.csv in the build directory.

Runs named rl_n<N>_k<K>_s<S>_d<f|t>_q<Q> are the release matrix (run.sh release): the levels at which
the FPGA releases its port drivers per /DMA tick N, and the result of the test per configuration.
Its verdict: no release of the control transceiver with /IO1, /IO2 or R/W low, and 0 everywhere.
Runs named v_<name> are REC timing variants: a table of what each one changes, no verdict.

Ends with RESULT: PASS or RESULT: FAIL.

done by sy2002 in 2026 and licensed under GPL v3"""
import sys, os, re, collections

build, mode, tags = sys.argv[1], sys.argv[2], sys.argv[3:]
FULL = 0xFFFFFFFF
LINE, FLEN, BLOCK = 63, 63 * 312, 504

layout = {}
for ln in open(os.path.join(build, "layout.txt")):
    k, v = ln.split()
    layout[k] = int(v, 16)
VEC, RES_FA, RES_FC = layout["VEC"], layout["RES_FA"], layout["RES_FC"]
ROM = [int(x, 16) for x in open(os.path.join(build, "roms", "std_C64.mif.hex")).read().split()]
HANDLER, HELPER_CLI, TEST = 0x354E, 0x353D, 0x34A8


def mk(f):
    if f == '1':
        return FULL
    if f == '0':
        return 0
    try:
        return int(f, 16)
    except ValueError:
        return None


def ticks(m):
    """compact list of the ticks set in a mask"""
    out, t = [], 0
    while t < 32:
        if m >> t & 1:
            s = t
            while t < 31 and m >> (t + 1) & 1:
                t += 1
            out.append(str(s) if s == t else f"{s}-{t}")
        t += 1
    return ",".join(out) if out else "-"


def rng(a, b):
    return ((1 << (b + 1)) - 1) & ~((1 << a) - 1)


# ------------------------------------------------------------------------------------------------
# software model of the 6502 (the opcodes the test, the driver and the ROM stub use)
# ------------------------------------------------------------------------------------------------
IMP = {0xAA: 'TAX', 0x8A: 'TXA', 0xA8: 'TAY', 0x98: 'TYA', 0xBA: 'TSX', 0x9A: 'TXS', 0xCA: 'DEX', 0x88: 'DEY',
       0xE8: 'INX', 0xC8: 'INY', 0x18: 'CLC', 0x38: 'SEC', 0x58: 'CLI', 0x78: 'SEI', 0xD8: 'CLD', 0xF8: 'SED',
       0xB8: 'CLV', 0xEA: 'NOP'}
IMM = {0xA9: 'LDA', 0xA2: 'LDX', 0xA0: 'LDY', 0x29: 'AND', 0x09: 'ORA', 0x49: 'EOR', 0xC9: 'CMP', 0xE0: 'CPX', 0xC0: 'CPY'}
ZPR = {0xA5: 'LDA', 0xA6: 'LDX', 0xA4: 'LDY', 0x25: 'AND', 0x05: 'ORA', 0x45: 'EOR', 0xC5: 'CMP', 0x24: 'BIT', 0xE4: 'CPX', 0xC4: 'CPY'}
ZPW = {0x85: 'STA', 0x86: 'STX', 0x84: 'STY'}
ZPM = {0xE6: 'INC', 0xC6: 'DEC'}
ABR = {0xAD: 'LDA', 0xAE: 'LDX', 0xAC: 'LDY', 0x2D: 'AND', 0x0D: 'ORA', 0x4D: 'EOR', 0xCD: 'CMP', 0x2C: 'BIT', 0xEC: 'CPX', 0xCC: 'CPY'}
ABW = {0x8D: 'STA', 0x8E: 'STX', 0x8C: 'STY'}
ABM = {0xEE: 'INC', 0xCE: 'DEC'}
AXR = {0xBD: ('LDA', 'x'), 0xB9: ('LDA', 'y'), 0xBE: ('LDX', 'y'), 0xBC: ('LDY', 'x')}
AXW = {0x9D: ('STA', 'x'), 0x99: ('STA', 'y')}
BRA = {0x10: (0x80, 0), 0x30: (0x80, 1), 0x50: (0x40, 0), 0x70: (0x40, 1), 0x90: (0x01, 0), 0xB0: (0x01, 1),
       0xD0: (0x02, 0), 0xF0: (0x02, 1)}


class Bad(Exception):
    pass


class Cpu:
    def __init__(self, ram):
        self.ram = ram
        self.a = self.x = self.y = 0
        self.s = 0
        self.p = 0x20
        self.pc = None
        self.ddr, self.port = 0x00, 0x3F
        self.poll_cycle = None       # 1-based cycle of the instruction whose end polls the interrupts (None: the second-to-last)
        self.name = '?'

    # memory as the CPU reads it; None = an I/O chip answers (take the data from the trace)
    def rd(self, a):
        if a < 2:
            return ('port', self.ddr if a == 0 else (self.port & self.ddr) | (0x17 & ~self.ddr & 0xFF) | (self.port & 0xC0 & ~self.ddr))
        cfg = (self.port | ~self.ddr) & 7
        if a >= 0xE000 and cfg & 2:
            return ROM[0x2000 + a - 0xE000]
        if 0xD000 <= a < 0xE000 and cfg & 3:
            return None if cfg & 4 else 'chr'
        if 0xA000 <= a < 0xC000 and cfg & 3 == 3:
            return ROM[a - 0xA000]
        return self.ram[a]

    def wr(self, a, v):
        if a == 0:
            self.ddr = v
        elif a == 1:
            self.port = v
        cfg = (self.port | ~self.ddr) & 7
        if 0xD000 <= a < 0xE000 and cfg & 3 and cfg & 4:
            return
        self.ram[a] = v

    def nz(self, v):
        self.p = (self.p & 0x7D) | (v & 0x80) | (0 if v else 2)
        return v

    def cmp(self, r, v):
        d = (r - v) & 0xFF
        self.p = (self.p & 0x7C) | (d & 0x80) | (0 if d else 2) | (1 if r >= v else 0)

    def alu(self, name, v):
        if name == 'LDA':
            self.a = self.nz(v)
        elif name == 'LDX':
            self.x = self.nz(v)
        elif name == 'LDY':
            self.y = self.nz(v)
        elif name == 'AND':
            self.a = self.nz(self.a & v)
        elif name == 'ORA':
            self.a = self.nz(self.a | v)
        elif name == 'EOR':
            self.a = self.nz(self.a ^ v)
        elif name == 'CMP':
            self.cmp(self.a, v)
        elif name == 'CPX':
            self.cmp(self.x, v)
        elif name == 'CPY':
            self.cmp(self.y, v)
        elif name == 'BIT':
            self.p = (self.p & 0x3D) | (v & 0xC0) | (0 if self.a & v else 2)
        else:
            raise Bad("alu " + name)

    def reg(self, name):
        return {'STA': self.a, 'STX': self.x, 'STY': self.y}[name]

    def implied(self, n):
        if n == 'TAX':
            self.x = self.nz(self.a)
        elif n == 'TXA':
            self.a = self.nz(self.x)
        elif n == 'TAY':
            self.y = self.nz(self.a)
        elif n == 'TYA':
            self.a = self.nz(self.y)
        elif n == 'TSX':
            self.x = self.nz(self.s)
        elif n == 'TXS':
            self.s = self.x
        elif n == 'DEX':
            self.x = self.nz((self.x - 1) & 0xFF)
        elif n == 'DEY':
            self.y = self.nz((self.y - 1) & 0xFF)
        elif n == 'INX':
            self.x = self.nz((self.x + 1) & 0xFF)
        elif n == 'INY':
            self.y = self.nz((self.y + 1) & 0xFF)
        elif n == 'CLC':
            self.p &= ~1
        elif n == 'SEC':
            self.p |= 1
        elif n == 'CLI':
            self.p &= ~4
        elif n == 'SEI':
            self.p |= 4
        elif n == 'CLD':
            self.p &= ~8
        elif n == 'SED':
            self.p |= 8
        elif n == 'CLV':
            self.p &= ~0x40
        self.p &= 0xFF

    def run(self):
        """generator: yields the expected bus cycle, receives the data of a read.
        ('F', pc): opcode fetch; ('2', pc): second cycle, receives (mode, data) with mode 'N' (address
        pc+1, an instruction) or 'I' (address pc again: interrupt sequence); ('R', addr); ('W', addr, data)"""
        while True:
            pc = self.pc
            self.poll_cycle = None
            op = yield ('F', pc)
            mode, d = yield ('2', pc)
            if mode == 'I':
                self.name = 'IRQ/NMI'
                self.poll_cycle = 0
                yield ('W', 0x100 + self.s, pc >> 8)
                yield ('W', 0x100 + ((self.s - 1) & 0xFF), pc & 0xFF)
                yield ('W', 0x100 + ((self.s - 2) & 0xFF), (self.p & 0xEF) | 0x20)
                self.s = (self.s - 3) & 0xFF
                self.p |= 4
                lo = yield ('V', 0xFFFE)       # $FFFE (IRQ) or $FFFA (NMI): the checker tells by the address
                hi = yield ('V', 0xFFFF)
                self.pc = lo | hi << 8
                continue
            pc2 = (pc + 2) & 0xFFFF
            if op in IMP:
                self.name = IMP[op]
                self.implied(IMP[op])
                self.pc = (pc + 1) & 0xFFFF
            elif op in IMM:
                self.name = IMM[op] + ' #'
                self.alu(IMM[op], d)
                self.pc = pc2
            elif op in ZPR:
                self.name = ZPR[op] + ' zp'
                v = yield ('R', d)
                self.alu(ZPR[op], v)
                self.pc = pc2
            elif op in ZPW:
                self.name = ZPW[op] + ' zp'
                yield ('W', d, self.reg(ZPW[op]))
                self.pc = pc2
            elif op in ZPM or op in ABM:
                if op in ZPM:
                    self.name, a = ZPM[op] + ' zp', d
                    self.pc = pc2
                else:
                    self.name = ABM[op] + ' abs'
                    h = yield ('R', pc2)
                    a = d | h << 8
                    self.pc = (pc + 3) & 0xFFFF
                v = yield ('R', a)
                yield ('W', a, v)
                v = (v + (1 if self.name.startswith('INC') else -1)) & 0xFF
                self.nz(v)
                yield ('W', a, v)
            elif op in ABR:
                self.name = ABR[op] + ' abs'
                h = yield ('R', pc2)
                v = yield ('R', d | h << 8)
                self.alu(ABR[op], v)
                self.pc = (pc + 3) & 0xFFFF
            elif op in ABW:
                self.name = ABW[op] + ' abs'
                h = yield ('R', pc2)
                yield ('W', d | h << 8, self.reg(ABW[op]))
                self.pc = (pc + 3) & 0xFFFF
            elif op in AXR or op in AXW:
                n, r = AXR[op] if op in AXR else AXW[op]
                self.name = n + ' abs,' + r
                h = yield ('R', pc2)
                base = d | h << 8
                ea = (base + (self.x if r == 'x' else self.y)) & 0xFFFF
                wrong = (base & 0xFF00) | (ea & 0xFF)
                if op in AXW:
                    yield ('R', wrong)
                    yield ('W', ea, self.reg(n))
                else:
                    if wrong != ea:
                        yield ('R', wrong)
                    v = yield ('R', ea)
                    self.alu(n, v)
                self.pc = (pc + 3) & 0xFFFF
            elif op in BRA:
                self.name = 'Bxx'
                bit, want = BRA[op]
                if (1 if self.p & bit else 0) == want:
                    tgt = (pc2 + (d - 256 if d & 0x80 else d)) & 0xFFFF
                    if tgt >> 8 == pc2 >> 8:
                        self.poll_cycle = 1          # a taken branch without page crossing polls after its first cycle
                        yield ('B', pc2, tgt)        # a 6502 reads PC+2 here, the T65 reads the branch target
                    else:
                        yield ('R', pc2)
                        yield ('R', (pc2 & 0xFF00) | (tgt & 0xFF))
                    self.pc = tgt
                else:
                    self.pc = pc2
            elif op == 0x4C:
                self.name = 'JMP'
                h = yield ('R', pc2)
                self.pc = d | h << 8
            elif op == 0x6C:
                self.name = 'JMP ()'
                h = yield ('R', pc2)
                ptr = d | h << 8
                lo = yield ('R', ptr)
                hi = yield ('R', (ptr & 0xFF00) | ((ptr + 1) & 0xFF))
                self.pc = lo | hi << 8
            elif op == 0x20:
                self.name = 'JSR'
                yield ('R', 0x100 + self.s)
                yield ('W', 0x100 + self.s, pc2 >> 8)
                yield ('W', 0x100 + ((self.s - 1) & 0xFF), pc2 & 0xFF)
                self.s = (self.s - 2) & 0xFF
                h = yield ('R', pc2)
                self.pc = d | h << 8
            elif op == 0x60:
                self.name = 'RTS'
                yield ('R', 0x100 + self.s)
                lo = yield ('R', 0x100 + ((self.s + 1) & 0xFF))
                hi = yield ('R', 0x100 + ((self.s + 2) & 0xFF))
                self.s = (self.s + 2) & 0xFF
                ret = lo | hi << 8
                yield ('R', ret)
                self.pc = (ret + 1) & 0xFFFF
            elif op == 0x40:
                self.name = 'RTI'
                yield ('R', 0x100 + self.s)
                p = yield ('R', 0x100 + ((self.s + 1) & 0xFF))
                self.p = (p & 0xCF) | 0x20
                lo = yield ('R', 0x100 + ((self.s + 2) & 0xFF))
                hi = yield ('R', 0x100 + ((self.s + 3) & 0xFF))
                self.s = (self.s + 3) & 0xFF
                self.pc = lo | hi << 8
            elif op in (0x48, 0x08):
                self.name = 'PHA' if op == 0x48 else 'PHP'
                yield ('W', 0x100 + self.s, self.a if op == 0x48 else self.p | 0x30)
                self.s = (self.s - 1) & 0xFF
                self.pc = (pc + 1) & 0xFFFF
            elif op in (0x68, 0x28):
                self.name = 'PLA' if op == 0x68 else 'PLP'
                yield ('R', 0x100 + self.s)
                v = yield ('R', 0x100 + ((self.s + 1) & 0xFF))
                self.s = (self.s + 1) & 0xFF
                if op == 0x68:
                    self.a = self.nz(v)
                else:
                    self.p = (v & 0xCF) | 0x20
                self.pc = (pc + 1) & 0xFFFF
            elif op == 0x00:
                self.name = 'BRK'
                yield ('W', 0x100 + self.s, pc2 >> 8)
                yield ('W', 0x100 + ((self.s - 1) & 0xFF), pc2 & 0xFF)
                yield ('W', 0x100 + ((self.s - 2) & 0xFF), self.p | 0x30)
                self.s = (self.s - 3) & 0xFF
                self.p |= 4
                lo = yield ('R', 0xFFFE)
                hi = yield ('R', 0xFFFF)
                self.pc = lo | hi << 8
            else:
                raise Bad(f"opcode ${op:02X} at ${pc:04X} is not in the model")


# ------------------------------------------------------------------------------------------------
# one run
# ------------------------------------------------------------------------------------------------
class Run:
    pass


def analyze(tag):
    r = Run()
    r.tag = tag
    r.args = open(os.path.join(build, tag + ".args")).read().split() if os.path.exists(os.path.join(build, tag + ".args")) else []
    gen = dict(a[2:].split("=", 1) for a in r.args if a.startswith("-g"))
    r.gen = gen
    ram = bytearray(int(x, 16) for x in open(os.path.join(build, gen.get("RAM_FILE", "ram_don.hex"))).read().split())
    r.branch_dummy = collections.Counter()  # third cycle of a taken branch: False = reads PC+2, True = reads the target
    r.anom = collections.OrderedDict()      # kind -> [text]
    r.note = collections.OrderedDict()

    def anom(kind, text):
        r.anom.setdefault(kind, []).append(text)

    def note(kind, text):
        r.note.setdefault(kind, []).append(text)

    # ---- log ----
    rel, send, sline, ev, pokes, stat, traps, oe = {}, {}, {}, [], collections.defaultdict(list), {}, [], []
    r.maptxt = ""
    for ln in open(os.path.join(build, tag + ".log"), errors="replace"):
        m = re.search(r'\(report note\): (\w+) (\S+) (.*)$', ln)
        if not m:
            if "error" in ln.lower() or "failure" in ln.lower():
                anom("SIMERROR", ln.strip()[:200])
            continue
        k, rest = m.group(1), m.group(3).split()
        if k == "EV":
            ev.append((int(rest[0]), int(rest[1]), rest[2], rest[3:]))
        elif k == "REL":
            rel[int(rest[0])] = dict(n=int(rest[2]), pos=int(rest[4]), j=int(rest[6]), spred=int(rest[8]), fill=rest[10] == '1')
        elif k == "S":
            sline[int(rest[0])] = dict(n=int(rest[2]), pos=int(rest[4]), sb=int(rest[10]), pred=int(rest[12]))
        elif k == "END":
            send[int(rest[0])] = dict(n=int(rest[2]), fa=int(rest[4], 16), fc=int(rest[6], 16))
        elif k == "POKE":
            pokes[int(rest[0])].append((int(rest[1], 16), int(rest[2], 16)))
        elif k == "STAT":
            stat[rest[0]] = int(rest[1])
        elif k == "TRAP":
            traps.append(" ".join(rest))
        elif k == "MAP":
            r.maptxt = m.group(3)
        elif k == "OE":
            if rest[2] == 'C':
                oe.append((int(rest[0]), int(rest[1]), 'C', None, rest[4], rest[3]))
            else:
                oe.append((int(rest[0]), int(rest[1]), rest[2], rest[3], rest[4], rest[5] if len(rest) > 5 else "????"))
        elif k in ("TIMEOUT", "MAPMIS"):
            anom(k, m.group(3))
        elif k == "TURBOVIOL":
            anom("TURBO", m.group(3))
    r.stat, r.rel, r.send, r.sline, r.ev = stat, rel, send, sline, ev
    for t in traps:
        anom("TRAP", t)
    if "iterations" not in stat:
        anom("SIMERROR", "the run did not end with its statistics")
    fb, lb = stat.get("fb", -1), stat.get("lb", -1)
    r.fb, r.lb = fb, lb
    for k in ("map_mismatches", "mispredictions", "todo"):
        if stat.get(k, 0):
            anom("BENCH", f"{k} = {stat[k]}")
    # the monitors of the turbo mode (tb_turbo_mon): these runs have it off, so no CPU access ever waits for a
    # clean 1 MHz cycle (core_cpu_deferred is constantly '0', see fpga64_sid_iec.vhd) and nothing is violated
    for k in ("turbo_cycles", "deferred_ticks", "viol_deferred_in_dma", "viol_select_after_turbo", "viol_rw_deferred"):
        if stat.get(k, -1) != 0:
            anom("TURBO", f"{k} = {stat.get(k)} with the turbo mode off")
    bamap = None
    if gen.get("BAMAP_FILE"):
        bamap = [x == '1' for x in open(os.path.join(build, gen["BAMAP_FILE"])).read().split()]

    def bpos(pos):
        """block position (cycles after the first BA-low cycle of the last badline) or None in the border"""
        if fb < 0 or pos < fb - BLOCK + 43 or pos >= lb + BLOCK:
            return None
        return (pos - fb) % BLOCK

    # ---- trace: CPU model and port checks, cycle by cycle ----
    cpu = Cpu(ram)
    g = None
    exp = None
    ev_by_n = collections.defaultdict(list)
    for e in ev:
        ev_by_n[e[0]].append(e)
    iters = collections.OrderedDict()      # iteration -> record
    cur = None                             # record of the running iteration
    prev = None                            # previous cycle: dict of what the next line needs
    icyc = []                              # completed cycles of the running instruction: (irq_n, I)
    exp_irq = False                        # the 6502 rule expects an interrupt at the next boundary
    fetch_n = None
    instr = None                           # (n, pc, name) of the running instruction
    pend_wr = collections.deque()          # CPU writes to $DFxx not yet seen as REC events
    n_cyc = n_cpu = n_stall = n_dma = 0
    irq_low_since = None                   # (n, tick) of the falling edge of /IRQ at the pin
    irq_taken_n = None
    status_reads = []                      # per run: (n, value, stalled before, bp)
    stalled_here = 0                       # consecutive stalled cycles of the pending CPU cycle
    stall_log = []                         # (n, addr) of the stalled cycles of the pending CPU cycle
    lat_seq, lat_rd = [], []
    last_cmd = None                        # (n, value) of the last CPU write to $DF01
    dma = None                             # running DMA: dict
    rd0_ok = set()                         # cycles whose register 0 read condition is a CPU read
    released = {}                          # line -> level when the FPGA released it
    f = open(os.path.join(build, tag + ".trc"))
    pmask = None                           # masks of the previous line
    for ln in f:
        F = ln.split()
        if len(F) != 41:
            anom("TRACE", f"malformed line: {ln[:60]}")
            continue
        n, cy, cx, pos = int(F[0]), int(F[1]), int(F[2]), int(F[3])
        F = F[1:]
        M = [mk(x) for x in F[3:30]]
        if None in M:
            if cur is not None:
                anom("TRACE", f"n {n}: metavalue in a mask")
            pmask = None
            continue
        (m_io2, m_io1, m_rw, m_ba, m_dma, m_irq, m_coe, m_aoe, m_doe, m_rao, m_rdo, m_fa, m_frw, m_fd, m_dact, m_hb,
         m_dmac, m_iof, m_ioe, m_aec, m_gr, m_rwe, m_cba, m_rd0, m_achg, m_dchg, m_phi) = M
        en, rdy, we, irq_n, nmi_n = (c == '1' for c in F[34])
        try:
            addr, do, rst = (int(x, 16) for x in (F[35], F[36], F[38]))
        except ValueError:
            if cur is not None:
                anom("TRACE", f"n {n}: metavalue in {F[35:39]}")
            pmask = None
            continue
        # address lines with undefined bits: the VIC-II's refresh counter has no reset value in the
        # simulation, and its refresh address $3Fxx is what a released address bus holds during a stall
        ram_io = F[33][0] in 'DXU'      # the page may be I/O
        a20, a30, ram_a = (int(re.sub('[^0-9A-F]', '0', x), 16) for x in (F[30], F[31], F[33]))
        try:
            d30 = int(F[32], 16)
        except ValueError:
            d30 = -1                    # undefined data lines (an undefined VIC-II register in the simulation)
        try:
            di = int(F[37], 16)
        except ValueError:
            di = -1
        it = int(F[39][:-1])
        in_it = F[39][-1] == '1'
        bp = bpos(pos)
        n_cyc += 1
        for a, v in pokes.get(n, ()):
            ram[a] = v
        if in_it and (cur is None or cur['it'] != it):
            cur = dict(it=it, n0=n, handler=[], fc=[], cmdw=[], rd0=[], acc=[], irqseq=[], io2cyc=0, regw=0,
                       pre_dma=[], post_dma=[], stalled_rd0=[], dmacyc=0, idle_dma=[])
            iters[it] = cur
        rec = cur if in_it or (cur is not None and n <= cur.get('n_end', n) + 1) else None

        # ---------- CPU model ----------
        if g is None:
            if en and rdy and not we and addr == layout["RESET"]:
                cpu.pc = addr
                g = cpu.run()
                exp = next(g)
        complete = en and (rdy or we)
        if g is not None:
            if not en:
                n_dma += 1
            elif not complete:
                n_stall += 1
                stalled_here += 1
                stall_log.append((n, addr))
                if exp[0] == 'W' or (exp[0] == 'B' and addr not in exp[1:]) or (exp[0] not in '2B' and addr != exp[1]):
                    anom("CPU", f"n {n}: stalled cycle at ${addr:04X}, the model expects {exp}")
            else:
                n_cpu += 1
                try:
                    kind = exp[0]
                    if kind == 'W':
                        if not we or addr != exp[1] or do != exp[2]:
                            raise Bad(f"expected write ${exp[2]:02X} to ${exp[1]:04X}, the CPU does {'write' if we else 'read'} ${addr:04X} (${do:02X})")
                        cpu.wr(addr, do)
                        data = None
                    else:
                        if we:
                            raise Bad(f"expected a read of ${exp[1]:04X}, the CPU writes ${do:02X} to ${addr:04X}")
                        mode = 'N'
                        if kind == '2':
                            if addr == (exp[1] + 1) & 0xFFFF:
                                mode = 'N'
                            elif addr == exp[1]:
                                mode = 'I'
                            else:
                                raise Bad(f"second cycle of the instruction at ${exp[1]:04X} reads ${addr:04X}")
                        elif kind == 'V':
                            if addr not in (exp[1], exp[1] - 4):
                                raise Bad(f"vector fetch reads ${addr:04X}")
                            if addr < 0xFFFE:
                                anom("NMI", f"n {n}: NMI sequence")
                        elif kind == 'B':
                            if addr not in exp[1:]:
                                raise Bad(f"third cycle of the taken branch reads ${addr:04X}")
                            r.branch_dummy[addr == exp[2] and exp[1] != exp[2]] += 1
                        elif addr != exp[1]:
                            raise Bad(f"expected a read of ${exp[1]:04X}, the CPU reads ${addr:04X}")
                        mv = cpu.rd(addr)
                        if isinstance(mv, tuple):
                            data = mv[1]
                        elif mv is None or mv == 'chr':
                            data = di
                            if di < 0:
                                data = 0
                                if not (0xD000 <= addr < 0xD400):
                                    anom("CPU", f"n {n}: undefined read data from ${addr:04X}")
                        else:
                            data = mv
                            if di != mv:
                                raise Bad(f"read of ${addr:04X} returns ${di:02X}, the memory image holds ${mv:02X}")
                    # bookkeeping before the model moves on
                    if kind == 'F':
                        # boundary: the previous instruction is complete
                        if instr is not None and icyc:
                            pc_ = cpu.poll_cycle
                            idx = (len(icyc) - 1) if pc_ is None else pc_
                            exp_irq = idx >= 1 and (not icyc[idx - 1][0]) and (not icyc[idx - 1][1])
                        icyc = []
                        fetch_n = n
                    if kind == '2':
                        if mode == 'I':
                            instr = (fetch_n, exp[1], 'INT')
                            if not exp_irq:
                                note("IRQRULE", f"n {fetch_n}: interrupt sequence at ${exp[1]:04X} although the rule does not expect it (iteration {it})")
                            if rec is not None:
                                rec['irqseq'].append(fetch_n)
                            irq_taken_n = fetch_n
                            if irq_low_since is not None:
                                lat_seq.append(((fetch_n - irq_low_since[0]) * 32 - irq_low_since[1], it))
                        else:
                            instr = (fetch_n, exp[1], None)
                            if exp_irq:
                                note("IRQRULE", f"n {fetch_n}: no interrupt sequence before the instruction at ${exp[1]:04X} although the rule expects one (iteration {it})")
                            if exp[1] == HANDLER and rec is not None:
                                rec['handler'].append(fetch_n)
                        nxt = g.send((mode, data))
                    else:
                        nxt = g.send(data)
                    icyc.append((irq_n, bool(cpu.p & 4)))
                    # accesses to the REC's page as the CPU intends them
                    if addr >> 8 == 0xDF:
                        if we:
                            pend_wr.append((n, addr & 0x1F, do))
                            if rec is not None:
                                rec['regw'] += 1
                            if addr & 0x1F == 1:
                                last_cmd = (n, do)
                                if rec is not None:
                                    rec['cmdw'].append(dict(n=n, v=do, bp=bp, pos=pos, balow=not (m_cba >> 31 & 1)))
                        elif addr & 0x1F == 0:
                            rd0_ok.add(n)
                            if rec is not None:
                                rec['rd0'].append(dict(n=n, v=di, bp=bp, pos=pos, stalled=stalled_here))
                            status_reads.append((n, di, stalled_here, bp))
                            if irq_low_since is not None:
                                lat_rd.append(((n - irq_low_since[0]) * 32 + 30 - irq_low_since[1], it))
                    if we and addr == 0x00FC and rec is not None:
                        rec['fc'].append((n, do, instr[1] if instr else 0))
                    exp = nxt
                    stalled_here = 0
                    stall_log = []
                except Bad as e:
                    anom("CPU", f"n {n} line {cy} cycle {cx} iteration {it}: {e} (instruction at ${instr[1] if instr else 0:04X} {cpu.name})")
                    g = None            # the model is lost: resynchronize is not attempted
                except StopIteration:
                    g = None
        # ---------- port: /IO2 and the register 0 read condition ----------
        cpu_df = g is not None and complete and addr >> 8 == 0xDF
        io2_low = ~m_io2 & FULL
        want = rng(18, 31) if cpu_df else 0            # asserted one tick after the address (issue #259)
        if prev is not None and prev['cpu_df']:
            want |= 1
        if io2_low != want:
            anom("IO2", f"n {n} line {cy} cycle {cx} iteration {it}: /IO2 low in ticks {ticks(io2_low)}, expected {ticks(want)}"
                        f" (CPU {'completes' if complete else 'stalled' if en else 'off'} ${addr:04X} {'W' if we else 'R'})")
        if rec is not None and io2_low & rng(17, 31):
            rec['io2cyc'] += 1
        want0 = rng(18, 31) if (cpu_df and not we and addr & 0x1F == 0) else 0
        if prev is not None and prev['rd0cyc']:
            want0 |= 1
        if m_rd0 != want0:
            anom("RD0", f"n {n} line {cy} cycle {cx} iteration {it}: register 0 read condition in ticks {ticks(m_rd0)}, expected {ticks(want0)}")
        if cpu_df:
            if m_achg & rng(18, 31):
                anom("ADDRSTABLE", f"n {n}: address changes in ticks {ticks(m_achg & rng(18, 31))} of a $DFxx access")
            if a30 != addr:
                anom("ADDRSTABLE", f"n {n}: the pins show ${a30:04X} at tick 30, the CPU addresses ${addr:04X}")
            if we and (m_dchg & rng(18, 31) or d30 != do):
                anom("DATASTABLE", f"n {n}: write data ${d30:02X} at tick 30 (CPU ${do:02X}), changes in ticks {ticks(m_dchg & rng(18, 31))}")
            if not we and d30 != di:
                anom("DATASTABLE", f"n {n}: the CPU reads ${di:02X}, the pins show ${d30:02X} at tick 30")
        if prev is not None and prev['cpu_df']:
            if m_achg & 1:
                anom("ADDRSTABLE", f"n {n}: address changes in tick 0, while /IO2 is still low")
            if prev['we'] and m_dchg & 1:
                anom("DATASTABLE", f"n {n}: write data changes in tick 0, while /IO2 is still low")
        # a stalled CPU read of the REC's page must not reach the port (the PLA masks I/O reads with BA low)
        if g is not None and en and not complete and addr >> 8 == 0xDF:
            if rec is not None:
                rec['stalled_rd0'].append(dict(n=n, bp=bp, cba=m_cba, aec=m_aec, hb=m_hb, a30=a30))
        # ---------- port: fights and released lines ----------
        for nm, m in (("address", m_fa), ("R/W", m_frw), ("data", m_fd)):
            if m:
                anom("FIGHT", f"n {n} line {cy} cycle {cx} iteration {it}: {nm} driven by the FPGA and by the REC to different levels in ticks {ticks(m)}")
        # ---------- DMA ----------
        evs = ev_by_n.get(n, ())
        for (_, etick, ek, ea) in evs:
            if ek == "WR":
                if not pend_wr:
                    anom("REGWRITE", f"n {n}: the REC takes a write of ${ea[1]} to register {ea[0]} that the CPU did not perform")
                else:
                    wn, wreg, wv = pend_wr.popleft()
                    if wn != n or wreg != int(ea[0]) or wv != int(ea[1], 16):
                        anom("REGWRITE", f"n {n}: the REC takes ${ea[1]} for register {ea[0]}, the CPU wrote ${wv:02X} to register {wreg} in cycle {wn}")
            elif ek in ("WRHIDDEN", "UNSUPPORTED", "OVERRUN"):
                anom("REGWRITE", f"n {n} tick {etick}: {ek} {' '.join(ea)}")
            elif ek == "DMALOW":
                dma = dict(n_low=n, t_low=etick, acc=[], cpu_before=0, n_cmd=last_cmd[0] if last_cmd else None, it=it)
                if last_cmd is None or last_cmd[0] not in (n, n - 1):
                    anom("DMA", f"n {n}: /DMA falls without a command write in this or the previous cycle")
            elif ek in ("ACC", "HELD"):
                if dma is not None:
                    dma['acc'].append(n)
                served = m_dmac == rng(16, 31)
                a_acc, d_acc = int(ea[0], 16), int(ea[1], 16)
                if ek == "ACC":
                    if rec is not None:
                        rec['acc'].append(dict(n=n, bp=bp, pos=pos, served=served, data=d_acc, want=ram[a_acc]))
                    if not served:
                        anom("UNSERVED", f"n {n} line {cy} cycle {cx} iteration {it}: the REC's access to ${a_acc:04X} is not a DMA cycle of the core"
                                         f" (dma_cycle in ticks {ticks(m_dmac)}, dma_active in {ticks(m_dact)}); the REC latches ${d_acc:02X}, the RAM holds ${ram[a_acc]:02X}")
                    elif d_acc != ram[a_acc]:
                        anom("DMADATA", f"n {n}: the REC latches ${d_acc:02X} from ${a_acc:04X}, the RAM holds ${ram[a_acc]:02X}")
                    if en:
                        anom("CPUINDMA", f"n {n}: the CPU is clocked in the cycle of a REC access")
            elif ek == "DMAHIGH":
                if dma is not None:
                    dma['n_high'], dma['t_high'] = n, etick
            elif ek == "STATUS":
                pass
        # a CPU cycle between the command write and the DMA taking effect; the first CPU cycle after the DMA
        if dma is not None and g is not None:
            if 'first_dact' not in dma:
                if m_dact >> 31 & 1:
                    dma['first_dact'] = n
                elif complete and n > dma['n_cmd']:
                    dma['cpu_before'] += 1
            elif 'n_resume' not in dma and en:
                dma['n_resume'] = n
                last_acc = dma['acc'][-1] if dma['acc'] else None
                d = dict(pre=dma['cpu_before'], start=dma['first_dact'] - dma['n_cmd'],
                         resume=(n - last_acc) if last_acc else None, acc=len(dma['acc']), n=dma['n_cmd'])
                if rec is not None:
                    rec.setdefault('dma', []).append(d)
                dma = None
        if m_dmac:
            if rec is not None:
                rec['dmacyc'] += 1
            if not any(e[2] in ("ACC", "HELD") for e in evs):
                if rec is not None:
                    rec['idle_dma'].append((n, ram_a))
                if ram_io:
                    anom("IDLEDMA", f"n {n} line {cy} cycle {cx}: DMA cycle without a REC access reads the I/O address ${ram_a:04X}")
            if en:
                anom("CPUINDMA", f"n {n}: the CPU is clocked in a DMA cycle")
        if m_rwe and (m_dact >> 28 & 1):
            anom("DMAWRITE", f"n {n} line {cy} cycle {cx}: RAM write to ${ram_a:04X} during a DMA cycle (the test only stashes and verifies)")
        # ---------- /IRQ ----------
        if pmask is not None:
            irq_prev = (m_irq << 1 | (pmask['irq'] >> 31 & 1)) & FULL
            falls = irq_prev & ~m_irq & FULL
            rises = ~irq_prev & m_irq & FULL
            if falls:
                t = (falls & -falls).bit_length() - 1
                if irq_low_since is not None:
                    anom("IRQ", f"n {n}: /IRQ falls twice")
                irq_low_since = (n, t)
                irq_taken_n = None
            if rises:
                if irq_low_since is not None and irq_taken_n is None:
                    anom("IRQLOST", f"n {n} iteration {it}: /IRQ rises again (low since cycle {irq_low_since[0]} tick {irq_low_since[1]}) without an interrupt sequence")
                irq_low_since = None
        pmask = dict(coe=m_coe, io2=m_io2, io1=m_io1, rw=m_rw, ba=m_ba, irq=m_irq)
        prev = dict(cpu_df=cpu_df, we=we, rd0cyc=cpu_df and not we and addr & 0x1F == 0)
        if m_phi != rng(17, 30):
            anom("PHI2", f"n {n}: PHI2 high in ticks {ticks(m_phi)}")
    f.close()
    if g is None:
        anom("CPU", "the software model did not follow the CPU to the end of the run")
    if pend_wr:
        anom("REGWRITE", f"{len(pend_wr)} CPU writes to $DFxx were not taken by the REC, first: cycle {pend_wr[0][0]} register {pend_wr[0][1]}")
    # ---- releases of the port drivers (the bench's monitor): levels driven in the tick before ----
    r.rel_ctrl = collections.Counter()      # (tick, "io2 io1 rw ba" levels, /DMA registered low) -> count
    r.rel_addr = collections.Counter()      # tick -> count
    r.rel_data = collections.Counter()
    for (n, t, kind, val, dq, lv) in oe:
        if kind == 'C':
            r.rel_ctrl[(t, lv, dq)] += 1
            low = [nm for nm, c in zip(("/IO2", "/IO1", "R/W", "BA"), lv) if c == '0']
            if low:
                anom("RELEASEDLOW", f"n {n}: the FPGA releases the control transceiver in tick {t} while it drives {', '.join(low)} low"
                                    f" (cart_in_dma_n_q = {dq})")
        elif kind == 'A':
            r.rel_addr[(t, lv, dq, val[:2] == 'DF')] += 1
        else:
            r.rel_data[(t, lv, dq)] += 1
    r.n_cyc, r.n_cpu, r.n_stall, r.n_dma = n_cyc, n_cpu, n_stall, n_dma
    r.lat_seq, r.lat_rd = lat_seq, lat_rd
    r.iters = iters
    r.bpos = bpos

    # ---- per iteration ----
    r.fail_iters = []
    for it, c in iters.items():
        e = send.get(it)
        s = sline.get(it)
        c['sb'] = s['sb'] if s else None
        c['fill'] = rel[it]['fill'] if it in rel else False
        if e is None:
            anom("RESULT", f"iteration {it} did not end")
            continue
        c['fa'], c['fc_end'] = e['fa'], e['fc']
        bad = []
        if e['fa'] != 0:
            bad.append(f"$FA = {e['fa']}")
        if e['fc'] != 0xF0:
            bad.append(f"$FC = ${e['fc']:02X}")
        if len(c['handler']) != 2:
            bad.append(f"interrupt routine entered {len(c['handler'])} times")
        if len(c['irqseq']) != 2:
            bad.append(f"{len(c['irqseq'])} interrupt sequences")
        hv = [v for (_, v, pc) in c['fc'] if pc == 0x3551]
        if hv != [0xD0, 0xF0]:
            bad.append("the interrupt routine stores " + " ".join(f"${v:02X}" for v in hv))
        if [x['v'] for x in c['rd0']] != [0xD0, 0xF0]:
            bad.append("status reads " + " ".join(f"${x['v']:02X}" for x in c['rd0']))
        if [x['v'] for x in c['cmdw']] != [0xB0, 0xB3]:
            bad.append("command writes " + " ".join(f"${x['v']:02X}" for x in c['cmdw']))
        if c['regw'] != 13:
            bad.append(f"{c['regw']} writes to $DFxx (13 expected)")
        if c['io2cyc'] != 15:
            bad.append(f"/IO2 low in {c['io2cyc']} cycles (15 expected)")
        if len(c['acc']) != 2:
            bad.append(f"{len(c['acc'])} REC accesses (2 expected)")
        for d in c.get('dma', []):
            if d['pre'] != 0:
                bad.append(f"{d['pre']} CPU cycle(s) between the command write and the DMA")
        if len(c.get('dma', [])) != 2:
            bad.append(f"{len(c.get('dma', []))} DMA phases (2 expected)")
        if bad:
            r.fail_iters.append(it)
            wpos = c['cmdw'][0] if c['cmdw'] else None
            anom("ITERATION", f"iteration {it} (S block position {c['sb']}, first command write "
                              + (f"line {wpos['pos'] // LINE} cycle {wpos['pos'] % LINE}" if wpos else "none") + "): " + "; ".join(bad))
    for it in send:
        if it not in iters:
            anom("RESULT", f"iteration {it} has no trace")
    return r


# ------------------------------------------------------------------------------------------------
# report
# ------------------------------------------------------------------------------------------------
def hist(vals):
    c = collections.Counter(vals)
    return " ".join(f"{k}:{c[k]}" for k in sorted(c, key=lambda x: (x is None, x)))


def spans(s):
    """compact ranges of a set of ints"""
    out, s = [], sorted(s)
    k = 0
    while k < len(s):
        e = k
        while e + 1 < len(s) and s[e + 1] == s[e] + 1:
            e += 1
        out.append(str(s[k]) if e == k else f"{s[k]}..{s[e]}")
        k = e + 1
    return " ".join(out) if out else "-"


def write_iterations(group, runs):
    """per-iteration record (iterations_<group>.csv in the build directory)"""
    def f(x, k):
        return "" if x is None else str(x.get(k, ""))
    with open(os.path.join(build, f"iterations_{group}.csv"), "w") as o:
        o.write("run,iteration,border,S_block_pos,cmd1_frame_pos,cmd1_block_pos,cmd1_BA_low,cmd2_frame_pos,cmd2_block_pos,cmd2_BA_low,"
                "acc1_block_pos,acc2_block_pos,status1,status1_block_pos,status1_stalled_cycles,status2,status2_block_pos,status2_stalled_cycles,"
                "FA,FC,handler_entries,irq_sequences,io2_low_cycles,reg_writes,FC_values_stored_by_the_handler\n")
        for r in runs:
            for it, c in r.iters.items():
                g = lambda key, i: c[key][i] if len(c[key]) > i else None
                hv = " ".join("%02X" % v for (_, v, pc) in c['fc'] if pc == 0x3551)
                o.write(",".join(str(x) for x in (
                    r.tag, it, int(c.get('fill', False)), c.get('sb', ""),
                    f(g('cmdw', 0), 'pos'), f(g('cmdw', 0), 'bp'), f(g('cmdw', 0), 'balow'),
                    f(g('cmdw', 1), 'pos'), f(g('cmdw', 1), 'bp'), f(g('cmdw', 1), 'balow'),
                    f(g('acc', 0), 'bp'), f(g('acc', 1), 'bp'),
                    f(g('rd0', 0), 'v'), f(g('rd0', 0), 'bp'), f(g('rd0', 0), 'stalled'),
                    f(g('rd0', 1), 'v'), f(g('rd0', 1), 'bp'), f(g('rd0', 1), 'stalled'),
                    c.get('fa', ""), c.get('fc_end', ""), len(c['handler']), len(c['irqseq']), c['io2cyc'], c['regw'], hv)) + "\n")


def report(group, runs, strict=True):
    write_iterations(group, runs)
    print(f"== {group}: runs {' '.join(r.tag for r in runs)}")
    for r in runs:
        if r.maptxt:
            print(f"   {r.tag}: {r.maptxt}")
            break
    its = [(r, c) for r in runs for c in r.iters.values() if 'fa' in c]
    sweep = [(r, c) for r, c in its if not c['fill']]
    print(f"   iterations {len(its)} ({len(sweep)} of the sweep, {len(its) - len(sweep)} in the border); "
          f"cycles simulated {sum(r.n_cyc for r in runs)}: CPU cycles {sum(r.n_cpu for r in runs)}, stalled {sum(r.n_stall for r in runs)}, DMA {sum(r.n_dma for r in runs)}")
    print(f"   R  results $FA: {hist(c['fa'] for _, c in its)}   $FC at the end: {hist('$%02X' % c['fc_end'] for _, c in its)}")
    print(f"   P2 interrupt routine entries per iteration: {hist(len(c['handler']) for _, c in its)}   interrupt sequences: {hist(len(c['irqseq']) for _, c in its)}")
    print(f"   P1 status reads per iteration: {hist(len(c['rd0']) for _, c in its)}   values: {hist('$%02X' % x['v'] for _, c in its for x in c['rd0'])}"
          f"   cycles with /IO2 low per iteration: {hist(c['io2cyc'] for _, c in its)}")
    print(f"   P3 writes to $DFxx per iteration: {hist(c['regw'] for _, c in its)}   REC accesses: {hist(len(c['acc']) for _, c in its)}"
          f"   CPU cycles between command write and DMA: {hist(d['pre'] for _, c in its for d in c.get('dma', []))}")
    print(f"      first DMA cycle, cycles after the command write: {hist(d['start'] for _, c in its for d in c.get('dma', []))}"
          f"   first CPU cycle, cycles after the last REC access: {hist(d['resume'] for _, c in its for d in c.get('dma', []))}")
    rc = collections.Counter()
    for r in runs:
        rc.update(r.rel_ctrl)
    print("   P4 releases of the BA, R/W, /IO1, /IO2 transceiver by the FPGA (first tick not driven; /IO2 /IO1 R/W BA driven in the tick before): "
          + ("none" if not rc else "  ".join(f"tick {t} levels {lv[0]}{lv[1]}{lv[2]}{lv[3]}{'' if dq == '0' else ' (no DMA)'}: {c}" for (t, lv, dq), c in sorted(rc.items()))))
    ra, rd = collections.Counter(), collections.Counter()
    for r in runs:
        ra.update(r.rel_addr)
        rd.update(r.rel_data)
    print("      releases of the address transceiver (levels of /IO2 /IO1 R/W BA in the tick before): "
          + ("none" if not ra else "  ".join(f"tick {t} levels {lv}{' after $DFxx' if df else ''}{'' if dq == '0' else ' (no DMA)'}: {c}" for (t, lv, dq, df), c in sorted(ra.items()))))
    print("      releases of the data transceiver: "
          + ("none" if not rd else "  ".join(f"tick {t} levels {lv}{'' if dq == '0' else ' (no DMA)'}: {c}" for (t, lv, dq), c in sorted(rd.items()))))
    bd = collections.Counter()
    for r in runs:
        bd.update(r.branch_dummy)
    idle = [x for _, c in its for x in c['idle_dma']]
    print(f"      DMA cycles served without a REC access: {len(idle)}" + (f", pages read: {hist('$%02Xxx' % (a >> 8) for _, a in idle)}" if idle else ""))
    ls = [x for r in runs for x, _ in r.lat_seq]
    lr = [x for r in runs for x, _ in r.lat_rd]
    if ls:
        print(f"   P5 /IRQ low to the first cycle of the interrupt sequence: {min(ls) / 32:.1f}..{max(ls) / 32:.1f} cycles ({len(ls)} interrupts);"
              f" to the PHI2 falling edge of the status read: {min(lr) / 32:.1f}..{max(lr) / 32:.1f} cycles")
    print(f"   C  third cycle of a taken branch reads the branch target (T65) {bd[True]} times, PC+2 (6502) {bd[False]} times")
    # coverage
    fb = runs[0].fb
    if fb >= 0:
        sb = set(c['sb'] for _, c in sweep if c['sb'] is not None and c['sb'] >= 0)
        print(f"   coverage: start of the iteration (S) on {len(sb)} of the 461 block positions with BA high (43..503)"
              + ("" if len(sb) == 461 else f"; missing: {spans(set(range(43, 504)) - sb)}"))
        for label, key, idx in (("command write part 1", 'cmdw', 0), ("command write part 2", 'cmdw', 1), ("REC access part 1", 'acc', 0),
                                ("REC access part 2", 'acc', 1), ("status read part 1", 'rd0', 0), ("status read part 2", 'rd0', 1)):
            s = set(c[key][idx]['bp'] for _, c in its if len(c[key]) > idx and c[key][idx]['bp'] is not None)
            lowc = sorted(x for x in s if x < 43)
            print(f"      {label}: {len(s)} block positions, BA-low cycles hit: {spans(lowc)}, BA-high positions never hit: {spans(set(range(43, 504)) - s)}")
        print(f"      command writes in a cycle with BA low: part 1 {sum(1 for _, c in its if c['cmdw'] and c['cmdw'][0]['balow'])}, "
              f"part 2 {sum(1 for _, c in its if len(c['cmdw']) > 1 and c['cmdw'][1]['balow'])}")
        st = collections.Counter()
        for _, c in its:
            for x in c['stalled_rd0']:
                st[x['bp']] += 1
        print(f"      status reads held by a stall: {sum(1 for _, c in its for x in c['rd0'] if x['stalled'])} "
              f"(stalled cycles with $DF00 on the CPU's address pins, by block position: {hist(k for k in st.elements())})")
        seq = collections.Counter()
        for r in runs:
            for _, c in r.iters.items():
                for n0 in c['irqseq']:
                    seq[n0] += 1
    else:
        print("   coverage: display off, no badline (every iteration sees the same bus)")
    # anomalies
    kinds = collections.OrderedDict()
    for r in runs:
        for k, v in r.anom.items():
            kinds.setdefault(k, []).extend((r.tag, x) for x in v)
    notes = collections.OrderedDict()
    for r in runs:
        for k, v in r.note.items():
            notes.setdefault(k, []).extend((r.tag, x) for x in v)
    for k, v in notes.items():
        print(f"   note {k}: {len(v)}")
        for tg, x in v[:4]:
            print(f"      [{tg}] {x}")
    if not kinds:
        print("   anomalies: none")
    for k, v in kinds.items():
        print(f"   ANOMALY {k}: {len(v)}")
        for tg, x in v[:6]:
            print(f"      [{tg}] {x}")
    return sum(len(v) for v in kinds.values())


def outcome(r):
    """compact result of a run: the $FA values, '!' = anomalies besides the release levels"""
    fa = sorted(set(c.get('fa', -1) for c in r.iters.values()))
    txt = ",".join("?" if x < 0 else str(x) for x in fa) if fa else "-"
    other = [k for k in r.anom if k != "RELEASEDLOW"]
    return txt + ("!" if other else "")


def report_release(rs):
    """the release matrix: /DMA tick N, hold ticks K, status clear mode s, registers during DMA d, interrupt mode q"""
    print("== release: how the core lets go of BA, R/W, /IO1, /IO2 at the start of a DMA, and what a REC makes of it")
    par = {}
    for r in rs:
        m = re.fullmatch(r'rl_n(\d+)_k(\d+)_s(\d)_d([ft])_q(\d)', r.tag)
        par[r.tag] = tuple(int(x) if x.isdigit() else x for x in m.groups())
    ns = sorted(set(p[0] for p in par.values()), key=lambda x: (x != 31, x))
    ks = sorted(set(p[1] for p in par.values()))
    print("   /DMA low at the pin from tick N of the cycle after the command write (31: of the write cycle itself).")
    print("   Releases of the control transceiver per N (first tick not driven; levels of /IO2 /IO1 R/W BA driven in the tick before):")
    for n in ns:
        rc = collections.Counter()
        for r in rs:
            if par[r.tag][0] == n:
                rc.update(r.rel_ctrl)
        tot = sum(rc.values())
        low = sum(c for (t, lv, dq), c in rc.items() if lv[0] == '0' or lv[2] == '0')
        ra = collections.Counter()
        for r in rs:
            if par[r.tag][0] == n:
                for (t, lv, dq, df), c in r.rel_addr.items():
                    ra[(t, lv)] += c
        print(f"      N = {n:2d}: control: " + "  ".join(f"tick {t} levels {lv}: {c}" for (t, lv, dq), c in sorted(rc.items()))
              + f"   -> {low} of {tot} releases with /IO2 or R/W low;  address: " + "  ".join(f"tick {t} levels {lv}: {c}" for (t, lv), c in sorted(ra.items())))
    for q in sorted(set(p[4] for p in par.values())):
        sel = [r for r in rs if par[r.tag][4] == q]
        cols = sorted(set((par[r.tag][2], par[r.tag][3]) for r in sel))
        print(f"   Result $FA of the test (0 = OK, 1 = \"Interrupt Register: err 1\"; ! = other anomalies), status and /IRQ set "
              + ("at the PHI2 edge of the last access" if q == 0 else "with the /DMA release" if q == 1 else "one cycle after the /DMA release") + ":")
        print("      hold K   " + "".join(f"  N={n:<3d}" for n in ns) + "    (columns per N: " +
              " ".join(f"s{s_}{'D' if d_ == 't' else '-'}" for s_, d_ in cols) + "; s = status clear 0 PHI2 edge, 1 /IO2 edge, 2 unclocked; D = registers honored during DMA)")
        for k in ks:
            row = []
            for n in ns:
                cell = []
                for (s_, d_) in cols:
                    rr = [r for r in sel if par[r.tag][:4] == (n, k, s_, d_)]
                    cell.append(outcome(rr[0]) if rr else ".")
                row.append(" ".join(cell))
            if any(c.strip(". ") for c in row):
                print(f"      {'forever' if k >= 100000 else k:>7}   " + "   |   ".join(row))
    bad = [r for r in rs if outcome(r) != "0"]
    print(f"   {len(bad)} of {len(rs)} configurations do not return 0 or show anomalies besides the release level. Anomaly kinds of the failing ones:")
    kinds = collections.Counter()
    for r in bad:
        for k in r.anom:
            kinds[k] += 1
    print("      " + "  ".join(f"{k}: {c} runs" for k, c in kinds.most_common()))
    shown = set()
    for r in sorted(bad, key=lambda r: (outcome(r)[0] != '1', -len(r.anom))):
        key = (outcome(r), tuple(sorted(r.anom)))
        if key in shown or len(shown) >= 5:
            continue
        shown.add(key)
        print(f"   example {r.tag}: $FA {outcome(r)}")
        for k, v in r.anom.items():
            print(f"      {k} ({len(v)}): {v[0]}")
    # verdict: no release of /IO1, /IO2 or R/W at a low level, every configuration returns 0, and the
    # default model (N = 1, K = 0, PHI2-clocked clear, registers hidden, interrupt with the release) is clean
    def name(r):
        n, k, s_, d_, q = par[r.tag]
        return f"N={n} K={'forever' if k >= 100000 else k} s{s_}{'D' if d_ == 't' else '-'} q{q}"
    low = [r for r in rs if any(lv[0] == '0' or lv[1] == '0' or lv[2] == '0' for (t, lv, dq) in r.rel_ctrl)]
    n_low = sum(c for r in rs for (t, lv, dq), c in r.rel_ctrl.items() if lv[0] == '0' or lv[1] == '0' or lv[2] == '0')
    nz = [r for r in rs if outcome(r).rstrip('!') != "0"]
    dflt = [r for r in rs if par[r.tag] == (1, 0, 0, 'f', 1) and r.anom]
    problems = []
    if low:
        problems.append(f"{n_low} releases of the control transceiver with /IO1, /IO2 or R/W low in {len(low)} configurations "
                        f"(/DMA tick N = {', '.join(str(n) for n in ns if any(par[r.tag][0] == n for r in low))})")
    if nz:
        problems.append(f"{len(nz)} configurations do not return 0")
        print(f"   FAIL: {len(nz)} configurations do not return 0: " + "; ".join(f"{name(r)} -> {outcome(r).rstrip('!')}" for r in nz))
    if dflt:
        problems.append("the default model shows anomalies: " + " ".join(f"{k}:{len(v)}" for k, v in dflt[0].anom.items()))
    for p_ in problems:
        if "do not return" not in p_:
            print("   FAIL: " + p_)
    if not problems:
        print(f"   OK: every release of the control transceiver with /IO1, /IO2 and R/W high, all {len(rs)} configurations return 0")
    return problems


def report_variants(rs):
    """one REC timing assumption changed per run, reduced sweep"""
    print("== variants: one REC timing assumption changed against the default model (names ending in _don: display on, reduced sweep; the others: display off)")
    for r in rs:
        its = [c for c in r.iters.values() if 'fa' in c]
        g = " ".join(a[2:] for a in r.args if a.startswith("-g") and not a.startswith(("-gRAM", "-gBAMAP", "-gMASK", "-gFILL", "-gMAX", "-gNO_MAP")))
        dm = [d for c in its for d in c.get('dma', [])]
        rl = sum(c for (t, lv, dq), c in r.rel_ctrl.items() if lv[0] == '0' or lv[2] == '0')
        print(f"   {r.tag[2:]:12s} {g:58s} iterations {len(its):3d}  $FA {hist(c['fa'] for c in its):12s}"
              f" CPU cycles before the DMA {hist(d['pre'] for d in dm):10s} DMA starts +{hist(d['start'] for d in dm):8s}"
              f" CPU resumes +{hist(d['resume'] for d in dm):10s} idle DMA cycles {sum(len(c['idle_dma']) for c in its):3d}"
              f"  released low {rl:3d}  anomalies: " + (" ".join(f"{k}:{len(v)}" for k, v in r.anom.items()) or "none"))
    for r in rs:
        if r.anom:
            print(f"   {r.tag[2:]}:")
            for k, v in r.anom.items():
                for x in v[:2]:
                    print(f"      {k}: {x}")
    return 0


runs = [analyze(t) for t in tags]
groups = collections.OrderedDict()
for r in runs:
    if not r.tag.startswith(("rl_", "v_")):
        groups.setdefault(re.sub(r'\d+$', '', r.tag), []).append(r)
total = 0
for gname, rs in groups.items():
    total += report(gname, rs)
matrix = [r for r in runs if r.tag.startswith("rl_")]
rel_problems = report_release(matrix) if matrix else []
variants = [r for r in runs if r.tag.startswith("v_")]
if variants:
    total += report_variants(variants)
if total or rel_problems:
    print("RESULT: FAIL " + "; ".join(([f"{total} anomalies"] if total else []) + [("release matrix: " + p_) for p_ in rel_problems]))
    sys.exit(1)
if not any(r.iters for r in runs) and not matrix:
    print("RESULT: FAIL no iteration")
    sys.exit(1)
print("RESULT: PASS")
