#!/usr/bin/env python3
"""Generate the tb_ef3reset bench (issue #233) from the real RTL text and the real EasyFlash 3 core.

usage: gen_tb.py <main.vhd> <fpga64_sid_iec.vhd> <EF3 core src dir> <outdir>

The bench lets the EasyFlash 3 (EF3) start its cartridge modes on the real C64 core: real CPU, real
VIC-II, real bus logic, the reset and Expansion Port processes of main.vhd, and the real VHDL of the
EF3's CPLD at the port pins. The question it answers: after a reset that the EF3 starts itself (a
write to $DE0F), does the EF3 release /GAME (which it holds low during its own reset, "go to C64 mode"
on a C128) before the CPU fetches the reset vector, so that the CPU reads the right vector?

What is generated (into <outdir>):

  fpga64_sid_iec_tb.vhd  The WHOLE fpga64_sid_iec.vhd, with the sid, cia1, cia2 and fpga64_rgbcolor
                         instances replaced by stubs (as tb_recirq does: CIA2 port A = $97, VIC bank 0,
                         no interrupts), power-up '0' for registers without initial value, the two
                         GHDL-only workarounds of tb_vicdma, and read-only probes (the core's sampled
                         reset, the CPU's pins, the cycle). The CPU, the cycle generator, PHI2, the reset
                         sampling, the VIC-II and the PLA/bus logic are the real code.
  tb_ef3reset_pkg.vhd    Probe signals.
  ef3/*.vhdl             The EF3 core (all ten source files of the CPLD design), unchanged except:
                         power-up '0' for every signal declared without initial value (the XC9500XL's
                         registers power up as 0 unless an INIT says otherwise, and the design has none),
                         and in ef3.vhdl read-only probe assignments to package signals.
  tb_ef3reset.vhd        Top bench. Spliced verbatim from main.vhd: hard_reset_proc .. c64_ram_we_o
                         (hard_reset_proc, mode_change_reset_proc, mode_reset, combined_reset_proc,
                         handle_cold_start_proc, cpu_data_in_proc, c64_ram_we_o), the
                         fpga64_sid_iec_inst instance, everything from the end of that instance to the end
                         of handle_cores_expansion_port_signals_proc (the pin-facing registers, any process
                         that sits between them, the input registers, the dot clock, cart_dma_ba_proc,
                         handle_hardware_expansion_proc, handle_cores_expansion_port_signals_proc), the
                         cartridge_heuristics_inst instance and handle_cartridge_triggered_resets_proc,
                         [turbo work, issue #87: core_turbo_mode and turbo_ef3_pause are spliced, the
                         turbo is tied off, and a monitor requires core_cpu_deferred = '0' in every tick
                         after the power-up cycle]
                         with the declarations they need extracted from main.vhd itself. Around them: the
                         C64 RAM, the Expansion Port nets with the board's /RESET topology, the EF3, its
                         flash, and the controller and checker of the bench.
  ram_mXX.hex            C64 RAM images (driver at $0800, the EF3 menu's start stub at $0100) per mode.
  roms/*.hex             dprom contents for fpga64_buslogic: a synthetic KERNAL (only the vectors and a
                         reset routine that marks its start), filler for the other ROMs.

If an anchor disappears from the RTL, this script fails loudly."""
import re, sys, os

main_p, sid_p, ef3_dir, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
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
    return src[:m.start()] + f"-- [tb_ef3reset] instance '{m.group(0).strip()}' removed, stub at the end of the architecture\n" + src[end:]


for lab in (r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")
if not re.search(r'^cpu\s*:\s*entity\s+work\.cpu_6510', red, re.M):
    die("instance 'cpu: entity work.cpu_6510' not found in fpga64_sid_iec.vhd")
if red.count("\t\tif preCycle = sysCycleDef'high then\n\t\t\treset <= not reset_n;") != 1:
    die("the reset sampling ('if preCycle = sysCycleDef'high then reset <= not reset_n;') not found exactly once")

old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) != 1:
    die("turbo_speed case not found exactly once")
red = red.replace(old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_ef3reset] GHDL: full case coverage\n")
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("'preCycle <= sysCycleDef'succ(preCycle);' not found exactly once")
red = red.replace(old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_ef3reset] GHDL bound check\n")

arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]
inits = []


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_ef3reset] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
red = red[:arch_i] + "library work;\nuse work.tb_ef3reset_pkg.all;\n\n" + region + red[beg_i:]

old = "\tirq_n => irq_vic\n);"
if red.count(old) != 1:
    die("VIC port map end ('irq_n => irq_vic') not found exactly once in fpga64_sid_iec.vhd")
red = red.replace(old, "\tirq_n => irq_vic,\n\t-- [tb_ef3reset] unconnected debug outputs wired to probes\n\tdebugX => tb_p_debugX,\n\tdebugY => tb_p_debugY\n);")

STUBS = r'''
-- =====================================================================================
-- [tb_ef3reset] stubs for the removed instances and read-only probes
-- =====================================================================================
r <= x"00"; g <= x"00"; b <= x"00";
sid_do  <= x"00";
audio_l <= (others => '0');
audio_r <= (others => '0');
cia1Do   <= x"FF"; cia1_pao <= x"FF"; cia1_pbo <= x"FF"; sp1_o <= '1'; cnt1_o <= '1'; irq_cia1 <= '1';
cia2Do   <= x"FF"; cia2_pao <= x"97"; cia2_pbo <= x"FF"; cia2_pbe <= x"00"; pc2_n_o <= '1'; sp2_o <= '1'; cnt2_o <= '1'; irq_cia2 <= '1';
tb_p_reset      <= reset;
tb_p_cpuHasBus  <= cpuHasBus;
tb_p_cycle      <= sysCycleDef'pos(sysCycle);
tb_p_cpu_addr   <= cpuAddr_pre;
tb_p_cpu_di     <= cpuDi;
tb_p_cpu_we     <= cpuWe_pre;
tb_p_cpu_en     <= enableCpu and not dma_active;
tb_p_game       <= game;
tb_p_exrom      <= exrom;
'''
k = red.rindex("end architecture;")
red = red[:k] + STUBS + "\n" + red[k:]
open(os.path.join(out, "fpga64_sid_iec_tb.vhd"), "w").write(red)

# the VIC-II: unchanged except power-up '0' for signals without initial value (FPGA GSR); without it the
# refresh counter is 'U' and the refresh addresses at the pins carry 'X' (a simulation artifact)
vic_p = os.path.join(os.path.dirname(sid_p), "video_vicII_656x.vhd")
vic = open(vic_p).read()
vic_inits = []


def vic_init(m):
    ind, name, sp, typ = m.group(1), m.group(2), m.group(3), m.group(4)
    vic_inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"{ind}signal {name}{sp}: {typ} := {val}; -- [tb_ef3reset] power-up value"


vic = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\s*\([^)]*\)|std_logic_vector\s*\([^)]*\))\s*;',
             vic_init, vic, flags=re.M | re.I)
if 'refreshCounter' not in vic_inits:
    die("refreshCounter of the VIC-II did not get a power-up value")
open(os.path.join(out, "video_vicII_656x_tb.vhd"), "w").write(vic)

# ------------------------------------------------------------------------------------------------
# 2. main.vhd: splice, extract declarations
# ------------------------------------------------------------------------------------------------
W = "main.vhd"
reset_region = main[find(main, "  hard_reset_proc : process (clk_main_i)", W):]
reset_region = reset_region[:reset_region.index(";", find(reset_region, "  c64_ram_we_o <= ", W)) + 1]
for must in ("combined_reset_proc : process", "handle_cold_start_proc : process", "cpu_data_in_proc : process",
             "end process hard_reset_proc;"):
    if must not in reset_region:
        die(f"'{must}' is not between hard_reset_proc and c64_ram_we_o any more")
sid_inst = between(main, "  fpga64_sid_iec_inst : entity work.fpga64_sid_iec", "); -- fpga64_sid_iec_inst", W)
p0 = find(main, "); -- fpga64_sid_iec_inst", W) + len("); -- fpga64_sid_iec_inst")
p1 = find(main, "  end process handle_cores_expansion_port_signals_proc;", W) + len("  end process handle_cores_expansion_port_signals_proc;")
port_region = main[p0:p1]
for must in ("cart_output_pipeline_proc : process", "cart_input_pipeline_proc : process", "cart_dma_ba_proc : process",
             "handle_hardware_expansion_proc : process (all)", "handle_cores_expansion_port_signals_proc : process (all)",
             "cart_out_a <= ", "cart_out_sel <= "):
    if must not in port_region:
        die(f"'{must}' is not in the port region of main.vhd")
