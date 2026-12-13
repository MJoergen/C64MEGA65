#!/usr/bin/env python3
"""Generate the bench tb_idun from the real RTL (method of CORE/vhdl/test/tb_ef3reset/gen_tb.py).

usage: gen_tb.py <main.vhd> <rtl dir of the core submodule> <repo dir> <bench template .vhd.in> <outdir> [<data dir>]

Generated in <outdir>:
  fpga64_sid_iec_tb.vhd   the WHOLE fpga64_sid_iec.vhd, SID/CIA1/CIA2/RGB LUT replaced by stubs, power-up '0'
                          for registers without initial value, read-only probes. REAL cpu_6510/T65, VIC-II,
                          bus logic (with the real ROMs of the submodule), cycle generator, PHI2, reset sampling.
  video_vicII_656x_tb.vhd the VIC-II with power-up '0' values.
  tb_idun_pkg.vhd         probes.
  tb_idun.vhd             the bench; spliced verbatim from main.vhd: hard_reset_proc .. c64_ram_we_o, the
                          fpga64_sid_iec_inst, everything from its end to the end of
                          handle_cores_expansion_port_signals_proc (the Expansion Port: output pipeline, quiet
                          port, pin process), cartridge_heuristics_inst and handle_cartridge_triggered_resets_proc;
                          [turbo work, issue #87: core_turbo_mode and turbo_ef3_pause are spliced, the
                          turbo is tied off, and a monitor requires core_cpu_deferred = '0' in every tick
                          after the power-up cycle]
                          declarations extracted from main.vhd. Every anchor that is missing stops the generator.
  rom.txt, tab4.txt, tab5.txt, io.txt   the cartridge's values (see make_data below): synthetic, or the real
                          tables of the Idun cartridge from <data dir> (idun_rom.txt, cog4.txt, cog5.txt).
  ram.hex                 the C64 RAM at power-on (CORE/ram_init.hex) with the screen ($0400..$07E7) set to $00.
  roms/                   the ROM images of the bus logic (copies of <rtl>/roms/*.mif.hex).
"""
import re, sys, os

main_f, rtl, repo, tmpl, out = sys.argv[1:6]
data_dir = sys.argv[6] if len(sys.argv) > 6 and sys.argv[6] else None
main = open(main_f).read()
sid = open(os.path.join(rtl, "fpga64_sid_iec.vhd")).read()
os.makedirs(out, exist_ok=True)
LOG = []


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
    j = src.find(b, i)
    if j < 0:
        die(f"anchor not found in {who}: {b[:70]!r}")
    return src[i:j + len(b)]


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


# ---------------------------------------------------------------------------------------------
# 1. fpga64_sid_iec.vhd
# ---------------------------------------------------------------------------------------------
red = sid


def cut_instance(src, label_re, who):
    m = re.search(label_re, src, re.M)
    if not m:
        die(f"instance not found in {who}: {label_re}")
    pm = src.index("port map", m.start())
    end = src.index(';', paren_end(src, pm)) + 1
    return src[:m.start()] + f"-- [tb_idun] instance '{m.group(0).strip()}' removed, stub at the end\n" + src[end:]


for lab in (r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")
if not re.search(r'^cpu\s*:\s*entity\s+work\.cpu_6510', red, re.M):
    die("cpu instance not found")
old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) == 1:
    red = red.replace(old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_idun] GHDL: full case coverage\n")
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("preCycle succ not found exactly once")
red = red.replace(old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_idun] GHDL bound check\n")
arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]
inits = []


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_idun] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
red = red[:arch_i] + "library work;\nuse work.tb_idun_pkg.all;\n\n" + region + red[beg_i:]
old = "\tirq_n => irq_vic\n);"
if red.count(old) != 1:
    die("VIC port map end not found")
