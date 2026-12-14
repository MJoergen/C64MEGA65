----------------------------------------------------------------------------------
-- MiSTer2MEGA65 Framework
--
-- Testbench for the file browser: runs the firmware built from
-- browser_scroll_test.asm on the real QNICE CPU inside the real
-- qnice_wrapper.vhd, i.e. with the real device decoding and with the video RAM
-- of the on-screen menu wired like in framework.vhd and av_pipeline.vhd, and
-- writes what the firmware reports and the content of the video RAM to the
-- standard output. browser_scroll_test.py compares it.
-- Run with: python3 browser_scroll_test.py
--
-- This file contains two design units:
--
-- 1. An additional architecture of the UART of QNICE (entity bus_uart). It
--    wraps the real UART and is the one that is elaborated, because it is the
--    architecture of bus_uart that is analyzed last. The real UART ignores
--    write accesses to its first three registers; this architecture uses two
--    of them as report ports of the firmware:
--
--       write to 0xFF11   log port for data                           L <value>
--       write to 0xFF12   log port for markers                        M <value>
--       write to 0xFF13   the transmit register of the UART           U <value>
--
--    The transmitter is always reported as ready, and a character is only
--    written to the standard output: the firmware does not wait 4752 clock
--    cycles per character, and the real UART does not get to see it.
--
-- 2. The testbench browser_scroll_tb. Next to qnice_wrapper it contains the
--    video RAM of the on-screen menu, instantiated like i_osm_vram_vga in
--    av_pipeline.vhd and wired like in framework.vhd: QNICE writes it and reads
--    it through port A. When the firmware changes the second word of
--    M2M$CFD_DATA, the testbench reads the whole video RAM through port B, the
--    port of the video output (characters in bits 7 downto 0, attributes in bits
--    15 downto 8), and writes the chunks of 64 words that changed since the last
--    dump:
--
--       D <chunk> <64 words>  chunk of the video RAM (chunk n starts at 64 x n)
--       E <amount>            end of a dump: amount of changed chunks
--       X <result> <cycles>   end of the simulation: END, FATAL or TIMEOUT
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use std.textio.all;

architecture sim of bus_uart is

   signal real_en       : std_logic;
   signal real_data_out : std_logic_vector(15 downto 0);

