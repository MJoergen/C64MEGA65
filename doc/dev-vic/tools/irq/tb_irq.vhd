-- Lockstep bench for the raster IRQ hunk H4 (issue #260, Fix 2).
-- Two VIC-II instances (library liba = Fix 1, library libb = the candidate)
-- get identical inputs: the clock-enable pattern of fpga64_sid_iec.vhd (as in
-- bench260/bench/tb_vic.vhd), random CPU writes to $D011 / $D012 / $D019 /
-- $D01A (single writes and read-modify-write pairs), reads of $D019 in all
-- other cycles, optional random resets. A monitor compares irq_n, the $D019
-- read value and IRST in every clock and classifies every set event of IRST.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.textio.all;
use std.env.all;
library liba;
library libb;

entity tb_irq is
  generic (
    G_NTSC   : boolean := false;
    G_SEED1  : positive := 1;
    G_SEED2  : positive := 7;
    G_FRAMES : natural := 10;
    G_PWR    : natural := 300;   -- write probability per cycle, per mille
    G_PRST   : natural := 0;     -- reset probability per cycle, per million (0 = none after start)
    G_RSTLEN : natural := 64;    -- maximum reset length: clk32 ticks (G_RSTALIGN = 0) or C64 cycles (1)
    G_RSTALIGN : natural := 1;   -- 1 = reset changes only at the edge ending tick 31, as fpga64_sid_iec.vhd does
    G_START  : natural := 20;    -- length of the start reset in C64 cycles
    G_STARTT : natural := 31;    -- tick at which the start reset is released
    G_NOWR   : natural := 0;     -- 0 = random writes; 1 = no writes except $D01A = 1 in line G_ENL after the start reset;
                                 -- 2 = KERNAL-like init in frame 0 (lines 20..23), reset at G_RF/G_RL/G_RC for G_RLEN cycles,
                                 --     then $D01A = 1 (no acknowledge) in the first line G_ENL after the reset;
                                 -- 3 = VICE rasterirq_hold: compare set to 19 and acknowledged in line 19, then in every
                                 --     line L = 19..39 $D012 := L + 1 written in cycle G_RC, no acknowledge;
                                 -- 4 = directed idioms in lines 48..92 (see the case statement in stim)
    G_ENL    : natural := 16;
    G_RF     : natural := 0;
    G_RL     : natural := 100;
    G_RC     : natural := 10;
    G_RLEN   : natural := 40;
    G_OUT    : string := "irq.log"
  );
end entity;

architecture sim of tb_irq is
  signal clk      : std_logic := '0';
  signal tick     : integer range 0 to 31 := 31;
  signal phi      : std_logic := '0';
  signal enaData  : std_logic := '0';
  signal enaPixel : std_logic := '0';
  signal reset    : std_logic := '1';
  signal cs, we   : std_logic := '0';
  signal aReg     : unsigned(5 downto 0) := (others => '0');
  signal diReg    : unsigned(7 downto 0) := (others => '0');
  signal di_a, di_b : unsigned(7 downto 0);
  signal dc_a, dc_b : unsigned(3 downto 0);
  signal do_a, do_b : unsigned(7 downto 0);
  signal va_a, va_b : unsigned(13 downto 0);
  signal irqn_a, irqn_b : std_logic;
  signal aec_a, aec_b, ba_a, ba_b, bd_a, bd_b, ts_a, ts_b, hs_a, hs_b, vs_a, vs_b, rf_a, rf_b : std_logic;
  signal ci_a, ci_b : unsigned(3 downto 0);
  signal dx_a, dx_b : unsigned(9 downto 0);
  signal dy_a, dy_b : unsigned(8 downto 0);
  signal m6569, m6567R8 : std_logic;
  signal cur_line : integer := -1;
  signal cur_cyc  : integer := 0;
  signal frame    : integer := 0;
  signal start_done : boolean := false;

  -- peeks
  signal Ya, Yb : unsigned(8 downto 0);
  signal Ca, Cb : unsigned(8 downto 0);
  signal IRa, IRb, ERa, ERb, doneA, prevB, mB, IQa, IQb : std_logic;
begin
  m6569   <= '0' when G_NTSC else '1';
  m6567R8 <= '1' when G_NTSC else '0';
  clk <= not clk after 5 ns;

  process(clk)
  begin
    if rising_edge(clk) then
      tick <= (tick + 1) mod 32;
      if tick = 15 then phi <= '1'; end if;
      if tick = 31 then phi <= '0'; end if;
      enaData <= '0';
      if tick = 14 or tick = 30 then enaData <= '1'; end if;
      enaPixel <= '0';
      if tick = 14 or tick = 2 or tick = 6 or tick = 10 or
         tick = 18 or tick = 22 or tick = 26 or tick = 30 then enaPixel <= '1'; end if;
    end if;
  end process;

  di_a <= x"FF" when aec_a = '0' else x"55";
  di_b <= x"FF" when aec_b = '0' else x"55";
  dc_a <= x"F" when aec_a = '0' else x"1";
  dc_b <= x"F" when aec_b = '0' else x"1";

  dut_a : entity liba.video_vicii_656x
    generic map (registeredAddress => true, emulateRefresh => true,
                 emulateLightpen => true, emulateGraphics => true)
    port map (clk => clk, phi => phi, enaData => enaData, enaPixel => enaPixel,
      baSync => '0', ba => ba_a, ba_dma => bd_a,
      mode6569 => m6569, mode6567old => '0', mode6567R8 => m6567R8, mode6572 => '0',
      turbo_en => '0', turbo_state => ts_a, variant => "10", reset => reset,
      cs => cs, we => we, lp_n => '1', aRegisters => aReg, diRegisters => diReg,
      di => di_a, diColor => dc_a, do => do_a, vicAddr => va_a, irq_n => irqn_a,
      hSync => hs_a, vSync => vs_a, colorIndex => ci_a, debugX => dx_a, debugY => dy_a,
      vicRefresh => rf_a, addrValid => aec_a);

  dut_b : entity libb.video_vicii_656x
    generic map (registeredAddress => true, emulateRefresh => true,
                 emulateLightpen => true, emulateGraphics => true)
    port map (clk => clk, phi => phi, enaData => enaData, enaPixel => enaPixel,
      baSync => '0', ba => ba_b, ba_dma => bd_b,
      mode6569 => m6569, mode6567old => '0', mode6567R8 => m6567R8, mode6572 => '0',
      turbo_en => '0', turbo_state => ts_b, variant => "10", reset => reset,
      cs => cs, we => we, lp_n => '1', aRegisters => aReg, diRegisters => diReg,
      di => di_b, diColor => dc_b, do => do_b, vicAddr => va_b, irq_n => irqn_b,
      hSync => hs_b, vSync => vs_b, colorIndex => ci_b, debugX => dx_b, debugY => dy_b,
      vicRefresh => rf_b, addrValid => aec_b);

  peek : block
    alias e_Ya is <<signal .tb_irq.dut_a.rasterY : unsigned(8 downto 0)>>;
    alias e_Yb is <<signal .tb_irq.dut_b.rasterY : unsigned(8 downto 0)>>;
    alias e_Ca is <<signal .tb_irq.dut_a.rasterCmp : unsigned(8 downto 0)>>;
    alias e_Cb is <<signal .tb_irq.dut_b.rasterCmp : unsigned(8 downto 0)>>;
    alias e_IRa is <<signal .tb_irq.dut_a.IRST : std_logic>>;
    alias e_IRb is <<signal .tb_irq.dut_b.IRST : std_logic>>;
    alias e_ERa is <<signal .tb_irq.dut_a.ERST : std_logic>>;
    alias e_ERb is <<signal .tb_irq.dut_b.ERST : std_logic>>;
    alias e_IQa is <<signal .tb_irq.dut_a.IRQ : std_logic>>;
    alias e_IQb is <<signal .tb_irq.dut_b.IRQ : std_logic>>;
    alias e_done is <<signal .tb_irq.dut_a.rasterIrqDone : std_logic>>;
    alias e_prev is <<signal .tb_irq.dut_b.rasterMatchPrev : std_logic>>;
    alias e_mB   is <<signal .tb_irq.dut_b.rasterMatch : std_logic>>;
  begin
    Ya <= e_Ya; Yb <= e_Yb; Ca <= e_Ca; Cb <= e_Cb;
    IRa <= e_IRa; IRb <= e_IRb; ERa <= e_ERa; ERb <= e_ERb; IQa <= e_IQa; IQb <= e_IQb;
    doneA <= e_done; prevB <= e_prev; mB <= e_mB;
  end block;

  -- line/cycle counter as in tb_vic (cycle 1 = first cycle after RASTER changed)
  process(clk)
    variable prevY : integer := -1;
  begin
    if rising_edge(clk) then
      if tick = 0 then
        if to_integer(dy_a) /= prevY then
          if to_integer(dy_a) = 0 and prevY > 0 then frame <= frame + 1; end if;
          cur_cyc <= 1;
          prevY := to_integer(dy_a);
          cur_line <= prevY;
        else
          cur_cyc <= cur_cyc + 1;
        end if;
      end if;
    end if;
  end process;

  -- start reset, random resets, random CPU accesses
  stim : process(clk)
    variable s1 : positive := G_SEED1;
    variable s2 : positive := G_SEED2;
    variable r  : real;
    variable rstcnt : integer := G_START * 32 + G_STARTT - 31;
    variable pend_valid : boolean := false;     -- second write of a read-modify-write
    variable en_pending, dir_done : boolean := false;
    variable pend_reg, pend_val : integer := 0;
    variable reg, val, y : integer;
    impure function rnd(dummy1, dummy2 : positive; n : positive) return integer is
      variable x : real;
    begin
      uniform(s1, s2, x);
      return integer(trunc(x * real(n))) mod n;
    end function;
  begin
    if rising_edge(clk) then
      -- reset
      if G_NOWR = 2 and tick = 31 and frame = G_RF and cur_line = G_RL and cur_cyc = G_RC and not dir_done then
        rstcnt := 32 * G_RLEN - 1; dir_done := true;
        reset <= '1';
      elsif rstcnt > 0 then
        rstcnt := rstcnt - 1;
        reset <= '1';
        if rstcnt = 0 and (G_NOWR = 1 or dir_done) then en_pending := true; end if;
      else
        reset <= '0';
        start_done <= true;
        if G_PRST > 0 and (G_RSTALIGN = 0 or tick = 31) then
          if rnd(s1, s2, 1000000) < G_PRST then
            if G_RSTALIGN = 0 then
              rstcnt := rnd(s1, s2, G_RSTLEN);
            else
              rstcnt := 32 * (1 + rnd(s1, s2, G_RSTLEN)) - 1;
            end if;
            reset <= '1';
          end if;
        end if;
      end if;
      -- CPU access in the phi1 half (ticks 16..31)
      if tick = 15 then
        cs <= '1'; we <= '0'; aReg <= to_unsigned(16#19#, 6); diReg <= x"00";
        y := to_integer(Ya);
        if G_NOWR /= 0 then
          if G_NOWR = 2 and frame = 0 and cur_cyc = 3 then
            case cur_line is
              when 20 => we <= '1'; aReg <= to_unsigned(16#12#, 6); diReg <= x"37";
              when 21 => we <= '1'; aReg <= to_unsigned(16#11#, 6); diReg <= x"9B";
              when 22 => we <= '1'; aReg <= to_unsigned(16#19#, 6); diReg <= x"0F";
              when 23 => we <= '1'; aReg <= to_unsigned(16#1A#, 6); diReg <= x"00";
              when others => null;
            end case;
          end if;
          if G_NOWR = 3 and frame = 0 then
            if cur_line = 18 and cur_cyc = 10 then
              we <= '1'; aReg <= to_unsigned(16#11#, 6); diReg <= x"1B";
            elsif cur_line = 19 and cur_cyc = 10 then
              we <= '1'; aReg <= to_unsigned(16#12#, 6); diReg <= to_unsigned(19, 8);
            elsif cur_line = 19 and cur_cyc = 20 then
              we <= '1'; aReg <= to_unsigned(16#19#, 6); diReg <= x"01";
            elsif cur_line >= 19 and cur_line <= 39 and cur_cyc = G_RC then
              we <= '1'; aReg <= to_unsigned(16#12#, 6); diReg <= to_unsigned(cur_line + 1, 8);
            end if;
          end if;
          if G_NOWR = 4 and frame = 0 then
            -- directed idioms; register, value per (line, cycle)
            reg := -1; val := 0;
            case cur_line is
              when 48 => case cur_cyc is when 5 => reg := 16#11#; val := 16#1B#; when 6 => reg := 16#12#; val := 50;
                                         when 7 => reg := 16#1A#; val := 1; when 8 => reg := 16#19#; val := 16#0F#; when others => null; end case;
              -- A: matched line 50, ack, $D011 bit 7 set (removes), cleared again (re-creates)
              when 50 => case cur_cyc is when 10 => reg := 16#19#; val := 1; when 20 => reg := 16#11#; val := 16#9B#;
                                         when 30 => reg := 16#11#; val := 16#1B#; when 40 => reg := 16#19#; val := 1; when others => null; end case;
              -- B: matched line 60, ack, INC $D012 (60, 61), DEC $D012 (60, 59) in the same line
              when 59 => if cur_cyc = 5 then reg := 16#12#; val := 60; end if;
              when 60 => case cur_cyc is when 10 => reg := 16#19#; val := 1; when 20 => reg := 16#12#; val := 60;
                                         when 21 => reg := 16#12#; val := 61; when 30 => reg := 16#12#; val := 60;
                                         when 31 => reg := 16#12#; val := 59; when 40 => reg := 16#19#; val := 1; when others => null; end case;
              -- C: matched line 70, ack, same value written again
              when 69 => if cur_cyc = 5 then reg := 16#12#; val := 70; end if;
              when 70 => case cur_cyc is when 10 => reg := 16#19#; val := 1; when 20 => reg := 16#12#; val := 70; when others => null; end case;
              -- D: line 80 without a match so far, current line written
              when 79 => if cur_cyc = 5 then reg := 16#12#; val := 90; end if;
              when 80 => case cur_cyc is when 20 => reg := 16#12#; val := 80; when 40 => reg := 16#19#; val := 1; when others => null; end case;
              -- E: matched line 90, ack, $D012 := 91, then 90 again
              when 89 => if cur_cyc = 5 then reg := 16#12#; val := 90; end if;
              when 90 => case cur_cyc is when 10 => reg := 16#19#; val := 1; when 20 => reg := 16#12#; val := 91;
                                         when 30 => reg := 16#12#; val := 90; when 40 => reg := 16#19#; val := 1; when others => null; end case;
              when others => null;
            end case;
            if reg >= 0 then
              we <= '1'; aReg <= to_unsigned(reg, 6); diReg <= to_unsigned(val, 8);
            end if;
          end if;
          if en_pending and cur_line = G_ENL and cur_cyc = 3 then
            we <= '1'; aReg <= to_unsigned(16#1A#, 6); diReg <= x"01";
            en_pending := false;
          end if;
        elsif pend_valid then
          we <= '1'; aReg <= to_unsigned(pend_reg, 6); diReg <= to_unsigned(pend_val mod 256, 8);
          pend_valid := false;
        elsif start_done and rnd(s1, s2, 1000) < G_PWR then
          case rnd(s1, s2, 20) is
            when 0 to 6 =>                         -- $D012
              reg := 16#12#;
              case rnd(s1, s2, 8) is
                when 0 | 1 => val := y;
                when 2 => val := y + 1;
                when 3 => val := y - 1;
                when 4 => val := y + 2;
                when 5 => val := 0;
                when 6 => val := rnd(s1, s2, 256);
                when others => if G_NTSC then val := 262; else val := 311; end if;
              end case;
            when 7 to 10 =>                        -- $D011, only bit 7 varies
              reg := 16#11#;
              case rnd(s1, s2, 3) is
                when 0 => val := 16#1B#;
                when 1 => val := 16#9B#;
                when others => if y >= 256 then val := 16#9B#; else val := 16#1B#; end if;
              end case;
            when 11 to 15 =>                       -- $D019
              reg := 16#19#;
              case rnd(s1, s2, 4) is
                when 0 | 1 => val := 16#01#;
                when 2 => val := 16#00#;
                when others => val := rnd(s1, s2, 256);
              end case;
            when 16 =>                             -- $D01A
              reg := 16#1A#;
              if rnd(s1, s2, 4) = 0 then val := 0; else val := 1; end if;
            when 17 =>                             -- INC/DEC $D012: dummy write of the read value
              reg := 16#12#; val := y mod 256;
              pend_valid := true; pend_reg := 16#12#;
              if rnd(s1, s2, 2) = 0 then pend_val := (y + 1) mod 256; else pend_val := (y + 255) mod 256; end if;
            when 18 =>                             -- ASL/INC/DEC/LSR $D019: two writes
              reg := 16#19#;
              val := to_integer(unsigned'(IQa & "111" & "000" & IRa));
              pend_valid := true; pend_reg := 16#19#;
              case rnd(s1, s2, 4) is
                when 0 => pend_val := (val * 2) mod 256;
                when 1 => pend_val := (val + 1) mod 256;
                when 2 => pend_val := (val + 255) mod 256;
                when others => pend_val := val / 2;
              end case;
            when others =>                         -- read-modify-write of $D011 (bit 7 = raster bit 8)
              reg := 16#11#;
              if y >= 256 then val := 16#9B#; else val := 16#1B#; end if;
              pend_valid := true; pend_reg := 16#11#;
              if rnd(s1, s2, 2) = 0 then pend_val := val mod 128; else pend_val := val + 128 * (1 - val / 128); end if;
          end case;
          we <= '1'; aReg <= to_unsigned(reg, 6); diReg <= to_unsigned(val mod 256, 8);
        end if;
      end if;
      if tick = 31 then
        cs <= '0'; we <= '0';
      end if;
    end if;
  end process;

  -- monitor: all values are those before the clock edge
  mon : process
    file f : text open write_mode is G_OUT;
    variable l : line;
    variable M, Mprev : boolean := false;
    variable Yprev : integer := -1;
    variable matched : boolean := false;   -- a match was seen in this line interval
    variable rises : integer := 0;
    variable setA, setB, predA, predB : boolean;
    variable extraPrev : boolean := false;
    variable visPrevDiff : boolean := false;
    variable n_edges, n_common, n_extraB, n_onlyA, n_modelA, n_modelB, n_vis, n_visrem, n_visoth,
             n_doDiff, n_irqDiff, n_state, n_irqcycles, n_extra_unexp, n_common_notfirst : natural := 0;
    variable ackSince : boolean := false;
    variable firstA, firstB : boolean := false;
    variable cmpT1 : unsigned(8 downto 0) := (others => '0');
    variable vTrig, vRetrig, vMprev, lineStart, wrPrev : boolean := false;
    variable vTrigLine, vYprev : integer := -1;
    variable vIRST, cIR : std_logic := '0';
    variable pIRa, pIRb, pIRv : std_logic := '0';
    type b2 is array (0 to 1) of boolean;
    type n2 is array (0 to 1) of natural;
    variable vDiff : b2 := (false, false);
    variable n_vLS, n_vOT : n2 := (0, 0);
    variable n_vRM : natural := 0;
    variable rstPrev : std_logic := '1';
    variable lastAck : integer := 0;
    variable hist : string(1 to 200) := (others => ' ');
    procedure rep(s : string) is begin write(l, s); writeline(f, l); end procedure;
    impure function pos return string is
    begin
      return "frame=" & integer'image(frame) & " line=" & integer'image(cur_line) & " cyc=" &
             integer'image(cur_cyc) & " tick=" & integer'image(tick) & " Y=" & integer'image(to_integer(Ya)) &
             " cmp=" & integer'image(to_integer(Ca));
    end function;
  begin
    loop
      wait until rising_edge(clk);
      if frame >= G_FRAMES then
        rep("SUMMARY edges=" & integer'image(n_edges) & " common_sets=" & integer'image(n_common) &
            " common_not_first_rise=" & integer'image(n_common_notfirst) &
            " extraB_sets=" & integer'image(n_extraB) & " extraB_unexpected=" & integer'image(n_extra_unexp) &
            " onlyA_sets=" & integer'image(n_onlyA) &
            " modelA_mismatch=" & integer'image(n_modelA) & " modelB_mismatch=" & integer'image(n_modelB) &
            " IRST_div_onsets=" & integer'image(n_vis) & " (rematch=" & integer'image(n_visrem) &
            " other=" & integer'image(n_visoth) & ") irq_n_diff_clocks=" & integer'image(n_irqDiff) &
            " do_diff_clocks=" & integer'image(n_doDiff) & " state_diverge=" & integer'image(n_state));
        rep("VICE-SUMMARY fix1: linestart=" & integer'image(n_vLS(0)) & " rematch=" & integer'image(n_vRM) &
            " other=" & integer'image(n_vOT(0)) & " | cand: linestart=" & integer'image(n_vLS(1)) &
            " other=" & integer'image(n_vOT(1)));
        finish;
      end if;
      if Ya /= Yb or Ca /= Cb or ERa /= ERb then
        n_state := n_state + 1;
        if n_state < 5 then rep("STATE-DIVERGE " & pos); end if;
      end if;
      M := (Ya = Ca);
      if is_x(std_logic_vector(Ca)) then M := false; end if;
      -- line interval bookkeeping
      if to_integer(Ya) /= Yprev then
        matched := false; rises := 0;
      end if;
      if M and not Mprev then rises := rises + 1; end if;
      -- set events of both implementations, from their own state
      setA := M and doneA = '0';
      setB := mB = '1' and prevB = '0';
      -- the models of the source argument
      predA := M and not matched;
      predB := M and not Mprev;
      if start_done then
        n_edges := n_edges + 1;
        if setA /= predA then
          n_modelA := n_modelA + 1;
          if n_modelA < 20 then rep("MODEL-A " & pos & " setA=" & boolean'image(setA) & " done=" & std_logic'image(doneA)); end if;
        end if;
        if setB /= predB then
          n_modelB := n_modelB + 1;
          if n_modelB < 20 then rep("MODEL-B " & pos & " setB=" & boolean'image(setB)); end if;
        end if;
        if setA and setB then
          n_common := n_common + 1;
          if rises /= 1 then n_common_notfirst := n_common_notfirst + 1; end if;
        elsif setB then
          n_extraB := n_extraB + 1;
          if not (matched and rises >= 2) then
            n_extra_unexp := n_extra_unexp + 1;
            if n_extra_unexp < 20 then rep("EXTRA-B-UNEXPECTED " & pos); end if;
          elsif n_extraB < 40 then
            rep("EXTRA-B rise#" & integer'image(rises) & " IRSTa=" & std_logic'image(IRa) & " " & pos);
          end if;
        elsif setA then
          n_onlyA := n_onlyA + 1;
          if n_onlyA < 20 then rep("ONLY-A " & pos & " rises=" & integer'image(rises)); end if;
        end if;
        -- visible state
        if IRa /= IRb and not visPrevDiff then
          n_vis := n_vis + 1;
          if extraPrev then n_visrem := n_visrem + 1;
            if n_visrem < 20 then rep("VISIBLE-REMATCH IRSTb=" & std_logic'image(IRb) & " ERST=" & std_logic'image(ERa) & " " & pos); end if;
          else n_visoth := n_visoth + 1;
            if n_visoth < 20 then rep("VISIBLE-OTHER IRSTa=" & std_logic'image(IRa) & " IRSTb=" & std_logic'image(IRb) & " " & pos); end if;
          end if;
        end if;
        if irqn_a /= irqn_b then n_irqDiff := n_irqDiff + 1; end if;
        if G_NOWR /= 0 and irqn_a = '0' and not firstA then firstA := true; rep("FIRST-IRQ-A " & pos); end if;
        if G_NOWR /= 0 and irqn_b = '0' and not firstB then firstB := true; rep("FIRST-IRQ-B " & pos); end if;
        if reset /= rstPrev then rep("RESET=" & std_logic'image(reset) & " IRSTa=" & std_logic'image(IRa) & " IRSTb=" & std_logic'image(IRb) & " " & pos); end if;
        if do_a /= do_b then n_doDiff := n_doDiff + 1; end if;
      end if;
      -- VICE x64sc model (vicii-cycle.c 472-483): one compare per cycle at the start of Phi2 with the
      -- raster line of this cycle and all CPU writes up to the previous cycle; edge triggered.
      -- In the core that sample is M at ticks 4..31 of the cycle; tick 10 is used.
      if tick = 1 then cmpT1 := Ca; end if;
      if tick = 10 and start_done and reset = '0' then
        vTrig := M and not vMprev;
        if vTrig then
          if vTrigLine = to_integer(Ya) then vRetrig := true; else vRetrig := false; end if;
          vTrigLine := to_integer(Ya);
          vIRST := '1';
        end if;
        lineStart := to_integer(Ya) /= vYprev;
        wrPrev := cmpT1 /= Ca;
        for k in 0 to 1 loop
          if k = 0 then cIR := IRa; else cIR := IRb; end if;
          if cIR /= vIRST and not vDiff(k) then
            if lineStart and wrPrev then
              n_vLS(k) := n_vLS(k) + 1;
              if n_vLS(k) < 6 then rep("VICE-DIFF-LINESTART dut=" & integer'image(k) & " core=" & std_logic'image(cIR) & " vice=" & std_logic'image(vIRST) & " " & pos); end if;
            elsif k = 0 and vTrig and rises >= 2 then
              n_vRM := n_vRM + 1;
              if n_vRM < 6 then rep("VICE-DIFF-FIX1-REMATCH core=" & std_logic'image(cIR) & " " & pos); end if;
            else
              n_vOT(k) := n_vOT(k) + 1;
              if n_vOT(k) < 20 then rep("VICE-DIFF-OTHER dut=" & integer'image(k) & " core=" & std_logic'image(cIR) & " vice=" & std_logic'image(vIRST) & " vTrig=" & boolean'image(vTrig) & " lineStart=" & boolean'image(lineStart) & " wrPrev=" & boolean'image(wrPrev) & " " & pos); end if;
            end if;
          end if;
          if cIR /= vIRST then
            vDiff(k) := true;
            -- resynchronise the model to the core after counting the onset
          else
            vDiff(k) := false;
          end if;
        end loop;
        if G_NOWR = 4 and frame = 0 and cur_line >= 48 and cur_line <= 92 and
           (IRa /= pIRa or IRb /= pIRb or vIRST /= pIRv) then
          rep("CHG line=" & integer'image(cur_line) & " cyc=" & integer'image(cur_cyc) & " cmp=" & integer'image(to_integer(Ca)) &
              " IRST fix1=" & std_logic'image(IRa) & " cand=" & std_logic'image(IRb) & " vice=" & std_logic'image(vIRST) &
              " irq_n fix1=" & std_logic'image(irqn_a) & " cand=" & std_logic'image(irqn_b));
        end if;
        pIRa := IRa; pIRb := IRb; pIRv := vIRST;
        if G_NOWR = 3 and frame = 0 and cur_cyc = 30 and cur_line >= 17 and cur_line <= 41 then
          rep("HOLD line=" & integer'image(cur_line) & " cmp=" & integer'image(to_integer(Ca)) & " IRST fix1=" & std_logic'image(IRa) & " cand=" & std_logic'image(IRb) & " vice=" & std_logic'image(vIRST));
        end if;
        vMprev := M;
        vYprev := to_integer(Ya);
      end if;
      if tick = 20 and cs = '1' and we = '1' and aReg = 16#19# and diReg(0) = '1' then
        vIRST := '0';      -- VICE: d019_store in the CPU access of the write cycle
      end if;
      if reset = '1' then vIRST := IRa; vMprev := M; end if;
      visPrevDiff := IRa /= IRb;
      rstPrev := reset;
      extraPrev := setB and not setA;
      if M then matched := true; end if;
      Mprev := M;
      Yprev := to_integer(Ya);
    end loop;
  end process;
end architecture;
