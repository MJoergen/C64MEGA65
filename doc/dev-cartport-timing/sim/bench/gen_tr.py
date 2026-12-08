#!/usr/bin/env python3
"""Generate the expansion-port timing benches (TeensyROM analysis) from the real RTL text.

usage: gen_tr.py <main.vhd> <fpga64_sid_iec.vhd> <outdir> <variant>
variant: base | B1 | B2 | B3 | P1 | P2 | D1

Method as in CORE/vhdl/test/tb_vicdma/gen_tb.py: the WHOLE fpga64_sid_iec.vhd with the CPU, SIDs, CIAs
and the RGB LUT replaced by stubs, the real VIC-II, bus logic, color RAM, and the expansion-port processes
of main.vhd spliced verbatim. The CPU stub replays a bus program with the T65's timing and latches its read
data on the clock edge where the T65 does (enable = enableCpu and not dma_active, really_rdy).

Top bench tb_tr has two modes:
  MODE = 1  probe: ideal pins, the cartridge drives tick-coded data/address (Stage 1, per-tick log)
  MODE = 0  TeensyROM: port model (T_OUT, T_IN, memory time M, contention) + behavioral TeensyROM
Variants are text substitutions applied to the generated copy only."""
import re, sys, os

main_p, sid_p, out, variant = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
main = open(main_p).read()
sid = open(sid_p).read()


def die(msg):
    sys.exit("gen_tr.py: " + msg)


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
    i = find(src, a, who)
    return src[i:src.index(';', i) + 1]


def paren_end(src, i):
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


def subst(src, old, new, who):
    if src.count(old) != 1:
        die(f"substitution anchor not found exactly once in {who}: {old[:80]!r}")
    return src.replace(old, new)


SUBST_LOG = []

# ------------------------------------------------------------------------------------------------
# 1. fpga64_sid_iec.vhd
# ------------------------------------------------------------------------------------------------
red = sid


def cut_instance(src, label_re, who):
    m = re.search(label_re, src, re.M)
    if not m:
        die(f"instance not found in {who}: {label_re}")
    pm = src.index("port map", m.start())
    end = src.index(';', paren_end(src, pm)) + 1
    return src[:m.start()] + f"-- [tb_tr] instance '{m.group(0).strip()}' removed, stub at the end of the architecture\n" + src[end:]


for lab in (r'^cpu\s*:\s*entity\s+work\.cpu_6510', r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")

old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
red = subst(red, old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_tr] GHDL: full case coverage\n", "fpga64_sid_iec.vhd")
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
red = subst(red, old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_tr] GHDL bound check\n", "fpga64_sid_iec.vhd")

# --- variants P1 / P2: the port's PHI2 rises one / two ticks earlier (fall unchanged)
PHI2_RISE = "      when CYCLE_CPU0 =>\n        phi2 <= '1';\n"
if variant in ("P1", "P2"):
    new = PHI2_RISE.replace("CYCLE_CPU0", "CYCLE_VIC3" if variant == "P1" else "CYCLE_VIC2")
    new = new.replace("phi2 <= '1';", "phi2 <= '1'; -- [tb_tr] variant " + variant)
    red = subst(red, PHI2_RISE, new, "fpga64_sid_iec.vhd")
    SUBST_LOG.append(("fpga64_sid_iec.vhd", PHI2_RISE, new))
else:
    if red.count(PHI2_RISE) != 1:
        die("phi2 rise anchor not found")

arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_tr] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
region += "\n-- [tb_tr] CPU stub program counter\nsignal tb_cpu_pc : natural := 0;\n"
red = red[:arch_i] + "library work;\nuse work.tb_tr_pkg.all;\n\n" + region + red[beg_i:]
red = subst(red, "\tirq_n => irq_vic\n);", "\tirq_n => irq_vic,\n\tdebugX => tb_p_debugX,\n\tdebugY => tb_p_debugY\n);", "fpga64_sid_iec.vhd")

