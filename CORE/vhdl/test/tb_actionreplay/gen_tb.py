#!/usr/bin/env python3
"""Generate the Action Replay bench (issue #69) from the real RTL text.

usage: gen_tb.py <main.vhd> <cartridge.vhd> <fpga64_sid_iec.vhd> <crt file> <avm_arbit.vhd> <outdir>

The bench runs the Action Replay V6.0 (.crt type 1) on the real C64 core: the real CPU (T65 in
cpu_6510), PLA and ROMs (fpga64_buslogic), VIC-II, the read multiplexer, the reset logic and the
cartridge logic of main.vhd, the real cartridge.vhd and the real sw_cartridge_wrapper.vhd (parser,
bank cacher, bank cache RAMs, cartridge RAM, IO RAMs). Models only around it: the CIAs (VHDL
translation of mos6526.v, tb_ar_models.vhd), a SID stub, the keyboard matrix, the C64 RAM, the
HyperRAM, the QNICE bus that loads the .crt.

What is generated (into <outdir>):

  fpga64_sid_iec_tb.vhd  The WHOLE fpga64_sid_iec.vhd. The CIA and SID instances stay as they are:
                         they bind to the VHDL entities mos6526 and sid_top of tb_ar_models.vhd.
                         Changes: power-up '0' for registers without initial value (FPGA power-up
                         state; without it rfsh_cycle stays 'U' and the cycle state machine never
                         starts), the two GHDL workarounds of tb_ef3reset (full case coverage of the
                         turbo_speed case, bound check of preCycle'succ), read-only probes at the end
                         of the architecture.
  video_vicII_656x_tb.vhd  The VIC-II, unchanged except power-up '0' (as tb_ef3reset).
  cpu_6510_tb.vhd        cpu_6510.vhd with two read-only probes on unused outputs of T65 (sync, regs).
  tb_ar_pkg.vhd          The probe signals.
  tb_actionreplay.vhd    Top bench (tb_actionreplay.vhd.in). Spliced verbatim from main.vhd:
                           - hard_reset_proc .. c64_ram_we_o (hard_reset_proc, mode_change_reset_proc,
                             combined_reset_proc, handle_cold_start_proc, cpu_data_in_proc, ...)
                           - the statement "cart_soft_reset <= ..."
                           - the fpga64_sid_iec_inst instance
                           - everything from the end of that instance to the end of
                             handle_cores_expansion_port_signals_proc (the Expansion Port logic, whose
                             SIMCRT branch feeds GAME, EXROM, the DMA hold, io_rom and the NMI)
                           - the whole section between the banners "Simulated Cartridge" and "Generate
                             video output for the M2M framework": crt_is_freezer, cartridge_inst and
                             every statement after it (today crt_addr_9exx, crt_addr_9fxx and the
                             three write enables crt_ioe_we_o, crt_iof_we_o, crt_we_o)
                         with the declarations they need, taken from main.vhd itself by following the
                         identifiers (so a new signal that a fix declares in main.vhd comes along).
  avm_arbit_tb.vhd       M2M/vhdl/memory/avm_arbit.vhd (the HyperRAM arbiter inside sw_cartridge_wrapper) with
                         its statistics counters widened from "range 0 to G_FREQ_HZ - 1" to natural: they are
                         read by nobody, and a counter that counts a grant held for a whole second leaves its
                         range after 2 s of simulated time (a simulation error; the hardware wraps around).
  crt.hex                The .crt file as 16 bit little-endian words, one per line (HyperRAM image).
  crt_len.txt            Its length in bytes.

If an anchor disappears from the RTL, this script fails loudly."""
import re, sys, os

main_p, cart_p, sid_p, crt_p, arbit_p, out = sys.argv[1:7]
main = open(main_p).read()
cart = open(cart_p).read()
sid = open(sid_p).read()
TAG = "[tb_actionreplay]"


def die(msg):
    sys.exit("gen_tb.py: " + msg)


