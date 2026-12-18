-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581: MFM decoder, RDATA in, ID fields and data fields out. It wires
-- the read chain and the CRC and runs the field state machine. The controller
-- above it does all matching, timing and sequencing.
--
--   RDATA -> gaps -> quantise -> gaps_to_bits -> bits_to_bytes -> field FSM
--                                                        crc <------'
--
-- A field starts with a train of three A1 sync marks and an address mark:
-- FE = ID (C, H, R, N, CRC), FB = data, F8 = deleted data. The junk at a write
-- splice can look like a sync mark, so we accept a train only if
--   1. the four gaps of each A1 candidate add up to 14 half-cells (span),
--   2. the candidates are exactly 5 gaps apart (spacing),
--   3. a data mark comes right after an ID with a good CRC and after a zero
--      run (record grammar). IDs need no zero run, F011 disks have none there.
-- A full train with FE always starts a new ID, even inside a field. While the
-- parser is idle, a train of two also counts if the first sync byte was weak.
-- Details: doc/developers/the-1581-book.md, section "The decoder chain"
--
-- Fresh project logic; the stages and the CRC it wires are adapted from
-- mega65-core @ a9158930 (Paul Gardner-Stephen / MEGA65).
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use work.physical_1581_pkg.all;

entity physical_1581_mfm_decoder is
  generic (
    -- Production uses the defaults. Other values are variants that we rejected,
    -- kept for the A/B bench tb_physical_1581_quantise_ab:
    --   G_SYNC_GATE false             every A1 candidate counts, no spacing
    --   G_SYNC_PREAMBLE_GATE true     a train only after a zero run
    --   G_SYNC_SPAN_GATE false        no span check
    --   G_RECORD_SEQUENCE_GATE false  no record grammar
    --   G_QUANT_*                     see physical_1581_mfm_quantise
    G_SYNC_GATE          : boolean := true;
    G_SYNC_PREAMBLE_GATE : boolean := false;
    G_SYNC_SPAN_GATE     : boolean := true;
    G_RECORD_SEQUENCE_GATE : boolean := true;
    G_QUANT_TOL_ACQ_SHR  : natural := C_QUANT_TOL_SHR;
    G_QUANT_HUNT_ADAPT_ALL : boolean := true
  );
  port (
    clk_i             : in  std_logic;
    rst_i             : in  std_logic;                    -- sync reset / invalidate
    f_rdata_i         : in  std_logic;                    -- pre-synchronized active-low flux

    -- '1' switches off the tolerance for a weak first sync byte (bit 0 of
    -- RD_CTRL of the diagnostic device): then a mark needs three sync bytes
    tol_off_i         : in  std_logic := '0';

    -- decoded ID (address-mark) field
    id_valid_o        : out std_logic := '0';             -- 1-cycle pulse at end of ID
    id_c_o            : out unsigned(7 downto 0) := (others => '0');
    id_h_o            : out unsigned(7 downto 0) := (others => '0');
    id_r_o            : out unsigned(7 downto 0) := (others => '0');
    id_n_o            : out unsigned(7 downto 0) := (others => '0');
    id_crc_ok_o       : out std_logic := '0';             -- valid at id_valid_o
    id_crc_stored_o   : out unsigned(15 downto 0) := (others => '0');

    -- decoded data field
    data_start_o      : out std_logic := '0';             -- pulse when DAM recognized
    data_deleted_o    : out std_logic := '0';             -- F8; valid from data_end_o to the next one
    data_byte_o       : out unsigned(7 downto 0) := (others => '0');
    data_byte_valid_o : out std_logic := '0';             -- pulse per payload byte
    data_end_o        : out std_logic := '0';             -- pulse after data CRC checked
    data_crc_ok_o     : out std_logic := '0';             -- valid at data_end_o

    -- status / diagnostics
    locked_o          : out std_logic := '0';             -- a sync train is qualified
    gap_error_o       : out std_logic := '0';             -- pulse on invalid gap class
    runt_o            : out std_logic := '0';             -- pulse per merged RDATA runt gap
    a1_candidate_o    : out std_logic := '0';             -- pulse per A1 candidate (classes L, M, L, M)
    a1_span_reject_o  : out std_logic := '0';             -- pulse when a candidate fails the span check
    a1_train_o        : out std_logic := '0';             -- pulse when a train of three qualifies
    mark_fe_o         : out std_logic := '0';             -- pulse: train of three followed by FE
    mark_dam_o        : out std_logic := '0';             -- pulse: train of three followed by FB/F8
    dam_unarmed_o     : out std_logic := '0';             -- pulse: such a data mark rejected by the grammar
    tol_hit_o         : out std_logic := '0';             -- pulse: a mark accepted on a train of two
    last_gap_o        : out unsigned(15 downto 0) := (others => '0');
    -- diagnostics: the running CRC; at id_valid_o and data_end_o the residue of
    -- the field (0 = good)
    crc_value_o       : out unsigned(15 downto 0) := (others => '0');
    -- diagnostics: the half-cell estimate of the quantiser, Q8.4
    est_o             : out unsigned(11 downto 0) := to_unsigned(C_QUANT_EST_NOM_Q, 12)
  );
