#!/usr/bin/env python3
# --------------------------------------------------------------------------------------------------
# Generator of tb_drive_reset: cuts the reset logic and the instance of vdrives out of main.vhd
#
#   gen_tb.py <main.vhd> <entity name> <full|procs> <out.vhd>
#
# The unit under test is an entity that holds pieces of CORE/vhdl/main.vhd as they are:
#   * the declarations of the signals and constants that the pieces use,
#   * the assignment of prevent_reset, hard_reset_proc, drive_hard_reset_proc (if main.vhd has it),
#     combined_reset_proc,
#   * full:  iec_drv_reset_gen and the instance vdrives_inst of the real M2M/vhdl/vdrives.vhd
#     procs: no vdrives; cache_dirty comes from a port, so that a bench can play any pattern.
# Every piece is found by its first and its last line; a missing piece stops the generator with
# "anchor not found". The actuals of reset_core_i, unmount_on_reset_i and reset_hard_core_i are taken
# from the port map of vdrives_inst and copied to the outputs o_reset_core, o_unmount_on_reset and
# o_reset_hard_core, so the bench sees what vdrives gets.
# Run it once with the main.vhd of the working tree and once with the one of the base commit:
# both entities have the same ports, and the bench compares them.
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

import re
import sys

# --------------------------------------------------------------------------------------------------
#   gen_tb.py --vdrives <vdrives.vhd> <out.vhd>
#
# GHDL and nvc refuse the port map of i_cdc_q2m_img_mounted in vdrives.vhd: its formals are slices
# whose bounds depend on the generic VDNUM ("formal name must be locally static"; Vivado accepts it).
# This mode copies vdrives.vhd and replaces exactly these six associations by one concatenation and
# one intermediate vector with the same bit positions. Everything else stays as it is.
# --------------------------------------------------------------------------------------------------
if len(sys.argv) == 4 and sys.argv[1] == "--vdrives":
    v = open(sys.argv[2]).read()
    old_map = """         src_in((VDNUM * 1) - 1 downto (VDNUM * 0))   => img_mounted(VDNUM - 1 downto 0),
         src_in((VDNUM * 2) - 1 downto (VDNUM * 1))   => cache_dirty_r_qnice(VDNUM - 1 downto 0),
         src_in((VDNUM * 3) - 1 downto (VDNUM * 2))   => cache_flushing_r_qnice(VDNUM - 1 downto 0),
         dest_clk                                     => clk_core_i,
         dest_out((VDNUM * 1) - 1 downto (VDNUM * 0)) => img_mounted_out(VDNUM - 1 downto 0),
         dest_out((VDNUM * 2) - 1 downto (VDNUM * 1)) => cache_dirty_r_core(VDNUM - 1 downto 0),
         dest_out((VDNUM * 3) - 1 downto (VDNUM * 2)) => cache_flushing_r_core(VDNUM - 1 downto 0)
      );
"""
    new_map = """         -- GHDL WORKAROUND (tb_drive_reset/gen_tb.py): one vector instead of six slices
         src_in                                       => cache_flushing_r_qnice & cache_dirty_r_qnice & img_mounted,
         dest_clk                                     => clk_core_i,
         dest_out                                     => tb_q2m_dst
      );
   img_mounted_out       <= tb_q2m_dst((VDNUM * 1) - 1 downto (VDNUM * 0));
   cache_dirty_r_core    <= tb_q2m_dst((VDNUM * 2) - 1 downto (VDNUM * 1));
   cache_flushing_r_core <= tb_q2m_dst((VDNUM * 3) - 1 downto (VDNUM * 2));
"""
    old_decl = "signal reset_qnice      : std_logic;\n"
    new_decl = old_decl + "signal tb_q2m_dst       : std_logic_vector(3 * VDNUM - 1 downto 0);  -- GHDL WORKAROUND\n"
    if v.count(old_map) != 1 or v.count(old_decl) != 1:
        sys.exit(f"gen_tb.py --vdrives: the port map of i_cdc_q2m_img_mounted or the declaration of "
                 f"reset_qnice is not found exactly once in {sys.argv[2]}: update the workaround")
    open(sys.argv[3], "w").write(v.replace(old_map, new_map).replace(old_decl, new_decl))
    print(f"gen_tb.py: {sys.argv[3]}: vdrives.vhd with the GHDL workaround for i_cdc_q2m_img_mounted")
    sys.exit(0)