def strip_comments(s):
    return re.sub(r'--[^\n]*', '', s)


def find(src, a, who, start=0):
    i = src.find(a, start)
    if i < 0:
        die(f"anchor not found in {who}: {a[:70]!r}")
    if src.find(a, i + 1) >= 0 and len(a) > 20:
        die(f"anchor found more than once in {who}: {a[:70]!r}")
    return i


def between(src, a, b, who):
    i = find(src, a, who)
    j = src.find(b, i)
    if j < 0:
        die(f"anchor not found in {who}: {b[:70]!r}")
    return src[i:j + len(b)]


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


def power_up(src, region_start, region_end_pat, who, must=()):
    """power-up '0' for std_logic/unsigned/std_logic_vector signals without initial value"""
    names = []

    def add_init(m):
        ind, name, sp, typ = m.group(1), m.group(2), m.group(3), m.group(4)
        names.append(name)
        val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
        return f"{ind}signal {name}{sp}: {typ} := {val}; -- {TAG} power-up value"

    a = find(src, region_start, who)
    b = src.index(region_end_pat, a)
    region = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\s*\([^)]*\)|std_logic_vector\s*\([^)]*\))\s*;',
                    add_init, src[a:b], flags=re.M | re.I)
    for n in must:
        if n not in names:
            die(f"{n} of {who} did not get a power-up value")
    return src[:a] + region + src[b:], names


# ------------------------------------------------------------------------------------------------
# 1. fpga64_sid_iec.vhd: the whole file, GHDL workarounds, power-up values, probes
# ------------------------------------------------------------------------------------------------
W = "fpga64_sid_iec.vhd"
red = sid
for lab in (r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526', r'^sid\s*:\s*sid_top', r'^cpu\s*:\s*entity\s+work\.cpu_6510',
            r'^buslogic\s*:\s*entity\s+work\.fpga64_buslogic', r'^vic\s*:\s*entity\s+work\.video_vicii_656x'):
    if not re.search(lab, red, re.M):
        die(f"instance {lab} not found in {W}")
# fpga64_rgbcolor (the color lookup of the video output) does not analyze in GHDL (case without
# "others" on std_logic); the bench does not need colors: removed, r, g, b tied to 0 (as tb_ef3reset)
m = re.search(r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor', red, re.M)
if not m:
    die("instance 'c64colors: entity work.fpga64_rgbcolor' not found in fpga64_sid_iec.vhd")
pm = red.index("port map", m.start())
red = red[:m.start()] + f"-- {TAG} instance c64colors (fpga64_rgbcolor) removed, r, g, b tied to 0 at the end\n" + \
      red[red.index(';', paren_end(red, pm)) + 1:]
old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) != 1:
    die("turbo_speed case not found exactly once")
red = red.replace(old_case, old_case + f"\t\t\t\t\twhen others => null; -- {TAG} GHDL: full case coverage\n")
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("'preCycle <= sysCycleDef'succ(preCycle);' not found exactly once")
red = red.replace(old_succ, f"\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- {TAG} GHDL bound check\n")
red, sid_inits = power_up(red, "architecture rtl of fpga64_sid_iec is", "\nbegin\n", W, must=("rfsh_cycle",))
arch_i = find(red, "architecture rtl of fpga64_sid_iec is", W)
red = red[:arch_i] + "library work;\nuse work.tb_ar_pkg.all;\n\n" + red[arch_i:]

