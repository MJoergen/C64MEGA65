import sys, os, shutil
W = os.environ["CARTPORT_SIM_WORK"]  # work folder: holds runs/, build/ and a clone of the repository at repo/
v = sys.argv[1]
dst = os.path.join(W, "vic_" + v)
if os.path.exists(dst): shutil.rmtree(dst)
os.makedirs(os.path.join(dst, "CORE/vhdl/test"))
os.makedirs(os.path.join(dst, "M2M"))
shutil.copytree(os.path.join(W, "repo/CORE/vhdl/test/tb_vicdma"), os.path.join(dst, "CORE/vhdl/test/tb_vicdma"))
os.symlink(os.path.join(W, "repo/CORE/C64_MiSTerMEGA65"), os.path.join(dst, "CORE/C64_MiSTerMEGA65"))
os.symlink(os.path.join(W, "repo/M2M/vhdl"), os.path.join(dst, "M2M/vhdl"))
m = open(os.path.join(W, "repo/CORE/vhdl/main.vhd")).read()
if v != "base":
    tick = {"B1": 12, "B2": 11, "B3": 10}[v]
    def sub(old, new):
        global m
        assert m.count(old) == 1, old
        m = m.replace(old, new)
    sub("    elsif c64_exp_port_mode_i(C_SIM_CRT) = '0' and (cart_out_roml_n = '0' or cart_out_romh_n = '0' or core_umax_unmapped = '1') then\n      c64_ram_data <= cart_in_data;\n",
        "    elsif c64_exp_port_mode_i(C_SIM_CRT) = '0' and (cart_out_roml_n = '0' or cart_out_romh_n = '0' or core_umax_unmapped = '1') then\n"
        f"      c64_ram_data <= tb_vic_d_hold when core_umax_romh = '1' and cart_phi_low_cnt <= 15 else cart_in_data; -- [variant {v}]\n")
    sub("  signal   cart_in_d_q       : unsigned( 7 downto 0);\n",
        "  signal   cart_in_d_q       : unsigned( 7 downto 0);\n" f"  signal   tb_vic_d_hold     : unsigned( 7 downto 0) := x\"00\"; -- [variant {v}]\n")
    sub("      cart_in_d_q       <= cart_d_i;\n",
        "      cart_in_d_q       <= cart_d_i;\n" f"      if cart_phi_low_cnt = {tick} then tb_vic_d_hold <= cart_in_d_q; end if; -- [variant {v}]\n")
open(os.path.join(dst, "CORE/vhdl/main.vhd"), "w").write(m)
print("prepared", dst)
