-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581, MFM read chain, stage 2 of 4: gap length -> gap class.
--   "00" short (2 half-cells), "01" medium (3), "10" long (4), "11" invalid
--
-- No disk turns at exactly 300 rpm, so we keep an estimate est of the
-- half-cell: nominal 100 cycles at 50 MHz, in 1/16 cycles, clamped to 90..110.
-- A gap goes to the nearest of 2, 3 or 4 estimates and is accepted if it is
-- within est/2 of it. So the windows touch and there are no dead bands:
--
--      |<- short ->|<- medium ->|<-  long  ->|
--     1.5    2    2.5    3     3.5    4     4.5     (in estimates)
--
-- Each accepted gap moves est by 1/8 cycle towards it. Only the sign counts:
-- peak shift makes short gaps longer and long gaps shorter, and the sign step
-- finds the median, where an average would be pulled off the true speed. An
-- invalid gap puts est back to nominal, and so does rst_i.
-- Details: doc/developers/the-1581-book.md, section "The adaptive estimate"
--
-- Replaces our first, fixed-window classifier, which was adapted from
-- mega65-core src/vhdl/mfm_quantise_gaps.vhdl @ a9158930 (Paul Gardner-Stephen
-- / MEGA65, LGPLv3); its cycles_per_interval idea comes back here as the
-- tracked estimate. The fixed windows live on as a reference model for the
-- benches (ref_mfm_quantise_fixed).
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_mfm_quantise is
  generic (
    -- Production uses the defaults. Other values are rejected variants for the
    -- A/B bench tb_physical_1581_quantise_ab. Acceptance half-width is
    -- est / 2**shr: G_TOL_ACQ_SHR outside a field, G_TOL_FIELD_SHR inside.
    G_TOL_ACQ_SHR    : natural := C_QUANT_TOL_SHR;
    G_TOL_FIELD_SHR  : natural := C_QUANT_TOL_SHR;
    -- true: adapt on every accepted gap. false: outside a field only on short
    -- gaps (bench variant).
    G_HUNT_ADAPT_ALL : boolean := true
  );
  port (
    clk_i       : in  std_logic;
    rst_i       : in  std_logic;                       -- sync reset (re-seeds est)
    -- '1' while the decoder is inside an ID or data field. No effect with the
    -- production generics (both tolerances est/2, adaptation always).
    field_i     : in  std_logic := '0';
    gap_valid_i : in  std_logic := '0';
    gap_len_i   : in  unsigned(15 downto 0) := (others => '0');
    gap_valid_o : out std_logic := '0';
    gap_class_o : out unsigned(1 downto 0) := "11";
    -- diagnostics only (register EST): half-cell estimate, Q8.4 fixed point
    -- (bits 11:4 = integer cycles, bits 3:0 = sixteenths)
    est_o       : out unsigned(11 downto 0) := to_unsigned(C_QUANT_EST_NOM_Q, 12)
  );
end entity physical_1581_mfm_quantise;

architecture rtl of physical_1581_mfm_quantise is
  -- half-cell estimate, Q8.4 (range clamped to [1440 .. 1760] = 90.0 .. 110.0)
  signal est_q : unsigned(11 downto 0) := to_unsigned(C_QUANT_EST_NOM_Q, 12);
begin

  est_o <= est_q;

  process (clk_i)
    -- all arithmetic in Q4 (sixteenths of a cycle)
    variable g_q      : unsigned(19 downto 0);   -- gap in Q4
    variable c2, c3, c4 : unsigned(14 downto 0); -- n*est, n = 2/3/4
    variable half_est : unsigned(14 downto 0);   -- est/2
    variable mid23    : unsigned(14 downto 0);   -- 2.5*est
    variable mid34    : unsigned(14 downto 0);   -- 3.5*est
    variable center   : unsigned(14 downto 0);   -- n*est of the nearest class
    variable n_cls    : integer range 2 to 4;
    variable e        : signed(21 downto 0);     -- G - n*est (Q4)
    variable tol      : unsigned(14 downto 0);   -- est / 2**(tier shr)
    variable upd      : signed(21 downto 0);     -- adaptation step, +/-C_QUANT_STEP_Q (Q4)
    variable nxt      : signed(21 downto 0);     -- est + upd before clamping
  begin
    if rising_edge(clk_i) then
      if rst_i = '1' then
        gap_valid_o <= '0';
        gap_class_o <= "11";
        est_q       <= to_unsigned(C_QUANT_EST_NOM_Q, est_q'length);
      else
        gap_valid_o <= gap_valid_i;

        if gap_valid_i = '1' then
          g_q      := gap_len_i & "0000";
          c2       := resize(est_q & '0', 15);                    -- 2*est
          c3       := resize(est_q & '0', 15) + resize(est_q, 15);-- 3*est
          c4       := resize(est_q & "00", 15);                   -- 4*est
          half_est := resize(est_q(11 downto 1), 15);             -- est/2
          mid23    := c2 + half_est;                              -- 2.5*est
          mid34    := c3 + half_est;                              -- 3.5*est

          -- nearest class by midpoint comparison
          if g_q < resize(mid23, g_q'length) then
            n_cls := 2; center := c2;
          elsif g_q < resize(mid34, g_q'length) then
            n_cls := 3; center := c3;
          else
            n_cls := 4; center := c4;
          end if;

          e   := signed(resize(g_q, e'length)) - signed(resize(center, e'length));
          if field_i = '1' then
            tol := shift_right(resize(est_q, 15), G_TOL_FIELD_SHR);
          else
            tol := shift_right(resize(est_q, 15), G_TOL_ACQ_SHR);
          end if;

          if abs(e) <= signed(resize(tol, e'length)) then
            -- Accepted: put out the class and move est by 1/8 cycle towards
            -- the gap. With G_HUNT_ADAPT_ALL = true (production) on every gap.
            gap_class_o <= to_unsigned(n_cls - 2, 2);
            if G_HUNT_ADAPT_ALL or field_i = '1' or n_cls = 2 then
              if e > 0 then
                upd := to_signed(C_QUANT_STEP_Q, upd'length);
              elsif e < 0 then
                upd := to_signed(-C_QUANT_STEP_Q, upd'length);
              else
                upd := (others => '0');
              end if;
              nxt := signed(resize(est_q, nxt'length)) + upd;
              if nxt < to_signed(C_QUANT_EST_MIN_Q, nxt'length) then
                est_q <= to_unsigned(C_QUANT_EST_MIN_Q, est_q'length);
              elsif nxt > to_signed(C_QUANT_EST_MAX_Q, nxt'length) then
                est_q <= to_unsigned(C_QUANT_EST_MAX_Q, est_q'length);
              else
                est_q <= unsigned(nxt(est_q'range));
              end if;
            end if;
          else
            -- out of tolerance: loss of lock, re-seed the estimate
            gap_class_o <= "11";
            est_q       <= to_unsigned(C_QUANT_EST_NOM_Q, est_q'length);
          end if;
        end if;
      end if;
    end if;
  end process;

end architecture rtl;