PROBES = f'''
-- =====================================================================================
-- {TAG} read-only probes
-- =====================================================================================
r <= x"00"; g <= x"00"; b <= x"00";
tb_p_reset     <= reset;
tb_p_cycle     <= sysCycleDef'pos(sysCycle);
tb_p_cpu_addr  <= cpuAddr;
tb_p_cpu_di    <= cpuDi;
tb_p_cpu_do    <= cpuDo;
tb_p_cpu_we    <= cpuWe;
tb_p_cpu_en    <= enableCpu and not dma_active;
tb_p_dma       <= dma_active;
tb_p_irq_cia1  <= irq_cia1;
tb_p_irq_vic   <= irq_vic;
tb_p_nmi_n     <= irq_cia2 and nmi_n;
tb_p_cpu_io    <= cpuIO;
tb_p_cs_vic    <= cs_vic;
tb_p_cia2_pao  <= cia2_pao;
tb_p_game      <= game;
tb_p_exrom     <= exrom;
'''
for sig in ("reset", "sysCycle", "cpuAddr", "cpuDi", "cpuDo", "cpuWe", "enableCpu", "dma_active", "irq_cia1", "irq_vic",
            "irq_cia2", "cpuIO", "cs_vic", "cia2_pao"):
    if not re.search(r'^signal\s+' + sig + r'\b', red, re.M | re.I):
        die(f"signal {sig} of {W} not found (probe)")
k = red.rindex("end architecture;")
red = red[:k] + PROBES + "\n" + red[k:]
open(os.path.join(out, "fpga64_sid_iec_tb.vhd"), "w").write(red)

# the VIC-II: power-up '0' (as tb_ef3reset), else the refresh counter is 'U'
vic_p = os.path.join(os.path.dirname(sid_p), "video_vicII_656x.vhd")
vic = open(vic_p).read()
vic_inits = []


def vic_init(m):
    ind, name, sp, typ = m.group(1), m.group(2), m.group(3), m.group(4)
    vic_inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"{ind}signal {name}{sp}: {typ} := {val}; -- {TAG} power-up value"


vic = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\s*\([^)]*\)|std_logic_vector\s*\([^)]*\))\s*;',
             vic_init, vic, flags=re.M | re.I)
if 'refreshCounter' not in vic_inits:
    die("refreshCounter of the VIC-II did not get a power-up value")
open(os.path.join(out, "video_vicII_656x_tb.vhd"), "w").write(vic)

# cpu_6510: probes on T65's unused outputs sync (opcode fetch) and regs (PC, S, P, Y, X, A)
cpu_p = os.path.join(os.path.dirname(sid_p), "cpu_6510.vhd")
cpu = open(cpu_p).read()
anchor = "\t\tNMI_ack => nmi_ack\n"
if cpu.count(anchor) != 1:
    die("'NMI_ack => nmi_ack' not found exactly once in cpu_6510.vhd")
cpu = cpu.replace(anchor, f"\t\tNMI_ack => nmi_ack,\n\t\tSync    => tb_p_sync, -- {TAG} probe\n\t\tRegs    => tb_p_regs  -- {TAG} probe\n")
ai = find(cpu, "architecture rtl of cpu_6510 is", "cpu_6510.vhd")
cpu = cpu[:ai] + "library work;\nuse work.tb_ar_pkg.all;\n\n" + cpu[ai:]
open(os.path.join(out, "cpu_6510_tb.vhd"), "w").write(cpu)

# cartridge.vhd: power-up '0' for signals without initial value (FPGA power-up state) and read-only
# probes of allow_freeze and nmi_o (only those that exist in the cartridge.vhd under test)
W = "cartridge.vhd"
cart_tb, cart_inits = power_up(cart, "architecture synthesis of cartridge is", "\nbegin\n", W)
cprobes = []
if re.search(r'^\s*signal\s+allow_freeze\b', cart_tb, re.M):
    cprobes.append("  tb_c_allow_freeze <= allow_freeze;")
if re.search(r'^\s*nmi_o\s*:\s*out\b', cart_tb, re.M):
    cprobes.append("  tb_c_nmi <= nmi_o;")
k = find(cart_tb, "end architecture synthesis;", W)
cart_tb = cart_tb[:k] + f"  -- {TAG} read-only probes\n" + "\n".join(cprobes) + "\n\n" + cart_tb[k:]
ai = find(cart_tb, "architecture synthesis of cartridge is", W)
cart_tb = cart_tb[:ai] + "library work;\nuse work.tb_ar_pkg.all;\n\n" + cart_tb[ai:]
open(os.path.join(out, "cartridge_tb.vhd"), "w").write(cart_tb)

