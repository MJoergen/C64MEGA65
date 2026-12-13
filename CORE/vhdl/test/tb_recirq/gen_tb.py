#!/usr/bin/env python3
"""Generate the tb_recirq bench (issue #259) from the real RTL text.

usage: gen_tb.py <main.vhd> <fpga64_sid_iec.vhd> <cmd-reutest-ml-3000.dis> <outdir>

The bench runs the "Interrupt Register" step of the CMD 1750/1750XL REU test (machine code
$34A8..$3561, taken from the hex bytes of the disassembly at generation time) on the real RTL with
the real CPU, against a behavioral MOS 8726 REC with interrupt logic at the Expansion Port pins,
at every alignment of the test to the raster.

What is generated (into <outdir>):

  fpga64_sid_iec_tb.vhd  The WHOLE fpga64_sid_iec.vhd (entity and architecture as written), with
                         exactly three instances replaced by stubs: sid (sid_top), cia1 and cia2
                         (mos6526; Verilog, GHDL cannot compile them). The stubs keep the CIA
                         interrupt outputs inactive, CIA2 port A = $97 (VIC bank 0) and all read
                         data $FF/$00. The fpga64_rgbcolor LUT is stubbed too. The CPU (cpu_6510
                         with the T65), the sysCycle state machine and all clock enables, the
                         cpuHasBus/phi0 grant, dma_active sampling, the VIC-II, the PLA/bus logic
                         and the color RAM are the real code. Additions: power-up '0' for registers
                         that have no initial value (FPGA GSR), read-only probe assignments to
                         package signals (GHDL 5.1 crashes on external names), the VIC's
                         unconnected debugX/debugY outputs wired to probes, and the two GHDL-only
                         workarounds of tb_vicdma ("when others => null" in the turbo_speed case,
                         a guard around sysCycleDef'succ(preCycle)); none changes the behavior.
  tb_recirq_pkg.vhd      Probe signals.
  tb_recirq.vhd          Top bench. Contains, spliced verbatim from main.vhd: the
                         fpga64_sid_iec_inst instance with its port map, cpu_data_in_proc,
                         c64_ram_we_o, exp_port_we, core_turbo_mode, cart_out_a, cart_out_sel,
                         cart_output_pipeline_proc,
                         cart_quiet_proc, cart_input_pipeline_proc, cart_dotclk_shape_proc,
                         cart_dma_ba_proc,
                         handle_hardware_expansion_proc and
                         handle_cores_expansion_port_signals_proc, with the declarations they need
                         extracted from main.vhd itself; the inputs of the turbo mode (issue #87)
                         are tied to the generics TURBO_MODE and TURBO_SPEED of the bench (0, 0:
                         turbo off). Around them: the C64 RAM (the entity and
                         generics of mega65.vhd), the Expansion Port nets, the behavioral REC, the
                         alignment controller, the monitors of the turbo mode and the trace writers
                         (see the comments there).
  ram_don.hex, ram_spr.hex, ram_doff.hex
                         RAM images: the CMD machine code at $3000, $30CC = 0, the driver at
                         $0810/$0900, a VIC-II register table for display on / display on with
                         eight sprites / display off.
  roms/*.hex             Contents for the dprom instances of fpga64_buslogic. std_C64 is a
                         synthetic KERNAL image (no Commodore code apart from the 19 bytes of the
                         standard IRQ entry sequence at $FF48, which the timing of the test
                         depends on): vectors, IRQ entry, a reset routine that sets $00/$01 and
                         jumps to the driver. Everything else is filler.
  layout.txt             Addresses of the driver for eval.py.

If an anchor disappears from the RTL, this script fails loudly."""
import re, sys, os

main_p, sid_p, dis_p, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
main = open(main_p).read()
sid = open(sid_p).read()


def die(msg):
    sys.exit("gen_tb.py: " + msg)


def strip_comments(s):
    return re.sub(r'--[^\n]*', '', s)


def find(src, a, who, start=0):
    i = src.find(a, start)
    if i < 0:
        die(f"anchor not found in {who}: {a[:70]!r}")
    return i


def between(src, a, b, who):
    i = find(src, a, who)
    j = find(src, b, who, i) + len(b)
    return src[i:j]


