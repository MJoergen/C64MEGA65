#!/usr/bin/env python3
"""[tb_kr] Kernal Replace bench generator, derived from tb_vicdma/gen_tb.py (analysis only).
Original docstring follows.

Generate the tb_vicdma benches (issue #259) from the real RTL text.

usage: gen_tb.py <main.vhd> <fpga64_sid_iec.vhd> <outdir>

What is generated (into <outdir>):

  fpga64_sid_iec_tb.vhd  The WHOLE fpga64_sid_iec.vhd (entity and architecture as written),
                         with exactly four instances replaced by stubs: cpu (cpu_6510), sid
                         (sid_top), cia1 and cia2 (mos6526). The CPU stub replays a fixed bus
                         program (register writes to the VIC-II and the color RAM, then an idle
                         read loop) with the T65's timing: outputs change on enableCpu, a read is
                         held while RDY (= baLoc) is low, a write completes. Everything else (the
                         sysCycle state machine and all clock enables, the cpuHasBus/phi0 grant,
                         dma_active sampling, the cpuAddr/cpuDo/cpuWe muxes, vicBus, vicDiAec and
                         colorDataAec, ramCE/ramWE/cpu_cyc, the VIC-II, the PLA/bus logic, the
                         color RAM) is the real code. The fpga64_rgbcolor LUT is stubbed too (the
                         bench compares the VIC's colorIndex). Additions: power-up '0' for registers
                         that have no initial value (FPGA GSR), read-only probe assignments to package
                         signals, the VIC's unconnected debugX/debugY outputs wired to probes, and two
                         GHDL-only workarounds that keep the behavior identical: "when others => null"
                         in the turbo_speed case, and a guard around sysCycleDef'succ(preCycle) (GHDL
                         bound-checks it at CYCLE_CPUF although the next statement overrides it).
                         GHDL 5.1 crashes on VHDL-2008 external names, hence the package probes; the
                         VIC-II itself is observed through its ports only (ba, addrValid, vicAddr).
  tb_vicdma_pkg.vhd      CPU program and probe signals.
  tb_vicdma_g<N>.vhd     Top bench for C_CART_DMA_GRACE_RD_CYCLES = N. Contains, spliced verbatim
                         from main.vhd: the fpga64_sid_iec_inst instance with its port map,
                         cpu_data_in_proc, c64_ram_we_o, cart_out_a, cart_out_sel,
                         cart_output_pipeline_proc, cart_input_pipeline_proc,
                         cart_dotclk_shape_proc, cart_dma_ba_proc, handle_hardware_expansion_proc
                         and handle_cores_expansion_port_signals_proc. The signal, constant and
                         port declarations these need are extracted from main.vhd itself, so a
                         new register in main.vhd is picked up without editing this script.
                         Inputs of main.vhd that are driven by code that is not spliced are tied
                         off (list printed below). N = 3 is the file as written; N = 1 (A24) and
                         N = 4 (negative control: one grace cycle too many) are text
                         substitutions of the spliced constant.
  tb_vicdma_x1.vhd       The file as written, except that a swap's read in the first BA-low cycle
                         is served for that one cycle only (WIP-V6-A24X1): a text substitution of
                         one condition of cart_dma_ba_proc.
  ram_ramp.hex, ram_ff.hex  Power-on image of the 64 KB C64 RAM (loaded by the real
                         dualport_2clk_ram/tdp_ram through ROM_PRELOAD, as mega65.vhd does).
  roms/*.hex             Contents for the dprom instances of fpga64_buslogic (never selected).

If an anchor disappears from the RTL, this script fails loudly."""
import re, sys, os

main_p, sid_p, out = sys.argv[1], sys.argv[2], sys.argv[3]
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
# 1. fpga64_sid_iec.vhd: the whole file, four instances replaced by stubs, probes added
# ------------------------------------------------------------------------------------------------
red = sid


def cut_instance(src, label_re, who):
    m = re.search(label_re, src, re.M)
    if not m:
        die(f"instance not found in {who}: {label_re}")
    pm = src.index("port map", m.start())
    end = src.index(';', paren_end(src, pm)) + 1
    return src[:m.start()] + f"-- [tb_vicdma] instance '{m.group(0).strip()}' removed, stub at the end of the architecture\n" + src[end:]


