-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581: MFM encoder of the write path. For each byte that the
-- controller hands over (valid_i) it returns the 16-cell channel word one
-- clock later, and it keeps the CRC of the field that is being written:
--
--     word = c7 d7 c6 d6 ... c0 d0        (bit 15 = c7, leaves first)
--     c_i  = not d_(i+1) and not d_i      (d_8 = last data bit of the byte before)
--
-- The last data bit is carried across every byte boundary, also across sync
-- marks and CRC bytes. A missing clock cell ruins the disk, and a simulation
-- does not notice it unless it decodes the flux on its own.
--
-- mark_i writes a sync mark instead of byte_i: A1 = 0x4489 and C2 = 0x5224,
-- each with one clock cell missing. The CRC is preset to 0xFFFF before the
-- byte if crc_reset_i is set. The controller writes crc_o as two plain bytes,
-- high byte first.
-- Details: doc/developers/the-1581-book.md, section "The MFM encoder"
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_mfm_encoder is
  port (
    clk_i        : in  std_logic;                      -- 50 MHz controller clock
    rst_i        : in  std_logic;                      -- synchronous reset
    start_i      : in  std_logic;                      -- p := '0', CRC := 0xFFFF; may come with valid_i
    byte_i       : in  std_logic_vector(7 downto 0);   -- data byte (ignored for a mark)
    mark_i       : in  enc_mark_t;                     -- ENC_MARK_NONE / _A1 / _C2, "11" is reserved
    crc_feed_i   : in  std_logic;                      -- include this byte in the CRC
    crc_reset_i  : in  std_logic;                      -- preset the CRC before feeding this byte
    valid_i      : in  std_logic;                      -- 1-cycle strobe: encode now
    ready_o      : out std_logic;                      -- CRC idle, crc_o final, next strobe allowed
    word_o       : out std_logic_vector(15 downto 0);  -- channel word, MSB leaves first
    word_valid_o : out std_logic;                      -- 1 cycle, one clock after valid_i
    crc_o        : out std_logic_vector(15 downto 0)   -- running CRC-16
  );
end entity physical_1581_mfm_encoder;

architecture rtl of physical_1581_mfm_encoder is

  -- The CRC is serial: 1 load + 8 shifts + 1 output register until crc_o is final. ready_o is
  -- low that long after a strobe that feeds or presets the CRC, and after rst_i. A CRC strobe or
  -- start_i while ready_o is low corrupts the CRC (the simulation reports it). In a session the
  -- first strobes come a few clocks apart while the word FIFO of the writer fills, then one
  -- every 1600 clocks (32 us).
  constant C_ENC_CRC_BUSY : natural := 10;

  signal p_r        : std_logic := '0';                -- carried previous data bit
  signal word_r     : std_logic_vector(15 downto 0) := (others => '0');
  signal wvalid_r   : std_logic := '0';
  signal busy_cnt   : natural range 0 to C_ENC_CRC_BUSY := 0;

  signal crc_byte   : unsigned(7 downto 0);
  signal crc_feed   : std_logic;
  signal crc_reset  : std_logic;
  signal crc_value  : unsigned(15 downto 0);
  signal crc_ready  : std_logic;

  -- MFM channel word of a plain byte after carried bit p.
  function mfm_word(b : std_logic_vector(7 downto 0); p : std_logic)
    return std_logic_vector is
    variable d : std_logic_vector(8 downto 0);
    variable w : std_logic_vector(15 downto 0);
  begin
    d := p & b;
    for i in 7 downto 0 loop
      w(2 * i + 1) := (not d(i + 1)) and (not d(i));   -- clock cell c_i
      w(2 * i)     := d(i);                            -- data cell d_i
    end loop;
    return w;
  end function;

begin

  -----------------------------------------------------------------------------
  -- CRC engine (combinational strobes, same clock)
  -----------------------------------------------------------------------------
  crc_byte  <= x"A1" when mark_i = ENC_MARK_A1 else
               x"C2" when mark_i = ENC_MARK_C2 else
               unsigned(byte_i);
  crc_feed  <= valid_i and crc_feed_i and not rst_i;
  crc_reset <= rst_i or start_i or (valid_i and crc_reset_i);

  i_crc : entity work.physical_1581_crc
    port map (
      clk_i       => clk_i,
      crc_byte_i  => crc_byte,
      crc_feed_i  => crc_feed,
      crc_reset_i => crc_reset,
      crc_ready_o => crc_ready,
      crc_value_o => crc_value
    );

  ready_o      <= '1' when busy_cnt = 0 else '0';
  word_o       <= word_r;
  word_valid_o <= wvalid_r;
  crc_o        <= std_logic_vector(crc_value);

  -----------------------------------------------------------------------------
  -- Encoder
  -----------------------------------------------------------------------------
  enc_proc : process (clk_i)
    variable v_p : std_logic;
  begin
    if rising_edge(clk_i) then
      wvalid_r <= '0';
      if busy_cnt /= 0 then
        busy_cnt <= busy_cnt - 1;
      end if;

      v_p := p_r;
      if start_i = '1' then
        -- pragma translate_off
        assert busy_cnt = 0
          report "physical_1581_mfm_encoder: start_i while ready_o = '0'"
          severity error;
        -- pragma translate_on
        v_p := '0';
        p_r <= '0';
        if busy_cnt = 0 then
          busy_cnt <= 1;                        -- crc_o shows 0xFFFF one clock later
        end if;
      end if;

      if valid_i = '1' then
        -- pragma translate_off
        assert not ((crc_feed_i = '1' or crc_reset_i = '1') and busy_cnt /= 0)
          report "physical_1581_mfm_encoder: CRC strobe while ready_o = '0'"
          severity error;
        assert mark_i /= "11"
          report "physical_1581_mfm_encoder: reserved mark code 11"
          severity error;
        -- pragma translate_on
        case mark_i is
          when ENC_MARK_A1 =>
            word_r <= C_MFM_SYNC_A1;
            p_r    <= '1';                      -- bit 0 of A1
          when ENC_MARK_C2 =>
            word_r <= C_MFM_SYNC_C2;
            p_r    <= '0';                      -- bit 0 of C2
          when others =>
            word_r <= mfm_word(byte_i, v_p);
            p_r    <= byte_i(0);
        end case;
        wvalid_r <= '1';
        if crc_feed_i = '1' or crc_reset_i = '1' then
          busy_cnt <= C_ENC_CRC_BUSY;
        end if;
      end if;

      if rst_i = '1' then
        -- The preset of the CRC freezes a byte that is still shifting instead
        -- of canceling it, so ready_o stays low until that shift is over.
        p_r      <= '0';
        wvalid_r <= '0';
        busy_cnt <= C_ENC_CRC_BUSY;
      end if;
    end if;
  end process enc_proc;

end architecture rtl;