if len(sys.argv) != 5 or sys.argv[3] not in ("full", "procs"):
    sys.exit("usage: gen_tb.py <main.vhd> <entity name> <full|procs> <out.vhd>\n"
             "       gen_tb.py --vdrives <vdrives.vhd> <out.vhd>")
MAIN, ENT, KIND, OUT = sys.argv[1:5]

src = open(MAIN).read().splitlines()


def die(msg):
    print(f"gen_tb.py ({MAIN}): {msg}")
    sys.exit(1)


arch = [i for i, l in enumerate(src) if re.match(r"\s*architecture\s+synthesis\s+of\s+main\s+is", l)]
begin = [i for i, l in enumerate(src) if re.match(r"^begin\s*$", l)]
if len(arch) != 1 or not begin:
    die("anchor not found: architecture synthesis of main / begin")
A0 = arch[0]
B0 = min(b for b in begin if b > A0)


def block(first, last, optional=False):
    """the lines from the one that matches first to the one that matches last (both included)"""
    s = [i for i, l in enumerate(src) if re.match(first, l)]
    if not s:
        if optional:
            return []
        die(f"anchor not found: {first}")
    if len(s) != 1:
        die(f"anchor found {len(s)} times: {first}")
    for i in range(s[0], min(s[0] + 200, len(src))):
        if re.match(last, src[i]):
            return src[s[0]:i + 1]
    die(f"anchor not found: {last} (after {first})")


def decl(name, optional=False):
    """the declaration of a signal or constant of the architecture, up to its semicolon"""
    s = [i for i in range(A0, B0) if re.match(rf"\s*(signal|constant)\s+{name}\s*:", src[i])]
    if not s:
        if optional:
            return []
        die(f"declaration not found: {name}")
    if len(s) != 1:
        die(f"{len(s)} declarations of {name}")
    out = []
    for i in range(s[0], s[0] + 6):
        out.append(src[i])
        if src[i].split("--")[0].rstrip().endswith(";"):
            return out
    die(f"end of the declaration of {name} not found")


RESET_DECLS = ["reset_core_n", "reset_core_int_n", "hard_reset_n", "C_HARD_RST_DELAY", "hard_rst_counter"]
DRIVE_DECLS = ["iec_img_mounted", "iec_img_readonly", "iec_img_size", "iec_img_type", "iec_drives_reset",
               "vdrives_mounted", "cache_dirty", "prevent_reset", "drv_mode_if_mounted", "drv_mode_off",
               "phys_1581_en", "iec_sd_lba", "iec_sd_blk_cnt", "iec_sd_rd", "iec_sd_wr", "iec_sd_ack",
               "iec_sd_buf_addr", "iec_sd_buf_data_in", "iec_sd_buf_data_out", "iec_sd_buf_wr"]
OTHER_DECLS = ["mode_reset", "cart_in_reset_n_q", "C_EF3_RESET_LEN", "cart_reset_counter"]

decls = []
for n in RESET_DECLS + DRIVE_DECLS + OTHER_DECLS:
    decls += decl(n)
dhr = decl("drive_hard_reset", optional=True)
decls += dhr

pieces = []
pieces += block(r"\s*prevent_reset\s*<=", r".*;\s*(--.*)?$")
pieces += [""]
pieces += block(r"\s*hard_reset_proc\s*:\s*process\b", r"\s*end\s+process\s+hard_reset_proc\s*;")
pieces += [""]
dproc = block(r"\s*drive_hard_reset_proc\s*:\s*process\b", r"\s*end\s+process\s+drive_hard_reset_proc\s*;",
              optional=True)
