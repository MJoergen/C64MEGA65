-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581: constants, result and operation codes, cycle helpers
--
-- All timing derives from one clock, C_FDC_HZ = 50 MHz: the QNICE clock
-- c64_clk_sd_i, which is exact and the same in PAL and NTSC. We do not use the
-- divisor 0x51 of the MEGA65's own floppy controller, it is made for 40.5 MHz.
-- Details: doc/developers/the-1581-book.md, section "Blocks and clocks"
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

package physical_1581_pkg is

  -- Controller clock (exact; QNICE domain).
  constant C_FDC_HZ     : natural := 50_000_000;
  constant C_PERIOD_NS  : natural := 1_000_000_000 / C_FDC_HZ;   -- 20 ns
  constant C_CYC_PER_US : natural := C_FDC_HZ / 1_000_000;       -- 50

  -- Cycle-conversion helpers.
  --   cyc_us  : microseconds  -> cycles (exact for integral us)
  --   cyc_ns  : nanoseconds    -> cycles (round to nearest)
  function cyc_us(us : natural) return natural;
  function cyc_ns(ns : natural) return natural;

  -----------------------------------------------------------------------------
  -- DD MFM timing @ 50 MHz (250 kbit/s, 300 RPM)
  -----------------------------------------------------------------------------
  constant C_HALF_CELL_CYC : natural := 100;   -- 2 us clock/data half-cell
  constant C_GAP_SHORT_CYC : natural := 200;   -- 4 us nominal flux gap
  constant C_GAP_MED_CYC   : natural := 300;   -- 6 us
  constant C_GAP_LONG_CYC  : natural := 400;   -- 8 us
  constant C_BYTE_CYC      : natural := 1600;  -- 32 us decoded byte time

  -- Fixed gap windows with dead bands, inclusive, in cycles. The decoder does not
  -- use them (peak shift on the inner cylinders puts gaps into the dead bands).
  -- They define the reference model ref_mfm_quantise_fixed.vhd of the benches.
  constant C_GAP_SHORT_LO : natural := 160;    -- 3.2 us
  constant C_GAP_SHORT_HI : natural := 240;    -- 4.8 us
  constant C_GAP_MED_LO   : natural := 258;    -- 5.16 us
  constant C_GAP_MED_HI   : natural := 342;    -- 6.84 us
  constant C_GAP_LONG_LO  : natural := 355;    -- 7.1 us
  constant C_GAP_LONG_HI  : natural := 445;    -- 8.9 us

  -----------------------------------------------------------------------------
  -- Adaptive gap quantiser. est is the half-cell estimate in cycles, in fixed
  -- point with C_QUANT_FRAC fraction bits (nominal 100.0). A gap is the nearest
  -- of 2, 3 or 4 est and is accepted within est / 2**C_QUANT_TOL_SHR of it: the
  -- windows touch, there are no dead bands. Every accepted gap moves est by
  -- C_QUANT_STEP_Q toward it. Only the sign of the error counts, so est finds
  -- the median and peak shift cannot pull it away. A gap outside all windows is
  -- a loss of lock and sets est back to nominal.
  -- Details: doc/developers/the-1581-book.md, section "The adaptive estimate"
  -----------------------------------------------------------------------------
  constant C_QUANT_FRAC      : natural := 4;   -- fraction bits of est (1/16 cycle)
  constant C_QUANT_EST_MIN   : natural := 90;  -- clamp, integer cycles (-10%)
  constant C_QUANT_EST_MAX   : natural := 110; -- clamp, integer cycles (+10%)
  constant C_QUANT_TOL_SHR   : natural := 1;   -- tolerance = est/2 (windows touch)
  constant C_QUANT_STEP_Q    : natural := 2;   -- adaptation step: 2/16 = 1/8 cycle

  -----------------------------------------------------------------------------
  -- Sync qualification. One A1 (raw 0x4489) ends in the gaps long, medium,
  -- long, medium, 14 half-cells from first to last edge, and the candidates of
  -- a train of three are C_QUANT_A1_SPACING gaps apart. The span is checked over
  -- all four gaps (within est/2), because peak shift moves single edges but
  -- hardly the sum: junk at a write splice such as 446/344/446/344 passes every
  -- window of a single gap, but adds up to 1580 cycles instead of 1400.
  -- A data mark also needs a zero run before its sync train, C_QUANT_SYNC_RUN
  -- short gaps that ended at most C_QUANT_SYNC_LAT gaps before the first
  -- candidate (the decoder widens this for a train of two). ID marks need no
  -- zero run, because F011 disks have none in front of their IDs.
  -- Details: doc/developers/the-1581-book.md, section "Qualifying the sync mark"
  -----------------------------------------------------------------------------
  constant C_QUANT_SYNC_RUN  : natural := 16;  -- short gaps of a zero run (two bytes 00)
  constant C_QUANT_SYNC_LAT  : natural := 6;   -- gaps from the end of the run to the first candidate
  constant C_QUANT_A1_SPACING : natural := 5;  -- gap events between consecutive A1 candidates
  constant C_QUANT_A1_CELLS   : natural := 14; -- end-to-end half-cells in raw 0x4489
  constant C_QUANT_A1_SPAN_TOL_SHR : natural := 1; -- complete-word tolerance = est/2
  constant C_QUANT_EST_NOM_Q : natural := C_HALF_CELL_CYC * 2**C_QUANT_FRAC;
  constant C_QUANT_EST_MIN_Q : natural := C_QUANT_EST_MIN * 2**C_QUANT_FRAC;
  constant C_QUANT_EST_MAX_Q : natural := C_QUANT_EST_MAX * 2**C_QUANT_FRAC;
  -- Runt limit of the gap stage: a shorter gap is an electrical double pulse and
  -- is merged into the next one. Keep it this low. With 120 cycles a noise pulse
  -- late in a gap drops the next real edge instead, and two gaps become one
  -- wrong but valid gap (60 + 200 = 260, a medium): silent corruption.
  -- Details: doc/developers/the-1581-book.md, section "Measuring gaps"
  constant C_GAP_GLITCH   : natural := 16;     -- 320 ns, below: electrical glitch/noise

  -----------------------------------------------------------------------------
  -- Result codes of the controller (5 bits), for reads and writes
  -- Details: doc/developers/the-1581-book.md, section "Result codes of the controller"
  -----------------------------------------------------------------------------
  subtype result_t is std_logic_vector(4 downto 0);
  constant RES_OK               : result_t := "00000";
  constant RES_NOT_READY        : result_t := "00001";
  constant RES_NO_INDEX         : result_t := "00010";
  constant RES_TRACK0_FAILED    : result_t := "00011";   -- never produced
  constant RES_RECORD_NOT_FOUND : result_t := "00100";
  constant RES_ID_CRC_ERROR     : result_t := "00101";
  constant RES_MISSING_DAM      : result_t := "00110";
  constant RES_DATA_CRC_ERROR   : result_t := "00111";
  constant RES_UNSUPPORTED_SIZE : result_t := "01000";
  constant RES_WRITE_PROTECTED  : result_t := "01001";
  constant RES_DISK_CHANGED     : result_t := "01010";
  -- RES_LOST_DATA: the first byte of a Write Sector or the first token of a
  -- Write Track was not in the write FIFO in time, WGATE never opened. A byte
  -- missing later is written as 00 and only sets the sticky lost flag
  -- (wr_lost_o); that operation ends with RES_OK.
  constant RES_LOST_DATA        : result_t := "01011";
  constant RES_CANCELLED        : result_t := "01101";
  constant RES_INVALID_REQUEST  : result_t := "01110";   -- never produced
  constant RES_INTERNAL_FAULT   : result_t := "01111";

  -----------------------------------------------------------------------------
  -- Operation codes (3 bits) from fdc1772.v to the controller. fdc1772.v
  -- never issues RDOP_READ_TRACK.
  -----------------------------------------------------------------------------
  subtype rdop_t is std_logic_vector(2 downto 0);
  constant RDOP_READ_SECTOR  : rdop_t := "000";
  constant RDOP_READ_ADDRESS : rdop_t := "001";
  constant RDOP_VERIFY       : rdop_t := "010";
  constant RDOP_READ_TRACK   : rdop_t := "011";
  -- Writes (GitHub issue #244) use the same channel, with the same request,
  -- cancel and done tag as the reads.
  constant WROP_WRITE_SECTOR : rdop_t := "100";
  constant WROP_WRITE_TRACK  : rdop_t := "101";

  -----------------------------------------------------------------------------
  -- MFM address-mark byte values (decoded)
  -----------------------------------------------------------------------------
  constant MARK_A1 : unsigned(7 downto 0) := x"A1";   -- sync (raw 0x4489)
  constant MARK_C2 : unsigned(7 downto 0) := x"C2";   -- index sync (raw 0x5224)
  constant MARK_FE : unsigned(7 downto 0) := x"FE";   -- ID address mark
  constant MARK_FB : unsigned(7 downto 0) := x"FB";   -- data mark (normal)
  constant MARK_F8 : unsigned(7 downto 0) := x"F8";   -- data mark (deleted)

  -- Raw 16-bit MFM words of the two sync marks with their missing clock cell
  -- (c7 d7 c6 d6 ... c0 d0, MSB first in time). A1 misses c2 (regular A1 would
  -- be 0x44A9), C2 misses c3 (regular C2 would be 0x52A4). Both start with
  -- c7 = 0 because bit 7 is 1, so they fit after any previous data bit.
  constant C_MFM_SYNC_A1 : std_logic_vector(15 downto 0) := x"4489";
  constant C_MFM_SYNC_C2 : std_logic_vector(15 downto 0) := x"5224";

  -- Mark selector of physical_1581_mfm_encoder (mark_i): a plain byte, or one
  -- of the two missing-clock sync marks.
  subtype enc_mark_t is std_logic_vector(1 downto 0);
  constant ENC_MARK_NONE : enc_mark_t := "00";
  constant ENC_MARK_A1   : enc_mark_t := "01";
  constant ENC_MARK_C2   : enc_mark_t := "10";

  -- CRC-16/CCITT-FALSE after A1 A1 A1, checked by the benches
  constant C_CRC_AFTER_3XA1 : unsigned(15 downto 0) := x"CDB4";

  -- sector size code N = 2: 512 bytes, the only size the controller accepts
  constant C_SIZECODE_512 : unsigned(7 downto 0) := x"02";

  -----------------------------------------------------------------------------
  -- Write path timing (GitHub issue #244), in 50 MHz cycles. C_WR_GAP_CAL_CYC is
  -- the latency that the controller subtracts from the C_WR_GAP_BYTES gap behind
  -- an ID: the decoder plus the write pipeline, measured in tb_physical_1581_write.
  -- Details: doc/developers/the-1581-book.md, section "Write Sector and its splice"
  -----------------------------------------------------------------------------
  constant C_WR_CELL_CYC         : natural := C_HALF_CELL_CYC;  -- 100 = 2.000 us, one MFM cell
  constant C_WR_LAUNCH_CYC       : natural := 50;               -- 1.000 us: mid-cell, room for precomp
  constant C_WR_PULSE_CYC        : natural := 25;               -- 500 ns WDATA low (mechanism: 0.2..1.1 us)
  constant C_WR_PRECOMP_CYC      : natural := 7;                -- 140 ns (WD1772: about 125 ns)
  constant C_WR_WPROT_QUAL_CYC   : natural := 500_000;          -- 10 ms writable tab before wr_ok
  constant C_WR_SEL_SETTLE_CYC   : natural := 2_500;            -- 50 us: tab ignored after the enable edge
  constant C_WR_FILT             : natural := 4;                -- 80 ns: protect or disk change revokes wr_ok
  constant C_WR_GAP_BYTES        : natural := 22;               -- byte times, ID to data field
  constant C_WR_GAP_CAL_CYC      : natural := 488;              -- measured, see above
  constant C_WR_TRK_START_WD_CYC : natural := 15_000_000;       -- 300 ms, Write Track: start index
  constant C_WR_TRK_END_WD_CYC   : natural := 13_000_000;       -- 260 ms, Write Track: end index
  constant C_WR_GUARD_CYC        : natural := 35_000;           -- 700 us no step after WGATE closed

end package physical_1581_pkg;

package body physical_1581_pkg is

  function cyc_us(us : natural) return natural is
  begin
    return us * C_CYC_PER_US;
  end function;

  function cyc_ns(ns : natural) return natural is
  begin
    -- round to nearest cycle: (ns + period/2) / period
    return (ns + C_PERIOD_NS / 2) / C_PERIOD_NS;
  end function;

end package body physical_1581_pkg;
