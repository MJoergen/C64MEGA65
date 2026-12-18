-------------------------------------------------------------------------------
-- tb_physical_1581_controller.vhd: read operations of the controller in a loop
--
-- Real RTL: physical_1581_controller and physical_1581_rdfifo. Model:
-- mech_model_1581, which spins, steps and sends DD-MFM flux in real time. The
-- bench plays fdc1772.v and sends requests over the toggle interface:
--   * READY comes; Read Sector returns RES_OK and the golden 512 bytes
--   * Read Address returns C and N of the current cylinder; Verify is RES_OK
--   * a step in moves the head to cylinder 1; Read Sector there matches
--   * a sector that does not exist gives RNF
--   * every done carries the tag of its own request; a request sent while the
--     controller is busy is latched and served afterwards
--   * an abort by a disk change with a latched request: both end with their
--     own tags, the done toggles are at least 8 clocks apart (fdc1772.v
--     samples them twice), and the controller recovers
--   * rd_done_seq_o only changes together with a done toggle (monitor)
-- The controller's timing generics are scaled down where they wait for index
-- pulses; the flux itself runs at its real 2 us cells. Runs about 34 min.
--
-- Run: analyze the physical_1581 tree, the test packages, mech_model_1581 and
--   this file (regression_1581/reg_setup.sh does it), then
--   ghdl --elab-run --std=08 --workdir=B tb_physical_1581_controller --assert-level=error
-- Result: "ALL TESTS PASSED", errors are reported as "FAIL: ...".
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.env.all;
use work.physical_1581_pkg.all;
use work.golden_1581_pkg.all;

entity tb_physical_1581_controller is
end entity;

architecture sim of tb_physical_1581_controller is
  signal clk    : std_logic := '0';           -- 50 MHz controller clock
  signal rdclk  : std_logic := '0';           -- ~16 MHz drive-side FIFO read clock
  signal rst    : std_logic := '1';

  -- controller <-> mechanism pins
  signal f_rdata, f_index, f_track0, f_wprot, f_change : std_logic;
  signal f_motora, f_selecta, f_side1, f_stepdir, f_step, f_density : std_logic;

  -- controller ABI
  signal phys_active   : std_logic := '0';
  signal cia_motor_on  : std_logic := '0';
  signal cia_side      : std_logic := '0';
  signal step_req      : std_logic := '0';
  signal step_outward  : std_logic := '0';
  signal step_ack      : std_logic;
  signal rd_req        : std_logic := '0';
  signal rd_op         : std_logic_vector(2 downto 0) := RDOP_READ_SECTOR;
  signal rd_track      : unsigned(7 downto 0) := (others => '0');
  signal rd_side       : std_logic := '0';
  signal rd_sector     : unsigned(7 downto 0) := (others => '0');
  signal rd_seq        : std_logic_vector(1 downto 0) := "00";
  signal rd_cancel     : std_logic := '0';
  signal rd_done       : std_logic;
  signal rd_done_seq   : std_logic_vector(1 downto 0);
  signal rd_result     : std_logic_vector(4 downto 0);
  signal rd_crc_err, rd_rnf, rd_deleted : std_logic;
  signal rd_c, rd_h, rd_r, rd_n : unsigned(7 downto 0);

  -- controller -> rdfifo -> drain
  signal byte_data : unsigned(7 downto 0);
  signal byte_wr   : std_logic;
  signal fifo_full : std_logic;
  signal rd_en     : std_logic;
  signal rd_data   : unsigned(7 downto 0);
  signal rd_empty  : std_logic;

  signal st_media_ready, st_index, st_track0, st_wprot, st_change : std_logic;
  signal st_motor_on, st_head_settled, st_locked : std_logic;
  signal st_head_cyl : unsigned(7 downto 0);

  signal cur_cyl : integer;

  -- disk change line of the model, for the abort test
  signal cfg_change : std_logic := '0';

  -- capture
  type arr_t is array (0 to 4095) of unsigned(7 downto 0);
  signal cap     : arr_t := (others => (others => '0'));
  signal cap_idx : integer := 0;

  function hs(v : unsigned) return string is
  begin return to_hstring(std_logic_vector(v)); end function;
