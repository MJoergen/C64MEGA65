#!/usr/bin/env python3
"""Expansion Port pins of one historical version, tick by tick (issue #233, KFF2 history).

usage: gen_hist.py <verdir> <outdir>

<verdir> holds the files of ONE version (git show <rev>:<path>): main.vhd, fpga64_sid_iec.vhd.
Generated into <outdir>:
  fpga64_sid_iec_tb.vhd  the WHOLE fpga64_sid_iec.vhd of that version with the instances cpu
                         (cpu_6510), sid (sid_top), cia1, cia2 (mos6526) and c64colors replaced by stubs
                         (technique of CORE/vhdl/test/tb_vicdma/gen_tb.py); the CPU stub replays
                         C_TB_CPU_PROG with the T65's bus timing (outputs change at the edge after
                         enableCpu, i.e. into tick 0; a read is repeated while BA is low); while the
                         core's reset is active it outputs what the T65 outputs in reset: address
                         $0000, R/W high (T65.vhd: PC = 0, Set_Addr_To_PBR, WRn_i = '1').
                         Everything else (sysCycle, phi0_cpu/cpuHasBus, PHI2, enablePixel, reset
                         sampling, VIC-II, bus logic, color RAM) is the real code of that version.
  tb_hist_pkg.vhd        CPU program and probes.
  tb_hist.vhd            the fpga64_sid_iec_inst of main.vhd with its port map and the whole region of
                         main.vhd from the header "Expansion Port (aka Cartridge Port) handling" to the
                         end of handle_cores_expansion_port_signals_proc, verbatim; declarations
                         extracted from main.vhd; everything not driven by that code is tied off.
The bench prints one line per clk_main_i tick (sampled 1 ns after the rising edge).
"""
import re, sys, os

vd, out = sys.argv[1], sys.argv[2]
main = open(os.path.join(vd, "main.vhd")).read()
sid = open(os.path.join(vd, "fpga64_sid_iec.vhd")).read()


def die(msg):
    sys.exit("gen_hist.py: " + msg)


def strip_comments(s):
    return re.sub(r'--[^\n]*', '', s)


def find(src, a, who, start=0):
    i = src.find(a, start)
    if i < 0:
        die(f"anchor not found in {who}: {a[:70]!r}")
    return i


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
# 1. fpga64_sid_iec.vhd with stubs
# ---------------------------------------------------------------------------------------------
red = sid


def cut_instance(src, label_re, who):
    m = re.search(label_re, src, re.M)
    if not m:
        die(f"instance not found in {who}: {label_re}")
    pm = src.index("port map", m.start())
    end = src.index(';', paren_end(src, pm)) + 1
    return src[:m.start()] + f"-- [tb_hist] instance '{m.group(0).strip()}' removed, stub at the end\n" + src[end:]


for lab in (r'^cpu\s*:\s*entity\s+work\.cpu_6510', r'^sid\s*:\s*sid_top', r'^cia1\s*:\s*mos6526', r'^cia2\s*:\s*mos6526',
            r'^c64colors\s*:\s*entity\s+work\.fpga64_rgbcolor'):
    red = cut_instance(red, lab, "fpga64_sid_iec.vhd")

old_case = '''					when "11" => turbo_m <= "111"; -- unused\n'''
if red.count(old_case) == 1:
    red = red.replace(old_case, old_case + "\t\t\t\t\twhen others => null; -- [tb_hist] GHDL: full case coverage\n")
old_succ = "\t\tpreCycle <= sysCycleDef'succ(preCycle);\n"
if red.count(old_succ) != 1:
    die("'preCycle <= sysCycleDef'succ(preCycle);' not found exactly once")
red = red.replace(old_succ, "\t\tif preCycle /= sysCycleDef'high then preCycle <= sysCycleDef'succ(preCycle); end if; -- [tb_hist] GHDL bound check\n")

arch_i = find(red, "architecture rtl of fpga64_sid_iec is", "fpga64_sid_iec.vhd")
beg_i = red.index("\nbegin\n", arch_i)
region = red[arch_i:beg_i]


