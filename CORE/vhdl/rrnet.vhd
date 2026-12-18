-- ----------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Simulates the CS8900A ethernet chip of an RR-Net cartridge
--
-- Datasheet: https://www.mi.fu-berlin.de/inf/groups/ag-tech/projects/ScatterWeb/moduleComponents/EWS_CS8900.pdf
-- Only I/O Space Operation is supported, see section 4.10 in datasheet.
--
-- Register map as the C64 sees it (Little-Endian format). The RR-Net inverts A3, so the two halves
-- of the I/O space of the chip are swapped, and $DE00/01 does not reach us.
-- DE02 - DE03 : PacketPage Pointer (byte address)
-- DE04 - DE05 : PacketPage Data (bits 15-0)
-- DE06 - DE07 : PacketPage Data (bits 31-16). NOT USED
-- DE08 - DE09 : Receive/Transmit Data (bits 15-0)
-- DE0A - DE0B : Receive/Transmit Data (bits 31-16). NOT USED
-- DE0C - DE0D : Transmit Command
-- DE0E - DE0F : Transmit Length
--
-- PacketPage Address Map (byte address):
-- 0000 - 0045 : Bus Interface Registers
-- 0100 - 013F : Status and Control Registers
-- 0140 - 014F : Initiate Transmit Registers
-- 0150 - 015D : Address Filter Registers
-- 0400        : Receive Frame Location: RxStatus, RxLength, frame without FCS from $0404 on
-- 0A00        : Transmit Frame Location
--
-- The whole PacketPage is a RAM. A few status bits are "live": a CPU read takes them from the
-- state of the model and not from the RAM (Rdy4TxNOW and TxBidErr in BusST, RxOK in RxEvent).
-- We hold one received frame at a time. Port B of the RAM is shared by the transmitter, the
-- receiver and the reads through $DE08/09, so a driver must not send while it reads a frame.
-- Details: doc/developers/rr-net.md
--
-- done by MJoergen in 2026 and licensed under GPL v3
-- ----------------------------------------------------------


library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

entity rrnet is
  generic (
    G_DEBUG : boolean := false
  );
  port (
    -- CPU interface @ 32 MHz.
    -- cs_i must be deasserted between two accesses and asserted for at least two clock cycles,
    -- and addr_i, we_i, and wr_data_i must not change while cs_i is asserted.
    clk_i             : in    std_logic;
    rst_i             : in    std_logic;
    cs_i              : in    std_logic;                    -- Chip Select. Connect to IO1 ($DExx)
    addr_i            : in    std_logic_vector(7 downto 0);
    we_i              : in    std_logic;
    wr_data_i         : in    std_logic_vector(7 downto 0);
    rd_data_o         : out   std_logic_vector(7 downto 0);

    -- Ethernet interface: byte streams with a valid/ready handshake in the same clock domain.
    -- eth_wrapper.vhd connects them to the FIFOs in front of the MAC. Received frames come
    -- without the FCS, and the MAC appends the FCS to a frame that we send. Once we started to
    -- send a frame, the next byte must be there in time, or the MAC aborts the frame.
    eth_rx_ready_o    : out   std_logic;                    -- We can take a byte
    eth_rx_valid_i    : in    std_logic;                    -- A received byte is there
    eth_rx_last_i     : in    std_logic;                    -- Last byte of frame
    eth_rx_data_i     : in    std_logic_vector(7 downto 0); -- Received byte
    eth_tx_ready_i    : in    std_logic;                    -- The TX FIFO can take a byte
    eth_tx_valid_o    : out   std_logic;                    -- Client presents a byte
    eth_tx_last_o     : out   std_logic;                    -- Client marks the last byte
    eth_tx_data_o     : out   std_logic_vector(7 downto 0); -- Byte to transmit
    eth_rx_cnt_drop_i : in    std_logic_vector(15 downto 0) -- Number of Rx frames dropped (e.g. FIFO overrun or bad CRC)
  );
end entity rrnet;

