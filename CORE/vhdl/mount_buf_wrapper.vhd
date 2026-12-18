----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Mount buffer of one virtual drive: a window of QNICE into the disk image in HyperRAM
--
-- The Shell copies the whole disk image into this buffer when the user mounts it and serves the
-- requests of the drive from here (through vdrives.vhd). Only QNICE sees the buffer. A D81 has
-- 819,200 bytes, that is 200 RAMB36 per drive, and the FPGA has only 365. So the images live in
-- HyperRAM: C_HMAP_VD0 for drive 8, C_HMAP_VD1 for drive 9 (G_BASE_ADDRESS in mega65.vhd).
--
-- QNICE sees one byte per address in 4k windows and waits while the HyperRAM works.
-- qnice2hyperram turns each byte access into a word access and avm_fifo crosses into the HyperRAM
-- clock domain, both as in sw_cartridge_csr.vhd and sw_cartridge_wrapper.vhd. On the HyperRAM side
-- we are one of the four masters of the HyperRAM arbiter of the core in mega65.vhd.
-- Details: doc/developers/drives.md, section "Why the disk image is in HyperRAM"
--
-- done by MJoergen and sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity mount_buf_wrapper is
   generic (
      -- HyperRAM word address of the image (C_HMAP_VD0 or C_HMAP_VD1, see globals.vhd)
      G_BASE_ADDRESS : std_logic_vector(21 downto 0)
   );
   port (
      -- QNICE clock domain: device C_DEV_C64_MOUNT or C_DEV_C64_MOUNT2 (4k-window byte protocol)
      qnice_clk_i        : in  std_logic;
      qnice_rst_i        : in  std_logic;
      qnice_addr_i       : in  std_logic_vector(27 downto 0);
      qnice_data_i       : in  std_logic_vector(15 downto 0);
      qnice_ce_i         : in  std_logic;
      qnice_we_i         : in  std_logic;
      qnice_data_o       : out std_logic_vector(15 downto 0);
      qnice_wait_o       : out std_logic;

      -- HyperRAM clock domain: Avalon master, connect to the HyperRAM arbiter of the core
      hr_clk_i           : in  std_logic;
      hr_rst_i           : in  std_logic;
      hr_write_o         : out std_logic;
      hr_read_o          : out std_logic;
      hr_address_o       : out std_logic_vector(31 downto 0);
      hr_writedata_o     : out std_logic_vector(15 downto 0);
      hr_byteenable_o    : out std_logic_vector( 1 downto 0);
      hr_burstcount_o    : out std_logic_vector( 7 downto 0);
      hr_readdata_i      : in  std_logic_vector(15 downto 0);
      hr_readdatavalid_i : in  std_logic;
      hr_waitrequest_i   : in  std_logic
   );
end entity mount_buf_wrapper;

architecture synthesis of mount_buf_wrapper is

   signal qnice_hr_ce         : std_logic;
   signal qnice_hr_addr       : std_logic_vector(31 downto 0);
   signal qnice_hr_wait       : std_logic;
   signal qnice_hr_data       : std_logic_vector(15 downto 0);
   signal qnice_hr_byteenable : std_logic_vector( 1 downto 0);

   -- Avalon master in the QNICE clock domain, into avm_fifo
   signal qnice_avm_write         : std_logic;
   signal qnice_avm_read          : std_logic;
   signal qnice_avm_address       : std_logic_vector(31 downto 0);
   signal qnice_avm_writedata     : std_logic_vector(15 downto 0);
   signal qnice_avm_byteenable    : std_logic_vector( 1 downto 0);
   signal qnice_avm_burstcount    : std_logic_vector( 7 downto 0);
   signal qnice_avm_readdata      : std_logic_vector(15 downto 0);
   signal qnice_avm_readdatavalid : std_logic;
   signal qnice_avm_waitrequest   : std_logic;