def add_init(m):
    name, sp, typ = m.group(1), m.group(2), m.group(3)
    val = "'0'" if typ.lower() == 'std_logic' else "(others => '0')"
    return f"signal {name}{sp}: {typ} := {val}; -- [tb_hist] power-up value"


region = re.sub(r'^signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
                add_init, region, flags=re.M | re.I)
region += "\n-- [tb_hist] CPU stub program counter\nsignal tb_cpu_pc : natural := 0;\n"
red = red[:arch_i] + "library work;\nuse work.tb_hist_pkg.all;\n\n" + region + red[beg_i:]

STUBS = r'''
-- [tb_hist] stubs and probes
tb_cpu_stub : process(clk32)
begin
	if rising_edge(clk32) then
		if reset = '1' then
			tb_cpu_pc <= 0;
		elsif enableCpu = '1' and dma_active = '0' then
			if (C_TB_CPU_PROG(tb_cpu_pc).we = '1' or baLoc = '1') and tb_cpu_pc < C_TB_CPU_PROG'high then
				tb_cpu_pc <= tb_cpu_pc + 1;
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
tb_p_cycle      <= sysCycleDef'pos(sysCycle);
tb_p_reset      <= reset;
tb_p_cpu_pc     <= tb_cpu_pc;
tb_p_vicAddr    <= vicAddr;
'''
k = red.rindex("end architecture;") if "end architecture;" in red else red.rindex("end rtl;")
red = red[:k] + STUBS + "\n" + red[k:]
open(os.path.join(out, "fpga64_sid_iec_tb.vhd"), "w").write(red)

# the VIC-II: power-up '0' for signals without an initial value (FPGA GSR), e.g. refreshCounter
vic = open(os.path.join(vd, "video_vicII_656x.vhd")).read()
vic = re.sub(r'^(\s*)signal\s+(\w+)(\s*):\s*(std_logic|unsigned\([^)]*\)|std_logic_vector\([^)]*\))\s*;',
             lambda m: f"{m.group(1)}signal {m.group(2)}{m.group(3)}: {m.group(4)} := " + ("'0'" if m.group(4).lower() == 'std_logic' else "(others => '0')") + "; -- [tb_hist] power-up value",
             vic, flags=re.M | re.I)
open(os.path.join(out, "video_vicII_656x.vhd"), "w").write(vic)

# ---------------------------------------------------------------------------------------------
# 2. main.vhd pieces
# ---------------------------------------------------------------------------------------------
W = "main.vhd"
m = re.search(r'^\s*fpga64_sid_iec_inst\s*:\s*entity\s+work\.fpga64_sid_iec', main, re.M)
if not m:
    die("fpga64_sid_iec_inst not found")
inst_beg = main.rfind("\n", 0, m.start()) + 1
inst_end = main.index(';', paren_end(main, main.index("port map", m.start()))) + 1
inst_txt = main[inst_beg:inst_end]
h = find(main, "Expansion Port (aka Cartridge Port) handling", W)
h = main.rfind("\n", 0, h) + 1
e = find(main, "end process handle_cores_expansion_port_signals_proc;", W, h) + len("end process handle_cores_expansion_port_signals_proc;")
region_txt = main[h:e]
spliced = "  -- ===== spliced from main.vhd: fpga64_sid_iec_inst =====\n" + inst_txt + \
          "\n\n  -- ===== spliced from main.vhd: Expansion Port region =====\n" + region_txt

m_arch = find(main, "architecture synthesis of main is", W)
m_beg = main.index("\nbegin\n", m_arch)
mdecl = parse_decls(main[m_arch + len("architecture synthesis of main is"):m_beg])
ment = main[find(main, "entity main is", W):find(main, "end entity main;", W)]
mports = parse_ports(ment + ")")
mgen = {"g_vdnum": "constant G_VDNUM : natural := 2;", "g_board": 'constant G_BOARD : string := "MEGA65_R6";'}
fports = parse_ports(sid[find(sid, "entity fpga64_sid_iec is", "sid"):find(sid, "end fpga64_sid_iec;", "sid")])

