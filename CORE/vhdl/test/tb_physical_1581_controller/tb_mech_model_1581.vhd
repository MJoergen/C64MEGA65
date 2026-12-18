-------------------------------------------------------------------------------
-- tb_mech_model_1581.vhd: self-test of the mechanism model
--
-- mech_model_1581 (model) drives the real physical_1581_mfm_decoder:
--   1. at cylinder 0, side 0 the decoder reads good records whose 512 bytes
--      equal golden_payload
--   2. one step pulse toward higher cylinders moves the head to cylinder 1,
--      and the records read from then on are those of cylinder 1
-- G_INDEX_PERIOD is 20 ms only to keep the run short.
--
-- Run (B = absolute work folder; P = CORE/vhdl/physical_1581, T = CORE/vhdl/test):
--   ghdl -a --std=08 --workdir=B $P/physical_1581_pkg.vhd $P/physical_1581_crc.vhd \
--     $P/physical_1581_mfm_gaps.vhd $P/physical_1581_mfm_quantise.vhd \
--     $P/physical_1581_mfm_gaps_to_bits.vhd $P/physical_1581_mfm_bits_to_bytes.vhd \
--     $P/physical_1581_mfm_decoder.vhd $T/tb_physical_1581_codec/mfm_flux_gen_pkg.vhd \
--     golden_1581_pkg.vhd mech_model_1581.vhd tb_mech_model_1581.vhd (of this folder)
--   ghdl --elab-run --std=08 --workdir=B tb_mech_model_1581 --assert-level=error
-- Result: "ALL TESTS PASSED", errors are reported as "FAIL: ...".
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;
use work.golden_1581_pkg.all;

entity tb_mech_model_1581 is
end entity;

architecture sim of tb_mech_model_1581 is

  signal clk : std_logic := '0';
  signal rst : std_logic := '1';

  -- controller-driven mechanism inputs (this TB stands in for the controller)
  signal f_motora   : std_logic := '0';   -- motor on   (active-low)
  signal f_selecta  : std_logic := '0';   -- selected   (active-low)
  signal f_side1    : std_logic := '0';   -- side 0 (pin low = first half of a D81)
  signal f_stepdir  : std_logic := '0';   -- toward higher cyl
  signal f_step     : std_logic := '1';   -- idle high  (active-low pulse)
  signal f_density  : std_logic := '1';

  signal cfg_present : std_logic := '1';
  signal cfg_wprot   : std_logic := '0';
  signal cfg_change  : std_logic := '0';

  -- mechanism outputs
  signal f_index        : std_logic;
  signal f_track0       : std_logic;
  signal f_writeprotect : std_logic;
  signal f_diskchanged  : std_logic;
  signal f_rdata        : std_logic;
  signal cur_cyl        : integer;

  -- decoder outputs
  signal id_valid        : std_logic;
  signal id_c, id_h, id_r, id_n : unsigned(7 downto 0);
  signal id_crc_ok       : std_logic;
  signal id_crc_stored   : unsigned(15 downto 0);
  signal data_start      : std_logic;
  signal data_deleted    : std_logic;
  signal data_byte       : unsigned(7 downto 0);
  signal data_byte_valid : std_logic;
  signal data_end        : std_logic;
  signal data_crc_ok     : std_logic;
  signal locked          : std_logic;
  signal gap_error       : std_logic;
  signal last_gap        : unsigned(15 downto 0);

  -- captured / snapshotted record
  type arr_t is array (0 to 511) of unsigned(7 downto 0);
  signal cap      : arr_t := (others => (others => '0'));
  signal cap_idx  : integer := 0;
  signal pend_c   : integer := 0;
  signal pend_sec : integer := 0;
  signal pend_id_ok : std_logic := '0';

  -- one completed record, stable until the next record completes
  signal rec_cap     : arr_t := (others => (others => '0'));
  signal rec_c       : integer := -1;
  signal rec_sec     : integer := 0;
  signal rec_id_ok   : std_logic := '0';
  signal rec_data_ok : std_logic := '0';
  signal rec_done    : integer := 0;      -- bumps once per completed data field

  function hs(v : unsigned) return string is
  begin
    return to_hstring(std_logic_vector(v));
  end function;

