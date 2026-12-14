----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- This is a replacement for MiSTer's cartridge.v file. The reason for the replacement
-- is that we use a different mapping from Bank Number to HyperRAM address.
--
-- done by MJoergen in 2023 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

entity cartridge is
  port (
    clk_i          : in    std_logic;
    rst_i          : in    std_logic;

    -- From CRT file
    cart_loading_i : in    std_logic;
    cart_id_i      : in    std_logic_vector(15 downto 0);
    cart_exrom_i   : in    std_logic_vector( 7 downto 0);
    cart_game_i    : in    std_logic_vector( 7 downto 0);
    cart_size_i    : in    std_logic_vector(22 downto 0);

    -- From C64
    ioe_i          : in    std_logic;
    iof_i          : in    std_logic;
    wr_en_i        : in    std_logic;
    wr_data_i      : in    std_logic_vector( 7 downto 0);
    addr_i         : in    std_logic_vector(15 downto 0);

    -- To crt_cacher
    bank_lo_o      : out   std_logic_vector( 6 downto 0);
    bank_hi_o      : out   std_logic_vector( 6 downto 0);

    -- To C64
    ioe_wr_ena_o   : out   std_logic; -- 1: $DExx contains RAM, 0: $DExx read mirrors $9Exx
    iof_wr_ena_o   : out   std_logic; -- 1: $DFxx contains RAM, 0: $DFxx read mirrors $9Fxx
    io_rom_o       : out   std_logic;
    io_ext_o       : out   std_logic;
    io_data_o      : out   std_logic_vector(7 downto 0);
    exrom_o        : out   std_logic;
    game_o         : out   std_logic;
    roml_we_o      : out   std_logic;

    freeze_key_i   : in    std_logic;

    -- suppress_freeze_i: '1' means the NMI must fire WITHOUT triggering cart-freeze entry.
    -- Used to model the C64 RESTORE key, which fires NMI but doesn't enter freezer mode.
    -- Replaces MiSTer's mod_key (a separate Win-key modifier with the same semantics).
    -- On MEGA65 it's driven directly from RESTORE.
    suppress_freeze_i : in std_logic;

    nmi_o          : out   std_logic;
    nmi_ack_i      : in    std_logic
  );
end entity cartridge;

architecture synthesis of cartridge is

  signal cart_disable : std_logic;
  signal allow_freeze : std_logic;
  signal saved_d6     : std_logic;
  signal ioe_ena      : std_logic;
  signal iof_ena      : std_logic;
  signal freeze_armed : std_logic; -- FC3: distinguishes freeze-button NMI from $DFFF bit-6 software NMI

  signal old_freeze : std_logic := '0';
  signal old_nmiack : std_logic := '0';
  signal freeze_req : std_logic;
  signal freeze_ack : std_logic;
  signal freeze_crt : std_logic;

