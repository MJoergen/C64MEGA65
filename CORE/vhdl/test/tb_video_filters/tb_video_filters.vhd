-------------------------------------------------------------------------------
-- tb_video_filters: the ROM of the three polyphase filters that only the C64 core has
--
-- video_filters.vhd is a read-only QNICE block RAM. The bench reads all 768 words the
-- way QNICE does (port B on the falling edge, one address per cycle) and prints them
-- as "<index> <value>" in decimal. Compare the output with the .DW rows (hex) of
-- the files in M2M/video_filters/: slot 0 (words 0 to 255) GS_Sharpness_050, slot 1
-- CRT_Sim_Composite_H, slot 2 CRT_Sim_SVideo_H. This shows the format of
-- video_filters.rom, the bit order of the textio preload, the slot offsets and the
-- registered read without a bitstream. The bench checks nothing by itself.
--
-- Run it from CORE/vhdl: the ROM_FILE path in video_filters.vhd is relative and has to
-- resolve as in synthesis.
--
--   cd CORE/vhdl
--   W=$(mktemp -d)
--   ghdl -a --std=08 --workdir=$W ../../M2M/vhdl/tdp_ram.vhd \
--        ../../M2M/vhdl/2port2clk_ram.vhd video_filters.vhd \
--        test/tb_video_filters/tb_video_filters.vhd
--   ghdl --elab-run --std=08 --workdir=$W tb_video_filters --stop-time=100us
--   rm -f tb_video_filters e~tb_video_filters.o
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

entity tb_video_filters is
end entity tb_video_filters;

architecture sim of tb_video_filters is
   signal clk   : std_logic := '0';
   signal addr  : std_logic_vector(9 downto 0) := (others => '0');
   signal data  : std_logic_vector(15 downto 0);
   signal done  : boolean := false;
begin

   clk <= not clk after 5 ns when not done else '0';

   dut : entity work.video_filters
      port map (
         qnice_clk_i  => clk,
         qnice_addr_i => addr,
         qnice_data_o => data
      );

   stim : process
      variable l : line;
      variable v : integer;
   begin
      -- port B is a falling-edge read, so present the address, wait for the
      -- falling edge to latch it, then sample after the output register settles
      for i in 0 to 767 loop
         addr <= std_logic_vector(to_unsigned(i, 10));
         wait until falling_edge(clk);
         wait for 1 ns;
         v := to_integer(unsigned(data));
         write(l, i);
         write(l, string'(" "));
         write(l, v);
         writeline(output, l);
      end loop;
      done <= true;
      wait;
   end process stim;

end architecture sim;