if re.search(r'^\s*\w+\s*:\s*entity\b', strip_comments(port_region), re.M):
    die("the port region of main.vhd contains an entity instance: the bench does not know it")
heur = between(main, "  cartridge_heuristics_inst : entity work.cartridge_heuristics", "); -- cartridge_heuristics_inst", W)
trig = between(main, "  handle_cartridge_triggered_resets_proc : process (clk_main_i)", "  end process handle_cartridge_triggered_resets_proc;", W)
pieces = [("hard_reset_proc .. c64_ram_we_o", reset_region), ("fpga64_sid_iec_inst", sid_inst),
          ("end of fpga64_sid_iec_inst .. end of handle_cores_expansion_port_signals_proc", port_region),
          ("cartridge_heuristics_inst", heur), ("handle_cartridge_triggered_resets_proc", trig)]
# The turbo mode (issue #87), in a text that has it: the turbo mode as the core gets it is spliced (otherwise
# core_turbo_mode would be tied to a default without being visible), its inputs are tied OFF in TIE below, and
# exp_port_we, the write enable of the port, must be in the port region. With the turbo off, a monitor (end of
# the spliced text) requires core_cpu_deferred = '0' and exp_port_we = c64_ram_we in every tick after the
# power-up cycle; a violation stops the simulation (no END line: the run fails).
TURBO_TEXT = re.search(r'^\s*signal\s+core_cpu_deferred\s*:', strip_comments(main), re.M) is not None
if TURBO_TEXT:
    if "  exp_port_we <= " not in port_region:
        die("main.vhd has core_cpu_deferred but exp_port_we is not assigned in the port region")
    for nm, a in (("core_turbo_mode(0)", "  core_turbo_mode(0) <= "), ("core_turbo_mode(1)", "  core_turbo_mode(1) <= "),
                  ("turbo_ef3_pause", "  turbo_ef3_pause <= ")):
        if main.count(a) != 1:
            die(f"turbo mode assignment {a.strip()!r} not found exactly once in main.vhd")
        i = main.index(a)
        pieces.append((nm, main[i:main.index(';', i) + 1]))
    pieces.append(("[gen_tb] turbo-off monitor", """  -- the turbo work (issue #87) with the turbo off: the write enable of the port is the C64's, in every tick
  -- after the power-up cycle (io_enable of the core has no initial value and starts as '0')
  tb_turbo_off_chk : process (clk_main_i)
    variable armed : boolean := false;
  begin
    if falling_edge(clk_main_i) then
      if armed and (core_cpu_deferred /= '0' or exp_port_we /= c64_ram_we) then
        report "FAIL: turbo off: core_cpu_deferred = " & std_logic'image(core_cpu_deferred) &
               ", exp_port_we = " & std_logic'image(exp_port_we) & ", c64_ram_we = " & std_logic'image(c64_ram_we) severity failure;
      end if;
      if tb_p_cycle = 0 then armed := true; end if;
    end if;
  end process tb_turbo_off_chk;"""))
spliced = "\n\n".join(f"  -- ===== spliced from main.vhd: {n} =====\n{t}" for n, t in pieces)

m_arch = find(main, "architecture synthesis of main is", W)
m_beg = main.index("\nbegin\n", m_arch)
mdecl = parse_decls(main[m_arch + len("architecture synthesis of main is"):m_beg])
ment = between(main, "entity main is", "end entity main;", W)
mports = parse_ports(ment)
mgen = {"g_vdnum": "constant G_VDNUM : natural := 2;", "g_board": None}   # G_BOARD is a generic of the bench
fports = parse_ports(between(sid, "entity fpga64_sid_iec is", "end fpga64_sid_iec;", "fpga64_sid_iec.vhd"))