def statement(src, a, who):
    """from anchor a to the next ';' (a concurrent assignment)"""
    i = find(src, a, who)
    return src[i:src.index(';', i) + 1]


def paren_end(src, i):
    """index just after the ')' matching the first '(' at or after i (skips comments, strings)"""
    k = src.index('(', i)
    depth = 0
    while True:
        c = src[k]
        if src.startswith('--', k):
            k = src.index('\n', k)
            continue
        if c == '"':
            k = src.index('"', k + 1)
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1


def idents(text):
    t = re.sub(r'"[^"\n]*"', '""', strip_comments(text))
    return set(w.lower() for w in re.findall(r'[A-Za-z]\w*', t))


def parse_decls(region):
    """signal/constant/type/subtype declarations: name -> (order, kind, name, rest)"""
    decls = {}
    for n_st, st in enumerate(strip_comments(region).split(';')):
        s = st.strip()
        if not s:
            continue
        m = re.match(r'signal\s+(.+?)\s*:\s*(.+)$', s, re.S | re.I)
        if m:
            for n in m.group(1).split(','):
                n = n.strip()
                decls[n.lower()] = (n_st, 'signal', n, m.group(2).strip())
            continue
        m = re.match(r'constant\s+(\w+)\s*:\s*(.+)$', s, re.S | re.I)
        if m:
            decls[m.group(1).lower()] = (n_st, 'constant', m.group(1), m.group(2).strip())
            continue
        m = re.match(r'(subtype|type)\s+(\w+)\s+is\s+(.+)$', s, re.S | re.I)
        if m:
            decls[m.group(2).lower()] = (n_st, m.group(1).lower(), m.group(2), m.group(3).strip())
    return decls


def parse_ports(entity_text):
    t = strip_comments(entity_text)
    m = re.search(r'\bport\s*\(', t, re.I)
    body = t[m.end():t.rindex(')')]
    ports = {}
    for n_st, st in enumerate(body.split(';')):
        m = re.match(r'\s*(\w+(?:\s*,\s*\w+)*)\s*:\s*(in|out|inout|buffer)\s+(.+?)\s*$', st, re.S | re.I)
        if m:
            typ = m.group(3).partition(':=')[0].strip()
            for n in m.group(1).split(','):
                ports[n.strip().lower()] = (n_st, m.group(2).lower(), n.strip(), typ)
    return ports


# ------------------------------------------------------------------------------------------------
# 1. fpga64_sid_iec.vhd: the whole file, three instances (and the color LUT) replaced by stubs
# ------------------------------------------------------------------------------------------------
red = sid


def cut_instance(src, label_re, who):
    m = re.search(label_re, src, re.M)
    if not m:
        die(f"instance not found in {who}: {label_re}")
    pm = src.index("port map", m.start())
    end = src.index(';', paren_end(src, pm)) + 1
    return src[:m.start()] + f"-- [tb_recirq] instance '{m.group(0).strip()}' removed, stub at the end of the architecture\n" + src[end:]


for lab in (r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")
if not re.search(r'^cpu\s*:\s*entity\s+work\.cpu_6510', red, re.M):
    die("instance 'cpu: entity work.cpu_6510' not found in fpga64_sid_iec.vhd")
for anchor in ("enable => enableCpu and not dma_active,", "rdy => baLoc,",
               "irq_n => irq_cia1 and irq_vic and irq_n and irq_ext_n,", "nmi_n => irq_cia2 and nmi_n,"):
    if red.count(anchor) != 1:
        die(f"CPU port map line not found exactly once in fpga64_sid_iec.vhd: {anchor}")

# GHDL insists on full coverage of a case over a std_logic_vector (Vivado does not): the turbo_speed
# case covers the four binary values only. Adding "when others" changes nothing for binary values.
old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) != 1:
    die("turbo_speed case ('when \"11\" => turbo_m <= \"111\"; -- unused') not found exactly once")
red = red.replace(old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_recirq] GHDL: full case coverage\n")

# GHDL bound-checks sysCycleDef'succ(CYCLE_CPUF) although the next statement overrides that assignment
# (synthesis never evaluates it). Guarding it keeps the behavior identical.
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("'preCycle <= sysCycleDef'succ(preCycle);' not found exactly once")
red = red.replace(old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_recirq] GHDL bound check\n")

arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]
inits = []


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_recirq] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
red = red[:arch_i] + "library work;\nuse work.tb_recirq_pkg.all;\n\n" + region + red[beg_i:]

old = "\tirq_n => irq_vic\n);"
if red.count(old) != 1:
    die("VIC port map end ('irq_n => irq_vic') not found exactly once in fpga64_sid_iec.vhd")
red = red.replace(old, "\tirq_n => irq_vic,\n\t-- [tb_recirq] unconnected debug outputs wired to probes\n\tdebugX => tb_p_debugX,\n\tdebugY => tb_p_debugY\n);")

STUBS = r'''
-- =====================================================================================
-- [tb_recirq] stubs for the removed instances and read-only probes
-- =====================================================================================
-- fpga64_rgbcolor stub (color LUT for the r/g/b outputs)
r <= x"00"; g <= x"00"; b <= x"00";
-- sid_top stub
sid_do  <= x"00";
audio_l <= (others => '0');
audio_r <= (others => '0');
-- mos6526 stubs: no interrupt, read data $FF, CIA2 port A = $97 (VIC bank 0)
cia1Do   <= x"FF"; cia1_pao <= x"FF"; cia1_pbo <= x"FF"; sp1_o <= '1'; cnt1_o <= '1'; irq_cia1 <= '1';
cia2Do   <= x"FF"; cia2_pao <= x"97"; cia2_pbo <= x"FF"; cia2_pbe <= x"00"; pc2_n_o <= '1'; sp2_o <= '1'; cnt2_o <= '1'; irq_cia2 <= '1';
-- probes
tb_p_aec        <= aec;
tb_p_cpuHasBus  <= cpuHasBus;
tb_p_phi0       <= phi0_cpu;
tb_p_dma_active <= dma_active;
tb_p_ba_dma     <= ba_dma;
tb_p_cycle      <= sysCycleDef'pos(sysCycle);
tb_p_cpu_addr   <= cpuAddr_pre;
tb_p_cpu_do     <= cpuDo_pre;
tb_p_cpu_di     <= cpuDi;
tb_p_cpu_we     <= cpuWe_pre;
tb_p_cpu_en     <= enableCpu and not dma_active;
tb_p_cpu_rdy    <= baLoc;
tb_p_cpu_irq_n  <= irq_cia1 and irq_vic and irq_n and irq_ext_n;
tb_p_cpu_nmi_n  <= irq_cia2 and nmi_n;
tb_p_cpu_io     <= cpuIO;
'''
k = red.rindex("end architecture;")
red = red[:k] + STUBS + "\n" + red[k:]
open(os.path.join(out, "fpga64_sid_iec_tb.vhd"), "w").write(red)

# ------------------------------------------------------------------------------------------------
# 2. main.vhd: splice the processes, extract their declarations
# ------------------------------------------------------------------------------------------------
W = "main.vhd"
pieces = [
    ("fpga64_sid_iec_inst", between(main, "  fpga64_sid_iec_inst : entity work.fpga64_sid_iec", "); -- fpga64_sid_iec_inst", W)),
    ("cpu_data_in_proc", between(main, "  cpu_data_in_proc : process (all)", "  end process cpu_data_in_proc;", W)),
    ("c64_ram_we_o", statement(main, "  c64_ram_we_o <= c64_ram_ce and c64_ram_we", W)),
    ("exp_port_we", statement(main, "  exp_port_we <= ", W)),
    ("core_turbo_mode(0)", statement(main, "  core_turbo_mode(0) <= ", W)),
    ("core_turbo_mode(1)", statement(main, "  core_turbo_mode(1) <= ", W)),
    ("cart_out_a", statement(main, "  cart_out_a <= ", W)),
    ("cart_out_sel", statement(main, "  cart_out_sel <= ", W)),
    ("cart_output_pipeline_proc", between(main, "  cart_output_pipeline_proc : process (clk_main_i)", "  end process cart_output_pipeline_proc;", W)),
    ("cart_quiet_proc", between(main, "  cart_quiet_proc : process (clk_main_i)", "  end process cart_quiet_proc;", W)),
    ("cart_input_pipeline_proc", between(main, "  cart_input_pipeline_proc : process (clk_main_i)", "  end process cart_input_pipeline_proc;", W)),
    ("cart_dotclk_shape_proc", between(main, "  cart_dotclk_shape_proc : process (clk_main_i)", "  end process cart_dotclk_shape_proc;", W)),
    ("cart_dma_ba_proc", between(main, "  cart_dma_ba_proc : process (clk_main_i)", "  end process cart_dma_ba_proc;", W)),
    ("handle_hardware_expansion_proc", between(main, "  handle_hardware_expansion_proc : process (all)", "  end process handle_hardware_expansion_proc;", W)),
    ("handle_cores_expansion_port_signals_proc", between(main, "  handle_cores_expansion_port_signals_proc : process (all)", "  end process handle_cores_expansion_port_signals_proc;", W)),
]
spliced = "\n\n".join(f"  -- ===== spliced from main.vhd: {n} =====\n{t}" for n, t in pieces)