architecture rtl of rrnet is

  -- CPU-side I/O register offsets (relative to $DE00)
  constant C_PP_PTR     : unsigned(7 downto 0)                         := X"02";
  constant C_PP_DATA_0  : unsigned(7 downto 0)                         := X"04";
  constant C_PP_DATA_1  : unsigned(7 downto 0)                         := X"06"; -- Not used
  constant C_RXTX_REG_0 : unsigned(7 downto 0)                         := X"08";
  constant C_RXTX_REG_1 : unsigned(7 downto 0)                         := X"0A"; -- Not used
  constant C_TX_CMD     : unsigned(7 downto 0)                         := X"0C";
  constant C_TX_LENGTH  : unsigned(7 downto 0)                         := X"0E";

  -- PacketPage buffer locations (byte addresses in RAM)
  constant C_RX_BUF_START : unsigned(11 downto 0)                      := X"400";
  constant C_TX_BUF_START : unsigned(11 downto 0)                      := X"A00";

  -- Word addresses (byte address / 2) of the registers that do more than store a value
  constant C_PP_RX_CFG_ADDR    : unsigned(11 downto 1)                 := to_unsigned(16#102# / 2, 11);
  constant C_PP_SELF_CTL_ADDR  : unsigned(11 downto 1)                 := to_unsigned(16#114# / 2, 11);
  constant C_PP_RX_EVENT_ADDR  : unsigned(11 downto 1)                 := to_unsigned(16#124# / 2, 11);
  constant C_PP_LINE_ST_ADDR   : unsigned(11 downto 1)                 := to_unsigned(16#134# / 2, 11);
  constant C_PP_BUS_ST_ADDR    : unsigned(11 downto 1)                 := to_unsigned(16#138# / 2, 11);
  constant C_PP_TX_CMD_ADDR    : unsigned(11 downto 1)                 := to_unsigned(16#144# / 2, 11);
  constant C_PP_TX_LENGTH_ADDR : unsigned(11 downto 1)                 := to_unsigned(16#146# / 2, 11);
  constant C_PP_AF_IA_ADDR     : unsigned(11 downto 1)                 := to_unsigned(16#158# / 2, 11);

  -- Ethernet packet length range, excluding CRC
  constant C_MAC_MIN_LENGTH : unsigned(15 downto 0)                    := to_unsigned(60, 16);
  constant C_MAC_MAX_LENGTH : unsigned(15 downto 0)                    := to_unsigned(1514, 16);

  -- reg_pp_ptr(15) is the AutoIncrement control bit, not an address bit.
  -- Only reg_pp_ptr(11 downto 0) is passed to the RAM.
  signal   reg_pp_ptr    : unsigned(15 downto 0)                       := (others => '0');
  signal   reg_tx_cmd    : unsigned(15 downto 0)                       := (others => '0');
  signal   reg_tx_length : unsigned(15 downto 0)                       := (others => '0');
  signal   reg_tx_ptr    : unsigned(11 downto 0)                       := (others => '0');
  signal   reg_tx_start  : std_logic                                   := '0';

  -- Read pointer of $DE08/09 for the received frame, independent of reg_pp_ptr.
  -- It starts at $0400 for each frame and moves on by 2 per word.
  signal   reg_rx_ptr : unsigned(11 downto 0)                          := (others => '0');

  -- Port A of the PacketPage RAM: the CPU
  signal   pp_we    : std_logic_vector( 1 downto 0)                    := (others => '0');
  signal   pp_wrdat : std_logic_vector(15 downto 0)                    := (others => '0');
  signal   pp_rddat : std_logic_vector(15 downto 0)                    := (others => '0');

  -- Port B of the PacketPage RAM: shared by tx_proc, rx_proc and the CPU reads of $DE08/09
  signal   rxtx_addr  : unsigned(11 downto 0)                          := (others => '0');
  signal   rxtx_we    : std_logic_vector( 1 downto 0)                  := (others => '0');
  signal   rxtx_wrdat : std_logic_vector(15 downto 0)                  := (others => '0');
  signal   rxtx_rddat : std_logic_vector(15 downto 0)                  := (others => '0');

  signal   tx_addr  : unsigned(11 downto 0)                            := (others => '0');
  signal   rx_addr  : unsigned(11 downto 0)                            := (others => '0');
  signal   rx_we    : std_logic_vector( 1 downto 0)                    := (others => '0');
  signal   rx_wrdat : std_logic_vector(15 downto 0)                    := (others => '0');

  -- cs_d is used to detect rising edge of the Chip Select.
  signal   cs_d  : std_logic                                           := '0';
  signal   cs_dd : std_logic                                           := '0';

  -- This holds the entire 2k words of PacketPage memory.
  type     word_array_type is array (natural range <>) of std_logic_vector(15 downto 0);

  pure function get_packet_page_init return std_logic_vector is
    variable ram_v        : word_array_type(0 to 2047)              := (others => (others => '0'));
    variable ret_v        : std_logic_vector(4096 * 8 - 1 downto 0) := (others => '0');
    -- PacketPage memory map
    constant C_PP_ISA_ID  : natural                                 := 16#000#;
    constant C_PP_PROD_ID : natural                                 := 16#002#;
    constant C_PP_SELF_ST : natural                                 := 16#136#;
    constant C_PP_BUS_ST  : natural                                 := 16#138#;
  begin
    -- Reset values of Control and Configuration Bits: bits 5-0 hold the number of the register
    -- (odd, RxCTL at $0104 is 5). The loop writes each word twice, and the second value wins.
    for i in 16#100# to 16#11F# loop
      ram_v(i / 2) := std_logic_vector(to_unsigned(i, 16)) and X"003F";
    end loop;

    -- Reset values of Status and Event Bits: bits 5-0 hold the number of the register
    -- (even, RxEvent at $0124 is 4)
    for i in 16#120# to 16#13F# loop
      ram_v(i / 2) := std_logic_vector(to_unsigned(i - 33, 16)) and X"003F";
    end loop;

    -- Note: Addresses are divided by two, to convert from byte to word addressing.
    -- EISA registration number for Crystal Semiconductor
    ram_v(C_PP_ISA_ID / 2)  := X"630E";
    -- Product ID and Revision number
    ram_v(C_PP_PROD_ID / 2) := X"0700";
    -- Self Status (set 'INITD').
    ram_v(C_PP_SELF_ST / 2) := X"0096";
    -- Bus Status (set 'Rdy4TxNOW').
    ram_v(C_PP_BUS_ST / 2)  := X"0118";

    -- Split into MSB and LSB
    for i in 0 to 2047 loop
      ret_v(8 * i + 7 downto 8 * i)                        := ram_v(i)(7 downto 0);
      ret_v(8 * i + 7 + 2048 * 8 downto 8 * i + 2048 * 8 ) := ram_v(i)(15 downto 8);
    end loop;

    return ret_v;
  end function get_packet_page_init;

  -- PacketPage RAM initialisation vector, split into MSB and LSB
  constant C_PP_RAM_INIT_LSB : std_logic_vector(2048 * 8 - 1 downto 0) := get_packet_page_init(2048 * 8 - 1 downto 0);
  constant C_PP_RAM_INIT_MSB : std_logic_vector(2048 * 8 - 1 downto 0) := get_packet_page_init(4096 * 8 - 1 downto 2048 * 8);

  type     tx_state_type is (TX_IDLE_ST, TX_PREP_ST, TX_BUSY_ST);
  signal   tx_state : tx_state_type                                    := TX_IDLE_ST;

  -- Live bits: Rdy4TxNOW (BusST $0138 bit 8) and TxBidErr (BusST bit 7)
  signal   rdy_4_tx_now : std_logic;
  signal   tx_bid_err   : std_logic;

  -- RX_IDLE_ST   : waiting for a frame
  -- RX_DATA_ST   : storing the bytes of the frame from $0404 on
  -- RX_DROP_ST   : dropping a frame that is not for us or too long
  -- RX_HEADER_ST : writing RxStatus at $0400 and RxLength at $0402 (while cs_i is '0')
  -- RX_READY_ST  : the frame waits for the CPU (RxOK is '1') until rx_frame_consumed
  type     rx_state_type is (RX_IDLE_ST, RX_DATA_ST, RX_DROP_ST, RX_HEADER_ST, RX_READY_ST);
  signal   rx_state : rx_state_type                                    := RX_IDLE_ST;

  -- Byte address
  signal   rx_wr_addr : unsigned(11 downto 0)                          := (others => '0');

  -- Bytes received so far. Bit 0 is a sub-state in RX_HEADER_ST.
  signal   rx_byte_cnt : unsigned(15 downto 0)                         := (others => '0');

  -- Length of the received frame in bytes, without the FCS
  signal   rx_length : unsigned(15 downto 0)                           := (others => '0');

  -- Live bit: RxOK (RxEvent $0124 bit 8)
  signal   rx_frame_ready : std_logic;

  -- '1' while the transmitter does not need port B
  signal   rx_accept : std_logic;

  -- The CPU is done with the received frame: back to RX_IDLE_ST
  signal   rx_frame_consumed : std_logic                               := '0';

  -- Our MAC address. Must be configured by software via PP $0158 to $015D.
  signal   mac_address : std_logic_vector(47 downto 0)                 := (others => '0');

begin

  rdy_4_tx_now   <= '1' when tx_state = TX_IDLE_ST and reg_tx_start = '0' else
                    '0';
  rx_frame_ready <= '1' when rx_state = RX_READY_ST else
                    '0';

  rx_accept      <= '1' when tx_state = TX_IDLE_ST and reg_tx_start = '0' else
                    '0';

  -- Port B of the RAM: the transmitter first, then a CPU read of $DE08/09 from a received frame,
  -- and otherwise the receiver. The receiver writes only while the transmitter is idle.

  rxtx_addr      <= tx_addr + 1 when tx_state = TX_BUSY_ST and eth_tx_ready_i = '1' and eth_tx_valid_o = '1' else
                    tx_addr when tx_state = TX_BUSY_ST or tx_state = TX_PREP_ST else
                    reg_rx_ptr(11 downto 0) when rx_state = RX_READY_ST and cs_i = '1' and we_i = '0' and
                                                 (unsigned(addr_i) = C_RXTX_REG_0 or
                      unsigned(addr_i) = C_RXTX_REG_0 + 1) else
                    rx_addr;
  rxtx_we        <= rx_we when tx_state = TX_IDLE_ST else
                    (others => '0');
  rxtx_wrdat     <= rx_wrdat;

  -- Hand the frame from $0A00 on to the MAC, one byte per handshake
  tx_proc : process (clk_i)
  begin
    if rising_edge(clk_i) then
      if eth_tx_ready_i = '1' then
        eth_tx_valid_o <= '0';
        eth_tx_last_o  <= '0';
      end if;

      case tx_state is

        when TX_IDLE_ST =>
          if reg_tx_start = '1' then
            tx_state <= TX_PREP_ST;
          end if;

        when TX_PREP_ST =>
          tx_state <= TX_BUSY_ST;

        when TX_BUSY_ST =>
          if eth_tx_ready_i = '1' then
            if tx_addr(0) = '0' then
              eth_tx_data_o <= rxtx_rddat(7 downto 0);
            else
              eth_tx_data_o <= rxtx_rddat(15 downto 8);
            end if;
            -- Undersize frames must be padded with zeros (GitHub issue #252)
            if tx_addr >= reg_tx_ptr then
              eth_tx_data_o <= (others => '0');
            end if;
            eth_tx_valid_o <= '1';
            tx_addr        <= tx_addr + 1;
            if tx_addr + 1 >= C_TX_BUF_START + reg_tx_length then
              tx_addr       <= C_TX_BUF_START;
              eth_tx_last_o <= '1';
              tx_state      <= TX_IDLE_ST;
            end if;
          end if;

      end case;

      if rst_i = '1' then
        tx_addr        <= C_TX_BUF_START;
        eth_tx_valid_o <= '0';
        eth_tx_last_o  <= '0';
        eth_tx_data_o  <= (others => '0');
        tx_state       <= TX_IDLE_ST;
      end if;
    end if;
  end process tx_proc;


  -- Store a received frame from $0404 on, then RxStatus and RxLength in front of it

  eth_rx_ready_o <= rx_accept when rx_state = RX_IDLE_ST or
                                   rx_state = RX_DATA_ST or
                                   rx_state = RX_DROP_ST else
                    '0';

  rx_proc : process (clk_i)
  begin
    if rising_edge(clk_i) then
      rx_we <= (others => '0');

      case rx_state is

        when RX_IDLE_ST =>
          rx_wr_addr  <= C_RX_BUF_START + 4;
          rx_byte_cnt <= (others => '0');
          rx_addr     <= C_RX_BUF_START + 4;

          if eth_rx_valid_i = '1' and rx_accept = '1' and eth_rx_last_i = '0' then
            rx_addr     <= C_RX_BUF_START + 4;
            rx_wrdat    <= eth_rx_data_i & eth_rx_data_i;
            rx_we       <= "01";
            rx_wr_addr  <= C_RX_BUF_START + 5;
            rx_byte_cnt <= to_unsigned(1, rx_byte_cnt'length);
            rx_state    <= RX_DATA_ST;

            -- Very simple packet filtering: we only accept packets whose first byte matches the first
            -- byte of our MAC address or $FF (broadcast). The filter only takes load off the C64,
            -- whose IP stack checks the whole address anyway.
            if eth_rx_data_i /= X"FF" and eth_rx_data_i /= mac_address(47 downto 40) then
              rx_we    <= "00";
              rx_state <= RX_DROP_ST;
            end if;
          end if;

        when RX_DATA_ST =>
          if eth_rx_valid_i = '1' and rx_accept = '1' then
            rx_addr  <= rx_wr_addr;
            rx_wrdat <= eth_rx_data_i & eth_rx_data_i;
            if rx_wr_addr(0) = '0' then
              rx_we <= "01";
            else
              rx_we <= "10";
            end if;

            rx_wr_addr  <= rx_wr_addr + 1;
            rx_byte_cnt <= rx_byte_cnt + 1;

            if eth_rx_last_i = '1' then
              rx_length   <= rx_byte_cnt + 1;
              rx_state    <= RX_HEADER_ST;
              rx_byte_cnt <= (others => '0');                                      -- header sub-state
            elsif rx_wr_addr + 2 >= C_TX_BUF_START then
              -- The next byte would not fit into the Rx buffer: drop the frame
              rx_state <= RX_DROP_ST;
            end if;
          end if;

        when RX_DROP_ST =>
          if eth_rx_valid_i = '1' and eth_rx_last_i = '1' then
            rx_state <= RX_IDLE_ST;
          end if;

        when RX_HEADER_ST =>
          if cs_i = '0' and rx_accept = '1' then
            if rx_byte_cnt(0) = '0' then
              rx_addr        <= C_RX_BUF_START;                                      -- $0400
              -- RxStatus: bit 8 = RxOK
              rx_wrdat       <= X"0100";
              rx_we          <= "11";
              rx_byte_cnt(0) <= '1';
            else
              rx_addr  <= C_RX_BUF_START + 2;                                        -- $0402
              rx_wrdat <= std_logic_vector(rx_length);
              rx_we    <= "11";
              rx_state <= RX_READY_ST;
            end if;
          end if;

        when RX_READY_ST =>
          if rx_frame_consumed = '1' then
            rx_state <= RX_IDLE_ST;
          end if;

      end case;

      if rst_i = '1' then
        rx_state    <= RX_IDLE_ST;
        rx_wr_addr  <= C_RX_BUF_START + 4;
        rx_byte_cnt <= (others => '0');
        rx_length   <= (others => '0');
        rx_we       <= (others => '0');
      end if;
    end if;
  end process rx_proc;


  -- PacketPage RAM (4 kB, dual-port, single-clock). The addresses are byte addresses, bit 0 is
  -- ignored. Two separate instances of tdp_ram, to account for LSB and MSB of each word.
  tdp_ram_lsb_inst : entity work.tdp_ram
    generic map (
      INIT_VAL   => C_PP_RAM_INIT_LSB,
      ADDR_WIDTH => 11,
      DATA_WIDTH => 8
    )
    port map (
      clock_a   => clk_i,
      address_a => std_logic_vector(reg_pp_ptr(11 downto 1)),
      data_a    => pp_wrdat(7 downto 0),
      wren_a    => pp_we(0),
      q_a       => pp_rddat(7 downto 0),
      clock_b   => clk_i,
      address_b => std_logic_vector(rxtx_addr(11 downto 1)),
      data_b    => rxtx_wrdat(7 downto 0),
      wren_b    => rxtx_we(0),
      q_b       => rxtx_rddat(7 downto 0)
    ); -- tdp_ram_lsb_inst : entity work.tdp_ram

  tdp_ram_msb_inst : entity work.tdp_ram
    generic map (
      INIT_VAL   => C_PP_RAM_INIT_MSB,
      ADDR_WIDTH => 11,
      DATA_WIDTH => 8
    )
    port map (
      clock_a   => clk_i,
      address_a => std_logic_vector(reg_pp_ptr(11 downto 1)),
      data_a    => pp_wrdat(15 downto 8),
      wren_a    => pp_we(1),
      q_a       => pp_rddat(15 downto 8),
      clock_b   => clk_i,
      address_b => std_logic_vector(rxtx_addr(11 downto 1)),
      data_b    => rxtx_wrdat(15 downto 8),
      wren_b    => rxtx_we(1),
      q_b       => rxtx_rddat(15 downto 8)
    ); -- tdp_ram_msb_inst : entity work.tdp_ram


  -- CPU side: reads and writes of $DE02 to $DE0F

  fsm_proc : process (clk_i)
    variable rx_end_ptr_v : unsigned(11 downto 0);
  begin
    if rising_edge(clk_i) then
      -- Simulation only: a driver that writes the next frame while we still send one (it did not
      -- wait for Rdy4TxNOW), or that reads a received frame while we send (the read returns bytes
      -- of the frame being sent, because the transmitter has port B)
      assert not (tx_state = TX_BUSY_ST and cs_d = '0' and cs_i = '1' and we_i = '1'
                  and (unsigned(addr_i) = C_RXTX_REG_0 or unsigned(addr_i) = C_RXTX_REG_0 + 1))
        report "rrnet: CPU write to Tx buffer while Tx is in progress"
        severity failure;

      assert not (tx_state = TX_BUSY_ST and rx_state = RX_READY_ST and
                  cs_d = '0' and cs_i = '1' and we_i = '0' and
                  (unsigned(addr_i) = C_RXTX_REG_0 or unsigned(addr_i) = C_RXTX_REG_0 + 1))
        report "rrnet: CPU read from Rx window while Tx is in progress"
        severity warning;

      reg_tx_start      <= '0';
      pp_we             <= (others => '0');
      rx_frame_consumed <= '0';
      cs_d              <= cs_i;
      cs_dd             <= cs_d;

      -- autoincrement
      if pp_we = "10" and reg_pp_ptr(15) = '1' then
        reg_pp_ptr <= reg_pp_ptr + 2;
      end if;

      -- The first byte address behind the received frame
      rx_end_ptr_v := C_RX_BUF_START + 4 + rx_length(11 downto 0);

      -- A new frame is ready: reads of $DE08/09 start at $0400. reg_rx_ptr is 0 between two frames.
      if rx_state = RX_READY_ST and reg_rx_ptr = 0 then
        reg_rx_ptr <= C_RX_BUF_START;
      end if;

      -- Since Chip Select may be asserted for several consecutive clock cycles, we only react on the
      -- second cycle with CS asserted: a read needs one cycle to get the word out of the RAM.
      if cs_dd = '0' and cs_d = '1' and cs_i = '1' then
        if we_i = '1' then
          if G_DEBUG then
            report "RRNET: WRITE " & to_hstring(wr_data_i) & " TO $DE" & to_hstring(addr_i);
          end if;

          case unsigned(addr_i) is

            when C_PP_PTR =>
              reg_pp_ptr(7 downto 0) <= unsigned(wr_data_i);

            when C_PP_PTR + 1 =>
              reg_pp_ptr(15 downto 8) <= unsigned(wr_data_i) or X"30";

            when C_PP_DATA_0 =>
              pp_wrdat <= wr_data_i & wr_data_i;
              pp_we    <= "01";

              if reg_pp_ptr(11 downto 1) = C_PP_RX_CFG_ADDR then
                -- Handle Skip_1
                if wr_data_i(6) = '1' then
                  rx_frame_consumed <= '1';
                  reg_rx_ptr        <= (others => '0');
                end if;
              elsif reg_pp_ptr(11 downto 1) = C_PP_RX_EVENT_ADDR then
                -- A write to RxEvent throws the received frame away
                if rx_state = RX_READY_ST then
                  rx_frame_consumed <= '1';
                  reg_rx_ptr        <= (others => '0');
                end if;
              elsif reg_pp_ptr(11 downto 1) = C_PP_TX_CMD_ADDR then
                reg_tx_cmd(7 downto 0) <= unsigned(wr_data_i);
                reg_tx_ptr             <= C_TX_BUF_START;
              elsif reg_pp_ptr(11 downto 1) = C_PP_TX_LENGTH_ADDR then
                reg_tx_length(7 downto 0) <= unsigned(wr_data_i);
              -- Store MAC address separately
              elsif reg_pp_ptr(11 downto 1) = C_PP_AF_IA_ADDR then
                mac_address(47 downto 40) <= wr_data_i;
              elsif reg_pp_ptr(11 downto 1) = C_PP_AF_IA_ADDR + 1 then
                mac_address(31 downto 24) <= wr_data_i;
              elsif reg_pp_ptr(11 downto 1) = C_PP_AF_IA_ADDR + 2 then
                mac_address(15 downto 8) <= wr_data_i;
              end if;

            when C_PP_DATA_0 + 1 =>
              pp_wrdat <= wr_data_i & wr_data_i;
              pp_we    <= "10";

              if reg_pp_ptr(11 downto 1) = C_PP_RX_EVENT_ADDR then
                if rx_state = RX_READY_ST then
                  rx_frame_consumed <= '1';
                  reg_rx_ptr        <= (others => '0');
                end if;
              elsif reg_pp_ptr(11 downto 1) = C_PP_TX_CMD_ADDR then
                reg_tx_cmd(15 downto 8) <= unsigned(wr_data_i);
              elsif reg_pp_ptr(11 downto 1) = C_PP_TX_LENGTH_ADDR then
                reg_tx_length(15 downto 8) <= unsigned(wr_data_i);
              -- Store MAC address separately
              elsif reg_pp_ptr(11 downto 1) = C_PP_AF_IA_ADDR then
                mac_address(39 downto 32) <= wr_data_i;
              elsif reg_pp_ptr(11 downto 1) = C_PP_AF_IA_ADDR + 1 then
                mac_address(23 downto 16) <= wr_data_i;
              elsif reg_pp_ptr(11 downto 1) = C_PP_AF_IA_ADDR + 2 then
                mac_address(7 downto 0) <= wr_data_i;
              end if;

            -- The frame to send goes into the RAM through port A, so this moves reg_pp_ptr, too
            when C_RXTX_REG_0 =>
              if reg_tx_length > C_MAC_MAX_LENGTH then
                tx_bid_err <= '1';
              else
                reg_pp_ptr <= "0011" & reg_tx_ptr;
                pp_wrdat   <= wr_data_i & wr_data_i;
                pp_we      <= "01";
                tx_bid_err <= '0';
              end if;

            when C_RXTX_REG_0 + 1 =>
              if reg_tx_length > C_MAC_MAX_LENGTH then
                tx_bid_err <= '1';
              else
                reg_pp_ptr <= "0011" & reg_tx_ptr;
                pp_wrdat   <= wr_data_i & wr_data_i;
                pp_we      <= "10";
                tx_bid_err <= '0';
                reg_tx_ptr <= reg_tx_ptr + 2;
              end if;
              -- The whole frame is there: send it, padded to at least 60 bytes
              if reg_tx_ptr + 2 >= C_TX_BUF_START + reg_tx_length then
                if reg_tx_length < C_MAC_MIN_LENGTH then
                  reg_tx_length <= C_MAC_MIN_LENGTH;
                end if;
                reg_tx_start <= '1';
              end if;

            when C_TX_CMD =>
              reg_tx_cmd(7 downto 0) <= unsigned(wr_data_i);
              reg_tx_ptr             <= C_TX_BUF_START;

            when C_TX_CMD + 1 =>
              reg_tx_cmd(15 downto 8) <= unsigned(wr_data_i);

            when C_TX_LENGTH =>
              reg_tx_length(7 downto 0) <= unsigned(wr_data_i);

            when C_TX_LENGTH + 1 =>
              reg_tx_length(15 downto 8) <= unsigned(wr_data_i);

            when others =>
              null;

          end case;

        else
          if G_DEBUG then
            report "RRNET: READ FROM $DE" & to_hstring(addr_i);
          end if;

          rd_data_o <= (others => '0');

          case unsigned(addr_i) is

            when C_PP_PTR =>
              rd_data_o <= std_logic_vector(reg_pp_ptr(7 downto 0));

            when C_PP_PTR + 1 =>
              rd_data_o <= std_logic_vector(reg_pp_ptr(15 downto 8));

            when C_PP_DATA_0 =>
              if reg_pp_ptr(11 downto 1) = C_PP_BUS_ST_ADDR then
                -- Bus Status $0138: overlay TxBidErr at bit 7
                rd_data_o <= tx_bid_err & pp_rddat(6 downto 0);
              elsif reg_pp_ptr(11 downto 1) = C_PP_SELF_CTL_ADDR then
                -- Self Control. RESET (bit 6) always reads zero.
                rd_data_o <= pp_rddat(7 downto 0) and X"BF";
              elsif reg_pp_ptr(11 downto 1) = C_PP_LINE_ST_ADDR then
                -- LineST $0134: LinkOK (bit 7) always reads one.
                rd_data_o <= pp_rddat(7 downto 0) or X"80";
              else
                rd_data_o <= pp_rddat(7 downto 0);
              end if;

            when C_PP_DATA_0 + 1 =>
              if reg_pp_ptr(11 downto 1) = C_PP_BUS_ST_ADDR then
                -- Bus Status $0138: overlay Rdy4TxNOW at bit 8 (bit 0 of the high byte).
                rd_data_o <= pp_rddat(15 downto 9) & rdy_4_tx_now;
              elsif reg_pp_ptr(11 downto 1) = C_PP_RX_EVENT_ADDR then
                -- RxEvent $0124: overlay RxOK at bit 8 (bit 0 of the high byte).
                rd_data_o <= pp_rddat(15 downto 9) & rx_frame_ready;
              else
                rd_data_o <= pp_rddat(15 downto 8);
              end if;

              -- Autoincrement fires only on high-byte access (per CS8900A spec)
              if reg_pp_ptr(15) = '1' then
                reg_pp_ptr <= reg_pp_ptr + 2;

                -- The CPU read past the end of the received frame: we are done with it
                if rx_state = RX_READY_ST and
                   (reg_pp_ptr(11 downto 0) + 2) < C_TX_BUF_START and
                   (reg_pp_ptr(11 downto 0) + 2) >= rx_end_ptr_v then
                  rx_frame_consumed <= '1';
                  reg_rx_ptr        <= (others => '0');
                end if;
              end if;

            when C_RXTX_REG_0 =>
              -- The driver reads RxStatus and RxLength high byte first and the frame low byte first,
              -- so the pointer moves on with the low byte in the header and with the high byte after it.
              if rx_state = RX_READY_ST then
                rd_data_o <= rxtx_rddat(7 downto 0);
                if reg_rx_ptr < C_RX_BUF_START + 4 then
                  reg_rx_ptr <= reg_rx_ptr + 2;

                  if (reg_rx_ptr + 2) >= rx_end_ptr_v then
                    rx_frame_consumed <= '1';
                    reg_rx_ptr        <= (others => '0');
                  end if;
                end if;
              else
                -- No frame available
                rd_data_o <= X"00";
              end if;

            when C_RXTX_REG_0 + 1 =>
              if rx_state = RX_READY_ST then
                rd_data_o <= rxtx_rddat(15 downto 8);
                if reg_rx_ptr >= C_RX_BUF_START + 4 then
                  reg_rx_ptr <= reg_rx_ptr + 2;

                  if (reg_rx_ptr + 2) >= rx_end_ptr_v then
                    rx_frame_consumed <= '1';
                    reg_rx_ptr        <= (others => '0');
                  end if;
                end if;
              else
                rd_data_o <= X"00";
              end if;

            when C_TX_CMD =>
              rd_data_o <= std_logic_vector(reg_tx_cmd(7 downto 0));

            when C_TX_CMD + 1 =>
              rd_data_o <= std_logic_vector(reg_tx_cmd(15 downto 8));

            when C_TX_LENGTH =>
              rd_data_o <= std_logic_vector(reg_tx_length(7 downto 0));

            when C_TX_LENGTH + 1 =>
              rd_data_o <= std_logic_vector(reg_tx_length(15 downto 8));

            when others =>
              null;

          end case;

        end if;
      end if;

      if rst_i = '1' then
        cs_d              <= '0';
        cs_dd             <= '0';
        pp_we             <= (others => '0');
        reg_pp_ptr        <= X"3000";
        reg_tx_cmd        <= (others => '0');
        reg_tx_length     <= (others => '0');
        reg_tx_ptr        <= C_TX_BUF_START;
        reg_tx_start      <= '0';
        reg_rx_ptr        <= (others => '0');
        rx_frame_consumed <= '0';
        tx_bid_err        <= '0';
      end if;
    end if;
  end process fsm_proc;

end architecture rtl;

