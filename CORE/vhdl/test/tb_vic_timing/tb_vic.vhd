-- VIC-II-only timing bench (GitHub issue #260), see README.md
--
-- Drives video_vicii_656x with the clock-enable pattern that fpga64_sid_iec.vhd
-- generates (32 clk32 ticks per C64 cycle: phi, enaData, enaPixel) and writes
-- one text line per C64 cycle (see README.md for the columns): BA as the CPU
-- samples it, the VIC memory access in the VIC half (VICE "Phi1") and in the
-- CPU half (VICE "Phi2"), RC, VC, idle state and IRQ. A second file holds the
-- VIC color index of every pixel of the logged lines.
--
-- Stimulus: VM = $0400, CB = $1000, $D011 = G_D011 (default $1B: badlines on
-- lines where Y AND 7 = 3), all sprite Y positions G_SPRY, raster IRQ on line
-- G_RCMP, sprite enable G_SMASK. Register writes happen in the CPU half of a
-- cycle. Optional: a $D015 = $01 write in cycle G_LATE of line 100 (late
-- sprite 0 enable) and two free writes G_W1_* / G_W2_* (frame 0 only).
--
-- Logged lines: G_FIRST .. G_LAST of frame 0; with G_WRAP also G_WFIRST up to
-- the last line of frame 0 and lines 0 .. G_WLAST of frame 1.
--
-- Needs nvc (VHDL-2008 external names); GHDL 5.1 crashes on them.
--
-- done by sy2002 in 2026 and licensed under GPL v3
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;
use std.env.all;

entity tb_vic is
  generic (
    G_NTSC  : boolean := false;
    G_SMASK : natural := 0;     -- sprite enable mask written to $D015 at init
    G_LATE  : natural := 0;     -- 0 = off; else: $D015 := $01 written in this cycle of line 100
    G_D011  : natural := 16#1B#;
    G_SPRY  : natural := 100;   -- Y position of all eight sprites
    G_RCMP  : natural := 100;   -- raster compare ($D012)
    G_W1_LINE : integer := -1; G_W1_CYC : natural := 0; G_W1_REG : natural := 0; G_W1_VAL : natural := 0;
    G_W2_LINE : integer := -1; G_W2_CYC : natural := 0; G_W2_REG : natural := 0; G_W2_VAL : natural := 0;
    G_FIRST : natural := 98;    -- first logged raster line (frame 0)
    G_LAST  : integer := 108;   -- last logged raster line (frame 0); below G_FIRST = none
    G_WRAP  : boolean := false; -- also log G_WFIRST .. end of frame 0 and 0 .. G_WLAST of frame 1
    G_WFIRST : natural := 310;
    G_WLAST  : natural := 2;
    G_OUT   : string  := "trace.txt";
    G_PIX   : string  := "pix.txt"
  );
end entity;

architecture sim of tb_vic is
  signal clk      : std_logic := '0';
  signal tick     : integer range 0 to 31 := 31;
  signal phi      : std_logic := '0';
  signal enaData  : std_logic := '0';
  signal enaPixel : std_logic := '0';
  signal reset    : std_logic := '1';

  signal cs, we   : std_logic := '0';
  signal aReg     : unsigned(5 downto 0) := (others => '0');
  signal diReg    : unsigned(7 downto 0) := (others => '0');
  signal di       : unsigned(7 downto 0);
  signal diColor  : unsigned(3 downto 0);
  signal do_s     : unsigned(7 downto 0);
  signal vicAddr  : unsigned(13 downto 0);
  signal irq_n    : std_logic;
  signal hs, vs   : std_logic;
  signal colIdx   : unsigned(3 downto 0);
  signal dbgX     : unsigned(9 downto 0);
  signal dbgY     : unsigned(8 downto 0);
  signal vicRefresh, aec, ba, ba_dma, turbo_state : std_logic;
  signal m6569, m6567R8 : std_logic;

  -- write schedule: (line, cycle, register, value)
  type wr_t is record
    line : integer; cyc : integer; reg : integer; val : integer;
  end record;
  type wr_arr is array (natural range <>) of wr_t;

  function mem(a : unsigned(13 downto 0)) return unsigned is
    variable i : integer := to_integer(a);
  begin
    if i >= 16#07F8# and i <= 16#07FF# then return x"80"; end if;  -- sprite pointers -> $2000
    if i >= 16#0400# and i <= 16#07E7# then return x"01"; end if;  -- screen: char 1
    return x"55";
  end function;

  signal rc_mon   : unsigned(2 downto 0);
  signal idle_mon : std_logic;
  signal rx_mon   : unsigned(9 downto 0);
  signal vc_mon   : unsigned(9 downto 0);
  signal cur_line : integer := -1;
  signal cur_cyc  : integer := 0;
  signal frame    : integer := 0;
  signal logging  : boolean := false;
  signal done     : boolean := false;
begin
  m6569   <= '0' when G_NTSC else '1';
  m6567R8 <= '1' when G_NTSC else '0';

  clk <= not clk after 5 ns;

  -- sysCycle replica of fpga64_sid_iec.vhd (EXT0=0 .. VIC3=15, CPU0=16 .. CPUF=31)
  process(clk)
  begin
    if rising_edge(clk) then
      tick <= (tick + 1) mod 32;
    end if;
  end process;

  process(clk)
  begin
    if rising_edge(clk) then
      if tick = 15 then phi <= '1'; end if;        -- sysCycleDef'pred(CYCLE_CPU0)
      if tick = 31 then phi <= '0'; end if;        -- sysCycleDef'high
      enaData <= '0';
      if tick = 14 or tick = 30 then enaData <= '1'; end if;          -- CYCLE_VIC2 / CYCLE_CPUE
      enaPixel <= '0';
      if tick = 14 or tick = 2 or tick = 6 or tick = 10 or
         tick = 18 or tick = 22 or tick = 26 or tick = 30 then enaPixel <= '1'; end if;
    end if;
  end process;

  -- VIC data input as in fpga64_sid_iec: $FF / CPU data while the VIC does not own phi1
  di      <= x"FF" when aec = '0' else mem(vicAddr);
  diColor <= x"F"  when aec = '0' else x"1";

  dut : entity work.video_vicii_656x
    generic map (registeredAddress => true, emulateRefresh => true,
                 emulateLightpen => true, emulateGraphics => true)
    port map (
      clk => clk, phi => phi, enaData => enaData, enaPixel => enaPixel,
      baSync => '0', ba => ba, ba_dma => ba_dma,
      mode6569 => m6569, mode6567old => '0', mode6567R8 => m6567R8, mode6572 => '0',
      turbo_en => '0', turbo_state => turbo_state,
      variant => "10", reset => reset, cs => cs, we => we, lp_n => '1',
      aRegisters => aReg, diRegisters => diReg, di => di, diColor => diColor, do => do_s,
      vicAddr => vicAddr, irq_n => irq_n, hSync => hs, vSync => vs, colorIndex => colIdx,
      debugX => dbgX, debugY => dbgY, vicRefresh => vicRefresh, addrValid => aec);

  peek : block
    alias rc_ext   is <<signal .tb_vic.dut.RowCounter : unsigned(2 downto 0)>>;
    alias idle_ext is <<signal .tb_vic.dut.idle : std_logic>>;
    alias rx_ext   is <<signal .tb_vic.dut.rasterX : unsigned(9 downto 0)>>;
    alias vc_ext   is <<signal .tb_vic.dut.ColCounter : unsigned(9 downto 0)>>;
  begin
    rc_mon   <= rc_ext;
    idle_mon <= idle_ext;
    rx_mon   <= rx_ext;
    vc_mon   <= vc_ext;
  end block;

  -- reset for a few C64 cycles
  process
  begin
    reset <= '1';
    wait for 32 * 10 ns * 20;
    wait until rising_edge(clk) and tick = 31;
    reset <= '0';
    wait;
  end process;

  -- line/cycle counter: cycle 1 = first C64 cycle after RASTER changed;
  -- frame counts the wraps of RASTER to 0
  process(clk)
    variable prevY : integer := -1;
  begin
    if rising_edge(clk) then
      if tick = 0 then
        if to_integer(dbgY) /= prevY then
          cur_cyc <= 1;
          if to_integer(dbgY) = 0 and prevY > 0 then frame <= frame + 1; end if;
          prevY := to_integer(dbgY);
          cur_line <= prevY;
        else
          cur_cyc <= cur_cyc + 1;
        end if;
      end if;
    end if;
  end process;

  logging <= reset = '0' and
             ((frame = 0 and cur_line >= G_FIRST and cur_line <= G_LAST) or
              (G_WRAP and frame = 0 and cur_line >= G_WFIRST) or
              (G_WRAP and frame = 1 and cur_line <= G_WLAST));
  done    <= (G_WRAP and frame = 1 and cur_line > G_WLAST) or
             (not G_WRAP and frame = 0 and cur_line > G_LAST) or frame > 1;

  -- CPU register writes (CPU half of the scheduled cycle: phi = '1', ticks 16..31), frame 0 only
  process(clk)
    constant INIT : wr_arr := (
      (5, 0, 16#18#, 16#14#),          -- VM=$0400, CB=$1000
      (6, 0, 16#11#, G_D011),          -- default $1B: DEN=1, RSEL=1, YSCROLL=3
      (7, 0, 16#01#, G_SPRY), (8, 0, 16#03#, G_SPRY), (9, 0, 16#05#, G_SPRY), (10, 0, 16#07#, G_SPRY),
      (11, 0, 16#09#, G_SPRY), (12, 0, 16#0B#, G_SPRY), (13, 0, 16#0D#, G_SPRY), (14, 0, 16#0F#, G_SPRY),
      (15, 0, 16#12#, G_RCMP mod 256), -- raster compare
      (16, 0, 16#1A#, 16#01#),         -- raster IRQ enable
      (17, 0, 16#15#, G_SMASK),        -- sprite enable
      (18, 0, 16#20#, 14), (19, 0, 16#21#, 6),                      -- border / background colors
      (20, 0, 16#00#, 40), (21, 0, 16#02#, 80), (22, 0, 16#04#, 120), (23, 0, 16#06#, 160),
      (24, 0, 16#08#, 200), (25, 0, 16#0A#, 240), (26, 0, 16#0C#, 24), (27, 0, 16#0E#, 64),
      (28, 0, 16#10#, 16#C0#),                                      -- MSB of X for sprites 6,7
      (29, 0, 16#27#, 1), (30, 0, 16#28#, 2), (31, 0, 16#29#, 3), (32, 0, 16#2A#, 4),
      (33, 0, 16#2B#, 5), (34, 0, 16#2C#, 7), (35, 0, 16#2D#, 8), (36, 0, 16#2E#, 10)
    );
    constant XW : wr_arr := (
      (G_W1_LINE, G_W1_CYC, G_W1_REG, G_W1_VAL),
      (G_W2_LINE, G_W2_CYC, G_W2_REG, G_W2_VAL)
    );
  begin
    if rising_edge(clk) then
      if tick = 15 then                -- phi rises at this edge
        cs <= '0'; we <= '0';
        if frame = 0 then
          for k in INIT'range loop
            if INIT(k).line = cur_line and (cur_cyc = 3) then
              cs <= '1'; we <= '1';
              aReg <= to_unsigned(INIT(k).reg, 6);
              diReg <= to_unsigned(INIT(k).val, 8);
            end if;
          end loop;
          for k in XW'range loop
            if XW(k).line = cur_line and XW(k).cyc = cur_cyc then
              cs <= '1'; we <= '1';
              aReg <= to_unsigned(XW(k).reg, 6);
              diReg <= to_unsigned(XW(k).val, 8);
            end if;
          end loop;
          if G_LATE /= 0 and cur_line = 100 and cur_cyc = G_LATE then
            cs <= '1'; we <= '1';
            aReg <= to_unsigned(16#15#, 6);
            diReg <= x"01";
          end if;
        end if;
      end if;
      if tick = 31 then
        cs <= '0'; we <= '0';
      end if;
    end if;
  end process;

  -- pixel stream dump (one char per pixel, one text line per raster line)
  pix : process
    file fp : text open write_mode is G_PIX;
    variable lp : line;
    variable cur : integer := -1;
    constant HEX : string(1 to 16) := "0123456789ABCDEF";
  begin
    loop
      wait until rising_edge(clk);
      if enaPixel = '1' and logging then
        if cur_line /= cur then
          if cur /= -1 then writeline(fp, lp); end if;
          write(lp, integer'image(cur_line) & ": ");
          cur := cur_line;
        end if;
        if hs = '1' then
          write(lp, character'('h'));
        elsif vs = '1' then
          write(lp, character'('v'));
        else
          write(lp, HEX(to_integer(colIdx) + 1));
        end if;
      end if;
      if not logging and cur /= -1 then
        writeline(fp, lp); cur := -1;
      end if;
    end loop;
  end process;

  -- monitor
  mon : process
    file f : text open write_mode is G_OUT;
    variable l : line;
    variable c0, c1 : string(1 to 6);
    variable m0, m1 : string(1 to 2);
    variable bav : character;
    variable bdv : character;
    variable seen : boolean := false;
    constant HEX : string(1 to 16) := "0123456789ABCDEF";
    function h2(v : unsigned(5 downto 0)) return string is
    begin
      return HEX(to_integer(v(5 downto 4)) + 1) & HEX(to_integer(v(3 downto 0)) + 1);
    end function;
    function cls0(addr : unsigned(13 downto 0); rf : std_logic) return string is
      variable i : integer := to_integer(addr);
      variable s : string(1 to 6) := "      ";
    begin
      if rf = '1' then return "R     "; end if;
      if i >= 16#07F8# and i <= 16#07FF# then
        s := "P" & integer'image(i - 16#07F8#) & "    "; return s;
      end if;
      if i >= 16#2000# and i <= 16#21FF# then return "S     "; end if;
      if i >= 16#1000# and i <= 16#1FFF# then return "G     "; end if;
      if i = 16#3FFF# then return "I     "; end if;
      if i = 16#39FF# then return "E     "; end if;
      return "?     ";
    end function;
    function cls1(addr : unsigned(13 downto 0); valid : std_logic) return string is
      variable i : integer := to_integer(addr);
    begin
      if valid = '0' then return "-     "; end if;
      if i >= 16#0400# and i <= 16#07E7# then return "C     "; end if;
      if i >= 16#2000# and i <= 16#21FF# then return "S     "; end if;
      if i = 16#3FFF# then return "I     "; end if;
      if i = 16#39FF# then return "E     "; end if;
      return "?     ";
    end function;
  begin
    loop
      wait until rising_edge(clk);
      if tick = 12 then                          -- CYCLE_VIC0: VIC RAM access (ramCE)
        c0 := cls0(vicAddr, vicRefresh);
        m0 := "..";
        if c0(1) = 'S' then m0 := h2(vicAddr(5 downto 0)); end if;
      end if;
      if tick = 15 then                          -- CPU samples BA at the edge ending CYCLE_VIC3
        if ba = '0' then bav := '0'; else bav := '1'; end if;
        if ba_dma = '1' then bdv := '1'; else bdv := '0'; end if;
      end if;
      if tick = 28 then                          -- CYCLE_CPUC: CPU-half RAM access
        c1 := cls1(vicAddr, aec);
        m1 := "..";
        if c1(1) = 'S' then m1 := h2(vicAddr(5 downto 0)); end if;
      end if;
      if tick = 31 and logging then
        write(l, string'("L=") & integer'image(cur_line) & " C=" & integer'image(cur_cyc) &
                 " BA=" & bav & " BD=" & bdv & " P1=" & c0(1 to 2) & " P2=" & c1(1 to 1) &
                 " RC=" & integer'image(to_integer(rc_mon)) & " IDLE=" & std_logic'image(idle_mon)(2) &
                 " IRQ=" & std_logic'image(irq_n)(2) & " X8=" & integer'image(to_integer(rx_mon(9 downto 3))) &
                 " VC=" & integer'image(to_integer(vc_mon)) & " M1=" & m0 & " M2=" & m1);
        writeline(f, l);
        seen := true;
      end if;
      if seen and done and tick = 31 then
        finish;
      end if;
    end loop;
  end process;
end architecture;