m_arch = find(main, "architecture synthesis of main is", W)
m_beg = main.index("\nbegin\n", m_arch)
mdecl = parse_decls(main[m_arch + len("architecture synthesis of main is"):m_beg])
ment = between(main, "entity main is", "end entity main;", W)
mports = parse_ports(ment)
mgen = {"g_vdnum": "constant G_VDNUM : natural := 2;", "g_board": 'constant G_BOARD : string := "MEGA65_R6";'}
fports = parse_ports(between(sid, "entity fpga64_sid_iec is", "end fpga64_sid_iec;", "fpga64_sid_iec.vhd"))

# what the spliced code drives
drv = set(m.group(1).lower() for m in re.finditer(r'^\s*(\w+)\s*(?:\([^\n;]*?\))?\s*<=', strip_comments(spliced), re.M))
inst = strip_comments(pieces[0][1])
pm = inst[inst.index("port map"):]
for m in re.finditer(r'(\w+)\s*=>\s*([^,\n]+)', pm):
    formal = m.group(1).lower()
    if formal not in fports:
        die(f"formal {formal} of fpga64_sid_iec_inst is not a port of fpga64_sid_iec")
    if fports[formal][1] in ('out', 'inout', 'buffer'):
        a = re.match(r'\s*(\w+)', m.group(2)).group(1).lower()
        if a != 'open':
            drv.add(a)
drv.discard('variable')

# what the bench drives itself (clock, reset, RAM data, the Expansion Port input pins)
BENCH = {'clk_main_i': "'0'", 'reset_core_n': "'0'", 'c64_ram_data_i': None,
         'cart_a_i': None, 'cart_d_i': None, 'cart_rw_i': None, 'cart_ba_i': None, 'cart_dma_i': None,
         'cart_io1_i': None, 'cart_io2_i': None, 'cart_game_i': None, 'cart_exrom_i': None, 'cart_nmi_i': None,
         'cart_irq_i': None, 'cart_roml_i': None, 'cart_romh_i': None, 'cart_reset_i': None}
for b in BENCH:
    if b in drv:
        die(f"{b} is driven by spliced code and by the bench")

# tie-offs for everything that is read but driven by non-spliced code of main.vhd. The simulated REU is
# off (c64_exp_port_mode_i = "0000"); its idle DMA interface is what reu.v presents: address 0, no write.
TIE = {'pause_i': "'0'", 'c64_ntsc_i': "'0'", 'clk_main_speed_i': "31527778", 'c64_rom_i': '"01"',
       'c64_exp_port_mode_i': '"0000"', 'cia1_pa_in': 'x"FF"', 'cia1_pb_in': 'x"FF"', 'hard_reset_n': "'1'",
       'cold_start_done': "'1'", 'reset_core_int_n': "'1'", 'restore_key_n': "'1'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'", 'cartridge_loading_i': "'0'",
       'crt_bank_wait_i': "'0'", 'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'",
       'crt_roml_we': "'0'", 'crt_ar_ram': "'0'", 'crt_ioe_wr_ena': "'0'", 'crt_iof_wr_ena': "'0'", 'crt_nmi': "'0'",
       # turbo mode (issue #87): the inputs of main.vhd from the menu come from the generics TURBO_MODE and
       # TURBO_SPEED of the bench (default 0, 0: turbo off); the Smart disk-activity detector and the EF3
       # heuristics are not spliced and never pause the turbo here
       'c64_turbo_mode_i': 'std_logic_vector(to_unsigned(TURBO_MODE, 2))',
       'c64_turbo_speed_i': 'std_logic_vector(to_unsigned(TURBO_SPEED, 2))',
       'turbo_ef3_pause': "'0'", 'turbo_disk_access': "'0'"}

