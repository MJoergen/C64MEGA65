-------------------------------------------------------------------------------
-- tb_physical_1581_quantise_ab.vhd: A/B margin bench of the MFM read decoder
--
-- Eight complete decoders (real RTL: physical_1581_mfm_decoder and its four
-- stages) read the same flux, and each trial prints one verdict per decoder.
-- Only prod is shipped. The others are variants that we rejected (selected by
-- test generics), each with the reason why:
--
--   old      fixed windows with dead bands (ref_mfm_quantise_fixed.vhd):
--            fails under speed offsets, strong jitter and peak shift
--   r12      adaptive windows, every A1 candidate syncs: splice junk opens a
--            false data field
--   r13      a sync only after a zero run: misses the IDs of F011 disks
--   prod     production
--   tacq     window of est/4 while hunting: peak shift breaks the sync train
--   spanoff  no span check of a candidate: false A1 at the right spacing pass
--   seqoff   no record grammar: a perfect false data mark opens a field
--   toloff   production without the tolerance for a weak first sync byte
--
-- Each rejected variant has to keep failing the stress that ruled it out,
-- otherwise the stress has become too weak. Any CRC-approved decode with a
-- wrong content fails the bench, in every column.
-- Details: doc/developers/the-1581-book.md, section "Qualifying the sync mark"
-- Run: ../regression_1581/units.sh (three libraries in separate workdirs).
-- Result: "ALL ACCEPTANCE CRITERIA MET".
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.env.all;
use work.mfm_flux_gen_pkg.all;      -- crc16_update, MFM_A1_RAW, junk model

library q_new;
library q_old;

entity tb_physical_1581_quantise_ab is
end entity;