for lab in (r'^cpu\s*:\s*entity\s+work\.cpu_6510', r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")

# GHDL insists on full coverage of a case over a std_logic_vector (Vivado does not): the turbo_speed
# case covers the four binary values only. Adding "when others" changes nothing for binary values.
old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) != 1:
    die("turbo_speed case ('when \"11\" => turbo_m <= \"111\"; -- unused') not found exactly once")
red = red.replace(old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_vicdma] GHDL: full case coverage\n")

# GHDL bound-checks sysCycleDef'succ(CYCLE_CPUF) although the next statement overrides that assignment
# (synthesis never evaluates it). Guarding it keeps the behavior identical.
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("'preCycle <= sysCycleDef'succ(preCycle);' not found exactly once")
red = red.replace(old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_vicdma] GHDL bound check\n")

arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]
inits = []


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_vicdma] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
region += "\n-- [tb_kr] CPU stub program counter and CPU port\nsignal tb_cpu_pc : natural := 0;\nsignal tb_cpuio_w, tb_cpuio_r : unsigned(7 downto 0) := x\"37\";\n"
red = red[:arch_i] + "library work;\nuse work.tb_vicdma_pkg.all;\n\n" + region + red[beg_i:]

old = "\tirq_n => irq_vic\n);"
if red.count(old) != 1:
    die("VIC port map end ('irq_n => irq_vic') not found exactly once in fpga64_sid_iec.vhd")
red = red.replace(old, "\tirq_n => irq_vic,\n\t-- [tb_vicdma] unconnected debug outputs wired to probes\n\tdebugX => tb_p_debugX,\n\tdebugY => tb_p_debugY\n);")