begin

  clk   <= not clk   after 10 ns;   -- 50 MHz
  rdclk <= not rdclk after 30 ns;   -- ~16.7 MHz

  dut : entity work.physical_1581_controller
    generic map (
      G_CAPABLE => true,
      G_READY_WD_CYC    => 150_000_000,    -- 3 s
      G_SEARCH_EDGES    => 3,              -- keep RNF bounded (~ up to 3 index periods)
      G_PERIOD_MAX_CYC  => 12_500_000      -- 250 ms
    )
    port map (
      clk_i => clk, rst_i => rst,
      f_rdata_i => f_rdata, f_index_i => f_index, f_track0_i => f_track0,
      f_writeprotect_i => f_wprot, f_diskchanged_i => f_change,
      f_motora_o => f_motora, f_selecta_o => f_selecta, f_side1_o => f_side1,
      f_stepdir_o => f_stepdir, f_step_o => f_step, f_density_o => f_density,
      phys_active_i => phys_active, cia_motor_on_i => cia_motor_on, cia_side_i => cia_side,
      step_req_tgl_i => step_req, step_outward_i => step_outward, step_ack_tgl_o => step_ack,
      rd_req_tgl_i => rd_req, rd_op_i => rd_op, rd_track_i => rd_track, rd_side_i => rd_side,
      rd_sector_i => rd_sector, rd_seq_i => rd_seq, rd_cancel_tgl_i => rd_cancel,
      rd_done_tgl_o => rd_done, rd_done_seq_o => rd_done_seq,
      rd_result_o => rd_result, rd_crc_err_o => rd_crc_err, rd_rnf_o => rd_rnf,
      rd_deleted_o => rd_deleted, rd_c_o => rd_c, rd_h_o => rd_h, rd_r_o => rd_r, rd_n_o => rd_n,
      byte_data_o => byte_data, byte_wr_o => byte_wr, byte_ovf_i => fifo_full,
      st_media_ready_o => st_media_ready, st_index_o => st_index, st_track0_o => st_track0,
      st_wprot_o => st_wprot, st_change_o => st_change, st_motor_on_o => st_motor_on,
      st_head_settled_o => st_head_settled, st_head_cyl_o => st_head_cyl, st_locked_o => st_locked
    );

  i_fifo : entity work.physical_1581_rdfifo
    generic map (G_AW => 6)
    port map (
      wr_clk_i => clk, wr_rst_i => rst, wr_en_i => byte_wr, wr_data_i => byte_data, wr_full_o => fifo_full,
      rd_clk_i => rdclk, rd_rst_i => rst, rd_en_i => rd_en, rd_data_o => rd_data, rd_empty_o => rd_empty
    );

  i_mech : entity work.mech_model_1581
    generic map (G_INDEX_PERIOD => 200 ms, G_INDEX_LOW => 2 ms, G_NUM_CYL => 80)
    port map (
      f_motora_i => f_motora, f_selecta_i => f_selecta, f_side1_i => f_side1,
      f_stepdir_i => f_stepdir, f_step_i => f_step, f_density_i => f_density,
      cfg_present_i => '1', cfg_wprot_i => '0', cfg_change_i => cfg_change,
      f_index_o => f_index, f_track0_o => f_track0, f_writeprotect_o => f_wprot,
      f_diskchanged_o => f_change, f_rdata_o => f_rdata, cur_cyl_o => cur_cyl
    );

  -- The done tag may only change together with a done toggle. A tag that
  -- follows the request register would change when a request is accepted, and
  -- fdc1772.v could pair an old result with the new request.
  tag_mon : process (clk)
    variable prev_tag  : std_logic_vector(1 downto 0) := "00";
    variable prev_done : std_logic := '0';
  begin
    if rising_edge(clk) then
      assert (rd_done_seq = prev_tag) or (rd_done /= prev_done)
        report "FAIL: rd_done_seq changed without a rd_done toggle" severity error;
      prev_tag  := rd_done_seq;
      prev_done := rd_done;
    end if;
  end process;

  -- greedily drain the read FIFO into cap[]
  rd_en <= not rd_empty;
  drain : process (rdclk)
  begin
    if rising_edge(rdclk) then
      if rd_empty = '0' then
        cap(cap_idx) <= rd_data;
        cap_idx <= cap_idx + 1;
      end if;
    end if;
  end process;

  stim : process
    variable prev_done : std_logic;
    variable prev_ack  : std_logic;
    variable base      : integer;
    variable seq_cnt   : unsigned(1 downto 0) := "00";   -- mirrors fdc1772 phys_rd_seq
    variable t1, t2    : time;                           -- spacing of the done toggles

    procedure do_read(op : std_logic_vector(2 downto 0); trk, secn : integer) is
    begin
      rd_op     <= op;
      rd_track  <= to_unsigned(trk, 8);
      rd_sector <= to_unsigned(secn, 8);
      rd_side   <= '1';       -- fdc1772 convention: '1' = logical side 0 (~PA0)
      seq_cnt   := seq_cnt + 1;                    -- every new op bumps the tag
      rd_seq    <= std_logic_vector(seq_cnt);
      wait until rising_edge(clk);
      wait until rising_edge(clk);
      prev_done := rd_done;
      rd_req <= not rd_req;                        -- fire request
      wait until rd_done /= prev_done for 2 sec;
      assert rd_done /= prev_done report "TIMEOUT waiting for rd_done" severity failure;
      assert rd_done_seq = std_logic_vector(seq_cnt)
        report "FAIL: rd_done_seq=" & to_hstring("00" & unsigned(rd_done_seq))
             & " expected " & to_hstring("00" & seq_cnt) severity error;
    end procedure;

    procedure do_step(outward : std_logic) is
    begin
      step_outward <= outward;
      wait until rising_edge(clk);
      wait until rising_edge(clk);
      prev_ack := step_ack;
      step_req <= not step_req;
      wait until step_ack /= prev_ack for 1 sec;
      assert step_ack /= prev_ack report "TIMEOUT waiting for step_ack" severity failure;
    end procedure;

    procedure check_payload(cyl, side, secn : integer) is
    begin
      wait for 200 us;                              -- let the FIFO fully drain
      assert (cap_idx - base) = 512
        report "FAIL: got " & integer'image(cap_idx - base) & " bytes, expected 512" severity error;
      for off in 0 to 511 loop
        assert cap(base + off) = golden_payload(cyl, side, secn, off)
          report "FAIL: payload["&integer'image(off)&"]="&hs(cap(base+off))
               & " exp "&hs(golden_payload(cyl,side,secn,off)) severity error;
      end loop;
      report "  payload cyl="&integer'image(cyl)&" sec="&integer'image(secn)&" MATCH (512 bytes)";
    end procedure;
  begin
    rst <= '1'; wait for 500 ns; rst <= '0'; wait for 500 ns;
    -- cia_side = '1' is side 0 of the DOS (fdc1772.v sends ~PA0); the
    -- controller turns it into f_side1 = '0', side 0 of the model
    phys_active <= '1'; cia_motor_on <= '1'; cia_side <= '1';
    wait for 50 us;                                 -- let active/motor synchronize

    -- Restore: one step out clears the disk change latch of the power-up and
    -- brings the head to track 0, as the 1581 ROM does at its start. Steps
    -- are allowed while READY is still false.
    do_step('1');
    report "Restore step done (clears power-up disk-change latch); cur_cyl=" & integer'image(cur_cyl);

    -- wait for media ready
    wait until st_media_ready = '1' for 2 sec;
    assert st_media_ready = '1' report "FAIL: media never ready" severity failure;
    report "media_ready asserted, head_settled=" & std_logic'image(st_head_settled);
    wait until st_head_settled = '1' for 100 ms;

    -- === Read Sector cyl0 sec1 =============================================
    base := cap_idx;
    do_read(RDOP_READ_SECTOR, 0, 1);
    assert rd_result = RES_OK report "FAIL: read0 result=" & hs("000" & unsigned(rd_result)) severity error;
    report "Read Sector cyl0 sec1: result OK, R=" & hs(rd_r) & " N=" & hs(rd_n) & " deleted=" & std_logic'image(rd_deleted);
    check_payload(0, 0, 1);

    -- === Read Address (current cyl) ========================================
    base := cap_idx;
    do_read(RDOP_READ_ADDRESS, 0, 0);
    assert rd_c = x"00" report "FAIL: read-address C=" & hs(rd_c) & " expected 00" severity error;
    assert rd_n = x"02" report "FAIL: read-address N=" & hs(rd_n) & " expected 02" severity error;
    wait for 50 us;
    assert (cap_idx - base) = 6 report "FAIL: read-address produced " & integer'image(cap_idx-base) & " bytes, expected 6" severity error;
    assert cap(base) = x"00" report "FAIL: read-address byte0 (C) = " & hs(cap(base)) severity error;
    assert cap(base+3) = x"02" report "FAIL: read-address byte3 (N) = " & hs(cap(base+3)) severity error;
    report "Read Address: C=" & hs(rd_c) & " R=" & hs(rd_r) & " N=" & hs(rd_n) & " (6 bytes)";

    -- === Verify cyl0 =======================================================
    do_read(RDOP_VERIFY, 0, 0);
    assert rd_result = RES_OK report "FAIL: verify result=" & hs("000" & unsigned(rd_result)) severity error;
    report "Verify cyl0: OK";

    -- === Step In to cyl1, then Read Sector cyl1 sec1 =======================
    do_step('0');                                   -- outward='0' -> toward higher cylinder
    wait for 100 us;
    assert cur_cyl = 1 report "FAIL: after step, model cur_cyl=" & integer'image(cur_cyl) & " expected 1" severity error;
    report "Step In: head now at cyl " & integer'image(cur_cyl) & " (estimate " & hs(st_head_cyl) & ")";
    -- wait for head settle after the step
    wait until st_head_settled = '1' for 100 ms;
    base := cap_idx;
    do_read(RDOP_READ_SECTOR, 1, 1);
    assert rd_result = RES_OK report "FAIL: read1 result=" & hs("000" & unsigned(rd_result)) severity error;
    report "Read Sector cyl1 sec1: OK";
    check_payload(1, 0, 1);

    -- === Read a non-existent sector -> RNF =================================
    do_read(RDOP_READ_SECTOR, 1, 11);
    assert rd_result = RES_RECORD_NOT_FOUND report "FAIL: bad-sector result=" & hs("000" & unsigned(rd_result)) & " expected RNF" severity error;
    assert rd_rnf = '1' report "FAIL: bad-sector rnf not set" severity error;
    report "Read Sector cyl1 sec11 (absent): RNF as expected";

    -- === Latched request and the tag of each done ===========================
    -- Request B (cyl1 sec3) comes while A (cyl1 sec2) is busy: B is latched and
    -- served after A, each with its own tag and its own payload.
    base := cap_idx;
    rd_op     <= RDOP_READ_SECTOR;
    rd_track  <= to_unsigned(1, 8);
    rd_sector <= to_unsigned(2, 8);
    rd_side   <= '1';
    seq_cnt   := seq_cnt + 1;
    rd_seq    <= std_logic_vector(seq_cnt);
    wait until rising_edge(clk);
    wait until rising_edge(clk);
    prev_done := rd_done;
    rd_req <= not rd_req;                          -- request A
    wait for 100 us;                               -- A is now busy (RD_WAIT/RD_SEARCH)
    rd_sector <= to_unsigned(3, 8);
    seq_cnt   := seq_cnt + 1;
    rd_seq    <= std_logic_vector(seq_cnt);
    wait until rising_edge(clk);
    wait until rising_edge(clk);
    rd_req <= not rd_req;                          -- request B while A is busy
    -- completion of A (tag = seq_cnt - 1)
    wait until rd_done /= prev_done for 2 sec;
    assert rd_done /= prev_done report "TIMEOUT waiting for done(A)" severity failure;
    assert rd_result = RES_OK
      report "FAIL: pending-test op A result=" & hs("000" & unsigned(rd_result)) severity error;
    assert rd_done_seq = std_logic_vector(seq_cnt - 1)
      report "FAIL: op A done tag=" & to_hstring("00" & unsigned(rd_done_seq)) severity error;
    prev_done := rd_done;
    check_payload(1, 0, 2);                        -- A's 512 bytes
    base := cap_idx;
    -- completion of B (the latched pending request, tag = seq_cnt)
    wait until rd_done /= prev_done for 2 sec;
    assert rd_done /= prev_done report "TIMEOUT waiting for done(B) -- pending request LOST" severity failure;
    assert rd_result = RES_OK
      report "FAIL: pending-test op B result=" & hs("000" & unsigned(rd_result)) severity error;
    assert rd_done_seq = std_logic_vector(seq_cnt)
      report "FAIL: op B done tag=" & to_hstring("00" & unsigned(rd_done_seq)) severity error;
    check_payload(1, 0, 3);                        -- B's 512 bytes
    report "Pending-request latch: B latched while A busy, both completed with own tags";

    -- === Abort with a latched request ======================================
    -- A is busy, B is latched, then the disk change line goes active and stays.
    -- A ends with RES_DISK_CHANGED and its tag, B follows at least 8 clocks
    -- later (else the synchronizer of fdc1772.v could swallow a toggle) and
    -- ends in the same way with its own tag.
    rd_op     <= RDOP_READ_SECTOR;
    rd_track  <= to_unsigned(1, 8);
    rd_sector <= to_unsigned(2, 8);
    rd_side   <= '1';
    seq_cnt   := seq_cnt + 1;
    rd_seq    <= std_logic_vector(seq_cnt);
    wait until rising_edge(clk);
    wait until rising_edge(clk);
    prev_done := rd_done;
    rd_req <= not rd_req;                          -- request A
    wait for 100 us;                               -- A is busy (a sector read
                                                   -- needs >= 16 ms to complete)
    rd_sector <= to_unsigned(3, 8);
    seq_cnt   := seq_cnt + 1;
    rd_seq    <= std_logic_vector(seq_cnt);
    wait until rising_edge(clk);
    wait until rising_edge(clk);
    rd_req <= not rd_req;                          -- request B: latched while A busy
    wait for 50 us;
    cfg_change <= '1';                             -- persistent disk change -> abort
    wait until rd_done /= prev_done for 100 ms;
    assert rd_done /= prev_done report "TIMEOUT waiting for abort done(A)" severity failure;
    t1 := now;
    assert rd_result = RES_DISK_CHANGED
      report "FAIL: abort A result=" & hs("000" & unsigned(rd_result)) severity error;
    assert rd_done_seq = std_logic_vector(seq_cnt - 1)
      report "FAIL: abort A done tag=" & to_hstring("00" & unsigned(rd_done_seq)) severity error;
    prev_done := rd_done;
    -- B is served only after the spacing counter expires, then aborts at once
    wait until rd_done /= prev_done for 100 ms;
    assert rd_done /= prev_done report "TIMEOUT waiting for abort done(B) -- pending request LOST after abort" severity failure;
    t2 := now;
    assert rd_result = RES_DISK_CHANGED
      report "FAIL: abort B result=" & hs("000" & unsigned(rd_result)) severity error;
    assert rd_done_seq = std_logic_vector(seq_cnt)
      report "FAIL: abort B done tag=" & to_hstring("00" & unsigned(rd_done_seq)) severity error;
    assert (t2 - t1) >= 160 ns
      report "FAIL: done toggles only " & time'image(t2 - t1) & " apart (< 8 clk cycles)" severity error;
    report "Abort with pending: A+B aborted with own tags, dones spaced " & time'image(t2 - t1);

    -- Recovery: release the change line, step as the DOS does (clears the
    -- latch), then a Read Address. Its C is not checked: the model changes the
    -- cylinder of its flux only once per revolution, so the read may still see
    -- the old one. What counts is a clean completion with 6 bytes and its tag.
    cfg_change <= '0';
    wait for 20 us;
    do_step('1');                                  -- clears the change latch
    wait for 1 us;
    assert st_change = '0' report "FAIL: change latch not cleared by the step" severity error;
    wait until st_head_settled = '1' for 100 ms;
    base := cap_idx;
    do_read(RDOP_READ_ADDRESS, 0, 0);
    assert rd_result = RES_OK
      report "FAIL: post-abort read-address result=" & hs("000" & unsigned(rd_result)) severity error;
    wait for 50 us;
    assert (cap_idx - base) = 6
      report "FAIL: post-abort read-address produced " & integer'image(cap_idx-base) & " bytes, expected 6" severity error;
    report "Recovery after change-abort: Read Address OK (6 bytes, result OK)";

    report "physical_1581_controller: ALL TESTS PASSED";
    finish;
  end process;

  guard : process
  begin
    wait for 8 sec;
    report "FAIL: global timeout" severity failure;
  end process;

end architecture sim;