# the KERNAL's keyboard decode table ($EB81) from the standard KERNAL of the core
rom = [int(x, 16) for x in open(os.path.join(os.path.dirname(sid_p), "roms", "std_C64.mif.hex")).read().split()]
keytab = rom[0x2000 + 0xEB81 - 0xE000:0x2000 + 0xEB81 - 0xE000 + 64]
if keytab[1] != 0x0D or keytab[3] != 0x88 or keytab[15] != 0x01:
    die("the keyboard table of the KERNAL is not at $EB81")

# ------------------------------------------------------------------------------------------------
# 2. main.vhd: splice, extract declarations
# ------------------------------------------------------------------------------------------------
W = "main.vhd"
reset_region = main[find(main, "  hard_reset_proc : process (clk_main_i)", W):]
reset_region = reset_region[:reset_region.index(";", find(reset_region, "  c64_ram_we_o <= ", W)) + 1]
for must in ("combined_reset_proc : process", "handle_cold_start_proc : process", "cpu_data_in_proc : process",
             "end process hard_reset_proc;", "end process cpu_data_in_proc;"):
    if must not in reset_region:
        die(f"'{must}' is not between hard_reset_proc and c64_ram_we_o any more")
if re.search(r'^\s*\w+\s*:\s*entity\b', strip_comments(reset_region), re.M):
    die("the region hard_reset_proc .. c64_ram_we_o contains an entity instance: the bench does not know it")
softrst = statement(main, "  cart_soft_reset   <= ", W)
sid_inst = between(main, "  fpga64_sid_iec_inst : entity work.fpga64_sid_iec", "); -- fpga64_sid_iec_inst", W)
p0 = find(main, "); -- fpga64_sid_iec_inst", W) + len("); -- fpga64_sid_iec_inst")
p1 = find(main, "  end process handle_cores_expansion_port_signals_proc;", W) + len("  end process handle_cores_expansion_port_signals_proc;")
port_region = main[p0:p1]
for must in ("handle_hardware_expansion_proc : process (all)", "handle_cores_expansion_port_signals_proc : process (all)",
             "cart_output_pipeline_proc : process"):
    if must not in port_region:
        die(f"'{must}' is not in the port region of main.vhd")
if re.search(r'^\s*\w+\s*:\s*entity\b', strip_comments(port_region), re.M):
    die("the port region of main.vhd contains an entity instance: the bench does not know it")
# the simulated cartridge section: from its banner to the next banner
c0 = find(main, "\n  -- Simulated Cartridge\n", W)
c0 = main.index("\n", c0 + 1) + 1                     # the line after the title
c0 = main.index("\n", c0) + 1                         # the line after the closing dashes
c1 = find(main, "\n  -- Generate video output for the M2M framework\n", W)
c1 = main.rindex("\n", 0, c1)                         # before the opening dashes of that banner
crt_region = main[c0:c1 + 1]
for must in ("cartridge_inst : entity work.cartridge", "crt_is_freezer <=", "crt_ioe_we_o", "crt_iof_we_o", "crt_we_o"):
    if must not in crt_region:
        die(f"'{must}' is not in the section 'Simulated Cartridge' of main.vhd")
insts = re.findall(r'^\s*(\w+)\s*:\s*entity\s+work\.(\w+)', strip_comments(crt_region), re.M)
if [i[0].lower() for i in insts] != ['cartridge_inst']:
    die(f"the section 'Simulated Cartridge' of main.vhd contains instances {insts}: the bench knows cartridge_inst only")

pieces = [("hard_reset_proc .. c64_ram_we_o", reset_region), ("cart_soft_reset", softrst),
          ("fpga64_sid_iec_inst", sid_inst),
          ("end of fpga64_sid_iec_inst .. end of handle_cores_expansion_port_signals_proc", port_region),
          ("section 'Simulated Cartridge'", crt_region)]