need, stack = set(), list(idents(spliced))
while stack:
    n = stack.pop()
    if n in need:
        continue
    if n in mdecl:
        need.add(n)
        stack += list(idents(mdecl[n][3]))
    elif n in mports:
        need.add(n)
        stack += list(idents(mports[n][3]))
    elif n in mgen:
        need.add(n)

lines, ties = [], []
for n in sorted((x for x in need if x in mgen)):
    lines.append("  " + mgen[n])
for n in sorted((x for x in need if x in mports), key=lambda x: mports[x][0]):
    _, mode, name, typ = mports[n]
    init = ""
    if n in BENCH:
        init = f" := {BENCH[n]}" if BENCH[n] else ""
    elif n not in drv:
        val = TIE.get(n)
        if val is None:
            val = "'1'" if typ.lower() == 'std_logic' else ("(others => '0')" if re.search(r'vector|unsigned|signed', typ, re.I) else None)
        if val is not None:
            init = f" := {val}"
        ties.append(f"{name}{init or ' (default)'}")
    lines.append(f"  signal {name} : {typ}{init}; -- port ({mode}) of main")
for n in sorted((x for x in need if x in mdecl), key=lambda x: mdecl[x][0]):
    _, kind, name, rest = mdecl[n]
    if kind == 'signal':
        typ, _, init = rest.partition(':=')
        typ, init = typ.strip(), init.strip()
        if n in BENCH:
            if BENCH[n]:
                init = BENCH[n]
        elif n not in drv:
            if n in TIE:
                init = TIE[n]
            elif not init:
                init = "'1'" if typ.lower() == 'std_logic' else ("(others => '0')" if re.search(r'vector|unsigned|signed', typ, re.I) else "")
            ties.append(f"{name} := {init or '(default)'}")
        lines.append(f"  signal {name} : {typ}" + (f" := {init}" if init else "") + ";")
    elif kind == 'constant':
        lines.append(f"  constant {name} : {rest};")
    else:
        lines.append(f"  {kind} {name} is {rest};")
decls = "\n".join(lines)
for must in ('cart_in_dma_n_q', 'cart_in_irq_n_q', 'core_dma_grace', 'core_irq_n', 'core_iof', 'core_ioe', 'core_ba', 'core_dma_cycle'):
    if must not in need:
        die(f"signal {must} is not used by the spliced code any more: the bench monitors it")

# ------------------------------------------------------------------------------------------------
# 3. the machine code under test, the driver, RAM and ROM images
# ------------------------------------------------------------------------------------------------
code = {}
for ln in open(dis_p):
    tok = ln.split()
    if len(tok) < 2 or not re.fullmatch(r'[0-9A-F]{4}', tok[0]):
        continue
    a = int(tok[0], 16)
    for t in tok[1:]:
        if not re.fullmatch(r'[0-9A-F]{2}', t):
            break
        code[a] = int(t, 16)
        a += 1
if not code or min(code) != 0x3000 or sorted(code) != list(range(0x3000, max(code) + 1)):
    die("the disassembly does not give a gap-free image from $3000")


def chk(addr, hexbytes, what):
    want = bytes.fromhex(hexbytes)
    got = bytes(code.get(addr + i, -1) & 0xFF for i in range(len(want)))
    if got != want:
        die(f"{what}: expected {hexbytes} at ${addr:04X}, the disassembly has {got.hex()}")


# anchors the bench depends on (a different release of the CMD program would fail here)
chk(0x34A8, "0878", "test entry (PHP, SEI)")
chk(0x34F9, "A2B0203835D018", "part 1 (LDX #$B0, JSR $3538, BNE)")
chk(0x350E, "A2B3203835D006", "part 2 (LDX #$B3, JSR $3538, BNE)")
chk(0x3538, "85FE8E01DF58A200A5FC25FEC5FEF004CAD0F5E87860", "helper $3538..$354D")
chk(0x354E, "AD00DF85FC2CCC301004688D00FF68A868AA6840", "interrupt routine $354E..$3561")
chk(0x351D, "85FAA9008D09DF", "result (STA $FA) and mask off")
chk(0x3536, "2860", "exit (PLP, RTS)")

