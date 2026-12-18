----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- This module loads and caches the active banks into BRAM.
--
-- This module runs entirely in the HyperRAM clock domain, and therefore the BRAM
-- is placed outside this module. The clock domain crossings are outside, too.
--
-- It acts as a master towards both the HyperRAM (read only) and the BRAM.
-- The maximum amount of addressable HyperRAM is 22 address bits @ 16 data bits, i.e. 8 MB of memory.
-- Not all this memory will be available to the CRT file, though.
-- The CRT file is stored in little-endian format, i.e. even address bytes are in bits 7-0 and
-- odd address bytes are in bits 15-8.
--
-- bank_lo_i and bank_hi_i are bank numbers set by the program (typically using writes
-- to $DExx or $DFxx), and must match the "Bank Number" field (offset $000A) in the
-- corresponding CHIP part of the CRT file.
--
-- The LO and the HI cache have 2**G_CACHE_SIZE slots of 8 kB each. On a bank change we search
-- all tags. A miss takes the next slot in round-robin order and loads the bank in bursts of
-- 128 words. bank_wait_o stays '1' until the bank is there.
-- Details: doc/developers/simulated-cartridges.md, section "The bank cache"
--
-- done by MJoergen in 2023 - 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
   use ieee.std_logic_1164.all;
   use ieee.numeric_std.all;
   use ieee.numeric_std_unsigned.all;

entity crt_cacher is
   generic (
      G_CACHE_SIZE : natural
   );
   port (
      clk_i               : in  std_logic;
      rst_i               : in  std_logic;

      -- Control interface (PARSER)
      cart_valid_i        : in  std_logic;
      cart_bank_laddr_i   : in  std_logic_vector(15 downto 0);
      cart_bank_size_i    : in  std_logic_vector(15 downto 0);
      cart_bank_num_i     : in  std_logic_vector(15 downto 0);
      cart_bank_raddr_i   : in  std_logic_vector(24 downto 0);     -- Byte address in HyperRAM
      cart_bank_wr_i      : in  std_logic;

      -- Control interface (CORE)
      bank_lo_i           : in  std_logic_vector( 6 downto 0);     -- Requested ROM LO bank number
      bank_hi_i           : in  std_logic_vector( 6 downto 0);     -- Requested ROM HI bank number
      bank_wait_o         : out std_logic;                         -- '1' while any load is pending or in flight
      cache_addr_lo_o     : out std_logic_vector(G_CACHE_SIZE-1 downto 0);
      cache_addr_hi_o     : out std_logic_vector(G_CACHE_SIZE-1 downto 0);

      -- Connect to HyperRAM (read only)
      avm_write_o         : out std_logic;
      avm_read_o          : out std_logic;
      avm_address_o       : out std_logic_vector(21 downto 0);     -- Word address
      avm_writedata_o     : out std_logic_vector(15 downto 0);
      avm_byteenable_o    : out std_logic_vector( 1 downto 0);
      avm_burstcount_o    : out std_logic_vector( 7 downto 0);
      avm_readdata_i      : in  std_logic_vector(15 downto 0);
      avm_readdatavalid_i : in  std_logic;
      avm_waitrequest_i   : in  std_logic;

      -- Connect to BRAM: 8 kB of one slot, the slot number is cache_addr_*_o
      bram_address_o      : out std_logic_vector(11 downto 0);
      bram_data_o         : out std_logic_vector(15 downto 0);
      bram_lo_wren_o      : out std_logic;
      bram_lo_q_i         : in  std_logic_vector(15 downto 0);
      bram_hi_wren_o      : out std_logic;
      bram_hi_q_i         : in  std_logic_vector(15 downto 0)
   );
end entity crt_cacher;

