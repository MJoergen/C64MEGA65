----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65 (C64MEGA65)
--
-- Core-only polyphase filter coefficients as a QNICE-readable block RAM
--
-- The Shell ROM has only 28672 words, so the three HDMI filters that only this core uses are not
-- in it. make_rom.sh converts them from M2M/video_filters/ into video_filters.rom, and this block
-- RAM holds them as QNICE device C_DEV_C64_VFILTERS (read-only). _LHF_STREAM in m2m-rom.asm copies
-- a table word by word from here into the polyphase RAM of ascal. LANCZOS2_12 and SCAN_BR_110_80
-- stay in the Shell ROM, because LOAD_ASCAL_FLT of the framework loads them at start-up.
--
-- Slot layout (a contract with the C64_FLT_* constants in m2m-rom.asm and with make_rom.sh,
-- do not reorder):
--
--    slot 0, offset 0x000 : GS_Sharpness_050      ("Smooth")
--    slot 1, offset 0x100 : CRT_Sim_Composite_H   ("CRT (Composite)")
--    slot 2, offset 0x200 : CRT_Sim_SVideo_H      ("CRT (S-Video)")
--
-- Details: doc/developers/video.md, section "How the filters are loaded"
--
-- done by MJoergen and sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity video_filters is
   port (
      qnice_clk_i    : in  std_logic;
      qnice_addr_i   : in  std_logic_vector(9 downto 0);   -- 768 of 1024 words used
      qnice_data_o   : out std_logic_vector(15 downto 0)
   );
end entity video_filters;

architecture beh of video_filters is

   signal zero_addr  : std_logic_vector(9 downto 0)  := (others => '0');
   signal zero_data  : std_logic_vector(15 downto 0) := (others => '0');

begin

   -- Same primitive and the same QNICE-side timing that the C64 RAM device uses
   -- (FALLING_B: QNICE expects read/write to happen at the falling clock edge),
   -- so no wait-state is needed on the QNICE bus. Port A stays unused: unlike
   -- the other core devices this block is never read by the C64 side.
   i_filter_rom : entity work.dualport_2clk_ram
      generic map (
         ROM_PRELOAD       => true,
         ROM_FILE          => "../../CORE/vhdl/video_filters.rom",
         ROM_FILE_HEX      => false,     -- 16 binary digits per line, as qasm2rom writes
         ADDR_WIDTH        => 10,
         DATA_WIDTH        => 16,
         FALLING_A         => false,
         FALLING_B         => true
      )
      port map (
         -- unused port
         clock_a           => qnice_clk_i,
         address_a         => zero_addr,
         data_a            => zero_data,
         wren_a            => '0',
         q_a               => open,

         -- QNICE
         clock_b           => qnice_clk_i,
         address_b         => qnice_addr_i,
         data_b            => zero_data,
         wren_b            => '0',
         q_b               => qnice_data_o
      ); -- i_filter_rom

end architecture beh;