begin

   -- QNICE byte window -> HyperRAM word (in the QNICE clock domain). Unlike sw_cartridge_csr.vhd,
   -- there are no CSR registers: the whole device is the image.

   qnice_hr_ce <= qnice_ce_i;

   -- Bit 0 of the byte address selects the byte lane, the rest is the word address
   qnice_hr_addr <= std_logic_vector(("00000" & unsigned(qnice_addr_i(27 downto 1))) +
                                     ("0000000000" & unsigned(G_BASE_ADDRESS)));

   qnice_hr_byteenable <= "10" when qnice_addr_i(0) = '1' else
                          "01";

   -- qnice2hyperram holds the wait signal until the read data is valid
   p_read : process (all)
   begin
      qnice_data_o <= x"0000";
      qnice_wait_o <= '0';
      if qnice_ce_i = '1' then
         qnice_wait_o <= qnice_hr_wait;
         if qnice_addr_i(0) = '1' then
            qnice_data_o <= x"00" & qnice_hr_data(15 downto 8);
         else
            qnice_data_o <= x"00" & qnice_hr_data(7 downto 0);
         end if;
      end if;
   end process p_read;

   i_qnice2hyperram : entity work.qnice2hyperram
      port map (
         clk_i                 => qnice_clk_i,
         rst_i                 => qnice_rst_i,
         s_qnice_wait_o        => qnice_hr_wait,
         s_qnice_address_i     => qnice_hr_addr,
         s_qnice_cs_i          => qnice_hr_ce,
         s_qnice_write_i       => qnice_we_i,
         -- The byte goes on both lanes, the byteenable selects one
         s_qnice_writedata_i   => qnice_data_i(7 downto 0) & qnice_data_i(7 downto 0),
         s_qnice_byteenable_i  => qnice_hr_byteenable,
         s_qnice_readdata_o    => qnice_hr_data,
         m_avm_write_o         => qnice_avm_write,
         m_avm_read_o          => qnice_avm_read,
         m_avm_address_o       => qnice_avm_address,
         m_avm_writedata_o     => qnice_avm_writedata,
         m_avm_byteenable_o    => qnice_avm_byteenable,
         m_avm_burstcount_o    => qnice_avm_burstcount,
         m_avm_readdata_i      => qnice_avm_readdata,
         m_avm_readdatavalid_i => qnice_avm_readdatavalid,
         m_avm_waitrequest_i   => qnice_avm_waitrequest
      ); -- i_qnice2hyperram

   -- Clock domain crossing QNICE <-> HyperRAM

   i_avm_fifo : entity work.avm_fifo
      generic map (
         G_WR_DEPTH     => 16,
         G_RD_DEPTH     => 16,
         G_FILL_SIZE    => 1,
         G_ADDRESS_SIZE => 32,
         G_DATA_SIZE    => 16
      )
      port map (
         s_clk_i               => qnice_clk_i,
         s_rst_i               => qnice_rst_i,
         s_avm_waitrequest_o   => qnice_avm_waitrequest,
         s_avm_write_i         => qnice_avm_write,
         s_avm_read_i          => qnice_avm_read,
         s_avm_address_i       => qnice_avm_address,
         s_avm_writedata_i     => qnice_avm_writedata,
         s_avm_byteenable_i    => qnice_avm_byteenable,
         s_avm_burstcount_i    => qnice_avm_burstcount,
         s_avm_readdata_o      => qnice_avm_readdata,
         s_avm_readdatavalid_o => qnice_avm_readdatavalid,
         m_clk_i               => hr_clk_i,
         m_rst_i               => hr_rst_i,
         m_avm_waitrequest_i   => hr_waitrequest_i,
         m_avm_write_o         => hr_write_o,
         m_avm_read_o          => hr_read_o,
         m_avm_address_o       => hr_address_o,
         m_avm_writedata_o     => hr_writedata_o,
         m_avm_byteenable_o    => hr_byteenable_o,
         m_avm_burstcount_o    => hr_burstcount_o,
         m_avm_readdata_i      => hr_readdata_i,
         m_avm_readdatavalid_i => hr_readdatavalid_i
      ); -- i_avm_fifo

end architecture synthesis;