architecture synthesis of crt_cacher is

   -- One bank of 8 kB is loaded in 32 bursts of 128 words (256 bytes)
   constant C_BURST_WORDS         : natural := 128;
   constant C_BURST_COUNT         : std_logic_vector(7 downto 0)  := X"80";  -- 128

   -- bram_address_o counts up with each word, so the last word of a burst arrives when it is
   -- at $7E, $FE, ... (it is written to $7F, $FF, ...), and the last word of the bank at $FFE
   constant C_BURST_WRAP_MARK     : std_logic_vector(6 downto 0)  := 7X"7E";
   constant C_BRAM_LAST_MINUS_ONE : std_logic_vector(11 downto 0) := X"FFE";

   constant C_BURST_ADDR_INCR     : std_logic_vector(21 downto 0) :=
      std_logic_vector(to_unsigned(C_BURST_WORDS, 22));

   -- A CHIP packet of 16 kB at $8000 has ROMH in its second half
   constant C_ROML_ALIAS_OFFSET   : std_logic_vector(22 downto 0) :=
      "000" & X"02000";

   type t_state is (IDLE_ST,
                    READ_HI_ST,
                    READ_LO_ST);
   signal state : t_state := IDLE_ST;

   -- Bank tables: CRT bank number -> byte address in HyperRAM
   type mem_t is array (natural range <>) of std_logic_vector(22 downto 0);
   signal lobanks : mem_t(0 to 127) := (others => (others => '0'));
   signal hibanks : mem_t(0 to 127) := (others => (others => '0'));

   signal cart_valid_d  : std_logic := '0';
   signal bank_lo_d     : std_logic_vector(6 downto 0) := (others => '0');
   signal bank_hi_d     : std_logic_vector(6 downto 0) := (others => '0');
   signal hi_load       : std_logic := '0';
   signal hi_load_done  : std_logic := '0';
   signal lo_load       : std_logic := '0';
   signal lo_load_done  : std_logic := '0';

   -- A miss while a load is running: p_fsm stops the load at the end of the current burst
   signal restart       : std_logic := '0';

   -- Tags: the bank number in each slot. Searched completely on each bank change.
   type cache_t is array (natural range <>) of std_logic_vector(6 downto 0);
   signal cache_ram_lo       : cache_t(0 to 2**G_CACHE_SIZE-1) := (others => (others => '0'));
   signal cache_ram_hi       : cache_t(0 to 2**G_CACHE_SIZE-1) := (others => (others => '0'));
   signal next_cache_addr_lo : std_logic_vector(G_CACHE_SIZE-1 downto 0) := (others => '0');
   signal next_cache_addr_hi : std_logic_vector(G_CACHE_SIZE-1 downto 0) := (others => '0');