end entity physical_1581_mfm_decoder;

architecture rtl of physical_1581_mfm_decoder is

  -- pipeline nets
  signal gap_valid   : std_logic;
  signal gap_len     : unsigned(15 downto 0);
  signal q_valid     : std_logic;
  signal q_class     : unsigned(1 downto 0);
  signal q_est       : unsigned(11 downto 0);
  signal bit_valid   : std_logic;
  signal bit_d       : std_logic;
  signal gtb_sync    : std_logic;
  signal byte_sync   : std_logic;
  signal byte_v      : std_logic;
  signal byte_d      : unsigned(7 downto 0);

  -- CRC engine
  signal crc_reset : std_logic := '0';
  signal crc_feed  : std_logic := '0';
  signal crc_byte  : unsigned(7 downto 0) := (others => '0');
  signal crc_ready : std_logic;
  signal crc_value : unsigned(15 downto 0);

  type state_t is (S_IDLE,
                   S_ID_C, S_ID_H, S_ID_R, S_ID_N, S_ID_CRC1, S_ID_CRC2, S_ID_CHECK,
                   S_DATA, S_DATA_CRC1, S_DATA_CRC2, S_DATA_CHECK);
  signal state     : state_t := S_IDLE;
  signal sync_cnt  : integer range 0 to 3 := 0;
  signal data_cnt  : integer range 0 to 2048 := 0;
  signal chk_cnt   : integer range 0 to 15 := 0;
  signal last_n    : unsigned(7 downto 0) := x"02";

  signal id_c_r, id_h_r, id_r_r, id_n_r : unsigned(7 downto 0) := (others => '0');
  signal crc_stored_r : unsigned(15 downto 0) := (others => '0');
  signal deleted_r    : std_logic := '0';
  signal data_armed   : std_logic := '0';
  -- Taken at the first A1 candidate of a train: a zero run (at least
  -- C_QUANT_SYNC_RUN = 16 short gaps in a row, two bytes 00) ended at most
  -- C_QUANT_SYNC_LAT = 6 gaps before it. Only a data mark needs it.
  signal data_preamble_ok : std_logic := '0';
  -- The same for a data mark on a train of two (weak first A1): the zero run
  -- ended C_QUANT_SYNC_LAT + 1 .. C_QUANT_SYNC_LAT + C_QUANT_A1_SPACING gaps
  -- before the first candidate of the pair (7 to 11).
  signal data_preamble2_ok : std_logic := '0';

  -- The tolerance for a weak first sync byte exists only with the production
  -- values of the sync generics.
  constant C_TOL : boolean := G_SYNC_GATE and not G_SYNC_PREAMBLE_GATE and
                              G_SYNC_SPAN_GATE and G_RECORD_SEQUENCE_GATE;
  -- A mark accepted on a train of two: the CRC gets the A1 of the weak sync
  -- byte first and the mark two clocks later (the CRC engine buffers one byte
  -- and takes the next one only while it shifts).
  signal crc_mark_pend : integer range 0 to 2 := 0;
  signal crc_mark_byte : unsigned(7 downto 0) := (others => '0');
  -- The open ID was accepted on a train of two. Such an ID is reported only
  -- with a good CRC; with a bad one there is no id_valid_o, and the arm of
  -- the data mark and N of the last ID stay as they were.
  signal tol_id : std_logic := '0';

  -- Sync qualification. short_run and run_age find the zero run in front of a
  -- train (data_preamble_ok, data_preamble2_ok), sync_gap_age gives the
  -- spacing of the A1 candidates.
  signal field_active : std_logic;
  signal short_run    : integer range 0 to 255 := 0;  -- consecutive short-class gaps
  -- gaps since the last run of at least C_QUANT_SYNC_RUN short gaps ended;
  -- saturates at 15, which means "no zero run" (C_QUANT_SYNC_LAT < 15)
  signal run_age      : integer range 0 to 15 := 15;
  -- gaps since the previous A1 candidate; 15 = none
  signal sync_gap_age : integer range 0 to 15 := 15;
  -- raw lengths of the last four gaps, for the span check of an A1 candidate
  signal a1_gap_0, a1_gap_1, a1_gap_2, a1_gap_3 : integer range 0 to 65535 := 0;
  signal a1_span_ok : std_logic := '0';

  -- N -> payload length in bytes
  function data_len(n : unsigned(7 downto 0)) return integer is
  begin
    case to_integer(n) is
      when 0      => return 128;
      when 1      => return 256;
      when 2      => return 512;
      when 3      => return 1024;
      when 4      => return 2048;
      when others => return 512;
    end case;
  end function;