begin

   -- The real UART does not get to see what is sent
   real_en <= '0' when uart_we = '1' else uart_en;

   i_real_uart : entity work.bus_uart(beh)
      generic map (
         DIVISOR        => DIVISOR
      )
      port map (
         clk            => clk,
         reset          => reset,
         rx             => rx,
         tx             => tx,
         rts            => rts,
         cts            => cts,
         uart_en        => real_en,
         uart_we        => uart_we,
         uart_reg       => uart_reg,
         uart_cpu_ws    => uart_cpu_ws,
         cpu_data_in    => cpu_data_in,
         cpu_data_out   => real_data_out
      ); -- i_real_uart

   -- Status register: Bit 1 = ready to transmit
   cpu_data_out <= real_data_out or x"0002" when uart_en = '1' and uart_we = '0' and uart_reg = "01"
              else real_data_out;

   -- Like the real UART, sample the write accesses of the CPU at the rising clock edge
   p_report : process (clk)
      variable line_v : line;
   begin
      if rising_edge(clk) then
         if reset = '0' and uart_en = '1' and uart_we = '1' and uart_reg /= "00" then
            case uart_reg is
               when "01"   => write(line_v, string'("L "));
               when "10"   => write(line_v, string'("M "));
               when others => write(line_v, string'("U "));
            end case;
            hwrite(line_v, cpu_data_in);
            writeline(output, line_v);
            if uart_reg = "10" then
               flush(output);
            end if;
         end if;
      end if;
   end process p_report;

end architecture sim;


library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;

library work;
use work.env1_globals.all;
use work.globals.all;

entity browser_scroll_tb is
generic (
   G_TIMEOUT : natural := 1000                     -- in milliseconds of simulated time
);
end entity browser_scroll_tb;

architecture sim of browser_scroll_tb is

   constant C_CLK_PERIOD   : time := 20 ns;        -- 50 MHz
   constant C_CHUNK        : natural := 64;        -- words per line of a dump

   signal clk              : std_logic := '0';
   signal rst              : std_logic := '1';
   signal done             : boolean   := false;

   signal gp_reg           : std_logic_vector(255 downto 0);

   -- QNICE device management
   signal ramrom_addr      : std_logic_vector(27 downto 0);
   signal ramrom_data_out  : std_logic_vector(15 downto 0);

   -- Video RAM of the on-screen menu
   signal vram_data        : std_logic_vector(15 downto 0);
   signal vram_we          : std_logic;
   signal vram_attr_we     : std_logic;
   signal video_clk        : std_logic := '0';
   signal video_addr       : std_logic_vector(VRAM_ADDR_WIDTH - 1 downto 0) := (others => '0');
   signal video_data       : std_logic_vector(15 downto 0);

begin

   clk <= not clk after C_CLK_PERIOD / 2 when not done;

   dut : entity work.qnice_wrapper
      generic map (
         G_BOARD                   => "browser_scroll_tb"
      )
      port map (
         clk_i                     => clk,
         rst_i                     => rst,
         uart_rxd_i                => '1',
         uart_txd_o                => open,
         sd_reset_o                => open,
         sd_clk_o                  => open,
         sd_mosi_o                 => open,
         sd_miso_i                 => '1',
         sd_cd_i                   => '1',
         sd2_reset_o               => open,
         sd2_clk_o                 => open,
         sd2_mosi_o                => open,
         sd2_miso_i                => '1',
         sd2_cd_i                  => '1',
         paddle_i                  => "0000",
         paddle_drain_o            => open,
         qnice_osm_cfg_enable_o    => open,
         qnice_osm_cfg_xy_o        => open,
         qnice_osm_cfg_dxdy_o      => open,
         qnice_hdmax_i             => (others => '0'),
         qnice_vdmax_i             => (others => '0'),
         qnice_h_pixels_i          => (others => '0'),
         qnice_v_pixels_i          => (others => '0'),
         qnice_h_pulse_i           => (others => '0'),
         qnice_h_bp_i              => (others => '0'),
         qnice_h_fp_i              => (others => '0'),
         qnice_v_pulse_i           => (others => '0'),
         qnice_v_bp_i              => (others => '0'),
         qnice_v_fp_i              => (others => '0'),
         qnice_h_freq_i            => (others => '0'),
         qnice_ascal_mode_i        => "00",
         qnice_ascal_polyphase_i   => '0',
         qnice_ascal_triplebuf_i   => '0',
         qnice_flip_joyports_i     => '0',
         qnice_osm_control_m_o     => open,
         qnice_gp_reg_o            => gp_reg,
         qnice_csr_reset_o         => open,
         qnice_csr_pause_o         => open,
         qnice_csr_keyboard_on_o   => open,
         qnice_csr_joy1_on_o       => open,
         qnice_csr_joy2_on_o       => open,
         qnice_ascal_mode_o        => open,
         qnice_poly_wr_o           => open,
         qnice_vram_data_i         => vram_data,
         qnice_vram_we_o           => vram_we,
         qnice_vram_attr_we_o      => vram_attr_we,
         qnice_qnice_keys_n_i      => (others => '1'),
         qnice_pot1_x_n_o          => open,
         qnice_pot1_y_n_o          => open,
         qnice_pot2_x_n_o          => open,
         qnice_pot2_y_n_o          => open,
         qnice_avm_write_o         => open,
         qnice_avm_read_o          => open,
         qnice_avm_address_o       => open,
         qnice_avm_writedata_o     => open,
         qnice_avm_byteenable_o    => open,
         qnice_avm_burstcount_o    => open,
         qnice_avm_readdata_i      => (others => '0'),
         qnice_avm_readdatavalid_i => '0',
         qnice_avm_waitrequest_i   => '0',
         qnice_pps_i               => '0',
         qnice_hdmi_clk_freq_i     => (others => '0'),
         qnice_hr_count_long_i     => (others => '0'),
         qnice_hr_count_short_i    => (others => '0'),
         qnice_i2c_wait_i          => '0',
         qnice_i2c_ce_o            => open,
         qnice_i2c_we_o            => open,
         qnice_i2c_rd_data_i       => (others => '0'),
         qnice_rtc_wait_i          => '0',
         qnice_rtc_ce_o            => open,
         qnice_rtc_we_o            => open,
         qnice_rtc_rd_data_i       => (others => '0'),
         qnice_ramrom_dev_o        => open,
         qnice_ramrom_addr_o       => ramrom_addr,
         qnice_ramrom_data_out_o   => ramrom_data_out,
         qnice_ramrom_data_in_i    => x"EEEE",
         qnice_ramrom_ce_o         => open,
         qnice_ramrom_we_o         => open,
         qnice_ramrom_wait_i       => '0'
      ); -- dut

   ---------------------------------------------------------------------------------------------------------------
   -- Video RAM of the on-screen menu: characters in bits 7 downto 0, attributes in bits 15 downto 8
   -- (see i_osm_vram_vga in av_pipeline.vhd and the port map of i_av_pipeline in framework.vhd)
   ---------------------------------------------------------------------------------------------------------------

   i_osm_vram : entity work.dualport_2clk_ram_byteenable
      generic map (
         G_ADDR_WIDTH      => VRAM_ADDR_WIDTH,
         G_DATA_WIDTH      => 16,
         G_FALLING_A       => true  -- QNICE expects read/write to happen at the falling clock edge
      )
      port map (
         a_clk_i           => clk,
         a_address_i       => ramrom_addr(VRAM_ADDR_WIDTH - 1 downto 0),
         a_data_i          => ramrom_data_out(7 downto 0) & ramrom_data_out(7 downto 0),
         a_wren_i          => vram_attr_we or vram_we,
         a_byteenable_i    => vram_attr_we & vram_we,
         a_q_o             => vram_data,

         b_clk_i           => video_clk,
         b_address_i       => video_addr,
         b_q_o             => video_data
      ); -- i_osm_vram

   -- Reads the whole video RAM like the video output does, i.e. via port B, and writes the chunks that changed
   -- since the last dump. The dump takes less than half a clock cycle of QNICE.
   p_vram_dump : process
      type     vram_t is array (0 to 2 ** VRAM_ADDR_WIDTH - 1) of std_logic_vector(15 downto 0);
      variable shadow_v  : vram_t := (others => (others => '0'));
      variable chunk_v   : vram_t;
      variable changed_v : natural;
      variable diff_v    : boolean;
      variable line_v    : line;
   begin
      wait on gp_reg(31 downto 16);
      if rst = '0' and not is_x(gp_reg(31 downto 16)) and gp_reg(31 downto 16) /= x"0000" then
         for i in vram_t'range loop
            video_addr <= std_logic_vector(to_unsigned(i, VRAM_ADDR_WIDTH));
            video_clk  <= '0';
            wait for 1 ps;
            video_clk  <= '1';
            wait for 1 ps;
            chunk_v(i) := video_data;
         end loop;
         video_clk <= '0';
         changed_v := 0;
         for c in 0 to vram_t'length / C_CHUNK - 1 loop
            diff_v := false;
            for i in c * C_CHUNK to c * C_CHUNK + C_CHUNK - 1 loop
               if chunk_v(i) /= shadow_v(i) then
                  diff_v := true;
               end if;
            end loop;
            if diff_v then
               changed_v := changed_v + 1;
               write(line_v, string'("D "));
               write(line_v, c);
               for i in c * C_CHUNK to c * C_CHUNK + C_CHUNK - 1 loop
                  write(line_v, ' ');
                  hwrite(line_v, chunk_v(i));
                  shadow_v(i) := chunk_v(i);
               end loop;
               writeline(output, line_v);
            end if;
         end loop;
         write(line_v, string'("E "));
         write(line_v, changed_v);
         writeline(output, line_v);
      end if;
   end process p_vram_dump;

   ---------------------------------------------------------------------------------------------------------------
   -- Reset and end of the simulation: the firmware writes its result to the first word of M2M$CFD_DATA
   ---------------------------------------------------------------------------------------------------------------

   p_control : process
      variable line_v : line;
   begin
      rst <= '1';
      wait for 10 * C_CLK_PERIOD;
      rst <= '0';

      wait until gp_reg(15 downto 0) = x"600D" or gp_reg(15 downto 0) = x"DEAD" for G_TIMEOUT * 1 ms;
      wait for 10 * C_CLK_PERIOD;

      if gp_reg(15 downto 0) = x"600D" then
         write(line_v, string'("X END "));
      elsif gp_reg(15 downto 0) = x"DEAD" then
         write(line_v, string'("X FATAL "));
      else
         write(line_v, string'("X TIMEOUT "));
      end if;
      write(line_v, natural(now / C_CLK_PERIOD));
      writeline(output, line_v);
      flush(output);

      done <= true;
      wait;
   end process p_control;

end architecture sim;