if bool(dproc) != bool(dhr):
    die("drive_hard_reset_proc and the declaration of drive_hard_reset: only one of them exists")
pieces += dproc + [""]
pieces += block(r"\s*combined_reset_proc\s*:\s*process\b", r"\s*end\s+process\s+combined_reset_proc\s*;")
pieces += [""]

vinst = block(r"\s*vdrives_inst\s*:\s*entity\s+work\.vdrives\b", r"\s*\);\s*--\s*vdrives_inst\s*$")


def actual(formal):
    """the actual of a formal in the port map of vdrives_inst (comments removed)"""
    found = []
    for l in vinst:
        code = l.split("--")[0]
        m = re.match(rf"\s*{formal}\s*=>\s*(.*?)\s*,?\s*$", code)
        if m:
            found.append(m.group(1))
    if len(found) != 1:
        die(f"vdrives_inst: {len(found)} associations of {formal} (expected 1)")
    return found[0]


act_reset = actual("reset_core_i")
act_unmount = actual("unmount_on_reset_i")
act_hard = actual("reset_hard_core_i")

if KIND == "full":
    pieces += block(r"\s*iec_drv_reset_gen\s*:\s*for\b", r"\s*end\s+generate\s+iec_drv_reset_gen\s*;")
    pieces += [""]
    pieces += vinst
    dirty_src = "  -- cache_dirty comes from vdrives_inst"
    vd_out = """
  o_img_mounted      <= iec_img_mounted;
  o_img_readonly     <= iec_img_readonly;
  o_img_size         <= iec_img_size;
  o_img_type         <= iec_img_type;
  o_vdrives_mounted  <= vdrives_mounted;
  o_iec_drives_reset <= iec_drives_reset;
  o_sd_ack           <= iec_sd_ack;
  o_sd_buf_addr      <= iec_sd_buf_addr;
  o_sd_buf_data_in   <= iec_sd_buf_data_in;
  o_sd_buf_wr        <= iec_sd_buf_wr;"""
else:
    dirty_src = "  cache_dirty <= tb_cache_dirty_i;"
    vd_out = """
  c64_qnice_data_o   <= (others => '0');
  o_img_mounted      <= (others => '0');
  o_img_readonly     <= '0';
  o_img_size         <= (others => '0');
  o_img_type         <= (others => '0');
  o_vdrives_mounted  <= (others => '0');
  o_iec_drives_reset <= (others => '0');
  o_sd_ack           <= (others => '0');
  o_sd_buf_addr      <= (others => '0');
  o_sd_buf_data_in   <= (others => '0');
  o_sd_buf_wr        <= '0';"""

dhr_out = "  o_drive_hard_reset <= drive_hard_reset;" if dhr else "  o_drive_hard_reset <= '0';"

