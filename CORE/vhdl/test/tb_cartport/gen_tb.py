#!/usr/bin/env python3
"""Generates the tb_cartport benches (GitHub issue #259) from the real RTL text.

usage: gen_tb.py <main.vhd> <fpga64_sid_iec.vhd> <outdir>

The benches contain the process code of main.vhd and fpga64_sid_iec.vhd as it is
written there, cut out at generation time. The anchors are process labels and
lines of these files; if one disappears, the script stops with an error.

done by sy2002 in 2026 and licensed under GPL v3"""
import re, sys
main_p, sid_p, out = sys.argv[1], sys.argv[2], sys.argv[3]
main = open(main_p).read(); sid = open(sid_p).read()

def between(src, a, b, who):
    try:
        i = src.index(a); j = src.index(b, i) + len(b)
    except ValueError:
        sys.exit(f"anchor not found in {who}: {a[:50]!r} .. {b[:50]!r}")
    return src[i:j]

def process_around(src, needle, who):
    """the process(clk32) ... end process; block that contains needle"""
    k = src.index(needle) if needle in src else sys.exit(f"anchor not found in {who}: {needle!r}")
    i = src.rfind("process(clk32)", 0, k)
    j = src.index("end process;", k) + len("end process;")
    return src[i:j]

def constant(name):
    """the value of a natural constant of main.vhd"""
    m = re.search(r'^\s*constant\s+' + name + r'\s*:\s*natural\s*:=\s*(\d+)\s*;', main, re.M)
    return m.group(1) if m else sys.exit(f"constant not found in main.vhd: {name}")

CONSTS = ("C_CART_BA_RECHARGE_TICKS", "C_CART_DMA_GRACE_RD_CYCLES", "C_CART_DMA_SENSE_TICK", "C_CART_DMA_SENSE_TICKS")
consts = "\n".join(f"  constant {n} : natural := {constant(n)};" for n in CONSTS)

enum   = between(sid, "type sysCycleDef is (", ");", "fpga64_sid_iec.vhd")
pixel  = process_around(sid, "enablePixel <= '1';", "fpga64_sid_iec.vhd")
phi2p  = process_around(sid, "when CYCLE_CPU0 =>", "fpga64_sid_iec.vhd")
grant  = between(sid, "if baLoc = '1' or (cpuWe = '1' and dma_active = '0')", "then", "fpga64_sid_iec.vhd")
shaper = between(main, "  cart_dotclk_shape_proc : process (clk_main_i)", "  end process cart_dotclk_shape_proc;", "main.vhd")
baproc = between(main, "  cart_dma_ba_proc : process (clk_main_i)", "  end process cart_dma_ba_proc;", "main.vhd")
branch = between(main, "        if core_ba = '0' and core_dma_grace = '1' then",
                 "          cart_data_oe_o <= '0'; -- Leave data bus floating\n        end if;\n", "main.vhd")