begin

   -- We never write to the HyperRAM
   avm_writedata_o  <= (others => '0');
   avm_byteenable_o <= (others => '1');

   bank_wait_o <= '1' when state   = READ_HI_ST
                        or state   = READ_LO_ST
                        or hi_load = '1'
                        or lo_load = '1'
             else '0';

   -- Here we store the mapping from "Bank number" to "Address in HyperRAM".
   -- The load address of the CHIP packet tells ROML ($8000) from ROMH ($A000 or $E000).
   p_banks : process (clk_i)
      variable v_bank : natural range 0 to 127;
   begin
      if rising_edge(clk_i) then
         if cart_bank_wr_i = '1' then
            v_bank := to_integer(cart_bank_num_i(6 downto 0));

            if cart_bank_laddr_i <= X"8000" then
               lobanks(v_bank) <= cart_bank_raddr_i(22 downto 0);

               -- 8 kB cartridges show the same bank in ROMH, too
               hibanks(v_bank) <= cart_bank_raddr_i(22 downto 0);

               -- A 16 kB packet: ROML first, then ROMH
               if cart_bank_size_i > X"2000" then
                  hibanks(v_bank) <= cart_bank_raddr_i(22 downto 0)
                                     + C_ROML_ALIAS_OFFSET;
               end if;
            else
               hibanks(v_bank) <= cart_bank_raddr_i(22 downto 0);
            end if;
         end if;
      end if;
   end process p_banks;

   -- Load the HI and then the LO bank from HyperRAM into the BRAM
   p_fsm : process (clk_i)
   begin
      if rising_edge(clk_i) then
         bram_lo_wren_o <= '0';
         bram_hi_wren_o <= '0';
         hi_load_done   <= '0';
         lo_load_done   <= '0';

         if avm_waitrequest_i = '0' then
            avm_write_o <= '0';
            avm_read_o  <= '0';
         end if;

         case state is
            when IDLE_ST =>
               if hi_load = '1' and hi_load_done = '0' then
                  -- Starting load to HI bank. Convert byte address to word address used by
                  -- HyperRAM. Bit 0 is always 0: the parser works with words (CRT headers have even lengths).
                  avm_write_o      <= '0';
                  avm_read_o       <= '1';
                  avm_address_o    <= hibanks(to_integer(bank_hi_i))(22 downto 1);
                  avm_burstcount_o <= C_BURST_COUNT;
                  -- Counts up before each write, so the first word lands at $000
                  bram_address_o   <= (others => '1');
                  state            <= READ_HI_ST;

               elsif lo_load = '1' and lo_load_done = '0' then
                  -- Starting load to LO bank
                  avm_write_o      <= '0';
                  avm_read_o       <= '1';
                  avm_address_o    <= lobanks(to_integer(bank_lo_i))(22 downto 1);
                  avm_burstcount_o <= C_BURST_COUNT;
                  bram_address_o   <= (others => '1');
                  state            <= READ_LO_ST;
               end if;

            when READ_HI_ST =>
               if avm_readdatavalid_i = '1' then
                  bram_data_o    <= avm_readdata_i;
                  bram_hi_wren_o <= '1';
                  bram_address_o <= bram_address_o + 1;

                  if bram_address_o = C_BRAM_LAST_MINUS_ONE then
                     hi_load_done <= '1';
                     state        <= IDLE_ST;
                  elsif bram_address_o(6 downto 0) = C_BURST_WRAP_MARK then
                     -- End of a burst. If a new bank was requested meanwhile, we stop here.
                     if restart = '1' then
                        state <= IDLE_ST;
                     else
                        -- Read another 256 bytes
                        avm_write_o      <= '0';
                        avm_read_o       <= '1';
                        avm_address_o    <= avm_address_o + C_BURST_ADDR_INCR;
                        avm_burstcount_o <= C_BURST_COUNT;
                     end if;
                  end if;
               end if;

            when READ_LO_ST =>
               if avm_readdatavalid_i = '1' then
                  bram_data_o    <= avm_readdata_i;
                  bram_lo_wren_o <= '1';
                  bram_address_o <= bram_address_o + 1;

                  if bram_address_o = C_BRAM_LAST_MINUS_ONE then
                     lo_load_done <= '1';
                     state        <= IDLE_ST;
                  elsif bram_address_o(6 downto 0) = C_BURST_WRAP_MARK then
                     if restart = '1' then
                        state <= IDLE_ST;
                     else
                        avm_write_o      <= '0';
                        avm_read_o       <= '1';
                        avm_address_o    <= avm_address_o + C_BURST_ADDR_INCR;
                        avm_burstcount_o <= C_BURST_COUNT;
                     end if;
                  end if;
               end if;
         end case;

         if rst_i = '1' then
            avm_write_o      <= '0';
            avm_read_o       <= '0';
            avm_address_o    <= (others => '0');
            avm_burstcount_o <= (others => '0');
            bram_address_o   <= (others => '0');
            bram_data_o      <= (others => '0');
            bram_lo_wren_o   <= '0';
            bram_hi_wren_o   <= '0';
            state            <= IDLE_ST;
         end if;
      end if;
   end process p_fsm;

   -- Cache lookup on every change of bank_lo_i or bank_hi_i. A new cartridge (rising edge of
   -- cart_valid_i) clears all tags and loads the start banks into slot 0.
   p_crt_load : process (clk_i)
      variable found_v : boolean;
   begin
      if rising_edge(clk_i) then
         cart_valid_d <= cart_valid_i;
         bank_lo_d    <= bank_lo_i;
         bank_hi_d    <= bank_hi_i;

         if lo_load_done = '1' then
            lo_load <= '0';
         end if;
         if hi_load_done = '1' then
            hi_load <= '0';
         end if;

         if cart_valid_i = '1' then
            -- Detect change in bank addresses
            if bank_lo_d /= bank_lo_i then
               found_v := false;
               -- Do we already have this bank cached?
               for i in 0 to 2**G_CACHE_SIZE-1 loop
                  if cache_ram_lo(i) = bank_lo_i then
                     found_v         := true;
                     cache_addr_lo_o <= std_logic_vector(to_unsigned(i, G_CACHE_SIZE));
                     exit;
                  end if;
               end loop;
               if not found_v then
                  -- No, we must load the bank from HyperRAM. The cache replacement policy is
                  -- very simple: we choose the next slot in a round-robin manner.
                  cache_addr_lo_o                              <= next_cache_addr_lo;
                  cache_ram_lo(to_integer(next_cache_addr_lo)) <= bank_lo_i;
                  next_cache_addr_lo                           <= next_cache_addr_lo + 1;
                  lo_load                                      <= '1';
                  restart                                      <= '1';
               end if;
            end if;

            if bank_hi_d /= bank_hi_i then
               found_v := false;
               for i in 0 to 2**G_CACHE_SIZE-1 loop
                  if cache_ram_hi(i) = bank_hi_i then
                     found_v         := true;
                     cache_addr_hi_o <= std_logic_vector(to_unsigned(i, G_CACHE_SIZE));
                     exit;
                  end if;
               end loop;
               if not found_v then
                  cache_addr_hi_o                              <= next_cache_addr_hi;
                  cache_ram_hi(to_integer(next_cache_addr_hi)) <= bank_hi_i;
                  next_cache_addr_hi                           <= next_cache_addr_hi + 1;
                  hi_load                                      <= '1';
                  restart                                      <= '1';
               end if;
            end if;
         end if;

         -- New cartridge: forget everything and load the start banks into slot 0
         if cart_valid_d = '0' and cart_valid_i = '1' then
            cache_addr_lo_o    <= (others => '0');
            cache_addr_hi_o    <= (others => '0');
            cache_ram_lo       <= (others => (others => '0'));
            cache_ram_hi       <= (others => (others => '0'));
            cache_ram_lo(0)    <= bank_lo_i;
            cache_ram_hi(0)    <= bank_hi_i;
            next_cache_addr_lo <= std_logic_vector(to_unsigned(1, G_CACHE_SIZE));
            next_cache_addr_hi <= std_logic_vector(to_unsigned(1, G_CACHE_SIZE));
            lo_load            <= '1';
            hi_load            <= '1';
         end if;

         if state = IDLE_ST then
            restart <= '0';
         end if;

         if rst_i = '1' then
            cart_valid_d    <= '0';
            cache_addr_lo_o <= (others => '0');
            cache_addr_hi_o <= (others => '0');
            lo_load         <= '0';
            hi_load         <= '0';
            restart         <= '0';
         end if;
      end if;
   end process p_crt_load;

end architecture synthesis;