begin

  freeze_req <= not old_freeze and freeze_key_i;
  freeze_ack <= nmi_o and not old_nmiack and nmi_ack_i;
  freeze_crt <= freeze_ack and freeze_armed and not suppress_freeze_i;

  cartridge_proc : process (clk_i)
  begin
    if rising_edge(clk_i) then
      io_rom_o   <= (ioe_i and ioe_ena) or
                    (iof_i and iof_ena);
      io_ext_o   <= '0';
      io_data_o  <= X"FF";

      old_freeze <= freeze_key_i;
      if freeze_req = '1' and (allow_freeze = '1' or suppress_freeze_i = '1') then
        nmi_o        <= '1';
        freeze_armed <= '1';
      end if;
      old_nmiack <= nmi_ack_i;
      if freeze_ack = '1' then
        nmi_o        <= '0';
        freeze_armed <= '0';
      end if;

      if cart_loading_i = '1' then
        ioe_ena      <= '0';
        iof_ena      <= '0';
        game_o       <= '1';
        exrom_o      <= '1';
        bank_lo_o    <= (others => '0');
        bank_hi_o    <= (others => '0');
        nmi_o        <= '0';
        allow_freeze <= '1';
        saved_d6     <= '0';
        ioe_wr_ena_o <= '0';
        iof_wr_ena_o <= '0';
        roml_we_o    <= '0'; -- only Action Replay and Super Snapshot V5 write to ROML
        freeze_armed <= '0';
      end if;

      case to_integer(unsigned(cart_id_i)) is

        when 0 =>
          -- Generic 8k, 16k, or ultimax cartridge
          -- No bank swapping
          game_o    <= cart_game_i(0);
          exrom_o   <= cart_exrom_i(0);
          bank_lo_o <= (others => '0');
          bank_hi_o <= (others => '0');

        when 1 =>
          -- Action Replay v4+ - (32k 4x8k banks + 8K RAM)
          -- controlled by DE00
          --
          -- The freeze button puts the cartridge into its freeze mode: the mode bits of $DE00 (GAME, EXROM, RAM)
          -- are without effect until the software writes bit 6, and the button is ignored until then. The
          -- Restore key raises nmi_o as well, but a real Action Replay does not notice that key, so it must
          -- not lock the mode bits: with them locked, the cartridge is stuck from the first press of Restore
          -- on, because its software sets bit 6 only when it leaves the freezer. Like freeze_crt, the lock
          -- looks at the level of the Restore key (suppress_freeze_i) while nmi_o is set, i.e. until the CPU
          -- acknowledges the NMI, which it does within a few cycles of the press. If the acknowledge comes
          -- only after the key is up again (the CPU held by a long DMA, or the NMI line already low), a press
          -- of Restore still counts as a press of the freeze button, here and in freeze_crt.
          if nmi_o = '1' and suppress_freeze_i = '0' then
            allow_freeze <= '0';
          end if;
          if cart_disable = '1' then
            exrom_o      <= '1';
            game_o       <= '1';
            iof_ena      <= '0';
            iof_wr_ena_o <= '0';
            roml_we_o    <= '0';
            allow_freeze <= '1';
          else
            if ioe_i = '1' and wr_en_i = '1' then
              cart_disable <= wr_data_i(2);
              bank_lo_o    <= "00000" & wr_data_i(4 downto 3);
              bank_hi_o    <= "00000" & wr_data_i(4 downto 3);

              if wr_data_i(6) or allow_freeze then
                allow_freeze <= '1';
                game_o       <= not wr_data_i(0);
                exrom_o      <= wr_data_i(1);
                iof_wr_ena_o <= wr_data_i(5);
                roml_we_o    <= wr_data_i(5);
                if wr_data_i(5) then
                  bank_lo_o <= (others => '0');
                end if;
              end if;
            end if;
          end if;
          if cart_loading_i = '1' or freeze_crt = '1' then
            cart_disable <= '0';
            exrom_o      <= '1';
            game_o       <= '0';
            roml_we_o    <= '0';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
            iof_wr_ena_o <= '0';
            iof_ena      <= '1';
            if cart_loading_i = '1' then
              exrom_o <= '0';
              game_o  <= '1';
            end if;
          end if;

        when 3 =>
          -- Final Cart III - (64k 4x16k banks)
          -- all banks @ $8000-$BFFF - switching by $DFFF
          if cart_disable = '0' then
            if iof_i = '1' and wr_en_i = '1' and addr_i(7 downto 0) = X"FF" then
              bank_lo_o <= "00000" & wr_data_i(1 downto 0);
              bank_hi_o <= "00000" & wr_data_i(1 downto 0);
              exrom_o   <= wr_data_i(4);
              game_o    <= wr_data_i(5);
              saved_d6  <= wr_data_i(6);
              if freeze_key_i = '0' and saved_d6 = '1' and wr_data_i(6) = '0' then
                nmi_o <= '1';
              end if;
              if wr_data_i(6) = '1' then
                allow_freeze <= '1';
              end if;
              cart_disable <= wr_data_i(7);
            end if;
          else
            -- cart hidden by $DFFF bit 7: $DExx/$DFxx must stop responding (cf. VICE fc3_reg_enabled)
            ioe_ena <= '0';
            iof_ena <= '0';
          end if;
          if freeze_crt = '1' then
            cart_disable <= '0';
            exrom_o      <= '1';
            game_o       <= '0';
            allow_freeze <= '0';
            ioe_ena      <= '1'; -- freeze re-enables the cart even if hidden via bit 7
            iof_ena      <= '1';
          end if;
          if cart_loading_i = '1' then
            game_o       <= '0';
            exrom_o      <= '0';
            cart_disable <= '0';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
            ioe_ena      <= '1';
            iof_ena      <= '1';
          end if;

        when 4 =>
          -- Simons BASIC
          -- One low 8k bank, one upper 8k bank which is enabled or disabled
          -- by reading or writing the IO area respectively
          if ioe_i = '1' then
            game_o <= not wr_en_i;
          end if;
          if cart_loading_i = '1' then
            game_o    <= '0';
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
            bank_hi_o <= (others => '0');
          end if;

        when 5 =>
          -- Ocean Type 1 - (game=0, exrom=0, 128k,256k or 512k in 8k banks)
          -- BANK is written to lower 6 bits of $DE00 - bit 8 is always set
          -- best to mirror banks at $8000 and $A000
          if ioe_i = '1' and wr_en_i = '1' then
            bank_lo_o <= "0" & wr_data_i(5 downto 0);
            -- ROMH is only used for Ocean Type A
            if game_o = '0' then
              bank_hi_o <= "0" & wr_data_i(5 downto 0);
            end if;
          end if;
          -- Autodetect Ocean Type B (512k)
          -- Only $8000 is used, while $A000 is RAM
          if cart_loading_i = '1' then
            if to_integer(unsigned(cart_size_i)) >= 512 * 1024 then
              game_o <= '1';
            else
              game_o <= '0';
            end if;
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
            bank_hi_o <= (others => '0');
          end if;

        when 7 =>
          -- PowerPlay, FunPlay
          if ioe_i = '1' and wr_en_i = '1' then
            bank_lo_o <= "0" & wr_data_i(5 downto 0);
            if wr_data_i(7 downto 6) & wr_data_i(2 downto 1) = "1011" then
              exrom_o <= '1';
            end if;
            if wr_data_i(7 downto 6) & wr_data_i(2 downto 1) = "0000" then
              exrom_o <= '0';
            end if;
          end if;
          if cart_loading_i = '1' then
            game_o  <= '1';
            exrom_o <= '0';
          end if;

        when 8 =>
          -- "Super Games"
          if iof_i = '1' and wr_en_i = '1' and cart_disable = '0' then
            bank_lo_o    <= "00000" & wr_data_i(1 downto 0);
            bank_hi_o    <= "00000" & wr_data_i(1 downto 0);
            game_o       <= wr_data_i(2);
            exrom_o      <= wr_data_i(2);
            cart_disable <= wr_data_i(3);
          end if;
          if cart_loading_i = '1' then
            cart_disable <= '0';
            exrom_o      <= '0';
            game_o       <= '0';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
          end if;

        when 15 =>
          -- C64GS - (game=1, exrom=0, 64 banks by 8k)
          -- 8k config
          -- Reading from IOE ($DE00 $DEFF) switches to bank 0
          game_o  <= '1';
          exrom_o <= '0';
          if ioe_i = '1' and wr_en_i = '0' then
            bank_lo_o <= (others => '0');
          end if;
          if ioe_i = '1' and wr_en_i = '1' then
            bank_lo_o <= "0" & addr_i(5 downto 0);
          end if;

        when 17 =>
          -- Dinamic - (game=1, exrom=0, 16 banks by 8k)
          game_o  <= '1';
          exrom_o <= '0';
          if ioe_i = '1' and wr_en_i = '0' then
            bank_lo_o <= "000" & addr_i(3 downto 0);
          end if;

        when 19 =>
          -- Magic Desk - (game=1, exrom=0, up to 128 8k banks)
          if ioe_i = '1' and wr_en_i = '1' then
            bank_lo_o <= wr_data_i(6 downto 0);
            exrom_o   <= wr_data_i(7);
          end if;
          if cart_loading_i = '1' then
            game_o    <= '1';
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
            bank_hi_o <= (others => '0');
          end if;

        when 20 =>
          -- Super Snapshot V5

          -- Following comment copied from VICE:
          -- - 64K ROM,8*8K Banks (4*16k)
          -- - 32K RAM,4*8K Banks (8k stock, 32k optional)
          --
          -- note: apparently the hardware supports 128k ROMs too, but no such dump exists.
          --
          -- io1: (read)
          --     cart ROM mirror from current 9e00-9eff page. RAM can NOT be mirrored here!
          --
          -- io1 (write)
          --
          -- there is one register mirrored from de00-deff (the software uses de00/de01)
          --
          -- bit 6-7  not connected
          -- bit 5    rom/ram bank bit2 (address line 16) (unused, for 128k ROM)
          -- bit 4    rom/ram bank bit1 (address line 15)
          -- bit 3    !rom enable (0: enabled, 1: disabled)
          --          note: disabling ROM also disables this register
          -- bit 2    rom/ram bank bit0 (address line 14)
          -- bit 1    !ram enable (0: enabled, 1: disabled), !EXROM (0: high, 1: low)
          -- bit 0    GAME (0: low, 1: high)

          if ioe_i = '1' and wr_en_i = '1' and cart_disable = '0' and freeze_crt = '0' then
            roml_we_o    <= not wr_data_i(1);
            bank_lo_o    <= "0000" & wr_data_i(5 downto 4) & wr_data_i(2);
            bank_hi_o    <= "0000" & wr_data_i(5 downto 4) & wr_data_i(2);
            game_o       <= wr_data_i(0) or wr_data_i(3);
            exrom_o      <= (not wr_data_i(1)) or wr_data_i(3);
            ioe_wr_ena_o <= wr_data_i(3);
            ioe_ena      <= not wr_data_i(3);
            cart_disable <= wr_data_i(3);
          end if;

          if cart_loading_i = '1' or freeze_crt = '1' then
            -- Start up in ultimax mode
            roml_we_o    <= '1';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
            game_o       <= '0';
            exrom_o      <= '1';
            ioe_wr_ena_o <= '0';
            ioe_ena      <= '1';
            cart_disable <= '0';
          end if;

        when 21 =>
          -- COMAL 80 - (game=0, exrom=0 = 4 16k banks)
          if ioe_i = '1' and wr_en_i = '1' then
            bank_lo_o <= "00000" & wr_data_i(1 downto 0);
            bank_hi_o <= "00000" & wr_data_i(1 downto 0);
            exrom_o   <= wr_data_i(6);
            game_o    <= wr_data_i(6);
          end if;
          if cart_loading_i = '1' then
            game_o       <= '0';
            exrom_o      <= '0';
            cart_disable <= '0';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
          end if;

        when 22 =>
          -- Waterloo Structured BASIC (game=1, exrom=0, two 8k banks)
          if ioe_i = '1' then
            bank_lo_o <= "000000" & addr_i(1);
            exrom_o   <= addr_i(0);
          end if;
          if cart_loading_i = '1' then
            game_o    <= '1';
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
            bank_hi_o <= (others => '0');
          end if;

        when 28 =>
          -- Mikro Assembler - (game=1, exrom=0, one 8k bank, $9e00-$9fff
          -- mirrored at $de00-$dfff)
          if cart_loading_i = '1' then
            game_o       <= '1';
            exrom_o      <= '0';
            cart_disable <= '0';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
            ioe_wr_ena_o <= '0';
            iof_wr_ena_o <= '0';
            ioe_ena      <= '1';
            iof_ena      <= '1';
          end if;

        when 32 =>
          -- EASYFLASH - 1mb 128x8k/64x16k, XBank format(33) looks the same
          -- upd: original Easyflash(32) boots in ultimax mode.
          if ioe_i = '1' and wr_en_i = '1' then
            if addr_i(1) = '1' then
              game_o  <= (not wr_data_i(0)) and wr_data_i(2); -- assume jumper in boot position bit2=0 -> game=0
              exrom_o <= not wr_data_i(1);
            else
              bank_lo_o <= "0" & wr_data_i(5 downto 0);
              bank_hi_o <= "0" & wr_data_i(5 downto 0);
            end if;
          end if;
          if cart_loading_i = '1' then
            iof_ena      <= '1';
            game_o       <= '0';
            exrom_o      <= '1';
            bank_lo_o    <= (others => '0');
            bank_hi_o    <= (others => '0');
            iof_wr_ena_o <= '1';
          end if;

        when 60 =>
          -- GMod2
          -- Access to EEPROM just gives 'ready' back.
          -- This is a hack to allow games to proceed when they access the EEPROM.
          io_ext_o  <= ioe_i and not wr_en_i;
          io_data_o <= X"80";
          if ioe_i = '1' and wr_en_i = '1' then
            exrom_o   <= wr_data_i(6);
            bank_lo_o <= "0" & wr_data_i(5 downto 0);
          end if;
          if cart_loading_i = '1' then
            game_o    <= '1';
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
          end if;

        when 83 =>
          -- BMP-Data Turbo 2000, (game=0, exrom=0, one 16k bank)
          if wr_en_i = '1' then
            if ioe_i = '1' then
              game_o  <= '0';
              exrom_o <= '0';
            elsif iof_i = '1' then
              game_o  <= '1';
              exrom_o <= '1';
            end if;
          end if;
          if cart_loading_i = '1' then
            game_o    <= '0';
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
            bank_hi_o <= (others => '0');
          end if;

        when 85 =>
          -- Magic Desk 16K / MD2 - (game=0, exrom=0, up to 128 16k banks)
          if ioe_i = '1' and wr_en_i = '1' then
            bank_lo_o <= wr_data_i(6 downto 0);
            bank_hi_o <= wr_data_i(6 downto 0);
            game_o    <= wr_data_i(7);
            exrom_o   <= wr_data_i(7);
          end if;
          if cart_loading_i = '1' then
            game_o    <= '0';
            exrom_o   <= '0';
            bank_lo_o <= (others => '0');
            bank_hi_o <= (others => '0');
          end if;

        when others =>
          null;

      end case;

      if rst_i = '1' then
        ioe_ena      <= '0';
        iof_ena      <= '0';
        game_o       <= '1';
        exrom_o      <= '1';
        bank_lo_o    <= (others => '0');
        bank_hi_o    <= (others => '0');
        nmi_o        <= '0';
        allow_freeze <= '1'; -- Allow RESTORE key to generate NMI
        saved_d6     <= '0';
        ioe_wr_ena_o <= '0';
        iof_wr_ena_o <= '0';
        roml_we_o    <= '0';
        freeze_armed <= '0';
      end if;
    end if;
  end process cartridge_proc;

end architecture synthesis;