architecture sim of tb_physical_1581_quantise_ab is

  constant NAME_LEN : integer := 26;
  constant MAXT     : integer := 6144;   -- max flux transitions per record
  constant NDUT     : integer := 8;      -- 0=old 1=r12 2=r13 3=prod 4=tacq 5=spanoff 6=seqoff 7=toloff

  type int_arr  is array (natural range <>) of integer;
  type real_arr is array (natural range <>) of real;
  type byte_arr is array (0 to 511) of unsigned(7 downto 0);

  -- golden record identity (cylinder 61, an inner cylinder: strong peak shift)
  constant TC : unsigned(7 downto 0) := x"3D";
  constant TH : unsigned(7 downto 0) := x"00";
  constant TR : unsigned(7 downto 0) := x"07";
  constant TN : unsigned(7 downto 0) := x"02";

  -- golden payload (embeds mark-like values, as in the decoder tb)
  function pl(i : integer) return unsigned is
  begin
    case i is
      when  10    => return x"A1";
      when  20    => return x"FE";
      when  30    => return x"FB";
      when  40    => return x"F8";
      when others => return to_unsigned((i*13 + 7) mod 256, 8);
    end case;
  end function;

  signal clk     : std_logic := '0';
  signal rst     : std_logic := '1';
  signal f_rdata : std_logic := '1';
  signal cap_clr : std_logic := '1';
  signal in_junk : std_logic := '0';

  -- per-instance decoder outputs
  type u8xN   is array (0 to NDUT - 1) of unsigned(7 downto 0);
  type bytexN is array (0 to NDUT - 1) of byte_arr;
  type intxN  is array (0 to NDUT - 1) of integer;
  type timexN is array (0 to NDUT - 1) of time;

  signal d_id_valid, d_id_crc_ok, d_data_start, d_bytev, d_data_end,
         d_data_crc_ok, d_lock, d_gerr : std_logic_vector(0 to NDUT - 1);
  signal d_idc, d_idh, d_idr, d_idn, d_byte : u8xN;
  signal n_est : unsigned(11 downto 0);            -- production instance only

  -- per-instance captures
  signal c_id_seen, c_id_ok, c_saw_end, c_crc_ok : std_logic_vector(0 to NDUT - 1) := (others => '0');
  signal c_c, c_h, c_r, c_n : u8xN := (others => (others => '0'));
  signal c_cap : bytexN := (others => (others => (others => '0')));
  signal c_idx : intxN := (others => 0);
  signal n_est_min : integer := 4095;
  signal n_est_max : integer := 0;

  -- what the junk does to each decoder: gap errors and locks inside the junk,
  -- data_start pulses and the time of the first one
  signal m_jerr   : intxN := (others => 0);
  signal m_lockj  : std_logic_vector(0 to NDUT - 1) := (others => '0');
  signal m_ds_cnt : intxN := (others => 0);
  signal m_ds_t   : timexN := (others => 0 fs);

  -- quantiser probe instances (fed directly, no gaps stage)
  signal p_rst   : std_logic := '1';
  signal p_valid : std_logic := '0';
  signal p_len   : unsigned(15 downto 0) := (others => '0');
  signal p_cls_old, p_cls_t2, p_cls_t4 : unsigned(1 downto 0);

  -- results table
  type res_rec is record
    name    : string(1 to NAME_LEN);
    fam     : integer;   -- 0 can / 1 speed / 2 drift / 3 jit / 4 peak+combo
                         -- / 5 false DAM / 6 art / 7 splice / 8 junk / 9 F011
                         -- / 10 weak first sync byte
    ok      : boolean_vector(0 to NDUT - 1);   -- old/r12/r13/prod/tacq/spanoff/seqoff/toloff
    must_n  : boolean;
    emin    : integer;   -- production-side est excursion (integer cycles)
    emax    : integer;
  end record;
  type res_arr is array (0 to 63) of res_rec;

  function pad(s : string) return string is
    variable r : string(1 to NAME_LEN) := (others => ' ');
  begin
    r(1 to s'length) := s;
    return r;
  end function;

  function pf(b : boolean) return string is
  begin
    if b then return "PASS"; else return "fail"; end if;
  end function;

  function iname(k : integer) return string is
  begin
    case k is
      when 0      => return "old ";
      when 1      => return "r12 ";
      when 2      => return "r13 ";
      when 3      => return "prod";
      when 4      => return "tacq";
      when 5      => return "spanoff";
      when 6      => return "seqoff";
      when others => return "toloff";
    end case;
  end function;

begin

  clk <= not clk after 10 ns;   -- 50 MHz

  ---------------------------------------------------------------------------
  -- the eight decoders under test, same flux
  ---------------------------------------------------------------------------
  -- 0: fixed windows, no sync qualification
  dut_old : entity q_old.physical_1581_mfm_decoder
    generic map (G_SYNC_GATE => false, G_RECORD_SEQUENCE_GATE => false)
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(0), id_c_o => d_idc(0), id_h_o => d_idh(0),
      id_r_o => d_idr(0), id_n_o => d_idn(0), id_crc_ok_o => d_id_crc_ok(0),
      data_start_o => d_data_start(0), data_byte_o => d_byte(0),
      data_byte_valid_o => d_bytev(0), data_end_o => d_data_end(0),
      data_crc_ok_o => d_data_crc_ok(0),
      locked_o => d_lock(0), gap_error_o => d_gerr(0)
    );

  -- 1: adaptive windows, no sync qualification, adaptation on every gap
  dut_r12 : entity q_new.physical_1581_mfm_decoder
    generic map (G_SYNC_GATE => false, G_QUANT_HUNT_ADAPT_ALL => true,
                 G_RECORD_SEQUENCE_GATE => false)
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(1), id_c_o => d_idc(1), id_h_o => d_idh(1),
      id_r_o => d_idr(1), id_n_o => d_idn(1), id_crc_ok_o => d_id_crc_ok(1),
      data_start_o => d_data_start(1), data_byte_o => d_byte(1),
      data_byte_valid_o => d_bytev(1), data_end_o => d_data_end(1),
      data_crc_ok_o => d_data_crc_ok(1),
      locked_o => d_lock(1), gap_error_o => d_gerr(1)
    );

  -- 2: a sync only after a zero run, adaptation while hunting on short gaps only
  dut_r13 : entity q_new.physical_1581_mfm_decoder
    generic map (G_SYNC_PREAMBLE_GATE => true, G_QUANT_HUNT_ADAPT_ALL => false,
                 G_RECORD_SEQUENCE_GATE => false)
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(2), id_c_o => d_idc(2), id_h_o => d_idh(2),
      id_r_o => d_idr(2), id_n_o => d_idn(2), id_crc_ok_o => d_id_crc_ok(2),
      data_start_o => d_data_start(2), data_byte_o => d_byte(2),
      data_byte_valid_o => d_bytev(2), data_end_o => d_data_end(2),
      data_crc_ok_o => d_data_crc_ok(2),
      locked_o => d_lock(2), gap_error_o => d_gerr(2)
    );

  -- 3: production
  dut_new : entity q_new.physical_1581_mfm_decoder
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(3), id_c_o => d_idc(3), id_h_o => d_idh(3),
      id_r_o => d_idr(3), id_n_o => d_idn(3), id_crc_ok_o => d_id_crc_ok(3),
      data_start_o => d_data_start(3), data_byte_o => d_byte(3),
      data_byte_valid_o => d_bytev(3), data_end_o => d_data_end(3),
      data_crc_ok_o => d_data_crc_ok(3),
      locked_o => d_lock(3), gap_error_o => d_gerr(3),
      est_o => n_est
    );

  -- 4: window of est/4 while hunting, no sync qualification
  dut_tacq : entity q_new.physical_1581_mfm_decoder
    generic map (G_SYNC_GATE => false, G_QUANT_TOL_ACQ_SHR => 2,
                 G_QUANT_HUNT_ADAPT_ALL => false,
                 G_RECORD_SEQUENCE_GATE => false)
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(4), id_c_o => d_idc(4), id_h_o => d_idh(4),
      id_r_o => d_idr(4), id_n_o => d_idn(4), id_crc_ok_o => d_id_crc_ok(4),
      data_start_o => d_data_start(4), data_byte_o => d_byte(4),
      data_byte_valid_o => d_bytev(4), data_end_o => d_data_end(4),
      data_crc_ok_o => d_data_crc_ok(4),
      locked_o => d_lock(4), gap_error_o => d_gerr(4)
    );

  -- 5: production without the span check (spacing only)
  dut_spanoff : entity q_new.physical_1581_mfm_decoder
    generic map (G_SYNC_SPAN_GATE => false, G_RECORD_SEQUENCE_GATE => false)
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(5), id_c_o => d_idc(5), id_h_o => d_idh(5),
      id_r_o => d_idr(5), id_n_o => d_idn(5), id_crc_ok_o => d_id_crc_ok(5),
      data_start_o => d_data_start(5), data_byte_o => d_byte(5),
      data_byte_valid_o => d_bytev(5), data_end_o => d_data_end(5),
      data_crc_ok_o => d_data_crc_ok(5),
      locked_o => d_lock(5), gap_error_o => d_gerr(5)
    );

  -- 6: production without the record grammar
  dut_seqoff : entity q_new.physical_1581_mfm_decoder
    generic map (G_RECORD_SEQUENCE_GATE => false)
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata,
      id_valid_o => d_id_valid(6), id_c_o => d_idc(6), id_h_o => d_idh(6),
      id_r_o => d_idr(6), id_n_o => d_idn(6), id_crc_ok_o => d_id_crc_ok(6),
      data_start_o => d_data_start(6), data_byte_o => d_byte(6),
      data_byte_valid_o => d_bytev(6), data_end_o => d_data_end(6),
      data_crc_ok_o => d_data_crc_ok(6),
      locked_o => d_lock(6), gap_error_o => d_gerr(6)
    );

  -- 7: production without its tolerance for a weak first sync byte
  dut_toloff : entity q_new.physical_1581_mfm_decoder
    port map (
      clk_i => clk, rst_i => rst, f_rdata_i => f_rdata, tol_off_i => '1',
      id_valid_o => d_id_valid(7), id_c_o => d_idc(7), id_h_o => d_idh(7),
      id_r_o => d_idr(7), id_n_o => d_idn(7), id_crc_ok_o => d_id_crc_ok(7),
      data_start_o => d_data_start(7), data_byte_o => d_byte(7),
      data_byte_valid_o => d_bytev(7), data_end_o => d_data_end(7),
      data_crc_ok_o => d_data_crc_ok(7),
      locked_o => d_lock(7), gap_error_o => d_gerr(7)
    );

  ---------------------------------------------------------------------------
  -- quantiser probe instances (single-gap decision table)
  ---------------------------------------------------------------------------
  probe_old : entity q_old.physical_1581_mfm_quantise
    port map (clk_i => clk, rst_i => p_rst, gap_valid_i => p_valid,
              gap_len_i => p_len, gap_class_o => p_cls_old);

  probe_t2 : entity q_new.physical_1581_mfm_quantise   -- production: tol = est/2
    generic map (G_TOL_ACQ_SHR => 1, G_TOL_FIELD_SHR => 1)
    port map (clk_i => clk, rst_i => p_rst, gap_valid_i => p_valid,
              gap_len_i => p_len, gap_class_o => p_cls_t2);

  probe_t4 : entity q_new.physical_1581_mfm_quantise   -- rejected: tol = est/4
    generic map (G_TOL_ACQ_SHR => 2, G_TOL_FIELD_SHR => 2)
    port map (clk_i => clk, rst_i => p_rst, gap_valid_i => p_valid,
              gap_len_i => p_len, gap_class_o => p_cls_t4);

  ---------------------------------------------------------------------------
  -- capture, all instances
  ---------------------------------------------------------------------------
  cap_p : process (clk)
  begin
    if rising_edge(clk) then
      if cap_clr = '1' then
        c_id_seen <= (others => '0'); c_id_ok  <= (others => '0');
        c_saw_end <= (others => '0'); c_crc_ok <= (others => '0');
        c_idx     <= (others => 0);
        n_est_min <= 4095; n_est_max <= 0;
        m_jerr    <= (others => 0);
        m_lockj   <= (others => '0');
        m_ds_cnt  <= (others => 0);
        m_ds_t    <= (others => 0 fs);
      else
        for k in 0 to NDUT - 1 loop
          if d_data_start(k) = '1' then
            c_idx(k) <= 0;
          elsif d_bytev(k) = '1' then
            if c_idx(k) < 512 then
              c_cap(k)(c_idx(k)) <= d_byte(k);
            end if;
            if c_idx(k) < 4095 then
              c_idx(k) <= c_idx(k) + 1;
            end if;
          end if;
          if d_id_valid(k) = '1' then
            c_id_seen(k) <= '1';
            c_c(k) <= d_idc(k); c_h(k) <= d_idh(k);
            c_r(k) <= d_idr(k); c_n(k) <= d_idn(k);
            c_id_ok(k) <= d_id_crc_ok(k);
          end if;
          if d_data_end(k) = '1' then
            c_saw_end(k) <= '1';
            c_crc_ok(k)  <= d_data_crc_ok(k);
          end if;
          -- mechanism instrumentation
          if d_gerr(k) = '1' and in_junk = '1' then
            m_jerr(k) <= m_jerr(k) + 1;
          end if;
          if d_lock(k) = '1' and in_junk = '1' then
            m_lockj(k) <= '1';
          end if;
          if d_data_start(k) = '1' then
            if m_ds_cnt(k) = 0 then
              m_ds_t(k) <= now;
            end if;
            m_ds_cnt(k) <= m_ds_cnt(k) + 1;
          end if;
        end loop;
        if to_integer(n_est) < n_est_min then n_est_min <= to_integer(n_est); end if;
        if to_integer(n_est) > n_est_max then n_est_max <= to_integer(n_est); end if;
      end if;
    end if;
  end process;

  ---------------------------------------------------------------------------
  -- stimulus + evaluation
  ---------------------------------------------------------------------------
  stim : process
    -- golden record as flux-transition half-cell indices ---------------------
    variable tp          : int_arr(0 to MAXT - 1) := (others => 0);
    variable nt          : integer := 0;
    variable hc          : integer := 0;
    variable prev        : std_logic := '0';
    variable art_after_t : integer := -1;   -- artifact goes into the gap after this transition
    variable splice_t    : integer := -1;   -- speed step applies from this transition on
    variable wk_id_t     : integer := -1;   -- first transition of the ID's first A1
    variable wk_dat_t    : integer := -1;   -- first transition of the data field's first A1
    variable crcv        : unsigned(15 downto 0);

    -- rng
    variable seed1, seed2 : positive := 1;
    variable rnd          : real;

    -- results
    variable res   : res_arr;
    variable nres  : integer := 0;
    variable wins  : int_arr(0 to 10) := (others => 0);  -- production-over-old wins per family
    variable fails : integer := 0;
    variable tacq_peak_fails : integer := 0;

    type mode_t is (M_UNIFORM, M_DRIFT, M_SPLICE);

    procedure enc_byte(b : unsigned(7 downto 0)) is
      variable d, c : std_logic;
    begin
      for i in 7 downto 0 loop
        d := b(i);
        c := not (prev or d);
        if c = '1' then tp(nt) := hc; nt := nt + 1; end if;
        hc := hc + 1;
        if d = '1' then tp(nt) := hc; nt := nt + 1; end if;
        hc := hc + 1;
        prev := d;
      end loop;
    end procedure;

    procedure enc_a1 is
    begin
      for i in 15 downto 0 loop
        if MFM_A1_RAW(i) = '1' then tp(nt) := hc; nt := nt + 1; end if;
        hc := hc + 1;
      end loop;
      prev := '1';
    end procedure;

    -- Build one complete 512-byte record using an explicit formatter layout.
    -- Stock 1581 ROM (318045-02, $C3F8..$C51D): 32 x 4E + 12 x 00
    -- before the ID, 22 x 4E + 12 x 00 before data. MEGA65 F011
    -- auto-format (mega65-core a9158930 sdcardio.vhdl FDCAutoFormatTrack):
    -- no 00 bytes before IDs; data still has 12 x 00. Keeping these as
    -- separate vectors prevents formatter-specific acquisition rules.
    procedure build_record(lead_4e, id_zeros, id_data_4e, trailer_4e : natural;
                           prefix_zeros : natural := 0;
                           prefix_fake_dam : boolean := false;
                           prefix_armed_fake_dam : boolean := false;
                           armed_splice_before_data : boolean := false) is
    begin
      nt := 0; hc := 0; prev := '0';
      art_after_t := -1; splice_t := -1;
      for k in 1 to prefix_zeros loop enc_byte(x"00"); end loop;
      -- Some disks have two timing-perfect false A1 trains per revolution at
      -- their splices. Worst case: a complete A1 A1 A1 FB before any valid ID,
      -- then enough junk for a parser without the grammar to read the real
      -- record as a 512-byte data field. Production must ignore the unarmed
      -- DAM and find the real ID.
      if prefix_fake_dam then
        for k in 1 to 8 loop enc_byte(x"00"); end loop;
        enc_a1; enc_a1; enc_a1; enc_byte(x"FB");
        for k in 1 to 32 loop enc_byte(x"4E"); end loop;
      end if;
      -- Stronger recovery case: a CRC-valid decoy ID legitimately arms the
      -- following bogus DAM. Production must start that field, then let the
      -- real record's qualified FE preempt the unfinished 512-byte parse.
      if prefix_armed_fake_dam then
        for k in 1 to 8 loop enc_byte(x"00"); end loop;
        enc_a1; enc_a1; enc_a1; enc_byte(x"FE");
        enc_byte(TC); enc_byte(TH); enc_byte(TR); enc_byte(TN);
        crcv := x"FFFF";
        crcv := crc16_update(crcv, x"A1"); crcv := crc16_update(crcv, x"A1");
        crcv := crc16_update(crcv, x"A1"); crcv := crc16_update(crcv, x"FE");
        crcv := crc16_update(crcv, TC); crcv := crc16_update(crcv, TH);
        crcv := crc16_update(crcv, TR); crcv := crc16_update(crcv, TN);
        enc_byte(crcv(15 downto 8)); enc_byte(crcv(7 downto 0));
        for k in 1 to 8 loop enc_byte(x"4E"); end loop;
        for k in 1 to 8 loop enc_byte(x"00"); end loop;
        enc_a1; enc_a1; enc_a1; enc_byte(x"FB");
        for k in 1 to 32 loop enc_byte(x"4E"); end loop;
      end if;
      for k in 1 to lead_4e loop enc_byte(x"4E"); end loop;
      for k in 1 to id_zeros loop
        if k = 7 then art_after_t := nt - 1; end if;
        enc_byte(x"00");
      end loop;
      wk_id_t := nt;
      enc_a1; enc_a1; enc_a1;
      enc_byte(x"FE");
      enc_byte(TC); enc_byte(TH); enc_byte(TR); enc_byte(TN);
      crcv := x"FFFF";
      crcv := crc16_update(crcv, x"A1"); crcv := crc16_update(crcv, x"A1");
      crcv := crc16_update(crcv, x"A1"); crcv := crc16_update(crcv, x"FE");
      crcv := crc16_update(crcv, TC);    crcv := crc16_update(crcv, TH);
      crcv := crc16_update(crcv, TR);    crcv := crc16_update(crcv, TN);
      enc_byte(crcv(15 downto 8)); enc_byte(crcv(7 downto 0));
      -- The ID is valid and arms the data mark. Then a timing-perfect false
      -- A1 A1 A1 FB appears in gap 2, before the 12 x 00 of the real data
      -- field. It replaces part of gap 2, so the real DAM stays 38 bytes after
      -- the ID, inside the 43-byte search window of a WD1772. Production must
      -- ignore the false DAM (no zero run) and keep the arm for the real one.
      if armed_splice_before_data then
        for k in 1 to 8 loop enc_byte(x"4E"); end loop;
        enc_a1; enc_a1; enc_a1; enc_byte(x"FB");
        for k in 1 to id_data_4e - 12 loop enc_byte(x"4E"); end loop;
      else
        for k in 1 to id_data_4e loop enc_byte(x"4E"); end loop;
      end if;
      for k in 1 to 12 loop
        if k = 7 then splice_t := nt; end if;
        enc_byte(x"00");
      end loop;
      wk_dat_t := nt;
      enc_a1; enc_a1; enc_a1;
      enc_byte(x"FB");
      crcv := x"FFFF";
      crcv := crc16_update(crcv, x"A1"); crcv := crc16_update(crcv, x"A1");
      crcv := crc16_update(crcv, x"A1"); crcv := crc16_update(crcv, x"FB");
      for i in 0 to 511 loop
        enc_byte(pl(i));
        crcv := crc16_update(crcv, pl(i));
      end loop;
      enc_byte(crcv(15 downto 8)); enc_byte(crcv(7 downto 0));
      for k in 1 to trailer_4e loop enc_byte(x"4E"); end loop;
      report "record built: " & integer'image(nt) & " flux transitions, "
           & integer'image(hc) & " half-cells";
      assert nt < MAXT - 8 report "MAXT too small" severity failure;
    end procedure;

    -- probe a single gap through the three quantiser variants ---------------
    procedure probe_gap(gap : integer;
                        exp_old, exp_t2, exp_t4 : unsigned(1 downto 0)) is
    begin
      p_rst <= '1';                                  -- re-seed est to nominal
      wait until rising_edge(clk);
      wait until rising_edge(clk);
      p_rst <= '0';
      wait until rising_edge(clk);
      p_len   <= to_unsigned(gap, 16);
      p_valid <= '1';
      wait until rising_edge(clk);
      p_valid <= '0';
      wait until rising_edge(clk);
      wait until rising_edge(clk);
      report "PROBE gap=" & integer'image(gap)
           & "  old=" & to_string(p_cls_old)
           & "  est/4=" & to_string(p_cls_t4)
           & "  est/2=" & to_string(p_cls_t2) & " (production)";
      if p_cls_old /= exp_old or p_cls_t2 /= exp_t2 or p_cls_t4 /= exp_t4 then
        report "FAIL: probe gap=" & integer'image(gap) & " classification mismatch"
          severity error;
        fails := fails + 1;
      end if;
    end procedure;

    -- one A/B trial ----------------------------------------------------------
    procedure run_trial(
      name         : string;
      fam          : integer;
      mode         : mode_t;
      sp0          : real;
      sp1          : real;
      jit          : integer;
      pshift       : integer;
      artifact     : boolean;
      must_new     : boolean;
      seed         : integer;
      junk         : integer := -1;      -- <0 none; 100+s rand; 200+s chain; 300+s spaced
      exp_r12_fail : boolean := false;   -- junk-chain: r12 MUST fail (regression proof)
      exp_seqoff_fail : boolean := false; -- timing-valid unsolicited DAM: 0ab9f92 MUST fail
      weak         : integer := 0        -- 1: first A1 of the ID weak, 2: of the data field
    ) is
      variable t   : real_arr(0 to MAXT - 1);
      variable sh  : real_arr(0 to MAXT - 1);
      variable ti  : int_arr(0 to MAXT);
      variable g, gb, ga, sfac : real;
      variable ne  : integer;
      variable okv : boolean_vector(0 to NDUT - 1);
      variable pm  : boolean;
      variable jarr   : junk_arr_t;
      variable rec_t0 : time;
    begin
      seed1 := 1000 + seed;
      seed2 := 77;

      -- 1) speed / drift / splice model (instantaneous speed scales each gap)
      t(0) := 0.0;
      for j in 1 to nt - 1 loop
        g := real(tp(j) - tp(j - 1)) * 100.0;
        case mode is
          when M_UNIFORM => sfac := sp0;
          when M_DRIFT   => sfac := sp0 + (sp1 - sp0) * real(j) / real(nt - 1);
          when M_SPLICE  =>
            if j >= splice_t then sfac := sp1; else sfac := sp0; end if;
        end case;
        t(j) := t(j - 1) + g * sfac;
      end loop;

      -- 2) peak shift: each interior transition moves S toward its longer
      --    neighboring gap (ISI pushes crowded transitions apart)
      sh(0)      := t(0);
      sh(nt - 1) := t(nt - 1);
      for j in 1 to nt - 2 loop
        gb := t(j) - t(j - 1);
        ga := t(j + 1) - t(j);
        if gb > ga + 0.5 then
          sh(j) := t(j) - real(pshift);
        elsif ga > gb + 0.5 then
          sh(j) := t(j) + real(pshift);
        else
          sh(j) := t(j);
        end if;
      end loop;

      -- 2b) a weak first sync byte: its five transitions displaced like
      --     A1_WEAK (+470, -650, +100, -100, -500 ns), in cycles
      if weak /= 0 then
        if weak = 1 then ne := wk_id_t; else ne := wk_dat_t; end if;
        sh(ne)     := sh(ne)     + 23.5;
        sh(ne + 1) := sh(ne + 1) - 32.5;
        sh(ne + 2) := sh(ne + 2) + 5.0;
        sh(ne + 3) := sh(ne + 3) - 5.0;
        sh(ne + 4) := sh(ne + 4) - 25.0;
      end if;

      -- 3) independent per-edge jitter
      if jit > 0 then
        for j in 0 to nt - 1 loop
          uniform(seed1, seed2, rnd);
          sh(j) := sh(j) + (rnd * 2.0 - 1.0) * real(jit);
        end loop;
      end if;

      -- 4) 126-cycle artifact + integer quantization
      ne := 0;
      for j in 0 to nt - 1 loop
        ti(ne) := integer(round(sh(j)));
        ne := ne + 1;
        if artifact and j = art_after_t then
          ti(ne) := integer(round(sh(j))) + 126;
          ne := ne + 1;
        end if;
      end loop;
      for j in 1 to ne - 1 loop
        assert ti(j) - ti(j - 1) >= 40
          report "generator error: gap " & integer'image(ti(j) - ti(j-1)) & " below emission floor"
          severity failure;
      end loop;

      -- 5) reset all decoders, clear captures
      f_rdata <= '1';
      cap_clr <= '1';
      rst     <= '1';
      for k in 1 to 8 loop wait until rising_edge(clk); end loop;
      rst     <= '0';
      cap_clr <= '0';
      for k in 1 to 8 loop wait until rising_edge(clk); end loop;

      -- 5b) splice junk before the record, emitted as raw gaps; its last
      --     entry is closed by the first transition of the record
      if junk >= 300 then
        jarr := junk_splice_spaced(junk - 300);
      elsif junk >= 200 then
        jarr := junk_splice_chain(junk - 200);
      elsif junk >= 100 then
        jarr := junk_splice_rand(junk - 100);
      end if;
      if junk >= 0 then
        in_junk <= '1';
        for k in 0 to jarr.cnt - 1 loop
          f_rdata <= '0';
          wait for 200 ns;
          f_rdata <= '1';
          wait for jarr.g(k) * 20 ns - 200 ns;
        end loop;
        in_junk <= '0';
      end if;
      rec_t0 := now;

      -- 6) emit the flux (200 ns low pulse per transition)
      for j in 0 to ne - 1 loop
        if j > 0 then
          wait for (ti(j) - ti(j - 1)) * 20 ns - 200 ns;
        end if;
        f_rdata <= '0';
        wait for 200 ns;
        f_rdata <= '1';
      end loop;
      wait for 400 us;   -- settle: let the last data field complete

      -- 7) evaluate every instance. Success = ID byte-exact + CRC, data CRC
      --    + payload exact. SILENT-CORRUPTION GUARD per instance: a
      --    CRC-approved decode with wrong content is FATAL.
      for k in 0 to NDUT - 1 loop
        pm := (c_idx(k) = 512);
        if pm then
          for i in 0 to 511 loop
            if c_cap(k)(i) /= pl(i) then pm := false; end if;
          end loop;
        end if;
        okv(k) := (c_id_seen(k) = '1' and c_id_ok(k) = '1' and c_c(k) = TC and
                   c_h(k) = TH and c_r(k) = TR and c_n(k) = TN and
                   c_saw_end(k) = '1' and c_crc_ok(k) = '1' and pm);
        if c_id_seen(k) = '1' and c_id_ok(k) = '1' then
          assert (c_c(k) = TC and c_h(k) = TH and c_r(k) = TR and c_n(k) = TN)
            report "SILENT ID CORRUPTION (" & iname(k) & ") in trial " & name
            severity failure;
        end if;
        if c_saw_end(k) = '1' and c_crc_ok(k) = '1' then
          assert pm
            report "SILENT PAYLOAD CORRUPTION (" & iname(k) & ") in trial " & name
            severity failure;
        end if;
      end loop;
      -- junk trials: mechanism evidence + expectations
      if junk >= 0 then
        for k in 0 to NDUT - 1 loop
          report "MECH " & pad(name) & " " & iname(k)
               & ": junk_gap_errors=" & integer'image(m_jerr(k))
               & " junk_lock=" & std_logic'image(m_lockj(k))
               & " data_start_cnt=" & integer'image(m_ds_cnt(k))
               & " first_data_start=" & time'image(m_ds_t(k))
               & " (record starts " & time'image(rec_t0) & ")";
        end loop;
        if not okv(0) then
          report "FAIL: junk trial " & name & " broke the OLD decoder (model too aggressive)"
            severity error;
          fails := fails + 1;
        end if;
        if not okv(3) then
          report "FAIL: junk trial " & name & " broke the production decoder"
            severity error;
          fails := fails + 1;
        end if;
        if fam = 8 and not okv(2) then
          report "FAIL: stock-layout junk trial " & name
               & " broke the round-13 reference decoder" severity error;
          fails := fails + 1;
        end if;
        if exp_r12_fail then
          if okv(1) then
            report "FAIL: JUNK MODEL TOO TAME in " & name
                 & " -- the round-12 decoder did not fail" severity error;
            fails := fails + 1;
          else
            -- confirm the mechanism: r12 opened a data field during/right
            -- after the junk, before the record's real FB mark (which sits
            -- 68 byte times = ~2.2 ms into the record) could have produced one
            if m_ds_cnt(1) = 0 or m_ds_t(1) > rec_t0 + 1 ms then
              report "FAIL: r12 failed " & name
                   & " but WITHOUT the bogus-data-field signature (mechanism?)"
                severity error;
              fails := fails + 1;
            else
              report "CONFIRMED (" & pad(name) & "): r12 false-A1 chain opened a bogus"
                   & " data field in the splice junk at " & time'image(m_ds_t(1))
                   & " and consumed the record";
            end if;
          end if;
        end if;
        if junk >= 300 then
          if okv(5) then
            report "FAIL: SPACING-ONLY CONTROL TOO STRONG in " & name
                 & " -- commit-3803152 behavior did not fail" severity error;
            fails := fails + 1;
          elsif m_ds_cnt(5) = 0 or m_ds_t(5) > rec_t0 + 1 ms then
            report "FAIL: spacing-only control failed " & name
                 & " without the bogus-data-field signature" severity error;
            fails := fails + 1;
          else
            report "CONFIRMED (" & pad(name) & "): commit-3803152 spacing-only"
                 & " qualification opened a bogus data field at "
                 & time'image(m_ds_t(5));
          end if;
        end if;
      end if;
      if exp_seqoff_fail then
        if not okv(3) then
          report "FAIL: record-sequenced production did not recover after unsolicited DAM"
            severity error;
          fails := fails + 1;
        end if;
        if okv(6) then
          report "FAIL: 0ab9f92 control survived timing-valid unsolicited DAM"
            severity error;
          fails := fails + 1;
        elsif m_ds_cnt(6) = 0 then
          report "FAIL: 0ab9f92 control failed without opening the bogus data field"
            severity error;
          fails := fails + 1;
        else
          report "CONFIRMED: 0ab9f92 opened an unsolicited timing-valid DAM;"
               & " record-sequenced production ignored it and decoded the real record";
        end if;
      end if;

      res(nres) := (name => pad(name), fam => fam, ok => okv,
                    must_n => must_new, emin => n_est_min / 16,
                    emax => (n_est_max + 15) / 16);
      nres := nres + 1;
      if okv(3) and not okv(0) then
        wins(fam) := wins(fam) + 1;
      end if;
      if weak /= 0 then
        if not okv(3) then
          report "FAIL: weak-sync trial " & name & " not decoded by production" severity error;
          fails := fails + 1;
        end if;
        if okv(7) then
          report "FAIL: weak-sync trial " & name & " decoded without the tolerance"
               & " (the vector does not exercise it)" severity error;
          fails := fails + 1;
        end if;
        -- the rejected variants have no tolerance: a tolerance that leaks
        -- into one of them shows here
        for k in 0 to 6 loop
          if k /= 3 and okv(k) then
            report "FAIL: weak-sync trial " & name & " decoded by the historical column "
                 & iname(k) & " (the tolerance leaks out of the production generics)" severity error;
            fails := fails + 1;
          end if;
        end loop;
      end if;
      report "TRIAL " & pad(name) & " old=" & pf(okv(0)) & " r12=" & pf(okv(1))
           & " r13=" & pf(okv(2)) & " prod=" & pf(okv(3)) & " tacq=" & pf(okv(4))
           & " spanoff=" & pf(okv(5)) & " seqoff=" & pf(okv(6)) & " toloff=" & pf(okv(7))
           & "  est=[" & integer'image(n_est_min / 16) & ".." & integer'image((n_est_max + 15) / 16) & "]";
    end procedure;

  begin
    ---------------------------------------------------------------------
    -- Build the stock 1581-ROM record first. The exact ROM uses 32 lead-in
    -- 4E bytes and 22 ID/data-gap 4E bytes. Eight trailing bytes are enough
    -- for this finite test vector after the completed data CRC.
    ---------------------------------------------------------------------
    build_record(32, 12, 22, 8);
    assert art_after_t > 0 and splice_t > 0 severity failure;

    rst <= '1';
    wait for 200 ns;

    ---------------------------------------------------------------------
    -- PHASE 0: single gaps through the fixed windows, est/4 and est/2, each
    -- with est = 100.0. Shows why the production window is est/2
    -- (C_QUANT_TOL_SHR = 1): est/4 rejects the same gaps as the dead bands
    -- of the fixed windows (241..257, 343..354), and those are the gaps that
    -- peak shift produces on the inner cylinders.
    ---------------------------------------------------------------------
    report "==== PHASE 0: single-gap probes (est seeded 100.0) ====";
    probe_gap(200, "00", "00", "00");   -- nominal short
    probe_gap(300, "01", "01", "01");   -- nominal medium
    probe_gap(400, "10", "10", "10");   -- nominal long
    probe_gap(248, "11", "00", "11");   -- old dead-band 241..257 -> new: short
    probe_gap(250, "11", "01", "11");   -- midpoint: new snaps to medium
    probe_gap(252, "11", "01", "11");   -- old dead-band -> new: medium
    probe_gap(344, "11", "01", "11");   -- old dead-band 343..354 -> new: medium
    probe_gap(352, "11", "10", "11");   -- old dead-band -> new: long
    probe_gap(126, "11", "11", "11");   -- the measured artifact gap: loud everywhere
    probe_gap(448, "11", "10", "11");   -- past the old long window -> new: long
    probe_gap(460, "11", "11", "11");   -- beyond 4.5*est: loud everywhere
    probe_gap(148, "11", "11", "11");   -- below 1.5*est: loud everywhere

    ---------------------------------------------------------------------
    -- PHASE 1a: the layout of the MEGA65 F011 auto-format, first, so that a
    -- regression there fails quickly. Its IDs have NO 00 preamble: the first
    -- ID follows the four zero bytes of the track info block and one 4E, the
    -- others follow 24 x 4E. Data fields have 12 x 00.
    ---------------------------------------------------------------------
    report "==== PHASE 1a: F011 auto-format compatibility ====";
    build_record(1, 0, 23, 8, prefix_zeros => 4);
    run_trial("F011 first ID", 9, M_UNIFORM, 1.000, 1.000, 0, 0, false, true, 46);
    assert c_id_seen(2) = '0'
      report "round-13 reference no longer reproduces the F011 zero-ID regression"
      severity failure;
    assert c_id_seen(3) = '1' and c_id_ok(3) = '1'
      report "production decoder rejected the F011 ID field without a 00 preamble"
      severity failure;
    run_trial("F011 first S20 +3%", 9, M_UNIFORM, 1.030, 1.030, 0, 20, false, true, 48);
    run_trial("F011 first S20 -3%", 9, M_UNIFORM, 0.970, 0.970, 0, 20, false, true, 49);
    build_record(24, 0, 23, 8);
    run_trial("F011 subsequent ID", 9, M_UNIFORM, 1.000, 1.000, 0, 0, false, true, 47);
    run_trial("F011 later S20 +3%", 9, M_UNIFORM, 1.030, 1.030, 0, 20, false, true, 50);
    run_trial("F011 later S20 -3%", 9, M_UNIFORM, 0.970, 0.970, 0, 20, false, true, 51);
    run_trial("F011 + junk chain",   9, M_UNIFORM, 1.000, 1.000, 0, 0, false, true, 47,
              junk => 204, exp_r12_fail => true);

    -- A timing-perfect A1 A1 A1 FB before a stock record. Sync timing cannot
    -- reject it, the record grammar has to (and seqoff has to fail).
    build_record(32, 12, 22, 8, prefix_fake_dam => true);
    run_trial("valid unsolicited DAM", 5, M_UNIFORM, 1.000, 1.000, 0, 0,
              false, true, 53, exp_seqoff_fail => true);
    build_record(32, 12, 22, 8, prefix_armed_fake_dam => true);
    run_trial("armed bogus DAM recovery", 5, M_UNIFORM, 1.000, 1.000, 0, 0,
              false, true, 54, exp_seqoff_fail => true);
    build_record(32, 12, 22, 8, armed_splice_before_data => true);
    run_trial("armed splice before data", 5, M_UNIFORM, 1.000, 1.000, 0, 0,
              false, true, 55);
    assert res(nres - 1).ok(3)
      report "production consumed an armed splice DAM before the real Gap-2 field"
      severity failure;

    -- Back to the stock-ROM layout for the rest of the trials.
    build_record(32, 12, 22, 8);

    ---------------------------------------------------------------------
    -- PHASE 1: A/B decoder trials. Rows marked (disc) go beyond what a
    -- drive does and separate the variants; production may fail the rows
    -- with must = false. Jitter moves every edge, so a gap sees up to twice
    -- the amplitude. Peak shift moves every transition by S cycles toward
    -- its longer neighbor gap. "artifact 126" is a stable extra edge in the
    -- middle of a gap, as a real test disk had it (GAP_MIN = 0x007E).
    ---------------------------------------------------------------------
    report "==== PHASE 1: A/B decoder trials ====";
    --         name                fam mode       sp0    sp1    jit ps  art   must  seed
    run_trial("canonical",          0, M_UNIFORM, 1.000, 1.000,  0,  0, false, true,  1);
    assert c_id_seen(2) = '1' and c_id_ok(2) = '1' and
           c_saw_end(2) = '1' and c_crc_ok(2) = '1'
      report "round-13 reference failed the canonical stock-1581 record"
      severity failure;

    run_trial("speed +1.5%",        1, M_UNIFORM, 1.015, 1.015,  0,  0, false, true,  2);
    run_trial("speed -1.5%",        1, M_UNIFORM, 0.985, 0.985,  0,  0, false, true,  3);
    run_trial("speed +3%",          1, M_UNIFORM, 1.030, 1.030,  0,  0, false, true,  4);
    run_trial("speed -3%",          1, M_UNIFORM, 0.970, 0.970,  0,  0, false, true,  5);
    run_trial("speed +5%",          1, M_UNIFORM, 1.050, 1.050,  0,  0, false, true,  6);
    run_trial("speed -5%",          1, M_UNIFORM, 0.950, 0.950,  0,  0, false, true,  7);
    run_trial("speed +8%",          1, M_UNIFORM, 1.080, 1.080,  0,  0, false, true,  8);
    run_trial("speed -8%",          1, M_UNIFORM, 0.920, 0.920,  0,  0, false, true,  9);
    run_trial("speed +12% (disc)",  1, M_UNIFORM, 1.120, 1.120,  0,  0, false, true, 10);
    run_trial("speed -12% (disc)",  1, M_UNIFORM, 0.880, 0.880,  0,  0, false, true, 11);

    run_trial("drift 0..+2%",       2, M_DRIFT,   1.000, 1.020,  0,  0, false, true, 12);
    run_trial("drift 0..-2%",       2, M_DRIFT,   1.000, 0.980,  0,  0, false, true, 13);
    run_trial("drift 0..+12% (disc)", 2, M_DRIFT, 1.000, 1.120,  0,  0, false, true, 14);
    run_trial("drift 0..-12% (disc)", 2, M_DRIFT, 1.000, 0.880,  0,  0, false, true, 15);

    run_trial("jitter +/-8 s1",     3, M_UNIFORM, 1.000, 1.000,  8,  0, false, true, 16);
    run_trial("jitter +/-8 s2",     3, M_UNIFORM, 1.000, 1.000,  8,  0, false, true, 17);
    run_trial("jitter +/-8 s3",     3, M_UNIFORM, 1.000, 1.000,  8,  0, false, true, 18);
    run_trial("jitter +/-12 s1",    3, M_UNIFORM, 1.000, 1.000, 12,  0, false, true, 19);
    run_trial("jitter +/-12 s2",    3, M_UNIFORM, 1.000, 1.000, 12,  0, false, true, 20);
    run_trial("jitter +/-12 s3",    3, M_UNIFORM, 1.000, 1.000, 12,  0, false, true, 21);
    run_trial("jitter +/-22 s1 (disc)", 3, M_UNIFORM, 1.000, 1.000, 22, 0, false, false, 22);
    run_trial("jitter +/-22 s2 (disc)", 3, M_UNIFORM, 1.000, 1.000, 22, 0, false, false, 23);
    run_trial("jitter +/-22 s3 (disc)", 3, M_UNIFORM, 1.000, 1.000, 22, 0, false, false, 24);
    run_trial("jitter +/-24 s1 (disc)", 3, M_UNIFORM, 1.000, 1.000, 24, 0, false, false, 25);
    run_trial("jitter +/-24 s2 (disc)", 3, M_UNIFORM, 1.000, 1.000, 24, 0, false, false, 26);
    run_trial("jitter +/-24 s3 (disc)", 3, M_UNIFORM, 1.000, 1.000, 24, 0, false, false, 27);

    run_trial("peak S=10",          4, M_UNIFORM, 1.000, 1.000,  0, 10, false, true, 28);
    run_trial("peak S=15",          4, M_UNIFORM, 1.000, 1.000,  0, 15, false, true, 29);
    run_trial("peak S=20",          4, M_UNIFORM, 1.000, 1.000,  0, 20, false, true, 30);
    run_trial("peak S=22 (disc)",   4, M_UNIFORM, 1.000, 1.000,  0, 22, false, false, 31);
    run_trial("peak S=24 (cliff)",  4, M_UNIFORM, 1.000, 1.000,  0, 24, false, false, 32);

    -- Peak shift at a speed offset, as on the inner cylinders (60 and up).
    -- Counted in the peak family: peak shift up to 20 alone stays inside the
    -- fixed windows, only together with a speed offset it hits a dead band.
    run_trial("combo S20 +3% (disc)", 4, M_UNIFORM, 1.030, 1.030, 0, 20, false, true, 33);
    run_trial("combo S20 -3% (disc)", 4, M_UNIFORM, 0.970, 0.970, 0, 20, false, true, 34);
    run_trial("combo S15 +5% (disc)", 4, M_UNIFORM, 1.050, 1.050, 0, 15, false, true, 35);

    run_trial("artifact 126",       6, M_UNIFORM, 1.000, 1.000,  0,  0, true,  true, 36);
    run_trial("artifact 126 +3%",   6, M_UNIFORM, 1.030, 1.030,  0,  0, true,  true, 37);

    run_trial("splice +2.5% step",  7, M_SPLICE,  1.000, 1.025,  0,  0, false, true, 38);

    -- a weak first sync byte (family 10, GitHub issue #257)
    run_trial("weak 1st A1 of ID",  10, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 56, weak => 1);
    run_trial("weak 1st A1 of data", 10, M_UNIFORM, 1.000, 1.000, 0,  0, false, true, 57, weak => 2);
    run_trial("weak 1st A1 ID S15", 10, M_UNIFORM, 1.000, 1.000,  0, 15, false, true, 58, weak => 1);

    ---------------------------------------------------------------------
    -- PHASE 1b: splice junk before the record (profiles in mfm_flux_gen_pkg).
    -- rand is plain junk that every variant survives. chain is the 446/344
    -- chain of real splices, which r12 reads as sync marks. spaced A1 has
    -- three false candidates at the right spacing but with a wrong span,
    -- which spanoff takes.
    ---------------------------------------------------------------------
    report "==== PHASE 1b: write-splice junk trials ====";
    run_trial("junk rand s1",       8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 40, junk => 101);
    run_trial("junk rand s2",       8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 41, junk => 102);
    run_trial("junk rand s3",       8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 42, junk => 103);
    run_trial("junk chain s1",      8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 43, junk => 201, exp_r12_fail => true);
    run_trial("junk chain s2",      8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 44, junk => 202, exp_r12_fail => true);
    run_trial("junk chain s3",      8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 45, junk => 203, exp_r12_fail => true);
    run_trial("junk spaced A1",     8, M_UNIFORM, 1.000, 1.000,  0,  0, false, true, 52, junk => 301, exp_r12_fail => true);

    ---------------------------------------------------------------------
    -- PHASE 2: table + acceptance. Production passes every must-pass row
    -- and every row that old or toloff passes, and beats old at least once
    -- in each of the families speed, drift, jitter and peak.
    ---------------------------------------------------------------------
    report "==== A/B RESULT TABLE (old | r12 | r13 | prod | tacq | spanoff | seqoff | toloff) ====";
    for k in 0 to nres - 1 loop
      report res(k).name & " | old=" & pf(res(k).ok(0)) & " | r12=" & pf(res(k).ok(1))
           & " | r13=" & pf(res(k).ok(2)) & " | prod=" & pf(res(k).ok(3))
           & " | tacq=" & pf(res(k).ok(4)) & " | spanoff=" & pf(res(k).ok(5))
           & " | seqoff=" & pf(res(k).ok(6)) & " | toloff=" & pf(res(k).ok(7))
           & " | est " & integer'image(res(k).emin) & ".." & integer'image(res(k).emax);
    end loop;

    for k in 0 to nres - 1 loop
      if res(k).ok(0) and not res(k).ok(3) then
        report "FAIL (REGRESSION): " & res(k).name & " old passed, production failed" severity error;
        fails := fails + 1;
      end if;
      if res(k).must_n and not res(k).ok(3) then
        report "FAIL (must_new): " & res(k).name & " production did not decode" severity error;
        fails := fails + 1;
      end if;
      if res(k).ok(7) and not res(k).ok(3) then
        report "FAIL (TOLERANCE REGRESSION): " & res(k).name
             & " toloff passed, production failed" severity error;
        fails := fails + 1;
      end if;
      -- r13 has to fail every F011 row: that is why we rejected it
      if res(k).fam = 9 and res(k).ok(2) then
        report "FAIL (r13 reference): " & res(k).name
             & " no longer reproduces the F011 zero-ID regression" severity error;
        fails := fails + 1;
      end if;
      -- r12 has to pass the must-pass rows without junk and false DAMs:
      -- otherwise it is not the adaptive decoder without sync qualification
      if res(k).fam < 8 and res(k).fam /= 5 and res(k).must_n and not res(k).ok(1) then
        report "FAIL (r12 compat): " & res(k).name
             & " failed on the round-12 compatibility instance" severity error;
        fails := fails + 1;
      end if;
      -- tacq has to fail at least one peak row: that is why we rejected it
      if res(k).fam = 4 and res(k).must_n and not res(k).ok(4) then
        tacq_peak_fails := tacq_peak_fails + 1;
        report "REFUTATION: tight-acq candidate fails must-pass row " & res(k).name;
      end if;
    end loop;
    if wins(1) < 1 then
      report "FAIL: no production-over-old win in the SPEED family" severity error; fails := fails + 1;
    end if;
    if wins(2) < 1 then
      report "FAIL: no production-over-old win in the DRIFT family" severity error; fails := fails + 1;
    end if;
    if wins(3) < 1 then
      report "FAIL: no production-over-old win in the JITTER family" severity error; fails := fails + 1;
    end if;
    if wins(4) < 1 then
      report "FAIL: no production-over-old win in the PEAK/COMBO family" severity error; fails := fails + 1;
    end if;
    if tacq_peak_fails < 1 then
      report "FAIL: the tight-acquisition candidate passed every peak/combo row"
           & " -- the round-13 fix-selection rationale no longer holds, re-evaluate"
        severity error;
      fails := fails + 1;
    end if;
    report "family wins (production ok, old fail): speed=" & integer'image(wins(1))
         & " drift=" & integer'image(wins(2)) & " jitter=" & integer'image(wins(3))
         & " peak/combo=" & integer'image(wins(4)) & " artifact=" & integer'image(wins(6))
         & " splice=" & integer'image(wins(7)) & " junk=" & integer'image(wins(8))
         & "; tacq peak/combo refutation rows=" & integer'image(tacq_peak_fails);

    if fails = 0 then
      report "tb_physical_1581_quantise_ab: ALL ACCEPTANCE CRITERIA MET";
    else
      report "tb_physical_1581_quantise_ab: " & integer'image(fails) & " FAILURES" severity failure;
    end if;
    finish;
  end process;

  -- global guard: 55 trials x ~20 ms + probes
  guard : process
  begin
    wait for 2000 ms;
    report "FAIL: global timeout" severity failure;
  end process;

end architecture sim;