VEC = 0x02F8        # jump vector into the clock slide, written by the bench (high byte = release flag)
RES_FA = 0x02F0     # the driver publishes $FA here ...
RES_FC = 0x02F1     # ... and $FC here (end of the iteration)
TRAP_IRQ = 0x02F3   # incremented by the default CINV handler: an interrupt outside the test's own handler
TRAP_BRK = 0x02F4   # incremented when a BRK is executed (runaway code)
TRAP_NMI = 0x02F5   # incremented by the NMI handler
DRV_INIT = 0x0810
DRV_TRAPI = 0x0860
DRV_TRAPB = 0x0870
DRV_TRAPN = 0x0880
DRV_WAIT = 0x0900   # poll loop
DRV_SLIDE = 0x0908  # clock slide: entry DRV_SLIDE + 6 - j costs 3 + j cycles (j = 0..6)
DRV_AFTER = 0x0910  # first instruction after the slide ("S" of an iteration)
VICTAB = 0x0A00
TEST = 0x34A8


def lo(x):
    return x & 0xFF


def hi(x):
    return (x >> 8) & 0xFF


drv_init = bytes([
    0xA9, 0x00,                          # LDA #$00
    0xAA,                                # TAX
    0xA8,                                # TAY
    0x85, 0xFA, 0x85, 0xFB, 0x85, 0xFC, 0x85, 0xFD, 0x85, 0xFE,   # STA $FA..$FE
    0xA9, lo(DRV_TRAPI), 0x8D, 0x14, 0x03, 0xA9, hi(DRV_TRAPI), 0x8D, 0x15, 0x03,   # CINV
    0xA9, lo(DRV_TRAPB), 0x8D, 0x16, 0x03, 0xA9, hi(DRV_TRAPB), 0x8D, 0x17, 0x03,   # CBINV
    0xA2, 0x2E,                          # LDX #$2E
    0xBD, lo(VICTAB), hi(VICTAB),        # LDA VICTAB,X      <- loop
    0x9D, 0x00, 0xD0,                    # STA $D000,X
    0xCA,                                # DEX
    0x10, 0xF7,                          # BPL loop
    0xA2, 0x00,                          # LDX #$00
    0x58,                                # CLI   (BASIC calls the test with interrupts enabled)
    0x4C, lo(DRV_WAIT), hi(DRV_WAIT),    # JMP wait
])
drv_trapi = bytes([0xEE, lo(TRAP_IRQ), hi(TRAP_IRQ), 0x68, 0xA8, 0x68, 0xAA, 0x68, 0x40])   # INC, PLA TAY PLA TAX PLA RTI
drv_trapb = bytes([0xEE, lo(TRAP_BRK), hi(TRAP_BRK), 0x4C, lo(DRV_TRAPB + 3), hi(DRV_TRAPB + 3)])   # INC, JMP *
drv_trapn = bytes([0xEE, lo(TRAP_NMI), hi(TRAP_NMI), 0x40])                                  # INC, RTI
drv_loop = bytes([
    0xAD, lo(VEC + 1), hi(VEC + 1),      # 0900 wait: LDA VEC+1     4 cycles, the 4th reads the flag
    0xF0, 0xFB,                          # 0903       BEQ wait      3 taken / 2 not taken
    0x6C, lo(VEC), hi(VEC),              # 0905       JMP (VEC)     5
    0xC9, 0xC9, 0xC9, 0xC9, 0xC9, 0xC9, 0xC5, 0xEA,   # 0908 slide: CMP #$C9 ... CMP $EA / NOP, reads only
    0xA9, 0x00,                          # 0910 after: LDA #$00
    0x8D, lo(VEC + 1), hi(VEC + 1),      # 0912       STA VEC+1    re-arm the poll loop
    0x20, lo(TEST), hi(TEST),            # 0915       JSR $34A8    the CMD "Interrupt Register" step
    0xA5, 0xFA,                          # 0918       LDA $FA
    0x8D, lo(RES_FA), hi(RES_FA),        # 091A       STA RES_FA
    0xA5, 0xFC,                          # 091D       LDA $FC
    0x8D, lo(RES_FC), hi(RES_FC),        # 091F       STA RES_FC
    0x4C, lo(DRV_WAIT), hi(DRV_WAIT),    # 0922       JMP wait
])
assert DRV_WAIT + 8 == DRV_SLIDE and DRV_SLIDE + 8 == DRV_AFTER
assert drv_init[36:39] == bytes([0xBD, lo(VICTAB), hi(VICTAB)]) and len(drv_init) < DRV_TRAPI - DRV_INIT


