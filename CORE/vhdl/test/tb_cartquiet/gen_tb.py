#!/usr/bin/env python3
"""Generate the tb_cartquiet bench (issue #233) from the real RTL text.

usage: gen_tb.py <main.vhd under test> <main.vhd of the reference> <fpga64_sid_iec.vhd> <outdir>

The bench checks the rule "the Expansion Port is quiet while the C64 is in reset" and that nothing
else changes. What is generated (into <outdir>):

  fpga64_sid_iec_tb.vhd  The WHOLE fpga64_sid_iec.vhd (method of tb_vicdma): the instances cpu
                         (cpu_6510), sid, cia1, cia2 and the fpga64_rgbcolor LUT replaced by stubs,
                         everything else (sysCycle state machine, the reset sampling, the
                         cpuHasBus/phi0 grant, PHI2, dma_active, the VIC-II, the PLA/bus logic,
                         the color RAM) is the real code. The CPU stub replays C_TB_CPU_PROG with
                         the bus timing of the T65 in this core and starts it again from its first
                         entry, the address of the reset state, whenever the core's sampled reset
                         is active. Power-up '0' for registers without an initial value (FPGA GSR),
                         read-only probes into a package, two GHDL-only workarounds (see tb_vicdma).
  tb_cartquiet_pkg.vhd   CPU program and probe signals.
  port_ref.vhd           Entity port_ref: the port and reset processes of the REFERENCE main.vhd
                         (the base commit), spliced verbatim, with every signal they read but do not
                         drive as an input port and every signal they drive as an output port
                         (prefix tbo_). It runs next to the unit under test on the same core and
                         the same port lines; the bench compares the two tick by tick.
  tb_cartquiet.vhd       Top bench: the fpga64_sid_iec_inst instance with its port map and the port
                         and reset processes of the main.vhd UNDER TEST, spliced verbatim (the
                         declarations they need are extracted from main.vhd itself), the C64 RAM,
                         port_ref, a model cartridge and a model of the Kung Fu Flash 2's start on
                         the port lines, the stimulus of the scenarios and the checks.
  ram.hex, roms/*.hex    Power-on image of the C64 RAM; contents for the dprom instances.

Spliced from both main.vhd texts: cpu_data_in_proc, c64_ram_we_o, cart_out_a, cart_out_sel,
cart_output_pipeline_proc, cart_input_pipeline_proc, cart_dotclk_shape_proc, cart_dma_ba_proc,
handle_hardware_expansion_proc, handle_cores_expansion_port_signals_proc, hard_reset_proc,
mode_change_reset_proc, mode_reset, combined_reset_proc, handle_cold_start_proc,
handle_cartridge_triggered_resets_proc, and cart_quiet_proc where the text has it; in a text with the
turbo work (issue #87) also exp_port_we, core_turbo_mode and turbo_ef3_pause, with the turbo tied off.
If an anchor disappears from the RTL, this script fails loudly."""
import os, random, re, sys

uut_p, ref_p, sid_p, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
uut = open(uut_p).read()
ref = open(ref_p).read()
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


def driven(text):
    return set(m.group(1).lower() for m in re.finditer(r'^\s*(\w+)\s*(?:\([^\n;]*?\))?\s*<=', strip_comments(text), re.M)) - {'variable'}


# ------------------------------------------------------------------------------------------------
# 1. fpga64_sid_iec.vhd: the whole file, five instances replaced by stubs, probes added
# ------------------------------------------------------------------------------------------------
red = sid


def cut_instance(src, label_re, who):
    m = re.search(label_re, src, re.M)
    if not m:
        die(f"instance not found in {who}: {label_re}")
    pm = src.index("port map", m.start())
    end = src.index(';', paren_end(src, pm)) + 1
    return src[:m.start()] + f"-- [tb_cartquiet] instance '{m.group(0).strip()}' removed, stub at the end of the architecture\n" + src[end:]


for lab in (r'^cpu\s*:\s*entity\s+work\.cpu_6510', r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")

old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) != 1:
    die("turbo_speed case ('when \"11\" => turbo_m <= \"111\"; -- unused') not found exactly once")
red = red.replace(old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_cartquiet] GHDL: full case coverage\n")
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("'preCycle <= sysCycleDef'succ(preCycle);' not found exactly once")
red = red.replace(old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_cartquiet] GHDL bound check\n")
# the reset sampling this bench is about: it must be there as the RTL has it
if red.count("\t\tif preCycle = sysCycleDef'high then\n\t\t\treset <= not reset_n;") != 1:
    die("reset sampling 'if preCycle = sysCycleDef'high then reset <= not reset_n;' not found exactly once")

arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]
inits = []


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_cartquiet] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
region += "\n-- [tb_cartquiet] CPU stub program counter\nsignal tb_cpu_pc : natural := 0;\n"
red = red[:arch_i] + "library work;\nuse work.tb_cartquiet_pkg.all;\n\n" + region + red[beg_i:]

old = "\tirq_n => irq_vic\n);"
if red.count(old) != 1:
    die("VIC port map end ('irq_n => irq_vic') not found exactly once in fpga64_sid_iec.vhd")
red = red.replace(old, "\tirq_n => irq_vic,\n\t-- [tb_cartquiet] unconnected debug outputs wired to probes\n\tdebugX => tb_p_debugX,\n\tdebugY => tb_p_debugY\n);")

STUBS = r'''
-- =====================================================================================
-- [tb_cartquiet] stubs for the removed instances and read-only probes
-- =====================================================================================
-- cpu_6510 stub: replays C_TB_CPU_PROG with the bus timing of the T65 in this core:
-- enable => enableCpu and not dma_active, rdy => baLoc (a read is repeated while RDY is
-- low, a write completes), address/data/we change on the enable tick (edge into CYCLE_EXT0).
-- While the core's sampled reset is active the stub shows entry 0 (the address of the T65's
-- reset state) and starts from there when the reset ends; after the last entry it continues
-- at C_TB_CPU_LOOP.
tb_cpu_stub : process(clk32)
begin
	if rising_edge(clk32) then
		if reset = '1' then
			tb_cpu_pc <= 0;
		elsif enableCpu = '1' and dma_active = '0' then
			if C_TB_CPU_PROG(tb_cpu_pc).we = '1' or baLoc = '1' then
				if tb_cpu_pc = C_TB_CPU_PROG'high then
					tb_cpu_pc <= C_TB_CPU_LOOP;
				else
					tb_cpu_pc <= tb_cpu_pc + 1;
				end if;
			end if;
		end if;
	end if;
end process;
cpuAddr_pre <= C_TB_CPU_PROG(tb_cpu_pc).addr;
cpuDo_pre   <= C_TB_CPU_PROG(tb_cpu_pc).data;
cpuWe_pre   <= C_TB_CPU_PROG(tb_cpu_pc).we;
cpuIO       <= x"37";      -- $01 = $37: LORAM = HIRAM = CHAREN = 1
nmi_ack     <= '0';
r <= x"00"; g <= x"00"; b <= x"00";
sid_do  <= x"00";
audio_l <= (others => '0');
audio_r <= (others => '0');
cia1Do   <= x"FF"; cia1_pao <= x"FF"; cia1_pbo <= x"FF"; sp1_o <= '1'; cnt1_o <= '1'; irq_cia1 <= '1';
cia2Do   <= x"FF"; cia2_pao <= x"97"; cia2_pbo <= x"FF"; cia2_pbe <= x"00"; pc2_n_o <= '1'; sp2_o <= '1'; cnt2_o <= '1'; irq_cia2 <= '1';
-- probes
tb_p_reset      <= reset;
tb_p_cycle      <= sysCycleDef'pos(sysCycle);
tb_p_cpu_pc     <= tb_cpu_pc;
tb_p_cpuHasBus  <= cpuHasBus;
tb_p_dma_active <= dma_active;
tb_p_enableCpu  <= enableCpu;
tb_p_enableVic  <= enableVic;
-- turbo work (issue #87): with the turbo off, io_enable is '1' while the CPU has the bus, and turbo_m is "000"
tb_p_io_enable  <= io_enable;
tb_p_turbo_m    <= turbo_m;
tb_p_sysEnable  <= sysEnable;
'''
k = red.rindex("end architecture;")
red = red[:k] + STUBS + "\n" + red[k:]
open(os.path.join(out, "fpga64_sid_iec_tb.vhd"), "w").write(red)

# the VIC-II: power-up '0' for registers without an initial value (FPGA GSR, as in
# doc/dev-cartport-timing/sim/bench/gen_tr.py); otherwise the refresh counter, and with it the address of
# every refresh cycle, stays 'X' in simulation
vic = open(os.path.join(os.path.dirname(sid_p), "video_vicII_656x.vhd")).read()
va = find(vic, "architecture rtl of video_vicii_656x is", "video_vicII_656x.vhd")
vb = vic.index("\nbegin\n", va)
vreg = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
              lambda m: m.group(1) + f"signal {m.group(2)}{m.group(3)}: {m.group(4)} := " + ("'0'" if m.group(4).lower() == 'std_logic' else "(others => '0')") + "; -- [tb_cartquiet] power-up value",
              vic[va:vb], flags=re.M | re.I)
open(os.path.join(out, "video_vicII_656x_tb.vhd"), "w").write(vic[:va] + vreg + vic[vb:])

# ------------------------------------------------------------------------------------------------
# 2. main.vhd: splice the processes, extract their declarations
# ------------------------------------------------------------------------------------------------
PORT_PIECES = [
    ("cpu_data_in_proc", "  cpu_data_in_proc : process (all)", "  end process cpu_data_in_proc;"),
    ("c64_ram_we_o", "  c64_ram_we_o <= c64_ram_ce and c64_ram_we", None),
    ("cart_out_a", "  cart_out_a <= ", None),
    ("cart_out_sel", "  cart_out_sel <= ", None),
    ("cart_output_pipeline_proc", "  cart_output_pipeline_proc : process (clk_main_i)", "  end process cart_output_pipeline_proc;"),
    ("cart_input_pipeline_proc", "  cart_input_pipeline_proc : process (clk_main_i)", "  end process cart_input_pipeline_proc;"),
    ("cart_dotclk_shape_proc", "  cart_dotclk_shape_proc : process (clk_main_i)", "  end process cart_dotclk_shape_proc;"),
    ("cart_dma_ba_proc", "  cart_dma_ba_proc : process (clk_main_i)", "  end process cart_dma_ba_proc;"),
    ("handle_hardware_expansion_proc", "  handle_hardware_expansion_proc : process (all)", "  end process handle_hardware_expansion_proc;"),
    ("handle_cores_expansion_port_signals_proc", "  handle_cores_expansion_port_signals_proc : process (all)", "  end process handle_cores_expansion_port_signals_proc;"),
    ("hard_reset_proc", "  hard_reset_proc : process (clk_main_i)", "  end process hard_reset_proc;"),
    ("mode_change_reset_proc", "  mode_change_reset_proc : process (clk_main_i)", "  end process mode_change_reset_proc;"),
    ("mode_reset", "  mode_reset <= ", None),
    ("combined_reset_proc", "  combined_reset_proc : process (all)", "  end process combined_reset_proc;"),
    ("handle_cold_start_proc", "  handle_cold_start_proc : process (clk_main_i)", "  end process handle_cold_start_proc;"),
    ("handle_cartridge_triggered_resets_proc", "  handle_cartridge_triggered_resets_proc : process (clk_main_i)", "  end process handle_cartridge_triggered_resets_proc;"),
]
QUIET_PIECE = ("cart_quiet_proc", "  cart_quiet_proc : process (clk_main_i)", "  end process cart_quiet_proc;")
# Pieces of the turbo work (issue #87) that the port reads, in a text that has them: exp_port_we, the write
# enable of the port (the R/W register and the data bus direction take it instead of c64_ram_we), and the
# turbo mode as the core gets it. A piece is spliced whenever the text declares the signal it drives (and
# then its anchor must be there); otherwise the generator would tie the signal to a default ('1' for
# exp_port_we: R/W low in every tick). The inputs of the turbo mode are tied below (TIE, turbo off).
OPT_PIECES = [
    ("exp_port_we", "exp_port_we", "  exp_port_we <= "),
    ("core_turbo_mode(0)", "core_turbo_mode", "  core_turbo_mode(0) <= "),
    ("core_turbo_mode(1)", "core_turbo_mode", "  core_turbo_mode(1) <= "),
    ("turbo_ef3_pause", "turbo_ef3_pause", "  turbo_ef3_pause <= "),
]


def pieces_of(text, who, with_core):
    ps = []
    if with_core:
        ps.append(("fpga64_sid_iec_inst", between(text, "  fpga64_sid_iec_inst : entity work.fpga64_sid_iec", "); -- fpga64_sid_iec_inst", who)))
    for name, a, b in PORT_PIECES:
        ps.append((name, between(text, a, b, who) if b else statement(text, a, who)))
    if QUIET_PIECE[1] in text:
        ps.append((QUIET_PIECE[0], between(text, QUIET_PIECE[1], QUIET_PIECE[2], who)))
    for name, sig, a in OPT_PIECES:
        if re.search(r'^\s*signal\s+' + re.escape(sig) + r'\s*:', strip_comments(text), re.M | re.I):
            if text.count(a) != 1:
                die(f"{who} declares {sig} but its assignment {a.strip()!r} is not there exactly once")
            ps.append((name, statement(text, a, who)))
    return ps


def arch_info(text, who):
    a = find(text, "architecture synthesis of main is", who)
    bgn = text.index("\nbegin\n", a)
    mdecl = parse_decls(text[a + len("architecture synthesis of main is"):bgn])
    mports = parse_ports(between(text, "entity main is", "end entity main;", who))
    return mdecl, mports


def closure(names, mdecl, mports):
    need, stack = set(), list(names)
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
        elif n == 'g_board':
            need.add(n)
    return need


fports = parse_ports(between(sid, "entity fpga64_sid_iec is", "end fpga64_sid_iec;", "fpga64_sid_iec.vhd"))

