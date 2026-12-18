-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581: the read-ahead buffer. The WD1772 model presents a sector
-- only after it has passed under the head and its CRC was checked, so the
-- DOS asks for the next sector of a track when its ID has already gone by.
-- After a clean Read Sector the controller arms this engine (arm_i). It
-- listens to the decoder and captures the sectors that pass into a buffer of
-- 512 bytes, and the controller serves a matching request from there instead
-- of waiting for the next revolution.
--
--   S_OFF   not armed, nothing held
--   S_HUNT  waiting for an ID with a good CRC and N = 2 (the candidate)
--   S_DAM   waiting for its data mark, at most 43 byte times. A data mark
--           while busy_i is high is skipped (the buffer is being read out)
--   S_DATA  taking the data: held only with exactly 512 bytes and a good CRC
--
-- One buffer: the next data mark that starts a capture releases the held
-- sector, and 24 ms after its own data mark it is released anyway. kill_i
-- (step, side change, motor stop, disk change, write, ...) switches the
-- engine off and wins over everything in the same clock.
-- Details: doc/developers/the-1581-book.md, section "The read-ahead buffer"
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_rdahead is
  generic (
    G_DAM_TIMEOUT_CYC : natural := 68_800;      -- ID to data mark: 43 decoded byte-times
    -- 24 ms from a data mark: the longest a capture may take (a 512-byte data
    -- field with its CRC at 10 % under speed fits) and the longest a sector
    -- is held
    G_DATA_WD_CYC     : natural := 1_200_000
  );
  port (
    clk_i             : in  std_logic;          -- 50 MHz controller clock
    rst_i             : in  std_logic;

    arm_i             : in  std_logic;          -- 1-cycle pulse: start capturing (only from S_OFF)
    kill_i            : in  std_logic;          -- engine off, buffer invalid; wins over everything
    busy_i            : in  std_logic;          -- level: the buffer is being read out, start no capture
    consume_i         : in  std_logic;          -- 1-cycle pulse: the held sector was delivered, forget it

    -- decoder record stream (physical_1581_mfm_decoder)
    id_valid_i        : in  std_logic;
    id_crc_ok_i       : in  std_logic;
    id_c_i            : in  unsigned(7 downto 0);
    id_h_i            : in  unsigned(7 downto 0);
    id_r_i            : in  unsigned(7 downto 0);
    id_n_i            : in  unsigned(7 downto 0);
    data_start_i      : in  std_logic;
    data_byte_i       : in  unsigned(7 downto 0);
    data_byte_valid_i : in  std_logic;
    data_end_i        : in  std_logic;
    data_crc_ok_i     : in  std_logic;          -- valid at data_end_i
    data_deleted_i    : in  std_logic;          -- valid at data_end_i

    -- held sector: complete, data CRC good, exactly 512 bytes
    hold_v_o          : out std_logic;
    hold_c_o          : out unsigned(7 downto 0);
    hold_h_o          : out unsigned(7 downto 0);
    hold_r_o          : out unsigned(7 downto 0);
    hold_n_o          : out unsigned(7 downto 0);
    hold_deleted_o    : out std_logic;

    -- capture in flight: waiting for the data mark of this ID or taking its data
    cap_v_o           : out std_logic;
    cap_c_o           : out unsigned(7 downto 0);
    cap_r_o           : out unsigned(7 downto 0);

    -- buffer read port: rd_data_o shows the byte at rd_addr_i one clock later, valid while hold_v_o
    rd_addr_i         : in  unsigned(8 downto 0);
    rd_data_o         : out unsigned(7 downto 0) := (others => '0');

    -- observation
    active_o          : out std_logic           -- the engine is armed (not off)
  );
end entity physical_1581_rdahead;

architecture rtl of physical_1581_rdahead is

  constant C_SECTOR_BYTES : natural := 512;

  type st_t is (S_OFF, S_HUNT, S_DAM, S_DATA);
  signal st : st_t := S_OFF;

  -- candidate ID (the capture in flight)
  signal cand_c, cand_h, cand_r, cand_n : unsigned(7 downto 0) := (others => '0');

  -- held sector
  signal hold_v       : std_logic := '0';
  signal hold_c, hold_h, hold_r, hold_n : unsigned(7 downto 0) := (others => '0');
  signal hold_deleted : std_logic := '0';

  signal dam_cnt : natural range 0 to G_DAM_TIMEOUT_CYC := 0;   -- ID to data mark
  signal wd_cnt  : natural range 0 to G_DATA_WD_CYC := 0;       -- 24 ms since the last capture began
  signal cnt     : unsigned(9 downto 0) := (others => '0');     -- bytes stored, 0 .. 512

  -- the buffer: no reset, written through one port, read through one port
  type mem_t is array (0 to C_SECTOR_BYTES - 1) of unsigned(7 downto 0);
  signal mem    : mem_t := (others => (others => '0'));
  signal mem_we : std_logic;