def vic_table(cfg):
    t = [0] * 0x2F
    for n in range(8):
        t[2 * n] = (40 + 30 * n) & 0xFF                 # sprite X
        # sprite Y: 58, 82, ..., 226 (Y-expanded: 42 lines each, so every line from 58 to 267 has one or two
        # sprites). Not below 56: the VIC-II compares eight bits, a sprite at Y would start again in line
        # Y + 256 and reach into the next frame, and the first frame after reset would differ from the others.
        t[2 * n + 1] = 58 + 24 * n
    t[0x11] = 0x0B if cfg == 'doff' else 0x1B           # 25 rows, YSCROLL = 3, display enable
    t[0x15] = 0xFF if cfg == 'spr' else 0x00            # sprite enable
    t[0x16] = 0xC8
    t[0x17] = 0xFF                                      # Y expansion
    t[0x18] = 0x14                                      # screen $0400, character ROM
    t[0x19] = 0xFF                                      # acknowledge
    t[0x1A] = 0x00                                      # no VIC interrupts
    t[0x20] = 0x0E
    t[0x21] = 0x06
    for n in range(8):
        t[0x27 + n] = n + 1
    return t


def image(cfg):
    m = bytearray(65536)
    for a, v in code.items():
        m[a] = v
    m[0x30CC] = 0x00                                  # the C128 flag of the CMD program: 0 on a C64
    for i in range(1000):
        m[0x0400 + i] = (i * 3 + 1) & 0xFF            # screen matrix
    for n in range(8):
        m[0x07F8 + n] = 0x80 + n                      # sprite pointers -> $2000..$21FF
    for i in range(0x200):
        m[0x2000 + i] = (i * 5 + 0x33) & 0xFF         # sprite data
    for base, blob in ((DRV_INIT, drv_init), (DRV_TRAPI, drv_trapi), (DRV_TRAPB, drv_trapb), (DRV_TRAPN, drv_trapn),
                       (DRV_WAIT, drv_loop), (VICTAB, bytes(vic_table(cfg)))):
        m[base:base + len(blob)] = blob
    return m


for cfg in ('don', 'spr', 'doff'):
    open(os.path.join(out, f"ram_{cfg}.hex"), "w").write("".join(f"{b:02X}\n" for b in image(cfg)))

# synthetic KERNAL: dprom address = cpuAddr(14) & cpuAddr(12 downto 0), so $E000..$FFFF is the upper half
rom = bytearray([0x00] * 16384)                       # filler $00 = BRK -> TRAP_BRK


def rom_put(addr, blob):
    o = 0x2000 + (addr - 0xE000)
    rom[o:o + len(blob)] = blob


RESET = 0xFCE2
rom_put(RESET, bytes([0xA2, 0xFF, 0x78, 0x9A, 0xD8, 0xA9, 0x2F, 0x85, 0x00, 0xA9, 0x37, 0x85, 0x01,
                      0x4C, lo(DRV_INIT), hi(DRV_INIT)]))   # LDX #$FF, SEI, TXS, CLD, $00 = $2F, $01 = $37, JMP driver
