-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581, MFM read chain, stage 1 of 4: flux edges -> gap lengths.
-- A counter runs at 50 MHz and restarts at every falling edge of RDATA (the
-- start of a flux pulse). At each edge gap_len_o gets the count since the
-- previous edge and gap_valid_o pulses. Nominal gaps: 200, 300, 400 cycles.
--
--    f_rdata_i  ~~~\_/~~~~~~~~~~~~~~~~\_/~~~~~~~~~~~~\_/~~~
--                  |<----- 300 ------>|<---- 200 --->|
--
-- Runts: a gap shorter than C_GAP_GLITCH (16 cycles, 320 ns) is an electrical
-- double pulse, not flux (the quantiser accepts nothing below 135 cycles). We
-- drop the edge of a runt and keep counting, so its time ends up in the next
-- gap. Keep the limit this low: a larger one drops the next real edge after a
-- noise pulse late in a gap and turns two gaps into one wrong but valid gap.
-- The first edge after a reset only starts the counter.
-- Details: doc/developers/the-1581-book.md, section "Measuring gaps"
--
-- Adapted from mega65-core src/vhdl/mfm_gaps.vhdl @ a9158930
--   (Paul Gardner-Stephen / MEGA65, LGPLv3). Our changes: no report/TextIO
--   and no debug outputs, ports renamed to _i/_o, synchronous reset, the runt
--   filter and the first-edge rule.
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_mfm_gaps is
  port (
    clk_i       : in  std_logic;
    rst_i       : in  std_logic;                       -- sync reset: counter + valid
    f_rdata_i   : in  std_logic;                       -- active-low flux, pre-synced
    gap_valid_o : out std_logic := '0';
    gap_len_o   : out unsigned(15 downto 0) := (others => '0');
    runt_o      : out std_logic := '0'                 -- 1-cycle pulse per merged runt gap
  );
end entity physical_1581_mfm_gaps;

architecture rtl of physical_1581_mfm_gaps is
  signal counter         : integer range 0 to 65535 := 0;
  signal last_rdata      : std_logic := '1';
  signal last_last_rdata : std_logic := '1';
  signal seen_edge       : std_logic := '0';   -- a flux edge occurred since reset
begin

  process (clk_i)
  begin
    if rising_edge(clk_i) then
      if rst_i = '1' then
        counter         <= 0;
        last_rdata      <= '1';
        last_last_rdata <= '1';
        gap_valid_o     <= '0';
        gap_len_o       <= (others => '0');
        runt_o          <= '0';
        seen_edge       <= '0';
      else
        last_rdata      <= f_rdata_i;
        last_last_rdata <= last_rdata;

        if last_rdata = '0' and last_last_rdata = '1' then
          if seen_edge = '0' then
            -- First edge after reset: start the first gap.
            seen_edge   <= '1';
            counter     <= 0;
            gap_valid_o <= '0';
            runt_o      <= '0';
          elsif counter < C_GAP_GLITCH then
            -- Runt: drop this edge and keep counting, so its time merges
            -- into the next gap.
            runt_o      <= '1';
            gap_valid_o <= '0';
            if counter /= 65535 then
              counter <= counter + 1;
            end if;
          else
            -- Start of flux pulse: emit the gap and restart the counter.
            gap_valid_o <= '1';
            gap_len_o   <= to_unsigned(counter, 16);
            counter     <= 0;
            runt_o      <= '0';
          end if;
        else
          gap_valid_o <= '0';
          runt_o      <= '0';
          if counter /= 65535 then
            counter <= counter + 1;
          end if;
        end if;
      end if;
    end if;
  end process;

end architecture rtl;