STUBS = r'''
-- =====================================================================================
-- [tb_kr] stubs for the removed instances and read-only probes
-- =====================================================================================
-- cpu_6510 stub: replays tb_op(pc) with the bus timing of the T65 in this core:
-- enable => enableCpu and not dma_active, rdy => baLoc (a read is repeated while RDY is
-- low, a write completes), address/data/we change on the enable tick (edge into CYCLE_EXT0).
-- The T65 latches din (cpuDi) at that same edge: the probe tb_p_lat_* records it.
-- A write to $0001 sets the CPU port like cpu_6510 (ioData at the enable edge, currentIO one tick later).
tb_cpu_stub : process(clk32)
	variable op : t_tb_cpu_op;
begin
	if rising_edge(clk32) then
		if reset = '1' then
			tb_cpu_pc  <= tb_pc_start;
			tb_cpuio_w <= x"37";
		elsif enableCpu = '1' and dma_active = '0' then
			op := tb_op(tb_cpu_pc);
			if op.we = '1' and op.addr = x"0001" then
				tb_cpuio_w <= op.data;
			end if;
			if op.we = '0' and baLoc = '1' then
				tb_p_lat_a  <= op.addr;
				tb_p_lat_d  <= cpuDi;
				tb_p_lat_ev <= not tb_p_lat_ev;
			end if;
			if (op.we = '1' or baLoc = '1') and op.stop = '0' then
				tb_cpu_pc <= tb_cpu_pc + 1;
			end if;
		end if;
		tb_cpuio_r <= tb_cpuio_w;
	end if;
end process;
cpuAddr_pre <= tb_op(tb_cpu_pc).addr;
cpuDo_pre   <= tb_op(tb_cpu_pc).data;
cpuWe_pre   <= tb_op(tb_cpu_pc).we;
cpuIO       <= tb_cpuio_r;
nmi_ack     <= '0';
-- fpga64_rgbcolor stub
r <= x"00"; g <= x"00"; b <= x"00";
-- sid_top stub
sid_do  <= x"00";
audio_l <= (others => '0');
audio_r <= (others => '0');
-- mos6526 stubs (CIA2 port A = $97: VIC bank 0)
cia1Do   <= x"FF"; cia1_pao <= x"FF"; cia1_pbo <= x"FF"; sp1_o <= '1'; cnt1_o <= '1'; irq_cia1 <= '1';
cia2Do   <= x"FF"; cia2_pao <= x"97"; cia2_pbo <= x"FF"; cia2_pbe <= x"00"; pc2_n_o <= '1'; sp2_o <= '1'; cnt2_o <= '1'; irq_cia2 <= '1';
-- probes
tb_p_aec        <= aec;
tb_p_cpuHasBus  <= cpuHasBus;
tb_p_phi0       <= phi0_cpu;
tb_p_enaVic     <= enableVic;
tb_p_enaPix     <= enablePixel;
tb_p_dma_active <= dma_active;
tb_p_ba_dma     <= ba_dma;
tb_p_vicAddr    <= vicAddr;
tb_p_colorIndex <= vicColorIndex;
tb_p_vicDi      <= vicDiAec;
tb_p_vicColor   <= colorDataAec;
tb_p_cycle      <= sysCycleDef'pos(sysCycle);
tb_p_cpu_pc     <= tb_cpu_pc;
tb_p_cpuWe      <= cpuWe;
tb_p_cpuio      <= cpuIO;
tb_p_cpuDi      <= cpuDi;
tb_p_cpuAddr    <= cpuAddr;
tb_p_csio       <= cs_vic or cs_sid or cs_color or cs_cia1 or cs_cia2 or ioe_i or iof_i;
tb_p_romH       <= romH;
tb_p_stop       <= tb_op(tb_cpu_pc).stop;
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
    ("cart_out_a", statement(main, "  cart_out_a <= ", W)),
    ("cart_out_sel", statement(main, "  cart_out_sel <= ", W)),
    ("cart_output_pipeline_proc", between(main, "  cart_output_pipeline_proc : process (clk_main_i)", "  end process cart_output_pipeline_proc;", W)),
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

# tie-offs for everything that is read but driven by non-spliced code of main.vhd
TIE = {'pause_i': "'0'", 'c64_ntsc_i': "'0'", 'clk_main_speed_i': "31527778", 'c64_rom_i': '"01"',
       'cart_quiet': "'0'", 'cart_quiet_q': "'0'",  # the quiet port in reset (cart_quiet_proc) is not spliced: live port
       'c64_exp_port_mode_i': '"0000"', 'cia1_pa_in': 'x"FF"', 'cia1_pb_in': 'x"FF"', 'hard_reset_n': "'1'",
       'cold_start_done': "'1'", 'reset_core_int_n': "'1'", 'restore_key_n': "'1'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'", 'cartridge_loading_i': "'0'",
       'crt_bank_wait_i': "'0'", 'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'",
       'crt_roml_we': "'0'", 'crt_ioe_wr_ena': "'0'", 'crt_iof_wr_ena': "'0'", 'crt_nmi': "'0'"}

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

GRACE_DECL = "constant C_CART_DMA_GRACE_RD_CYCLES : natural := 3;"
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
if decls.count(GRACE_DECL) != 1:
    die(f"'{GRACE_DECL}' not found exactly once in the extracted declarations of main.vhd")

# ------------------------------------------------------------------------------------------------
# 3. [tb_kr] CPU program, package, RAM image, ROM contents
# ------------------------------------------------------------------------------------------------
IDLE = 0x0002
regs = {}
for n in range(8):
    regs[2 * n] = (40 + 30 * n) & 0xFF
    regs[2 * n + 1] = 70 + 16 * n
regs.update({0x10: 0x00, 0x11: 0x1B, 0x12: 0x00, 0x15: 0xFF, 0x16: 0x08, 0x17: 0x03, 0x18: 0x18, 0x19: 0xFF,
             0x1A: 0x00, 0x1B: 0xAA, 0x1C: 0x0F, 0x1D: 0x30, 0x20: 0x0E, 0x21: 0x06, 0x22: 0x02, 0x23: 0x05,
             0x24: 0x07, 0x25: 0x0A, 0x26: 0x0D})
for n in range(8):
    regs[0x27 + n] = n + 1
setup = [(IDLE, 0, 0)] * 4 + [(0xD000 + r, regs[r], 1) for r in sorted(regs)]
SETUP = ",\n".join(f'    (x"{a:04X}", x"{d:02X}", \'{w}\', \'0\')' for a, d, w in setup)


def image():
    m = bytearray(65536)
    m[IDLE] = 0x5A
    for i in range(1000):
        m[0x0400 + i] = (i * 3 + 1) & 0xFF
    for n in range(8):
        m[0x07F8 + n] = 0xC0 + n
    for a in range(0x0800, 0x1000):
        m[a] = (a * 13 + 0x21) & 0xFF        # program area (opcode fetches)
    for i in range(0x800):
        m[0x2000 + i] = (i * 13 + 7) & 0xFF
    for i in range(0x200):
        m[0x3000 + i] = (i * 5 + 0x33) & 0xFF
    m[0x3FFF] = 0xAA
    for a in range(0xA000, 0xC000):
        m[a] = (a * 3 + 0x11) & 0xFF
    for a in range(0xE000, 0x10000):
        m[a] = ((a - 0xE000) * 5 + 0x77) & 0xFF   # RAM under the KERNAL
    return m


img = image()


def rom_b(a):   # internal KERNAL byte: dprom index = A14 & A12..A0, contents (i * 11 + 5) & $FF
    return ((0x2000 + (a & 0x1FFF)) * 11 + 5) & 0xFF


def tr_b(a):    # replacement KERNAL byte served by the TeensyROM model
    return ((a & 0x1FFF) * 7 + 0xC3) & 0xFF


good = []
for o in range(8192):
    a = 0xE000 + o
    s = {rom_b(a), img[a], tr_b(a)}
    if len(s) == 3 and not (s & {0x00, 0xFF}):
        good.append(o)
good = good[:1024]
GOOD = ", ".join(str(o) for o in good)

PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by gen_kr.py (Kernal Replace analysis bench, derived from tb_vicdma)
package tb_vicdma_pkg is
  type t_tb_cpu_op is record
    addr : unsigned(15 downto 0);
    data : unsigned(7 downto 0);
    we   : std_logic;
    stop : std_logic;
  end record;
  type t_tb_cpu_prog is array (natural range <>) of t_tb_cpu_op;
  type t_nat_arr is array (natural range <>) of natural;
  constant C_VIC_SETUP : t_tb_cpu_prog := (
@SETUP@);
  constant C_GOOD_E : t_nat_arr := (@GOOD@);
  constant C_PC_A_NOVIC : natural := 100000;
  constant C_PC_B       : natural := 200000;
  constant C_NA         : natural := 9000;
  constant C_NB         : natural := 3000;
  function tb_op(pc : natural) return t_tb_cpu_op;
  function tr_byte(a : unsigned(15 downto 0)) return unsigned;
  function rom_byte(a : unsigned(15 downto 0)) return unsigned;
  function sl(b : boolean) return std_logic;

  signal tb_pc_start : natural := 0;
  -- read-only probes, assigned inside fpga64_sid_iec_tb.vhd
  signal tb_p_aec, tb_p_cpuHasBus, tb_p_phi0, tb_p_enaVic, tb_p_enaPix, tb_p_dma_active, tb_p_ba_dma, tb_p_cpuWe : std_logic;
  signal tb_p_vicAddr    : unsigned(15 downto 0);
  signal tb_p_colorIndex : unsigned(3 downto 0);
  signal tb_p_vicDi      : unsigned(7 downto 0);
  signal tb_p_vicColor   : unsigned(3 downto 0);
  signal tb_p_cycle      : natural;
  signal tb_p_cpu_pc     : natural;
  signal tb_p_debugX     : unsigned(9 downto 0);
  signal tb_p_debugY     : unsigned(8 downto 0);
  signal tb_p_lat_ev     : std_logic := '0';
  signal tb_p_lat_a      : unsigned(15 downto 0) := (others => '0');
  signal tb_p_lat_d      : unsigned(7 downto 0) := (others => '0');
  signal tb_p_cpuio      : unsigned(7 downto 0);
  signal tb_p_cpuDi      : unsigned(7 downto 0);
  signal tb_p_cpuAddr    : unsigned(15 downto 0);
  signal tb_p_csio, tb_p_romH, tb_p_stop : std_logic;

  type t_tb_mem is protected
    procedure set(a : natural; v : unsigned(7 downto 0));
    impure function get(a : natural) return unsigned;
  end protected;
end package;

package body tb_vicdma_pkg is
  function sl(b : boolean) return std_logic is begin if b then return '1'; else return '0'; end if; end;

  function tr_byte(a : unsigned(15 downto 0)) return unsigned is
  begin
    return to_unsigned((to_integer(a(12 downto 0)) * 7 + 16#C3#) mod 256, 8);
  end;

  function rom_byte(a : unsigned(15 downto 0)) return unsigned is
  begin
    return to_unsigned(((16#2000# + to_integer(a(12 downto 0))) * 11 + 5) mod 256, 8);
  end;

  function e_addr(i : natural) return unsigned is
  begin
    return to_unsigned(16#E000# + C_GOOD_E(i mod C_GOOD_E'length), 16);
  end;

  function ram_addr(i : natural) return unsigned is
  begin
    return to_unsigned(16#0800# + (i mod 2048), 16);
  end;

  -- part A: blocks of 8 cycles: write $01 ($37 in even, $35 in odd blocks), opcode fetch, RAM read,
  -- KERNAL read, RAM read, KERNAL read, RAM read, RAM read
  function a_block(n : natural) return t_tb_cpu_op is
    variable j, i : natural;
  begin
    j := n / 8; i := n mod 8;
    if j >= C_NA then return (to_unsigned(2, 16), x"00", '0', '1'); end if;
    case i is
      when 0 =>
        if j mod 2 = 0 then return (to_unsigned(1, 16), x"37", '1', '0'); else return (to_unsigned(1, 16), x"35", '1', '0'); end if;
      when 3 => return (e_addr(2 * j), x"00", '0', '0');
      when 5 => return (e_addr(2 * j + 1), x"00", '0', '0');
      when others => return (ram_addr(j * 7 + i), x"00", '0', '0');
    end case;
  end;

  -- part B: KERNAL read, RAM read
  function b_block(n : natural) return t_tb_cpu_op is
    variable j, i : natural;
  begin
    j := n / 2; i := n mod 2;
    if j >= C_NB then return (to_unsigned(2, 16), x"00", '0', '1'); end if;
    if i = 0 then return (e_addr(j), x"00", '0', '0'); end if;
    return (ram_addr(256 + j), x"00", '0', '0');
  end;

  function tb_op(pc : natural) return t_tb_cpu_op is
  begin
    if pc < C_VIC_SETUP'length then
      return C_VIC_SETUP(pc);
    elsif pc < C_PC_A_NOVIC then
      return a_block(pc - C_VIC_SETUP'length);
    elsif pc < C_PC_B then
      return a_block(pc - C_PC_A_NOVIC);
    else
      return b_block(pc - C_PC_B);
    end if;
  end;

  type t_tb_mem is protected body
    type t_arr is array (0 to 65535) of unsigned(7 downto 0);
    variable m : t_arr := (others => x"00");
    procedure set(a : natural; v : unsigned(7 downto 0)) is begin m(a) := v; end;
    impure function get(a : natural) return unsigned is begin return m(a); end;
  end protected body;
end package body;
'''.replace("@SETUP@", SETUP).replace("@GOOD@", GOOD)
open(os.path.join(out, "tb_vicdma_pkg.vhd"), "w").write(PKG)
open(os.path.join(out, "ram_kr.hex"), "w").write("".join(f"{b:02X}\n" for b in img))
os.makedirs(os.path.join(out, "roms"), exist_ok=True)
for name, size in (("chargen", 4096), ("chargenj", 4096), ("std_C64GS", 16384), ("std_C64", 16384), ("jap_C64", 16384)):
    open(os.path.join(out, "roms", name + ".mif.hex"), "w").write("".join(f"{(i * 11 + 5) & 0xFF:02X}\n" for i in range(size)))

# ------------------------------------------------------------------------------------------------
# 4. [tb_kr] top bench
# ------------------------------------------------------------------------------------------------
TB = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tb_kr_template.vhd")).read()
NTSC_DECL = "  signal c64_ntsc_i : std_logic := '0'; -- port (in) of main"
if decls.count(NTSC_DECL) != 1:
    die("c64_ntsc_i declaration not found exactly once")
d = decls.replace(NTSC_DECL, "  signal c64_ntsc_i : std_logic := sl(NTSC); -- [tb_kr] port (in) of main, from the generic")
txt = TB.replace("@DECLS@", d).replace("@SPLICED@", spliced)
open(os.path.join(out, "tb_kr.vhd"), "w").write(txt)
print(f"gen_kr.py: {len(pieces)} pieces spliced, {len(lines)} declarations, {len(ties)} tie-offs: " + ", ".join(ties))
print(f"gen_kr.py: {len(good)} usable KERNAL offsets (ROM, RAM and replacement byte differ)")
