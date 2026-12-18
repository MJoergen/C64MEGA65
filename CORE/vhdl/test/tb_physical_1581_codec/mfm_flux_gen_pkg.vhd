-------------------------------------------------------------------------------
-- mfm_flux_gen_pkg.vhd: DD-MFM flux generator for the benches (simulation only)
--
-- Drives an active-low RDATA signal like a floppy drive: a 0.4 us low pulse
-- for every MFM channel bit "1", half-cells 2 us apart, so the gaps between
-- the falling edges are 4, 6 and 8 us.
--
-- Encoding: standard IBM MFM. Each data bit d (MSB first) is preceded by the
-- clock bit c = NOT(prev_data OR d). The sync byte A1 is the raw word 0x4489
-- with its missing clock: gaps long, medium, long, medium. After it,
-- prev_data = 1 (A1 data = 0xA1).
-- Details: doc/developers/the-1581-book.md, section "MFM"
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

package mfm_flux_gen_pkg is

  constant MFM_HALF_CELL : time := 2 us;      -- clock/data half-cell
  constant MFM_LOW_WIDTH : time := 400 ns;    -- RDATA active-low pulse (in 0.15..0.8 us)
  constant MFM_A1_RAW    : std_logic_vector(15 downto 0) := x"4489";

  -- Emit one MFM channel half-cell: a transition pulse when ch='1', else idle.
  procedure mfm_halfcell(signal rdata : out std_logic; ch : in std_logic);

  -- Emit one ordinary data byte (MSB first), updating prev_data.
  procedure mfm_byte(signal rdata : out std_logic;
                     b            : in  unsigned(7 downto 0);
                     prev_data    : inout std_logic);

  -- Emit a missing-clock A1 sync byte; leaves prev_data = '1'.
  procedure mfm_a1(signal rdata : out std_logic; prev_data : inout std_logic);

  -- Emit a missing-clock A1 whose five flux transitions (half-cells 1, 5, 8,
  -- 12 and 15 of raw 0x4489) are displaced by d(1) .. d(5) (positive = later):
  -- the peak shift of one weak recording. A1_WEAK is the first sync byte of
  -- the ID of sector 7, cylinder 77, H=1 of a real disk that stopped a
  -- format (GitHub issue #257): after a 00 byte its intervals are 6.47, 6.88,
  -- 6.75, 7.80 and 5.60 us, and the long 6.88 us falls below 3.5 * 2 us.
  type a1_shift_t is array (1 to 5) of time;
  constant A1_WEAK : a1_shift_t := (470 ns, -650 ns, 100 ns, -100 ns, -500 ns);
  procedure mfm_a1_shift(signal rdata : out std_logic; prev_data : inout std_logic;
                         d : in a1_shift_t);

  -- Emit one data byte like mfm_byte, but split the low pulse of its first
  -- flux transition with a 60 ns high spike: a second falling edge follows
  -- 160 ns (8 controller cycles) later, below C_GAP_GLITCH. Real drives do
  -- this (GAP_MIN = 0x0001 in a dump). The gaps stage has to merge the runt
  -- (runt_o, no gap emitted); without the merge the field dies with an
  -- invalid gap.
  procedure mfm_byte_runt(signal rdata : out std_logic;
                          b            : in  unsigned(7 downto 0);
                          prev_data    : inout std_logic);

  -- Emit N copies of a byte (e.g. gap 0x4E or 0x00 preamble).
  procedure mfm_bytes(signal rdata : out std_logic;
                      b            : in  unsigned(7 downto 0);
                      n            : in  natural;
                      prev_data    : inout std_logic);

  -- CRC-16/CCITT-FALSE bytewise update, bit-identical to physical_1581_crc.
  function crc16_update(crc : unsigned(15 downto 0); b : unsigned(7 downto 0))
    return unsigned;

  -----------------------------------------------------------------------------
  -- Write-splice junk: gaps of random lengths and stretches without flux, as
  -- a write splice leaves them on the disk. From a 16-bit LFSR, so every run
  -- is the same. The last entry is the gap to the first real flux transition.
  --   rand    28..36 gaps of 130..480 cycles, two stretches without flux:
  --           plain junk that every decoder survives
  --   chain   junk, 14 gaps of 205, then 446/344 four times (A1 candidates
  --           every two gaps) and a tail that decodes to FB: a decoder
  --           without sync qualification opens a false data field
  --   spaced  three false candidates exactly five gaps apart and an FB tail:
  --           the spacing is right, the span is not (1580 instead of 1400)
  -- Details: doc/developers/the-1581-book.md, section "Qualifying the sync mark"
  -----------------------------------------------------------------------------
  type nat_arr is array (natural range <>) of natural;
  constant JUNK_MAX : natural := 63;
  type junk_arr_t is record
    cnt : natural;                        -- number of valid entries in g
    g   : nat_arr(0 to JUNK_MAX);         -- gap lengths in 50 MHz cycles
  end record;

  -- one step of a maximal 16-bit Fibonacci LFSR (x^16 + x^14 + x^13 + x^11 + 1)
  function lfsr16_step(x : natural) return natural;

  function junk_splice_rand (seed : natural) return junk_arr_t;
  function junk_splice_chain(seed : natural) return junk_arr_t;
  function junk_splice_spaced(seed : natural) return junk_arr_t;

  -- Emit a junk burst on RDATA in the time domain (one low pulse per entry,
  -- then the entry's gap). The caller's next flux transition closes the final
  -- (boundary) gap.
  procedure mfm_splice_junk(signal rdata : out std_logic; j : in junk_arr_t);

end package mfm_flux_gen_pkg;

package body mfm_flux_gen_pkg is

  procedure mfm_halfcell(signal rdata : out std_logic; ch : in std_logic) is
  begin
    if ch = '1' then
      rdata <= '0';
      wait for MFM_LOW_WIDTH;
      rdata <= '1';
      wait for MFM_HALF_CELL - MFM_LOW_WIDTH;
    else
      rdata <= '1';
      wait for MFM_HALF_CELL;
    end if;
  end procedure;

  procedure mfm_byte(signal rdata : out std_logic;
                     b            : in  unsigned(7 downto 0);
                     prev_data    : inout std_logic) is
    variable d : std_logic;
    variable c : std_logic;
  begin
    for i in 7 downto 0 loop
      d := b(i);
      c := not (prev_data or d);   -- MFM clock rule
      mfm_halfcell(rdata, c);      -- clock half-cell
      mfm_halfcell(rdata, d);      -- data half-cell
      prev_data := d;
    end loop;
  end procedure;

  procedure mfm_a1(signal rdata : out std_logic; prev_data : inout std_logic) is
  begin
    for i in 15 downto 0 loop      -- MSB channel bit first in time
      mfm_halfcell(rdata, MFM_A1_RAW(i));
    end loop;
    prev_data := '1';              -- A1 data = 0xA1, last data bit = 1
  end procedure;

  procedure mfm_a1_shift(signal rdata : out std_logic; prev_data : inout std_logic;
                         d : in a1_shift_t) is
    type pos_t is array (1 to 5) of natural;
    constant POS : pos_t := (1, 5, 8, 12, 15);
    variable t_now : time := 0 ns;              -- relative to the byte start
    variable t_k   : time;
  begin
    for k in 1 to 5 loop
      t_k := POS(k) * MFM_HALF_CELL + d(k);
      wait for t_k - t_now;
      rdata <= '0';
      wait for MFM_LOW_WIDTH;
      rdata <= '1';
      t_now := t_k + MFM_LOW_WIDTH;
    end loop;
    wait for 16 * MFM_HALF_CELL - t_now;
    prev_data := '1';
  end procedure;

  procedure mfm_byte_runt(signal rdata : out std_logic;
                          b            : in  unsigned(7 downto 0);
                          prev_data    : inout std_logic) is
    variable d        : std_logic;
    variable c        : std_logic;
    variable injected : boolean := false;

    -- like mfm_halfcell, but splits the low pulse with a glitchy spike so a
    -- runt second falling edge trails the legit one by 160 ns (8 cycles)
    procedure runt_halfcell(signal rd : out std_logic) is
    begin
      rd <= '0';                                 -- the legitimate transition
      wait for 100 ns;
      rd <= '1';                                 -- glitchy high spike
      wait for 60 ns;                            -- runt leading-edge distance: 160 ns
      rd <= '0';                                 -- the RUNT (spurious) transition
      wait for MFM_LOW_WIDTH - 160 ns;           -- remainder of the low pulse
      rd <= '1';
      wait for MFM_HALF_CELL - MFM_LOW_WIDTH;
    end procedure;
  begin
    for i in 7 downto 0 loop
      d := b(i);
      c := not (prev_data or d);   -- MFM clock rule
      if c = '1' and not injected then
        runt_halfcell(rdata); injected := true;
      else
        mfm_halfcell(rdata, c);    -- clock half-cell
      end if;
      if d = '1' and not injected then
        runt_halfcell(rdata); injected := true;
      else
        mfm_halfcell(rdata, d);    -- data half-cell
      end if;
      prev_data := d;
    end loop;
    assert injected report "mfm_byte_runt: byte had no flux transition" severity failure;
  end procedure;

  procedure mfm_bytes(signal rdata : out std_logic;
                      b            : in  unsigned(7 downto 0);
                      n            : in  natural;
                      prev_data    : inout std_logic) is
  begin
    for k in 1 to n loop
      mfm_byte(rdata, b, prev_data);
    end loop;
  end procedure;

  function crc16_update(crc : unsigned(15 downto 0); b : unsigned(7 downto 0))
    return unsigned is
    variable v  : unsigned(15 downto 0) := crc;
    variable nv : unsigned(15 downto 0);
    variable fb : std_logic;
  begin
    for i in 7 downto 0 loop
      fb := b(i) xor v(15);
      nv := v(14 downto 0) & '0';   -- shift left one
      nv(0)  := fb;
      nv(5)  := v(4)  xor fb;
      nv(12) := v(11) xor fb;
      v      := nv;
    end loop;
    return v;
  end function;

  -----------------------------------------------------------------------------
  -- write-splice junk, see the package declaration
  -----------------------------------------------------------------------------
  function lfsr16_step(x : natural) return natural is
    variable v  : unsigned(15 downto 0) := to_unsigned(x mod 65536, 16);
    variable fb : std_logic;
  begin
    fb := v(15) xor v(13) xor v(12) xor v(10);
    return to_integer(unsigned'(v(14 downto 0) & fb));
  end function;

  function junk_splice_rand(seed : natural) return junk_arr_t is
    variable s : natural := (seed mod 65535) + 1;   -- LFSR state, never 0
    variable r : junk_arr_t := (cnt => 0, g => (others => 300));
    variable n : natural;
  begin
    s := lfsr16_step(s);
    n := 28 + (s mod 9);                            -- 28..36 gaps
    for k in 0 to n - 1 loop
      s      := lfsr16_step(s);
      r.g(k) := 130 + (s mod 351);                  -- [130..480] cycles
    end loop;
    s := lfsr16_step(s);
    r.g(n / 3) := 900 + (s mod 400);                -- fluxless stretch 1
    s := lfsr16_step(s);
    r.g((2 * n) / 3) := 1300 + (s mod 700);         -- fluxless stretch 2
    r.cnt := n;                                     -- g(n-1) = boundary gap
    return r;
  end function;

  function junk_splice_chain(seed : natural) return junk_arr_t is
    variable s  : natural := (seed mod 65535) + 1;  -- LFSR state, never 0
    variable r  : junk_arr_t := (cnt => 0, g => (others => 300));
    variable i  : natural := 0;
    variable np : natural;
  begin
    -- random splice garbage
    s := lfsr16_step(s);
    np := 8 + (s mod 5);
    for k in 1 to np loop
      s      := lfsr16_step(s);
      r.g(i) := 130 + (s mod 351);
      i      := i + 1;
    end loop;
    -- a fluxless stretch (class 11 everywhere -> re-seeds the adaptive est)
    s := lfsr16_step(s);
    r.g(i) := 1100 + (s mod 500);  i := i + 1;
    -- four medium or long values, no short ones: the zero-run counter of a
    -- decoder that syncs only after a zero run must not start here
    for k in 1 to 4 loop
      s      := lfsr16_step(s);
      r.g(i) := 251 + (s mod 230);
      i      := i + 1;
    end loop;
    -- 14 short gaps of 205: residue that walks the estimate up by about
    -- 1.75 cycles, and fewer than C_QUANT_SYNC_RUN = 16, so no zero run
    for k in 1 to 14 loop
      r.g(i) := 205;  i := i + 1;
    end loop;
    -- 446/344 alternating: long, medium, long, medium for the adaptive
    -- windows (off by +46/+44, within est/2), invalid for the fixed windows
    -- (446 > C_GAP_LONG_HI = 445, 344 in the dead band 343..354).
    -- Four pairs: candidates after gaps 4, 6 and 8.
    for k in 1 to 4 loop
      r.g(i) := 446;  i := i + 1;
      r.g(i) := 344;  i := i + 1;
    end loop;
    -- tail spelling the FB data mark: gap classes S,S,S,S,S,L,S decode to
    -- bits 1,1,1,1,1,0,1,1 = 0xFB after the last false sync
    r.g(i) := 224;  i := i + 1;
    r.g(i) := 224;  i := i + 1;
    r.g(i) := 224;  i := i + 1;
    r.g(i) := 224;  i := i + 1;
    r.g(i) := 224;  i := i + 1;
    r.g(i) := 446;  i := i + 1;
    r.g(i) := 224;  i := i + 1;
    -- boundary gap to the first real flux transition after the splice
    r.g(i) := 300;  i := i + 1;
    r.cnt := i;
    return r;
  end function;

  function junk_splice_spaced(seed : natural) return junk_arr_t is
    variable s  : natural := (seed mod 65535) + 1;  -- LFSR state, never 0
    variable r  : junk_arr_t := (cnt => 0, g => (others => 300));
    variable i  : natural := 0;
    variable np : natural;
  begin
    -- Three L,M,L,M candidates exactly five gaps apart, with the short
    -- separators of a real train. Each gap has a valid class, but the four
    -- gaps of a candidate sum to 1580 cycles instead of 14 * est = 1400.
    s := lfsr16_step(s);
    np := 8 + (s mod 5);
    for k in 1 to np loop
      s      := lfsr16_step(s);
      r.g(i) := 130 + (s mod 351);
      i      := i + 1;
    end loop;
    s := lfsr16_step(s);
    r.g(i) := 1100 + (s mod 500);  i := i + 1;
    for k in 1 to 14 loop
      r.g(i) := 205;  i := i + 1;
    end loop;
    for k in 1 to 3 loop
      r.g(i) := 446;  i := i + 1; -- L
      r.g(i) := 344;  i := i + 1; -- M
      r.g(i) := 446;  i := i + 1; -- L
      r.g(i) := 344;  i := i + 1; -- M
      if k < 3 then
        r.g(i) := 224; i := i + 1; -- real inter-A1 separator class
      end if;
    end loop;
    -- Tail spelling FB after the third false candidate.
    for k in 1 to 5 loop
      r.g(i) := 224;  i := i + 1;
    end loop;
    r.g(i) := 446;  i := i + 1;
    r.g(i) := 224;  i := i + 1;
    r.g(i) := 300;  i := i + 1; -- boundary gap
    r.cnt := i;
    return r;
  end function;

  procedure mfm_splice_junk(signal rdata : out std_logic; j : in junk_arr_t) is
  begin
    for k in 0 to j.cnt - 1 loop
      rdata <= '0';
      wait for MFM_LOW_WIDTH;
      rdata <= '1';
      wait for j.g(k) * 20 ns - MFM_LOW_WIDTH;
    end loop;
  end procedure;

end package body mfm_flux_gen_pkg;