drv = set(m.group(1).lower() for m in re.finditer(r'^\s*(\w+)\s*(?:\([^\n;]*?\))?\s*<=', strip_comments(spliced), re.M))
inst = strip_comments(sid_inst)
pm = inst[inst.index("port map"):]
for m in re.finditer(r'(\w+)\s*=>\s*([^,\n]+)', pm):
    formal = m.group(1).lower()
    if formal not in fports:
        die(f"formal {formal} of fpga64_sid_iec_inst is not a port of fpga64_sid_iec")
    if fports[formal][1] in ('out', 'inout', 'buffer'):
        a = re.match(r'\s*(\w+)', m.group(2)).group(1).lower()
        if a != 'open':
            drv.add(a)
m = re.search(r'is_an_ef3_o\s*=>\s*(\w+)', strip_comments(heur), re.I)
if not m:
    die("is_an_EF3_o not found in cartridge_heuristics_inst")
drv.add(m.group(1).lower())
# busy_o of cartridge_heuristics_inst (turbo work, issue #87): an output of the spliced instance, too
mb = re.search(r'busy_o\s*=>\s*(\w+)', strip_comments(heur), re.I)
if mb:
    drv.add(mb.group(1).lower())
drv.discard('variable')

BENCH = {'clk_main_i': "'0'", 'reset_soft_i': "'1'", 'reset_hard_i': "'1'", 'c64_ram_data_i': None,
         'cart_a_i': None, 'cart_d_i': None, 'cart_rw_i': None, 'cart_ba_i': None, 'cart_dma_i': None,
         'cart_io1_i': None, 'cart_io2_i': None, 'cart_game_i': None, 'cart_exrom_i': None, 'cart_nmi_i': None,
         'cart_irq_i': None, 'cart_roml_i': None, 'cart_romh_i': None, 'cart_reset_i': None}
for bn in BENCH:
    if bn in drv:
        die(f"{bn} is driven by spliced code and by the bench")

# tie-offs for what is read but driven by non-spliced code of main.vhd: no virtual drive writes back
# (prevent_reset = 0), PAL, hardware slot ("0000"), no simulated REU / cartridge / RR-Net
TIE = {'pause_i': "'0'", 'c64_ntsc_i': "'0'", 'clk_main_speed_i': "31527778", 'c64_rom_i': '"01"',
       'c64_exp_port_mode_i': '"0000"', 'cia1_pa_in': 'x"FF"', 'cia1_pb_in': 'x"FF"', 'prevent_reset': "'0'",
       'restore_key_n': "'1'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'", 'cartridge_loading_i': "'0'",
       'crt_bank_wait_i': "'0'", 'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'",
       'crt_roml_we': "'0'", 'crt_ar_ram': "'0'", 'crt_ioe_wr_ena': "'0'", 'crt_iof_wr_ena': "'0'", 'crt_nmi': "'0'"}
# the turbo mode (issue #87): OFF, explicitly (see TURBO_TEXT); the EF3 heuristics are spliced, the Smart detector is not
TIE.update({'c64_turbo_mode_i': '"00"', 'c64_turbo_speed_i': '"00"', 'turbo_disk_access': "'0'"})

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
for must in ('reset_core_n', 'reset_core_int_n', 'cart_reset_counter', 'cart_in_game_n', 'core_game_n', 'cart_is_an_ef3',
             'cart_out_romh_n', 'cart_in_reset_n_q', 'hard_reset_n'):
    if must not in need:
        die(f"signal {must} is not used by the spliced code any more: the bench monitors it")
    if must not in drv and must not in BENCH:
        die(f"signal {must} is not driven by the spliced code: the bench would tie it")
# a signal of the port logic that the splice does not drive would be tied silently: refuse that
for t in ties:
    if re.match(r'cart_|core_|reset_|hard_|cold_', t, re.I) and not re.match(r'(core_dma_grace|core_io_data)', t, re.I):
        die(f"the spliced port/reset logic reads {t.split()[0]}, which is driven elsewhere in main.vhd: add it to the splice or to TIE")

# ------------------------------------------------------------------------------------------------
# 3. the EF3 core: copy with power-up values and probes
# ------------------------------------------------------------------------------------------------
EF3_FILES = ["exp_bus_ctrl.vhdl", "reset_generator.vhdl", "freezer.vhdl", "cart_easyflash.vhdl", "cart_io2ram.vhdl",
             "cart_kernal.vhdl", "cart_ar.vhdl", "cart_ss5.vhdl", "cart_usb.vhdl", "ef3.vhdl"]
