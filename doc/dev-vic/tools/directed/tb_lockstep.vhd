-- Lockstep bench for two VIC-II models (video_vicii_656x).
--
-- Side A (library vica) and side B (library vicb) get identical inputs in
-- every clk32 tick, and every output is compared in every tick. The clock
-- enables, the CPU bus and the memory paths follow fpga64_sid_iec.vhd and
-- fpga64_buslogic.vhd of the C64 core:
--
--   * tick = sysCycle index (EXT0 = 0 .. VIC3 = 15, CPU0 = 16 .. CPUF = 31).
--     phi is '1' in ticks 16..31, enaData is '1' in ticks 15 and 31,
--     enaPixel is '1' in ticks 3, 7, 11, 15, 19, 23, 27 and 31.
--   * cpuWe, cpuAddr and cpuDo change at the edge that ends tick 31 and are
--     valid for the whole following cycle. cpuHasBus is set at the edge that
--     ends tick 15 if BA is high or the CPU writes, and cleared at the edge
--     that ends tick 31. cs = (address in $D000-$D3FF) and cpuHasBus.
--   * vicBus is a register: while phi is '1' it takes cpuDo for a VIC write,
--     else $FF. di = vicBus when addrValid = '0', else the RAM output.
--   * RAM and color RAM are read in every tick with one tick of latency at
--     systemAddr = vicAddr when the CPU does not have the bus and addrValid
--     is '1', else cpuAddr.
--   * diColor = low nibble of the CPU data bus when addrValid = '0'. The CPU
--     data bus is the VIC's own data output for a VIC access, the last byte
--     read by the VIC when the CPU does not have the bus and the VIC address
--     is in the character ROM window, else the RAM output.
--
-- The CPU is a stimulus player. It reads ./cpu.txt (one operation per line,
-- sorted by target cycle):
--   <cycle> W <reg> <value>   write <value> to $D000 + <reg>
--   <cycle> R <reg>           read $D000 + <reg>
--   <cycle> M <seed1> <seed2> refill RAM and color RAM with random data
--   <cycle> F <value> <color> fill all of RAM with <value>, color RAM with <color>
--   <cycle> V <addr> <value>  fill RAM <addr> .. <addr> + 1023 with <value>
--   <cycle> P <addr> <value>  write one RAM byte
--   <cycle> C <addr> <color>  write one color RAM nibble
--   <cycle> E 0 0             end of the run
-- M, F, V, P and C take no CPU cycle.
-- <cycle> is the absolute cycle index (see below). An operation runs in the
-- first cycle at or after its target in which the CPU is not stalled. In all
-- other cycles the CPU reads a pseudo-random RAM address. A read that finds
-- BA low (as sampled by side A at the edge that ends tick 15) stalls and is
-- repeated in the next cycle, as RDY does on a 6510; a write is never
-- stalled. ./lp.txt holds light pen pulses: <cycle> <tick> <length in ticks>.
--
-- ./lockstep.cfg holds one line of integers:
--   <ntsc 0|1> <variant 0..2> <charRomBank 0|1> <frames> <trace_from> <trace_to> [<ba log 0|1>]
--
-- Position: line and cycle are counted by the bench. Cycle 1 of a line is
-- the cycle in whose tick 0 debugY shows the new line (on line 0, debugY
-- changes one cycle later). The absolute cycle index is
-- (frame * lines + line) * cycles + cycle - 1, frame 0 starts at the first
-- line 0 after reset.
--
-- Output ./log.txt:
--   X <abs> <frame> <line> <cycle> W <reg> <value>     executed CPU write
--   X <abs> <frame> <line> <cycle> R <reg> <A> <B>     executed CPU read, data of
--                                                      side A and side B
--   D <frame> <line> <first cycle> <first tick> <first mask> <mask> <ticks>
--     <pixels> <last cycle> <last tick>                one line per raster
--     line with differences (mask bits: see MASK below; pixels = enaPixel
--     edges with a different colorIndex)
--   F <frame> <ticks with differences so far>          once per frame
-- ./trace.txt: both sides at every enaPixel edge for cycles trace_from to
-- trace_to (both may be negative: frame -1 is the frame that runs from
-- reset to the first wrap to line 0; trace_to < trace_from disables it). The
-- signal values are those before the edge; t is the tick that the edge ends.
-- ./ba.txt (ba log 1): B <frame> <line> <first BA-low cycle A> <BA-low cycles A>
--   <first BA-low cycle B> <BA-low cycles B> for every line with BA low.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.textio.all;
use std.env.all;