begin

  clk <= not clk after 10 ns;             -- 50 MHz controller clock

  ---------------------------------------------------------------------------
  -- device under test: mechanism model + real read decoder, RDATA wired across
  ---------------------------------------------------------------------------
  i_mech : entity work.mech_model_1581
    generic map (
      G_INDEX_PERIOD => 20 ms,
      G_INDEX_LOW    => 2 ms,
      G_NUM_CYL      => 80
    )
    port map (
      f_motora_i       => f_motora,
      f_selecta_i      => f_selecta,
      f_side1_i        => f_side1,
      f_stepdir_i      => f_stepdir,
      f_step_i         => f_step,
      f_density_i      => f_density,
      cfg_present_i    => cfg_present,
      cfg_wprot_i      => cfg_wprot,
      cfg_change_i     => cfg_change,
      f_index_o        => f_index,
      f_track0_o       => f_track0,
      f_writeprotect_o => f_writeprotect,
      f_diskchanged_o  => f_diskchanged,
      f_rdata_o        => f_rdata,
      cur_cyl_o        => cur_cyl
    );

  i_dec : entity work.physical_1581_mfm_decoder
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => id_valid, id_c_o => id_c, id_h_o => id_h, id_r_o => id_r,
      id_n_o => id_n, id_crc_ok_o => id_crc_ok, id_crc_stored_o => id_crc_stored,
      data_start_o => data_start, data_deleted_o => data_deleted,
      data_byte_o => data_byte, data_byte_valid_o => data_byte_valid,
      data_end_o => data_end, data_crc_ok_o => data_crc_ok,
      locked_o => locked, gap_error_o => gap_error, last_gap_o => last_gap
    );

  ---------------------------------------------------------------------------
  -- capture: latch the ID, collect the data field, publish the record at
  -- data_end
  ---------------------------------------------------------------------------
  capture : process (clk)
  begin
    if rising_edge(clk) then
      if id_valid = '1' then
        pend_c     <= to_integer(id_c);
        pend_sec   <= to_integer(id_r);
        pend_id_ok <= id_crc_ok;
      end if;

      if data_start = '1' then
        cap_idx <= 0;
      elsif data_byte_valid = '1' then
        cap(cap_idx) <= data_byte;
        cap_idx <= cap_idx + 1;
      end if;

      if data_end = '1' then
        rec_cap     <= cap;               -- snapshot the 512 bytes
        rec_c       <= pend_c;
        rec_sec     <= pend_sec;
        rec_id_ok   <= pend_id_ok;
        rec_data_ok <= data_crc_ok;
        rec_done    <= rec_done + 1;
      end if;
    end if;
  end process;

  ---------------------------------------------------------------------------
  -- stimulus + self-checks
  ---------------------------------------------------------------------------
  stim : process

    -- Block until a completed record matches (cyl, side 0), then verify all
    -- 512 payload bytes against the golden source.
    procedure expect_track(exp_cyl : integer) is
    begin
      loop
        wait on rec_done;                 -- a new record has completed
        if rec_c = exp_cyl and rec_id_ok = '1' and rec_data_ok = '1' then
          report "record: cyl=" & integer'image(rec_c)
               & " sec=" & integer'image(rec_sec)
               & " id_crc_ok=1 data_crc_ok=1";
          for off in 0 to 511 loop
            assert rec_cap(off) = golden_payload(exp_cyl, 0, rec_sec, off)
              report "FAIL: cyl " & integer'image(exp_cyl)
                   & " sec " & integer'image(rec_sec)
                   & " byte[" & integer'image(off) & "] = " & hs(rec_cap(off))
                   & " expected " & hs(golden_payload(exp_cyl, 0, rec_sec, off))
              severity error;
          end loop;
          assert rec_sec >= 1 and rec_sec <= 10
            report "FAIL: decoded sector out of range: " & integer'image(rec_sec)
            severity error;
          report "cyl " & integer'image(exp_cyl)
               & " payload byte-for-byte MATCH (512 bytes, sec "
               & integer'image(rec_sec) & ")";
          exit;
        end if;
      end loop;
    end procedure;

  begin
    -- static sensor levels (active low)
    rst <= '1';
    wait for 400 ns;
    rst <= '0';
    wait for 400 ns;
    assert f_writeprotect = '1'
      report "FAIL: write-protect asserted with cfg_wprot=0" severity error;
    assert f_diskchanged = '1'
      report "FAIL: disk-changed asserted with cfg_change=0" severity error;
    assert cur_cyl = 0
      report "FAIL: head not at cylinder 0 at start" severity error;
    assert f_track0 = '0'
      report "FAIL: track-0 sensor not active at cylinder 0" severity error;

    ------------------------------------------------------------------ phase 1
    report "PHASE 1: expecting cyl=0 records from the spinning disk";
    expect_track(0);

    ------------------------------------------------------------------ step
    -- one active-low step pulse, direction = toward higher cylinder
    f_stepdir <= '0';
    wait for 1 us;                        -- DIR setup
    f_step <= '0';
    wait for 4 us;                        -- active-low step pulse
    f_step <= '1';
    wait for 100 us;                      -- let the head settle
    assert cur_cyl = 1
      report "FAIL: head did not advance to cylinder 1 (cur_cyl="
           & integer'image(cur_cyl) & ")" severity error;
    assert f_track0 = '1'
      report "FAIL: track-0 sensor still active after stepping off track 0"
      severity error;
    report "STEP OK: head advanced to cylinder " & integer'image(cur_cyl);

    ------------------------------------------------------------------ phase 2
    report "PHASE 2: expecting cyl=1 records after the step";
    expect_track(1);

    report "tb_mech_model_1581: ALL TESTS PASSED";
    finish;
  end process;

  ---------------------------------------------------------------------------
  -- diagnostics
  ---------------------------------------------------------------------------
  dbg : process (clk)
    variable plock : std_logic := '0';
  begin
    if rising_edge(clk) then
      if locked = '1' and plock = '0' then
        report "decoder LOCKED";
      end if;
      plock := locked;
      if id_valid = '1' then
        report "ID_VALID C=" & hs(id_c) & " H=" & hs(id_h) & " R=" & hs(id_r)
             & " N=" & hs(id_n) & " crc_ok=" & std_logic'image(id_crc_ok);
      end if;
    end if;
  end process;

  ---------------------------------------------------------------------------
  -- global timeout
  ---------------------------------------------------------------------------
  guard : process
  begin
    wait for 1 sec;
    report "FAIL: global timeout" severity failure;
  end process;

end architecture sim;