os.makedirs(os.path.join(out, "ef3"), exist_ok=True)
ef3_inits = 0
ef3_sens_n = 0
for fn in EF3_FILES:
    p = os.path.join(ef3_dir, fn)
    if not os.path.exists(p):
        die(f"EF3 source {p} not found")
    s = open(p).read()

    def ef3_init(m):
        global ef3_inits
        ef3_inits += 1
        typ = m.group(3)
        val = "'0'" if typ.strip().lower() == 'std_logic' else "(others => '0')"
        return f"{m.group(1)}signal {m.group(2)}: {typ} := {val}; -- [tb_ef3reset] CPLD power-up value"

    s = re.sub(r'^(\s*)signal\s+(\w+\s*):\s*(std_logic|std_logic_vector\s*\([^)]*\))\s*;', ef3_init, s, flags=re.M | re.I)

    # The CPLD synthesizes a process without clk as combinational logic of everything it reads (XST ignores
    # the sensitivity list); several of these lists are incomplete (ef3.vhdl set_mem_addr lacks addr), which
    # would make the simulation use stale values. Such processes get the complete list (all).
    def ef3_sens(m):
        global ef3_sens_n
        toks = [t.strip().lower() for t in m.group(1).split(',')]
        if 'clk' in toks:
            return m.group(0)
        ef3_sens_n += 1
        return "process(all) -- [tb_ef3reset] was: process(" + " ".join(m.group(1).split()) + ")\n   "

    s = re.sub(r'\bprocess\s*\(([^)]*)\)', ef3_sens, s)
    if fn == "ef3.vhdl":
        for anchor in ("    n_reset_io  <= 'Z' when n_generated_reset = '1' else '0';", "end ef3_arc;",
                       "    u_reset_generator: reset_generator port map", "=> n_reset_game\n"):
            if s.count(anchor) != 1:
                die(f"EF3 anchor not found exactly once in ef3.vhdl: {anchor!r}")
        s = s.replace("end ef3_arc;", """
    -- [tb_ef3reset] read-only probes
    tb_e_ngr   <= n_generated_reset;
    tb_e_nrg   <= n_reset_game;
    tb_e_nsr   <= n_sys_reset;
    tb_e_nrst  <= n_reset;
    tb_e_mode  <= enable_menu & enable_ef & enable_ar & enable_ss5 & enable_kernal;
    tb_e_gout  <= n_game_out;
end ef3_arc;""")
        s = s.replace("entity ef3 is", "library work;\nuse work.tb_ef3reset_pkg.all;\n\nentity ef3 is", 1)
    open(os.path.join(out, "ef3", fn), "w").write(s)

# ------------------------------------------------------------------------------------------------
# 4. RAM and ROM images, flash content
# ------------------------------------------------------------------------------------------------
MODES = (0x00, 0x04, 0x05, 0x07)
DRIVER = 0x0800
STUB = 0x0100


def lo(x):
    return x & 0xFF


def hi(x):
    return (x >> 8) & 0xFF


driver = bytes([
    0xA9, 0x07, 0x8D, 0x02, 0xDE,      # LDA #$07, STA $DE02: EasyFlash mode, /GAME and /EXROM low (16K)
    0xA9, 0x01, 0x8D, 0x01, 0xDE,      # LDA #$01, STA $DE01: slot 1 (the "CRT" the mode starts)
    0xA9, 0x00,                        # LDA #$00
    0x4C, lo(STUB), hi(STUB),          # JMP $0100
])


def stub(mode):
    # the EF3 menu's start stub runs at $0100: the core's EF3 heuristic (cartridge_heuristics.vhd) expects
    # a write to $DE00, within 200 ticks a write to $DE0E, the end of that /IO1, then CPU addresses $0108,
    # $0109 and $0013 at three PHI2 falling edges. Then the mode write to $DE0F.
    return bytes([
        0x8D, 0x00, 0xDE,              # 0100 STA $DE00   bank 0
        0xA9, mode,                    # 0103 LDA #mode
        0x8D, 0x0E, 0xDE,              # 0105 STA $DE0E
        0xA5, 0x13,                    # 0108 LDA $13     ($0108, $0109, $0013)
        0xA9, mode,                    # 010A LDA #mode
        0x8D, 0x0F, 0xDE,              # 010C STA $DE0F   start the mode: the EF3 resets the C64
        0x4C, 0x0F, 0x01,              # 010F JMP $010F
    ])