library vica, vicb;

entity tb_lockstep is
end entity;

architecture sim of tb_lockstep is
  -- MASK bits of the compared outputs
  constant B_BA    : natural := 0;
  constant B_BADMA : natural := 1;
  constant B_ADDR  : natural := 2;
  constant B_AEC   : natural := 3;
  constant B_DO    : natural := 4;
  constant B_IRQ   : natural := 5;
  constant B_COL   : natural := 6;
  constant B_HS    : natural := 7;
  constant B_VS    : natural := 8;
  constant B_TURBO : natural := 9;
  constant B_REFR  : natural := 10;
  constant B_DBX   : natural := 11;
  constant B_DBY   : natural := 12;

  type byte_arr is array (0 to 16383) of unsigned(7 downto 0);
  type nib_arr  is array (0 to 1023) of unsigned(3 downto 0);
  type sl_x2  is array (0 to 1) of std_logic;
  type u3_x2  is array (0 to 1) of unsigned(2 downto 0);
  type u4_x2  is array (0 to 1) of unsigned(3 downto 0);
  type u8_x2  is array (0 to 1) of unsigned(7 downto 0);
  type u9_x2  is array (0 to 1) of unsigned(8 downto 0);
  type u10_x2 is array (0 to 1) of unsigned(9 downto 0);
  type u14_x2 is array (0 to 1) of unsigned(13 downto 0);
  type u16_x2 is array (0 to 1) of unsigned(15 downto 0);

  signal clk      : std_logic := '0';
  signal tick     : integer range 0 to 31 := 31;
  signal phi      : std_logic := '0';
  signal enaData  : std_logic := '0';
  signal enaPixel : std_logic := '0';
  signal reset_n  : std_logic := '0';
  signal reset    : std_logic := '1';

  -- run parameters
  signal p_ntsc    : std_logic := '0';
  signal p_variant : std_logic_vector(1 downto 0) := "10";
  signal p_crb     : std_logic := '1';
  signal p_frames  : integer := 4;
  signal p_tr0     : integer := 0;
  signal p_tr1     : integer := -1;
  signal p_balog   : boolean := false;
  signal cpl       : integer := 63;
  signal lpf       : integer := 312;
  signal m6569     : std_logic;

  -- position
  signal synced : boolean := false;
  signal pframe : integer := -1;
  signal pline  : integer := -1;
  signal pcyc   : integer := 0;
  signal acyc   : integer := -1;

  -- memory
  signal vmem : byte_arr := (others => x"00");
  signal cmem : nib_arr  := (others => x"0");

  -- CPU bus, common to both sides
  signal cpuWe   : std_logic := '0';
  signal cpuAddr : unsigned(15 downto 0) := x"0000";
  signal cpuDo   : unsigned(7 downto 0) := x"00";
  signal isVic   : std_logic;
  signal lp_n    : std_logic := '1';

  -- per side
  signal ba, ba_dma, turbo, cs, irq, hs, vs, vref, aec, hasBus : sl_x2;
  signal di, vdo, vicBus, ramq, vicDi, lastVicDi, cpuDi : u8_x2;
  signal dic, col, colq : u4_x2;
  signal vaddr : u14_x2;
  signal sysaddr : u16_x2;
  signal dbx : u10_x2;
  signal dby : u9_x2;

  signal diffTicksTotal : integer := 0;

  function hexs(v : unsigned) return string is
    constant H : string(1 to 16) := "0123456789ABCDEF";
    variable n : natural := (v'length + 3) / 4;
    variable x : unsigned(n * 4 - 1 downto 0) := resize(v, n * 4);
    variable s : string(1 to n);
  begin
    for i in 0 to n - 1 loop
      s(n - i) := H(to_integer(x(i * 4 + 3 downto i * 4)) + 1);
    end loop;
    return s;
  end function;

  function b2c(b : std_logic) return character is
  begin
    if b = '1' then return '1'; elsif b = '0' then return '0'; else return 'X'; end if;
  end function;
begin
  clk <= not clk after 5 ns;
  m6569 <= not p_ntsc;

  -- Clock enables and reset as in fpga64_sid_iec.vhd (registered from sysCycle).
  sequencer : process(clk)
  begin
    if rising_edge(clk) then
      tick <= (tick + 1) mod 32;
      if tick = 15 then phi <= '1'; end if;
      if tick = 31 then phi <= '0'; end if;
      enaData <= '0';
      if tick = 14 or tick = 30 then enaData <= '1'; end if;
      enaPixel <= '0';
      if tick = 2 or tick = 6 or tick = 10 or tick = 14 or
         tick = 18 or tick = 22 or tick = 26 or tick = 30 then
        enaPixel <= '1';
      end if;
      if tick = 31 then reset <= not reset_n; end if;
    end if;
  end process;

  -- Parameters and reset.
  config : process
    file f : text;
    variable st : file_open_status;
    variable l : line;
    variable v : integer;
    variable ok : boolean;
  begin
    file_open(st, f, "lockstep.cfg", read_mode);
    assert st = open_ok report "lockstep.cfg not found" severity failure;
    readline(f, l);
    read(l, v); if v = 1 then p_ntsc <= '1'; cpl <= 65; lpf <= 263; end if;
    read(l, v); p_variant <= std_logic_vector(to_unsigned(v, 2));
    read(l, v); if v = 0 then p_crb <= '0'; end if;
    read(l, v); p_frames <= v;
    read(l, v); p_tr0 <= v;
    read(l, v); p_tr1 <= v;
    read(l, v, ok);
    if ok and v = 1 then p_balog <= true; end if;
    file_close(f);
    reset_n <= '0';
    wait for 32 * 10 ns * 20;
    reset_n <= '1';
    wait;
  end process;

  -- Position counters, synchronized to side A at the first change of debugY
  -- from 1 to 2.
  position : process(clk)
    variable prevY : integer := -1;
  begin
    if rising_edge(clk) then
      if tick = 0 and reset = '0' then
        if not synced then
          if to_integer(dby(0)) = 2 and prevY = 1 then
            synced <= true;
            pframe <= -1; pline <= 2; pcyc <= 1;
            acyc <= (-lpf + 2) * cpl;
          end if;
          prevY := to_integer(dby(0));
        elsif pcyc = 2 then
          assert to_integer(dby(0)) = pline
            report "position lost sync with debugY" severity failure;
        end if;
      end if;
      if tick = 31 and synced then
        acyc <= acyc + 1;
        if pcyc = cpl then
          pcyc <= 1;
          if pline = lpf - 1 then
            pline <= 0; pframe <= pframe + 1;
          else
            pline <= pline + 1;
          end if;
        else
          pcyc <= pcyc + 1;
        end if;
      end if;
    end if;
  end process;

  -- Bus glue per side, as in fpga64_sid_iec.vhd / fpga64_buslogic.vhd.
  isVic <= '1' when cpuAddr(15 downto 10) = "110100" else '0';

  glue : for k in 0 to 1 generate
    cs(k)      <= isVic and hasBus(k);
    sysaddr(k) <= "00" & vaddr(k) when hasBus(k) = '0' and aec(k) = '1' else cpuAddr;
    vicDi(k)   <= ramq(k);
    di(k)      <= vicBus(k) when aec(k) = '0' else vicDi(k);
    cpuDi(k)   <= vdo(k)       when isVic = '1' and hasBus(k) = '1' else
                  lastVicDi(k) when hasBus(k) = '0' and vaddr(k)(13 downto 12) = "01" else
                  ramq(k);
    dic(k)     <= cpuDi(k)(3 downto 0) when aec(k) = '0' else colq(k);

    process(clk)
    begin
      if rising_edge(clk) then
        if tick = 15 and (ba(k) = '1' or cpuWe = '1') then
          hasBus(k) <= '1';
        end if;
        if tick = 31 then
          hasBus(k) <= '0';
        end if;
        if phi = '1' then
          if cpuWe = '1' and cs(k) = '1' then
            vicBus(k) <= cpuDo;
          else
            vicBus(k) <= x"FF";
          end if;
        end if;
        ramq(k) <= vmem(to_integer(sysaddr(k)(13 downto 0)));
        colq(k) <= cmem(to_integer(sysaddr(k)(9 downto 0)));
        if tick = 15 then
          lastVicDi(k) <= vicDi(k);
        end if;
      end if;
    end process;
  end generate;

  ua : entity vica.vic_wrap
    port map (
      clk => clk, phi => phi, enaData => enaData, enaPixel => enaPixel,
      ba => ba(0), ba_dma => ba_dma(0), mode6569 => m6569, mode6567R8 => p_ntsc,
      turbo_state => turbo(0), variant => p_variant, charRomBank => p_crb,
      reset => reset, cs => cs(0), we => cpuWe, lp_n => lp_n,
      aRegisters => cpuAddr(5 downto 0), diRegisters => cpuDo, di => di(0), diColor => dic(0),
      do => vdo(0), vicAddr => vaddr(0), irq_n => irq(0), hSync => hs(0), vSync => vs(0),
      colorIndex => col(0), debugX => dbx(0), debugY => dby(0),
      vicRefresh => vref(0), addrValid => aec(0));

  ub : entity vicb.vic_wrap
    port map (
      clk => clk, phi => phi, enaData => enaData, enaPixel => enaPixel,
      ba => ba(1), ba_dma => ba_dma(1), mode6569 => m6569, mode6567R8 => p_ntsc,
      turbo_state => turbo(1), variant => p_variant, charRomBank => p_crb,
      reset => reset, cs => cs(1), we => cpuWe, lp_n => lp_n,
      aRegisters => cpuAddr(5 downto 0), diRegisters => cpuDo, di => di(1), diColor => dic(1),
      do => vdo(1), vicAddr => vaddr(1), irq_n => irq(1), hSync => hs(1), vSync => vs(1),
      colorIndex => col(1), debugX => dbx(1), debugY => dby(1),
      vicRefresh => vref(1), addrValid => aec(1));

  -- CPU stimulus player.
  player : process(clk)
    file fcpu : text;
    file flog : text;
    variable opened   : boolean := false;
    variable st       : file_open_status;
    variable l, lo    : line;
    variable have     : boolean := false;
    variable eof_cpu  : boolean := false;
    variable o_k, o_a, o_b : integer;
    variable o_c      : character;
    variable ba15     : std_logic := '1';
    variable curRead  : boolean := true;
    variable curVic   : boolean := false;
    variable curReg, curVal : integer := 0;
    variable s1, s2   : positive;
    variable r        : real;
    variable vm       : byte_arr;
    variable cm       : nib_arr;
    variable fa       : integer;

    procedure next_op is
    begin
      have := false;
      while not endfile(fcpu) loop
        readline(fcpu, l);
        if l'length > 0 then
          read(l, o_k); read(l, o_c); read(l, o_c); read(l, o_a);
          if o_c /= 'R' then read(l, o_b); else o_b := 0; end if;
          have := true;
          return;
        end if;
      end loop;
    end procedure;

    procedure fill(a, b : integer) is
    begin
      s1 := a; s2 := b;
      for i in vm'range loop
        uniform(s1, s2, r); vm(i) := to_unsigned(integer(floor(r * 256.0)) mod 256, 8);
      end loop;
      for i in cm'range loop
        uniform(s1, s2, r); cm(i) := to_unsigned(integer(floor(r * 16.0)) mod 16, 4);
      end loop;
      vmem <= vm; cmem <= cm;
    end procedure;
  begin
    if not opened then
      file_open(st, fcpu, "cpu.txt", read_mode);
      assert st = open_ok report "cpu.txt not found" severity failure;
      file_open(flog, "log.txt", write_mode);
      opened := true;
      fill(1, 1);
      next_op;
    end if;
    if rising_edge(clk) then
      if tick = 15 then
        ba15 := ba(0);
      end if;
      if tick = 31 and synced then
        -- the access of the cycle that ends now
        if not (curRead and ba15 = '0') then
          if curVic then
            write(lo, string'("X ") & integer'image(acyc) & " " & integer'image(pframe) & " " &
                      integer'image(pline) & " " & integer'image(pcyc) & " ");
            if curRead then
              write(lo, string'("R ") & integer'image(curReg) & " " & integer'image(to_integer(vdo(0))) &
                        " " & integer'image(to_integer(vdo(1))));
            else
              write(lo, string'("W ") & integer'image(curReg) & " " & integer'image(curVal));
            end if;
            writeline(flog, lo);
          end if;
          -- the CPU is free: choose the access of the next cycle
          while have and o_k <= acyc + 1 and
                (o_c = 'M' or o_c = 'E' or o_c = 'F' or o_c = 'P' or o_c = 'C' or o_c = 'V') loop
            if o_c = 'M' then
              fill(o_a, o_b);
            elsif o_c = 'F' then
              -- F <value> <color>: whole RAM := value, whole color RAM := color
              vm := (others => to_unsigned(o_a mod 256, 8));
              cm := (others => to_unsigned(o_b mod 16, 4));
              vmem <= vm; cmem <= cm;
            elsif o_c = 'P' then
              -- P <address> <value>: one RAM byte
              vm(o_a mod 16384) := to_unsigned(o_b mod 256, 8);
              vmem <= vm;
            elsif o_c = 'V' then
              -- V <address> <value>: 1024 RAM bytes from address on
              for i in 0 to 1023 loop
                vm((o_a + i) mod 16384) := to_unsigned(o_b mod 256, 8);
              end loop;
              vmem <= vm;
            elsif o_c = 'C' then
              -- C <address> <color>: one color RAM nibble
              cm(o_a mod 1024) := to_unsigned(o_b mod 16, 4);
              cmem <= cm;
            else
              write(lo, string'("END ") & integer'image(acyc));
              writeline(flog, lo);
              file_close(flog);
              finish;
            end if;
            next_op;
          end loop;
          if have and o_k <= acyc + 1 then
            curVic := true;
            curReg := o_a; curVal := o_b;
            cpuAddr <= x"D0" & "00" & to_unsigned(o_a, 6);
            if o_c = 'W' then
              curRead := false; cpuWe <= '1'; cpuDo <= to_unsigned(o_b, 8);
            else
              curRead := true; cpuWe <= '0'; cpuDo <= x"00";
            end if;
            next_op;
          else
            curVic := false; curRead := true;
            fa := ((acyc mod 65536) * 25173 + 13849) mod 53248;
            cpuWe <= '0'; cpuDo <= x"00";
            cpuAddr <= to_unsigned(fa, 16);
          end if;
        end if;
        -- end of frame: progress line and frame limit
        if pcyc = cpl and pline = lpf - 1 then
          write(lo, string'("F ") & integer'image(pframe + 1) & " " & integer'image(diffTicksTotal));
          writeline(flog, lo);
          flush(flog);
          if pframe + 1 >= p_frames then
            write(lo, string'("END ") & integer'image(acyc));
            writeline(flog, lo);
            file_close(flog);
            finish;
          end if;
        end if;
      end if;
    end if;
  end process;

  -- Light pen pulses from ./lp.txt.
  lightpen : process(clk)
    file flp : text;
    variable opened : boolean := false;
    variable st : file_open_status;
    variable l : line;
    variable have : boolean := false;
    variable k, t, n : integer;
    variable cnt : integer := 0;
    procedure next_lp is
    begin
      have := false;
      while not endfile(flp) loop
        readline(flp, l);
        if l'length > 0 then
          read(l, k); read(l, t); read(l, n);
          have := true;
          return;
        end if;
      end loop;
    end procedure;
  begin
    if not opened then
      file_open(st, flp, "lp.txt", read_mode);
      opened := true;
      if st = open_ok then next_lp; end if;
    end if;
    if rising_edge(clk) and synced then
      if cnt > 0 then
        cnt := cnt - 1;
        if cnt = 0 then lp_n <= '1'; end if;
      end if;
      -- tick holds the tick that ends with this edge; the pulse starts with tick t
      if have and acyc = k and (tick + 1) mod 32 = t and t /= 0 then
        lp_n <= '0'; cnt := n; next_lp;
      elsif have and t = 0 and acyc + 1 = k and tick = 31 then
        lp_n <= '0'; cnt := n; next_lp;
      elsif have and acyc > k then
        next_lp;
      end if;
    end if;
  end process;

  -- Comparator: every output of both sides at every edge.
  comparator : process(clk)
    file flog2 : text;
    variable opened : boolean := false;
    variable l : line;
    variable m, orm, fm : unsigned(12 downto 0);
    variable nt, np : integer := 0;
    variable fc, ft, lc, lt : integer := 0;
  begin
    if not opened then
      file_open(flog2, "diff.txt", write_mode);
      opened := true;
      orm := (others => '0');
    end if;
    if rising_edge(clk) and reset = '0' then
      m := (others => '0');
      if ba(0) /= ba(1) then m(B_BA) := '1'; end if;
      if ba_dma(0) /= ba_dma(1) then m(B_BADMA) := '1'; end if;
      if std_ulogic_vector(vaddr(0)) /= std_ulogic_vector(vaddr(1)) then m(B_ADDR) := '1'; end if;
      if aec(0) /= aec(1) then m(B_AEC) := '1'; end if;
      if std_ulogic_vector(vdo(0)) /= std_ulogic_vector(vdo(1)) then m(B_DO) := '1'; end if;
      if irq(0) /= irq(1) then m(B_IRQ) := '1'; end if;
      if std_ulogic_vector(col(0)) /= std_ulogic_vector(col(1)) then m(B_COL) := '1'; end if;
      if hs(0) /= hs(1) then m(B_HS) := '1'; end if;
      if vs(0) /= vs(1) then m(B_VS) := '1'; end if;
      if turbo(0) /= turbo(1) then m(B_TURBO) := '1'; end if;
      if vref(0) /= vref(1) then m(B_REFR) := '1'; end if;
      if std_ulogic_vector(dbx(0)) /= std_ulogic_vector(dbx(1)) then m(B_DBX) := '1'; end if;
      if std_ulogic_vector(dby(0)) /= std_ulogic_vector(dby(1)) then m(B_DBY) := '1'; end if;
      if m /= 0 then
        if nt = 0 then fc := pcyc; ft := tick; fm := m; end if;
        nt := nt + 1; orm := orm or m; lc := pcyc; lt := tick;
        diffTicksTotal <= diffTicksTotal + 1;
        if enaPixel = '1' and m(B_COL) = '1' then np := np + 1; end if;
      end if;
      if tick = 31 and (pcyc = cpl or not synced) and nt > 0 then
        write(l, string'("D ") & integer'image(pframe) & " " & integer'image(pline) & " " &
                 integer'image(fc) & " " & integer'image(ft) & " " & hexs(fm) & " " &
                 hexs(orm) & " " & integer'image(nt) & " " & integer'image(np) & " " &
                 integer'image(lc) & " " & integer'image(lt));
        writeline(flog2, l);
        flush(flog2);
        nt := 0; np := 0; orm := (others => '0');
      end if;
    end if;
  end process;

  -- Per-line BA log (./ba.txt, when enabled): for each side the first cycle in
  -- which BA is low at the end of tick 15 and the number of such cycles.
  balogger : process(clk)
    file fb : text;
    variable opened : boolean := false;
    variable l : line;
    type int2 is array (0 to 1) of integer;
    variable first, n : int2 := (0, 0);
  begin
    if rising_edge(clk) and synced and p_balog then
      if not opened then
        file_open(fb, "ba.txt", write_mode);
        opened := true;
      end if;
      if tick = 15 then
        for k in 0 to 1 loop
          if ba(k) = '0' then
            if n(k) = 0 then first(k) := pcyc; end if;
            n(k) := n(k) + 1;
          end if;
        end loop;
      end if;
      if tick = 31 and pcyc = cpl then
        if n(0) > 0 or n(1) > 0 then
          write(l, string'("B ") & integer'image(pframe) & " " & integer'image(pline) & " " &
                   integer'image(first(0)) & " " & integer'image(n(0)) & " " &
                   integer'image(first(1)) & " " & integer'image(n(1)));
          writeline(fb, l);
          flush(fb);
        end if;
        first := (0, 0); n := (0, 0);
      end if;
    end if;
  end process;

  -- Trace of both sides at every enaPixel edge in the cycle window.
  tracer : block
    alias rxa is <<signal .tb_lockstep.ua.u.rasterX : unsigned(9 downto 0)>>;
    alias rxb is <<signal .tb_lockstep.ub.u.rasterX : unsigned(9 downto 0)>>;
    alias rya is <<signal .tb_lockstep.ua.u.rasterY : unsigned(8 downto 0)>>;
    alias ryb is <<signal .tb_lockstep.ub.u.rasterY : unsigned(8 downto 0)>>;
    alias rca is <<signal .tb_lockstep.ua.u.RowCounter : unsigned(2 downto 0)>>;
    alias rcb is <<signal .tb_lockstep.ub.u.RowCounter : unsigned(2 downto 0)>>;
    alias ida is <<signal .tb_lockstep.ua.u.idle : std_logic>>;
    alias idb is <<signal .tb_lockstep.ub.u.idle : std_logic>>;
    alias ira is <<signal .tb_lockstep.ua.u.IRST : std_logic>>;
    alias irb is <<signal .tb_lockstep.ub.u.IRST : std_logic>>;
    alias tba is <<signal .tb_lockstep.ua.u.TBBorder : std_logic>>;
    alias tbb is <<signal .tb_lockstep.ub.u.TBBorder : std_logic>>;
    alias mba is <<signal .tb_lockstep.ua.u.MainBorder : std_logic>>;
    alias mbb is <<signal .tb_lockstep.ub.u.MainBorder : std_logic>>;
    alias eca is <<signal .tb_lockstep.ua.u.ECM : std_logic>>;
    alias ecb is <<signal .tb_lockstep.ub.u.ECM : std_logic>>;
    alias bma is <<signal .tb_lockstep.ua.u.BMM : std_logic>>;
    alias bmb is <<signal .tb_lockstep.ub.u.BMM : std_logic>>;
    alias mca is <<signal .tb_lockstep.ua.u.MCM : std_logic>>;
    alias mcb is <<signal .tb_lockstep.ub.u.MCM : std_logic>>;
    alias dea is <<signal .tb_lockstep.ua.u.DEN : std_logic>>;
    alias deb is <<signal .tb_lockstep.ub.u.DEN : std_logic>>;
    alias rea is <<signal .tb_lockstep.ua.u.rasterEnable : std_logic>>;
    alias reb is <<signal .tb_lockstep.ub.u.rasterEnable : std_logic>>;
    alias xsa is <<signal .tb_lockstep.ua.u.xscroll : unsigned(2 downto 0)>>;
    alias xsb is <<signal .tb_lockstep.ub.u.xscroll : unsigned(2 downto 0)>>;
    alias bla is <<signal .tb_lockstep.ua.u.badLine : boolean>>;
    alias blb is <<signal .tb_lockstep.ub.u.badLine : boolean>>;
    alias vca is <<signal .tb_lockstep.ua.u.ColCounter : unsigned(9 downto 0)>>;
    alias vcb is <<signal .tb_lockstep.ub.u.ColCounter : unsigned(9 downto 0)>>;
    alias cpa is <<signal .tb_lockstep.ua.u.currentPixels : unsigned(1 downto 0)>>;
    alias cpb is <<signal .tb_lockstep.ub.u.currentPixels : unsigned(1 downto 0)>>;
    alias wpa is <<signal .tb_lockstep.ua.u.waitingPixels_r : unsigned(7 downto 0)>>;
    alias wpb is <<signal .tb_lockstep.ub.u.waitingPixels_r : unsigned(7 downto 0)>>;
    alias pba is <<signal .tb_lockstep.ua.u.pixelBgFlag : std_logic>>;
    alias pbb is <<signal .tb_lockstep.ub.u.pixelBgFlag : std_logic>>;
    function bc(b : boolean) return character is
    begin
      if b then return '1'; else return '0'; end if;
    end function;
    function hx(v : unsigned) return string is
    begin
      if is_x(std_ulogic_vector(v)) then return "X"; else return hexs(v); end if;
    end function;
  begin
    process(clk)
      file ft : text;
      variable opened : boolean := false;
      variable l : line;
      procedure side(variable l : inout line; k : integer;
                     rx : unsigned; ry : unsigned; rc : unsigned; id, ir, tb, mb, ec, bm, mc, de, re : std_logic;
                     xs : unsigned; bl : boolean; vc : unsigned; cp : unsigned; wp : unsigned;
                     pb : std_logic) is
      begin
        write(l, string'(" | ba=") & b2c(ba(k)) & " aec=" & b2c(aec(k)) & " a=" & hexs(vaddr(k)) &
                 " di=" & hexs(di(k)) & " col=" & hexs(col(k)) & " irq=" & b2c(irq(k)) &
                 " hs=" & b2c(hs(k)) & " do=" & hexs(vdo(k)) &
                 " rx=" & integer'image(to_integer(rx)) & " ry=" & integer'image(to_integer(ry)) &
                 " rc=" & integer'image(to_integer(rc)) & " idle=" & b2c(id) & " irst=" & b2c(ir) &
                 " tb=" & b2c(tb) & " mb=" & b2c(mb) & " ecm=" & b2c(ec) & " bmm=" & b2c(bm) &
                 " mcm=" & b2c(mc) & " den=" & b2c(de) & " ren=" & b2c(re) &
                 " xs=" & integer'image(to_integer(xs)) & " bl=" & bc(bl) &
                 " vc=" & integer'image(to_integer(vc)) & " cp=" & hx(cp) & " wp=" & hx(wp) &
                 " pb=" & b2c(pb));
      end procedure;
    begin
      if rising_edge(clk) and synced and p_tr1 >= p_tr0 and acyc >= p_tr0 and acyc <= p_tr1 and enaPixel = '1' then
        if not opened then
          file_open(ft, "trace.txt", write_mode);
          opened := true;
        end if;
        write(l, integer'image(acyc) & " L=" & integer'image(pline) & " C=" & integer'image(pcyc) &
                 " t=" & integer'image(tick) & " we=" & b2c(cpuWe) & " cs=" & b2c(cs(0)) &
                 " a=" & hexs(cpuAddr) & " d=" & hexs(cpuDo));
        side(l, 0, rxa, rya, rca, ida, ira, tba, mba, eca, bma, mca, dea, rea, xsa, bla, vca, cpa, wpa, pba);
        side(l, 1, rxb, ryb, rcb, idb, irb, tbb, mbb, ecb, bmb, mcb, deb, reb, xsb, blb, vcb, cpb, wpb, pbb);
        writeline(ft, l);
        flush(ft);
      end if;
    end process;
  end block;
end architecture;
