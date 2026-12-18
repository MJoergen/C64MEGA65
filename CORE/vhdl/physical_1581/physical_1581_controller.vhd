-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581: controller of the floppy mechanism, on the 50 MHz QNICE clock.
-- It drives all pins of the mechanism and delivers READY, track 0, write protect
-- and the disk change latch. fdc1772.v (WD1772 model, core clock) sends it four
-- kinds of request as toggles: step, read, write (one toggle for both), cancel.
-- Bytes cross in physical_1581_rdfifo (one sector of quarantine) and _wfifo.
-- Inside: physical_1581_inputs, _mfm_decoder, _rdahead, _mfm_encoder, _writer.
--
--   step_st  SI_IDLE -> SI_SETUP -> SI_LOW -> SI_REC -> acknowledge (3.03 ms)
--                       DIR 24 us   STEP 4 us  3 ms, 4 ms after a reversal
--            head_settled rises 18 ms after the STEP pulse, on its own timer
--
--   rd_st: every operation leaves RD_IDLE and comes back with a tagged done
--     Read Sector   RD_WAIT -> RD_SEARCH -> RD_DAM -> RD_STREAM
--     from buffer   RD_ADOPT -> RD_COPY         (or on to RD_WAIT)
--     Read Address  RD_WAIT -> RD_SEARCH -> RD_ADDR
--     Verify        RD_WAIT -> RD_SEARCH
--     Write Sector  WR_WAIT -> RD_SEARCH -> WR_GAP -> WR_STREAM -> WR_TAIL
--     Write Track   WR_WAIT -> WR_TRK_ARM -> WR_TRK_STREAM -> WR_TAIL
--     write abort   any write state after WR_WAIT -> WR_ABORT
--
-- Details: doc/developers/the-1581-book.md, sections "The interface between
-- the WD1772 model and the controller" and "Read operations of the controller"
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_controller is
  generic (
    G_CAPABLE         : boolean := true;    -- false: the controller is never enabled
    -- timing in 50 MHz cycles
    G_READY_WD_CYC    : natural := 55_000_000;  -- 1.10 s
    G_DIR_SETUP_CYC   : natural := 1_200;       -- 24 us
    G_STEP_LOW_CYC    : natural := 200;         -- 4 us
    G_STEP_REC_CYC    : natural := 150_000;     -- 3 ms recovery
    G_STEP_REV_CYC    : natural := 200_000;     -- 4 ms recovery after a change of direction
    G_SETTLE_CYC      : natural := 900_000;     -- 18 ms final head settle (at least 1, see the assertion)
    G_SIDE_SETTLE_CYC : natural := 5_000;       -- 100 us
    G_DAM_TIMEOUT_CYC : natural := 68_800;      -- 43 decoded byte-times
    G_SEARCH_WD_CYC   : natural := 65_000_000;  -- 1.3 s search watchdog
    G_SEARCH_EDGES    : natural := 5;           -- index-edge search budget
    G_PERIOD_MAX_CYC  : natural := 12_500_000;  -- 250 ms; 2 x this without index drops READY
    -- write engine
    G_WR_GAP_CYC      : natural := C_WR_GAP_BYTES * C_BYTE_CYC - C_WR_GAP_CAL_CYC;
    G_WR_TRK_START_WD_CYC : natural := C_WR_TRK_START_WD_CYC;  -- 300 ms
    G_WR_TRK_END_WD_CYC   : natural := C_WR_TRK_END_WD_CYC;    -- 260 ms
    G_WR_GUARD_CYC    : natural := C_WR_GUARD_CYC;             -- 700 us
    G_WPROT_QUAL_CYC  : natural := C_WR_WPROT_QUAL_CYC;        -- 10 ms tab qualifier
    G_SEL_SETTLE_CYC  : natural := C_WR_SEL_SETTLE_CYC         -- 50 us settle
  );
  port (
    clk_i            : in  std_logic;            -- 50 MHz (c64_clk_sd_i)
    rst_i            : in  std_logic;

    -- physical mechanism pins
    f_rdata_i        : in  std_logic;
    f_index_i        : in  std_logic;
    f_track0_i       : in  std_logic;
    f_writeprotect_i : in  std_logic;
    f_diskchanged_i  : in  std_logic;
    f_motora_o       : out std_logic := '1';
    f_selecta_o      : out std_logic := '1';
    f_side1_o        : out std_logic := '1';
    f_stepdir_o      : out std_logic := '1';
    f_step_o         : out std_logic := '1';
    f_density_o      : out std_logic := '1';
    f_wgate_o        : out std_logic := '1';     -- registered in the writer, active low
    f_wdata_o        : out std_logic := '1';     -- registered in the writer, active low

    -- levels from the drive domain, synchronized here
    phys_active_i    : in  std_logic;
    cia_motor_on_i   : in  std_logic;            -- '1' = motor on (PA2 of the 1581 is /MOTOR)
    cia_side_i       : in  std_logic;            -- not PA0 (floppy_side): '1' = side 0 (D81 first half)

    -- step request (toggle handshake), acknowledged at the end of the recovery
    step_req_tgl_i   : in  std_logic;
    step_outward_i   : in  std_logic;            -- '1' = toward track 0
    step_ack_tgl_o   : out std_logic := '0';

    -- operation request (toggle handshake), reads and writes. The parameters and the sequence tag
    -- rd_seq_i are stable from before the toggle until the next one. Each done toggle comes with the
    -- tag of its request on rd_done_seq_o; fdc1772.v ignores a done with an old tag.
    rd_req_tgl_i     : in  std_logic;
    rd_op_i          : in  std_logic_vector(2 downto 0);  -- RDOP_*, WROP_*
    rd_track_i       : in  unsigned(7 downto 0);
    rd_side_i        : in  std_logic;            -- not used: Read Sector compares C and R only
    rd_sector_i      : in  unsigned(7 downto 0);
    rd_seq_i         : in  std_logic_vector(1 downto 0) := "00";
    rd_cancel_tgl_i  : in  std_logic;
    rd_done_tgl_o    : out std_logic := '0';
    rd_done_seq_o    : out std_logic_vector(1 downto 0) := "00";
    rd_result_o      : out std_logic_vector(4 downto 0) := RES_OK;
    rd_crc_err_o     : out std_logic := '0';
    rd_rnf_o         : out std_logic := '0';
    rd_deleted_o     : out std_logic := '0';
    rd_c_o           : out unsigned(7 downto 0) := (others => '0');
    rd_h_o           : out unsigned(7 downto 0) := (others => '0');
    rd_r_o           : out unsigned(7 downto 0) := (others => '0');
    rd_n_o           : out unsigned(7 downto 0) := (others => '0');

    -- bytes into the read FIFO physical_1581_rdfifo (its 50 MHz write side)
    byte_data_o      : out unsigned(7 downto 0) := (others => '0');
    byte_wr_o        : out std_logic := '0';
    byte_ovf_i       : in  std_logic := '0';     -- FIFO full: a write in this clock is dropped

    -- write parameters (stable with the request, like rd_track_i) and the bytes from the write FIFO
    -- physical_1581_wfifo (first-word fall-through: wbyte_data_i shows the head, wbyte_rd_o pops it)
    wr_deleted_i     : in  std_logic := '0';     -- DAM F8 instead of FB
    wr_precomp_i     : in  std_logic := '0';     -- precomp requested (WD P bit = 0)
    wr_precomp_mode_i: in  std_logic_vector(1 downto 0) := "00";  -- 0/3 follow wr_precomp_i, 1 off, 2 on (diag WR_CTRL)
    dec_tol_off_i    : in  std_logic := '0';     -- '1': decoder without its tolerance for a weak sync byte (diag RD_CTRL)
    wbyte_data_i     : in  std_logic_vector(7 downto 0) := (others => '0');
    wbyte_empty_i    : in  std_logic := '1';
    wbyte_rd_o       : out std_logic := '0';
    wr_feed_o        : out std_logic := '0';     -- level: "ID found / index armed, feed me"
    wr_lost_o        : out std_logic := '0';     -- level, sticky per op: a slot was served from an empty FIFO
    wr_busy_o        : out std_logic;            -- writer not idle (gate open or tail draining)
    wr_ok_o          : out std_logic;            -- the tab is qualified as writable

    -- state to the drive domain (levels)
    st_media_ready_o : out std_logic := '0';
    st_index_o       : out std_logic := '0';
    st_track0_o      : out std_logic := '0';
    st_wprot_o       : out std_logic := '0';
    st_change_o      : out std_logic := '0';
    st_motor_on_o    : out std_logic := '0';
    st_head_settled_o: out std_logic := '0';
    st_head_cyl_o    : out unsigned(7 downto 0) := (others => '0');  -- diagnostic estimate
    st_locked_o      : out std_logic := '0';

    -------------------------------------------------------------------------
    -- Taps for the diagnostic device physical_1581_diag. Read only: nothing
    -- below feeds back into the controller. Same 50 MHz clock, no CDC.
    -------------------------------------------------------------------------
    -- index measurement (forwarded from physical_1581_inputs)
    diag_index_period_o : out unsigned(31 downto 0) := (others => '0');
    diag_index_width_o  : out unsigned(31 downto 0) := (others => '0');
    diag_index_edge_o   : out std_logic := '0';   -- 1-cycle pulse: every filtered index leading edge
    diag_index_qual_o   : out std_logic := '0';   -- 1-cycle pulse: index leading edge while motor on
    -- MFM decoder observation
    diag_last_gap_o     : out unsigned(15 downto 0) := (others => '0');
    diag_calc_crc_o     : out unsigned(15 downto 0) := (others => '0');  -- live CRC residue
    diag_stored_crc_o   : out unsigned(15 downto 0) := (others => '0');  -- last decoded ID stored CRC
    diag_id_valid_o     : out std_logic := '0';   -- 1-cycle pulse: an ID field was decoded
    diag_id_crc_ok_o    : out std_logic := '0';   -- valid at diag_id_valid_o
    diag_data_end_o     : out std_logic := '0';   -- 1-cycle pulse: a data field CRC was checked
    diag_data_crc_ok_o  : out std_logic := '0';   -- valid at diag_data_end_o
    diag_gap_error_o    : out std_logic := '0';   -- 1-cycle pulse: out-of-spec flux gap
    diag_runt_o         : out std_logic := '0';   -- 1-cycle pulse: merged RDATA runt gap
    diag_a1_candidate_o : out std_logic := '0';   -- 1-cycle pulse: coarse A1 candidate
    diag_a1_reject_o    : out std_logic := '0';   -- 1-cycle pulse: bad complete-word span
    diag_a1_train_o     : out std_logic := '0';   -- 1-cycle pulse: qualified 3xA1 train
    diag_mark_fe_o      : out std_logic := '0';   -- 1-cycle pulse: qualified FE mark
    diag_mark_dam_o     : out std_logic := '0';   -- 1-cycle pulse: qualified FB/F8 mark
    diag_dam_unarmed_o  : out std_logic := '0';   -- pulse: DAM ignored (no ID/data lock-up)
    diag_tol_hit_o      : out std_logic := '0';   -- pulse: the decoder used its tolerance for a weak sync byte
    diag_match_id_o     : out std_logic := '0';   -- 1-cycle pulse: requested sector ID matched
    diag_dam_miss_o     : out std_logic := '0';   -- 1-cycle pulse: matched ID had no DAM
    diag_rd_ahead_o     : out std_logic := '0';   -- 1-cycle pulse: a Read Sector was served from the read-ahead buffer
    diag_rd_ahead_drop_o: out std_logic := '0';   -- 1-cycle pulse: an adoption was given up, the live path took over
    -- half-cell estimate of the adaptive quantizer (Q8.4)
    diag_est_o          : out unsigned(11 downto 0) := to_unsigned(C_QUANT_EST_NOM_Q, 12);
    -- FSM phases + head estimate
    diag_rd_phase_o     : out std_logic_vector(3 downto 0) := (others => '0');  -- operation engine state
    diag_step_phase_o   : out std_logic_vector(1 downto 0) := (others => '0');  -- step engine state
    diag_head_valid_o   : out std_logic := '0';   -- head cylinder estimate anchored (saw track0)
    diag_head_dir_out_o : out std_logic := '1';   -- last step direction (1 = outward / toward track0)
    -- a strobe when a request is accepted, with its parameters: the trace ring of the diagnostic
    -- device records the commands of the DOS from it
    diag_rd_req_o        : out std_logic := '0';
    diag_rd_req_op_o     : out std_logic_vector(2 downto 0) := (others => '0');
    diag_rd_req_track_o  : out unsigned(7 downto 0) := (others => '0');
    diag_rd_req_sector_o : out unsigned(7 downto 0) := (others => '0');
    diag_rd_req_side_o   : out std_logic := '0';
    -- packed live pin levels: raw async inputs + conditioned inputs (layout in physical_1581_diag.vhd)
    diag_in_bits_o      : out std_logic_vector(15 downto 0) := (others => '0');
    -- packed driven mechanism outputs + enable (layout in physical_1581_diag.vhd)
    diag_out_bits_o     : out std_logic_vector(15 downto 0) := (others => '0');
    -------------------------------------------------------------------------
    -- write path (GitHub issue #244)
    -------------------------------------------------------------------------
    -- write engine
    diag_wr_phase_o     : out std_logic_vector(3 downto 0) := (others => '0');  -- see C_WRPH_* below
    diag_wr_session_o   : out std_logic := '0';   -- writer session level
    diag_wr_feed_o      : out std_logic := '0';   -- = wr_feed_o
    diag_wr_abort_o     : out std_logic := '0';   -- writer abort_i level
    diag_wr_prec_o      : out std_logic := '0';   -- effective precomp of the current/last op
    diag_wr_done_o      : out std_logic := '0';   -- 1-cycle strobe: a write op completed (done toggled)
    diag_wr_last_o      : out std_logic_vector(7 downto 0) := (others => '0');  -- last write op flags:
                                                  -- 0 completed 1 lost 2 aborted 3 wp-refused
                                                  -- 4 first-byte-abort 5 track-op 6 deleted 7 precomp
    diag_wr_bytes_o     : out unsigned(15 downto 0) := (others => '0');  -- FIFO bytes/tokens consumed, last op
    diag_wr_first_margin_o : out unsigned(7 downto 0) := (others => '1'); -- byte-times left of the gap when
                                                  -- the first byte arrived, last sector op (FF = none)
    diag_wr_trk_cyc_o   : out unsigned(31 downto 0) := (others => '0');  -- index-to-index cycles, last track op
    -- writer (physical_1581_writer d_* taps, forwarded)
    diag_wr_gate_o      : out std_logic := '0';   -- WGATE level, active high
    diag_wr_gate_cyc_o  : out unsigned(31 downto 0) := (others => '0');
    diag_wr_words_last_o: out unsigned(15 downto 0) := (others => '0');
    diag_wr_underrun_o  : out unsigned(15 downto 0) := (others => '0');
    diag_wr_discard_o   : out unsigned(15 downto 0) := (others => '0');
    diag_wr_gateopen_o  : out unsigned(15 downto 0) := (others => '0');
    diag_wr_wabort_o    : out unsigned(15 downto 0) := (others => '0');
    diag_wr_precnt_o    : out unsigned(15 downto 0) := (others => '0');
    diag_wr_pushfull_o  : out unsigned(15 downto 0) := (others => '0');
    diag_wr_reason_o    : out std_logic_vector(7 downto 0) := (others => '0');
    diag_wr_reason_acc_o: out std_logic_vector(7 downto 0) := (others => '0');
    diag_wr_wflags_o    : out std_logic_vector(4 downto 0) := (others => '0')
  );
end entity physical_1581_controller;

architecture rtl of physical_1581_controller is

  -- conditioned inputs
  signal rdata_sync   : std_logic;
  signal index_edge   : std_logic;
  signal index_active : std_logic;
  signal index_period : unsigned(31 downto 0);
  signal index_width  : unsigned(31 downto 0);
  signal track0_c     : std_logic;
  signal wprot_c      : std_logic;
  signal change_c     : std_logic;

  -- decoder record stream
  signal dec_rst        : std_logic := '0';
  signal id_valid       : std_logic;
  signal id_c, id_h, id_r, id_n : unsigned(7 downto 0);
  signal id_crc_ok      : std_logic;
  signal id_crc_stored  : unsigned(15 downto 0);
  signal data_start     : std_logic;
  signal data_deleted   : std_logic;
  signal data_byte      : unsigned(7 downto 0);
  signal data_byte_v    : std_logic;
  signal data_end       : std_logic;
  signal data_crc_ok    : std_logic;
  signal dec_locked     : std_logic;
  signal dec_gap_err    : std_logic;
  signal dec_runt       : std_logic;
  signal dec_last_gap   : unsigned(15 downto 0);
  signal dec_crc_value  : unsigned(15 downto 0);   -- diag tap: live CRC residue
  signal dec_est        : unsigned(11 downto 0);   -- diag tap: half-cell estimate of the quantizer (Q8.4)

  -- 2FF synchronizers for level inputs
  signal active_m, active_s : std_logic := '0';
  signal motor_m,  motor_s  : std_logic := '0';
  signal side_m,   side_s   : std_logic := '0';
  attribute async_reg : string;
  attribute async_reg of active_m : signal is "true";
  attribute async_reg of motor_m  : signal is "true";
  attribute async_reg of side_m   : signal is "true";

  -- 2FF + edge for toggle requests
  signal stq_m, stq_s, stq_d : std_logic := '0';
  signal rdq_m, rdq_s, rdq_d : std_logic := '0';
  signal cnq_m, cnq_s, cnq_d : std_logic := '0';
  attribute async_reg of stq_m : signal is "true";
  attribute async_reg of rdq_m : signal is "true";
  attribute async_reg of cnq_m : signal is "true";

  -- gating
  signal en : std_logic;   -- capable AND active

  -- maintained state
  signal side_prev     : std_logic := '0';
  signal side_settle   : unsigned(31 downto 0) := (others => '0');
  signal idx_seen      : std_logic := '0';   -- index edge seen since motor on (cleared by the 500 ms rule)
  signal idx_gap_cnt   : unsigned(31 downto 0) := (others => '0');  -- cycles since the last index edge (motor on)
  signal media_ready   : std_logic := '0';
  signal change_latched: std_logic := '0';
  signal motor_on_act  : std_logic := '0';

  -- head position estimate (for the diagnostic device only)
  signal head_cyl      : integer range 0 to 255 := 0;
  signal head_valid    : std_logic := '0';
  signal last_dir_out  : std_logic := '1';   -- 1 = outward
  signal last_dir_vld  : std_logic := '0';

  -- step engine
  type step_st_t is (SI_IDLE, SI_SETUP, SI_LOW, SI_REC);
  signal step_st    : step_st_t := SI_IDLE;
  signal step_cnt   : unsigned(31 downto 0) := (others => '0');
  signal step_dir_o     : std_logic := '1';   -- latched outward direction for the pulse
  signal step_dir_pulse : std_logic := '1';   -- STEP output level (active-low pulse)
  signal step_rev   : std_logic := '0';
  signal settle_cnt : unsigned(31 downto 0) := (others => '0');
  signal head_settled : std_logic := '1';   -- at rest = settled; cleared on step acceptance

  -- operation engine. RD_ADOPT and RD_COPY serve a Read Sector from the read-ahead buffer, WR_* is
  -- the write engine. Write Sector searches its ID in RD_SEARCH (op_r tells them apart).
  type rd_st_t is (RD_IDLE, RD_WAIT, RD_SEARCH, RD_DAM, RD_STREAM, RD_ADDR,
                   RD_ADOPT, RD_COPY,
                   WR_WAIT, WR_GAP, WR_STREAM, WR_TAIL, WR_ABORT,
                   WR_TRK_ARM, WR_TRK_STREAM);
  signal rd_st      : rd_st_t := RD_IDLE;
  signal op_r       : std_logic_vector(2 downto 0) := (others => '0');
  signal trk_r      : unsigned(7 downto 0) := (others => '0');
  signal sec_r      : unsigned(7 downto 0) := (others => '0');
  signal seq_r      : std_logic_vector(1 downto 0) := "00";  -- accepted request sequence tag

  -- rd_done_seq_o is written only together with rd_done_tgl_o, like the result outputs, so it keeps
  -- the tag of the last done until the next done, also when a pending request is served right after.

  -- Two done toggles are at least C_DONE_GAP clocks apart. Two toggles that come closer could
  -- reach fdc1772.v as no edge at all, for example an abort and then a pending request that
  -- aborts at once (disk change). The counter starts at every done; while it runs, RD_IDLE takes
  -- no request (a live edge is latched as pending instead, so it is not lost). Do not make it
  -- smaller: fdc1772.v uses a done two of its clocks after the synchronizer, but takes the tag
  -- without that delay, so the tag of a done that follows too soon would be taken for the first.
  constant C_DONE_GAP   : natural := 8;
  signal   done_gap_cnt : natural range 0 to C_DONE_GAP := 0;

  -- Pending request: a request toggle that comes while the engine is busy is latched with its
  -- parameters (they are stable until the next toggle). The latest wins, a cancel clears it, and
  -- RD_IDLE serves it. Without the latch the request would be lost, and the done and the bytes of
  -- the old operation would end the new command of the WD1772 model with stale data.
  signal pend_v     : std_logic := '0';
  signal pend_op    : std_logic_vector(2 downto 0) := (others => '0');
  signal pend_trk   : unsigned(7 downto 0) := (others => '0');
  signal pend_sec   : unsigned(7 downto 0) := (others => '0');
  signal pend_seq   : std_logic_vector(1 downto 0) := "00";
  signal wd_cnt     : unsigned(31 downto 0) := (others => '0');  -- absolute search watchdog
  signal rdy_wd_cnt : unsigned(31 downto 0) := (others => '0');  -- readiness watchdog
  signal dam_cnt    : unsigned(31 downto 0) := (others => '0');
  signal edge_cnt   : integer range 0 to 15 := 0;
  signal saw_bad_crc: std_logic := '0';
  signal m_c, m_h, m_r, m_n : unsigned(7 downto 0) := (others => '0');
  signal addr_idx   : integer range 0 to 5 := 0;
  signal deleted_l  : std_logic := '0';   -- deleted flag of the sector RD_COPY serves (from the read-ahead engine)
  signal ovf_l      : std_logic := '0';   -- a FIFO write was dropped during this op
  signal rd_req_evt : std_logic := '0';   -- 1-cycle diag strobe: a request was accepted
  signal dec_a1_candidate, dec_a1_reject, dec_a1_train : std_logic;
  signal dec_mark_fe, dec_mark_dam, dec_dam_unarmed : std_logic;

  ---------------------------------------------------------------------------
  -- read-ahead (GitHub issue #257): the engine physical_1581_rdahead and the two
  -- states that serve a request from its buffer
  ---------------------------------------------------------------------------
  -- RD_ADOPT gives up after this many clocks (40 ms) whatever the engine
  -- shows; the engine's own watchdogs end a capture within 24 ms
  constant C_RA_ADOPT_WD_CYC : natural := 2_000_000;
  -- RD_COPY pushes one byte per C_RA_COPY_DIV clocks (320 ns, 164 us for the sector). The Gray
  -- coded write pointer of the read FIFO crosses into the core clock over a false path: with this
  -- spacing the other side never samples it while two bits change, whatever the routing. It also
  -- gives the registered read port of the buffer its time (two clocks at least).
  -- Details: doc/developers/the-1581-book.md, section "The read-ahead buffer"
  constant C_RA_COPY_DIV     : natural := 16;
  -- clocks between the last push and the done: fdc1772.v ends a read on "done and FIFO empty", so
  -- the done must not overtake the last bytes in the pointer synchronizer (margin, the 512 pushes
  -- before it see to that already)
  constant C_RA_DONE_GAP     : natural := 64;

  -- (v, c, r) of the engine's held sector or of its capture in flight
  -- against a requested track and sector
  function ra_hit(v : std_logic; c, r, trk, sec : unsigned(7 downto 0)) return boolean is
  begin
    return v = '1' and c = trk and r = sec;
  end function;

  signal ra_kill     : std_logic;          -- engine off, buffer invalid (level)
  signal ra_arm      : std_logic := '0';   -- 1-cycle: a Read Sector completed with RES_OK
  signal ra_busy     : std_logic;          -- the buffer is committed to a copy
  signal ra_consume  : std_logic := '0';   -- 1-cycle: the held sector was delivered
  signal ra_hold_v   : std_logic;
  signal ra_hold_c, ra_hold_h, ra_hold_r, ra_hold_n : unsigned(7 downto 0);
  signal ra_hold_del : std_logic;
  signal ra_cap_v    : std_logic;
  signal ra_cap_c, ra_cap_r : unsigned(7 downto 0);
  signal ra_hold_hit : std_logic;          -- the held sector is the accepted request (trk_r, sec_r)
  signal ra_cap_hit  : std_logic;          -- the capture in flight is the accepted request
  signal ra_rd_addr  : unsigned(8 downto 0);
  signal ra_rd_data  : unsigned(7 downto 0);
  signal ra_wd_cnt   : natural range 0 to C_RA_ADOPT_WD_CYC := 0;
  signal ra_idx      : natural range 0 to 512 := 0;                 -- bytes pushed by RD_COPY
  signal ra_div      : natural range 0 to C_RA_COPY_DIV - 1 := 0;
  signal ra_gap_cnt  : natural range 0 to C_RA_DONE_GAP := 0;

  ---------------------------------------------------------------------------
  -- write engine (GitHub issue #244)
  ---------------------------------------------------------------------------
  function is_wr(op : std_logic_vector(2 downto 0)) return boolean is
  begin
    return op = WROP_WRITE_SECTOR or op = WROP_WRITE_TRACK;
  end function;

  -- write-phase codes on diag_wr_phase_o
  constant C_WRPH_IDLE   : std_logic_vector(3 downto 0) := "0000";  -- no write op
  constant C_WRPH_WAIT   : std_logic_vector(3 downto 0) := "0001";
  constant C_WRPH_SEARCH : std_logic_vector(3 downto 0) := "0010";
  constant C_WRPH_GAP    : std_logic_vector(3 downto 0) := "0011";
  constant C_WRPH_STREAM : std_logic_vector(3 downto 0) := "0100";
  constant C_WRPH_TAIL   : std_logic_vector(3 downto 0) := "0101";
  constant C_WRPH_ABORT  : std_logic_vector(3 downto 0) := "0110";
  constant C_WRPH_TARM   : std_logic_vector(3 downto 0) := "0111";
  constant C_WRPH_TSTRM  : std_logic_vector(3 downto 0) := "1000";

  -- Write Sector: positions in its 531 bytes (12 x 00, 3 x A1, mark, 512 bytes, CRC, FF)
  constant C_WS_SYNC0 : natural := 12;    -- first A1 (CRC preset)
  constant C_WS_DAM   : natural := 15;
  constant C_WS_DATA0 : natural := 16;
  constant C_WS_CRCHI : natural := 528;
  constant C_WS_CRCLO : natural := 529;
  constant C_WS_LAST  : natural := 530;   -- trailing FF

  -- strobe -> encoder (1) -> writer push (2) -> word_level_o (3): no new
  -- admission decision until the previous push is visible in the level
  constant C_PUSH_COOL : natural := 3;

  -- WR_TAIL and WR_ABORT report done only when the feed has been low for this many clocks: a last
  -- push of the drive may still be on its way (feed synchronizer, pointer sync of the wfifo), and
  -- the drain has to see it before the FIFO counts as empty
  constant C_FEED_LOW_CYC : natural := 16;

  signal wr_del_l    : std_logic := '0';   -- accepted wr_deleted_i
  signal wr_prec_l   : std_logic := '0';   -- accepted wr_precomp_i
  signal pend_del    : std_logic := '0';
  signal pend_prec   : std_logic := '0';
  signal prec_eff    : std_logic;          -- precomp presented to the writer
  signal session     : std_logic := '0';
  signal wr_abort_r    : std_logic := '0';   -- writer abort_i
  signal wr_cut      : std_logic := '0';   -- writer cut_i (1-cycle)
  signal wr_feed     : std_logic := '0';
  signal feed_low    : natural range 0 to C_FEED_LOW_CYC := C_FEED_LOW_CYC;  -- clocks since wr_feed fell
  signal wr_lost     : std_logic := '0';
  signal wr_bound    : std_logic := '0';   -- the writer has bound THIS op's session
  signal wr_gap_cnt  : natural range 0 to G_WR_GAP_CYC := 0;
  signal wr_gap_pre  : natural range 0 to C_BYTE_CYC - 1 := 0;
  signal wr_gap_bt   : natural range 0 to 255 := 0;
  signal wr_first_seen : std_logic := '0';
  signal wr_idx      : natural range 0 to C_WS_LAST + 1 := 0;
  signal push_cool   : natural range 0 to C_PUSH_COOL := 0;
  signal wr_res_l    : std_logic_vector(4 downto 0) := RES_OK;  -- latched abort result
  signal wr_rnf_l    : std_logic := '0';
  signal wr_last_l   : std_logic_vector(7 downto 0) := (others => '0');
  signal wr_bytes    : natural range 0 to 65535 := 0;
  signal wr_trk_wd   : natural range 0 to G_WR_TRK_START_WD_CYC + G_WR_TRK_END_WD_CYC := 0;
  signal wr_trk_cyc  : natural range 0 to 2**30 := 0;
  signal trk_crc_lo  : std_logic := '0';   -- the low CRC byte of an F7 is due
  signal trk_prev_f5 : std_logic := '0';   -- the previous token was F5
  signal trk_end_pend: std_logic := '0';   -- the ending index was seen, cut pending
  signal wr_guard    : natural range 0 to G_WR_GUARD_CYC := 0;
  signal step_pend   : std_logic := '0';   -- a step edge deferred by the guard
  signal wr_done_prev: std_logic := '0';   -- rd_done_tgl_o, one clock late
  signal wr_aborted_l: std_logic := '0';   -- the current/last write op went through WR_ABORT
  -- 4-sample filters of the write abort terms (the writer filters the same
  -- inputs the same way; these cover the phases before the session)
  signal wp_run      : natural range 0 to C_WR_FILT := 0;
  signal chg_run     : natural range 0 to C_WR_FILT := 0;
  signal chg_armed   : std_logic := '1';

  -- encoder
  signal enc_start   : std_logic := '0';
  signal enc_valid   : std_logic := '0';
  signal enc_byte    : std_logic_vector(7 downto 0) := (others => '0');
  signal enc_mark    : enc_mark_t := ENC_MARK_NONE;
  signal enc_feed    : std_logic := '0';
  signal enc_creset  : std_logic := '0';
  signal enc_ready   : std_logic;
  signal enc_word    : std_logic_vector(15 downto 0);
  signal enc_wvalid  : std_logic;
  signal enc_crc     : std_logic_vector(15 downto 0);

  -- writer
  signal w_level     : unsigned(2 downto 0);
  signal w_full      : std_logic;
  signal w_busy      : std_logic;
  signal w_ok        : std_logic;
  signal w_gate      : std_logic;
  signal w_reason    : std_logic_vector(7 downto 0);
  signal w_flags     : std_logic_vector(4 downto 0);

begin

  -- settle_cnt sets head_settled when it counts down to 1. With G_SETTLE_CYC = 0, head_settled
  -- would stay low after the first step: reads would wait for ever, and the 500 ms of READY would
  -- never run.
  assert G_SETTLE_CYC >= 1
    report "physical_1581_controller: G_SETTLE_CYC must be at least 1"
    severity failure;

  en <= '1' when (G_CAPABLE and active_s = '1') else '0';

  ---------------------------------------------------------------------------
  -- input conditioner + decoder
  ---------------------------------------------------------------------------
  i_inputs : entity work.physical_1581_inputs
    port map (
      clk_i => clk_i, rst_i => rst_i,
      f_index_i => f_index_i, f_track0_i => f_track0_i,
      f_writeprotect_i => f_writeprotect_i, f_diskchanged_i => f_diskchanged_i,
      f_rdata_i => f_rdata_i,
      rdata_sync_o => rdata_sync, index_active_o => index_active,
      index_edge_o => index_edge, index_period_o => index_period,
      index_width_o => index_width, track0_o => track0_c,
      wprot_o => wprot_c, change_o => change_c
    );

  i_dec : entity work.physical_1581_mfm_decoder
    port map (
      clk_i => clk_i, rst_i => dec_rst, f_rdata_i => rdata_sync,
      tol_off_i => dec_tol_off_i, tol_hit_o => diag_tol_hit_o,
      id_valid_o => id_valid, id_c_o => id_c, id_h_o => id_h, id_r_o => id_r,
      id_n_o => id_n, id_crc_ok_o => id_crc_ok, id_crc_stored_o => id_crc_stored,
      data_start_o => data_start, data_deleted_o => data_deleted,
      data_byte_o => data_byte, data_byte_valid_o => data_byte_v,
      data_end_o => data_end, data_crc_ok_o => data_crc_ok,
      locked_o => dec_locked, gap_error_o => dec_gap_err, runt_o => dec_runt,
      a1_candidate_o => dec_a1_candidate,
      a1_span_reject_o => dec_a1_reject,
      a1_train_o => dec_a1_train,
      mark_fe_o => dec_mark_fe,
      mark_dam_o => dec_mark_dam,
      dam_unarmed_o => dec_dam_unarmed,
      last_gap_o => dec_last_gap,
      crc_value_o => dec_crc_value,
      est_o => dec_est
    );

  ---------------------------------------------------------------------------
  -- read-ahead engine (GitHub issue #257), on the decoder's record stream
  ---------------------------------------------------------------------------
  -- The engine is off and its buffer invalid in every clock in which one of these terms is true:
  -- everything after which the flux under the head may differ from the flux in the buffer, and
  -- every operation other than a Read Sector from the buffer (they all leave the three states of
  -- the last line). A cancel counts while idle as well.
  ra_kill <= '1' when rst_i = '1' or en = '0'
                   or motor_s = '0' or media_ready = '0'
                   or change_c = '1'
                   or head_settled = '0'
                   or side_s /= side_prev or side_settle /= 0
                   or dec_rst = '1'
                   or cnq_s /= cnq_d
                   or not (rd_st = RD_IDLE or rd_st = RD_ADOPT or rd_st = RD_COPY)
             else '0';

  ra_hold_hit <= '1' when ra_hit(ra_hold_v, ra_hold_c, ra_hold_r, trk_r, sec_r) else '0';
  ra_cap_hit  <= '1' when ra_hit(ra_cap_v,  ra_cap_c,  ra_cap_r,  trk_r, sec_r) else '0';

  -- The buffer belongs to the copy from the clock in which RD_ADOPT commits (same condition as in
  -- the FSM) to the end of RD_COPY: a data mark in the commit clock must not start a capture.
  ra_busy <= '1' when rd_st = RD_COPY or
                      (rd_st = RD_ADOPT and ra_kill = '0' and ra_hold_hit = '1')
             else '0';

  ra_rd_addr <= to_unsigned(ra_idx mod 512, 9);

  i_rdahead : entity work.physical_1581_rdahead
    generic map (
      G_DAM_TIMEOUT_CYC => G_DAM_TIMEOUT_CYC
    )
    port map (
      clk_i => clk_i, rst_i => rst_i,
      arm_i => ra_arm, kill_i => ra_kill, busy_i => ra_busy, consume_i => ra_consume,
      id_valid_i => id_valid, id_crc_ok_i => id_crc_ok,
      id_c_i => id_c, id_h_i => id_h, id_r_i => id_r, id_n_i => id_n,
      data_start_i => data_start, data_byte_i => data_byte,
      data_byte_valid_i => data_byte_v, data_end_i => data_end,
      data_crc_ok_i => data_crc_ok, data_deleted_i => data_deleted,
      hold_v_o => ra_hold_v, hold_c_o => ra_hold_c, hold_h_o => ra_hold_h,
      hold_r_o => ra_hold_r, hold_n_o => ra_hold_n, hold_deleted_o => ra_hold_del,
      cap_v_o => ra_cap_v, cap_c_o => ra_cap_c, cap_r_o => ra_cap_r,
      rd_addr_i => ra_rd_addr, rd_data_o => ra_rd_data,
      active_o => open
    );

  ---------------------------------------------------------------------------
  -- write path: MFM encoder and writer (GitHub issue #244). The writer owns f_wgate_o and
  -- f_wdata_o (registered, one driver, reset '1'). Its gate follows our enable, the motor
  -- request, READY, the tab, the disk change line and the side as well.
  ---------------------------------------------------------------------------
  prec_eff <= '0' when wr_precomp_mode_i = "01" else
              '1' when wr_precomp_mode_i = "10" else
              wr_prec_l;

  i_enc : entity work.physical_1581_mfm_encoder
    port map (
      clk_i => clk_i, rst_i => rst_i, start_i => enc_start,
      byte_i => enc_byte, mark_i => enc_mark, crc_feed_i => enc_feed,
      crc_reset_i => enc_creset, valid_i => enc_valid, ready_o => enc_ready,
      word_o => enc_word, word_valid_o => enc_wvalid, crc_o => enc_crc
    );

  i_wr : entity work.physical_1581_writer
    generic map (
      G_WPROT_QUAL_CYC => G_WPROT_QUAL_CYC,
      G_SEL_SETTLE_CYC => G_SEL_SETTLE_CYC
    )
    port map (
      clk_i => clk_i, rst_i => rst_i,
      en_i => en, mot_i => motor_s, media_ready_i => media_ready,
      side_i => side_s, wprot_i => wprot_c, change_i => change_c,
      session_i => session, abort_i => wr_abort_r, precomp_i => prec_eff, cut_i => wr_cut,
      word_i => enc_word, word_push_i => enc_wvalid,
      word_full_o => w_full, word_level_o => w_level,
      f_wdata_o => f_wdata_o, f_wgate_o => f_wgate_o,
      busy_o => w_busy, wr_ok_o => w_ok, gate_o => w_gate,
      d_gate_cyc_o => diag_wr_gate_cyc_o, d_words_last_o => diag_wr_words_last_o,
      d_underrun_o => diag_wr_underrun_o, d_discard_o => diag_wr_discard_o,
      d_gateopen_o => diag_wr_gateopen_o, d_abort_o => diag_wr_wabort_o,
      d_precnt_o => diag_wr_precnt_o, d_pushfull_o => diag_wr_pushfull_o,
      d_reason_o => w_reason, d_reason_acc_o => diag_wr_reason_acc_o,
      d_flags_o => w_flags
    );

  wr_feed_o <= wr_feed;
  wr_lost_o <= wr_lost;
  wr_busy_o <= w_busy;
  wr_ok_o   <= w_ok;

  diag_wr_session_o <= session;
  diag_wr_feed_o    <= wr_feed;
  diag_wr_abort_o   <= wr_abort_r;
  diag_wr_prec_o    <= prec_eff;
  diag_wr_last_o    <= wr_last_l;
  diag_wr_bytes_o   <= to_unsigned(wr_bytes, 16);
  diag_wr_trk_cyc_o <= to_unsigned(wr_trk_cyc, 32);
  diag_wr_gate_o    <= w_gate;
  diag_wr_reason_o  <= w_reason;
  diag_wr_wflags_o  <= w_flags;

  diag_wr_phase_o <= C_WRPH_IDLE   when not is_wr(op_r) or rd_st = RD_IDLE else
                     C_WRPH_WAIT   when rd_st = WR_WAIT else
                     C_WRPH_SEARCH when rd_st = RD_SEARCH else
                     C_WRPH_GAP    when rd_st = WR_GAP else
                     C_WRPH_STREAM when rd_st = WR_STREAM else
                     C_WRPH_TAIL   when rd_st = WR_TAIL else
                     C_WRPH_ABORT  when rd_st = WR_ABORT else
                     C_WRPH_TARM   when rd_st = WR_TRK_ARM else
                     C_WRPH_TSTRM  when rd_st = WR_TRK_STREAM else
                     C_WRPH_IDLE;

  ---------------------------------------------------------------------------
  -- mechanism outputs (combinational, all of them high while disabled)
  ---------------------------------------------------------------------------
  f_selecta_o <= '0' when en = '1' else '1';
  f_motora_o  <= '0' when (en = '1' and motor_s = '1') else '1';
  -- Side: f_side1_o = not side_s = PA0, as on the original 1581, where PA0 drives the side line of
  -- the mechanism. Pin low reads the surface whose IDs carry H = 0: side 0 of the DOS, the first
  -- half of a D81. We found that by reading the IDs of both surfaces of the same disk.
  -- CAUTION: Do not derive it again from the F011 register model of mega65-core. The C65 DOS sets
  -- the side register and the side pin independently while it formats, which leads to the wrong
  -- answer.
  f_side1_o   <= (not side_s) when en = '1' else '1';
  f_density_o <= '1';                                    -- DD-safe level
  f_step_o    <= step_dir_pulse when en = '1' else '1';  -- driven by step FSM (see process)
  f_stepdir_o <= step_dir_o when en = '1' else '1';

  -- live state
  st_media_ready_o <= media_ready;
  st_index_o       <= index_active;
  st_track0_o      <= track0_c;
  st_wprot_o       <= wprot_c;
  st_change_o      <= change_latched;
  st_motor_on_o    <= motor_on_act;
  st_head_settled_o<= head_settled;
  st_head_cyl_o    <= to_unsigned(head_cyl, 8);
  st_locked_o      <= dec_locked;

  ---------------------------------------------------------------------------
  -- diagnostic taps (read only)
  ---------------------------------------------------------------------------
  diag_index_period_o <= index_period;
  diag_index_width_o  <= index_width;
  diag_index_edge_o   <= index_edge;
  diag_index_qual_o   <= index_edge and motor_on_act;   -- index edges while the motor is on
  diag_last_gap_o     <= dec_last_gap;
  diag_calc_crc_o     <= dec_crc_value;
  diag_stored_crc_o   <= id_crc_stored;
  diag_id_valid_o     <= id_valid;
  diag_id_crc_ok_o    <= id_crc_ok;
  diag_data_end_o     <= data_end;
  diag_data_crc_ok_o  <= data_crc_ok;
  diag_gap_error_o    <= dec_gap_err;
  diag_runt_o         <= dec_runt;
  diag_a1_candidate_o <= dec_a1_candidate;
  diag_a1_reject_o    <= dec_a1_reject;
  diag_a1_train_o     <= dec_a1_train;
  diag_mark_fe_o      <= dec_mark_fe;
  diag_mark_dam_o     <= dec_mark_dam;
  diag_dam_unarmed_o  <= dec_dam_unarmed;
  diag_est_o          <= dec_est;
  diag_head_valid_o   <= head_valid;
  diag_head_dir_out_o <= last_dir_out;

  -- trace of the requests: op_r, trk_r and sec_r are loaded in the clock that sets rd_req_evt, so
  -- they are stable when the diagnostic device sees the strobe
  diag_rd_req_o        <= rd_req_evt;
  diag_rd_req_op_o     <= op_r;
  diag_rd_req_track_o  <= trk_r;
  diag_rd_req_sector_o <= sec_r;
  diag_rd_req_side_o   <= side_s;

  -- operation engine state -> 4-bit phase code
  with rd_st select diag_rd_phase_o <=
    "0000" when RD_IDLE,
    "0001" when RD_WAIT,
    "0010" when RD_SEARCH,
    "0011" when RD_DAM,
    "0100" when RD_STREAM,
    "0101" when RD_ADDR,
    "0110" when RD_ADOPT,
    "0111" when RD_COPY,
    "1000" when WR_WAIT,
    "1001" when WR_GAP,
    "1010" when WR_STREAM,
    "1011" when WR_TAIL,
    "1100" when WR_ABORT,
    "1101" when WR_TRK_ARM,
    "1110" when WR_TRK_STREAM;

  -- step engine state -> 2-bit phase code
  with step_st select diag_step_phase_o <=
    "00" when SI_IDLE,
    "01" when SI_SETUP,
    "10" when SI_LOW,
    "11" when SI_REC;

  -- packed raw async connector inputs (bits 4:0) + conditioned levels (bits 9:5)
  diag_in_bits_o <= ( 0 => f_rdata_i,        1 => f_index_i,     2 => f_track0_i,
                      3 => f_writeprotect_i, 4 => f_diskchanged_i,
                      5 => rdata_sync,       6 => index_active,  7 => track0_c,
                      8 => wprot_c,          9 => change_c,
                      others => '0' );

  -- packed driven mechanism output levels (bits 5:0, active-low at the pin) + enable (bit 6)
  diag_out_bits_o <= ( 0 => f_motora_o, 1 => f_selecta_o, 2 => f_side1_o,
                       3 => f_stepdir_o, 4 => f_step_o,   5 => f_density_o,
                       6 => en,
                       others => '0' );

  ---------------------------------------------------------------------------
  -- synchronizers
  ---------------------------------------------------------------------------
  sync_p : process (clk_i)
  begin
    if rising_edge(clk_i) then
      active_m <= phys_active_i;  active_s <= active_m;
      motor_m  <= cia_motor_on_i; motor_s  <= motor_m;
      side_m   <= cia_side_i;     side_s   <= side_m;
      stq_m <= step_req_tgl_i;  stq_s <= stq_m;  stq_d <= stq_s;
      rdq_m <= rd_req_tgl_i;    rdq_s <= rdq_m;  rdq_d <= rdq_s;
      cnq_m <= rd_cancel_tgl_i; cnq_s <= cnq_m;  cnq_d <= cnq_s;
    end if;
  end process;

  ---------------------------------------------------------------------------
  -- main FSM
  ---------------------------------------------------------------------------
  main_p : process (clk_i)
    variable step_req_edge   : boolean;
    variable rd_req_edge     : boolean;
    variable cancel_edge     : boolean;
    variable side_changed    : boolean;
    variable v_chg_edge      : boolean;
    variable v_wr_term       : boolean;
    variable v_wr_res        : std_logic_vector(4 downto 0);
    variable v_wr_rnf        : std_logic;
    variable v_take_live     : boolean;   -- the request at the live edge can be served from the read-ahead buffer
    variable v_take_pend     : boolean;   -- the same for the latched pending request

    -- completion of a write op: result + done toggle with the usual tag and
    -- spacing (the same handshake as every read completion)
    procedure wr_done(res : std_logic_vector(4 downto 0); rnf : std_logic) is
    begin
      rd_result_o   <= res;
      rd_rnf_o      <= rnf;
      rd_crc_err_o  <= '0';
      rd_done_tgl_o <= not rd_done_tgl_o;
      rd_done_seq_o <= seq_r;
      done_gap_cnt  <= C_DONE_GAP;
      wr_feed       <= '0';
      wr_abort_r      <= '0';
      wr_bound      <= '0';
      rd_st         <= RD_IDLE;
    end procedure;
  begin
    if rising_edge(clk_i) then
      -- default strobes
      dec_rst  <= '0';
      byte_wr_o <= '0';
      rd_req_evt <= '0';
      diag_match_id_o <= '0';
      diag_dam_miss_o <= '0';
      diag_rd_ahead_o <= '0';
      diag_rd_ahead_drop_o <= '0';
      ra_arm      <= '0';
      ra_consume  <= '0';
      enc_valid   <= '0';
      enc_start   <= '0';
      enc_feed    <= '0';
      enc_creset  <= '0';
      wr_cut      <= '0';
      wbyte_rd_o  <= '0';
      diag_wr_done_o <= '0';
      if push_cool /= 0 then
        push_cool <= push_cool - 1;
      end if;

      -- clocks since the feed fell (saturating), the WR_TAIL / WR_ABORT guard
      if wr_feed = '1' then
        feed_low <= 0;
      elsif feed_low /= C_FEED_LOW_CYC then
        feed_low <= feed_low + 1;
      end if;

      -- step guard after a write: reloaded while WGATE is open, so it runs out G_WR_GUARD_CYC
      -- (700 us) after the gate closed, however the write ended
      if w_gate = '1' then
        wr_guard <= G_WR_GUARD_CYC;
      elsif wr_guard /= 0 then
        wr_guard <= wr_guard - 1;
      end if;

      -- write abort-term filters: a protected level and a disk-change assert
      -- edge count only after C_WR_FILT consecutive samples, like the writer's
      -- own filters on the same two inputs
      if wprot_c = '1' then
        if wp_run /= C_WR_FILT then wp_run <= wp_run + 1; end if;
      else
        wp_run <= 0;
      end if;
      v_chg_edge := chg_run = C_WR_FILT and chg_armed = '1';
      if change_c = '1' then
        if chg_run /= C_WR_FILT then chg_run <= chg_run + 1; end if;
        if v_chg_edge then chg_armed <= '0'; end if;
      else
        chg_run   <= 0;
        chg_armed <= '1';
      end if;

      -- write-op completion bookkeeping, one clock after the done toggle
      -- (rd_result_o and op_r still describe the completed op: a pending
      -- request is served C_DONE_GAP cycles later at the earliest)
      wr_done_prev <= rd_done_tgl_o;
      if rd_done_tgl_o /= wr_done_prev and is_wr(op_r) then
        diag_wr_done_o <= '1';
        wr_last_l(0) <= '1' when rd_result_o = RES_OK else '0';
        wr_last_l(1) <= '1' when wr_lost = '1' or rd_result_o = RES_LOST_DATA else '0';
        wr_last_l(2) <= wr_aborted_l;
        wr_last_l(3) <= '1' when rd_result_o = RES_WRITE_PROTECTED else '0';
        wr_last_l(4) <= '1' when rd_result_o = RES_LOST_DATA else '0';
        wr_last_l(5) <= '1' when op_r = WROP_WRITE_TRACK else '0';
        wr_last_l(6) <= wr_del_l;
        wr_last_l(7) <= prec_eff;
      end if;

      step_req_edge := (stq_s /= stq_d);
      rd_req_edge   := (rdq_s /= rdq_d);
      cancel_edge   := (cnq_s /= cnq_d);
      side_changed  := (side_s /= side_prev);
      side_prev     <= side_s;

      -- read-ahead acceptance: a Read Sector whose track and sector the
      -- engine holds or is taking, on a living engine
      v_take_live := rd_op_i = RDOP_READ_SECTOR and ra_kill = '0' and
                     (ra_hit(ra_hold_v, ra_hold_c, ra_hold_r, rd_track_i, rd_sector_i) or
                      ra_hit(ra_cap_v,  ra_cap_c,  ra_cap_r,  rd_track_i, rd_sector_i));
      v_take_pend := pend_op = RDOP_READ_SECTOR and ra_kill = '0' and
                     (ra_hit(ra_hold_v, ra_hold_c, ra_hold_r, pend_trk, pend_sec) or
                      ra_hit(ra_cap_v,  ra_cap_c,  ra_cap_r,  pend_trk, pend_sec));

      -- a push while the read FIFO is full is dropped: remember it, so that the operation fails
      -- (as a data CRC error, which the DOS retries) instead of ending with a truncated sector
      if byte_wr_o = '1' and byte_ovf_i = '1' then
        ovf_l <= '1';
      end if;

      if rst_i = '1' or en = '0' then
        -- reset or disabled: mechanism off, everything idle, and no done. A QNICE reset alone in
        -- the middle of an operation would leave fdc1772.v waiting for ever, but in M2M the QNICE
        -- reset always comes with the C64 reset, which resets fdc1772.v (floppy_reset) as well.
        -- Details: doc/developers/the-1581-book.md, section "Clock domains and resets"
        step_st       <= SI_IDLE;
        step_dir_pulse <= '1';
        rd_st         <= RD_IDLE;
        pend_v        <= '0';
        done_gap_cnt  <= 0;
        idx_seen      <= '0';
        idx_gap_cnt   <= (others => '0');
        media_ready   <= '0';
        motor_on_act  <= '0';
        -- The head rests, so it is settled. Only a step sets head_settled again: with '0' here, a
        -- Restore with verify on track 0 (no step) would wait for ever after an enable.
        head_settled  <= '1';
        settle_cnt    <= (others => '0');
        side_settle   <= (others => '0');
        -- Set the disk change latch on reset and while disabled: meanwhile the drive (8 or 9) may
        -- have served a disk image or have been off, so the disk may be another one. The DOS sees
        -- PA7, steps and reads the directory again, as after power-on.
        change_latched <= '1';
        if rst_i = '1' then
          head_valid     <= '0';
          last_dir_vld   <= '0';
          head_cyl       <= 0;
        end if;
        -- read-ahead: ra_kill keeps the engine off; the registers of RD_ADOPT and RD_COPY are
        -- loaded again before every use
        ra_wd_cnt  <= 0;
        ra_idx     <= 0;
        ra_div     <= 0;
        ra_gap_cnt <= 0;
        -- write engine idle: the writer closes WGATE in this clock through its en_i. The write FIFO
        -- is drained here, so it is empty at the next enable (its write side is reset by the QNICE
        -- reset only).
        session    <= '0';
        wr_abort_r   <= '0';
        wr_feed    <= '0';
        wr_lost    <= '0';
        wr_bound   <= '0';
        trk_crc_lo <= '0';
        step_pend  <= '0';
        if rst_i = '0' and wbyte_rd_o = '0' and wbyte_empty_i = '0' then
          wbyte_rd_o <= '1';
        end if;
      else
        ------------------------------------------------------------------
        -- disk-change sticky latch
        ------------------------------------------------------------------
        if change_c = '1' then
          change_latched <= '1';
        end if;

        ------------------------------------------------------------------
        -- side settle timer + decoder invalidate on side change
        ------------------------------------------------------------------
        if side_changed then
          side_settle <= to_unsigned(G_SIDE_SETTLE_CYC, 32);
          dec_rst     <= '1';
        elsif side_settle /= 0 then
          side_settle <= side_settle - 1;
        end if;

        ------------------------------------------------------------------
        -- motor / readiness
        -- media_ready is the READY line (PA1) of the original 1581 mechanism, which ours lacks. It
        -- rises with the first index edge after motor on, for every disk, and ignores the disk change
        -- latch. The ROM examines it without retry: 0.80 s after motor on, or about 0.83 s after a
        -- disk change, behind its step pair (if PA7 is still set then, $CDA1 ends the job with 74
        -- without the exam). Our first index pulse can take 0.67 s, a second one would come too late.
        -- READY falls with the motor request, on reset and disable, and after 500 ms of settled time
        -- without an index edge (2 x G_PERIOD_MAX_CYC): while the step engine works or the head
        -- settles, idx_gap_cnt stays at 0. Some mechanisms withhold INDEX while they step (TEAC
        -- FD-235HF: until 17.9 ms after the last pulse, within our 18 ms settle). With that time
        -- counted, a Restore and a Seek could drop READY right before the next exam of the ROM.
        -- Details: doc/developers/the-1581-book.md, section "READY and its traps"
        ------------------------------------------------------------------
        motor_on_act <= motor_s;

        if motor_s = '1' and idx_seen = '1' then
          media_ready <= '1';
        end if;

        -- index bookkeeping and the 500 ms rule. They come after the assert above, so that a drop
        -- wins in the same clock.
        if motor_s = '0' then
          idx_seen    <= '0';
          media_ready <= '0';
          idx_gap_cnt <= (others => '0');
        else
          if index_edge = '1' then
            idx_gap_cnt <= (others => '0');
            idx_seen    <= '1';
          elsif step_st /= SI_IDLE or head_settled = '0' then
            -- the head moves or settles: this time does not count
            idx_gap_cnt <= (others => '0');
          elsif idx_gap_cnt < to_unsigned(2 * G_PERIOD_MAX_CYC, 32) then
            idx_gap_cnt <= idx_gap_cnt + 1;
          else
            -- 500 ms of settled time without an index edge: the disk is gone or does not turn.
            -- Drop READY until the next edge.
            media_ready <= '0';
            idx_seen    <= '0';
            idx_gap_cnt <= (others => '0');
          end if;
        end if;

        ------------------------------------------------------------------
        -- head-settle timer (independent, loaded on STEP trailing edge)
        ------------------------------------------------------------------
        if settle_cnt /= 0 then
          settle_cnt <= settle_cnt - 1;
          if settle_cnt = 1 then
            head_settled <= '1';
          end if;
        end if;

        ------------------------------------------------------------------
        -- STEP engine. The acknowledge comes at the end of the recovery: 3.03 ms after the
        -- request, 4.03 ms after a change of direction. head_settled follows on its own timer.
        -- Details: doc/developers/the-1581-book.md, section "Stepping and head settle"
        ------------------------------------------------------------------
        case step_st is
          when SI_IDLE =>
            step_dir_pulse <= '1';
            if (step_req_edge or step_pend = '1') and wr_guard /= 0 then
              -- step guard after a write: defer the step, never lose it (the toggle edge is gone
              -- after this clock)
              step_pend <= '1';
            elsif step_req_edge or step_pend = '1' then
              step_pend    <= '0';
              step_dir_o   <= step_outward_i;
              step_rev     <= '1' when (last_dir_vld = '1' and step_outward_i /= last_dir_out) else '0';
              head_settled <= '0';           -- clear on acceptance so no read races DIR/setup
              -- also stop the settle count of the previous step: running out during this step,
              -- it would set head_settled before this step has even made its pulse
              settle_cnt   <= (others => '0');
              step_cnt     <= to_unsigned(G_DIR_SETUP_CYC, 32);
              step_st      <= SI_SETUP;
            end if;

          when SI_SETUP =>
            if step_cnt /= 0 then
              step_cnt <= step_cnt - 1;
            else
              step_dir_pulse <= '0';         -- assert STEP low
              step_cnt <= to_unsigned(G_STEP_LOW_CYC, 32);
              step_st  <= SI_LOW;
            end if;

          when SI_LOW =>
            if step_cnt /= 0 then
              step_cnt <= step_cnt - 1;
            else
              step_dir_pulse <= '1';         -- STEP trailing edge here
              -- move the head estimate
              if step_dir_o = '1' then       -- outward / toward track0
                if head_cyl > 0 then head_cyl <= head_cyl - 1; end if;
              else
                if head_cyl < 255 then head_cyl <= head_cyl + 1; end if;
              end if;
              last_dir_out <= step_dir_o;
              last_dir_vld <= '1';
              settle_cnt   <= to_unsigned(G_SETTLE_CYC, 32);   -- (re)start 18 ms settle
              if step_rev = '1' then
                step_cnt <= to_unsigned(G_STEP_REV_CYC, 32);
              else
                step_cnt <= to_unsigned(G_STEP_REC_CYC, 32);
              end if;
              step_st <= SI_REC;
            end if;

          when SI_REC =>
            if step_cnt /= 0 then
              step_cnt <= step_cnt - 1;
            else
              -- if we stepped outward onto track 0, anchor the estimate
              if step_dir_o = '1' and track0_c = '1' then
                head_cyl   <= 0;
                head_valid <= '1';
              end if;
              step_ack_tgl_o <= not step_ack_tgl_o;   -- acknowledge (recovery done)
              -- clear a disk-change latch once a real step happened with media present
              if change_c = '0' and change_latched = '1' then
                change_latched <= '0';
              end if;
              step_st <= SI_IDLE;
            end if;
        end case;

        ------------------------------------------------------------------
        -- operation engine: reads and writes
        ------------------------------------------------------------------
        -- done spacing: every done below loads done_gap_cnt again (the later assignment wins)
        if done_gap_cnt /= 0 then
          done_gap_cnt <= done_gap_cnt - 1;
        end if;

        -- Write abort terms, in every write state after WR_WAIT. The disk change counts as an edge
        -- here, not as a level as for reads: the mechanism holds the line until the next step, and
        -- a level would block a DOS that writes again after a swap without stepping. While the
        -- writer streams, it catches the same terms itself in the same clock; its abort or discard
        -- is mapped to a result here.
        v_wr_term := false;
        v_wr_res  := RES_CANCELLED;
        v_wr_rnf  := '0';
        if is_wr(op_r) and rd_st /= RD_IDLE and rd_st /= WR_WAIT and rd_st /= WR_ABORT then
          if cancel_edge then
            v_wr_term := true;
          elsif v_chg_edge then
            v_wr_term := true; v_wr_res := RES_DISK_CHANGED; v_wr_rnf := '1';
          elsif wp_run = C_WR_FILT then
            v_wr_term := true; v_wr_res := RES_WRITE_PROTECTED;
          elsif motor_s = '0' or media_ready = '0' or side_changed then
            v_wr_term := true;
          elsif wr_bound = '1' and w_flags(1) = '1' then
            -- the writer aborted on its own term
            v_wr_term := true;
            if w_reason(2) = '1' then
              v_wr_res := RES_WRITE_PROTECTED;
            elsif w_reason(3) = '1' then
              v_wr_res := RES_DISK_CHANGED; v_wr_rnf := '1';
            elsif w_reason(6) = '1' then
              v_wr_res := RES_INTERNAL_FAULT;          -- word underrun
            end if;
          elsif wr_bound = '1' and w_flags(2) = '1' then
            -- the writer discarded the session at ARM (tab not qualified, a live term or the select
            -- settle missing, a protected sample or a change edge in that clock): write protected
            v_wr_term := true; v_wr_res := RES_WRITE_PROTECTED;
          end if;
        end if;

        -- global cancel / disk-change abort during an active read
        if rd_st /= RD_IDLE and not is_wr(op_r) and (cancel_edge or change_c = '1') then
          if change_c = '1' then
            rd_result_o <= RES_DISK_CHANGED; rd_rnf_o <= '1'; rd_crc_err_o <= '0';
          else
            rd_result_o <= RES_CANCELLED; rd_rnf_o <= '0'; rd_crc_err_o <= '0';
          end if;
          rd_done_tgl_o <= not rd_done_tgl_o;
          rd_done_seq_o <= seq_r;              -- tag of the op being completed
          done_gap_cnt  <= C_DONE_GAP;         -- start the done spacing
          rd_st <= RD_IDLE;
        elsif rd_st = WR_WAIT and cancel_edge then
          -- Force Interrupt before the write engine left its preconditions
          wr_done(RES_CANCELLED, '0');
        elsif v_wr_term then
          -- WGATE closes in this clock (abort_i, or the writer's own term);
          -- WR_ABORT drops the session, drains the FIFO and reports once the
          -- writer is idle
          wr_res_l     <= v_wr_res;
          wr_rnf_l     <= v_wr_rnf;
          wr_abort_r     <= '1';
          wr_feed      <= '0';
          wr_aborted_l <= '1';
          rd_st        <= WR_ABORT;
        else
          case rd_st is
            when RD_IDLE =>
              -- Take a live request, or serve the pending one. A live edge is the later request, so
              -- it clears the pending one. A cancel in the same clock kills the pending request but
              -- not a live one (fdc1772.v cancels before it requests, never after). Nothing is taken
              -- while the done spacing runs; a live edge is latched as pending below.
              -- A Read Sector for the sector that the read-ahead engine holds or is taking goes to
              -- RD_ADOPT; every other request leaves through RD_WAIT or WR_WAIT, which kills the engine.
              if done_gap_cnt = 0 then
                if rd_req_edge then
                  op_r   <= rd_op_i;
                  trk_r  <= rd_track_i;
                  sec_r  <= rd_sector_i;
                  seq_r  <= rd_seq_i;
                  pend_v <= '0';
                  saw_bad_crc <= '0';
                  ovf_l  <= '0';
                  edge_cnt <= 0;
                  rdy_wd_cnt <= to_unsigned(G_READY_WD_CYC, 32);
                  rd_req_evt <= '1';             -- trace REQUEST on acceptance
                  if is_wr(rd_op_i) then
                    wr_del_l     <= wr_deleted_i;
                    wr_prec_l    <= wr_precomp_i;
                    wr_lost      <= '0';
                    wr_bytes     <= 0;
                    wr_bound     <= '0';
                    wr_aborted_l <= '0';
                    rd_st  <= WR_WAIT;
                  elsif v_take_live then
                    ra_wd_cnt <= C_RA_ADOPT_WD_CYC;
                    rd_st  <= RD_ADOPT;          -- served from the read-ahead buffer
                  else
                    rd_st  <= RD_WAIT;
                  end if;
                elsif pend_v = '1' and not cancel_edge then
                  op_r   <= pend_op;
                  trk_r  <= pend_trk;
                  sec_r  <= pend_sec;
                  seq_r  <= pend_seq;
                  pend_v <= '0';
                  saw_bad_crc <= '0';
                  ovf_l  <= '0';
                  edge_cnt <= 0;
                  rdy_wd_cnt <= to_unsigned(G_READY_WD_CYC, 32);
                  rd_req_evt <= '1';             -- a served pending traces here
                  if is_wr(pend_op) then
                    wr_del_l     <= pend_del;
                    wr_prec_l    <= pend_prec;
                    wr_lost      <= '0';
                    wr_bytes     <= 0;
                    wr_bound     <= '0';
                    wr_aborted_l <= '0';
                    rd_st  <= WR_WAIT;
                  elsif v_take_pend then
                    ra_wd_cnt <= C_RA_ADOPT_WD_CYC;
                    rd_st  <= RD_ADOPT;          -- served from the read-ahead buffer
                  else
                    rd_st  <= RD_WAIT;
                  end if;
                end if;
              end if;

            when RD_WAIT =>
              if rdy_wd_cnt /= 0 then rdy_wd_cnt <= rdy_wd_cnt - 1; end if;
              if media_ready = '1' and head_settled = '1' and side_settle = 0 then
                dec_rst  <= '1';                       -- fresh separator for the search
                wd_cnt   <= to_unsigned(G_SEARCH_WD_CYC, 32);
                edge_cnt <= 0;
                rd_st    <= RD_SEARCH;
              elsif rdy_wd_cnt = 0 then
                rd_result_o <= RES_NOT_READY; rd_rnf_o <= '1'; rd_crc_err_o <= '0';
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                rd_st <= RD_IDLE;
              end if;

            when RD_SEARCH =>
              if wd_cnt /= 0 then wd_cnt <= wd_cnt - 1; end if;
              if index_edge = '1' then
                edge_cnt <= edge_cnt + 1;
              end if;

              if id_valid = '1' then
                if op_r = RDOP_READ_ADDRESS then
                  -- Only IDs with R in 1..10, the ten sectors of a 1581 track. A disk formatted by
                  -- the F011 of the MEGA65 has a valid ID "sector 11" at the end of each track, and
                  -- the 1581 ROM can stop logging in the disk when Read Address returns it. The
                  -- decoder and the diagnostic device still see every ID.
                  if id_r >= to_unsigned(1, id_r'length) and
                     id_r <= to_unsigned(10, id_r'length) then
                    m_c <= id_c; m_h <= id_h; m_r <= id_r; m_n <= id_n;
                    rd_c_o <= id_c; rd_h_o <= id_h; rd_r_o <= id_r; rd_n_o <= id_n;
                    if id_crc_ok = '1' then
                      rd_result_o <= RES_OK;            rd_crc_err_o <= '0'; rd_rnf_o <= '0';
                    else
                      rd_result_o <= RES_ID_CRC_ERROR;  rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                    end if;
                    addr_idx <= 0;
                    rd_st <= RD_ADDR;
                  end if;
                elsif id_c = trk_r then
                  if id_crc_ok = '1' then
                    m_c <= id_c; m_h <= id_h; m_r <= id_r; m_n <= id_n;
                    if op_r = RDOP_VERIFY then
                      rd_c_o <= id_c; rd_h_o <= id_h; rd_r_o <= id_r; rd_n_o <= id_n;
                      rd_result_o <= RES_OK; rd_crc_err_o <= '0'; rd_rnf_o <= '0';
                      rd_done_tgl_o <= not rd_done_tgl_o;
                      rd_done_seq_o <= seq_r;
                      done_gap_cnt  <= C_DONE_GAP;
                      rd_st <= RD_IDLE;
                    elsif id_r = sec_r then          -- READ_SECTOR match on C and R
                      if id_n /= C_SIZECODE_512 then
                        rd_c_o <= id_c; rd_h_o <= id_h; rd_r_o <= id_r; rd_n_o <= id_n;
                        rd_result_o <= RES_UNSUPPORTED_SIZE; rd_rnf_o <= '1'; rd_crc_err_o <= '0';
                        rd_done_tgl_o <= not rd_done_tgl_o;
                        rd_done_seq_o <= seq_r;
                        done_gap_cnt  <= C_DONE_GAP;
                        rd_st <= RD_IDLE;
                      elsif op_r = WROP_WRITE_SECTOR then
                        -- Write Sector: the ID matched (C, R, ID CRC ok, N = 2).
                        -- Start feeding now; the data field is written
                        -- C_WR_GAP_BYTES byte-times after the ID CRC's last cell.
                        diag_match_id_o <= '1';
                        rd_c_o <= id_c; rd_h_o <= id_h; rd_r_o <= id_r; rd_n_o <= id_n;
                        wr_feed       <= '1';
                        wr_gap_cnt    <= G_WR_GAP_CYC;
                        wr_gap_pre    <= 0;
                        wr_gap_bt     <= C_WR_GAP_BYTES;
                        wr_first_seen <= '0';
                        rd_st         <= WR_GAP;
                      else
                        diag_match_id_o <= '1';
                        dam_cnt <= to_unsigned(G_DAM_TIMEOUT_CYC, 32);
                        rd_st   <= RD_DAM;
                      end if;
                    end if;
                  else
                    saw_bad_crc <= '1';              -- matching C but bad ID CRC: keep looking
                  end if;
                end if;
              end if;

              -- Search exhausted. IMPORTANT: Never set the CRC and the RNF flag together. The job
              -- epilogue of the 1581 ROM ($CD3F) looks the status up in its table at $CD5A, and
              -- there both flags together mean success: the DOS would take the failed sector. A CRC
              -- error alone is job error 5 (DOS error 23), which the DOS retries.
              -- Details: doc/developers/the-1581-book.md, section "How the 1581 DOS uses the WD1772"
              if edge_cnt >= G_SEARCH_EDGES or wd_cnt = 0 then
                if saw_bad_crc = '1' then
                  rd_result_o <= RES_ID_CRC_ERROR;     rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                else
                  rd_result_o <= RES_RECORD_NOT_FOUND; rd_crc_err_o <= '0'; rd_rnf_o <= '1';
                end if;
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                wr_feed <= '0';                      -- undo a Write Sector match in this clock
                rd_st <= RD_IDLE;
              end if;

            when RD_DAM =>
              if wd_cnt /= 0 then wd_cnt <= wd_cnt - 1; end if;
              if dam_cnt /= 0 then dam_cnt <= dam_cnt - 1; end if;
              if index_edge = '1' then edge_cnt <= edge_cnt + 1; end if;
              if data_start = '1' then
                rd_st     <= RD_STREAM;
              elsif id_valid = '1' or dam_cnt = 0 then
                -- another ID or local timeout: resume ID search within the budget
                diag_dam_miss_o <= '1';
                rd_st <= RD_SEARCH;
              end if;
              if edge_cnt >= G_SEARCH_EDGES or wd_cnt = 0 then
                rd_result_o <= RES_MISSING_DAM; rd_rnf_o <= '1'; rd_crc_err_o <= '0';
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                rd_st <= RD_IDLE;
              end if;

            when RD_STREAM =>
              -- The search watchdog keeps running: a flux dropout can stall the decoder in the
              -- middle of a data field, and the WD1772 model would stay busy for ever. That ends
              -- as a data CRC error, without RNF (see "Search exhausted" above).
              if wd_cnt /= 0 then wd_cnt <= wd_cnt - 1; end if;
              if wd_cnt = 0 then
                rd_result_o <= RES_DATA_CRC_ERROR; rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                rd_st <= RD_IDLE;
              end if;
              if data_byte_v = '1' then
                byte_data_o <= data_byte;
                byte_wr_o   <= '1';
              end if;
              if data_end = '1' then
                rd_c_o <= m_c; rd_h_o <= m_h; rd_r_o <= m_r; rd_n_o <= m_n;
                rd_deleted_o <= data_deleted;      -- the decoder shows the mark of this field with data_end
                if ovf_l = '1' or (byte_wr_o = '1' and byte_ovf_i = '1') then
                  -- a byte did not make it into the full FIFO, the sector is truncated: fail the
                  -- op, CRC only, never with RNF
                  rd_result_o <= RES_DATA_CRC_ERROR; rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                elsif data_crc_ok = '1' then
                  rd_result_o <= RES_OK; rd_crc_err_o <= '0'; rd_rnf_o <= '0';
                  -- a clean Read Sector: from the next clock on (in RD_IDLE) the read-ahead
                  -- engine captures the sector that follows
                  if op_r = RDOP_READ_SECTOR then
                    ra_arm <= '1';
                  end if;
                else
                  rd_result_o <= RES_DATA_CRC_ERROR; rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                end if;
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                rd_st <= RD_IDLE;
              end if;

            when RD_ADOPT =>
              -- Commit as soon as the engine holds the requested sector, wait while it is still
              -- being captured. Anything else (the capture failed, the engine was killed) and the
              -- 40 ms bound hand the request to the live path in RD_WAIT, with its full budget.
              if ra_wd_cnt /= 0 then ra_wd_cnt <= ra_wd_cnt - 1; end if;
              if ra_kill = '0' and ra_hold_hit = '1' then
                -- keep the ID and the deleted flag here: a kill term or the age of the sector may
                -- clear the copy of the engine while we copy
                diag_match_id_o <= '1';
                m_c <= ra_hold_c; m_h <= ra_hold_h; m_r <= ra_hold_r; m_n <= ra_hold_n;
                deleted_l  <= ra_hold_del;
                ra_idx     <= 0;
                ra_div     <= 0;
                ra_gap_cnt <= C_RA_DONE_GAP;
                rd_st      <= RD_COPY;
              elsif ra_kill = '0' and ra_cap_hit = '1' and ra_wd_cnt /= 0 then
                null;
              else
                diag_rd_ahead_drop_o <= '1';
                rdy_wd_cnt <= to_unsigned(G_READY_WD_CYC, 32);
                rd_st      <= RD_WAIT;
              end if;

            when RD_COPY =>
              -- 512 bytes from the buffer into the read FIFO, one per C_RA_COPY_DIV clocks, then
              -- C_RA_DONE_GAP clocks and the done of RD_STREAM. A kill term does not stop the copy
              -- (the buffer keeps its bytes, ra_busy keeps a capture out). A cancel and a disk
              -- change end it through the rule above, like every read.
              if ra_idx /= 512 then
                if ra_div = C_RA_COPY_DIV - 1 then
                  ra_div      <= 0;
                  byte_data_o <= ra_rd_data;
                  byte_wr_o   <= '1';
                  ra_idx      <= ra_idx + 1;
                else
                  ra_div <= ra_div + 1;
                end if;
              elsif ra_gap_cnt /= 0 then
                ra_gap_cnt <= ra_gap_cnt - 1;
              else
                rd_c_o <= m_c; rd_h_o <= m_h; rd_r_o <= m_r; rd_n_o <= m_n;
                rd_deleted_o <= deleted_l;
                if ovf_l = '1' or (byte_wr_o = '1' and byte_ovf_i = '1') then
                  -- a push was dropped by a full FIFO: fail the op like RD_STREAM does, CRC only,
                  -- never with RNF
                  rd_result_o <= RES_DATA_CRC_ERROR; rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                else
                  rd_result_o <= RES_OK; rd_crc_err_o <= '0'; rd_rnf_o <= '0';
                  diag_rd_ahead_o <= '1';
                end if;
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                ra_consume    <= '1';        -- the engine forgets the delivered sector
                rd_st <= RD_IDLE;
              end if;

            when RD_ADDR =>
              -- push C,H,R,N,CRC-hi,CRC-lo into the FIFO, one per cycle
              byte_wr_o <= '1';
              case addr_idx is
                when 0 => byte_data_o <= m_c;
                when 1 => byte_data_o <= m_h;
                when 2 => byte_data_o <= m_r;
                when 3 => byte_data_o <= m_n;
                when 4 => byte_data_o <= id_crc_stored(15 downto 8);
                when others => byte_data_o <= id_crc_stored(7 downto 0);
              end case;
              if addr_idx = 5 then
                if ovf_l = '1' or byte_ovf_i = '1' then
                  -- bytes were dropped: cannot happen with an emptied FIFO of 512 bytes, but never
                  -- end silently. CRC only, never with RNF.
                  rd_result_o <= RES_DATA_CRC_ERROR; rd_crc_err_o <= '1'; rd_rnf_o <= '0';
                end if;
                rd_done_tgl_o <= not rd_done_tgl_o;
                rd_done_seq_o <= seq_r;
                done_gap_cnt  <= C_DONE_GAP;
                rd_st <= RD_IDLE;
              else
                addr_idx <= addr_idx + 1;
              end if;

            ----------------------------------------------------------------
            -- WRITE engine (GitHub issue #244)
            ----------------------------------------------------------------
            when WR_WAIT =>
              -- the conditions of RD_WAIT, plus an idle writer (a session may rise only while
              -- busy_o = '0') and a qualified tab
              if rdy_wd_cnt /= 0 then rdy_wd_cnt <= rdy_wd_cnt - 1; end if;
              if media_ready = '1' and head_settled = '1' and side_settle = 0 and w_busy = '0' then
                if wprot_c = '1' then
                  wr_done(RES_WRITE_PROTECTED, '0');   -- no feed, no gate
                elsif w_ok = '1' then
                  if op_r = WROP_WRITE_TRACK then
                    -- Write Track: feed at once, the DOS loads the first byte long before the index
                    wr_feed      <= '1';
                    wr_trk_wd    <= G_WR_TRK_START_WD_CYC;
                    trk_end_pend <= '0';
                    rd_st        <= WR_TRK_ARM;
                  else
                    dec_rst  <= '1';                   -- fresh separator for the search
                    wd_cnt   <= to_unsigned(G_SEARCH_WD_CYC, 32);
                    edge_cnt <= 0;
                    rd_st    <= RD_SEARCH;             -- the shared ID matcher
                  end if;
                elsif rdy_wd_cnt = 0 then
                  -- the tab reads writable but did not qualify within 1.1 s: refuse like a
                  -- protected disk
                  wr_done(RES_WRITE_PROTECTED, '0');
                end if;
              elsif rdy_wd_cnt = 0 then
                wr_done(RES_NOT_READY, '1');
              end if;

            when WR_GAP =>
              -- the 22 byte times behind the ID; the feed is up, the drive fills the FIFO
              -- Details: doc/developers/the-1581-book.md, section "Write Sector and its splice"
              if wr_gap_pre = C_BYTE_CYC - 1 then
                wr_gap_pre <= 0;
                if wr_gap_bt /= 0 then wr_gap_bt <= wr_gap_bt - 1; end if;
              else
                wr_gap_pre <= wr_gap_pre + 1;
              end if;
              if wbyte_empty_i = '0' and wr_first_seen = '0' then
                wr_first_seen <= '1';
                diag_wr_first_margin_o <= to_unsigned(wr_gap_bt, 8);
              end if;
              if wr_gap_cnt /= 0 then
                wr_gap_cnt <= wr_gap_cnt - 1;
              elsif wbyte_empty_i = '1' then
                -- no first byte: LOST DATA, and the gate never opens (as on the real chip)
                diag_wr_first_margin_o <= (others => '0');
                wr_done(RES_LOST_DATA, '0');
              else
                session   <= '1';                      -- writer ARM -> STREAM
                enc_start <= '1';                      -- p := 0, CRC := FFFF
                push_cool <= C_PUSH_COOL;
                wr_idx    <= 0;
                rd_st     <= WR_STREAM;
              end if;

            when WR_STREAM =>
              -- one encoder strobe per word slot of the writer: only while its word FIFO holds at
              -- most one word (a push in flight counted by push_cool) and the CRC of the encoder is
              -- idle
              if push_cool = 0 and enc_ready = '1' and w_level <= 1 then
                enc_valid  <= '1';
                push_cool  <= C_PUSH_COOL;
                enc_mark   <= ENC_MARK_NONE;
                enc_feed   <= '1';
                if wr_idx < C_WS_SYNC0 then
                  enc_byte <= x"00";                   -- 12 x 00 run-up
                  enc_feed <= '0';
                elsif wr_idx < C_WS_DAM then
                  enc_mark <= ENC_MARK_A1;             -- 3 x A1 (0x4489)
                  if wr_idx = C_WS_SYNC0 then
                    enc_creset <= '1';                 -- CRC preset before the first A1
                  end if;
                elsif wr_idx = C_WS_DAM then
                  enc_byte <= std_logic_vector(MARK_F8) when wr_del_l = '1' else std_logic_vector(MARK_FB);
                elsif wr_idx < C_WS_CRCHI then
                  if wbyte_empty_i = '0' then
                    enc_byte   <= wbyte_data_i;
                    wbyte_rd_o <= '1';
                    if wr_bytes /= 65535 then wr_bytes <= wr_bytes + 1; end if;
                  else
                    enc_byte <= x"00";                 -- underrun at a data slot: 00, sticky LOST
                    wr_lost  <= '1';
                  end if;
                elsif wr_idx = C_WS_CRCHI then
                  enc_byte <= enc_crc(15 downto 8);
                  enc_feed <= '0';
                elsif wr_idx = C_WS_CRCLO then
                  enc_byte <= enc_crc(7 downto 0);
                  enc_feed <= '0';
                else
                  enc_byte <= x"FF";                   -- trailing FF
                  enc_feed <= '0';
                end if;
                if wr_idx = C_WS_LAST then
                  wr_feed <= '0';                      -- the feed falls first, with the last strobe
                  rd_st   <= WR_TAIL;
                else
                  wr_idx <= wr_idx + 1;
                end if;
              end if;

            when WR_TAIL =>
              -- The feed fell on the entry (Write Sector: with the last strobe, Write Track: with
              -- the cut). The session falls when the last push has landed, the writer writes its
              -- tail. Done when the writer is idle, the FIFO is drained and the feed has been low
              -- for C_FEED_LOW_CYC clocks.
              if push_cool = 0 then
                session <= '0';
              end if;
              if session = '0' and push_cool = 0 and w_busy = '0' and
                 wr_feed = '0' and feed_low = C_FEED_LOW_CYC and
                 wbyte_empty_i = '1' and wbyte_rd_o = '0' then
                if wr_bound = '1' then
                  wr_done(RES_OK, '0');                -- + wr_lost_o as the LOST flag
                else
                  wr_done(RES_INTERNAL_FAULT, '0');    -- the writer never bound
                end if;
              end if;

            when WR_ABORT =>
              -- abort_i is high, the gate is shut. Drop the session when no push is in flight,
              -- drain, and report when the writer is idle and the feed has been low for
              -- C_FEED_LOW_CYC clocks.
              if push_cool = 0 then
                session <= '0';
              end if;
              if session = '0' and push_cool = 0 and w_busy = '0' and
                 wr_feed = '0' and feed_low = C_FEED_LOW_CYC and
                 wbyte_empty_i = '1' and wbyte_rd_o = '0' then
                wr_done(wr_res_l, wr_rnf_l);
              end if;

            when WR_TRK_ARM =>
              -- wait for the filtered index edge (200 us after the pulse began)
              -- Details: doc/developers/the-1581-book.md, section "Write Track"
              if wr_trk_wd /= 0 then wr_trk_wd <= wr_trk_wd - 1; end if;
              if index_edge = '1' then
                if wbyte_empty_i = '1' then
                  -- first token missing at the index (real chip: LOST DATA)
                  wr_done(RES_LOST_DATA, '0');
                else
                  session     <= '1';
                  enc_start   <= '1';
                  push_cool   <= C_PUSH_COOL;
                  trk_crc_lo  <= '0';
                  trk_prev_f5 <= '0';
                  wr_trk_wd   <= G_WR_TRK_END_WD_CYC;
                  wr_trk_cyc  <= 0;
                  rd_st       <= WR_TRK_STREAM;
                end if;
              elsif wr_trk_wd = 0 then
                wr_done(RES_NO_INDEX, '1');          -- no gate was opened
              end if;

            when WR_TRK_STREAM =>
              if trk_end_pend = '0' and wr_trk_cyc /= 2**30 then   -- edge to edge, exact
                wr_trk_cyc <= wr_trk_cyc + 1;
              end if;
              if wr_trk_wd /= 0 then wr_trk_wd <= wr_trk_wd - 1; end if;
              if index_edge = '1' or trk_end_pend = '1' then
                -- the next index: the track is complete. The session falls and cut_i cuts at the
                -- next cell boundary, both in one clock, but only when no push is in flight (at most
                -- C_PUSH_COOL clocks later): no word may land on an idle writer.
                if push_cool = 0 then
                  session      <= '0';
                  wr_cut       <= '1';
                  wr_feed      <= '0';                  -- feed falls in the clock of the cut
                  trk_end_pend <= '0';
                  rd_st        <= WR_TAIL;
                else
                  trk_end_pend <= '1';
                end if;
              elsif wr_trk_wd = 0 then
                -- no ending index within the watchdog: close, RES_NO_INDEX
                wr_res_l     <= RES_NO_INDEX;
                wr_rnf_l     <= '1';
                wr_abort_r   <= '1';
                wr_feed      <= '0';
                wr_aborted_l <= '1';
                rd_st        <= WR_ABORT;
              elsif push_cool = 0 and enc_ready = '1' and w_level <= 1 then
                -- one token per word slot (an F7 takes two)
                enc_valid <= '1';
                push_cool <= C_PUSH_COOL;
                enc_mark  <= ENC_MARK_NONE;
                enc_feed  <= '1';
                if trk_crc_lo = '1' then
                  enc_byte    <= enc_crc(7 downto 0);   -- second word of an F7
                  enc_feed    <= '0';
                  trk_crc_lo  <= '0';
                  trk_prev_f5 <= '0';
                elsif wbyte_empty_i = '0' then
                  wbyte_rd_o <= '1';
                  if wr_bytes /= 65535 then wr_bytes <= wr_bytes + 1; end if;
                  if wbyte_data_i = x"F5" then
                    enc_mark <= ENC_MARK_A1;            -- A1 sync, preset on the first of a run
                    if trk_prev_f5 = '0' then enc_creset <= '1'; end if;
                    trk_prev_f5 <= '1';
                  elsif wbyte_data_i = x"F6" then
                    enc_mark    <= ENC_MARK_C2;         -- C2 sync, fed
                    trk_prev_f5 <= '0';
                  elsif wbyte_data_i = x"F7" then
                    enc_byte    <= enc_crc(15 downto 8); -- CRC high now, low next slot
                    enc_feed    <= '0';
                    trk_crc_lo  <= '1';
                    trk_prev_f5 <= '0';
                  else
                    enc_byte    <= wbyte_data_i;
                    trk_prev_f5 <= '0';
                  end if;
                else
                  enc_byte    <= x"00";                 -- token underrun: 00, sticky LOST
                  wr_lost     <= '1';
                  trk_prev_f5 <= '0';
                end if;
              end if;
          end case;
        end if;

        -- the writer has bound this op's session: its flags describe it now
        if session = '1' and w_busy = '1' then
          wr_bound <= '1';
        end if;

        -- the decoder is held in reset from the rise of the session until the writer is idle:
        -- RDATA means nothing while the head writes
        if session = '1' or w_busy = '1' then
          dec_rst <= '1';
        end if;

        -- drain the write FIFO outside the states that consume it: the late bytes of a lost
        -- sector, the rest of an aborted op. So it is empty between operations. One pop per two
        -- clocks, because the head and the empty flag move one clock after a pop.
        if rd_st /= WR_GAP and rd_st /= WR_STREAM and rd_st /= WR_TRK_ARM and
           rd_st /= WR_TRK_STREAM and wbyte_rd_o = '0' and wbyte_empty_i = '0' then
          wbyte_rd_o <= '1';
        end if;

        ------------------------------------------------------------------
        -- pending request: the cancel clears it first and a request edge sets it last, so a cancel
        -- and a request in the same clock leave the request (fdc1772.v always cancels first). A
        -- live edge that RD_IDLE did not take (busy, or the done spacing runs) is latched here.
        ------------------------------------------------------------------
        if cancel_edge then
          pend_v <= '0';
        end if;
        if (rd_st /= RD_IDLE or done_gap_cnt /= 0) and rd_req_edge then
          pend_v   <= '1';                       -- latest edge wins
          pend_op  <= rd_op_i;
          pend_trk <= rd_track_i;
          pend_sec <= rd_sector_i;
          pend_seq <= rd_seq_i;
          pend_del <= wr_deleted_i;
          pend_prec<= wr_precomp_i;
        end if;

      end if;
    end if;
  end process;

end architecture rtl;