# --- reference (base commit): entity port_ref ------------------------------------------------------
R = "reference main.vhd"
rpieces = pieces_of(ref, R, False)
rspliced = "\n\n".join(f"  -- ===== spliced from the reference main.vhd: {n} =====\n{t}" for n, t in rpieces)
# The select rule of issue #259 (selects asserted one tick after the address) applied to the reference:
# the four select pins of handle_hardware_expansion_proc are driven from the registered decode ORed with
# its copy one tick older, below the unchanged overrides of that process. In a reference with the quiet
# port (cart_quiet_proc) that is the exact relation new(t) = old(t) or old(t - 1); in a reference without
# it the older copy is taken as quiet ('1') while the bench's quiet window (tb_rel_w) was open one tick
# before, because there the registers of the text under test are quiet and those of the reference are not.
REF_QUIET = QUIET_PIECE[1] in ref
SELS = ("roml", "romh", "io1", "io2")
# SELF=1 (tb_cartsel): the reference is the text under test itself; no transform, the comparisons are
# self-consistency only and the verdict rests on the reference-free checks of selchk
SELF = os.environ.get("SELF", "0") == "1"
for x in (() if SELF else SELS):
    old = f"      cart_{x}_o{' ' * (9 - len(x))}<= cart_out_{x}_n_q;\n"
    if rspliced.count(old) != 1:
        die(f"select pin assignment {old.strip()!r} not found exactly once in the reference handle_hardware_expansion_proc")
    rspliced = rspliced.replace(old, old.replace(f"cart_out_{x}_n_q;", f"cart_out_{x}_n_q or tb_rel_{x}_n_d;  -- [tb_cartquiet] select rule of #259"))
if not SELF:
  rspliced += "\n\n  -- ===== [tb_cartquiet] the registered decode one tick older, for the select rule of issue #259 =====\n" \
            "  tb_rel_proc : process (clk_main_i)\n  begin\n    if rising_edge(clk_main_i) then\n" + \
            "".join(f"      tb_rel_{x}_n_d <= cart_out_{x}_n_q or tb_rel_w;\n" for x in SELS) + \
            "    end if;\n  end process tb_rel_proc;\n"
for x in SELS:
    if f"cart_pin_{x}_n_q" not in uut:
        die(f"the main.vhd under test has no cart_pin_{x}_n_q: this bench expects the select rule of issue #259")
rdecl, rports = arch_info(ref, R)
rdrv = driven(rspliced)
rneed = closure(idents(rspliced), rdecl, rports)

# --- unit under test: inline in the top -----------------------------------------------------------
W = "main.vhd under test"
upieces = pieces_of(uut, W, True)
uspliced = "\n\n".join(f"  -- ===== spliced from the main.vhd under test: {n} =====\n{t}" for n, t in upieces)
udecl, uports = arch_info(uut, W)
udrv = driven(uspliced)
inst = strip_comments(upieces[0][1])
pm = inst[inst.index("port map"):]
for m in re.finditer(r'(\w+)\s*=>\s*([^,\n]+)', pm):
    formal = m.group(1).lower()
    if formal not in fports:
        die(f"formal {formal} of fpga64_sid_iec_inst is not a port of fpga64_sid_iec")
    if fports[formal][1] in ('out', 'inout', 'buffer'):
        a = re.match(r'\s*(\w+)', m.group(2)).group(1).lower()
        if a != 'open':
            udrv.add(a)

# inputs of port_ref: what the reference processes read and do not drive (signals and ports of main)
rin = sorted((n for n in rneed if n not in rdrv and ((n in rdecl and rdecl[n][1] == 'signal') or n in rports)
              and n != 'g_board'), key=lambda x: x)
# outputs of port_ref: everything the reference processes drive that the unit under test has too
rout = sorted(n for n in rdrv if (n in rdecl and rdecl[n][1] == 'signal') or (n in rports and rports[n][1] != 'in'))

# what the bench drives itself
BENCH = {'clk_main_i': "'0'", 'reset_soft_i': "'0'", 'reset_hard_i': "'0'", 'prevent_reset': "'0'", 'c64_ntsc_i': "'0'",
         'cart_is_an_ef3': "'0'", 'c64_exp_port_mode_i': '"0000"', 'c64_ram_data_i': None,
         'cart_a_i': None, 'cart_d_i': None, 'cart_rw_i': None, 'cart_ba_i': None, 'cart_dma_i': None,
         'cart_io1_i': None, 'cart_io2_i': None, 'cart_game_i': None, 'cart_exrom_i': None, 'cart_nmi_i': None,
         'cart_irq_i': None, 'cart_roml_i': None, 'cart_romh_i': None, 'cart_reset_i': None}
for b in BENCH:
    if b in udrv or b in rdrv:
        die(f"{b} is driven by spliced code and by the bench")

# tie-offs for everything that is read but driven by code that is not spliced
TIE = {'pause_i': "'0'", 'clk_main_speed_i': "31527778", 'c64_rom_i': '"01"',
       'cia1_pa_in': 'x"FF"', 'cia1_pb_in': 'x"FF"', 'restore_key_n': "'1'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'", 'cartridge_loading_i': "'0'",
       'crt_bank_wait_i': "'0'", 'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'",
       'crt_roml_we': "'0'", 'crt_ar_ram': "'0'", 'crt_ioe_wr_ena': "'0'", 'crt_iof_wr_ena': "'0'", 'crt_nmi': "'0'"}
# The turbo mode (issue #87), in a text that has it: OFF, explicitly. The expectations of this bench (the
# reference processes, which know no turbo) hold for the turbo off only; the checker then also requires
# core_cpu_deferred = '0' and io_enable = '1' while the CPU has the bus (see TURBOCHK). The EF3 heuristics
# (cart_heur_busy) and the Smart detector (turbo_disk_access) are not spliced: idle.
TURBO_OFF = {'c64_turbo_mode_i': '"00"', 'c64_turbo_speed_i': '"00"', 'cart_heur_busy': "'0'", 'turbo_disk_access': "'0'"}
TIE.update(TURBO_OFF)

uneed = closure(idents(uspliced) | set(rin), udecl, uports)
for n in rin:
    if n not in uneed:
        die(f"input {n} of the reference processes is not known in the main.vhd under test")


def plain_type(typ, who):
    """a port type for port_ref: ranges with constants become the base type; anything else must be standard"""
    t = typ.strip()
    m = re.match(r'(natural|integer)\s+range\b', t, re.I)
    if m:
        return m.group(1)
    rest = idents(t) - {'std_logic', 'std_logic_vector', 'unsigned', 'signed', 'natural', 'integer', 'boolean', 'downto', 'to'}
    if rest:
        die(f"{who}: type '{typ}' needs {rest}")
    return t


lines, ties = [], []
for n in sorted((x for x in uneed if x in uports), key=lambda x: uports[x][0]):
    _, mode, name, typ = uports[n]
    init = ""
    if n in BENCH:
        init = f" := {BENCH[n]}" if BENCH[n] else ""
    elif n not in udrv:
        val = TIE.get(n)
        if val is None:
            val = "'1'" if typ.lower() == 'std_logic' else ("(others => '0')" if re.search(r'vector|unsigned|signed', typ, re.I) else None)
        if val is not None:
            init = f" := {val}"
        ties.append(f"{name}{init or ' (default)'}")
    lines.append(f"  signal {name} : {typ}{init}; -- port ({mode}) of main")
for n in sorted((x for x in uneed if x in udecl), key=lambda x: udecl[x][0]):
    _, kind, name, rest = udecl[n]
    if kind == 'signal':
        typ, _, init = rest.partition(':=')
        typ, init = typ.strip(), init.strip()
        if n in BENCH:
            if BENCH[n]:
                init = BENCH[n]
        elif n not in udrv:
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
udecls = "\n".join(lines)

# port_ref: architecture declarations = what the reference processes drive and need (not the inputs)
rlines = []
for n in sorted((x for x in rneed if x in rdecl and x not in rin), key=lambda x: rdecl[x][0]):
    _, kind, name, rest = rdecl[n]
    if kind == 'signal':
        rlines.append(f"  signal {name} : {rest};")
    elif kind == 'constant':
        rlines.append(f"  constant {name} : {rest};")
    else:
        rlines.append(f"  {kind} {name} is {rest};")
rports_txt = []
for n in rin:
    name, typ = (rdecl[n][2], rdecl[n][3].partition(':=')[0]) if n in rdecl else (rports[n][2], rports[n][3])
    rports_txt.append(f"    {name} : in {plain_type(typ, 'port_ref input ' + name)}")
outs = []          # (name, type) of the compared outputs
for n in rout:
    if n in rdecl:
        name, typ = rdecl[n][2], rdecl[n][3].partition(':=')[0]
    else:
        name, typ = rports[n][2], rports[n][3]
        rlines.append(f"  signal {name} : {typ};")
    if n not in udecl and n not in uports:
        print(f"gen_tb.py: reference signal {name} has no counterpart under test, not compared")
        continue
    outs.append((name, plain_type(typ, 'port_ref output ' + name)))
    rports_txt.append(f"    tbo_{name} : out {plain_type(typ, 'port_ref output ' + name)}")
# the select rule: its input (the bench's quiet window) and the expected values of the pin registers under test
rports_txt.append("    tb_rel_w : in std_logic")
for x in SELS:
    rlines.append(f"  signal tb_rel_{x}_n_d : std_logic := '1';")
    rports_txt.append(f"    tbo_rel_{x} : out std_logic")