begin

  ------------------------------------------------------------------------------
  -- read pipeline: RDATA -> gaps -> quantise -> gaps_to_bits -> bits_to_bytes
  ------------------------------------------------------------------------------
  i_gaps : entity work.physical_1581_mfm_gaps
    port map (clk_i => clk_i, rst_i => rst_i, f_rdata_i => f_rdata_i,
              gap_valid_o => gap_valid, gap_len_o => gap_len,
              runt_o => runt_o);

  i_quant : entity work.physical_1581_mfm_quantise
    generic map (G_TOL_ACQ_SHR    => G_QUANT_TOL_ACQ_SHR,
                 G_HUNT_ADAPT_ALL => G_QUANT_HUNT_ADAPT_ALL)
    port map (clk_i => clk_i, rst_i => rst_i, field_i => field_active,
              gap_valid_i => gap_valid, gap_len_i => gap_len,
              gap_valid_o => q_valid, gap_class_o => q_class,
              est_o => q_est);

  est_o <= q_est;

  -- Span check: the four gaps of a real A1 candidate add up to 14 half-cells
  -- (4 + 3 + 4 + 3). Peak shift moves single edges, but what one gap loses the
  -- next one gains, so the sum stays. We accept 14 estimates +/- est/2, rounded
  -- to cycles. Splice junk like 446 + 344 + 446 + 344 = 1580 fails.
  process (all)
    variable actual_v, expected_v, tol_v : integer;
  begin
    actual_v   := a1_gap_0 + a1_gap_1 + a1_gap_2 + a1_gap_3;
    expected_v := (to_integer(q_est) * C_QUANT_A1_CELLS + 8) / 16;
    tol_v      := (to_integer(q_est) + (16 * (2**C_QUANT_A1_SPAN_TOL_SHR)) - 1)
                  / (16 * (2**C_QUANT_A1_SPAN_TOL_SHR));
    if abs(actual_v - expected_v) <= tol_v then
      a1_span_ok <= '1';
    else
      a1_span_ok <= '0';
    end if;
  end process;

  i_g2b : entity work.physical_1581_mfm_gaps_to_bits
    port map (clk_i => clk_i, rst_i => rst_i,
              gap_valid_i => q_valid, gap_class_i => q_class,
              bit_valid_o => bit_valid, bit_o => bit_d, sync_o => gtb_sync);

  i_b2b : entity work.physical_1581_mfm_bits_to_bytes
    port map (clk_i => clk_i, rst_i => rst_i,
              sync_i => gtb_sync, bit_i => bit_d, bit_valid_i => bit_valid,
              sync_o => byte_sync, byte_o => byte_d, byte_valid_o => byte_v);

  i_crc : entity work.physical_1581_crc
    port map (clk_i => clk_i, crc_byte_i => crc_byte, crc_feed_i => crc_feed,
              crc_reset_i => crc_reset, crc_ready_o => crc_ready, crc_value_o => crc_value);

  -- diagnostics
  crc_value_o <= crc_value;

  -- Inside a field. Only the bench variants care: with the production generics
  -- the quantiser ignores field_i.
  field_active <= '1' when state /= S_IDLE or
                    ((not G_SYNC_GATE or G_SYNC_PREAMBLE_GATE) and sync_cnt /= 0) or
                    (G_SYNC_GATE and not G_SYNC_PREAMBLE_GATE and sync_cnt = 3)
                  else '0';

  ------------------------------------------------------------------------------
  -- field FSM
  ------------------------------------------------------------------------------
  process (clk_i)
  begin
    if rising_edge(clk_i) then
      -- default: deassert one-cycle strobes
      crc_reset         <= '0';
      crc_feed          <= '0';
      id_valid_o        <= '0';
      data_start_o      <= '0';
      data_byte_valid_o <= '0';
      data_end_o        <= '0';
      gap_error_o       <= '0';
      a1_candidate_o    <= '0';
      a1_span_reject_o  <= '0';
      a1_train_o        <= '0';
      mark_fe_o         <= '0';
      mark_dam_o        <= '0';
      dam_unarmed_o     <= '0';
      tol_hit_o         <= '0';

      if rst_i = '1' then
        state     <= S_IDLE;
        sync_cnt  <= 0;
        locked_o  <= '0';
        last_n    <= x"02";
        chk_cnt   <= 0;
        short_run <= 0;
        run_age   <= 15;                -- no zero run yet
        sync_gap_age <= 15;
        a1_gap_0 <= 0; a1_gap_1 <= 0; a1_gap_2 <= 0; a1_gap_3 <= 0;
        data_armed <= '0';
        data_preamble_ok <= '0';
        data_preamble2_ok <= '0';
        crc_mark_pend <= 0;
        tol_id <= '0';
      else
        -- the mark of a train of two, two clocks after its stand-in A1
        if crc_mark_pend /= 0 then
          if crc_mark_pend = 1 then
            crc_feed <= '1'; crc_byte <= crc_mark_byte;
          end if;
          crc_mark_pend <= crc_mark_pend - 1;
        end if;

        -- Every gap: keep its raw length for the span check and count the runs
        -- of short gaps (zero run). An invalid gap loses lock and drops a field.
        if q_valid = '1' then
          last_gap_o <= gap_len;
          a1_gap_3 <= a1_gap_2;
          a1_gap_2 <= a1_gap_1;
          a1_gap_1 <= a1_gap_0;
          a1_gap_0 <= to_integer(gap_len);
          if sync_gap_age < 15 then
            sync_gap_age <= sync_gap_age + 1;
          end if;
          if q_class = "11" then
            gap_error_o <= '1';
            locked_o    <= '0';
            state       <= S_IDLE;
            sync_cnt    <= 0;
            short_run   <= 0;
            run_age     <= 15;          -- loss of lock: no zero run
            sync_gap_age <= 15;
            data_preamble_ok <= '0';
            data_preamble2_ok <= '0';
          elsif q_class = "00" then
            if short_run >= C_QUANT_SYNC_RUN - 1 then
              run_age <= 0;             -- zero run complete or continuing
            elsif run_age < 15 then
              run_age <= run_age + 1;
            end if;
            if short_run < 255 then
              short_run <= short_run + 1;
            end if;
          else                          -- medium/long: run over
            short_run <= 0;
            if run_age < 15 then
              run_age <= run_age + 1;
            end if;
          end if;
        end if;

        -- A1 candidates. Every member of a train feeds one A1 into the CRC, the
        -- first one also resets it. The first two branches are bench variants.
        -- In production a candidate with a bad span ends any train, the first
        -- candidate is provisional, one exactly 5 gaps later extends the train,
        -- and any other one starts a new train.
        -- Details: doc/developers/the-1581-book.md, section "Qualifying the sync mark"
        if gtb_sync = '1' then
          a1_candidate_o <= '1';
          if not G_SYNC_GATE then
            locked_o <= '1';
            if sync_cnt = 0 then
              crc_reset <= '1'; crc_feed <= '1'; crc_byte <= MARK_A1;
              sync_cnt <= 1;
              if run_age <= C_QUANT_SYNC_LAT then
                data_preamble_ok <= '1';
              else
                data_preamble_ok <= '0';
              end if;
            elsif sync_cnt < 3 then
              crc_feed <= '1'; crc_byte <= MARK_A1; sync_cnt <= sync_cnt + 1;
            end if;
          elsif G_SYNC_PREAMBLE_GATE then
            if field_active = '1' or run_age <= C_QUANT_SYNC_LAT then
              locked_o <= '1';
              if sync_cnt = 0 then
                crc_reset <= '1'; crc_feed <= '1'; crc_byte <= MARK_A1;
                sync_cnt <= 1;
                if run_age <= C_QUANT_SYNC_LAT then
                  data_preamble_ok <= '1';
                else
                  data_preamble_ok <= '0';
                end if;
              elsif sync_cnt < 3 then
                crc_feed <= '1'; crc_byte <= MARK_A1; sync_cnt <= sync_cnt + 1;
              end if;
            end if;
          else
            if G_SYNC_SPAN_GATE and a1_span_ok = '0' then
              -- Right classes, wrong span: no sync mark, and the end of any
              -- train in progress.
              sync_cnt <= 0;
              locked_o <= '0';
              sync_gap_age <= 15;
              a1_span_reject_o <= '1';
              data_preamble_ok <= '0';
              data_preamble2_ok <= '0';
            elsif sync_cnt = 0 then
              -- First candidate, provisional: prime the CRC, no lock yet.
              -- Remember whether a zero run came before it.
              crc_reset <= '1'; crc_feed <= '1'; crc_byte <= MARK_A1;
              sync_cnt <= 1;
              locked_o <= '0';
              sync_gap_age <= 0;
              if run_age <= C_QUANT_SYNC_LAT then
                data_preamble_ok <= '1';
              else
                data_preamble_ok <= '0';
              end if;
              if run_age > C_QUANT_SYNC_LAT and
                 run_age <= C_QUANT_SYNC_LAT + C_QUANT_A1_SPACING then
                data_preamble2_ok <= '1';
              else
                data_preamble2_ok <= '0';
              end if;
            elsif sync_gap_age = C_QUANT_A1_SPACING then
              if sync_cnt < 3 then
                crc_feed <= '1'; crc_byte <= MARK_A1;
                sync_cnt <= sync_cnt + 1;
                if sync_cnt = 2 then
                  locked_o <= '1';
                  a1_train_o <= '1';
                end if;
              end if;
              sync_gap_age <= 0;
            else
              -- Overlap or wrong spacing: restart at this candidate.
              crc_reset <= '1'; crc_feed <= '1'; crc_byte <= MARK_A1;
              sync_cnt <= 1;
              locked_o <= '0';
              sync_gap_age <= 0;
              if run_age <= C_QUANT_SYNC_LAT then
                data_preamble_ok <= '1';
              else
                data_preamble_ok <= '0';
              end if;
              if run_age > C_QUANT_SYNC_LAT and
                 run_age <= C_QUANT_SYNC_LAT + C_QUANT_A1_SPACING then
                data_preamble2_ok <= '1';
              else
                data_preamble2_ok <= '0';
              end if;
            end if;
          end if;
          if not G_SYNC_GATE or G_SYNC_PREAMBLE_GATE then
            sync_gap_age <= 0;
          end if;
        end if;

        -- Bytes. A full train with FE always starts a new ID, also inside a
        -- field: legal data cannot contain three A1 with missing clocks, so a
        -- real ID wins over a false field that swallowed it.
        -- Details: doc/developers/the-1581-book.md, section "The record grammar"
        if byte_v = '1' then
          if sync_cnt = 3 and byte_d = MARK_FE then
            mark_fe_o <= '1';
          elsif sync_cnt = 3 and (byte_d = MARK_FB or byte_d = MARK_F8) then
            mark_dam_o <= '1';
            if G_RECORD_SEQUENCE_GATE and
               (state /= S_IDLE or data_armed = '0' or data_preamble_ok = '0') then
              dam_unarmed_o <= '1';
            end if;
          end if;

          if G_RECORD_SEQUENCE_GATE and sync_cnt = 3 and byte_d = MARK_FE and state /= S_IDLE then
            crc_feed <= '1'; crc_byte <= byte_d;
            state <= S_ID_C;
            sync_cnt <= 0;
            data_armed <= '0';
            data_preamble_ok <= '0';
            tol_id <= '0';
          else
           case state is
            when S_IDLE =>
              if sync_cnt = 3 then          -- this byte is the address mark
                crc_feed <= '1';
                crc_byte <= byte_d;
                case byte_d is
                  when MARK_FE =>
                    state <= S_ID_C;
                    data_armed <= '0';
                    data_preamble_ok <= '0';
                    tol_id <= '0';
                  when MARK_FB =>
                    if not G_RECORD_SEQUENCE_GATE or
                       (data_armed = '1' and data_preamble_ok = '1') then
                      deleted_r    <= '0';
                      data_start_o <= '1';
                      data_cnt     <= data_len(last_n);
                      state        <= S_DATA;
                      data_armed   <= '0';
                    else
                      dam_unarmed_o <= '1';
                    end if;
                    data_preamble_ok <= '0';
                  when MARK_F8 =>
                    if not G_RECORD_SEQUENCE_GATE or
                       (data_armed = '1' and data_preamble_ok = '1') then
                      deleted_r    <= '1';
                      data_start_o <= '1';
                      data_cnt     <= data_len(last_n);
                      state        <= S_DATA;
                      data_armed   <= '0';
                    else
                      dam_unarmed_o <= '1';
                    end if;
                    data_preamble_ok <= '0';
                  when others =>
                    data_preamble_ok <= '0'; -- unsupported mark: ignore
                end case;
              elsif C_TOL and tol_off_i = '0' and sync_cnt = 2 and
                    (byte_d = MARK_FE or
                     ((byte_d = MARK_FB or byte_d = MARK_F8) and
                      data_armed = '1' and data_preamble2_ok = '1')) then
                -- Train of two (weak first sync byte): this byte is the mark,
                -- and the CRC gets the missing A1 first. An ID on a pair is
                -- reported only with a good CRC (S_ID_CHECK). A data mark needs
                -- the arm and a zero run 7 to 11 gaps before the pair.
                -- Details: doc/developers/the-1581-book.md, section "One weak sync byte"
                crc_feed      <= '1';
                crc_byte      <= MARK_A1;
                crc_mark_pend <= 2;
                crc_mark_byte <= byte_d;
                tol_hit_o     <= '1';
                locked_o      <= '1';
                if byte_d = MARK_FE then
                  -- the arm of the data mark stays until the CRC verdict
                  state  <= S_ID_C;
                  tol_id <= '1';
                else
                  if byte_d = MARK_F8 then
                    deleted_r <= '1';
                  else
                    deleted_r <= '0';
                  end if;
                  data_start_o <= '1';
                  data_cnt     <= data_len(last_n);
                  state        <= S_DATA;
                  data_armed   <= '0';
                end if;
                data_preamble_ok  <= '0';
                data_preamble2_ok <= '0';
              end if;
              sync_cnt <= 0;

            when S_ID_C =>
              crc_feed <= '1'; crc_byte <= byte_d; id_c_r <= byte_d; state <= S_ID_H; sync_cnt <= 0;
            when S_ID_H =>
              crc_feed <= '1'; crc_byte <= byte_d; id_h_r <= byte_d; state <= S_ID_R; sync_cnt <= 0;
            when S_ID_R =>
              crc_feed <= '1'; crc_byte <= byte_d; id_r_r <= byte_d; state <= S_ID_N; sync_cnt <= 0;
            when S_ID_N =>
              crc_feed <= '1'; crc_byte <= byte_d; id_n_r <= byte_d;
              if tol_id = '0' then
                last_n <= byte_d;
              end if;
              state <= S_ID_CRC1; sync_cnt <= 0;
            when S_ID_CRC1 =>
              crc_feed <= '1'; crc_byte <= byte_d; crc_stored_r(15 downto 8) <= byte_d;
              state <= S_ID_CRC2; sync_cnt <= 0;
            when S_ID_CRC2 =>
              crc_feed <= '1'; crc_byte <= byte_d; crc_stored_r(7 downto 0) <= byte_d;
              state <= S_ID_CHECK; chk_cnt <= 12; sync_cnt <= 0;

            when S_DATA =>
              crc_feed          <= '1'; crc_byte <= byte_d;
              data_byte_o       <= byte_d;
              data_byte_valid_o <= '1';
              if data_cnt <= 1 then
                state <= S_DATA_CRC1;
              end if;
              data_cnt <= data_cnt - 1;
              sync_cnt <= 0;
            when S_DATA_CRC1 =>
              crc_feed <= '1'; crc_byte <= byte_d; state <= S_DATA_CRC2; sync_cnt <= 0;
            when S_DATA_CRC2 =>
              crc_feed <= '1'; crc_byte <= byte_d; state <= S_DATA_CHECK; chk_cnt <= 12; sync_cnt <= 0;

            when others =>
              sync_cnt <= 0;                -- CHECK states: ignore stray bytes
           end case;
          end if;
        end if;

        -- CRC settle + evaluate (counter guarantees the last fed byte is shifted)
        if state = S_ID_CHECK then
          if chk_cnt = 0 then
            if tol_id = '1' and crc_value /= x"0000" then
              null;                         -- train of two, bad CRC: not reported
            else
              id_c_o          <= id_c_r;
              id_h_o          <= id_h_r;
              id_r_o          <= id_r_r;
              id_n_o          <= id_n_r;
              id_crc_stored_o <= crc_stored_r;
              if crc_value = x"0000" then id_crc_ok_o <= '1'; else id_crc_ok_o <= '0'; end if;
              id_valid_o      <= '1';
              if G_RECORD_SEQUENCE_GATE and crc_value = x"0000" then
                data_armed <= '1';
              else
                data_armed <= '0';
              end if;
              if tol_id = '1' then
                last_n <= id_n_r;
              end if;
            end if;
            state           <= S_IDLE;
          else
            chk_cnt <= chk_cnt - 1;
          end if;
        elsif state = S_DATA_CHECK then
          if chk_cnt = 0 then
            data_deleted_o <= deleted_r;
            if crc_value = x"0000" then data_crc_ok_o <= '1'; else data_crc_ok_o <= '0'; end if;
            data_end_o     <= '1';
            state          <= S_IDLE;
          else
            chk_cnt <= chk_cnt - 1;
          end if;
        end if;

      end if;
    end if;
  end process;

end architecture rtl;