spliced = "\n\n".join(f"  -- ===== spliced from main.vhd: {n} =====\n{t}" for n, t in pieces)

m_arch = find(main, "architecture synthesis of main is", W)
m_beg = main.index("\nbegin\n", m_arch)
mdecl = parse_decls(main[m_arch + len("architecture synthesis of main is"):m_beg])
mports = parse_ports(between(main, "entity main is", "end entity main;", W))
mgen = {"g_vdnum": "constant G_VDNUM : natural := 2;", "g_board": "constant G_BOARD : string := \"MEGA65_R6\";"}
fports = parse_ports(between(sid, "entity fpga64_sid_iec is", "end fpga64_sid_iec;", "fpga64_sid_iec.vhd"))
cports = parse_ports(between(cart, "entity cartridge is", "end entity cartridge;", "cartridge.vhd"))

# signals driven by the spliced code
drv = set(m.group(1).lower() for m in re.finditer(r'^\s*(\w+)\s*(?:\([^\n;]*?\))?\s*<=', strip_comments(spliced), re.M))
for inst_text, ports, who in ((sid_inst, fports, "fpga64_sid_iec_inst"),
                              (between(crt_region, "cartridge_inst : entity work.cartridge", "; -- cartridge_inst", W), cports, "cartridge_inst")):
    t = strip_comments(inst_text)
    pm = t[t.index("port map"):]
    for m in re.finditer(r'(\w+)\s*=>\s*([^,\n]+)', pm):
        formal = m.group(1).lower()
        if formal not in ports:
            die(f"formal {formal} of {who} is not a port of the entity")
        if ports[formal][1] in ('out', 'inout', 'buffer'):
            a = re.match(r'\s*(\w+)', m.group(2)).group(1).lower()
            if a != 'open':
                drv.add(a)
drv.discard('variable')

# driven by the bench (the template): clock, resets, C64 RAM, keyboard, freeze and Restore keys, the
# outputs of sw_cartridge_wrapper; no initial value unless given
BENCH = {'clk_main_i': "'0'", 'reset_soft_i': "'1'", 'reset_hard_i': "'1'", 'cart_soft_reset_i': "'0'",
         'c64_ram_data_i': None, 'cia1_pa_in': None, 'cia1_pb_in': None,
         'restore_key_n': "'1'", 'freeze_key_n': "'1'",
         'cartridge_loading_i': None, 'cartridge_id_i': None, 'cartridge_exrom_i': None, 'cartridge_game_i': None,
         'cartridge_size_i': None, 'crt_bank_wait_i': None, 'crt_lo_ram_data_i': None, 'crt_hi_ram_data_i': None,
         'crt_ioe_ram_data_i': None, 'crt_iof_ram_data_i': None, 'crt_ram_data_i': None}
# read by the template: must exist and be driven by the splice
FROM_SPLICE = ['c64_ram_addr_o', 'c64_ram_data_o', 'c64_ram_we_o', 'cia1_pa_out', 'cia1_pb_out',
               'crt_addr_bus_o', 'crt_ioe_we_o', 'crt_iof_we_o', 'crt_bank_lo_o', 'crt_bank_hi_o', 'crt_we_o',
               'reset_core_n', 'hard_reset_n', 'core_ioe', 'core_iof', 'core_roml', 'c64_ram_we', 'cart_soft_reset']
for bn in BENCH:
    if bn in drv:
        die(f"{bn} is driven by spliced code and by the bench")
    if bn not in mdecl and bn not in mports:
        die(f"{bn} (driven by the bench) is neither a signal nor a port of main any more")
for n in FROM_SPLICE:
    if n not in drv:
        die(f"{n} (read by the bench) is not driven by the spliced code any more")

