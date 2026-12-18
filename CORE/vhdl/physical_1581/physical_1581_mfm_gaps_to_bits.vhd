-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581, MFM read chain, stage 3 of 4: gap class -> data bits.
-- Each gap gives one or two data bits, depending on the gap class and on the
-- last bit (the case table below). The classes from the quantiser, in
-- half-cells of 2 us: "00" short = 2, "01" medium = 3, "10" long = 4.
--
-- The last four classes long, medium, long, medium are the tail of the A1 sync
-- mark (raw word 0x4489): sync_o pulses, the queued bits are dropped and the
-- last bit becomes 1, because 0xA1 ends with a 1.
-- Details: doc/developers/the-1581-book.md, section "From gaps to bytes"
--
-- Adapted from mega65-core src/vhdl/mfm_gaps_to_bits.vhdl @ a9158930
--   (Paul Gardner-Stephen / MEGA65, LGPLv3). Our changes: no report/TextIO,
--   ports renamed to _i/_o, synchronous reset, and an invalid gap ("11")
--   clears the history and the queued bits, so that a loss of lock cannot
--   leave half a sync pattern behind.
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_mfm_gaps_to_bits is
  port (
    clk_i       : in  std_logic;
    rst_i       : in  std_logic;                       -- sync reset
    gap_valid_i : in  std_logic := '0';
    gap_class_i : in  unsigned(1 downto 0) := "11";
    bit_valid_o : out std_logic := '0';
    bit_o       : out std_logic := '0';
    sync_o      : out std_logic := '0'
  );
end entity physical_1581_mfm_gaps_to_bits;

architecture rtl of physical_1581_mfm_gaps_to_bits is
  signal last_bit       : std_logic := '0';
  signal check_sync     : std_logic := '0';
  -- Last four gap classes; the A1 sync is long, medium, long, medium = "10011001".
  signal recent_gaps    : unsigned(7 downto 0) := (others => '0');
  constant sync_gaps    : unsigned(7 downto 0) := "10011001";
  signal bit_queue      : std_logic_vector(1 downto 0) := "00";
  signal bits_queued    : integer range 0 to 2 := 0;
  signal last_gap_valid : std_logic := '0';
begin

  process (clk_i)
    variable state : unsigned(2 downto 0);
  begin
    if rising_edge(clk_i) then
      if rst_i = '1' then
        last_bit       <= '0';
        check_sync     <= '0';
        recent_gaps    <= (others => '0');
        bit_queue      <= "00";
        bits_queued    <= 0;
        last_gap_valid <= '0';
        bit_valid_o    <= '0';
        bit_o          <= '0';
        sync_o         <= '0';
      else
        last_gap_valid <= gap_valid_i;

        if gap_valid_i = '1' and last_gap_valid = '0' then
          if gap_class_i = "11" then
            -- Invalid class: drop lock. Clear the sync history and bit queue.
            recent_gaps <= (others => '0');
            bit_queue   <= "00";
            bits_queued <= 0;
            check_sync  <= '0';
          else
            -- Shift the class into the sync-detection history.
            recent_gaps(7 downto 2) <= recent_gaps(5 downto 0);
            recent_gaps(1 downto 0) <= gap_class_i;
            check_sync              <= '1';

            -- Decode data bit(s): state = last_bit & gap_class.
            state(2)          := last_bit;
            state(1 downto 0) := gap_class_i;
            case state is
              when "000" =>            -- last 0, short  -> 0
                bit_queue <= "00"; bits_queued <= 1;
              when "100" =>            -- last 1, short  -> 1
                bit_queue <= "11"; bits_queued <= 1;
              when "001" =>            -- last 0, medium -> 1
                bit_queue <= "11"; bits_queued <= 1;
              when "101" =>            -- last 1, medium -> 00
                bit_queue <= "00"; bits_queued <= 2;
              when "010" =>            -- last 0, long   -> 01
                bit_queue <= "01"; bits_queued <= 2;
              when "110" =>            -- last 1, long   -> 01
                bit_queue <= "01"; bits_queued <= 2;
              when others =>
                bits_queued <= 0;
            end case;
          end if;
        else
          check_sync <= '0';
        end if;

        -- Output stage: sync mark, or a queued bit, or idle.
        if (check_sync = '1') and (recent_gaps = sync_gaps) then
          sync_o      <= '1';
          bits_queued <= 0;
          bit_valid_o <= '0';
          last_bit    <= '1';         -- sync marks are $A1
        elsif bits_queued /= 0 then
          bit_valid_o  <= '1';
          bit_o        <= bit_queue(1);
          last_bit     <= bit_queue(1);
          bit_queue(1) <= bit_queue(0);
          bits_queued  <= bits_queued - 1;
        else
          sync_o      <= '0';
          bit_valid_o <= '0';
        end if;
      end if;
    end if;
  end process;

end architecture rtl;