# signals that port_ref drives as ports of main must not be declared twice
PORT_REF = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by CORE/vhdl/test/tb_cartquiet/gen_tb.py (issue #233): the port and reset processes of the
-- reference main.vhd, spliced verbatim
entity port_ref is
  generic (G_BOARD : string);
  port (
@PORTS@
  );
end entity;

architecture sim of port_ref is
@DECLS@
begin
@SPLICED@

  -- outputs for the comparison
@OUTS@
end architecture;
'''.replace("@PORTS@", ";\n".join(rports_txt)).replace("@DECLS@", "\n".join(rlines)).replace("@SPLICED@", rspliced) \
   .replace("@OUTS@", "\n".join(f"  tbo_{n} <= {n};" for n, _ in outs) + "\n" +
            "\n".join((f"  tbo_rel_{x} <= cart_pin_{x}_n_q;" if SELF else f"  tbo_rel_{x} <= cart_out_{x}_n_q or tb_rel_{x}_n_d;") for x in SELS))
open(os.path.join(out, "port_ref.vhd"), "w").write(PORT_REF)

if os.environ.get("TB_DEBUG"):
    print("rin:", rin)
    print("outs:", [n for n, _ in outs])

# ------------------------------------------------------------------------------------------------
# 3. CPU program, RAM image, ROM contents
# ------------------------------------------------------------------------------------------------
rnd = random.Random(233)
prog = [(0x0000, 0, 0)]                           # entry 0: the T65's reset state (address $0000, read)
prog += [(0x0001, 0, 0), (0x0100, 0, 0), (0x01FF, 0, 0), (0x01FE, 0, 0), (0xFFFC, 0, 0), (0xFFFD, 0, 0)]
regs = {}
for n in range(8):
    regs[2 * n] = (40 + 30 * n) & 0xFF            # sprite X
    regs[2 * n + 1] = 70 + 16 * n                 # sprite Y
regs.update({0x10: 0x00, 0x11: 0x1B, 0x12: 0x00, 0x15: 0xFF, 0x16: 0x08, 0x17: 0x03, 0x18: 0x18, 0x19: 0xFF,
             0x1A: 0x00, 0x1B: 0xAA, 0x1C: 0x0F, 0x1D: 0x30, 0x20: 0x0E, 0x21: 0x06})
prog += [(0xD000 + r, regs[r], 1) for r in sorted(regs)]
LOOP = len(prog)
# the random part: cartridge windows of every kind, the Ultimax unmapped region, RAM
AREAS = [(0x8000, 0x9FFF, 5), (0xA000, 0xBFFF, 3), (0xE000, 0xFFFF, 4), (0xDE00, 0xDEFF, 4), (0xDF00, 0xDFFF, 4),
         (0x4000, 0x7FFF, 2), (0xC000, 0xCFFF, 1), (0x1000, 0x1FFF, 1), (0x0002, 0x0002, 2)]
pool = [a for a in AREAS for _ in range(a[2])]
N_RND = 3000
for i in range(N_RND):
    lo, hi, _ = rnd.choice(pool)
    a = rnd.randint(lo, hi)
    w = 1 if (rnd.random() < 0.4 and a != 0x0002) else 0
    d = rnd.randint(0, 255)
    if a == 0xDE0F and w == 1 and d in (0x00, 0x04, 0x05, 0x07):
        d = 0x01                                  # only the one EF3 reset request below
    prog.append((a, d, w))
    if i == N_RND // 2:
        prog.append((0xDE0F, 0x07, 1))            # EF3 reset request (acted on with G_BOARD = R3/R4 and an EF3)
PROG = ",\n".join(f'    (x"{a:04X}", x"{d:02X}", \'{w}\')' for a, d, w in prog)

PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by CORE/vhdl/test/tb_cartquiet/gen_tb.py (issue #233)
package tb_cartquiet_pkg is
  type t_tb_cpu_op is record
    addr : unsigned(15 downto 0);
    data : unsigned(7 downto 0);
    we   : std_logic;
  end record;
  type t_tb_cpu_prog is array (natural range <>) of t_tb_cpu_op;
  -- entry 0: reset state; the T65's reset sequence with the vector fetch $FFFC/$FFFD; VIC-II set-up
  -- (display, 8 sprites: badline and sprite stalls); random accesses (cartridge windows, Ultimax
  -- unmapped region, RAM), continued from C_TB_CPU_LOOP after the last entry
  constant C_TB_CPU_PROG : t_tb_cpu_prog := (
@PROG@);
  constant C_TB_CPU_LOOP : natural := @LOOP@;

  -- read-only probes, assigned inside fpga64_sid_iec_tb.vhd
  signal tb_p_reset, tb_p_cpuHasBus, tb_p_dma_active, tb_p_enableCpu, tb_p_enableVic : std_logic;
  signal tb_p_io_enable, tb_p_sysEnable : std_logic;
  signal tb_p_turbo_m    : std_logic_vector(2 downto 0);
  signal tb_p_cycle      : natural;              -- sysCycle'pos: 0 = CYCLE_EXT0 .. 31 = CYCLE_CPUF
  signal tb_p_cpu_pc     : natural;
  signal tb_p_debugX     : unsigned(9 downto 0);
  signal tb_p_debugY     : unsigned(8 downto 0);
end package;
'''.replace("@PROG@", PROG).replace("@LOOP@", str(LOOP))
open(os.path.join(out, "tb_cartquiet_pkg.vhd"), "w").write(PKG)

ram = bytearray(65536)
ram[0x0002] = 0x5A
for i in range(1000):
    ram[0x0400 + i] = (i * 3 + 1) & 0xFF          # screen matrix ($D018 = $18)
for n in range(8):
    ram[0x07F8 + n] = 0xC0 + n                    # sprite pointers -> $3000..$31FF (ROMH in Ultimax mode)
for i in range(0x800):
    ram[0x2000 + i] = (i * 13 + 7) & 0xFF         # character set in RAM
for i in range(0x1000):
    ram[0x3000 + i] = (i * 5 + 0x33) & 0xFF
open(os.path.join(out, "ram.hex"), "w").write("".join(f"{b:02X}\n" for b in ram))
os.makedirs(os.path.join(out, "roms"), exist_ok=True)
for name, size in (("chargen", 4096), ("chargenj", 4096), ("std_C64GS", 16384), ("std_C64", 16384), ("jap_C64", 16384)):
    open(os.path.join(out, "roms", name + ".mif.hex"), "w").write("".join(f"{(i * 11 + 5) & 0xFF:02X}\n" for i in range(size)))

# ------------------------------------------------------------------------------------------------
# 4. top bench
# ------------------------------------------------------------------------------------------------
# signals that differ from the reference inside the quiet window (and only there): the port lines
# the rule silences, the registers in front of them, and the read data derived from the data bus
WIN = {'cart_a_o', 'cart_roml_o', 'cart_romh_o', 'cart_io1_o', 'cart_io2_o', 'cart_rw_o', 'cart_d_o', 'cart_data_oe_o',
       'cart_out_a_q', 'cart_out_roml_n_q', 'cart_out_romh_n_q', 'cart_out_io1_n_q', 'cart_out_io2_n_q', 'cart_out_rw_q',
       'cart_in_data', 'c64_ram_data', 'core_io_data'}
# DIFF=1: differential mode against a reference WITH the quiet port (e.g. REF=a513108): no exception
# inside the quiet window, every output of the reference processes and the four pin registers are
# compared in every tick (the reference with the select rule applied, see tb_rel_proc).
DIFF = os.environ.get("DIFF", "0") == "1"
if DIFF:
    if not REF_QUIET:
        die("DIFF=1 needs a reference text with the quiet port (cart_quiet_proc), e.g. REF=a513108")
    WIN = set()
onames = [n for n, _ in outs]
for n in WIN:
    if n not in onames:
        die(f"{n} is not an output of the reference processes")
for n in ('cart_phi2_o', 'cart_dotclock_o', 'cart_ba_o', 'cart_reset_o', 'cart_reset_oe_o', 'reset_core_n'):
    if n not in onames or n in WIN:
        die(f"{n} must be compared in every tick")
b_decls = "\n".join(f"  signal b_{n} : {t};" for n, t in outs) + "\n" + "\n".join(f"  signal b_rel_{x} : std_logic;" for x in SELS) + \
          "\n  signal tb_rel_w : std_logic;"
ref_map = ",\n".join([f"      {n} => {n}" for n in rin] + [f"      tbo_{n} => b_{n}" for n, _ in outs] +
                     ["      tb_rel_w => tb_rel_w"] + [f"      tbo_rel_{x} => b_rel_{x}" for x in SELS])
cmp_always, cmp_live = [], []
def ne(x, y, t):
    """inequality as identity of the values ('X' equals 'X'): numeric_std's "=" is false on metavalues"""
    if re.match(r'(unsigned|signed)\b', t, re.I):
        return f"std_logic_vector({x}) /= std_logic_vector({y})"
    return f"{x} /= {y}"


for k, (n, t) in enumerate(outs):
    line = f'      if {ne("b_" + n, n, t)} then mis({k}, "{n}"); end if;'
    if n == 'cart_d_o':
        line = f'      if cart_data_oe_o = \'1\' and b_cart_data_oe_o = \'1\' and {ne("b_" + n, n, t)} then mis({k}, "{n}"); end if;'
    (cmp_live if n in WIN else cmp_always).append(line)
N_OUTS = len(outs)

TB = r'''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;
  use ieee.math_real.all;
library std;
  use std.textio.all;
library work;
  use work.tb_cartquiet_pkg.all;

-- generated by CORE/vhdl/test/tb_cartquiet/gen_tb.py (issue #233)
entity tb_cartquiet is
  generic (
    SCEN    : string := "q2";           -- q2 boundaries, q3 random, q4 Kung Fu Flash 2, q5 other reset sources
    G_BOARD : string := "MEGA65_R6";
    SEED    : positive := 1
  );
end entity;

architecture sim of tb_cartquiet is
  -- ===== declarations extracted from the main.vhd under test =====
@DECLS@

  -- ===== the reference processes' outputs =====
@BDECLS@

  -- ===== bench =====
  constant DIFF_MODE         : boolean := @DIFFMODE@;          -- DIFF=1 of gen_tb.py: no exception inside the quiet window
  constant SEL_VERDICT       : boolean := @SELVERDICT@;        -- selchk counts for the verdict (tb_cartsel: SELF=1), else it only reports
  constant SEL_ACHG          : boolean := @SELACHG@;           -- SEL_ACHG=1 of gen_tb.py: selchk S2 for a pin rule that also waits for a stable address
  signal tb_done             : boolean := false;
  signal tb_mode             : natural range 0 to 3 := 3;   -- 0 no cartridge, 1 8K, 2 16K, 3 Ultimax
  signal tb_dma_n            : std_logic := '1';             -- /DMA of a DMA master (drives nothing else)
  signal tb_dma_rnd_n        : std_logic := '1';             -- ... the random one of q3
  -- the DMA master: while /DMA is low it drives an address, R/W and write data, a new access in every cycle
  -- from tick 4 on, reads and writes in the cartridge windows ($8000, $A000, $DE00, $DF00, $E000 areas)
  signal tb_dm_a             : unsigned(15 downto 0) := x"8000";
  signal tb_dm_d             : unsigned(7 downto 0) := x"00";
  signal tb_dm_rw            : std_logic := '1';
  signal tb_dm_n             : natural := 0;
  signal tb_cart_reset_n     : std_logic := '1';             -- /RESET pulled low by the cartridge
  signal tb_kff_reset_n      : std_logic := '1';             -- ... by the Kung Fu Flash 2 model
  signal tb_src              : natural range 0 to 3 := 3;   -- source of the reset in progress: 0 soft, 1 pin, 2 mode/hard/EF3, 3 none
  signal tb_net_a, tb_hold_a : unsigned(15 downto 0) := x"0000";
  signal tb_net_d, tb_cart_data : unsigned(7 downto 0);
  signal tb_net_rw, tb_hold_rw : std_logic := '1';
  signal tb_cart_d_oe        : std_logic;
  signal tb_rst_d            : std_logic := '1';             -- the core's sampled reset one tick ago: the quiet window on the pins
  signal tb_dman_d           : std_logic := '1';
  signal tb_umax_q           : std_logic := '0';             -- core_umax_unmapped in phase with the pins
  signal tb_kff_released     : boolean := false;
  signal tb_kff_fetch_ok     : boolean := false;
  signal tb_ram_qa, tb_ramb_q : std_logic_vector(7 downto 0);
  signal tb_rst_core         : std_logic := '0';             -- 1 while the core is in reset (for the stimulus)
  signal tb_sel_fails        : natural := 0;                 -- failures of selchk (select rule of issue #259)

  function h(v : unsigned) return string is begin return to_hstring(v); end;
  function b(s : std_logic) return string is begin return std_logic'image(s)(2 to 2); end;
  function is_r3r4 return boolean is begin return G_BOARD = "MEGA65_R3" or G_BOARD = "MEGA65_R4"; end;
begin
@SPLICED@

  -- ===== the reference: the same processes of the base commit, on the same core and the same lines =====
  i_ref : entity work.port_ref
    generic map (G_BOARD => G_BOARD)
    port map (
@REFMAP@
    );

  -- ===== clock =====
  clk_main_i <= not clk_main_i after 15.86 ns when not tb_done;

  -- ===== C64 RAM: the same entity and generics as c64_ram in mega65.vhd =====
  tb_c64_ram : entity work.dualport_2clk_ram
    generic map (
      ROM_FILE => "ram.hex", ROM_FILE_HEX => true, ROM_PRELOAD => true,
      ADDR_WIDTH => 16, DATA_WIDTH => 8, FALLING_A => false, FALLING_B => true)
    port map (
      clock_a => clk_main_i, address_a => std_logic_vector(c64_ram_addr_o), data_a => std_logic_vector(c64_ram_data_o),
      wren_a => c64_ram_we_o, q_a => tb_ram_qa,
      clock_b => clk_main_i, address_b => x"0000", data_b => x"00", wren_b => '0', q_b => tb_ramb_q);
  c64_ram_data_i <= unsigned(tb_ram_qa);

  -- ===== Expansion Port lines and the model cartridge =====
  -- address and R/W keep the last driven value when nobody drives (bus hold), the data bus floats to
  -- $FF; the cartridge drives its data (a function of the address) while /ROML, /ROMH, /IO1 or /IO2
  -- is low and R/W is high, in the hardware slot mode and not while /DMA is low (then the DMA master
  -- has the bus, tb_dm_proc)
  tb_net_a     <= cart_a_o  when cart_addr_oe_o = '1' else tb_dm_a  when cart_dma_i = '0' else tb_hold_a;
  tb_net_rw    <= cart_rw_o when cart_ctrl_oe_o = '1' else tb_dm_rw when cart_dma_i = '0' else tb_hold_rw;
  tb_cart_d_oe <= '1' when tb_net_rw = '1' and cart_dma_i = '1' and cart_in_dma_n_q = '1' and c64_exp_port_mode_i(0) = '0' and
                           (cart_roml_o = '0' or cart_romh_o = '0' or (cart_ctrl_oe_o = '1' and (cart_io1_o = '0' or cart_io2_o = '0'))) else '0';
  tb_cart_data <= tb_net_a(7 downto 0) xor tb_net_a(15 downto 8) xor x"A5";
  tb_net_d     <= cart_d_o when cart_data_oe_o = '1' else tb_dm_d when cart_dma_i = '0' and tb_dm_rw = '0' else
                  tb_cart_data when tb_cart_d_oe = '1' else x"FF";
  cart_a_i     <= tb_net_a;
  cart_rw_i    <= tb_net_rw;
  cart_d_i     <= tb_net_d;
  cart_ba_i    <= cart_ba_o  when cart_ctrl_oe_o = '1' else '1';
  cart_io1_i   <= cart_io1_o when cart_ctrl_oe_o = '1' else '1';
  cart_io2_i   <= cart_io2_o when cart_ctrl_oe_o = '1' else '1';
  cart_roml_i  <= cart_roml_o;
  cart_romh_i  <= cart_romh_o;
  cart_dma_i   <= tb_dma_n and tb_dma_rnd_n;
  cart_game_i  <= '0' when tb_mode = 2 or tb_mode = 3 else '1';
  cart_exrom_i <= '0' when tb_mode = 1 or tb_mode = 2 else '1';
  cart_nmi_i   <= '1';
  cart_irq_i   <= '1';
  -- R3/R4: the top level ties the input to '1'; R5/R6: open-collector line, the FPGA reads back its own drive
  cart_reset_i <= '1' when is_r3r4 else
                  '0' when (cart_reset_oe_o = '1' and cart_reset_o = '0') or tb_cart_reset_n = '0' or tb_kff_reset_n = '0' else '1';
  tb_rst_core  <= tb_p_reset;
  tb_rel_w     <= @RELW@;   -- the select rule in the reference: see tb_rel_proc in port_ref.vhd

  tb_dm_proc : process (clk_main_i)
    type t_areas is array (0 to 4) of unsigned(15 downto 0);
    constant AREAS : t_areas := (x"8000", x"DE00", x"A000", x"DF00", x"E000");
  begin
    if rising_edge(clk_main_i) then
      if cart_dma_i = '0' and tb_p_cycle = 4 then
        tb_dm_n  <= tb_dm_n + 1;
        tb_dm_a  <= AREAS(tb_dm_n mod 5) + to_unsigned((tb_dm_n * 7) mod 256, 16);
        tb_dm_rw <= '0' when tb_dm_n mod 3 = 2 else '1';
        tb_dm_d  <= to_unsigned((tb_dm_n * 13 + 5) mod 256, 8);
      end if;
    end if;
  end process;

  tb_hold_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      tb_hold_a  <= tb_net_a;
      tb_hold_rw <= tb_net_rw;
      tb_rst_d   <= tb_p_reset;
      tb_dman_d  <= cart_in_dma_n_q;
      tb_umax_q  <= core_umax_unmapped;
    end if;
  end process;

@CHECKER@

@DUMPPROC@

@KFF@

@STIM@
end architecture;
'''

REG = {'cart_out_a_q', 'cart_out_roml_n_q', 'cart_out_romh_n_q', 'cart_out_io1_n_q', 'cart_out_io2_n_q', 'cart_out_rw_q'}
cmp_dma, cmp_sim = [], []
for k, (n, t) in enumerate(outs):
    if n in WIN and n not in REG:
        line = [x for x in cmp_live if f'mis({k}, "{n}")' in x][0]
        cmp_sim.append(line)
        if n in ('cart_io1_o', 'cart_io2_o', 'cart_rw_o'):
            # their register values are not on the pins while the FPGA releases the transceiver
            cmp_dma.append(f'      if cart_ctrl_oe_o = \'1\' and {ne("b_" + n, n, t)} then mis({k}, "{n}"); end if;')
        elif n not in ('cart_roml_o', 'cart_romh_o', 'cart_a_o'):
            cmp_dma.append(line)

# The turbo work (issue #87) with the turbo off (TURBO_OFF above), in a text that has it: the write enable of
# the port equals the C64's in every tick (core_cpu_deferred = '0', no metavalue either), the core's io_enable
# is '1' while the CPU has the bus and at CYCLE_CPUC, so that the io_enable gates of cs_romL and cs_romH in
# fpga64_buslogic.vhd and the CPUC clause of cpu_cyc are transparent, and turbo_m stays "000". The ticks
# before the first CYCLE_EXT0 of the running cycle generator (the power-up cycle: io_enable has no initial
# value, '0' after configuration) are counted apart and reported.
TURBO_TEXT = 'exp_port_we' in udecl and 'core_cpu_deferred' in udecl
TURBOVARS = "    variable t_def, t_we, t_ioe, t_tm, pu_ticks, pu_def, pu_we, pu_ioe : natural := 0;\n    variable seen_ext0 : boolean := false;" if TURBO_TEXT else ""
TURBOCHK = r'''      -- the turbo work with the turbo off (see TURBO_TEXT in gen_tb.py)
      if seen_ext0 then
        if core_cpu_deferred /= '0' then t_def := t_def + 1; if t_def <= 3 then fail("core_cpu_deferred is not '0' with the turbo off"); end if; end if;
        if exp_port_we /= c64_ram_we then t_we := t_we + 1; if t_we <= 3 then fail("exp_port_we differs from c64_ram_we with the turbo off"); end if; end if;
        if (tb_p_cpuHasBus = '1' or pos = 28) and tb_p_io_enable /= '1' then t_ioe := t_ioe + 1; if t_ioe <= 3 then fail("io_enable is not '1' while the CPU has the bus or at CYCLE_CPUC"); end if; end if;
        if tb_p_turbo_m /= "000" then t_tm := t_tm + 1; if t_tm <= 3 then fail("turbo_m is not 000 with the turbo off"); end if; end if;
      else
        pu_ticks := pu_ticks + 1;
        if core_cpu_deferred /= '0' then pu_def := pu_def + 1; end if;
        if exp_port_we /= c64_ram_we then pu_we := pu_we + 1; end if;
        if (tb_p_cpuHasBus = '1' or pos = 28) and tb_p_io_enable /= '1' then pu_ioe := pu_ioe + 1; end if;
      end if;
      if pos = 0 and tb_p_sysEnable = '1' then seen_ext0 := true; end if;''' if TURBO_TEXT else ""
TURBOSTAT = r'''    report "STAT turbo off: ticks with core_cpu_deferred /= 0: " & integer'image(t_def) & ", exp_port_we /= c64_ram_we: " & integer'image(t_we) &
           ", io_enable /= 1 while the CPU has the bus or at CPUC: " & integer'image(t_ioe) & ", turbo_m /= 000: " & integer'image(t_tm) &
           "; power-up cycle: " & integer'image(pu_ticks) & " ticks, io_enable /= 1 while the CPU has the bus or at CPUC: " & integer'image(pu_ioe) &
           ", core_cpu_deferred /= 0: " & integer'image(pu_def) & ", exp_port_we /= c64_ram_we: " & integer'image(pu_we);
    if not seen_ext0 then fail("turbo off: the cycle generator never reached CYCLE_EXT0"); end if;''' if TURBO_TEXT else ""

CHECKER = r"""  -- ===== checks, once per tick (falling edge: all values of the tick settled) =====
  -- W = the core's sampled reset one tick ago (the quiet window on the pins, edge 1 to edge 1').
  -- Every tick: PHI2, dot clock, BA, /RESET, all enables and every internal signal of the spliced
  -- processes except the silenced port lines and their registers equal the reference.
  -- Outside W: everything equals the reference.
  -- Inside W, hardware slot: /ROML and /ROMH high; without /DMA: address $0000, /IO1, /IO2 and R/W
  -- high, data bus released; with /DMA: everything but /ROML, /ROMH and the register values behind
  -- undriven pins (address, and /IO1, /IO2, R/W while the transceiver is released) equals the reference. Inside W, "Simulate cartridge": all port outputs equal the reference.
  checker : process
    type t_cnt is array (0 to @NOUTS@ - 1) of natural;
    variable mis_cnt   : t_cnt := (others => 0);
    variable fails     : natural := 0;
    variable ticks, live_ticks, quiet_ticks, dma_w_ticks, sim_w_ticks : natural := 0;
    variable entries, exits, entries_dma, exits_dma, dma_starts_w, dma_ends_w, entries_ef3 : natural := 0;
    variable mode_sw_w, one_cycle_w, wlen, grace_w, recharge_w, stall_w : natural := 0;
    variable probe_n, probe_b : natural := 0;
@TURBOVARS@
    variable fights_n, fights_b : natural := 0;
    variable prev_w    : std_logic := '1';
    variable prev_dma  : std_logic := '1';
    variable prev_mode : std_logic := '0';
    variable prev_rcn  : std_logic := '0';
    variable pulse_sampled : boolean := false;
    variable unsampled : natural := 0;
    type t_pos is array (0 to 2, 0 to 31) of natural;
    variable fall_pos, rise_pos : t_pos := (others => (others => 0));
    -- kinds of access in a port cycle (edge 1 .. edge 1'), from the reference pins
    constant K_N : natural := 16;
    type t_kinds is array (0 to K_N - 1) of natural;
    type t_knames is array (0 to K_N - 1) of string(1 to 8);
    constant KNAMES : t_knames := ("ROML rd ", "ROML wr ", "ROMH rd ", "ROMH wr ", "IO1 rd  ", "IO1 wr  ", "IO2 rd  ", "IO2 wr  ", "VIC ROMH", "unmapped",
                                   "A $Exxx ", "A $Axxx ", "A $8xxx ", "A $DExx ", "A $DFxx ", "BA low  ");
    variable cur_k, prev_k : std_logic_vector(K_N - 1 downto 0) := (others => '0');
    variable entry_k, exit_k : t_kinds := (others => 0);
    variable first_live : boolean := false;
    variable pos : natural;
    variable hw : boolean;
    variable l : line;
    -- select rule of issue #259
    variable pin_mis, reg_w : natural := 0;
    variable dma_live, grace_live, sense_live, sensedec_live, recharge_live, ntsc_live, sim_live : natural := 0;
    variable sel_now, sel_prev, sel_reg, sel_pin : std_logic_vector(0 to 3) := (others => '1');
    type t_selpos is array (0 to 3, 0 to 31) of natural;
    variable sel_fall, sel_rise : t_selpos := (others => (others => 0));
    type t_sel4 is array (0 to 3) of natural;
    variable sel_held : t_sel4 := (others => 0);
    type t_selnames is array (0 to 3) of string(1 to 5);
    constant SELNAMES : t_selnames := ("/ROML", "/ROMH", "/IO1 ", "/IO2 ");
    procedure fail(msg : string) is
    begin
      fails := fails + 1;
      if fails <= 30 then report "FAIL: " & msg & " (tick pos " & integer'image(pos) & ", " & time'image(now) & ")" severity error; end if;
    end;
    procedure mis(k : natural; name : string) is
    begin
      mis_cnt(k) := mis_cnt(k) + 1;
      if mis_cnt(k) <= 3 then fail(name & " differs from the reference"); else fails := fails + 1; end if;
    end;
    procedure kind(bit : natural) is begin cur_k(bit) := '1'; end;
  begin
    -- before the first clock edge: the initial values of the pin registers are the quiet port
    wait for 1 ns;
    pos := 0;
    if cart_out_roml_n_q /= '1' or cart_out_romh_n_q /= '1' or cart_out_io1_n_q /= '1' or cart_out_io2_n_q /= '1' or cart_out_rw_q /= '1' or
       std_logic_vector(cart_out_a_q) /= x"0000" or
       cart_pin_roml_n_q /= '1' or cart_pin_romh_n_q /= '1' or cart_pin_io1_n_q /= '1' or cart_pin_io2_n_q /= '1' then
      fail("pin registers do not start as the quiet port");
    end if;
    loop
      wait until falling_edge(clk_main_i);
      exit when tb_done;
      ticks := ticks + 1;
      pos := tb_p_cycle;
      hw := c64_exp_port_mode_i(0) = '0';
      sel_now := cart_roml_o & cart_romh_o & (cart_io1_o or not cart_ctrl_oe_o) & (cart_io2_o or not cart_ctrl_oe_o);
      sel_reg := cart_out_roml_n_q & cart_out_romh_n_q & cart_out_io1_n_q & cart_out_io2_n_q;
      sel_pin := cart_pin_roml_n_q & cart_pin_romh_n_q & cart_pin_io1_n_q & cart_pin_io2_n_q;
      -- port cycle bookkeeping (the reference pins: what the port shows without the rule)
      if pos = 1 then
        if first_live and tb_rst_d = '0' then
          for i in 0 to K_N - 1 loop if cur_k(i) = '1' then exit_k(i) := exit_k(i) + 1; end if; end loop;
        end if;
        first_live := false;
        prev_k := cur_k; cur_k := (others => '0');
      end if;
      if b_cart_ba_o = '0' then kind(15); end if;
      if pos >= 1 and pos <= 16 then
        if b_cart_romh_o = '0' then kind(8); end if;
      else
        if b_cart_roml_o = '0' then if b_cart_rw_o = '1' then kind(0); else kind(1); end if; end if;
        if b_cart_romh_o = '0' then if b_cart_rw_o = '1' then kind(2); else kind(3); end if; end if;
        if b_cart_io1_o  = '0' then if b_cart_rw_o = '1' then kind(4); else kind(5); end if; end if;
        if b_cart_io2_o  = '0' then if b_cart_rw_o = '1' then kind(6); else kind(7); end if; end if;
        if tb_umax_q = '1' and pos >= 17 then kind(9); end if;
        if pos = 24 then
          if b_cart_a_o(15 downto 13) = "111" then kind(10); end if;
          if b_cart_a_o(15 downto 13) = "101" then kind(11); end if;
          if b_cart_a_o(15 downto 13) = "100" then kind(12); end if;
          if b_cart_a_o(15 downto 8) = x"DE" then kind(13); end if;
          if b_cart_a_o(15 downto 8) = x"DF" then kind(14); end if;
        end if;
      end if;
      -- window entries and exits
      if tb_rst_d = '1' and prev_w = '0' then
        entries := entries + 1; wlen := 0;
        if cart_in_dma_n_q = '0' then entries_dma := entries_dma + 1; end if;
        if cart_reset_counter /= 0 then entries_ef3 := entries_ef3 + 1; end if;
        for i in 0 to K_N - 1 loop if prev_k(i) = '1' then entry_k(i) := entry_k(i) + 1; end if; end loop;
        if pos /= 1 then fail("quiet window begins at tick " & integer'image(pos) & ", not at tick 1"); end if;
      end if;
      if tb_rst_d = '1' then wlen := wlen + 1; end if;
      if tb_rst_d = '0' and prev_w = '1' then
        exits := exits + 1;
        if wlen = 32 then one_cycle_w := one_cycle_w + 1; end if;
        if cart_in_dma_n_q = '0' then exits_dma := exits_dma + 1; end if;
        first_live := true;
        if pos /= 1 then fail("quiet window ends at tick " & integer'image(pos) & ", not at tick 1"); end if;
      end if;
      if tb_rst_d = '1' and prev_w = '1' then
        if cart_in_dma_n_q = '0' and prev_dma = '1' then dma_starts_w := dma_starts_w + 1; end if;
        if cart_in_dma_n_q = '1' and prev_dma = '0' then dma_ends_w := dma_ends_w + 1; end if;
        if c64_exp_port_mode_i(0) /= prev_mode then mode_sw_w := mode_sw_w + 1; end if;
      end if;
      if tb_rst_d = '1' then
        if core_dma_grace = '1' then grace_w := grace_w + 1; end if;
        if cart_in_dma_n_q = '0' and cart_ba_drive_high = '1' then recharge_w := recharge_w + 1; end if;
        if cart_in_dma_n_q = '0' and core_ba = '0' then stall_w := stall_w + 1; end if;
      end if;
      -- reset_core_n: position of its edges, pulses the core never sampled
      if reset_core_n = '0' and prev_rcn = '1' then
        fall_pos(minimum(tb_src, 2), pos) := fall_pos(minimum(tb_src, 2), pos) + 1;
        pulse_sampled := tb_p_reset = '1';
      end if;
      if reset_core_n = '0' and tb_p_reset = '1' then pulse_sampled := true; end if;
      if reset_core_n = '1' and prev_rcn = '0' then
        rise_pos(minimum(tb_src, 2), pos) := rise_pos(minimum(tb_src, 2), pos) + 1;
        if not pulse_sampled then unsampled := unsampled + 1; end if;
      end if;
      -- bus fights on the data bus: FPGA drives while the cartridge drives
      if cart_data_oe_o = '1' and tb_cart_d_oe = '1' then
        fights_n := fights_n + 1;
        if fights_n <= 3 then fail("bus fight on the data bus"); end if;
      end if;
      if b_cart_data_oe_o = '1' and b_cart_rw_o = '1' and cart_dma_i = '1' and cart_in_dma_n_q = '1' and hw and
         (b_cart_roml_o = '0' or b_cart_romh_o = '0' or (b_cart_ctrl_oe_o = '1' and (b_cart_io1_o = '0' or b_cart_io2_o = '0'))) then
        fights_b := fights_b + 1;
      end if;
      -- a 1541 Ultimate with Kernal replacement probes PHI2-high reads of $E000-$FFFF with BA high (no select needed)
      if tb_rst_d = '1' and hw and pos = 24 then
        if cart_addr_oe_o = '1' and cart_a_o(15 downto 13) = "111" and cart_rw_o = '1' and cart_ba_o = '1' and cart_phi2_o = '1' then
          probe_n := probe_n + 1;
          if probe_n <= 3 then fail("a Kernal read on the port in reset (an Ultimate with Kernal replacement would probe it)"); end if;
        end if;
        if b_cart_addr_oe_o = '1' and b_cart_a_o(15 downto 13) = "111" and b_cart_rw_o = '1' and b_cart_ba_o = '1' and b_cart_phi2_o = '1' then
          probe_b := probe_b + 1;
        end if;
      end if;
      -- the select rule of issue #259: each pin register equals the registered decode ORed with its copy one
      -- tick older (b_rel_*, computed from the reference); inside the quiet window all registers in front of
      -- the pins hold the quiet values
      if tb_rst_d = '0' or DIFF_MODE then
        if cart_pin_roml_n_q /= b_rel_roml then pin_mis := pin_mis + 1; if pin_mis <= 3 then fail("cart_pin_roml_n_q breaks the select rule"); end if; end if;
        if cart_pin_romh_n_q /= b_rel_romh then pin_mis := pin_mis + 1; if pin_mis <= 3 then fail("cart_pin_romh_n_q breaks the select rule"); end if; end if;
        if cart_pin_io1_n_q  /= b_rel_io1  then pin_mis := pin_mis + 1; if pin_mis <= 3 then fail("cart_pin_io1_n_q breaks the select rule"); end if; end if;
        if cart_pin_io2_n_q  /= b_rel_io2  then pin_mis := pin_mis + 1; if pin_mis <= 3 then fail("cart_pin_io2_n_q breaks the select rule"); end if; end if;
      end if;
      if tb_rst_d = '1' then
        if cart_out_roml_n_q /= '1' or cart_out_romh_n_q /= '1' or cart_out_io1_n_q /= '1' or cart_out_io2_n_q /= '1' or
           cart_out_rw_q /= '1' or std_logic_vector(cart_out_a_q) /= x"0000" or
           cart_pin_roml_n_q /= '1' or cart_pin_romh_n_q /= '1' or cart_pin_io1_n_q /= '1' or cart_pin_io2_n_q /= '1' then
          reg_w := reg_w + 1;
          if reg_w <= 3 then fail("a register in front of the pins is not quiet inside the window"); end if;
        end if;
      end if;
      -- select edges on the pins (as the FPGA drives them), by tick, and ticks in which the rule holds a select back
      for i in 0 to 3 loop
        if sel_now(i) = '0' and sel_prev(i) = '1' then sel_fall(i, pos) := sel_fall(i, pos) + 1; end if;
        if sel_now(i) = '1' and sel_prev(i) = '0' then sel_rise(i, pos) := sel_rise(i, pos) + 1; end if;
        if sel_reg(i) = '0' and sel_pin(i) = '1' then sel_held(i) := sel_held(i) + 1; end if;
      end loop;
      sel_prev := sel_now;
      if cart_in_dma_n_q = '0' and tb_rst_d = '0' then
        dma_live := dma_live + 1;
        if core_dma_grace = '1' then grace_live := grace_live + 1; end if;
        if core_dma_sense_cyc = '1' then sense_live := sense_live + 1; end if;
        if core_dma_sense_dec = '1' then sensedec_live := sensedec_live + 1; end if;
        if cart_ba_drive_high = '1' then recharge_live := recharge_live + 1; end if;
      end if;
      if c64_ntsc_i = '1' and tb_rst_d = '0' then ntsc_live := ntsc_live + 1; end if;
      if c64_exp_port_mode_i(0) = '1' and tb_rst_d = '0' then sim_live := sim_live + 1; end if;
@TURBOCHK@
      -- comparisons
@ALWAYS@
      if tb_rst_d = '0' then
        live_ticks := live_ticks + 1;
@LIVE@
      elsif hw then
        if cart_roml_o /= '1' then fail("/ROML not high in reset"); end if;
        if cart_romh_o /= '1' then fail("/ROMH not high in reset"); end if;
        if cart_in_dma_n_q = '1' then
          quiet_ticks := quiet_ticks + 1;
          if cart_io1_o  /= '1' then fail("/IO1 not high in reset"); end if;
          if cart_io2_o  /= '1' then fail("/IO2 not high in reset"); end if;
          if cart_rw_o   /= '1' then fail("R/W not high in reset"); end if;
          if cart_data_oe_o /= '0' then fail("data bus driven in reset"); end if;
          if std_logic_vector(cart_a_o) /= x"0000" then fail("address in reset is $" & h(cart_a_o) & ", not $0000"); end if;
        else
          dma_w_ticks := dma_w_ticks + 1;
@DMA@
        end if;
      else
        sim_w_ticks := sim_w_ticks + 1;
@SIM@
      end if;
      prev_w := tb_rst_d; prev_rcn := reset_core_n; prev_dma := cart_in_dma_n_q; prev_mode := c64_exp_port_mode_i(0);
    end loop;
    wait for 1 ns;                    -- selchk has delivered tb_sel_fails
    -- summary
    report "STAT ticks " & integer'image(ticks) & ", live " & integer'image(live_ticks) & ", quiet " & integer'image(quiet_ticks) &
           ", /DMA inside the window " & integer'image(dma_w_ticks) & ", ""Simulate cartridge"" inside the window " & integer'image(sim_w_ticks);
    report "STAT quiet windows: entries " & integer'image(entries) & ", exits " & integer'image(exits) &
           ", of one cycle " & integer'image(one_cycle_w) &
           ", entries with /DMA low " & integer'image(entries_dma) & ", exits with /DMA low " & integer'image(exits_dma) &
           ", /DMA falls inside " & integer'image(dma_starts_w) & ", /DMA rises inside " & integer'image(dma_ends_w) &
           ", mode switches inside " & integer'image(mode_sw_w);
    report "STAT inside the window with /DMA low: ticks of a VIC stall " & integer'image(stall_w) & ", of a grace cycle " & integer'image(grace_w) &
           ", of the BA recharge " & integer'image(recharge_w);
    report "STAT reset_core_n pulses the core never sampled: " & integer'image(unsampled) & ", windows of an EF3 reset request: " & integer'image(entries_ef3);
    report "STAT cycles in reset with a Kernal read on the pins (Ultimate probe): under test " & integer'image(probe_n) & ", reference " & integer'image(probe_b);
    for s in 0 to 2 loop
      write(l, string'("STAT reset_core_n falls (source ")); write(l, s); write(l, string'(") by tick:"));
      for p in 0 to 31 loop write(l, string'(" ")); write(l, fall_pos(s, p)); end loop;
      writeline(output, l);
      write(l, string'("STAT reset_core_n rises (source ")); write(l, s); write(l, string'(") by tick:"));
      for p in 0 to 31 loop write(l, string'(" ")); write(l, rise_pos(s, p)); end loop;
      writeline(output, l);
    end loop;
    write(l, string'("STAT last live port cycle before a window:"));
    for i in 0 to K_N - 1 loop write(l, string'(" ") & KNAMES(i) & "=" ); write(l, entry_k(i)); end loop;
    writeline(output, l);
    write(l, string'("STAT first live port cycle after a window:"));
    for i in 0 to K_N - 1 loop write(l, string'(" ") & KNAMES(i) & "=" ); write(l, exit_k(i)); end loop;
    writeline(output, l);
    report "STAT data bus fights: under test " & integer'image(fights_n) & ", reference " & integer'image(fights_b);
    report "STAT select rule (#259): ticks compared " & integer'image(ticks) & ", pin registers breaking the rule " & integer'image(pin_mis) &
           ", window ticks with a register not quiet " & integer'image(reg_w);
    report "STAT live ticks with /DMA low " & integer'image(dma_live) & ": grace " & integer'image(grace_live) & ", sense cycle " & integer'image(sense_live) &
           ", sense decided " & integer'image(sensedec_live) & ", BA driven high " & integer'image(recharge_live) &
           "; live NTSC ticks " & integer'image(ntsc_live) & ", live ""Simulate cartridge"" ticks " & integer'image(sim_live);
    for i in 0 to 3 loop
      write(l, string'("STAT ") & SELNAMES(i) & string'(" falls by tick:"));
      for p in 0 to 31 loop write(l, string'(" ")); write(l, sel_fall(i, p)); end loop;
      writeline(output, l);
      write(l, string'("STAT ") & SELNAMES(i) & string'(" rises by tick:"));
      for p in 0 to 31 loop write(l, string'(" ")); write(l, sel_rise(i, p)); end loop;
      writeline(output, l);
      write(l, string'("STAT ") & SELNAMES(i) & string'(" ticks held back by the rule (decode low, pin register high): "));
      write(l, sel_held(i));
      writeline(output, l);
    end loop;
    -- coverage the scenario must reach
    if entries = 0 then fail("no quiet window at all"); end if;
    if SCEN = "q2" then
      for s in 0 to 1 loop
        for p in 0 to 31 loop
          if fall_pos(s, p) = 0 then fail("q2 coverage: no reset_core_n fall at tick " & integer'image(p) & " (source " & integer'image(s) & ")"); end if;
          if rise_pos(s, p) = 0 then fail("q2 coverage: no reset_core_n rise at tick " & integer'image(p) & " (source " & integer'image(s) & ")"); end if;
        end loop;
      end loop;
      if unsampled = 0 then fail("q2 coverage: no reset pulse that the core never sampled"); end if;
      if one_cycle_w = 0 then fail("q2 coverage: no window of exactly one cycle"); end if;
    end if;
    if SCEN = "q2" or SCEN = "q7" then
      if entries_dma = 0 or exits_dma = 0 or dma_starts_w = 0 or dma_ends_w = 0 then fail("q2 coverage: /DMA corners missing"); end if;
      if mode_sw_w < 2 then fail("q2 coverage: no switch of the Expansion Port mode inside a window"); end if;
      if sim_w_ticks = 0 then fail("q2 coverage: no window in ""Simulate cartridge"" mode"); end if;
    end if;
    if SCEN = "q2" or SCEN = "q3" then
      for i in 0 to K_N - 1 loop
        if entry_k(i) = 0 then fail("coverage: no window after a port cycle with " & KNAMES(i)); end if;
      end loop;
      if exit_k(8) = 0 then fail("coverage: no window followed by an Ultimax VIC fetch"); end if;
    end if;
    if SCEN = "q5" then
      -- soft, cartridge (R5/R6 only), two mode resets, hard, the mode reset after prevent_reset, an aborted
      -- and re-armed mode reset (two windows); none while prevent_reset = '1'
      if not is_r3r4 and entries /= 8 then fail("q5: " & integer'image(entries) & " quiet windows instead of 8"); end if;
      if is_r3r4 and (entries_ef3 = 0 or entries /= 7 + entries_ef3) then
        fail("q5: " & integer'image(entries) & " quiet windows, " & integer'image(entries_ef3) & " of them EF3 resets (expected 7 + at least one)");
      end if;
    end if;
    if SCEN = "q8" then
      if grace_live = 0 or sense_live = 0 or sensedec_live = 0 or recharge_live = 0 then fail("q8 coverage: a DMA corner (grace, sense, BA recharge) is missing"); end if;
      if ntsc_live = 0 or sim_live = 0 then fail("q8 coverage: no live NTSC or no live ""Simulate cartridge"" ticks"); end if;
      for i in 0 to 3 loop
        if sel_fall(i, 18) = 0 then fail("q8 coverage: no " & SELNAMES(i) & " of a CPU access"); end if;
      end loop;
      if sel_fall(1, 3) = 0 then fail("q8 coverage: no /ROMH of an Ultimax VIC fetch"); end if;
    end if;
    if SCEN = "q4" then
      if not tb_kff_released then fail("Q4: the Kung Fu Flash 2 model never saw 100 quiet PHI2 periods, /RESET stays low"); end if;
      if not tb_kff_fetch_ok then fail("Q4: no complete Ultimax read of the reset vector at $FFFC via /ROMH"); end if;
    end if;
@TURBOSTAT@
    for k in 0 to @NOUTS@ - 1 loop
      if mis_cnt(k) > 0 then report "STAT mismatching ticks of output " & integer'image(k) & ": " & integer'image(mis_cnt(k)); end if;
    end loop;
    if fails = 0 and tb_sel_fails = 0 then
      report "ALL CHECKS PASSED";
    else
      report "CHECKS FAILED: " & integer'image(fails) & ", select rule (selchk): " & integer'image(tb_sel_fails) severity error;
    end if;
    wait;
  end process;
""".replace("@TURBOVARS@", TURBOVARS).replace("@TURBOCHK@", TURBOCHK).replace("@TURBOSTAT@", TURBOSTAT) \
   .replace("@ALWAYS@", "\n".join(cmp_always)).replace("@LIVE@", "\n".join("  " + x for x in cmp_live)) \
   .replace("@DMA@", "\n".join("    " + x for x in cmp_dma)).replace("@SIM@", "\n".join("  " + x for x in cmp_sim)).replace("@NOUTS@", str(N_OUTS))

KFF = r'''  -- ===== Q4: the start of a Kung Fu Flash 2 as far as it concerns the port =====
  -- The KFF2 holds /RESET low and /GAME low (Ultimax) and waits in c64_wait_valid_clock() for 100
  -- consecutive valid PHI2 periods. HYPOTHESIS encoded here (issue #233, doc/dev-kff2/STATUS.md): any
  -- change of a port line other than PHI2, the dot clock and BA within a PHI2 period spoils that
  -- period and restarts the count. This guards the property "quiet port in reset"; it does not prove
  -- the electrical mechanism. After 100 quiet periods the model releases /RESET and the C64 must
  -- fetch the reset vector from the cartridge: an Ultimax read of $FFFC via /ROMH, complete on the
  -- pins (address from edge 17; /ROMH from edge 18 (issue #259), or already low from the VIC-II fetch
  -- before it (the usual case in Ultimax mode); to edge 1'; R/W high, data bus released by the FPGA).
  kff : process
    variable lines, prev_lines : std_logic_vector(34 downto 0) := (others => 'X');
    variable dirty : boolean := true;
    variable prev_phi : std_logic := '0';
    variable cnt, best, periods : natural := 0;
    variable run, run_pos : natural := 0;
    variable run_bad : boolean := false;
    variable romh_prev, run_cont : std_logic := '1';   -- /ROMH in the tick before; /ROMH low before the run (continued)
  begin
    if SCEN /= "q4" then wait; end if;
    tb_kff_reset_n <= '0';
    loop
      wait until falling_edge(clk_main_i);
      exit when tb_done;
      lines := std_logic_vector(tb_net_a) & std_logic_vector(tb_net_d) & cart_roml_o & cart_romh_o & cart_io1_i & cart_io2_i &
               tb_net_rw & cart_reset_i & cart_dma_i & cart_game_i & cart_exrom_i & cart_nmi_i & cart_irq_i;
      if lines /= prev_lines then dirty := true; end if;
      prev_lines := lines;
      if cart_phi2_o = '0' and prev_phi = '1' and not tb_kff_released then
        periods := periods + 1;
        if dirty then cnt := 0; else cnt := cnt + 1; end if;
        if cnt > best then best := cnt; end if;
        if cnt = 100 then
          report "KFF2 model: 100 quiet PHI2 periods after " & integer'image(periods) & " periods, /RESET released";
          tb_kff_reset_n  <= '1';
          tb_kff_released <= true;
        end if;
        dirty := false;
      end if;
      prev_phi := cart_phi2_o;
      if tb_kff_released and not tb_kff_fetch_ok then
        if cart_romh_o = '0' and tb_net_a = x"FFFC" and tb_net_rw = '1' then
          if run = 0 then run_pos := tb_p_cycle; run_bad := false; run_cont := not romh_prev; end if;
          run := run + 1;
          if cart_data_oe_o /= '0' or cart_roml_o /= '1' or cart_io1_o /= '1' or cart_io2_o /= '1' then run_bad := true; end if;
        elsif run > 0 then
          report "KFF2 model: reset vector fetch $FFFC with /ROMH low for " & integer'image(run) & " ticks from tick " &
                 integer'image(run_pos) & ", /ROMH low before: " & std_logic'image(run_cont) &
                 " (expected 15 ticks from tick 18, one tick after the PHI2 rise and the address (issue #259), or 16 ticks from" &
                 " tick 17 when /ROMH of the VIC fetch before it continues)";
          if ((run = 15 and run_pos = 18 and run_cont = '0') or (run = 16 and run_pos = 17 and run_cont = '1')) and not run_bad then
            tb_kff_fetch_ok <= true;
          end if;
          run := 0;
        end if;
      end if;
      romh_prev := cart_romh_o;
    end loop;
    report "KFF2 model: PHI2 periods seen " & integer'image(periods) & ", longest run of quiet periods while /RESET was held " & integer'image(best);
    wait;
  end process;

  -- ===== tick table around the first window exit after the KFF2's release and the next entry (Q4) =====
  table : process
    constant RW : natural := 46;
    type t_ring is array (0 to 63) of string(1 to RW);
    variable ring : t_ring;
    variable wr : natural := 0;
    variable prev_w : std_logic := '1';
    variable printing, done_exit, done_entry : boolean := false;
    variable left : natural := 0;
    variable row : string(1 to RW);
    function hx(v : unsigned) return string is begin return to_hstring(v); end;
    function p2(n : natural) return string is begin if n < 10 then return " " & integer'image(n); else return integer'image(n); end if; end;
  begin
    if SCEN /= "q4" then wait; end if;
    loop
      wait until falling_edge(clk_main_i);
      exit when tb_done;
      row := p2(tb_p_cycle) & "  " & b(cart_phi2_o) & b(cart_dotclock_o) & b(cart_ba_o) & " " & b(cart_reset_i) &
             " | " & hx(cart_a_o) & " " & b(cart_roml_o) & b(cart_romh_o) & b(cart_io1_o) & b(cart_io2_o) & " " & b(cart_rw_o) & " " & b(cart_data_oe_o) &
             " | " & hx(b_cart_a_o) & " " & b(b_cart_roml_o) & b(b_cart_romh_o) & b(b_cart_io1_o) & b(b_cart_io2_o) & " " & b(b_cart_rw_o) & " " & b(b_cart_data_oe_o) &
             " | " & b(tb_p_reset) & b(tb_rst_d);
      ring(wr mod 64) := row; wr := wr + 1;
      if printing then
        report "TABLE " & row;
        left := left - 1;
        if left = 0 then printing := false; end if;
      elsif tb_kff_released and ((tb_rst_d = '0' and prev_w = '1' and not done_exit) or (tb_rst_d = '1' and prev_w = '0' and done_exit and not done_entry)) then
        if done_exit then done_entry := true; report "TABLE ===== window entry (soft reset, Ultimax) ====="; else done_exit := true; report "TABLE ===== window exit (the KFF2 releases /RESET) ====="; end if;
        report "TABLE pos  PDB R | under test: A    LHIJ W D | reference: A   LHIJ W D | rst W";
        report "TABLE            (P PHI2, D DOTCLK, B BA, R /RESET pin; L H I J = /ROML /ROMH /IO1 /IO2, W = R/W, D = data bus driven by the FPGA)";
        for i in 40 downto 1 loop report "TABLE " & ring((wr - 1 - i) mod 64); end loop;
        report "TABLE " & row;
        printing := true; left := 40;
      end if;
      prev_w := tb_rst_d;
    end loop;
    wait;
  end process;
'''

EDGES = r'''  -- ===== q6 (report): port lines that switch at the PHI2 edges while the C64 is in reset =====
  -- For the code under test and for the reference, per C64 cycle in reset: how many of the lines
  -- A15..A0, D7..D0 (as driven by the FPGA; a released line counts as 'Z'), /ROML, /ROMH, /IO1, /IO2,
  -- R/W, BA and the dot clock change at the edge into tick 17 (PHI2 rises), at the edges one tick
  -- before and after it (16, 18), at the edge into tick 31 (PHI2 falls) and one tick before and after
  -- it (30, 0), and at all 32 edges of the cycle. Situation 1: the cartridge asserts Ultimax (/GAME
  -- low); situation 2: /GAME and /EXROM high.
  edges : process
    type t_acc is array (1 to 2, 0 to 1, 0 to 31) of natural;   -- situation, 0 under test / 1 reference, edge
    variable acc : t_acc := (others => (others => (others => 0)));
    type t_ncyc is array (1 to 2) of natural;
    variable ncyc : t_ncyc := (others => 0);
    variable vn, vb, pn, pb : std_logic_vector(30 downto 0) := (others => 'X');
    variable sit : natural;
    variable inreset : boolean := false;
    variable l : line;
    function dz(oe : std_logic; d : unsigned(7 downto 0)) return std_logic_vector is
    begin
      if oe = '1' then return std_logic_vector(d); else return "ZZZZZZZZ"; end if;
    end;
    function nchg(a, b : std_logic_vector) return natural is
      variable n : natural := 0;
    begin
      for i in a'range loop if a(i) /= b(i) then n := n + 1; end if; end loop;
      return n;
    end;
    procedure pr(s : natural; who : natural; name : string) is
      variable tot : natural := 0;
    begin
      for e in 0 to 31 loop tot := tot + acc(s, who, e); end loop;
      write(l, string'("EDGES situation ") & integer'image(s) & " " & name & ": per cycle, lines changing at edge 17 (PHI2 rise) ");
      write(l, real(acc(s, who, 17)) / real(ncyc(s)), right, 0, 2);
      write(l, string'(", at 16 and 18 ")); write(l, real(acc(s, who, 16) + acc(s, who, 18)) / real(ncyc(s)), right, 0, 2);
      write(l, string'(", at 31 (PHI2 fall) ")); write(l, real(acc(s, who, 31)) / real(ncyc(s)), right, 0, 2);
      write(l, string'(", at 30 and 0 ")); write(l, real(acc(s, who, 30) + acc(s, who, 0)) / real(ncyc(s)), right, 0, 2);
      write(l, string'(", in the whole cycle ")); write(l, real(tot) / real(ncyc(s)), right, 0, 2);
      write(l, string'(" (") & integer'image(ncyc(s)) & " cycles)");
      writeline(output, l);
      write(l, string'("EDGES situation ") & integer'image(s) & " " & name & ": changes by edge 0..31 (sum over the cycles):");
      for e in 0 to 31 loop write(l, string'(" ") & integer'image(acc(s, who, e))); end loop;
      writeline(output, l);
    end;
  begin
    if SCEN /= "q6" then wait; end if;
    loop
      wait until falling_edge(clk_main_i);
      exit when tb_done;
      vn := std_logic_vector(cart_a_o) & dz(cart_data_oe_o, cart_d_o) & cart_roml_o & cart_romh_o & cart_io1_o & cart_io2_o & cart_rw_o & cart_ba_o & cart_dotclock_o;
      vb := std_logic_vector(b_cart_a_o) & dz(b_cart_data_oe_o, b_cart_d_o) & b_cart_roml_o & b_cart_romh_o & b_cart_io1_o & b_cart_io2_o & b_cart_rw_o & b_cart_ba_o & b_cart_dotclock_o;
      if tb_p_cycle = 1 then
        -- a cycle on the pins runs from edge 1 to edge 1'; count it if the core was in reset throughout
        inreset := tb_rst_d = '1' and tb_p_reset = '1';
        if inreset then
          if tb_mode = 3 then sit := 1; elsif tb_mode = 0 then sit := 2; else sit := 0; end if;
          if sit /= 0 then ncyc(sit) := ncyc(sit) + 1; end if;
        end if;
      end if;
      if inreset and sit /= 0 and tb_rst_d = '1' then
        acc(sit, 0, tb_p_cycle) := acc(sit, 0, tb_p_cycle) + nchg(vn, pn);
        acc(sit, 1, tb_p_cycle) := acc(sit, 1, tb_p_cycle) + nchg(vb, pb);
      end if;
      pn := vn; pb := vb;
    end loop;
    for s in 1 to 2 loop
      if ncyc(s) > 0 then pr(s, 0, "under test"); pr(s, 1, "reference "); end if;
    end loop;
    wait;
  end process;
'''

SELCHK = r'''  -- ===== the select rule of issue #259 on the pins, checked without the reference =====
  -- The checks S1 to S5 are described in CORE/vhdl/test/tb_cartsel/run.sh. They count for the verdict in
  -- tb_cartsel (SELF=1); in tb_cartquiet they are printed only (SEL lines).
  selchk : process
    type t_h is array (0 to 1, 0 to 31) of natural;
    type t_hs is array (0 to 1, 0 to 3, 0 to 31) of natural;
    type t_hl is array (0 to 1, 0 to 3, 0 to 40) of natural;
    type t_ev is array (0 to 3, 0 to 1, 0 to 31) of natural;
    type t_n4 is array (0 to 3) of natural;
    type t_b4 is array (0 to 3) of unsigned(7 downto 0);
    type t_ring is array (0 to 31) of std_logic_vector(8 downto 0);
    type t_names is array (0 to 3) of string(1 to 5);
    constant NAMES : t_names := ("/ROML", "/ROMH", "/IO1 ", "/IO2 ");
    variable phr, phf, ach, rwch, ecpu, evic : t_h := (others => (others => 0));
    variable wds, wdsv : t_h := (others => (others => 0));
    variable sfall, srise : t_hs := (others => (others => (others => 0)));
    variable slen : t_hl := (others => (others => (others => 0)));
    variable ev : t_ev := (others => (others => (others => 0)));
    variable dmafall : t_n4 := (others => 0);
    variable wrel0 : t_n4 := (others => 0);
    variable nomap : t_n4 := (others => 0);          -- falls after a decode change without an access change (map switched by /GAME, /EXROM)
    variable s1pos : t_h := (others => (others => 0)); -- S1 failures by tick (row 0)
    variable qfa, seen : std_logic_vector(0 to 3) := (others => '0');
    variable dmap : boolean := false;
    variable mapchg : natural := 0;                  -- ticks since the model cartridge switched the memory map (counts down)
    variable mode_p : natural := 3;
    variable s1stale, s1map : natural := 0;
    variable qpp : std_logic_vector(0 to 3) := (others => '1');   -- registered decode two ticks ago
    type t_coin is array (0 to 2, 0 to 10) of natural;            -- kind of fall (0 CPU, 1 VIC /ROMH, 2 /DMA), line
    variable coin : t_coin := (others => (others => 0));
    variable nfall : t_n4 := (others => 0);                        -- falls per kind (index 0 to 2)
    variable pulses : t_n4 := (others => 0);                       -- one-tick pulses of the registered decode
    variable kd : natural;
    variable dotc, dotcp, bap, rstp, rst_i : std_logic := '1';
    variable dn, dnp : unsigned(7 downto 0) := x"00";
    type t_lnames is array (0 to 10) of string(1 to 10);
    constant LNAMES : t_lnames := ("address   ", "R/W       ", "data(net) ", "data dir  ", "PHI2      ", "dot clock ",
                                   "BA        ", "/RESET    ", "other sel ", "/DMA      ", "/GAME,EXRM");
    variable gp, ep, dmanp : std_logic := '1';
    variable runlen : t_n4 := (others => 0);
    variable wbyte : t_b4 := (others => x"00");
    variable ring : t_ring := (others => (others => '0'));
    variable s, sp, q, qp, d, dp : std_logic_vector(0 to 3) := (others => '1');
    variable a, ap : unsigned(15 downto 0) := x"0000";
    variable aq, aqp : unsigned(15 downto 0) := x"0000";   -- cart_out_a_q now and one tick ago
    variable rwq, rwqp : std_logic := '1';                  -- cart_out_rw_q now and one tick ago
    variable achg : std_logic;
    variable dd, ddp : unsigned(7 downto 0) := x"00";
    variable rw, rwp, phi, phip, doe, doep : std_logic := '1';
    variable hw, hwp, dma : boolean := false;
    variable pos, std, k, wr : natural := 0;
    variable fails, nticks : natural := 0;
    variable l : line;
    type t_tr is array (0 to 7) of string(1 to 60);
    variable tr : t_tr := (others => (others => ' '));
    variable trw : natural := 0;
    type t_kind is array (1 to 4) of natural;
    variable kfails : t_kind := (others => 0);
    procedure sfail(msg : string; i : natural) is
      variable k : natural := 1;
    begin
      fails := fails + 1;
      if msg(1 to 2) = "S1" then k := 1; elsif msg(1 to 2) = "S2" then k := 2; elsif msg(1 to 2) = "S3" then k := 3; else k := 4; end if;
      kfails(k) := kfails(k) + 1;
      if kfails(k) <= 6 then
        report "FAIL: SEL " & msg & " (" & NAMES(i) & ", tick pos " & integer'image(pos) & ", " & time'image(now) & ")" severity error;
        for j in 7 downto 0 loop report "SELTRACE " & tr((trw - 1 - j) mod 8); end loop;
      end if;
    end;
    procedure hist(name : string; row : natural; h : t_h) is
    begin
      write(l, string'("SELTAB ") & name & ":");
      for p in 0 to 31 loop if h(row, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(h(row, p))); end if; end loop;
      writeline(output, l);
    end;
  begin
    loop
      wait until falling_edge(clk_main_i);
      exit when tb_done;
      pos := tb_p_cycle;
      std := 0; if c64_ntsc_i = '1' then std := 1; end if;
      hw  := c64_exp_port_mode_i(0) = '0';
      dma := cart_in_dma_n_q = '0';
      s := cart_roml_o & cart_romh_o & cart_io1_o & cart_io2_o;
      d := cart_roml_oe_o & cart_romh_oe_o & cart_ctrl_oe_o & cart_ctrl_oe_o;
      q := cart_out_roml_n_q & cart_out_romh_n_q & cart_out_io1_n_q & cart_out_io2_n_q;
      a := tb_net_a; rw := tb_net_rw; phi := cart_phi2_o; doe := cart_data_oe_o; dd := cart_d_o;
      aq := cart_out_a_q; rwq := cart_out_rw_q;
      dotc := cart_dotclock_o; dn := tb_net_d; rst_i := cart_reset_i;
      for j in 0 to 3 loop
        if q(j) = '1' and qp(j) = '0' and qpp(j) = '1' then pulses(j) := pulses(j) + 1; end if;
      end loop;
      tr(trw mod 8) := (others => ' ');
      tr(trw mod 8)(1 to 50) := (integer'image(pos / 10) & integer'image(pos mod 10)) & " A=" & to_hstring(a) & " W=" & std_logic'image(rw)(2) &
        " LHIJ=" & std_logic'image(s(0))(2) & std_logic'image(s(1))(2) & std_logic'image(s(2))(2) & std_logic'image(s(3))(2) &
        " qLHIJ=" & std_logic'image(q(0))(2) & std_logic'image(q(1))(2) & std_logic'image(q(2))(2) & std_logic'image(q(3))(2) &
        " oe=" & std_logic'image(doe)(2) & " D=" & to_hstring(dd) & " dma=" & std_logic'image(cart_in_dma_n_q)(2);
      trw := trw + 1;
      achg := '0';
      if SEL_ACHG and (std_logic_vector(aq) /= std_logic_vector(aqp) or rwq /= rwqp) then achg := '1'; end if;
      if tb_mode /= mode_p then mapchg := 64; elsif mapchg > 0 then mapchg := mapchg - 1; end if;
      mode_p := tb_mode;
      if hw and hwp then
        nticks := nticks + 1;
        if phi = '1' and phip = '0' then phr(std, pos) := phr(std, pos) + 1; end if;
        if phi = '0' and phip = '1' then phf(std, pos) := phf(std, pos) + 1; end if;
        if tb_p_enableCpu = '1' then ecpu(std, pos) := ecpu(std, pos) + 1; end if;
        if tb_p_enableVic = '1' then evic(std, pos) := evic(std, pos) + 1; end if;
        if not dma and tb_rst_d = '0' then
          if cart_addr_oe_o = '1' and std_logic_vector(a) /= std_logic_vector(ap) then ach(std, pos) := ach(std, pos) + 1; end if;
          if cart_ctrl_oe_o = '1' and rw /= rwp then rwch(std, pos) := rwch(std, pos) + 1; end if;
        end if;
        for i in 0 to 3 loop
          -- the registered decode falls: with an access change (address or R/W registered at the same edge) or without
          if q(i) = '0' and qp(i) = '1' then
            if std_logic_vector(aq) /= std_logic_vector(aqp) or rwq /= rwqp then qfa(i) := '1'; else qfa(i) := '0'; end if;
          end if;
          -- S2
          if d(i) = '1' then
            if i >= 2 and dma then
              if s(i) /= '1' then sfail("S2: driven low while /DMA is low", i); end if;
            elsif s(i) /= (q(i) or qp(i) or achg) then
              sfail("S2: pin /= registered decode or its value one tick older", i);
            end if;
          end if;
          if d(i) = '1' and dp(i) = '1' then
            if s(i) = '0' and sp(i) = '1' then
              -- the port lines that change at the edge of this fall
              if dma or dmap then kd := 2; elsif i = 1 and pos >= 1 and pos <= 16 then kd := 1; else kd := 0; end if;
              if tb_rst_d = '0' and mapchg = 0 and (kd = 2 or qfa(i) = '1') then
                nfall(kd) := nfall(kd) + 1;
                if std_logic_vector(a) /= std_logic_vector(ap) then coin(kd, 0) := coin(kd, 0) + 1; end if;
                if rw /= rwp then coin(kd, 1) := coin(kd, 1) + 1; end if;
                if std_logic_vector(dn) /= std_logic_vector(dnp) then coin(kd, 2) := coin(kd, 2) + 1; end if;
                if doe /= doep then coin(kd, 3) := coin(kd, 3) + 1; end if;
                if phi /= phip then coin(kd, 4) := coin(kd, 4) + 1; end if;
                if dotc /= dotcp then coin(kd, 5) := coin(kd, 5) + 1; end if;
                if cart_ba_i /= bap then coin(kd, 6) := coin(kd, 6) + 1; end if;
                if rst_i /= rstp then coin(kd, 7) := coin(kd, 7) + 1; end if;
                for j in 0 to 3 loop if j /= i and s(j) /= sp(j) then coin(kd, 8) := coin(kd, 8) + 1; exit; end if; end loop;
                if cart_dma_i /= dmanp then coin(kd, 9) := coin(kd, 9) + 1; end if;
                if cart_game_i /= gp or cart_exrom_i /= ep then coin(kd, 10) := coin(kd, 10) + 1; end if;
              end if;
              -- S1 (not in the tick in which a /DMA begins or ends: the address on the port changes its source there)
              if dma = dmap and (std_logic_vector(a) /= std_logic_vector(ap) or rw /= rwp) then
                s1pos(0, pos) := s1pos(0, pos) + 1;
                if mapchg > 0 then
                  s1map := s1map + 1;   -- the model cartridge switched the memory map (/GAME, /EXROM) in the last 64 ticks
                elsif i = 1 and pos = 2 and qp(i) = '0' and not dma then
                  -- the documented exception: /ROMH of a VIC-II fetch in the PHI2-low half falls at the edge at which the
                  -- fetch address replaces the stale VIC address of tick 1 (that address decoded to ROMH as well)
                  s1stale := s1stale + 1;
                elsif qp(i) = '0' then
                  sfail("S1: falls at an edge at which the address or R/W changes (registered decode low one tick before, for the previous address)", i);
                else
                  sfail("S1: falls at an edge at which the address or R/W changes", i);
                end if;
              end if;
              if dma or dmap then
                dmafall(i) := dmafall(i) + 1;
              elsif qfa(i) = '1' and mapchg = 0 then
                sfall(std, i, pos) := sfall(std, i, pos) + 1;
              end if;
              -- S4 at the fall: a fall caused by an access, outside /DMA (also in the tick before)
              seen(i) := qfa(i);
              if qfa(i) = '0' and not dma then nomap(i) := nomap(i) + 1; end if;
              if not dma and not dmap and qfa(i) = '1' and tb_rst_d = '0' then
                if rw = '1' and (doe /= '0' or doep /= '0') then sfail("S4: data bus not released from the tick before the fall of a read", i); end if;
                if rw = '0' then
                  if doe /= '1' or doep /= '1' or std_logic_vector(dd) /= std_logic_vector(ddp) then sfail("S4: write data not driven from the tick before the fall", i); end if;
                  -- start of the write data: earliest tick of the run of the same driven byte up to now
                  k := 0;
                  while k < 31 and ring((wr - 1 - k) mod 32)(8) = '1' and unsigned(ring((wr - 1 - k) mod 32)(7 downto 0)) = dd loop k := k + 1; end loop;
                  wds(std, (pos + 32 - k) mod 32) := wds(std, (pos + 32 - k) mod 32) + 1;
                end if;
              end if;
              wbyte(i) := dd;
            end if;
            -- S3
            if s(i) = '0' and sp(i) = '0' and (std_logic_vector(a) /= std_logic_vector(ap) or rw /= rwp) then
              if dma then ev(i, 1, pos) := ev(i, 1, pos) + 1; else ev(i, 0, pos) := ev(i, 0, pos) + 1; end if;
              if rw = '0' and rwp = '1' then wbyte(i) := dd; end if;   -- a select that continues from a read into a write
              if not (i >= 2 and dma) and (q(i) /= '0' or qp(i) /= '0') then sfail("S3: address or R/W changes under a low select that the base did not show", i); end if;
            end if;
            -- S4 while low (a select whose fall was seen as the start of an access)
            if s(i) = '0' and sp(i) = '0' and not dma and not dmap and seen(i) = '1' and tb_rst_d = '0' then
              if rw = '1' and doe /= '0' then sfail("S4: data bus driven by the FPGA under a read select", i); end if;
              if rw = '0' and (doe /= '1' or std_logic_vector(dd) /= std_logic_vector(wbyte(i))) then
                if pos = 0 and c64_ram_we = '0' and cart_out_sel = '1' then
                  wrel0(i) := wrel0(i) + 1;   -- the live decode of the next VIC-II fetch from the cartridge turns the bus at tick 0 (as on the base)
                else
                  sfail("S4: write data not held under the select", i);
                end if;
              end if;
            end if;
            if s(i) = '1' and sp(i) = '0' and not dma and not dmap and mapchg = 0 then
              srise(std, i, pos) := srise(std, i, pos) + 1;
              slen(std, i, minimum(runlen(i), 40)) := slen(std, i, minimum(runlen(i), 40)) + 1;
            end if;
          end if;
          if s(i) = '0' and d(i) = '1' then runlen(i) := runlen(i) + 1; else runlen(i) := 0; seen(i) := '0'; end if;
          if dma then seen(i) := '0'; end if;
        end loop;
      end if;
      ring(wr mod 32) := doe & std_logic_vector(dd); wr := wr + 1;
      dotcp := dotc; dnp := dn; bap := cart_ba_i; rstp := rst_i; dmanp := cart_dma_i; gp := cart_game_i; ep := cart_exrom_i; qpp := qp;
      dmap := dma; sp := s; qp := q; dp := d; ap := a; rwp := rw; phip := phi; doep := doe; ddp := dd; hwp := hw; aqp := aq; rwqp := rwq;
    end loop;
    -- the tick table
    for t in 0 to 1 loop
      if phr(t, 17) + phr(t, 16) + phr(t, 18) > 0 then
        if t = 0 then report "SELTAB ===== PAL (tick = edge into the tick; counts in x) ====="; else report "SELTAB ===== NTSC ====="; end if;
        hist("PHI2 rises", t, phr); hist("PHI2 falls", t, phf);
        hist("address changes (FPGA drives, no /DMA)", t, ach); hist("R/W changes (FPGA drives, no /DMA)", t, rwch);
        hist("write data under a select: driven from", t, wds);
        hist("core CPU enable (data taken at the end of this tick)", t, ecpu); hist("core VIC enable", t, evic);
        for i in 0 to 3 loop
          write(l, string'("SELTAB ") & NAMES(i) & " falls:");
          for p in 0 to 31 loop if sfall(t, i, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(sfall(t, i, p))); end if; end loop;
          write(l, string'(" | rises:"));
          for p in 0 to 31 loop if srise(t, i, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(srise(t, i, p))); end if; end loop;
          write(l, string'(" | low for n ticks:"));
          for p in 0 to 40 loop if slen(t, i, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(slen(t, i, p))); end if; end loop;
          writeline(output, l);
        end loop;
      end if;
    end loop;
    for i in 0 to 3 loop
      write(l, string'("SEL S3 ") & NAMES(i) & ": address or R/W changes under a low select, no /DMA by tick:");
      for p in 0 to 31 loop if ev(i, 0, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(ev(i, 0, p))); end if; end loop;
      write(l, string'(" | /DMA low:"));
      for p in 0 to 31 loop if ev(i, 1, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(ev(i, 1, p))); end if; end loop;
      write(l, string'(" | falls while /DMA is low: ") & integer'image(dmafall(i)));
      write(l, string'(" | write data released at tick 0 under a low select for the next VIC fetch from the cartridge: ") & integer'image(wrel0(i)));
      write(l, string'(" | falls after a map change without an access change: ") & integer'image(nomap(i)));
      writeline(output, l);
    end loop;
    write(l, string'("SEL S1 failures by tick:"));
    for p in 0 to 31 loop if s1pos(0, p) > 0 then write(l, string'(" ") & integer'image(p) & "x" & integer'image(s1pos(0, p))); end if; end loop;
    writeline(output, l);
    report "SEL exception: /ROMH of a VIC fetch falling at the edge into tick 2 together with the stale-to-fetch address change: " & integer'image(s1stale);
    report "SEL falls at an address or R/W change within 64 ticks after the model cartridge switched the memory map (/GAME, /EXROM; not judged): " & integer'image(s1map);
    report "SEL one-tick pulses of the registered decode (never on a pin, S2): /ROML " & integer'image(pulses(0)) & ", /ROMH " & integer'image(pulses(1)) &
           ", /IO1 " & integer'image(pulses(2)) & ", /IO2 " & integer'image(pulses(3));
    for k in 0 to 2 loop
      if k = 0 then write(l, string'("SEL coincidences at the select falls of CPU accesses (")); elsif k = 1 then write(l, string'("SEL coincidences at the /ROMH falls of VIC fetches (")); else write(l, string'("SEL coincidences at select falls with /DMA low (")); end if;
      write(l, integer'image(nfall(k)) & string'(" falls), lines changing at the same edge:"));
      for j in 0 to 10 loop write(l, string'(" ") & LNAMES(j) & "=" & integer'image(coin(k, j))); end loop;
      writeline(output, l);
    end loop;
    report "SEL ticks checked " & integer'image(nticks) & ", failures " & integer'image(fails) & " (S1 " & integer'image(kfails(1)) &
           ", S2 " & integer'image(kfails(2)) & ", S3 " & integer'image(kfails(3)) & ", S4 " & integer'image(kfails(4)) & ")";
    if SEL_VERDICT then tb_sel_fails <= fails; end if;
    wait;
  end process;
'''

STIM = r'''  -- ===== stimulus =====
  stim : process
    type t_lens is array (natural range <>) of natural;
    constant LENS : t_lens := (1, 2, 3, 16, 31, 32, 33, 64, 100, 250);
    variable s1, s2 : positive;
    variable u : real;
    variable n, p, len : natural;
    procedure tick(k : natural := 1) is begin for i in 1 to k loop wait until rising_edge(clk_main_i); end loop; wait for 1 ns; end;
    procedure cyc(k : natural) is begin tick(32 * k); end;
    procedure wait_pos(q : natural) is
    begin
      loop wait until rising_edge(clk_main_i); wait for 1 ns; exit when tb_p_cycle = q; end loop;
    end;
    procedure src_on(s : natural) is
    begin
      tb_src <= s;
      if s = 0 then reset_soft_i <= '1'; elsif s = 1 then tb_cart_reset_n <= '0'; end if;
    end;
    procedure src_off(s : natural) is
    begin
      if s = 0 then reset_soft_i <= '0'; elsif s = 1 then tb_cart_reset_n <= '1'; end if;
    end;
    -- a reset of len ticks from source s, the source switched on in tick q (reset_core_n follows one tick later)
    procedure pulse(s, q, len : natural) is
    begin
      wait_pos(q); src_on(s); tick(len); src_off(s); tick(3); tb_src <= 3;
    end;
    procedure rnd(lo, hi : natural; variable r : out natural) is
    begin
      uniform(s1, s2, u); r := lo + natural(floor(u * real(hi - lo + 1)));
      if r > hi then r := hi; end if;
    end;
  begin
    s1 := SEED; s2 := 7919;
    -- start-up reset: the core starts in reset (sampled reset initial '1'), the Shell holds reset_soft_i
    tb_src <= 0; reset_soft_i <= '1'; tb_mode <= 3;
    if SCEN = "q5" then cyc(2000); else cyc(300); end if;
    reset_soft_i <= '0'; tick(3); tb_src <= 3;

    if SCEN = "q2" or SCEN = "q7" then
      cyc(150);
    end if;
    if SCEN = "q2" then
      -- every tick of the cycle, both sources, lengths from 1 tick to several cycles, all four memory maps
      for s in 0 to 1 loop
        for q in 0 to 31 loop
          for li in LENS'range loop
            tb_mode <= (q + li + s) mod 4;
            cyc(60 + ((q * 7 + li * 13 + s * 5) mod 100));     -- the CPU at varying places of the random part
            pulse(s, q, LENS(li));
          end loop;
        end loop;
      end loop;
      -- released and asserted again within one cycle
      for q in 0 to 31 loop
        tb_mode <= q mod 4;
        cyc(60 + (q * 11) mod 50);
        wait_pos(q); src_on(0); tick(1 + q mod 3); src_off(0); tick(1 + (q * 5) mod 20); src_on(0); tick(2 + (q * 3) mod 70); src_off(0); tick(3); tb_src <= 3;
      end loop;
    end if;
    if SCEN = "q2" or SCEN = "q7" then
      -- prevent_reset: no reset reaches the core
      cyc(100); prevent_reset <= '1'; pulse(0, 7, 200); pulse(1, 9, 200); tick(5); prevent_reset <= '0';
      -- /DMA corners: a reset asserted and released while /DMA is low ...
      for q in 0 to 31 loop
        tb_mode <= q mod 4;
        cyc(80);
        wait_pos(q); tb_dma_n <= '0'; tick(40 + q);
        pulse(q mod 2, (q * 3) mod 32, 64 + q * 7);
        tick(10 + q); tb_dma_n <= '1';
        cyc(60);
        -- ... and /DMA low and high again inside a reset
        wait_pos(q); src_on(0); tick(40);
        wait_pos((q * 5) mod 32); tb_dma_n <= '0'; tick(20 + q * 3); tb_dma_n <= '1';
        tick(50); src_off(0); tick(3); tb_src <= 3;
      end loop;
      -- /DMA pulses of 3 to 6 ticks while PHI2 is high inside a reset
      tb_mode <= 3; cyc(80);
      wait_pos(3); src_on(1); cyc(3);
      for q in 0 to 23 loop
        wait_pos(17 + (q * 3) mod 12); tb_dma_n <= '0'; tick(3 + q mod 4); tb_dma_n <= '1'; cyc(1 + q mod 3);
      end loop;
      src_off(1); tick(3); tb_src <= 3;
      -- the Expansion Port mode switched inside a reset: hardware slot -> "Simulate cartridge" -> hardware slot,
      -- a reset that begins in "Simulate cartridge" mode and ends in the hardware slot, and the reverse
      for q in 0 to 7 loop
        tb_mode <= q mod 4; cyc(80);
        wait_pos(q * 4); src_on(0); cyc(5);
        wait_pos((q * 7) mod 32); c64_exp_port_mode_i <= "0001"; cyc(6);
        wait_pos((q * 11) mod 32); c64_exp_port_mode_i <= "0000"; cyc(4);
        src_off(0); tick(3); tb_src <= 3;
        cyc(60);
        c64_exp_port_mode_i <= "0001"; cyc(40);
        wait_pos(q * 4 + 1); src_on(1); cyc(5);
        wait_pos((q * 5) mod 32); c64_exp_port_mode_i <= "0000"; cyc(5);
        src_off(1); tick(3); tb_src <= 3;
        cyc(60);
        wait_pos(q * 4 + 2); src_on(0); cyc(4);
        wait_pos((q * 13) mod 32); c64_exp_port_mode_i <= "0001"; cyc(4);
        src_off(0); tick(3); tb_src <= 3;
        cyc(40); c64_exp_port_mode_i <= "0000";
      end loop;
      -- prevent_reset toggling while a cartridge holds /RESET low: the core samples whatever reaches it
      tb_mode <= 3; cyc(80);
      wait_pos(9); src_on(1);
      for q in 0 to 39 loop
        prevent_reset <= '1'; tick(3 + (q * 17) mod 70);
        prevent_reset <= '0'; tick(2 + (q * 29) mod 90);
      end loop;
      src_off(1); tick(3); tb_src <= 3;
      cyc(100);
    end if;

    if SCEN = "q3" then
      -- random resets, random lengths, random memory maps, random /DMA (process dma_rnd)
      for ev in 1 to 1400 loop
        rnd(0, 9, n); if n < 3 then rnd(0, 3, n); tb_mode <= n; end if;
        rnd(0, 9, n); if n = 0 then cyc(800); else rnd(1, 250, n); cyc(n); end if;
        rnd(0, 31, p);
        rnd(0, 9, n);
        if n < 3 then rnd(1, 40, len); elsif n < 7 then rnd(32, 300, len); else rnd(300, 3000, len); end if;
        rnd(0, 1, n);
        pulse(n, p, len);
      end loop;
      cyc(100);

    elsif SCEN = "q4" then
      -- the Kung Fu Flash 2 holds /RESET from the start (process kff) in Ultimax mode
      for i in 1 to 4000 loop cyc(1); exit when tb_kff_fetch_ok; end loop;
      if tb_kff_fetch_ok then
        cyc(400);
        -- a soft reset whose last live cycle is a CPU read via /ROMH
        loop
          wait_pos(20);
          exit when c64_ram_addr_o(15 downto 13) = "111" and c64_ram_we = '0' and tb_p_cpuHasBus = '1';
        end loop;
        src_on(0); tick(100); src_off(0); tick(3); tb_src <= 3;
        cyc(300);
      end if;

    elsif SCEN = "q6" then
      -- report only: the C64 held in reset by a cartridge (R5/R6 sense), Ultimax, then /GAME and /EXROM high
      cyc(50);
      tb_src <= 1; tb_cart_reset_n <= '0'; tb_mode <= 3; cyc(400);
      tb_mode <= 0; cyc(400);
      tb_cart_reset_n <= '1'; tick(3); tb_src <= 3; cyc(50);

    elsif SCEN = "q5" then
      if is_r3r4 then cart_is_an_ef3 <= '1'; end if;          -- cartridge_heuristics has recognized an EF3
      cyc(300);
      pulse(0, 5, 64);                                         -- soft reset, 64 ticks
      cyc(200);
      pulse(1, 9, 64);                                         -- cartridge reset on R5/R6 (no effect on R3/R4)
      cyc(200);
      tb_src <= 2; c64_ntsc_i <= '1'; cyc(100); tb_src <= 3;  -- mode reset (1024 ticks), PAL -> NTSC
      cyc(300);
      tb_src <= 2; c64_ntsc_i <= '0'; cyc(100); tb_src <= 3;  -- and back
      cyc(300);
      wait_pos(11); tb_src <= 2; reset_hard_i <= '1'; tick(64); reset_hard_i <= '0'; tick(3); tb_src <= 3;
      cyc(3500);                                               -- hard_reset_n stays low for C_HARD_RST_DELAY
      prevent_reset <= '1'; pulse(0, 3, 200); pulse(1, 4, 200);
      tb_src <= 2; c64_ntsc_i <= '1'; cyc(50); prevent_reset <= '0'; cyc(100); tb_src <= 3;   -- a mode reset that waits for prevent_reset
      cyc(300);
      -- a mode reset aborted by prevent_reset after 300 ticks and re-armed: two windows
      tb_src <= 2; c64_ntsc_i <= '0'; tick(300); prevent_reset <= '1'; tick(2000); prevent_reset <= '0'; cyc(100); tb_src <= 3;
      cyc(300);
      if is_r3r4 then cyc(3000); end if;                       -- EF3 reset requests of the CPU program

    elsif SCEN = "q8" then
      -- live operation (issue #259, select rule): every memory map with badlines and sprite stalls, /DMA bursts
      -- of 1 to 40 cycles from every tick of a cycle, /DMA right after a CPU write to $DFxx (a REU command) from
      -- tick 31, 0, 1, 2 and 3, "Simulate cartridge" switched on and off outside a reset; first PAL, then NTSC
      for ph in 0 to 1 loop
        if ph = 1 then
          tb_src <= 2; c64_ntsc_i <= '1'; cyc(100); tb_src <= 3;   -- mode reset (1024 ticks), PAL -> NTSC
          cyc(20);
        end if;
        for m in 0 to 3 loop
          tb_mode <= (m + 3) mod 4; cyc(600);
          for q in 0 to 31 loop
            wait_pos(q); tb_dma_n <= '0'; tick(32 * (1 + (q * 7 + m * 3) mod 40) + (q mod 5)); tb_dma_n <= '1';
            cyc(3 + (q * 3) mod 11);
          end loop;
          for k in 0 to 4 loop
            loop
              wait_pos(20);
              exit when c64_ram_addr_o(15 downto 8) = x"DF" and c64_ram_we = '1' and tb_p_cpuHasBus = '1';
            end loop;
            wait_pos((31 + k) mod 32); tb_dma_n <= '0'; tick(32 * (2 + k * 9) + k); tb_dma_n <= '1';
            cyc(5 + k);
          end loop;
        end loop;
        tb_mode <= 3; cyc(100);
        wait_pos(7 + ph * 13); c64_exp_port_mode_i <= "0001"; cyc(200);
        wait_pos(23 - ph * 9); c64_exp_port_mode_i <= "0000"; cyc(300);
      end loop;
      tb_src <= 2; c64_ntsc_i <= '0'; cyc(100); tb_src <= 3; cyc(200);
    end if;
    tb_done <= true;
    wait;
  end process;

  -- random /DMA windows for q3
  dma_rnd : process
    variable s1, s2 : positive;
    variable u : real;
    variable n : natural;
  begin
    if SCEN /= "q3" then wait; end if;
    s1 := SEED + 17; s2 := 104729;
    loop
      uniform(s1, s2, u); n := 30 + natural(floor(u * 600.0));
      for i in 1 to 32 * n loop wait until rising_edge(clk_main_i); exit when tb_done; end loop;
      exit when tb_done;
      wait for 1 ns;
      tb_dma_rnd_n <= '0';
      uniform(s1, s2, u); n := 1 + natural(floor(u * 400.0));
      for i in 1 to n loop wait until rising_edge(clk_main_i); exit when tb_done; end loop;
      wait for 1 ns;
      tb_dma_rnd_n <= '1';
      exit when tb_done;
    end loop;
    wait;
  end process;
'''


# DUMP=1: a trace of the port for a comparison between two trees (for example the merged main.vhd on its core
# against another main.vhd on another core, CORE_RTL of run.sh): every tick in which a port output, the C64
# RAM interface or the core's reset changes, one line with the tick number, into dump_<SCEN>_<G_BOARD>.txt
DUMPPROC = r'''  -- ===== [DUMP=1] trace of the port (gen_tb.py) =====
  tb_dump : process
    file f : text open write_mode is "dump_" & SCEN & "_" & G_BOARD & ".txt";
    variable l : line;
    variable cur, prev : line;
    variable n : natural := 0;
    function sl(x : std_logic) return string is begin return std_logic'image(x)(2 to 2); end;
  begin
    write(prev, string'("-"));
    loop
      wait until falling_edge(clk_main_i);
      exit when tb_done;
      n := n + 1;
      cur := null;
      write(cur, " p" & integer'image(tb_p_cycle) & " A" & to_hstring(cart_a_o) & sl(cart_addr_oe_o) &
                 " D" & to_hstring(cart_d_o) & sl(cart_data_oe_o) & " c" & sl(cart_ctrl_oe_o) &
                 " rw" & sl(cart_rw_o) & " L" & sl(cart_roml_o) & sl(cart_roml_oe_o) & " H" & sl(cart_romh_o) & sl(cart_romh_oe_o) &
                 " 1" & sl(cart_io1_o) & " 2" & sl(cart_io2_o) & " ba" & sl(cart_ba_o) & " ph" & sl(cart_phi2_o) &
                 " dc" & sl(cart_dotclock_o) & " rs" & sl(cart_reset_o) & sl(cart_reset_oe_o) &
                 " g" & sl(cart_game_oe_o) & sl(cart_exrom_oe_o) & sl(cart_nmi_oe_o) & sl(cart_irq_oe_o) &
                 " M" & to_hstring(c64_ram_addr_o) & to_hstring(c64_ram_data_o) & sl(c64_ram_we_o) & " I" & to_hstring(c64_ram_data) &
                 " r" & sl(reset_core_n) & sl(tb_p_reset));
      if cur.all /= prev.all then
        l := null; write(l, integer'image(n)); write(l, cur.all); writeline(f, l);
        deallocate(prev); prev := cur;
      else
        deallocate(cur);
      end if;
    end loop;
    wait;
  end process;
''' if os.environ.get("DUMP", "0") == "1" else ""

TB = TB.replace("@DECLS@", udecls).replace("@BDECLS@", b_decls).replace("@SPLICED@", uspliced).replace("@REFMAP@", ref_map) \
       .replace("@CHECKER@", CHECKER).replace("@DUMPPROC@", DUMPPROC).replace("@KFF@", KFF + "\n" + EDGES + "\n" + SELCHK).replace("@STIM@", STIM) \
       .replace("@DIFFMODE@", "true" if DIFF else "false").replace("@SELACHG@", "true" if os.environ.get("SEL_ACHG", "0") == "1" else "false") \
       .replace("@SELVERDICT@", "true" if SELF else "false").replace("@RELW@", "'0'" if REF_QUIET else "tb_rst_d")
open(os.path.join(out, "tb_cartquiet.vhd"), "w").write(TB)

print(f"gen_tb.py: fpga64_sid_iec: cpu/sid/cia1/cia2 and the RGB LUT replaced by stubs, power-up '0' for {len(inits)} registers")
print(f"gen_tb.py: under test: {len(upieces)} pieces spliced ({', '.join(n for n, _ in upieces)}), {len(lines)} declarations, {len(ties)} inputs tied off")
print("gen_tb.py: tied off (read, not driven by spliced code): " + ", ".join(ties))
print(f"gen_tb.py: reference: {len(rpieces)} pieces spliced, {len(rin)} inputs, {len(outs)} outputs compared ({len(WIN)} of them outside the quiet window only)")