begin

  hold_v_o       <= hold_v;
  hold_c_o       <= hold_c;
  hold_h_o       <= hold_h;
  hold_r_o       <= hold_r;
  hold_n_o       <= hold_n;
  hold_deleted_o <= hold_deleted;

  cap_v_o  <= '1' when st = S_DAM or st = S_DATA else '0';
  cap_c_o  <= cand_c;
  cap_r_o  <= cand_r;
  active_o <= '0' when st = S_OFF else '1';

  ---------------------------------------------------------------------------
  -- capture FSM. Priority in one clock: reset / kill, then consume (it wins
  -- over a capture that completes in the same clock), then the state rules
  -- in the order they are written. wd_cnt starts at every data mark that
  -- starts a capture and runs in every state: it ends a capture that takes
  -- too long, and it releases the sector that the capture left behind.
  ---------------------------------------------------------------------------
  fsm_p : process (clk_i)
    variable v_id_cand : boolean;

    -- a CRC-valid ID with N = 2 becomes the candidate; any other ID does not
    procedure take_id is
    begin
      if v_id_cand then
        cand_c  <= id_c_i;
        cand_h  <= id_h_i;
        cand_r  <= id_r_i;
        cand_n  <= id_n_i;
        dam_cnt <= G_DAM_TIMEOUT_CYC;
        st      <= S_DAM;
      else
        st      <= S_HUNT;
      end if;
    end procedure;
  begin
    if rising_edge(clk_i) then
      v_id_cand := id_crc_ok_i = '1' and id_n_i = C_SIZECODE_512;

      -- pragma translate_off
      assert not (busy_i = '1' and st = S_DATA)
        report "physical_1581_rdahead: busy_i while a capture is writing the buffer"
        severity error;
      -- pragma translate_on

      if rst_i = '1' or kill_i = '1' then
        st     <= S_OFF;
        hold_v <= '0';
      else
        if wd_cnt /= 0 then
          wd_cnt <= wd_cnt - 1;
        end if;

        case st is
          when S_OFF =>
            if arm_i = '1' then
              st <= S_HUNT;
            end if;

          when S_HUNT =>
            if id_valid_i = '1' then
              take_id;
            end if;

          when S_DAM =>
            if dam_cnt /= 0 then
              dam_cnt <= dam_cnt - 1;
            end if;
            if data_start_i = '1' then
              if busy_i = '1' then
                st <= S_HUNT;                  -- the buffer is being read out: skip this record
              else
                hold_v <= '0';                 -- the buffer is about to be overwritten
                cnt    <= (others => '0');
                wd_cnt <= G_DATA_WD_CYC;
                st     <= S_DATA;
              end if;
            elsif id_valid_i = '1' then
              take_id;                         -- a new candidate reloads the timer
            elsif dam_cnt = 0 then
              st <= S_HUNT;
            end if;

          when S_DATA =>
            if id_valid_i = '1' then
              take_id;                         -- the field was cut short by an ID
            elsif data_end_i = '1' then
              if data_crc_ok_i = '1' and cnt = C_SECTOR_BYTES then
                hold_v       <= '1';
                hold_c       <= cand_c;
                hold_h       <= cand_h;
                hold_r       <= cand_r;
                hold_n       <= cand_n;
                hold_deleted <= data_deleted_i;
              end if;
              st <= S_HUNT;
            elsif data_byte_valid_i = '1' then
              if cnt /= C_SECTOR_BYTES then
                cnt <= cnt + 1;                -- stored by ram_p in this clock
              else
                st <= S_HUNT;                  -- a 513th byte
              end if;
            elsif data_start_i = '1' then
              st <= S_HUNT;
            elsif wd_cnt = 0 then
              st <= S_HUNT;
            end if;
        end case;

        -- the held sector has become G_DATA_WD_CYC old
        if hold_v = '1' and wd_cnt = 0 then
          hold_v <= '0';
        end if;

        if consume_i = '1' then
          hold_v <= '0';
        end if;
      end if;
    end if;
  end process fsm_p;

  ---------------------------------------------------------------------------
  -- buffer. mem_we does not repeat the priorities of the FSM: in a clock in
  -- which the FSM does not count the written byte, the capture ends without a
  -- held sector anyway.
  ---------------------------------------------------------------------------
  mem_we <= '1' when st = S_DATA and data_byte_valid_i = '1' and cnt /= C_SECTOR_BYTES else '0';

  ram_p : process (clk_i)
  begin
    if rising_edge(clk_i) then
      if mem_we = '1' then
        mem(to_integer(cnt(8 downto 0))) <= data_byte_i;
      end if;
      rd_data_o <= mem(to_integer(rd_addr_i));
    end if;
  end process ram_p;

end architecture rtl;