drv = set(mm.group(1).lower() for mm in re.finditer(r'^\s*(\w+)\s*(?:\([^\n;]*?\))?\s*<=', strip_comments(spliced), re.M))
inst = strip_comments(inst_txt)
pm = inst[inst.index("port map"):]
for mm in re.finditer(r'(\w+)\s*=>\s*([^,\n]+)', pm):
    formal = mm.group(1).lower()
    if formal not in fports:
        die(f"formal {formal} is not a port of fpga64_sid_iec")
    if fports[formal][1] in ('out', 'inout', 'buffer'):
        a = re.match(r'\s*(\w+)', mm.group(2)).group(1).lower()
        if a != 'open':
            drv.add(a)

BENCH = {'clk_main_i': "'0'", 'reset_core_n': "'0'", 'cart_game_i': "'1'", 'cart_reset_i': "'0'"}
for b in BENCH:
    if b in drv:
        die(f"{b} is driven by spliced code and by the bench")
TIE = {'pause_i': "'0'", 'c64_ntsc_i': "'0'", 'clk_main_speed_i': "31527778", 'c64_rom_i': None,
       'cia1_pa_in': 'x"FF"', 'cia1_pb_in': 'x"FF"', 'hard_reset_n': "'1'",
       'cold_start_done': "'1'", 'reset_core_int_n': "'1'", 'restore_key_n': "'1'", 'rrnet_mk3_enabled': "'0'",
       'c64_cia_ver_i': "'0'", 'c64rom_we_i': "'0'", 'c64_clk_sd_i': "'0'", 'iec_clk_sd_i': "'0'", 'cartridge_loading_i': "'0'",
       'crt_bank_wait_i': "'0'", 'reu_dma_req': "'0'", 'reu_irq': "'0'", 'reu_dma_we': "'0'", 'reu_oe': "'0'",
       'crt_roml_we': "'0'", 'crt_ioe_wr_ena': "'0'", 'crt_iof_wr_ena': "'0'", 'crt_nmi': "'0'",
       'prevent_reset': "'0'", 'cart_is_an_ef3': "'0'", 'crt_reu_dma_req': "'0'"}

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
        init = f" := {BENCH[n]}"
    elif n not in drv:
        val = TIE.get(n)
        if n == 'c64_exp_port_mode_i' or val is None:
            val = default_for(typ)
        if n == 'c64_exp_port_mode_i' and val is None:
            val = "0"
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
        lines.append(f"  signal {bname} : std_logic := {bval}; -- bench only (not read by this version)")
decls = "\n".join(lines)

# ---------------------------------------------------------------------------------------------
# 3. package and bench
# ---------------------------------------------------------------------------------------------
# CPU program: [0] = the T65 in reset ($0000, read). After the reset: the 6502 reset sequence
# (two reads of PC, three stack reads), the vector $FFFC/$FFFD, a read of $8000, a write of $55
# to $DE00, a read of $DF00, then an idle read loop of $0002.
prog = [(0x0000, 0, 0), (0x0000, 0, 0), (0x0000, 0, 0), (0x01FF, 0, 0), (0x01FE, 0, 0), (0x01FD, 0, 0)] + \
       [(0xFFFC, 0, 0)] * 30 + [(0xFFFD, 0, 0), (0x8000, 0, 0)] + [(0xDE00, 0x55, 1), (0x0002, 0, 0)] * 6 + \
       [(0xDF00, 0, 0), (0x0002, 0, 0)]
PROG = ",\n".join(f'    (x"{a:04X}", x"{d:02X}", \'{w}\')' for a, d, w in prog)
PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;
package tb_hist_pkg is
  type t_tb_cpu_op is record
    addr : unsigned(15 downto 0);
    data : unsigned(7 downto 0);
    we   : std_logic;
  end record;
  type t_tb_cpu_prog is array (natural range <>) of t_tb_cpu_op;
  constant C_TB_CPU_PROG : t_tb_cpu_prog := (
@PROG@);
  signal tb_p_aec, tb_p_cpuHasBus, tb_p_phi0, tb_p_reset : std_logic;
  signal tb_p_cycle  : natural;
  signal tb_p_cpu_pc : natural;
  signal tb_p_vicAddr : unsigned(15 downto 0);