STUBS = r'''
-- =====================================================================================
-- [tb_tr] stubs for the removed instances and read-only probes
-- =====================================================================================
-- cpu_6510 stub: replays the bus program of test tb_test with the bus timing of the T65 in this
-- core: enable => enableCpu and not dma_active, rdy => baLoc (a read is repeated while RDY is low,
-- a write completes). Address/data/we change on the enable edge. A read latches cpuDi on the same
-- edge (T65: DL <= din, BusB <= din when Enable = '1' and really_rdy = '1').
tb_cpu_stub : process(clk32)
	variable op : t_tb_cpu_op;
begin
	if rising_edge(clk32) then
		tb_p_cpu_lat_v <= '0';
		if reset = '1' then
			tb_cpu_pc <= C_TB_START(tb_test);
		elsif enableCpu = '1' and dma_active = '0' then
			op := C_TB_CPU_PROG(tb_cpu_pc);
			if op.we = '1' or baLoc = '1' then
				if op.we = '0' then
					tb_p_cpu_lat   <= cpuDi;
					tb_p_cpu_lat_v <= '1';
					tb_p_cpu_lat_a <= op.addr;
					tb_p_cpu_lat_e <= op.data;
					tb_p_cpu_lat_c <= op.chk;
				end if;
				if tb_cpu_pc = C_TB_END(tb_test) then
					tb_cpu_pc <= C_TB_LOOP(tb_test);
				else
					tb_cpu_pc <= tb_cpu_pc + 1;
				end if;
				tb_p_cpu_ops <= tb_p_cpu_ops + 1;
			end if;
		end if;
	end if;
end process;
cpuAddr_pre <= C_TB_CPU_PROG(tb_cpu_pc).addr;
cpuDo_pre   <= C_TB_CPU_PROG(tb_cpu_pc).data;
cpuWe_pre   <= C_TB_CPU_PROG(tb_cpu_pc).we;
cpuIO       <= x"37";
nmi_ack     <= '0';
r <= x"00"; g <= x"00"; b <= x"00";
sid_do  <= x"00";
audio_l <= (others => '0');
audio_r <= (others => '0');
cia1Do   <= x"FF"; cia1_pao <= x"FF"; cia1_pbo <= x"FF"; sp1_o <= '1'; cnt1_o <= '1'; irq_cia1 <= '1';
cia2Do   <= x"FF"; cia2_pao <= x"97"; cia2_pbo <= x"FF"; cia2_pbe <= x"00"; pc2_n_o <= '1'; sp2_o <= '1'; cnt2_o <= '1'; irq_cia2 <= '1';
tb_p_aec        <= aec;
tb_p_cpuHasBus  <= cpuHasBus;
tb_p_phi0       <= phi0_cpu;
tb_p_enaVic     <= enableVic;
tb_p_enaCpu     <= enableCpu;
tb_p_dma_active <= dma_active;
tb_p_vicAddr    <= vicAddr;
tb_p_vicDi      <= vicDiAec;
tb_p_cpuDi      <= cpuDi;
tb_p_cycle      <= sysCycleDef'pos(sysCycle);
tb_p_baLoc      <= baLoc;
tb_p_reset      <= reset;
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

BENCH = {'clk_main_i': "'0'", 'reset_core_n': "'0'", 'c64_ram_data_i': None, 'c64_ntsc_i': "'0'", 'clk_main_speed_i': None,
         'cart_a_i': None, 'cart_d_i': None, 'cart_rw_i': None, 'cart_ba_i': None, 'cart_dma_i': None,
         'cart_io1_i': None, 'cart_io2_i': None, 'cart_game_i': None, 'cart_exrom_i': None, 'cart_nmi_i': None,
         'cart_irq_i': None, 'cart_roml_i': None, 'cart_romh_i': None, 'cart_reset_i': None}
for b in BENCH:
    if b in drv:
        die(f"{b} is driven by spliced code and by the bench")

TIE = {'pause_i': "'0'", 'c64_rom_i': '"01"',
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
if "clk_main_speed_i" not in decls or "c64_ntsc_i" not in decls:
    die("clk_main_speed_i / c64_ntsc_i not among the extracted declarations")

# --- variants on the spliced text ---------------------------------------------------------------
extra_decls, extra_procs = [], []
B_OLD = ("    elsif c64_exp_port_mode_i(C_SIM_CRT) = '0' and (cart_out_roml_n = '0' or cart_out_romh_n = '0' or core_umax_unmapped = '1') then\n"
         "      c64_ram_data <= cart_in_data;\n")
if spliced.count(B_OLD) != 1:
    die("cpu_data_in_proc hardware-cartridge branch not found exactly once")
if variant in ("B1", "B2", "B3"):
    tick = {"B1": 12, "B2": 11, "B3": 10}[variant]
    new = B_OLD.replace("      c64_ram_data <= cart_in_data;\n",
                        "      c64_ram_data <= tb_vic_d_hold when core_umax_romh = '1' and cart_phi_low_cnt <= 15 else cart_in_data; -- [tb_tr] variant " + variant + "\n")
    spliced = spliced.replace(B_OLD, new)
    SUBST_LOG.append(("main.vhd cpu_data_in_proc", B_OLD, new))
    extra_decls.append("  signal tb_vic_d_hold : unsigned(7 downto 0) := x\"00\"; -- [tb_tr] variant " + variant)
    p = (f"  -- [tb_tr] variant {variant}: hold the pin sample of the edge into tick {tick} (cart_in_d_q during tick {tick})\n"
         "  tb_vic_d_hold_proc : process (clk_main_i)\n  begin\n    if rising_edge(clk_main_i) then\n"
         f"      if cart_phi_low_cnt = {tick} then\n        tb_vic_d_hold <= cart_in_d_q;\n      end if;\n    end if;\n  end process;\n")
    extra_procs.append(p)
    SUBST_LOG.append(("added process", "", p))
D_OLD = "        core_dma_dout  <= unsigned(cart_in_d_q);\n"
if spliced.count(D_OLD) != 1:
    die("core_dma_dout assignment not found exactly once")
if variant == "D1":
    new = "        core_dma_dout  <= unsigned(tb_cart_in_d_qq); -- [tb_tr] variant D1\n"
    spliced = spliced.replace(D_OLD, new)
    SUBST_LOG.append(("main.vhd handle_hardware_expansion_proc", D_OLD, new))
    extra_decls.append("  signal tb_cart_in_d_qq : unsigned(7 downto 0) := x\"00\"; -- [tb_tr] variant D1")
    p = ("  -- [tb_tr] variant D1: the pin sample one tick older than cart_in_d_q\n"
         "  tb_d1_proc : process (clk_main_i)\n  begin\n    if rising_edge(clk_main_i) then\n"
         "      tb_cart_in_d_qq <= cart_in_d_q;\n    end if;\n  end process;\n")
    extra_procs.append(p)
    SUBST_LOG.append(("added process", "", p))
if variant not in ("base", "B1", "B2", "B3", "P1", "P2", "D1"):
    die("unknown variant " + variant)
if extra_decls:
    decls += "\n" + "\n".join(extra_decls)
if extra_procs:
    spliced += "\n\n" + "\n".join(extra_procs)
with open(os.path.join(out, "substitutions.txt"), "w") as f:
    f.write(f"variant {variant}\n")
    for who, o, n in SUBST_LOG:
        f.write(f"==== {who}\n---- old:\n{o}---- new:\n{n}\n")

# --- the VIC-II: power-up '0' for registers without an initial value (FPGA GSR); otherwise the refresh
#     counter (and with it every refresh-cycle address) stays 'X' in simulation
vic_p = os.path.join(os.path.dirname(sid_p), "video_vicII_656x.vhd")
vic = open(vic_p).read()
va = find(vic, "architecture rtl of video_vicii_656x is", "video_vicII_656x.vhd")
vb = vic.index("\nbegin\n", va)
vreg = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
              lambda m: m.group(1) + f"signal {m.group(2)}{m.group(3)}: {m.group(4)} := " + ("'0'" if m.group(4).lower() == 'std_logic' else "(others => '0')") + "; -- [tb_tr] power-up value",
              vic[va:vb], flags=re.M | re.I)
open(os.path.join(out, "video_vicII_656x_tb.vhd"), "w").write(vic[:va] + vreg + vic[vb:])

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen_tr_part2.py")).read())