for mode in MODES:
    m = bytearray(65536)
    for i in range(65536):
        m[i] = 0xEA if 0x0200 <= i < 0x8000 else 0x00
    m[DRIVER:DRIVER + len(driver)] = driver
    s = stub(mode)
    m[STUB:STUB + len(s)] = s
    open(os.path.join(out, f"ram_m{mode:02X}.hex"), "w").write("".join(f"{v:02X}\n" for v in m))

# synthetic KERNAL: dprom address = cpuAddr(14) & cpuAddr(12 downto 0), so $E000..$FFFF is the upper half
KRESET = 0xFCE2
rom = bytearray([0xEA] * 16384)


def rom_put(addr, blob):
    o = 0x2000 + (addr - 0xE000)
    rom[o:o + len(blob)] = blob


rom_put(KRESET, bytes([0xA9, 0x4B, 0x8D, 0xF1, 0x02, 0x4C, lo(KRESET + 5), hi(KRESET + 5)]))  # LDA #'K', STA $02F1, JMP *
rom_put(0xFFFA, bytes([0x43, 0xFE, lo(KRESET), hi(KRESET), 0x48, 0xFF]))
os.makedirs(os.path.join(out, "roms"), exist_ok=True)
open(os.path.join(out, "roms", "std_C64.mif.hex"), "w").write("".join(f"{v:02X}\n" for v in rom))
for name, size in (("chargen", 4096), ("chargenj", 4096), ("std_C64GS", 16384), ("jap_C64", 16384)):
    open(os.path.join(out, "roms", name + ".mif.hex"), "w").write("".join(f"{(i * 11 + 5) & 0xFF:02X}\n" for i in range(size)))

# ------------------------------------------------------------------------------------------------
# 5. package and top bench
# ------------------------------------------------------------------------------------------------
PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by CORE/vhdl/test/tb_ef3reset/gen_tb.py: read-only probes
package tb_ef3reset_pkg is
  -- assigned inside fpga64_sid_iec_tb.vhd
  signal tb_p_reset, tb_p_cpuHasBus, tb_p_cpu_we, tb_p_cpu_en, tb_p_game, tb_p_exrom : std_logic;
  signal tb_p_cycle      : natural;              -- sysCycle'pos: 0 = CYCLE_EXT0 .. 31 = CYCLE_CPUF
  signal tb_p_debugX     : unsigned(9 downto 0);
  signal tb_p_debugY     : unsigned(8 downto 0); -- rasterY
  signal tb_p_cpu_addr   : unsigned(15 downto 0);
  signal tb_p_cpu_di     : unsigned(7 downto 0);
  -- assigned inside ef3/ef3.vhdl
  signal tb_e_ngr, tb_e_nrg, tb_e_nsr, tb_e_nrst, tb_e_gout : std_logic;
  signal tb_e_mode       : std_logic_vector(4 downto 0); -- enable_menu, _ef, _ar, _ss5, _kernal
end package;
'''
open(os.path.join(out, "tb_ef3reset_pkg.vhd"), "w").write(PKG)

here = os.path.dirname(os.path.abspath(__file__))
TB = open(os.path.join(here, "tb_ef3reset.vhd.in")).read()
for tag in ("@DECLS@", "@SPLICED@"):
    if TB.count(tag) != 1:
        die(f"{tag} not found exactly once in tb_ef3reset.vhd.in")
open(os.path.join(out, "tb_ef3reset.vhd"), "w").write(TB.replace("@DECLS@", decls).replace("@SPLICED@", spliced))

print(f"gen_tb.py: fpga64_sid_iec: sid/cia1/cia2/rgbcolor stubbed, real cpu_6510/T65/VIC-II/bus logic, power-up '0' for {len(inits)} registers, VIC-II: {len(vic_inits)}")
print(f"gen_tb.py: main.vhd: {len(pieces)} pieces spliced ({sum(t.count(chr(10)) for _, t in pieces)} lines), {len(lines)} declarations, {len(ties)} inputs tied off:")
print("    " + ", ".join(ties))
print(f"gen_tb.py: EF3: {len(EF3_FILES)} files, power-up '0' for {ef3_inits} signals, {ef3_sens_n} combinational processes with process(all), probes in ef3.vhdl")