end package;
'''.replace("@PROG@", PROG)
open(os.path.join(out, "tb_hist_pkg.vhd"), "w").write(PKG)

has = lambda n: n.lower() in need or n.lower() in drv
opt = lambda n, d: n if has(n) else d

TB = r'''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;
library std;
  use std.textio.all;
library work;
  use work.tb_hist_pkg.all;

entity tb_hist is
  generic (
    G_GAME     : natural   := 0;     -- /GAME at the port (0 = Ultimax with /EXROM high)
    G_RST_CYC  : natural   := 300;   -- C64 cycles (32 ticks) with reset_core_n = '0' from t = 0
    G_RUN_CYC  : natural   := 40     -- C64 cycles after the release
  );
end entity;

architecture sim of tb_hist is
@DECLS@
  signal tb_done : boolean := false;
  signal tb_n    : natural := 0;
  function hx(v : unsigned) return string is begin return to_hstring(v); end;
  function b(s : std_logic) return string is
    variable r : string(1 to 3);
  begin
    r := std_logic'image(s); return r(2 to 2);
  end;
begin
@SPLICED@

  clk_main_i <= not clk_main_i after 15.859 ns when not tb_done;
  cart_game_i <= '0' when G_GAME = 0 else '1';

@RAMMODEL@
  stim : process
  begin
    reset_core_n <= '0';
    cart_reset_i <= '0';
    for i in 1 to G_RST_CYC * 32 loop
      wait until rising_edge(clk_main_i);
    end loop;
    reset_core_n <= '1';
    cart_reset_i <= '1';
    for i in 1 to G_RUN_CYC * 32 loop
      wait until rising_edge(clk_main_i);
    end loop;
    tb_done <= true;
    wait;
  end process;

  logger : process
    variable l : line;
  begin
    write(l, string'("#n cyc rst phi2 dot ba ctrl_oe roml romh io1 io2 rw addr_oe a data_oe d hasbus aec pc vicaddr"));
    writeline(output, l);
    loop
      wait until rising_edge(clk_main_i) or tb_done;
      exit when tb_done;
      wait for 1 ns;
      write(l, integer'image(tb_n) & " " & integer'image(tb_p_cycle) & " " & b(tb_p_reset) & " " &
               b(cart_phi2_o) & " " & b(cart_dotclock_o) & " " & b(cart_ba_o) & " " & b(cart_ctrl_oe_o) & " " &
               b(cart_roml_o) & " " & b(cart_romh_o) & " " & b(cart_io1_o) & " " & b(cart_io2_o) & " " &
               b(cart_rw_o) & " " & b(cart_addr_oe_o) & " " & hx(cart_a_o) & " " & b(cart_data_oe_o) & " " &
               hx(cart_d_o) & " " & b(tb_p_cpuHasBus) & " " & b(tb_p_aec) & " " & integer'image(tb_p_cpu_pc) & " " &
               hx(tb_p_vicAddr));
      writeline(output, l);
      tb_n <= tb_n + 1;
    end loop;
    wait;
  end process;
end architecture;
'''
RAMMODEL = ""
if 'c64_ram_data_i' in need:
    # the C64 RAM of mega65.vhd: port A clocked on the rising edge of the main clock, power-on image of
    # that version (CORE/ram_init.hex since WIP-V6-A6, cleared before); writes are not modeled
    RAMMODEL = r"""  tb_ram : process (clk_main_i)
    type t_mem is array (0 to 65535) of std_logic_vector(7 downto 0);
    impure function load return t_mem is
      file f : text;
      variable l : line;
      variable m : t_mem;
    begin
      file_open(f, "ram.hex", read_mode);
      for i in 0 to 65535 loop
        readline(f, l); hread(l, m(i));
      end loop;
      file_close(f);
      return m;
    end function;
    variable mem : t_mem := load;
  begin
    if rising_edge(clk_main_i) then
      c64_ram_data_i <= unsigned(mem(to_integer(c64_ram_addr_o)));
    end if;
  end process;
"""
tb = TB.replace("@DECLS@", decls).replace("@SPLICED@", spliced).replace("@RAMMODEL@", RAMMODEL)
open(os.path.join(out, "tb_hist.vhd"), "w").write(tb)
print("ties:", ", ".join(ties))