TB_DOTCLK = r"""library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all;
entity tb_dotclk is end;
architecture sim of tb_dotclk is
  -- verbatim from fpga64_sid_iec.vhd
{ENUM}
  signal clk, clk32, clk_main_i : std_logic := '0';
  signal sysCycle : sysCycleDef := sysCycleDef'low;
  signal enablePixel, phi2 : std_logic := '0';
  signal core_dotclk, core_dotclk_d1, core_dotclk_d2, core_dotclk_d3, cart_dotclk_q : std_logic := '0';
  signal done : boolean := false;
begin
  clk <= not clk after 15.86 ns when not done;
  clk32 <= clk; clk_main_i <= clk; core_dotclk <= enablePixel;
  
  process(clk) begin if rising_edge(clk) then
    if sysCycle = sysCycleDef'high then sysCycle <= sysCycleDef'low; else sysCycle <= sysCycleDef'succ(sysCycle); end if;
  end if; end process;
{PIXEL}{PHI2}{SHAPER}  -- checker: print one full PHI2 cycle after warm-up and verify the claims
  process
    variable hi, n : integer := 0;
    variable prev_cart_dotclk_q, prev_phi : std_logic := '0';
    variable dist_rise, dist_fall : integer := -1;
    variable last_cart_dotclk_q_edge : integer := -100;
    variable t : integer := 0;
  begin
    wait for 64 * 31.72 ns;      -- warm-up: delay line and counters settled
    wait until rising_edge(clk);
    wait until sysCycle = CYCLE_EXT0;
    prev_cart_dotclk_q := cart_dotclk_q; prev_phi := phi2;
    for i in 0 to 63 loop
      wait until rising_edge(clk); wait for 1 ns;
      t := i;
      if cart_dotclk_q /= prev_cart_dotclk_q then last_cart_dotclk_q_edge := t; end if;
      if phi2 = '1' and prev_phi = '0' then dist_rise := t - last_cart_dotclk_q_edge; end if;
      if phi2 = '0' and prev_phi = '1' then dist_fall := t - last_cart_dotclk_q_edge; end if;
      if i < 32 then
        report "tick " & integer'image(i) & " " & sysCycleDef'image(sysCycle) &
               "  core_dotclk=" & std_logic'image(enablePixel) & "  cart_dotclk_q=" & std_logic'image(cart_dotclk_q) &
               "  phi2=" & std_logic'image(phi2);
        if cart_dotclk_q = '1' then hi := hi + 1; end if;
        n := n + 1;
      end if;
      prev_cart_dotclk_q := cart_dotclk_q; prev_phi := phi2;
    end loop;
    report "cart_dotclk_q high ticks per 32-tick cycle: " & integer'image(hi) & " (expect 16)";
    report "ticks from the last cart_dotclk_q edge to the PHI2 rising edge: " & integer'image(dist_rise) & " (expect 1)";
    report "ticks from the last cart_dotclk_q edge to the PHI2 falling edge: " & integer'image(dist_fall) & " (expect 1)";
    assert hi = 16 report "DUTY CYCLE WRONG" severity failure;
    assert dist_rise = 1 and dist_fall = 1 report "PHI2 EDGE CLEARANCE WRONG" severity failure;
    report "ALL CHECKS PASSED";
    done <= true; wait;
  end process;
end;
"""
TB_DMA_BA = r"""library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all;
entity tb_dma_ba is end;
architecture sim of tb_dma_ba is
{ENUM}
  constant C_SIM_CRT : natural := 0;
  -- verbatim values of main.vhd
{CONSTS}
  signal clk_main_i : std_logic := '0';
  signal sysCycle : sysCycleDef := CYCLE_EXT0;
  signal c64_exp_port_mode_i : std_logic_vector(3 downto 0) := "0000";
  signal cart_in_dma_n_q, cart_in_rw_q : std_logic := '1';
  signal cpuWe, ba_dma : std_logic := '0';
  signal dma_grace : std_logic;
  signal rec_rw : std_logic := '1';
  -- the BA/R/W transceiver turns around in more than one tick and less than two (FPGA output delay, the
  -- transceiver's disable time, the line, its propagation delay, the input register's setup): the input register
  -- loaded at the end of the first released tick still gets the FPGA's own last level
  signal ctrl_rel_age : natural range 0 to 3 := 3;
  signal rw_own : std_logic := '1';
  signal cart_in_a_q : unsigned(15 downto 0) := x"5000";
  signal baLoc : std_logic := '1';
  signal dma_active : std_logic := '0';
  signal cpuHasBus : std_logic := '0';
  signal core_dma_cycle, core_ba, core_phi2 : std_logic;
  signal phi2 : std_logic := '0';
  -- unit under test registers (verbatim from main.vhd)
  signal core_ba_q : std_logic := '1';
  signal core_dma_cycle_q : std_logic := '0';
  signal core_dma_last_we : std_logic := '0';
  signal core_dma_last_addr_p1 : unsigned(15 downto 0) := (others => '0');
  signal core_dma_last_valid, core_dma_prev_we, core_dma_prev_valid, core_dma_grace_rd : std_logic := '0';
  signal core_dma_grace_armed, core_dma_grace : std_logic := '0';
  signal core_dma_grace_sw, core_dma_sense_cyc, core_dma_sense_rel, core_dma_sense_dec, core_dma_sense_wr, core_dma_sense_rd : std_logic := '0';
  signal core_dma_grace_cnt : natural range 0 to C_CART_DMA_GRACE_RD_CYCLES - 1 := 0;
  signal cart_ba_recharge, cart_ba_drive_high : std_logic := '0';
  signal cart_ba_recharge_cnt : natural range 0 to C_CART_BA_RECHARGE_TICKS - 1 := 0;
  signal cart_phi_low_cnt : natural range 0 to 31 := 0;
  signal cart_phi2_q : std_logic := '0';
  signal cart_ctrl_oe_o, cart_ba_o, cart_io1_o, cart_io2_o, cart_rw_o, cart_data_oe_o, core_dma_we : std_logic;
  signal done : boolean := false;
  function img(s : std_logic) return string is begin return std_logic'image(s)(2 to 2); end;
begin
  clk_main_i <= not clk_main_i after 15.86 ns when not done;
  core_ba <= baLoc; core_phi2 <= phi2; dma_grace <= core_dma_grace;
  process(clk_main_i) begin if rising_edge(clk_main_i) then
    if sysCycle = sysCycleDef'high then sysCycle <= sysCycleDef'low; else sysCycle <= sysCycleDef'succ(sysCycle); end if;
    case sysCycle is when CYCLE_CPU0 => phi2 <= '1'; when CYCLE_CPUE => phi2 <= '0'; when others => null; end case;
    if sysCycle = sysCycleDef'pred(CYCLE_CPU0) then
      cpuHasBus <= '0';
      {GRANT} cpuHasBus <= '1'; end if;
    end if;
    if sysCycle = sysCycleDef'high then cpuHasBus <= '0'; end if;
    if cart_ctrl_oe_o = '1' then
      cart_in_rw_q <= cart_rw_o; rw_own <= cart_rw_o; ctrl_rel_age <= 0;
    else
      if ctrl_rel_age >= 1 then cart_in_rw_q <= rec_rw; else cart_in_rw_q <= rw_own; end if;
      if ctrl_rel_age < 3 then ctrl_rel_age <= ctrl_rel_age + 1; end if;
    end if;
  end if; end process;
  core_dma_cycle <= '1' when (sysCycle >= CYCLE_CPU0 and sysCycle <= CYCLE_CPUF) and cpuHasBus = '1' and dma_active = '1' else '0';

{BAPROC}

  dma_branch : process (all) begin
    cart_ctrl_oe_o <= '0'; cart_ba_o <= core_ba; cart_io1_o <= '0'; cart_io2_o <= '0'; cart_rw_o <= '0';
    cart_data_oe_o <= cart_in_rw_q; core_dma_we <= not cart_in_rw_q;
    if cart_in_dma_n_q = '0' then
{DMABRANCH}
    end if;
  end process;

  stim : process
    procedure tick(n : natural := 1) is begin for i in 1 to n loop wait until rising_edge(clk_main_i); wait for 1 ns; end loop; end;
    procedure show(tag : string) is begin
      report tag & " " & sysCycleDef'image(sysCycle) & " ba=" & img(core_ba) & " cyc=" & img(core_dma_cycle) &
        " grace=" & img(core_dma_grace) & " gcnt=" & integer'image(core_dma_grace_cnt) & " rd=" & img(core_dma_grace_rd) & " armed=" & img(core_dma_grace_armed) & " lastwe=" & img(core_dma_last_we) & " prevwe=" & img(core_dma_prev_we) & " rech=" & img(cart_ba_recharge) &
        " drvhi=" & img(cart_ba_drive_high) & " cnt=" & integer'image(cart_ba_recharge_cnt) & " baq=" & img(core_ba_q) & " plc=" & integer'image(cart_phi_low_cnt) & " | oe=" & img(cart_ctrl_oe_o) & " BA=" & img(cart_ba_o) &
        " RW=" & img(cart_rw_o) & " doe=" & img(cart_data_oe_o) & " we=" & img(core_dma_we) &
        " | sw=" & img(core_dma_grace_sw) & " scyc=" & img(core_dma_sense_cyc) & " srel=" & img(core_dma_sense_rel) & " sdec=" & img(core_dma_sense_dec) & " swr=" & img(core_dma_sense_wr) & " srd=" & img(core_dma_sense_rd);
    end;
    -- one whole cycle, tick 0 (CYCLE_EXT0) to tick 31 (CYCLE_CPUF), as strings of '0'/'1' per tick:
    -- transceiver driven by the FPGA, BA and R/W as the FPGA would drive them, data bus driven, RAM write enable
    subtype t_pat is string(1 to 32);
    variable p_oe, p_ba, p_rw, p_doe, p_we : t_pat;
    procedure scan(tag : string) is begin
      wait until sysCycle = CYCLE_EXT0; wait for 1 ns;
      for i in 1 to 32 loop
        p_oe(i) := img(cart_ctrl_oe_o)(2); p_ba(i) := img(cart_ba_o)(2); p_rw(i) := img(cart_rw_o)(2);
        p_doe(i) := img(cart_data_oe_o)(2); p_we(i) := img(core_dma_we)(2);
        if i < 32 then wait until rising_edge(clk_main_i); wait for 1 ns; end if;
      end loop;
      report tag & " tick 01234567890123456789012345678901";
      report tag & " oe   " & p_oe; report tag & " BA   " & p_ba; report tag & " RW   " & p_rw;
      report tag & " doe  " & p_doe; report tag & " we   " & p_we;
    end;
    procedure goto_cycle(c : sysCycleDef) is begin wait until sysCycle = c; wait for 1 ns; end;
    variable errs : natural := 0;
    variable n_hi, n_lag : natural := 0;
    variable lt : natural := 1;
    -- a pattern of one cycle: character a in ticks 0 .. k - 1, b in ticks k .. 31
    function pat(k : natural; a, b : character) return t_pat is
      variable r : t_pat;
    begin
      for i in 1 to 32 loop if i - 1 < k then r(i) := a; else r(i) := b; end if; end loop;
      return r;
    end;
    procedure chk(cond : boolean; msg : string) is begin if not cond then errs := errs + 1; report "FAIL: " & msg severity error; end if; end;
  begin
    wait for 100 ns;
    -- ===== S1: fetch (cartridge writes), badline BA fall at EXT1, 40-cycle stall, badline rise at EXT1 =====
    cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '0'; cart_in_a_q <= x"5010"; tick(2);
    goto_cycle(CYCLE_CPUF); chk(core_dma_cycle = '1', "S1 served write cycle before the stall");
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; cart_in_a_q <= x"5011";
    goto_cycle(CYCLE_EXT2); show("S1 EXT2");
    chk(core_dma_grace = '1' and core_dma_grace_armed = '0', "S1 grace set and disarmed by EXT2");
    goto_cycle(CYCLE_CPU0); show("S1 CPU0");
    chk(cpuHasBus = '1' and core_dma_cycle = '1', "S1 grace cycle granted");
    chk(cart_ctrl_oe_o = '1' and cart_ba_o = '0' and cart_rw_o = '0' and cart_data_oe_o = '0' and core_dma_we = '1', "S1 grace cycle: BA=0 RW=0, write enabled");
    goto_cycle(CYCLE_CPUF); chk(core_dma_we = '1', "S1 grace write enabled at CPUF (final sample)");
    goto_cycle(CYCLE_EXT1); show("S1 EXT1 next");
    chk(core_dma_grace = '0' and core_dma_last_we = '1' and core_dma_grace_armed = '0', "S1 grace cleared, last_we kept, not re-armed");
    goto_cycle(CYCLE_CPU0); chk(core_dma_cycle = '0' and cart_rw_o = '1' and core_dma_we = '0', "S1 stall: RW=1, no write");
    for i in 1 to 40 loop goto_cycle(CYCLE_EXT0); end loop;
    baLoc <= '1';                                  -- badline rise at EXT1 (register), VIC half
    goto_cycle(CYCLE_EXT1); show("S1 rise EXT1 (tick 1)");
    chk(cart_ba_drive_high = '1' and cart_ctrl_oe_o = '1' and cart_ba_o = '1' and cart_rw_o = '1' and core_dma_we = '0', "S1 immediate recharge from tick 1: BA driven high, RW fail-safe high, no RAM write");
    goto_cycle(CYCLE_DMA0); show("S1 rise DMA0 (tick 4)");
    chk(cart_ba_drive_high = '1' and cart_ba_recharge = '1' and cart_ba_o = '1', "S1 fourth drive tick (DMA0) still driving");
    goto_cycle(CYCLE_DMA1); show("S1 rise DMA1 (tick 5)");
    chk(cart_ba_recharge = '0' and cart_ba_drive_high = '1' and cart_ctrl_oe_o = '0' and cart_ba_o = '1', "S1 tick 5: recharge off, drive_high still set, transceiver input, BA mux = 1 (glitch-free)");
    goto_cycle(CYCLE_DMA2); chk(cart_ba_drive_high = '0', "S1 tick 6: drive_high cleared one tick after recharge");
    goto_cycle(CYCLE_CPU0); show("S1 resume CPU0");
    chk(core_dma_cycle = '1' and cart_ctrl_oe_o = '0' and core_dma_we = '1', "S1 resume cycle served, cartridge write accepted from CPU0");
    goto_cycle(CYCLE_CPUF); chk(core_dma_grace_armed = '1', "S1 served write re-arms the grace");
    -- ===== S2: stash/verify (reads), badline fall -> grace read (the REC repeats this read); rise -> immediate recharge with RW=1 =====
    rec_rw <= '1'; goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_EXT0); baLoc <= '0';
    goto_cycle(CYCLE_CPU3); show("S2 stall CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_cycle = '1' and cart_ctrl_oe_o = '1' and cart_ba_o = '0' and cart_rw_o = '1' and cart_data_oe_o = '1' and core_dma_we = '0', "S2 read, read, then stall: grace read, BA low, RW high, read data driven, no RAM write");
    goto_cycle(CYCLE_EXT1); chk(core_dma_grace = '1' and core_dma_grace_cnt = 1 and core_dma_grace_armed = '0', "S2 grace continues after the first served grace read (count 1), not re-armed");
    goto_cycle(CYCLE_CPU3); show("S2 second stall cycle CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_cycle = '1' and cart_ctrl_oe_o = '1' and cart_ba_o = '0' and cart_rw_o = '1' and cart_data_oe_o = '1' and core_dma_we = '0', "S2 second BA-low cycle: grace read served, data driven, BA low, RW high, no RAM write");
    goto_cycle(CYCLE_EXT1); chk(core_dma_grace = '1' and core_dma_grace_cnt = 2, "S2 grace continues after the second served grace read (count 2)");
    goto_cycle(CYCLE_CPU3); show("S2 third stall cycle CPU3");
    chk(core_dma_grace = '1' and core_dma_cycle = '1' and cart_ba_o = '0' and cart_rw_o = '1' and cart_data_oe_o = '1' and core_dma_we = '0', "S2 third BA-low cycle: grace read served, data driven");
    goto_cycle(CYCLE_EXT1); chk(core_dma_grace = '0' and core_dma_grace_armed = '0' and core_dma_last_we = '0', "S2 grace ends after C_CART_DMA_GRACE_RD_CYCLES served reads, not re-armed, history = read");
    goto_cycle(CYCLE_CPU3); show("S2 fourth stall cycle CPU3");
    chk(core_dma_grace = '0' and core_dma_cycle = '0' and cart_data_oe_o = '0' and cart_rw_o = '1' and core_dma_we = '0', "S2 fourth BA-low cycle (VIC owns the bus): data floating, RW high, no write");
    for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_EXT2); show("S2 rise EXT2");
    chk(cart_ba_drive_high = '1' and cart_ba_o = '1' and cart_rw_o = '1' and core_dma_we = '0', "S2 recharge with RW=1 (last was read)");
    goto_cycle(CYCLE_CPU2); chk(cart_ctrl_oe_o = '0' and cart_data_oe_o = '1' and core_dma_we = '0', "S2 served read cycle: FPGA drives read data");
    -- ===== S3: fetch, sprite BA fall at the VIC3->CPU0 edge (cycle already granted) =====
    rec_rw <= '0'; cart_in_a_q <= x"6000"; goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_CPU0); baLoc <= '0'; cart_in_a_q <= x"6001"; wait for 1 ns; show("S3 CPU0");
    chk(core_dma_cycle = '1', "S3 BA fall at the grant edge ($D011 corner case): cycle already granted");
    goto_cycle(CYCLE_CPU1); show("S3 CPU1");
    chk(core_dma_grace = '1' and cart_rw_o = '0' and core_dma_we = '1', "S3 grace active from CPU1, write served");
    goto_cycle(CYCLE_CPUF); chk(core_dma_we = '1', "S3 write enabled at CPUF");
    goto_cycle(CYCLE_EXT1); chk(core_dma_grace = '0', "S3 grace cleared");
    -- sprite stall of 3 cycles, rise at the VIC3->CPU0 edge: hold low, recharge in the next served cycle
    for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop;
    goto_cycle(CYCLE_CPU0); baLoc <= '1'; wait for 1 ns; show("S3 sprite rise CPU0");
    chk(core_dma_cycle = '0' and cart_ctrl_oe_o = '1' and cart_ba_o = '0', "S3 sprite rise: unserved cycle, BA held low");
    goto_cycle(CYCLE_CPUF); chk(cart_ba_o = '0' and cart_ba_drive_high = '0', "S3 still held low at CPUF of the unserved cycle");
    goto_cycle(CYCLE_CPU0); show("S3 next CPU0"); chk(core_dma_cycle = '1' and cart_ba_o = '0', "S3 served cycle CPU0: still low (drive starts next tick)");
    goto_cycle(CYCLE_CPU1); chk(cart_ba_drive_high = '1' and cart_ba_o = '1' and cart_rw_o = '1', "S3 CPU1: BA driven high, RW fail-safe high");
    goto_cycle(CYCLE_CPU6); show("S3 CPU6"); chk(cart_ctrl_oe_o = '0', "S3 CPU6: input mode");
    goto_cycle(CYCLE_CPU8); chk(cart_ctrl_oe_o = '0' and core_dma_we = '1', "S3 CPU8: the cartridge's R/W is through the transceiver, write served");
    goto_cycle(CYCLE_CPUC); chk(core_dma_we = '1', "S3 write enabled in the RAM write tick");
    -- ===== S4: second BA fall without a served write in between -> no grace =====
    goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_EXT0); baLoc <= '0'; cart_in_a_q <= x"6002";       -- fall 1: grace (armed by the served write)
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '1' and core_dma_we = '1', "S4 first fall: grace write");
    goto_cycle(CYCLE_EXT0); goto_cycle(CYCLE_EXT0); baLoc <= '1';                                -- rise (VIC half)
    goto_cycle(CYCLE_EXT7); baLoc <= '0';                                                        -- fall again before any served cycle
    goto_cycle(CYCLE_CPU3); show("S4 second fall CPU3");
    chk(core_dma_grace = '0' and core_dma_we = '0', "S4 second fall without a served write: no grace, no write");
    -- ===== S4b: idle cartridge leaves the previous address on the bus -> grace granted, no write =====
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_CPU6); cart_in_a_q <= x"6010"; goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF);  -- served writes at 6010
    goto_cycle(CYCLE_EXT0); baLoc <= '0';                                                          -- bus keeps 6010 (bus-hold)
    goto_cycle(CYCLE_CPU3); show("S4b CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '0' and core_dma_we = '0' and cart_rw_o = '0', "S4b same address as the last write: no RAM write");
    -- ===== S7: swap (read then write of the same byte), BA falls after the write half: the REC reads the next byte in the first BA-low cycle and holds that read through the AEC window =====
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_CPU6); rec_rw <= '1'; cart_in_a_q <= x"7000"; goto_cycle(CYCLE_CPUF);         -- read  C64[7000]
    goto_cycle(CYCLE_CPU0); rec_rw <= '0';                     goto_cycle(CYCLE_CPUF);              -- write C64[7000]
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"7001";                    -- REC reads C64[7001] in the first BA-low cycle
    goto_cycle(CYCLE_CPU3); show("S7 CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_grace_sw = '1' and core_dma_cycle = '1' and cart_ctrl_oe_o = '1' and cart_ba_o = '0' and cart_rw_o = '1' and cart_data_oe_o = '1' and core_dma_we = '0', "S7 swap: first BA-low cycle served as a read, BA low, RW high, data driven, no RAM write");
    goto_cycle(CYCLE_CPUF); chk(cart_ctrl_oe_o = '1' and cart_data_oe_o = '1' and core_dma_sense_cyc = '0' and core_dma_grace_cnt = 0, "S7 first BA-low cycle: transceiver and data driven to its end");
    -- second BA-low cycle: the REC holds its read (R/W stays high); the FPGA lets go of the transceiver in ticks 23 and 24 and has R/W in tick 25
    scan("S7 second BA-low cycle (held read)");
    chk(p_oe  = "11111111111111111111111001111111", "S7 second cycle: transceiver released in ticks 23 and 24 and in no other tick");
    chk(p_ba  = "00000000000000000000000000000000", "S7 second cycle: BA low whenever driven");
    chk(p_rw  = "11111111111111111111111111111111", "S7 second cycle: RW high (held read)");
    chk(p_doe = "10000000000000000000000000111111", "S7 second cycle: data bus left to the cartridge until R/W is known (tick 26), then read data driven");
    chk(p_we  = "00000000000000000000000000000000", "S7 second cycle: no RAM write");
    chk(core_dma_grace = '1' and core_dma_grace_cnt = 1 and core_dma_cycle = '1' and core_dma_sense_cyc = '1' and core_dma_sense_rd = '1' and core_dma_sense_wr = '0' and core_dma_last_we = '1' and core_dma_grace_armed = '0', "S7 second cycle: served, held read found, history untouched, not re-armed");
    -- third BA-low cycle: served as a read from its start
    scan("S7 third BA-low cycle");
    chk(p_oe = "11111111111111111111111111111111" and p_ba = "00000000000000000000000000000000" and p_rw = "11111111111111111111111111111111", "S7 third cycle: transceiver driven throughout, BA low, RW high");
    chk(p_doe = "11111111111111111111111111111111" and p_we = "00000000000000000000000000000000", "S7 third cycle: read data driven throughout, no RAM write");
    chk(core_dma_grace = '1' and core_dma_grace_cnt = 2 and core_dma_cycle = '1' and core_dma_sense_cyc = '0' and core_dma_sense_rel = '0' and core_dma_sense_dec = '0', "S7 third cycle: served (count 2), no sense cycle, its flags cleared");
    goto_cycle(CYCLE_EXT1); chk(core_dma_grace = '0' and core_dma_last_we = '0' and core_dma_prev_we = '1' and core_dma_grace_armed = '0', "S7 swap: grace ends after C_CART_DMA_GRACE_RD_CYCLES served reads, history = read after write, not re-armed");
    goto_cycle(CYCLE_CPU3); show("S7 fourth stall cycle CPU3");
    chk(core_dma_grace = '0' and core_dma_cycle = '0' and cart_data_oe_o = '0' and cart_rw_o = '1' and core_dma_we = '0', "S7 fourth BA-low cycle (VIC owns the bus): not served, data floating, RW high");
    for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_CPU6); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);                                 -- write C64[7001] after the stall
    chk(core_dma_cycle = '1' and core_dma_we = '1', "S7 swap: the write after the stall is served");
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"7002";
    goto_cycle(CYCLE_CPU3); show("S7b CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and cart_data_oe_o = '1', "S7b swap continues: next stall is again a grace read");
    -- ===== S7c: swap, BA falls after the read half (the write of the same byte would follow) -> no grace, data floating =====
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_CPU6); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);                                 -- write C64[7002] after the stall
    goto_cycle(CYCLE_CPU0); rec_rw <= '1'; cart_in_a_q <= x"7003"; goto_cycle(CYCLE_CPUF);         -- read  C64[7003]
    goto_cycle(CYCLE_EXT0); baLoc <= '0';
    goto_cycle(CYCLE_CPU3); show("S7c CPU3");
    chk(core_dma_grace = '0' and core_dma_cycle = '0' and cart_data_oe_o = '0' and cart_rw_o = '1' and core_dma_we = '0', "S7c swap read after a write, then stall: no grace, data floating, RW high");
    -- ===== S5: implausible address in a grace cycle -> no write =====
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_CPU6); rec_rw <= '0'; cart_in_a_q <= x"6003"; goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; cart_in_a_q <= x"F00D";
    goto_cycle(CYCLE_CPU3); show("S5 CPU3");
    chk(core_dma_grace = '1' and core_dma_we = '0', "S5 grace granted but implausible address: no write");
    -- ===== S6: /DMA released during a stall clears everything =====
    cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2); show("S6");
    chk(core_dma_grace = '0' and core_dma_grace_rd = '0' and core_dma_grace_armed = '0' and cart_ba_recharge = '1' and cart_ba_drive_high = core_ba and cart_ba_recharge_cnt = 0 and core_dma_last_we = '0' and core_dma_last_valid = '0' and core_dma_prev_valid = '0' and core_dma_grace_cnt = 0 and core_dma_grace_sw = '0' and core_dma_sense_cyc = '0' and core_dma_sense_rel = '0' and core_dma_sense_dec = '0' and core_dma_sense_wr = '0' and core_dma_sense_rd = '0', "S6 all state cleared when /DMA goes high, the recharge primed with BA's level");
    baLoc <= '1';
    -- ===== S8: the very first served cycle of a session is a read, then BA falls -> grace read =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"8000"; tick(2);
    goto_cycle(CYCLE_CPUF); chk(core_dma_cycle = '1' and core_dma_prev_valid = '0', "S8 first served read, no history");
    goto_cycle(CYCLE_EXT0); baLoc <= '0';
    goto_cycle(CYCLE_CPU3); show("S8 CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and cart_data_oe_o = '1' and cart_rw_o = '1' and core_dma_we = '0', "S8 first read then stall: grace read, data driven");
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '1' and core_dma_cycle = '1' and cart_data_oe_o = '1', "S8 second BA-low cycle served as a read");
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '1' and core_dma_cycle = '1' and cart_data_oe_o = '1', "S8 third BA-low cycle served as a read");
    goto_cycle(CYCLE_CPU3); show("S8 fourth CPU3"); chk(core_dma_grace = '0' and core_dma_cycle = '0' and cart_data_oe_o = '0', "S8 fourth BA-low cycle: not served, data floating");
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    -- ===== S9: BA rises after two BA-low cycles while a read grace is running (a VIC stall never does this; a DMA write to $D011 could) =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"9000"; tick(2);
    goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF); chk(core_dma_cycle = '1', "S9 served reads");
    goto_cycle(CYCLE_EXT0); baLoc <= '0';
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and cart_data_oe_o = '1', "S9 first BA-low cycle: grace read");
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '1' and core_dma_grace_cnt = 1 and cart_data_oe_o = '1', "S9 second BA-low cycle: grace read");
    goto_cycle(CYCLE_EXT0); baLoc <= '1';
    goto_cycle(CYCLE_EXT2); show("S9 rise EXT2");
    chk(core_dma_grace = '0' and core_dma_last_we = '0' and cart_ba_drive_high = '1' and cart_ba_o = '1' and cart_rw_o = '1' and core_dma_we = '0', "S9 BA rose: grace ended early, history = read, recharge with RW=1");
    goto_cycle(CYCLE_CPU2); chk(core_dma_cycle = '1' and core_dma_grace = '0' and cart_ctrl_oe_o = '0' and cart_data_oe_o = '1' and core_dma_we = '0', "S9 resume cycle served normally as a read");
    goto_cycle(CYCLE_CPUF); chk(core_dma_grace_armed = '1' and core_dma_grace_cnt = 0, "S9 served read re-arms the grace");
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    -- ===== S10: swap whose LAST read falls into the first BA-low cycle, right after a write: the REC does not hold it, it writes the byte in the second BA-low cycle and ends (VICE testprogs REU/reutiming2 f3/f4/g3, real C64s) =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"A000"; tick(2);
    goto_cycle(CYCLE_CPUF);                                                                         -- read  C64[A000]
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);                                  -- write C64[A000]
    chk(core_dma_cycle = '1' and core_dma_we = '1', "S10 swap: write served");
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"A001";                    -- the last read, C64[A001], in the first BA-low cycle
    goto_cycle(CYCLE_CPU3); show("S10 CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_grace_sw = '1' and core_dma_cycle = '1' and cart_ba_o = '0' and cart_rw_o = '1' and cart_data_oe_o = '1' and core_dma_we = '0', "S10 first BA-low cycle: the last read is served, data driven");
    goto_cycle(CYCLE_CPUF);
    rec_rw <= transport '0' after 18 * 31.72 ns;                                                    -- the REC pulls R/W low when PHI2 rises (tick 17) in the second BA-low cycle
    scan("S10 second BA-low cycle (last write)");
    chk(p_oe  = "11111111111111111111111001111111", "S10 second cycle: transceiver released in ticks 23 and 24 and in no other tick");
    chk(p_ba  = "00000000000000000000000000000000", "S10 second cycle: BA low whenever driven");
    chk(p_rw  = "11111111111111111111111110000000", "S10 second cycle: RW driven low like the cartridge from tick 25");
    chk(p_doe = "10000000000000000000000000000000", "S10 second cycle: the FPGA keeps off the data bus (the cartridge's write data)");
    chk(p_we  = "00000000000000000000000001111111", "S10 second cycle: RAM write enabled from tick 25 (the RAM is written in tick 28)");
    chk(core_dma_grace = '1' and core_dma_cycle = '1' and core_dma_sense_wr = '1' and core_dma_sense_rd = '0', "S10 second cycle: served, write found");
    rec_rw <= transport '1' after 5 * 31.72 ns;                                                     -- the REC lets go of R/W early in the next cycle
    scan("S10 third BA-low cycle (the transfer is over)");
    chk(p_oe = "11111111111111111111111111111111" and p_ba = "00000000000000000000000000000000", "S10 third cycle: transceiver driven, BA low");
    chk(p_rw = "01111111111111111111111111111111" and p_we = "10000000000000000000000000000000" and p_doe = "00000000000000000000000000000000", "S10 third cycle: stall, RW high, no RAM write, data floating");
    chk(core_dma_grace = '0' and core_dma_cycle = '0' and core_dma_sense_cyc = '0' and core_dma_sense_rel = '0', "S10 third cycle: not served, the grace ended with the write");
    chk(core_dma_last_we = '1' and core_dma_prev_we = '0' and core_dma_prev_valid = '1' and core_dma_grace_armed = '0', "S10 history = write after read, not re-armed");
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '1'; dma_active <= '0'; baLoc <= '1'; tick(2);
    chk(core_dma_grace_sw = '0' and core_dma_sense_wr = '0' and core_dma_sense_rd = '0' and core_dma_last_we = '0', "S10 /DMA high clears the sense state");
    -- ===== S11: stash or verify (read, read, then the stall): three grace reads, R/W is never sensed =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"B000"; tick(2);
    goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_EXT0); baLoc <= '0';
    goto_cycle(CYCLE_CPUF); chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_grace_sw = '0', "S11 read grace, not a swap");
    scan("S11 second BA-low cycle of a stash");
    chk(p_oe = "11111111111111111111111111111111" and p_ba = "00000000000000000000000000000000" and p_rw = "11111111111111111111111111111111" and p_doe = "11111111111111111111111111111111" and p_we = "00000000000000000000000000000000", "S11 second cycle: transceiver and read data driven throughout, no sensing");
    chk(core_dma_sense_cyc = '0' and core_dma_sense_rel = '0' and core_dma_sense_wr = '0' and core_dma_sense_rd = '0', "S11 no sense state");
    for i in 1 to 4 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    -- ===== S12: fetch (write, write, then the stall): one grace write, the second BA-low cycle is not served and R/W is not sensed =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '0'; cart_in_a_q <= x"C000"; tick(2);
    goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPU0); cart_in_a_q <= x"C001"; goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; cart_in_a_q <= x"C002";
    goto_cycle(CYCLE_CPUF); chk(core_dma_grace = '1' and core_dma_grace_rd = '0' and core_dma_grace_sw = '0' and core_dma_we = '1', "S12 write grace, not a swap");
    scan("S12 second BA-low cycle of a fetch");
    chk(p_oe = "11111111111111111111111111111111" and p_ba = "00000000000000000000000000000000" and p_rw = "01111111111111111111111111111111" and p_doe = "00000000000000000000000000000000" and p_we = "10000000000000000000000000000000", "S12 second cycle: stall, no sensing, no write");
    chk(core_dma_grace = '0' and core_dma_cycle = '0' and core_dma_sense_cyc = '0', "S12 second cycle not served");
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; rec_rw <= '1'; tick(2);
    -- ===== S13: /DMA released while the transceiver is released for sensing: everything cleared =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"D000"; tick(2);
    goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"D001";
    goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPU8); show("S13 tick 24");
    chk(core_dma_sense_cyc = '1' and core_dma_sense_rel = '1' and cart_ctrl_oe_o = '0', "S13 sensing in tick 24");
    cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2); show("S13 released");
    chk(core_dma_grace = '0' and core_dma_grace_sw = '0' and core_dma_sense_cyc = '0' and core_dma_sense_rel = '0' and core_dma_sense_dec = '0' and core_dma_sense_wr = '0' and core_dma_sense_rd = '0', "S13 all sense state cleared when /DMA goes high");
    baLoc <= '1'; tick(2);
    -- ... and released after R/W was read, with the transceiver driven again
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"D100"; tick(2);
    goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"D101";
    goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPUB); show("S13 tick 27");
    chk(core_dma_sense_cyc = '1' and core_dma_sense_rel = '0' and core_dma_sense_dec = '1' and core_dma_sense_rd = '1' and cart_ctrl_oe_o = '1', "S13 R/W read as high, transceiver driven again in tick 27");
    cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    chk(core_dma_grace = '0' and core_dma_grace_sw = '0' and core_dma_sense_cyc = '0' and core_dma_sense_rel = '0' and core_dma_sense_dec = '0' and core_dma_sense_wr = '0' and core_dma_sense_rd = '0', "S13 all sense state cleared when /DMA goes high after the decision");
    baLoc <= '1'; tick(2);
    -- ===== S14: a cartridge takes the bus with BA high: the transceiver is handed over at its inactive levels (a real C64 drives /IO1 and /IO2 at all times) =====
    goto_cycle(CYCLE_EXT0); chk(cart_ba_recharge = '1' and cart_ba_drive_high = '1' and cart_ba_recharge_cnt = 0, "S14 no cartridge on the bus: recharge primed, BA high");
    goto_cycle(CYCLE_EXT1); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"5000"; wait for 1 ns; show("S14 first DMA tick");
    for i in 1 to C_CART_BA_RECHARGE_TICKS loop
      chk(cart_ctrl_oe_o = '1' and cart_ba_o = '1' and cart_io1_o = '1' and cart_io2_o = '1' and cart_rw_o = '1' and core_dma_we = '0' and cart_data_oe_o = '0', "S14 DMA tick " & integer'image(i) & ": BA, R/W, /IO1 and /IO2 driven high, no RAM write, data bus released");
      tick;
    end loop;
    show("S14 fifth DMA tick");
    chk(cart_ctrl_oe_o = '0' and cart_ba_recharge = '0', "S14 after C_CART_BA_RECHARGE_TICKS: transceiver released");
    goto_cycle(CYCLE_CPU3); chk(core_dma_cycle = '1' and cart_ctrl_oe_o = '0' and cart_data_oe_o = '1' and core_dma_we = '0', "S14 the first access, a read in the same cycle, is served");
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    -- ===== S15: a cartridge takes the bus while BA is low: BA stays low, and the stall ends with the usual recharge =====
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; goto_cycle(CYCLE_EXT4);
    chk(cart_ba_recharge = '1' and cart_ba_drive_high = '0', "S15 no cartridge on the bus, BA low: primed with BA low");
    cart_in_dma_n_q <= '0'; dma_active <= '1'; wait for 1 ns;
    for i in 1 to 6 loop
      chk(cart_ctrl_oe_o = '1' and cart_ba_o = '0' and cart_io1_o = '1' and cart_io2_o = '1' and cart_rw_o = '1' and core_dma_we = '0', "S15 DMA tick " & integer'image(i) & ": BA driven low, R/W, /IO1 and /IO2 high");
      tick;
    end loop;
    for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_EXT2); chk(cart_ba_drive_high = '1' and cart_ba_o = '1' and cart_ctrl_oe_o = '1', "S15 BA rises: recharge as after every stall");
    goto_cycle(CYCLE_CPU3); chk(cart_ctrl_oe_o = '0' and core_dma_cycle = '1', "S15 first access after the stall served, transceiver released");
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    -- ===== S16: the geometry of the reference data (reutiming2 g3, g4): a stall with a held read, ONE cycle with BA high in which the swap writes, then the next stall with the last read in its first cycle =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"E000"; tick(2);
    goto_cycle(CYCLE_CPUF);                                                                         -- read  C64[E000]
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);                                  -- write C64[E000]
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"E001";                    -- first stall (five cycles): C64[E001] read in its first cycle and held
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '1' and core_dma_grace_sw = '1' and cart_data_oe_o = '1', "S16 first stall: swap grace");
    for i in 1 to 5 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; rec_rw <= '0';             -- BA high for one cycle: the REC writes C64[E001]
    goto_cycle(CYCLE_CPU3); show("S16 the cycle with BA high");
    goto_cycle(CYCLE_CPUC); chk(core_dma_cycle = '1' and cart_ctrl_oe_o = '0' and core_dma_we = '1' and cart_data_oe_o = '0', "S16 the write between the stalls is served (RAM write tick)");
    goto_cycle(CYCLE_CPUF); chk(core_dma_last_we = '1' and core_dma_prev_we = '0' and core_dma_prev_valid = '1' and core_dma_grace_armed = '1', "S16 history = write after read, grace armed");
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"E002";                    -- second stall: the LAST read, C64[E002], in its first cycle
    goto_cycle(CYCLE_CPU3); show("S16 second stall CPU3");
    chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_grace_sw = '1' and core_dma_cycle = '1' and cart_data_oe_o = '1' and cart_rw_o = '1', "S16 second stall: the last read is served");
    goto_cycle(CYCLE_CPUF);
    rec_rw <= transport '0' after 18 * 31.72 ns;
    scan("S16 second BA-low cycle of the second stall (last write)");
    chk(p_oe = "11111111111111111111111001111111" and p_ba = "00000000000000000000000000000000", "S16 transceiver released in ticks 23 and 24 only, BA low");
    chk(p_rw = "11111111111111111111111110000000" and p_doe = "10000000000000000000000000000000" and p_we = "00000000000000000000000001111111", "S16 the last write is served: RW low and RAM write enabled from tick 25, data bus left to the cartridge");
    rec_rw <= transport '1' after 5 * 31.72 ns;
    scan("S16 third BA-low cycle of the second stall");
    chk(core_dma_grace = '0' and core_dma_cycle = '0' and p_doe = "00000000000000000000000000000000", "S16 the grace ended with the write");
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '1'; dma_active <= '0'; baLoc <= '1'; tick(2);
    -- ===== S17: a swap's write that had to wait: when BA is back the REC reads the byte again, and when BA falls right after that read it waits again (reutiming2 g3, swaps 0 and 1): three grace reads, R/W is not sensed =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"F000"; tick(2);
    goto_cycle(CYCLE_CPUF);                                                                         -- read  C64[F000]
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);                                  -- write C64[F000]
    goto_cycle(CYCLE_CPU0); rec_rw <= '1'; cart_in_a_q <= x"F001"; goto_cycle(CYCLE_CPUF);          -- read  C64[F001]
    goto_cycle(CYCLE_EXT0); baLoc <= '0';                                                           -- first stall: the write of C64[F001] waits
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '0' and core_dma_cycle = '0' and cart_data_oe_o = '0' and core_dma_we = '0', "S17 stall after a swap's read: no grace");
    for i in 1 to 5 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';                            -- BA high for one cycle: the REC reads C64[F001] again
    goto_cycle(CYCLE_CPUF); chk(core_dma_cycle = '1' and core_dma_we = '0' and cart_data_oe_o = '1' and core_dma_last_we = '0' and core_dma_prev_we = '0' and core_dma_grace_armed = '1', "S17 the repeated read is served, history = read after read");
    goto_cycle(CYCLE_EXT0); baLoc <= '0';                                                           -- second stall right after it
    goto_cycle(CYCLE_CPUF); chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_grace_sw = '0', "S17 second stall: a read grace, not a swap's");
    scan("S17 second BA-low cycle after a repeated read");
    chk(p_oe = "11111111111111111111111111111111" and p_ba = "00000000000000000000000000000000" and p_rw = "11111111111111111111111111111111" and p_doe = "11111111111111111111111111111111" and p_we = "00000000000000000000000000000000", "S17 second cycle: transceiver and read data driven throughout, R/W is not sensed");
    chk(core_dma_sense_cyc = '0' and core_dma_sense_wr = '0' and core_dma_sense_rd = '0', "S17 no sense state");
    for i in 1 to 4 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
    goto_cycle(CYCLE_CPUF); chk(core_dma_cycle = '1' and core_dma_we = '0', "S17 after the stall the REC reads once more, served");
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF); chk(core_dma_cycle = '1' and core_dma_we = '1', "S17 ... and writes, served");
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '1'; dma_active <= '0'; rec_rw <= '1'; tick(2);
    -- ===== S18: a cartridge that keeps /DMA low after a write found in the second BA-low cycle: the next read grace has its three cycles and is not sensed =====
    goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; rec_rw <= '1'; cart_in_a_q <= x"A100"; tick(2);
    goto_cycle(CYCLE_CPUF);                                                                         -- read
    goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);                                  -- write
    goto_cycle(CYCLE_EXT0); baLoc <= '0'; rec_rw <= '1'; cart_in_a_q <= x"A101";                    -- read in the first BA-low cycle
    goto_cycle(CYCLE_CPUF); rec_rw <= transport '0' after 18 * 31.72 ns;                            -- write in the second
    for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop; rec_rw <= '1';
    goto_cycle(CYCLE_CPU3); chk(core_dma_grace = '0' and core_dma_sense_wr = '1', "S18 the grace ended with the write found");
    chk(core_dma_sense_cyc = '0' and core_dma_sense_rel = '0' and core_dma_sense_dec = '0', "S18 the flags of the sensed cycle are cleared after the grace, /DMA still low");
    for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';                            -- the stall ends, /DMA stays low
    goto_cycle(CYCLE_CPU0); cart_in_a_q <= x"A200"; goto_cycle(CYCLE_CPUF);                         -- read, read (BA high)
    goto_cycle(CYCLE_CPU0); cart_in_a_q <= x"A201"; goto_cycle(CYCLE_CPUF);
    chk(core_dma_cycle = '1' and core_dma_last_we = '0' and core_dma_prev_we = '0' and core_dma_grace_armed = '1', "S18 two served reads, grace armed");
    goto_cycle(CYCLE_EXT0); baLoc <= '0';                                                           -- next stall
    goto_cycle(CYCLE_CPUF); chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_grace_sw = '0' and core_dma_sense_wr = '0', "S18 read grace, the earlier write forgotten");
    scan("S18 second BA-low cycle of the next read grace");
    chk(p_oe = "11111111111111111111111111111111" and p_ba = "00000000000000000000000000000000" and p_rw = "11111111111111111111111111111111" and p_doe = "11111111111111111111111111111111" and p_we = "00000000000000000000000000000000", "S18 second cycle: served as a read throughout");
    chk(core_dma_grace = '1' and core_dma_grace_cnt = 1 and core_dma_cycle = '1', "S18 second cycle served (count 1)");
    scan("S18 third BA-low cycle of the next read grace");
    chk(p_oe = "11111111111111111111111111111111" and p_doe = "11111111111111111111111111111111" and p_we = "00000000000000000000000000000000" and core_dma_grace = '1' and core_dma_grace_cnt = 2 and core_dma_cycle = '1', "S18 third cycle served as a read (count 2)");
    for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(2);
    -- ===== S19: the hand-over at the start of a DMA, in every tick of the cycle, with R/W low in the input register as after the CPU's write to a cartridge register =====
    for t in 0 to 31 loop
      wait until sysCycle = sysCycleDef'val((t + 30) mod 32); wait for 1 ns; rec_rw <= '0';
      wait until sysCycle = sysCycleDef'val(t); wait for 1 ns;
      chk(cart_in_rw_q = '0' and cart_ba_recharge = '1' and cart_ba_drive_high = '1' and cart_ba_recharge_cnt = 0, "S19 tick " & integer'image(t) & ": R/W low in the input register, recharge primed");
      cart_in_dma_n_q <= '0'; wait for 1 ns;
      for i in 1 to C_CART_BA_RECHARGE_TICKS loop
        chk(cart_ctrl_oe_o = '1' and cart_ba_o = '1' and cart_io1_o = '1' and cart_io2_o = '1' and cart_rw_o = '1' and core_dma_we = '0' and cart_data_oe_o = '0',
            "S19 /DMA in tick " & integer'image(t) & ", DMA tick " & integer'image(i) & ": BA, R/W, /IO1 and /IO2 driven high, no RAM write, data bus released");
        tick;
      end loop;
      chk(cart_ctrl_oe_o = '0', "S19 /DMA in tick " & integer'image(t) & ": transceiver released after C_CART_BA_RECHARGE_TICKS");
      tick(2); chk(cart_ctrl_oe_o = '0' and core_dma_we = '1', "S19 /DMA in tick " & integer'image(t) & ": the cartridge's R/W reaches the core two ticks after the release");
      cart_in_dma_n_q <= '1'; rec_rw <= '1'; tick(3);
    end loop;
    -- a stall that begins while a DMA is handed over (the VIC changes BA at the edge into tick 1): BA follows the VIC at once
    for k in 0 to C_CART_BA_RECHARGE_TICKS loop
      wait until sysCycle = sysCycleDef'val((33 - k) mod 32); wait for 1 ns; cart_in_dma_n_q <= '0';
      for i in 0 to 2 * C_CART_BA_RECHARGE_TICKS loop
        if i = k then baLoc <= '0'; end if;
        wait for 1 ns;
        chk(cart_ctrl_oe_o = '1' and cart_ba_o = core_ba and cart_io1_o = '1' and cart_io2_o = '1' and cart_rw_o = '1' and core_dma_we = '0',
            "S19 stall " & integer'image(k) & " ticks after /DMA, DMA tick " & integer'image(i + 1) & ": BA as the VIC has it, R/W, /IO1 and /IO2 high");
        tick;
      end loop;
      for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1';
      goto_cycle(CYCLE_EXT2); chk(cart_ba_drive_high = '1' and cart_ba_o = '1' and cart_ctrl_oe_o = '1', "S19 stall " & integer'image(k) & " ticks after /DMA: recharge as after every stall");
      goto_cycle(CYCLE_VIC0); chk(cart_ctrl_oe_o = '0', "S19 stall " & integer'image(k) & " ticks after /DMA: transceiver released after the recharge");
      cart_in_dma_n_q <= '1'; tick(3);
    end loop;
    -- a stall that ends while a DMA is handed over, or one tick before it (k = -1): BA never high against the VIC, low one tick longer than the VIC as
    -- at every end of a stall (not for k = -1: the primed register has BA's level by then), then the recharge
    for k in -1 to C_CART_BA_RECHARGE_TICKS loop
      goto_cycle(CYCLE_EXT1); baLoc <= '0'; goto_cycle(CYCLE_VIC0);
      if k < 0 then
        wait until sysCycle = CYCLE_EXT1; wait for 1 ns; baLoc <= '1'; tick;
      else
        wait until sysCycle = sysCycleDef'val((33 - k) mod 32); wait for 1 ns;
      end if;
      cart_in_dma_n_q <= '0';
      n_hi := 0; n_lag := 0;
      for i in 0 to 2 * C_CART_BA_RECHARGE_TICKS + 1 loop
        if i = k then baLoc <= '1'; end if;
        wait for 1 ns;
        chk(not (cart_ctrl_oe_o = '1' and cart_ba_o = '1' and core_ba = '0'), "S19 stall ends " & integer'image(k) & " ticks after /DMA, DMA tick " & integer'image(i + 1) & ": BA not driven high against the VIC");
        chk(cart_ctrl_oe_o = '0' or (cart_io1_o = '1' and cart_io2_o = '1' and cart_rw_o = '1' and core_dma_we = '0'), "S19 stall ends " & integer'image(k) & " ticks after /DMA, DMA tick " & integer'image(i + 1) & ": R/W, /IO1 and /IO2 high while driven");
        if cart_ctrl_oe_o = '1' and cart_ba_o = '1' then n_hi := n_hi + 1; end if;
        if cart_ctrl_oe_o = '1' and cart_ba_o = '0' and core_ba = '1' then n_lag := n_lag + 1; end if;
        tick;
      end loop;
      chk(n_hi = C_CART_BA_RECHARGE_TICKS and ((k >= 0 and n_lag = 1) or (k < 0 and n_lag = 0)) and cart_ctrl_oe_o = '0',
          "S19 stall ends " & integer'image(k) & " ticks after /DMA: BA high for C_CART_BA_RECHARGE_TICKS (" & integer'image(n_hi) & "), at most one tick after the VIC (" & integer'image(n_lag) & "), then released");
      cart_in_dma_n_q <= '1'; tick(3);
    end loop;
    -- a /DMA pulse shorter than the hand-over and the next DMA one tick after it: the whole hand-over again
    goto_cycle(CYCLE_EXT1); cart_in_dma_n_q <= '0'; tick(2); cart_in_dma_n_q <= '1'; tick; cart_in_dma_n_q <= '0'; wait for 1 ns;
    for i in 1 to C_CART_BA_RECHARGE_TICKS loop
      chk(cart_ctrl_oe_o = '1' and cart_ba_o = '1' and cart_io1_o = '1' and cart_io2_o = '1' and cart_rw_o = '1' and core_dma_we = '0', "S19 DMA after a short /DMA pulse, DMA tick " & integer'image(i) & ": driven");
      tick;
    end loop;
    chk(cart_ctrl_oe_o = '0', "S19 DMA after a short /DMA pulse: transceiver released after C_CART_BA_RECHARGE_TICKS");
    cart_in_dma_n_q <= '1'; tick(3);
    -- ===== S20: BA falls late in the VIC half. With the VIC-II of issue #260 a write to $D015 (or to the Y register of sprite 0) in the
    -- cycle before a DMA check makes BA fall at tick 5 of the check cycle instead of tick 1 (PAL cycles 55 and 56, NTSC 56 and 57;
    -- doc/developers/vic-ii.md, section "Sprites"). The logic of the VIC-II allows a fall as late as tick 9, although no simulation
    -- has shown one. A REC whose fetch writes these registers can cause it. Ticks 5 and 9,
    -- tick 1 as the control: the cycle is served from the tick after the fall as after a fall at tick 1, the rest is unchanged =====
    for k in 0 to 2 loop
      case k is when 0 => lt := 1; when 1 => lt := 5; when others => lt := 9; end case;
      -- fetch: two served writes, then BA falls while the cartridge writes the next byte: one grace write, then the stall
      baLoc <= '1'; rec_rw <= '0'; cart_in_a_q <= x"E000"; goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; tick(2);
      goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPU0); cart_in_a_q <= x"E001"; goto_cycle(CYCLE_CPUF);
      chk(core_dma_cycle = '1' and core_dma_grace_armed = '1' and cart_ba_recharge = '0', "S20 fetch, BA at tick " & integer'image(lt) & ": two served writes, grace armed");
      cart_in_a_q <= transport x"E002" after 6 * 31.72 ns;                 -- the next address from tick 5 on
      baLoc <= transport '0' after (lt + 1) * 31.72 ns - 0.5 ns;            -- BA low from tick lt on (settled before scan samples)
      scan("S20 fetch, BA falls at tick " & integer'image(lt));
      chk(p_oe = pat(lt, '0', '1') and p_ba = pat(lt, '1', '0'), "S20 fetch, BA at tick " & integer'image(lt) & ": transceiver driven and BA low from the tick of the fall");
      chk(p_rw(lt + 1) = '1' and p_rw(lt + 2 to 32) = pat(0, '0', '0')(lt + 2 to 32) and p_we(lt + 1) = '0' and p_we(17 to 32) = pat(0, '1', '1')(17 to 32) and p_doe = pat(0, '0', '0'),
          "S20 fetch, BA at tick " & integer'image(lt) & ": R/W low from the tick after the fall (one tick of the stall branch, as at tick 1), the RAM write enabled in the CPU half (the address gate passes from tick 6), data bus left to the cartridge");
      chk(core_dma_grace = '1' and core_dma_grace_rd = '0' and core_dma_cycle = '1', "S20 fetch, BA at tick " & integer'image(lt) & ": the first BA-low cycle is a served grace write");
      scan("S20 fetch, BA fell at tick " & integer'image(lt) & ", second BA-low cycle");
      chk(p_oe = pat(0, '1', '1') and p_ba = pat(0, '0', '0') and p_rw = pat(1, '0', '1') and p_we = pat(1, '1', '0') and p_doe = pat(0, '0', '0') and core_dma_cycle = '0' and core_dma_grace = '0',
          "S20 fetch, BA at tick " & integer'image(lt) & ": second BA-low cycle a stall, as after a fall at tick 1");
      for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(3);
      -- stash or verify: two served reads, then BA falls while the cartridge reads the next byte: three grace reads, the fourth cycle not served
      rec_rw <= '1'; cart_in_a_q <= x"E100"; goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; tick(2);
      goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPU0); cart_in_a_q <= x"E101"; goto_cycle(CYCLE_CPUF);
      chk(core_dma_cycle = '1' and core_dma_grace_armed = '1' and cart_ba_recharge = '0', "S20 read, BA at tick " & integer'image(lt) & ": two served reads, grace armed");
      cart_in_a_q <= transport x"E102" after 6 * 31.72 ns;
      baLoc <= transport '0' after (lt + 1) * 31.72 ns - 0.5 ns;
      scan("S20 read, BA falls at tick " & integer'image(lt));
      chk(p_oe = pat(lt, '0', '1') and p_ba = pat(lt, '1', '0') and p_rw(lt + 1 to 32) = pat(0, '1', '1')(lt + 1 to 32) and p_we = pat(0, '0', '0'),
          "S20 read, BA at tick " & integer'image(lt) & ": transceiver driven, BA low and R/W high from the tick of the fall, no RAM write");
      chk(p_doe(lt + 2 to 32) = pat(0, '1', '1')(lt + 2 to 32), "S20 read, BA at tick " & integer'image(lt) & ": read data driven from the tick after the fall");
      chk(core_dma_grace = '1' and core_dma_grace_rd = '1' and core_dma_cycle = '1', "S20 read, BA at tick " & integer'image(lt) & ": first BA-low cycle a served grace read");
      for c in 2 to 3 loop
        scan("S20 read, BA fell at tick " & integer'image(lt) & ", BA-low cycle " & integer'image(c));
        chk(p_oe = pat(0, '1', '1') and p_ba = pat(0, '0', '0') and p_rw = pat(0, '1', '1') and p_doe = pat(0, '1', '1') and p_we = pat(0, '0', '0') and core_dma_cycle = '1' and core_dma_grace = '1',
            "S20 read, BA at tick " & integer'image(lt) & ": BA-low cycle " & integer'image(c) & " a served grace read");
      end loop;
      goto_cycle(CYCLE_CPU3);
      chk(core_dma_grace = '0' and core_dma_cycle = '0' and cart_data_oe_o = '0' and core_dma_we = '0', "S20 read, BA at tick " & integer'image(lt) & ": fourth BA-low cycle not served");
      for i in 1 to 2 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(3);
      -- swap: read and write of a byte, then BA falls while the cartridge reads the next one, its last: the write in the second BA-low cycle
      rec_rw <= '1'; cart_in_a_q <= x"E200"; goto_cycle(CYCLE_EXT0); cart_in_dma_n_q <= '0'; dma_active <= '1'; tick(2);
      goto_cycle(CYCLE_CPUF); goto_cycle(CYCLE_CPU0); rec_rw <= '0'; goto_cycle(CYCLE_CPUF);
      chk(core_dma_cycle = '1' and core_dma_we = '1' and core_dma_grace_armed = '1', "S20 swap, BA at tick " & integer'image(lt) & ": read and write served, grace armed");
      rec_rw <= transport '1' after 6 * 31.72 ns; cart_in_a_q <= transport x"E201" after 6 * 31.72 ns;
      baLoc <= transport '0' after (lt + 1) * 31.72 ns - 0.5 ns;
      scan("S20 swap, BA falls at tick " & integer'image(lt));
      chk(p_oe(lt + 1 to 32) = pat(0, '1', '1')(lt + 1 to 32) and p_ba = pat(lt, '1', '0') and p_rw(lt + 1 to 32) = pat(0, '1', '1')(lt + 1 to 32) and p_doe(lt + 2 to 32) = pat(0, '1', '1')(lt + 2 to 32) and p_we(lt + 1 to 32) = pat(0, '0', '0')(lt + 1 to 32),
          "S20 swap, BA at tick " & integer'image(lt) & ": first BA-low cycle a grace read from the tick after the fall");
      chk(core_dma_grace = '1' and core_dma_grace_sw = '1' and core_dma_cycle = '1', "S20 swap, BA at tick " & integer'image(lt) & ": the last read is served, a swap's grace");
      rec_rw <= transport '0' after 18 * 31.72 ns;                          -- the last write, R/W low from tick 17
      scan("S20 swap, BA fell at tick " & integer'image(lt) & ", second BA-low cycle (last write)");
      chk(p_oe = "11111111111111111111111001111111" and p_ba = pat(0, '0', '0') and p_rw = "11111111111111111111111110000000" and p_doe = "10000000000000000000000000000000" and p_we = "00000000000000000000000001111111",
          "S20 swap, BA at tick " & integer'image(lt) & ": second BA-low cycle sensed and the last write served as after a fall at tick 1 (S10)");
      chk(core_dma_sense_wr = '1' and core_dma_cycle = '1', "S20 swap, BA at tick " & integer'image(lt) & ": the write found");
      rec_rw <= transport '1' after 5 * 31.72 ns;
      for i in 1 to 3 loop goto_cycle(CYCLE_EXT0); end loop; baLoc <= '1'; cart_in_dma_n_q <= '1'; dma_active <= '0'; tick(3);
    end loop;
    if errs = 0 then report "ALL CHECKS PASSED"; else report integer'image(errs) & " CHECKS FAILED" severity error; end if;
    done <= true; wait;
  end process;
end;
"""
open(out + "/tb_dotclk.vhd", "w").write(TB_DOTCLK.replace("{ENUM}", "  " + enum).replace("{PIXEL}", pixel + "\n").replace("{PHI2}", phi2p + "\n").replace("{SHAPER}", shaper + "\n"))
open(out + "/tb_dma_ba.vhd", "w").write(TB_DMA_BA.replace("{ENUM}", "  " + enum).replace("{BAPROC}", baproc).replace("{DMABRANCH}", branch).replace("{GRANT}", grant).replace("{CONSTS}", consts))
print("generated tb_dotclk.vhd and tb_dma_ba.vhd")
