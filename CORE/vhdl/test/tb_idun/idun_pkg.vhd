-- Model of the bus side of the Idun cartridge (issue #259) for the bench tb_idun.
--
-- The Idun cartridge answers the C64 with a Parallax Propeller P8X32A at 100 MHz (10 ns per clock, 4
-- clocks per instruction). Its pins see PHI2, R/W, /ROML, /IO1 and A0..A8 of the Expansion Port through
-- series resistors; its data bus goes through a 74LVC245 whose direction is R/W of the port and whose
-- enable is the pin DATEN. All cogs' outputs are ORed on the pins. Modeled here, after the disassembly of
-- the public firmware (idun-1.3.3-r1, idun64.binary):
--
--   cog "ROM low"  (image at file offset 0x082C): WAITPEQ PHI2=1, R/W=1, /ROML=0, A8=0, then MOV t,INA
--                  (the address), SHR, MOVS, OR DIRA,$FF, MOV OUTA,table[A8..A0], JMP, ANDN OUTA,P19,
--                  WAITPEQ /ROML=1, ANDN DIRA,$FF. Its table holds $8000..$80FF at cog addresses
--                  $000..$0FF; at $100..$1FF are its own code and variables.
--   cog "ROM high" (image at 0x17CC): the same loop for A8=1 without the ANDN OUTA; its table holds
--                  $8100..$81EF at $100..$1EF; at $000..$02F are its own code and variables.
--   cog "IO"       (image at 0x1714): WAITPEQ PHI2=1, /IO1=0, R/W=1, A7..A1=0; TEST A0; OUTA := status
--                  (A0=1) or data byte (A0=0); OR DIRA; WAITPEQ /IO1=1; ANDN DIRA; a read with A0=0
--                  advances its FIFO; it is armed again after about 116 clocks.
--   cog "DATEN"    (image at 0x10C4): WAITPNE until /ROML or /IO1 is low (no PHI2, no R/W); TESTN of
--                  /ROML=1 and A6..A1=1 (an access to $DE7E/$DE7F/$DEFE/$DEFF): if so OUTA := its byte
--                  and OR DIRA; DATEN low three instructions after the match; WAITPEQ /ROML=/IO1=1;
--                  DATEN high (and ANDN DIRA).
--
-- Timing conventions (clocks of 10 ns): a WAITPxx that matches at clock k lets the next instruction start
-- at k + WAIT_NEXT; a WAITPxx that starts at clock s can match at s + WAIT_FIRST at the earliest; an
-- instruction that starts at s reads INA as sampled at s + INA_CLK. A match at clock k uses the pins as
-- they are at that clock edge (after the transport delays of the bench).
--
-- No data of the firmware is in this file: the tables come from files of the run directory (see
-- gen_tb.py: synthetic by default, the real tables with IDUN_DATA).
library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;
library std;
  use std.textio.all;

package idun_pkg is
  type t_tab is array (0 to 511) of integer;
  impure function load_tab(fn : string) return t_tab;

  constant WAIT_NEXT  : integer := 2;
  constant WAIT_FIRST : integer := 4;
  constant INA_CLK    : integer := 2;
  constant C2_REARM   : integer := 116;   -- IO cog: from the /IO1=1 match to the next WAITPEQ (two hub ops at worst)
  constant C6_REARM_Z : integer := 45;    -- DATEN cog after its own answer: OR OUTA, ANDN DIRA, RDBYTE, OR, JMP

  type t_cog is record
    st, earliest, dira_off, ina_at, dira_on, outa_at, idx, extra : integer;
    dira : std_logic;
    outa : std_logic_vector(7 downto 0);
  end record;

  type t_pins is record
    phi2, rw, roml, io1 : std_logic;
    a : integer;        -- A8..A0 as seen by the Propeller (0..511)
  end record;

  type t_prop is record
    k  : integer;                           -- Propeller clock count
    c4, c5, c2 : t_cog;                     -- ROM high (A8=1), ROM low (A8=0), IO ($DE00/$DE01)
    c6_st, c6_earliest, c6_test_at, c6_low_at, c6_drv_at, c6_off_at, c6_high_at, c6_rw_at : integer;
    c6_z, c6_rw, c6_dira, daten : std_logic;
    c6_outa : std_logic_vector(7 downto 0);
    f4, f5, f2, f6 : boolean;               -- matched since the last clear (f6: the DATEN cog's own answer)
    n4, n5, n2, n2_lost, n6 : integer;      -- match counts; n2_lost: IO cog matches with A0=0 outside $DE00
    i2 : integer;                           -- address the IO cog sampled at its last match
  end record;

  function prop_init(dummy : integer) return t_prop;
  procedure prop_step(p : inout t_prop; i : in t_pins; tab4, tab5, iov : in t_tab);
  -- value the 245 puts on the C64 data bus (if DATEN is low and R/W high): -1 = the 245 is off
  function prop_bus(p : t_prop; rw_at_245 : std_logic) return integer;
end package;

package body idun_pkg is
  impure function load_tab(fn : string) return t_tab is
    file f : text;
    variable l : line;
    variable v : integer;
    variable r : t_tab := (others => 0);
    variable st : file_open_status;
  begin
    file_open(st, f, fn, read_mode);
    assert st = open_ok report "idun_pkg: cannot open " & fn severity failure;
    for k in 0 to 511 loop
      exit when endfile(f);
      readline(f, l); read(l, v); r(k) := v;
    end loop;
    file_close(f);
    return r;
  end function;

  function prop_init(dummy : integer) return t_prop is
    variable p : t_prop;
    constant c0 : t_cog := (0, 0, -1, -1, -1, -1, 0, 0, '0', x"00");
  begin
    p.k := 0;
    p.c4 := c0; p.c5 := c0; p.c5.extra := 4;          -- ROM low: ANDN OUTA,P19 at the start of its loop
    p.c2 := c0; p.c2.st := 1;                          -- IO cog: armed
    p.c6_st := 0; p.c6_earliest := 0;
    p.c6_test_at := -1; p.c6_low_at := -1; p.c6_drv_at := -1; p.c6_off_at := -1; p.c6_high_at := -1; p.c6_rw_at := -1;
    p.c6_z := '0'; p.c6_rw := '1'; p.c6_dira := '0'; p.daten := '1'; p.c6_outa := x"00";
    p.f4 := false; p.f5 := false; p.f2 := false; p.f6 := false;
    p.n4 := 0; p.n5 := 0; p.n2 := 0; p.n2_lost := 0; p.n6 := 0; p.i2 := 0;
    return p;
  end function;

  procedure cog_rom(c : inout t_cog; k : integer; i : t_pins; a8v : integer; tab : t_tab; hit : inout boolean; n : inout integer) is
    variable v : integer;
  begin
    if k = c.dira_off then c.dira := '0'; end if;
    if k = c.dira_on then c.dira := '1'; end if;
    if k = c.ina_at then c.idx := i.a; end if;
    if k = c.outa_at then
      v := tab(c.idx);
      if v < 0 then v := c.idx mod 256; end if;
      c.outa := std_logic_vector(to_unsigned(v mod 256, 8));
    end if;
    if c.st = 0 then                                   -- WAITPEQ /ROML = 1
      if k >= c.earliest and i.roml = '1' then
        c.dira_off := k + WAIT_NEXT + 4;               -- ANDN DIRA,$FF
        c.earliest := k + WAIT_NEXT + 4 + WAIT_FIRST;
        c.st := 1;
      end if;
    elsif k >= c.earliest and i.phi2 = '1' and i.rw = '1' and i.roml = '0' and (i.a / 256) = a8v then
      hit := true; n := n + 1;
      c.ina_at  := k + WAIT_NEXT + INA_CLK;            -- MOV t,INA
      c.dira_on := k + WAIT_NEXT + 16;                 -- SHR, MOVS, OR DIRA,$FF (end)
      c.outa_at := k + WAIT_NEXT + 20;                 -- MOV OUTA,table[t] (end)
      c.earliest := k + WAIT_NEXT + 24 + c.extra + WAIT_FIRST;
      c.st := 0;
    end if;
  end procedure;

  procedure prop_step(p : inout t_prop; i : in t_pins; tab4, tab5, iov : in t_tab) is
    variable k : integer;
  begin
    k := p.k;
    cog_rom(p.c4, k, i, 1, tab4, p.f4, p.n4);
    cog_rom(p.c5, k, i, 0, tab5, p.f5, p.n5);
    -- IO cog
    if k = p.c2.dira_off then p.c2.dira := '0'; end if;
    if k = p.c2.dira_on then p.c2.dira := '1'; end if;
    if k = p.c2.ina_at then
      p.c2.idx := i.a; p.i2 := i.a;
      if i.a mod 2 = 0 and i.a /= 0 then p.n2_lost := p.n2_lost + 1; end if;   -- A8..A0 /= $000: not $DE00
    end if;
    if k = p.c2.outa_at then
      if p.c2.idx mod 2 = 1 then
        p.c2.outa := std_logic_vector(to_unsigned(iov(1) mod 256, 8));
      else
        p.c2.outa := std_logic_vector(to_unsigned(iov(0) mod 256, 8));
      end if;
    end if;
    if p.c2.st = 1 then                                -- WAITPEQ PHI2=1, /IO1=0, R/W=1, A7..A1=0
      if k >= p.c2.earliest and i.phi2 = '1' and i.rw = '1' and i.io1 = '0' and ((i.a / 2) mod 128) = 0 then
        p.f2 := true; p.n2 := p.n2 + 1;
        p.c2.ina_at  := k + WAIT_NEXT + INA_CLK;       -- TEST A0,INA
        p.c2.outa_at := k + WAIT_NEXT + 12;            -- IF_NZ MOV OUTA,status / IF_Z MOV OUTA,data (end)
        p.c2.dira_on := k + WAIT_NEXT + 16;            -- OR DIRA (end)
        p.c2.earliest := k + WAIT_NEXT + 16 + WAIT_FIRST;
        p.c2.st := 0;
      end if;
    elsif k >= p.c2.earliest and i.io1 = '1' then      -- WAITPEQ /IO1 = 1
      p.c2.dira_off := k + WAIT_NEXT + 4;              -- ANDN DIRA
      p.c2.earliest := k + C2_REARM;
      p.c2.st := 1;
    end if;
    -- DATEN cog
    if k = p.c6_low_at then p.daten := '0'; end if;
    if k = p.c6_high_at then p.daten := '1'; end if;
    if k = p.c6_test_at then                           -- TESTN /ROML|A6..A1, INA
      if i.roml = '1' and ((i.a / 2) mod 64) = 63 then p.c6_z := '1'; else p.c6_z := '0'; end if;
      if p.c6_z = '1' then p.f6 := true; p.n6 := p.n6 + 1; p.c6_outa := std_logic_vector(to_unsigned(iov(2) mod 256, 8)); end if;
    end if;
    if k = p.c6_drv_at and p.c6_z = '1' then p.c6_dira := '1'; end if;     -- IF_Z OR DIRA (end)
    if k = p.c6_off_at then p.c6_dira := '0'; end if;
    if k = p.c6_rw_at and p.c6_z = '0' then p.c6_rw := i.rw; end if;        -- MOV $044,INA (not-Z path)
    if p.c6_st = 0 then                                -- WAITPNE: /ROML or /IO1 low
      if k >= p.c6_earliest and (i.roml = '0' or i.io1 = '0') then
        p.c6_test_at := k + WAIT_NEXT + INA_CLK;
        p.c6_low_at  := k + WAIT_NEXT + 12;            -- ANDN OUTA,DATEN (end)
        p.c6_drv_at  := k + WAIT_NEXT + 16;
        p.c6_rw_at   := k + WAIT_NEXT + 20 + INA_CLK;
        p.c6_earliest := k + WAIT_NEXT + 24 + WAIT_FIRST;
        p.c6_st := 1;
      end if;
    elsif k >= p.c6_earliest and i.roml = '1' and i.io1 = '1' then   -- WAITPEQ both high
      p.c6_high_at := k + WAIT_NEXT + 4;               -- OR OUTA,DATEN (end)
      if p.c6_z = '1' then
        p.c6_off_at := k + WAIT_NEXT + 8;              -- ANDN DIRA (end)
        p.c6_earliest := k + C6_REARM_Z;
      elsif p.c6_rw = '1' then
        p.c6_earliest := k + WAIT_NEXT + 12 + WAIT_FIRST;
      else
        p.c6_earliest := k + WAIT_NEXT + 20 + WAIT_FIRST;
      end if;
      p.c6_st := 0;
    end if;
    p.k := k + 1;
  end procedure;

  function prop_bus(p : t_prop; rw_at_245 : std_logic) return integer is
    variable v : std_logic_vector(7 downto 0) := x"00";
    variable any : boolean := false;
  begin
    if p.daten /= '0' or rw_at_245 /= '1' then
      return -1;
    end if;
    if p.c4.dira = '1' then v := v or p.c4.outa; any := true; end if;
    if p.c5.dira = '1' then v := v or p.c5.outa; any := true; end if;
    if p.c2.dira = '1' then v := v or p.c2.outa; any := true; end if;
    if p.c6_dira = '1' then v := v or p.c6_outa; any := true; end if;
    if not any then
      return 255;                                      -- no cog drives P0..P7: the 245's inputs float ($FF)
    end if;
    return to_integer(unsigned(v));
  end function;
end package body;