# the IRQ entry as in every C64 KERNAL (the cycle count from the interrupt to the handler depends on it):
# PHA, TXA, PHA, TYA, PHA, TSX, LDA $0104,X, AND #$10, BEQ +3, JMP ($0316), JMP ($0314)
rom_put(0xFF48, bytes.fromhex("488A489848BABD04012910F0036C16036C1403"))
rom_put(0xFFFA, bytes([lo(DRV_TRAPN), hi(DRV_TRAPN), lo(RESET), hi(RESET), 0x48, 0xFF]))
os.makedirs(os.path.join(out, "roms"), exist_ok=True)
open(os.path.join(out, "roms", "std_C64.mif.hex"), "w").write("".join(f"{b:02X}\n" for b in rom))
for name, size in (("chargen", 4096), ("chargenj", 4096), ("std_C64GS", 16384), ("jap_C64", 16384)):
    open(os.path.join(out, "roms", name + ".mif.hex"), "w").write("".join(f"{(i * 11 + 5) & 0xFF:02X}\n" for i in range(size)))

open(os.path.join(out, "layout.txt"), "w").write("".join(f"{k} {v:04X}\n" for k, v in (
    ("VEC", VEC), ("RES_FA", RES_FA), ("RES_FC", RES_FC), ("TRAP_IRQ", TRAP_IRQ), ("TRAP_BRK", TRAP_BRK),
    ("TRAP_NMI", TRAP_NMI), ("DRV_INIT", DRV_INIT), ("DRV_WAIT", DRV_WAIT), ("DRV_SLIDE", DRV_SLIDE),
    ("DRV_AFTER", DRV_AFTER), ("TEST", TEST), ("RESET", RESET))))

# ------------------------------------------------------------------------------------------------
# 4. package and top bench
# ------------------------------------------------------------------------------------------------
PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by CORE/vhdl/test/tb_recirq/gen_tb.py: read-only probes, assigned inside fpga64_sid_iec_tb.vhd
package tb_recirq_pkg is
  signal tb_p_aec, tb_p_cpuHasBus, tb_p_phi0, tb_p_dma_active, tb_p_ba_dma : std_logic;
  signal tb_p_cycle      : natural;              -- sysCycle'pos: 0 = CYCLE_EXT0 .. 31 = CYCLE_CPUF
  signal tb_p_debugX     : unsigned(9 downto 0);
  signal tb_p_debugY     : unsigned(8 downto 0); -- rasterY
  -- the CPU's pins (cpu_6510 port map of fpga64_sid_iec)
  signal tb_p_cpu_addr   : unsigned(15 downto 0);
  signal tb_p_cpu_do     : unsigned(7 downto 0);
  signal tb_p_cpu_di     : unsigned(7 downto 0);
  signal tb_p_cpu_io     : unsigned(7 downto 0);
  signal tb_p_cpu_we, tb_p_cpu_en, tb_p_cpu_rdy, tb_p_cpu_irq_n, tb_p_cpu_nmi_n : std_logic;
end package;
'''
open(os.path.join(out, "tb_recirq_pkg.vhd"), "w").write(PKG)

here = os.path.dirname(os.path.abspath(__file__))
TB = open(os.path.join(here, "tb_recirq.vhd.in")).read()
consts = "\n".join(f"  constant {k} : natural := 16#{v:04X}#;" for k, v in (
    ("C_TB_VEC", VEC), ("C_TB_RES_FA", RES_FA), ("C_TB_RES_FC", RES_FC), ("C_TB_TRAP_IRQ", TRAP_IRQ),
    ("C_TB_TRAP_BRK", TRAP_BRK), ("C_TB_TRAP_NMI", TRAP_NMI), ("C_TB_SLIDE", DRV_SLIDE), ("C_TB_AFTER", DRV_AFTER)))
for tag in ("@DECLS@", "@SPLICED@", "@CONSTS@"):
    if TB.count(tag) != 1:
        die(f"{tag} not found exactly once in tb_recirq.vhd.in")
open(os.path.join(out, "tb_recirq.vhd"), "w").write(
    TB.replace("@DECLS@", decls).replace("@SPLICED@", spliced).replace("@CONSTS@", consts))

print(f"gen_tb.py: fpga64_sid_iec: sid/cia1/cia2 and the fpga64_rgbcolor LUT replaced by stubs, real cpu_6510/T65, power-up '0' for {len(inits)} registers")
print(f"gen_tb.py: main.vhd: {len(pieces)} pieces spliced, {len(lines)} declarations extracted, {len(ties)} inputs tied off:")
print("    " + ", ".join(ties))
print(f"gen_tb.py: machine code ${min(code):04X}..${max(code):04X} from the disassembly ({len(code)} bytes)")