# every crt_* port of main must be known to the bench (it connects them to sw_cartridge_wrapper)
KNOWN_CRT_PORTS = {'crt_bank_wait_i', 'crt_lo_ram_data_i', 'crt_hi_ram_data_i', 'crt_ioe_ram_data_i',
                   'crt_iof_ram_data_i', 'crt_addr_bus_o', 'crt_ioe_we_o', 'crt_iof_we_o', 'crt_bank_lo_o',
                   'crt_bank_hi_o', 'crt_we_o', 'crt_ram_data_i'}
for p in mports:
    if (p.startswith('crt_') or p.startswith('cartridge_')) and p not in KNOWN_CRT_PORTS and \
            p not in ('cartridge_loading_i', 'cartridge_id_i', 'cartridge_exrom_i', 'cartridge_game_i', 'cartridge_size_i',
                      'cartridge_bank_laddr_i', 'cartridge_bank_size_i', 'cartridge_bank_num_i', 'cartridge_bank_raddr_i',
                      'cartridge_bank_wr_i'):
        die(f"main has a port {p} that the bench does not connect to sw_cartridge_wrapper: extend tb_actionreplay.vhd.in")

# tie-offs for what is read but driven by non-spliced code of main.vhd: no virtual drive writes back
# (prevent_reset = 0), PAL, standard KERNAL, "Simulate cartridge" without REU and RR-Net, no turbo,
# no IEC device, no cartridge-triggered reset
TIE = {'pause_i': "'0'", 'c64_ntsc_i': "'0'", 'clk_main_speed_i': "31527778", 'c64_rom_i': '"01"',
       'c64_exp_port_mode_i': '"0001"', 'prevent_reset': "'0'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'",
       'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'", 'cart_reset_counter': "0"}

FORCE = set(BENCH) | set(FROM_SPLICE)
need, stack = set(), list(idents(spliced)) + list(FORCE)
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
for n in sorted((x for x in need if x in mgen and mgen[x])):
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
# a signal of the cartridge logic or the reset logic that the splice does not drive would be tied
# silently: refuse that
for t in ties:
    nm = t.split()[0].lower()
    if re.match(r'(crt_|cartridge_|reset_|hard_|cold_|core_)', nm) and nm not in (
            'core_dma_grace', 'core_io_data', 'core_turbo_mode', 'core_irq_ext_n', 'cartridge_bank_laddr_i',
            'cartridge_bank_size_i', 'cartridge_bank_num_i', 'cartridge_bank_raddr_i', 'cartridge_bank_wr_i'):
        die(f"the spliced logic reads {nm}, which is driven elsewhere in main.vhd: add it to the splice or to TIE")

# evidence logger (root cause of issue #69): the values of the cartridge signals that exist in this
# main.vhd, written at every CPU access of a watched address
EV_SIGS = ['crt_roml_we', 'crt_iof_wr_ena', 'crt_ioe_wr_ena', 'crt_io_rom', 'core_roml', 'core_iof', 'c64_ram_we',
           'crt_iof_we_o', 'crt_we_o', 'crt_ar_ram', 'crt_addr_roml', 'crt_addr_9fxx', 'crt_ram_data_i',
           'crt_iof_ram_data_i', 'crt_lo_ram_data_i', 'crt_bank_lo_o', 'crt_addr_bus_o', 'c64_ram_data']
ev = []
for s in EV_SIGS:
    if s in need:
        typ = (mdecl.get(s) or mports.get(s))[3].partition(':=')[0].strip().lower()
        if typ == 'std_logic':
            ev.append(f'" {s}=" & std_logic\'image({s})(2)')
        else:
            ev.append(f'" {s}=" & to_hstring({s})')
evidence = " &\n                 ".join(ev) if ev else '""'

# avm_arbit.vhd: the statistics counters as natural (see the header)
arb = open(arbit_p).read()
arb, n_arb = re.subn(r'^(\s*signal\s+cnt_s[01]_\w+\s*:\s*)integer range 0 to G_FREQ_HZ - 1;',
                     r'\1natural; -- ' + TAG + ' was: integer range 0 to G_FREQ_HZ - 1', arb, flags=re.M)
if n_arb == 0:
    die("the statistics counters cnt_s0_*/cnt_s1_* of avm_arbit.vhd were not found")
open(os.path.join(out, "avm_arbit_tb.vhd"), "w").write(arb)

# ------------------------------------------------------------------------------------------------
# 3. the .crt as a HyperRAM image (16 bit little-endian words)
# ------------------------------------------------------------------------------------------------
crt = open(crt_p, "rb").read()
if crt[:16] != b"C64 CARTRIDGE   ":
    die(f"{crt_p} is not a .crt file")
if len(crt) % 2:
    crt += b"\x00"
with open(os.path.join(out, "crt.hex"), "w") as f:
    for i in range(0, len(crt), 2):
        f.write(f"{crt[i + 1]:02X}{crt[i]:02X}\n")
open(os.path.join(out, "crt_len.txt"), "w").write(str(len(open(crt_p, "rb").read())))

# ------------------------------------------------------------------------------------------------
# 4. package and top bench
# ------------------------------------------------------------------------------------------------
PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by CORE/vhdl/test/tb_actionreplay/gen_tb.py: read-only probes
package tb_ar_pkg is
  -- assigned inside fpga64_sid_iec_tb.vhd
  signal tb_p_reset, tb_p_cpu_we, tb_p_cpu_en, tb_p_dma, tb_p_irq_cia1, tb_p_irq_vic, tb_p_nmi_n : std_logic;
  signal tb_p_cs_vic, tb_p_game, tb_p_exrom : std_logic;
  signal tb_p_cycle      : natural;              -- sysCycle'pos: 0 = CYCLE_EXT0 .. 31 = CYCLE_CPUF
  signal tb_p_cpu_addr   : unsigned(15 downto 0);
  signal tb_p_cpu_di     : unsigned(7 downto 0);
  signal tb_p_cpu_do     : unsigned(7 downto 0);
  signal tb_p_cpu_io     : unsigned(7 downto 0);  -- the 6510 port ($01)
  signal tb_p_cia2_pao   : unsigned(7 downto 0);
  -- assigned inside cpu_6510_tb.vhd (outputs of T65)
  signal tb_p_sync       : std_logic;            -- '1' in the opcode fetch cycle
  signal tb_p_regs       : std_logic_vector(63 downto 0);
  -- assigned inside cartridge_tb.vhd (if the signal exists there)
  signal tb_c_allow_freeze : std_logic := 'U';
  signal tb_c_nmi          : std_logic := 'U';
end package;
'''
open(os.path.join(out, "tb_ar_pkg.vhd"), "w").write(PKG)

here = os.path.dirname(os.path.abspath(__file__))
TB = open(os.path.join(here, "tb_actionreplay.vhd.in")).read()
for tag in ("@DECLS@", "@SPLICED@", "@EVIDENCE@", "@KEYTABLE@"):
    if TB.count(tag) != 1:
        die(f"{tag} not found exactly once in tb_actionreplay.vhd.in")
open(os.path.join(out, "tb_actionreplay.vhd"), "w").write(
    TB.replace("@DECLS@", decls).replace("@SPLICED@", spliced).replace("@EVIDENCE@", evidence)
      .replace("@KEYTABLE@", ", ".join(f"16#{v:02X}#" for v in keytab)))

print(f"gen_tb.py: fpga64_sid_iec: real CPU/VIC-II/bus logic, CIAs and SID bound to tb_ar_models.vhd, "
      f"power-up '0' for {len(sid_inits)} registers, VIC-II: {len(vic_inits)}")
print(f"gen_tb.py: main.vhd: {len(pieces)} pieces spliced ({sum(t.count(chr(10)) for _, t in pieces)} lines), "
      f"{len(lines)} declarations, {len(ties)} inputs tied off:")
print("    " + ", ".join(ties))
print(f"gen_tb.py: evidence signals: {', '.join(s for s in EV_SIGS if s in need)}")
print(f"gen_tb.py: .crt: {len(crt)} bytes")