text = f"""-- GENERATED by CORE/vhdl/test/tb_drive_reset/gen_tb.py from {MAIN} ({KIND}). Do not edit.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.vdrives_pkg.all;

entity {ENT} is
  generic (
    G_VDNUM : natural := 2
  );
  port (
    clk_main_i           : in  std_logic;
    c64_clk_sd_i         : in  std_logic;
    reset_soft_i         : in  std_logic;
    reset_hard_i         : in  std_logic;
    drive_hard_reset_i   : in  std_logic;
    tb_mode_reset_i      : in  std_logic;
    tb_cart_reset_i      : in  std_logic;
    tb_cart_in_reset_n_i : in  std_logic;
    tb_cache_dirty_i     : in  std_logic_vector(G_VDNUM - 1 downto 0);
    drive_mode_i         : in  std_logic_vector(2 * G_VDNUM - 1 downto 0);
    drive_unmount_i      : in  std_logic_vector(G_VDNUM - 1 downto 0);
    c64_qnice_addr_i     : in  std_logic_vector(27 downto 0);
    c64_qnice_data_i     : in  std_logic_vector(15 downto 0);
    c64_qnice_data_o     : out std_logic_vector(15 downto 0);
    c64_qnice_ce_i       : in  std_logic;
    c64_qnice_we_i       : in  std_logic;
    tb_sd_lba_i          : in  vd_vec_array(G_VDNUM - 1 downto 0)(31 downto 0);
    tb_sd_blk_cnt_i      : in  vd_vec_array(G_VDNUM - 1 downto 0)( 5 downto 0);
    tb_sd_rd_i           : in  vd_std_array(G_VDNUM - 1 downto 0);
    tb_sd_wr_i           : in  vd_std_array(G_VDNUM - 1 downto 0);
    tb_sd_buf_data_out_i : in  vd_vec_array(G_VDNUM - 1 downto 0)(7 downto 0);

    o_reset_core_n       : out std_logic;
    o_reset_core_int_n   : out std_logic;
    o_hard_reset_n       : out std_logic;
    o_hard_rst_counter   : out natural;
    o_drive_hard_reset   : out std_logic;
    o_prevent_reset      : out std_logic;
    o_cache_dirty        : out std_logic_vector(G_VDNUM - 1 downto 0);
    o_reset_core         : out std_logic;
    o_unmount_on_reset   : out std_logic_vector(G_VDNUM - 1 downto 0);
    o_reset_hard_core    : out std_logic;
    o_img_mounted        : out std_logic_vector(G_VDNUM - 1 downto 0);
    o_img_readonly       : out std_logic;
    o_img_size           : out std_logic_vector(31 downto 0);
    o_img_type           : out std_logic_vector(1 downto 0);
    o_vdrives_mounted    : out std_logic_vector(G_VDNUM - 1 downto 0);
    o_iec_drives_reset   : out std_logic_vector(G_VDNUM - 1 downto 0);
    o_sd_ack             : out vd_std_array(G_VDNUM - 1 downto 0);
    o_sd_buf_addr        : out std_logic_vector(13 downto 0);
    o_sd_buf_data_in     : out std_logic_vector(7 downto 0);
    o_sd_buf_wr          : out std_logic
  );
end entity {ENT};

architecture synthesis of {ENT} is

  -- declarations copied from main.vhd
{chr(10).join(decls)}

begin

  -- signals that main.vhd gets from pieces that are not part of this bench
  mode_reset          <= tb_mode_reset_i;
  cart_reset_counter  <= 1 when tb_cart_reset_i = '1' else 0;
  cart_in_reset_n_q   <= tb_cart_in_reset_n_i;
  iec_sd_lba          <= tb_sd_lba_i;
  iec_sd_blk_cnt      <= tb_sd_blk_cnt_i;
  iec_sd_rd           <= tb_sd_rd_i;
  iec_sd_wr           <= tb_sd_wr_i;
  iec_sd_buf_data_out <= tb_sd_buf_data_out_i;
{dirty_src}

  -- observation
  o_reset_core_n      <= reset_core_n;
  o_reset_core_int_n  <= reset_core_int_n;
  o_hard_reset_n      <= hard_reset_n;
  o_hard_rst_counter  <= hard_rst_counter;
{dhr_out}
  o_prevent_reset     <= prevent_reset;
  o_cache_dirty       <= cache_dirty;
  -- the actuals of the three reset inputs of vdrives_inst, copied from its port map
  o_reset_core        <= {act_reset};
  o_unmount_on_reset  <= {act_unmount};
  o_reset_hard_core   <= {act_hard};
{vd_out}

  -- pieces copied from main.vhd
{chr(10).join(pieces)}

end architecture synthesis;
"""
open(OUT, "w").write(text)
print(f"gen_tb.py: {ENT} ({KIND}) from {MAIN}: {len(decls)} declaration lines, "
      f"drive_hard_reset_proc {'yes' if dproc else 'no'}, reset_hard_core_i => {act_hard}")