red = red.replace(old, "\tirq_n => irq_vic,\n\tdebugX => tb_p_debugX,\n\tdebugY => tb_p_debugY\n);")
STUBS = r'''
-- [tb_idun] stubs for the removed instances and read-only probes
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
k = red.rindex("end architecture;") if "end architecture;" in red else red.rindex("end rtl;")
red = red[:k] + STUBS + "\n" + red[k:]
open(os.path.join(out, "fpga64_sid_iec_tb.vhd"), "w").write(red)

vic = open(os.path.join(rtl, "video_vicII_656x.vhd")).read()
vic_inits = []


def vic_init(m):
    ind, name, sp, typ = m.group(1), m.group(2), m.group(3), m.group(4)
    vic_inits.append(name)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"{ind}signal {name}{sp}: {typ} := {val}; -- [tb_idun] power-up value"


vic = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\s*\([^)]*\)|std_logic_vector\s*\([^)]*\))\s*;',
             vic_init, vic, flags=re.M | re.I)
open(os.path.join(out, "video_vicII_656x_tb.vhd"), "w").write(vic)

# ---------------------------------------------------------------------------------------------
# 2. main.vhd
# ---------------------------------------------------------------------------------------------
W = "main.vhd"
i0 = find(main, "  hard_reset_proc : process (clk_main_i)", W)
m = re.search(r'^\s*c64_ram_we_o\s*<=[^;]*;', main[i0:], re.M)
if not m:
    die("c64_ram_we_o assignment not found after hard_reset_proc")
reset_region = main[i0:i0 + m.end()]
for must in ("combined_reset_proc : process", "handle_cold_start_proc : process", "cpu_data_in_proc : process"):
    if must not in reset_region:
        die(f"'{must}' is not between hard_reset_proc and c64_ram_we_o")
sid_inst = between(main, "  fpga64_sid_iec_inst : entity work.fpga64_sid_iec", "); -- fpga64_sid_iec_inst", W)
p0 = find(main, "); -- fpga64_sid_iec_inst", W) + len("); -- fpga64_sid_iec_inst")
p1 = find(main, "  end process handle_cores_expansion_port_signals_proc;", W) + len("  end process handle_cores_expansion_port_signals_proc;")
port_region = main[p0:p1]
if re.search(r'^\s*\w+\s*:\s*entity\b', strip_comments(port_region), re.M):
    die("the port region contains an entity instance")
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
mgen = {"g_vdnum": "constant G_VDNUM : natural := 2;", "g_board": 'constant G_BOARD : string := "MEGA65_R6";'}
fports = parse_ports(between(sid, "entity fpga64_sid_iec is", "end fpga64_sid_iec;", "fpga64_sid_iec.vhd"))

drv = set(mm.group(1).lower() for mm in re.finditer(r'^\s*(\w+)\s*(?:\([^\n;]*?\))?\s*<=', strip_comments(spliced), re.M))
inst = strip_comments(sid_inst)
pm = inst[inst.index("port map"):]
for mm in re.finditer(r'(\w+)\s*=>\s*([^,\n]+)', pm):
    formal = mm.group(1).lower()
    if formal not in fports:
        die(f"formal {formal} of fpga64_sid_iec_inst is not a port of fpga64_sid_iec")
    if fports[formal][1] in ('out', 'inout', 'buffer'):
        a = re.match(r'\s*(\w+)', mm.group(2)).group(1).lower()
        if a != 'open':
            drv.add(a)
mm = re.search(r'is_an_ef3_o\s*=>\s*(\w+)', strip_comments(heur), re.I)
if mm:
    drv.add(mm.group(1).lower())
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
TIE = {'pause_i': "'0'", 'c64_ntsc_i': "NTSC_SL", 'clk_main_speed_i': "CLK_SPEED", 'c64_rom_i': '"01"',
       'c64_exp_port_mode_i': None, 'cia1_pa_in': 'x"FF"', 'cia1_pb_in': 'x"FF"', 'prevent_reset': "'0'",
       'restore_key_n': "'1'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'", 'iec_clk_sd_i': "'0'", 'cartridge_loading_i': "'0'",
       'crt_bank_wait_i': "'0'", 'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'",
       'crt_roml_we': "'0'", 'crt_ar_ram': "'0'", 'crt_ioe_wr_ena': "'0'", 'crt_iof_wr_ena': "'0'", 'crt_nmi': "'0'", 'crt_reu_dma_req': "'0'"}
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


def default_for(typ):
    if typ.lower() == 'std_logic':
        return "'1'"
    if re.search(r'vector|unsigned|signed', typ, re.I):
        return "(others => '0')"
    if re.match(r'(natural|integer)', typ, re.I):
        return "0"
    return None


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
            val = default_for(typ)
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
            if n in TIE and TIE[n] is not None:
                init = TIE[n]
            elif not init:
                init = default_for(typ) or ""
            ties.append(f"{name} := {init or '(default)'}")
        lines.append(f"  signal {name} : {typ}" + (f" := {init}" if init else "") + ";")
    elif kind == 'constant':
        lines.append(f"  constant {name} : {rest};")
    else:
        lines.append(f"  {kind} {name} is {rest};")
for bname, bval in BENCH.items():
    if bname not in need:
        typ = mports[bname][3] if bname in mports else "std_logic"
        lines.append(f"  signal {bname} : {typ}; -- bench only (not read by this version)")
decls = "\n".join(lines)

PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;
package tb_idun_pkg is
  signal tb_p_reset, tb_p_cpuHasBus, tb_p_cpu_we, tb_p_cpu_en, tb_p_game, tb_p_exrom : std_logic;
  signal tb_p_cycle      : natural;
  signal tb_p_debugX     : unsigned(9 downto 0);
  signal tb_p_debugY     : unsigned(8 downto 0);
  signal tb_p_cpu_addr   : unsigned(15 downto 0);
  signal tb_p_cpu_di     : unsigned(7 downto 0);
end package;
'''
open(os.path.join(out, "tb_idun_pkg.vhd"), "w").write(PKG)
TB = open(tmpl).read()
# optional probes that exist only in some versions
opt = {}
for nm in ("cart_in_reset_n_q", "cart_quiet", "cart_quiet_q", "cart_in_d_q", "cart_in_data"):
    opt[nm] = nm.lower() in need or nm.lower() in drv
TB = TB.replace("@DECLS@", decls).replace("@SPLICED@", spliced)
open(os.path.join(out, "tb_idun.vhd"), "w").write(TB)
print(f"gen_tb.py: {len(pieces)} pieces spliced ({sum(t.count(chr(10)) for _, t in pieces)} lines), {len(lines)} declarations; power-up '0': sid_iec {len(inits)}, VIC {len(vic_inits)}")
print("ties: " + ", ".join(ties))
print("optional signals present: " + ", ".join(k for k, v in opt.items() if v))

# ---------------------------------------------------------------------------------------------
# 3. the cartridge's values, the C64 RAM, the ROM images of the bus logic
# ---------------------------------------------------------------------------------------------
# rom.txt  : 512 values, the byte the right handler answers for $8000 + A8..A0 (-1 = not served: $81F0..$81FF)
# tab4.txt : 512 values, what the "ROM high" handler (A8 = 1) puts on the bus for index A8..A0: $100..$1EF are
#            the ROM, $000..$0FF its own code and variables (the junk of a false start for a read of $80xx)
# tab5.txt : the same for the "ROM low" handler (A8 = 0): $000..$0FF the ROM, $100..$1FF its code (junk of $81xx)
# io.txt   : the IO handler's data byte ($DE00) and status ($DE01), the DATEN handler's byte ($DE7E/F, $DEFE/F)
# The synthetic ROM is a test program (no data of the Idun cartridge): CBM80 header, start vector $8009, then
#   $8009 SEI; LDA #$18; STA $D011 (screen on, first bad line 48); LDA #$14; STA $D018 (screen $0400, characters
#         $1000); LDX #0
#   $8016 LDA $8100,X; LDA $8140,X; LDA $8180,X; LDA $DE00; LDA $DE01; LDA $DE02; INX; CPX #$30; BNE +2; LDX #0;
#         JMP $8110
#   $8110 LDA $8000,X; LDA $8040,X; LDA $8080,X; LDA $80C0,X; JMP $8016
# so the CPU reads $80xx and $81xx as code and as data; with the screen full of character $00 the VIC-II's
# address before a CPU cycle of the display window is $1000 + RC (A8 = 0), elsewhere $3FFF (A8 = 1).
PROG = {0x8000: [0x09, 0x80, 0x09, 0x80, 0xC3, 0xC2, 0xCD, 0x38, 0x30],
        0x8009: [0x78, 0xA9, 0x18, 0x8D, 0x11, 0xD0, 0xA9, 0x14, 0x8D, 0x18, 0xD0, 0xA2, 0x00,
                 0xBD, 0x00, 0x81, 0xBD, 0x40, 0x81, 0xBD, 0x80, 0x81, 0xAD, 0x00, 0xDE, 0xAD, 0x01, 0xDE,
                 0xAD, 0x02, 0xDE, 0xE8, 0xE0, 0x30, 0xD0, 0x02, 0xA2, 0x00, 0x4C, 0x10, 0x81],
        0x8110: [0xBD, 0x00, 0x80, 0xBD, 0x40, 0x80, 0xBD, 0x80, 0x80, 0xBD, 0xC0, 0x80, 0x4C, 0x16, 0x80]}


def make_data():
    if data_dir:
        def rd(*names):
            for n in names:
                p = os.path.join(data_dir, n)
                if os.path.isfile(p):
                    v = [int(x) for x in open(p).read().split()]
                    if len(v) != 512:
                        die(f"{p}: 512 values expected, found {len(v)}")
                    return v, p
            die(f"IDUN_DATA: none of {names} in {data_dir}")
        rom, p1 = rd("idun_rom.txt")
        tab4, p2 = rd("cog4.txt", "cog4_file.txt")
        tab5, p3 = rd("cog5.txt")
        src = f"real tables: {p1}, {p2}, {p3}"
    else:
        rom = [(i * 29 + 7) & 0xFF for i in range(512)]
        for a, bs in PROG.items():
            for j, v in enumerate(bs):
                rom[a - 0x8000 + j] = v
        for i in range(0x1F0, 0x200):
            rom[i] = -1
        tab4 = [0] * 512
        tab5 = [0] * 512
        for i in range(512):
            if i >= 0x100:
                tab4[i] = rom[i] if rom[i] >= 0 else 0
                tab5[i] = ((i * 53 + 17) & 0xFF) if i < 0x180 else 0      # own code at $100..$17F, zero above
            else:
                tab5[i] = rom[i]
                tab4[i] = ((i * 37 + 11) & 0xFF) if i < 0x30 else 0       # own code at $000..$02F, zero above
        src = "synthetic tables (gen_tb.py)"
    io = [0xA5, 0x01, 0x3C]
    for n, v in (("rom.txt", rom), ("tab4.txt", tab4), ("tab5.txt", tab5), ("io.txt", io + [0] * (512 - len(io)))):
        open(os.path.join(out, n), "w").write("".join(f"{x}\n" for x in v))
    ram = open(os.path.join(repo, "CORE", "ram_init.hex")).read().split()
    if len(ram) != 65536:
        die(f"CORE/ram_init.hex: 65536 lines expected, found {len(ram)}")
    for a in range(0x0400, 0x07E8):
        ram[a] = "00"
    open(os.path.join(out, "ram.hex"), "w").write("\n".join(ram) + "\n")
    os.makedirs(os.path.join(out, "roms"), exist_ok=True)
    for n in ("chargen", "chargenj", "std_C64", "std_C64GS", "jap_C64"):
        p = os.path.join(rtl, "roms", n + ".mif.hex")
        if not os.path.isfile(p):
            die(f"ROM image missing: {p}")
        open(os.path.join(out, "roms", n + ".mif.hex"), "w").write(open(p).read())
    print("cartridge data: " + src)


make_data()
