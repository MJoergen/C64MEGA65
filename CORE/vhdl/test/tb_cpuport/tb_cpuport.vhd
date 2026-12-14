----------------------------------------------------------------------------------------------------
-- The RAM under the CPU port (GitHub issue #272)
--
-- A 6510 write to $0000 or $0001 goes into the port of the CPU. The CPU does not drive the data bus
-- in such a cycle, so the RAM cell underneath is written with what the bus still holds from the
-- first half of the cycle: the byte that the VIC-II fetched. fpga64_sid_iec.vhd models that in the
-- assignment of ramDout.
--
-- DUT: rtl/fpga64_sid_iec.vhd of CORE/C64_MiSTerMEGA65 with the real T65, VIC-II, bus logic (PLA,
-- BASIC, KERNAL and character ROM) and color RAM; CIA and SID are the VHDL stand-ins of
-- ../tb_turbo/tb_turbo_stubs.vhd (registers and ports, no timers, no interrupts). Around it:
--   * the 64 KB RAM of mega65.vhd: start contents of CORE/ram_init.hex, read-first, one clock of
--     latency, written while ramCE and ramWE (c64_ram_we_o of main.vhd) with ramDout
--   * the lines of CIA 1 as keyboard.vhd returns them while no key is pressed and no joystick is
--     connected: the inputs of a port are its outputs (the light pen input of the VIC-II is bit 4
--     of port B, which the first test program uses to find the raster position)
--
-- The bench lets the KERNAL start (standard ROM, reset to the READY prompt), then puts the program
-- G_PRG into the RAM, sets the pointers of BASIC as prg_loader.vhd does and types G_START with
-- RETURN into the keyboard buffer. G_RUN_MS later it reports and stops.
--
-- What the bench checks itself (lines "TB: ..."; run.sh makes the verdict per source set):
--   * rule: for every CPU write to $0000/$0001 that reaches the RAM, the bench compares the stored
--     byte with the VIC-II's byte of that cycle, which it derives on its own: the address at
--     ramAddr in the last clock of the VIC half (the bench follows the cycle with the PHI2 output)
--     and its own copy of the RAM and of the character ROM. Counted in "match" and "mismatch".
--     The same comparison in every clock in which the core shows such a write (ramWE), counted in
--     "bus_clocks" and "bus_wrong": main.vhd puts ramDout on the data lines of the hardware
--     cartridge port for the whole write cycle.
--   * dma (G_DMA): the bench becomes DMA master like an REU, writes $5A to $0000 and $C3 to $0001,
--     reads both back, writes $A6 to $0000 and gives the bus back. DMA writes must store the byte
--     of the master, and DMA reads see the RAM, not the port. The request and the state of the
--     core are apart twice: the request comes in the middle of a cycle in which the CPU writes
--     its port (still a CPU write: the VIC-II's byte), and it ends in the middle of the cycle of
--     the last DMA write (still a DMA write: the byte of the master). Without the turbo the
--     request comes in the first of the two write cycles of INC or DEC, so the CPU is stopped
--     with its second write pending ("pending_write_after_dma").
--   * hash: every output of the core in every clock goes into a hash, printed and restarted once
--     per frame. ramDout goes into it in every clock in which the core writes (ramWE), except for
--     CPU writes to $0000/$0001, and dma_din (the data bus as the CPU sees it) except while the
--     RAM delivers one of these two cells. Two source sets that differ only in the data of such
--     writes give the same hashes, as long as nothing uses the two RAM cells (the VIC-II or a
--     DMA master could read them).
--   * the verdict of the program: CPU writes to $D7FF (the VICE test programs write $00 for
--     "passed" and $FF for "failed") and the last value written to the border color $D020.
--   * at the end: the RAM cells $0000 and $0001, and a hash of the RAM without these two.
--
-- Generics: see below. Needed in the working directory: roms/*.mif.hex (the ROMs of the core) and
-- ram_init.hex. The programs are text files with one hex byte per line, the two bytes of the load
-- address first (a .prg through "xxd -p -c1").
--
-- nvc 1.21. run.sh applies three simulator patches to copies of the sources: the two of tb_turbo,
-- and the power-up value of the refresh counter of the VIC-II (without it the addresses of the
-- refresh accesses are undefined during the first frame).
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use std.textio.all;
use std.env.all;

entity tb_cpuport is
   generic (
      G_PRG     : string  := "";         -- program file; "" = none (the bench only types G_START)
      G_START   : string  := "RUN";      -- typed at the READY prompt, followed by RETURN
      G_NTSC    : boolean := false;      -- false: PAL (6569), true: NTSC (6567R8)
      G_TURBO   : natural := 0;          -- 0 = off; 1, 2, 3 = always on with 2, 3, 4 CPU cycles per cycle
      G_RUN_MS  : natural := 400;        -- time from the start of the program to the report
      G_DMA     : boolean := false;      -- DMA writes and reads at $0000/$0001, G_RUN_MS / 2 after the start
      G_BOOT_MS : natural := 4000;       -- watchdog for the start of the KERNAL
      G_TRACE_FROM_US : natural := 0;    -- trace.txt: one line per clock with the values that go into
      G_TRACE_TO_US   : natural := 0     -- the hash, from and to these times (0, 0: no trace)
   );
end entity tb_cpuport;

architecture sim of tb_cpuport is

   function sel(c : boolean; a, b : time) return time is
   begin
      if c then return a; else return b; end if;
   end function;

   function sel(c : boolean; a, b : natural) return natural is
   begin
      if c then return a; else return b; end if;
   end function;

   -- clk_main: 31.527778 MHz in PAL, 32.727273 MHz in NTSC (CORE_CLK_SPEED_PAL/_NTSC of globals.vhd)
   constant TCLK      : time    := sel(G_NTSC, 30556 ps, 31718 ps);
   constant CLK_SPEED : natural := sel(G_NTSC, 32_727_273, 31_527_778);

   type mem_t is array (natural range <>) of unsigned(7 downto 0);

   -- text file with one hex byte per line; returns the number of bytes in "n"
   procedure load_hex(name : in string; m : out mem_t; n : out natural) is
      file f     : text;
      variable st : file_open_status;
      variable l : line;
      variable w : std_logic_vector(7 downto 0);
      variable i : natural := 0;
   begin
      m := (m'range => x"00");
      file_open(st, f, name, read_mode);
      assert st = open_ok report "TB_ERROR: cannot open " & name severity failure;
      while not endfile(f) and i < m'length loop
         readline(f, l);
         if l'length > 0 then
            hread(l, w);
            m(m'low + i) := unsigned(w);
            i := i + 1;
         end if;
      end loop;
      file_close(f);
      n := i;
   end procedure;

   function hex(v : unsigned) return string is
   begin
      return to_hstring(std_logic_vector(v));
   end function;

   signal clk        : std_logic := '0';
   signal stop_clk   : boolean   := false;
   signal reset_n    : std_logic := '0';

   -- RAM bus of the core
   signal ram_addr   : unsigned(15 downto 0);
   signal ram_din    : unsigned(7 downto 0) := x"00";
   signal ram_dout   : unsigned(7 downto 0);
   signal ram_ce     : std_logic;
   signal ram_we     : std_logic;

   -- other outputs of the core (for the hash) and what the bench drives
   signal cia1_pa    : std_logic_vector(7 downto 0);
   signal cia1_pb    : std_logic_vector(7 downto 0);
   signal turbo_mode : std_logic_vector(1 downto 0);
   signal turbo_speed: std_logic_vector(1 downto 0);
   signal ntsc       : std_logic;
   signal pause_out, io_cycle, ext_cycle, refresh : std_logic;
   signal hsync, vsync : std_logic;
   signal vr, vg, vb : unsigned(7 downto 0);
   signal nmi_ack, ba, roml, romh, umax_romh, umax_nomap, ioe, iof : std_logic;
   signal dotclk, phi2, cpu_deferred : std_logic;
   signal dma_req    : std_logic := '0';
   signal dma_cycle  : std_logic;
   signal dma_addr   : unsigned(15 downto 0) := (others => '0');
   signal dma_dout   : unsigned(7 downto 0) := (others => '0');
   signal dma_din    : unsigned(7 downto 0);
   signal dma_we     : std_logic := '0';
   signal audio_l, audio_r : std_logic_vector(17 downto 0);
   signal user_pb    : unsigned(7 downto 0);
   signal pa2, pc2_n, sp2, sp1, cnt2, cnt1 : std_logic;
   signal iec_data, iec_clk, iec_atn, cass_motor, cass_write : std_logic;
   signal rom_do     : std_logic_vector(7 downto 0);

   -- the bench's view of the C64 cycle: position of the clock period in the cycle, 0 = CYCLE_EXT0,
   -- 15 = CYCLE_VIC3 (last clock of the VIC half), 16 = CYCLE_CPU0, 28 = CYCLE_CPUC, 31 = CYCLE_CPUF
   signal pos        : natural range 0 to 31 := 0;
   signal pos_valid  : boolean := false;
   signal phi2_d     : std_logic := '0';

   -- requests of the stimulus process to the RAM process
   signal inject     : boolean := false;
   signal injected   : boolean := false;
   signal at_prompt  : boolean := false;
   signal report_req : boolean := false;
   signal reported   : boolean := false;

begin

   clk <= not clk after TCLK / 2 when not stop_clk;

   ntsc        <= '1' when G_NTSC else '0';
   turbo_mode  <= "10" when G_TURBO > 0 else "00";
   turbo_speed <= "00" when G_TURBO <= 1 else "01" when G_TURBO = 2 else "10";

   ---------------------------------------------------------------------------------------------
   -- DUT
   ---------------------------------------------------------------------------------------------
   dut : entity work.fpga64_sid_iec
      port map (
         clk32         => clk,
         clk32_speed   => CLK_SPEED,
         reset_n       => reset_n,
         bios          => "01",                    -- standard ROM
         pause         => '0',
         pause_out     => pause_out,
         cia1_pa_i     => cia1_pa,                 -- keyboard.vhd without a key and without a joystick
         cia1_pa_o     => cia1_pa,
         cia1_pb_i     => cia1_pb,
         cia1_pb_o     => cia1_pb,
         ramAddr       => ram_addr,
         ramDin        => ram_din,
         ramDout       => ram_dout,
         ramCE         => ram_ce,
         ramWE         => ram_we,
         io_cycle      => io_cycle,
         ext_cycle     => ext_cycle,
         refresh       => refresh,
         cia_mode      => '0',
         turbo_mode    => turbo_mode,
         turbo_speed   => turbo_speed,
         sim_crt_i     => '0',
         ntscMode      => ntsc,
         hsync         => hsync,
         vsync         => vsync,
         r             => vr,
         g             => vg,
         b             => vb,
         game          => '1',                     -- no cartridge
         exrom         => '1',
         io_rom        => '0',
         io_ext        => '0',
         io_data       => x"FF",
         irq_n         => '1',
         nmi_n         => '1',
         nmi_ack       => nmi_ack,
         ba            => ba,
         romL          => roml,
         romH          => romh,
         UMAXromH      => umax_romh,
         UMAXnomap     => umax_nomap,
         IOE           => ioe,
         IOF           => iof,
         dotclk        => dotclk,
         phi2          => phi2,
         cpu_deferred  => cpu_deferred,
         dma_req       => dma_req,
         dma_cycle     => dma_cycle,
         dma_addr      => dma_addr,
         dma_dout      => dma_dout,
         dma_din       => dma_din,
         dma_we        => dma_we,
         dma_grace     => '0',
         irq_ext_n     => '1',
         pot1          => x"FF",
         pot2          => x"FF",
         pot3          => x"FF",
         pot4          => x"FF",
         audio_l       => audio_l,
         audio_r       => audio_r,
         sid_filter    => "11",
         sid_ver       => "00",
         sid_mode      => "000",
         sid_cfg       => "0000",
         sid_ld_clk    => '0',
         sid_ld_addr   => (others => '0'),
         sid_ld_data   => (others => '0'),
         sid_ld_wr     => '0',
         pb_i          => x"FF",
         pb_o          => user_pb,
         pa2_i         => '1',
         pa2_o         => pa2,
         pc2_n_o       => pc2_n,
         flag2_n_i     => '1',
         sp2_i         => '1',
         sp2_o         => sp2,
         sp1_i         => '1',
         sp1_o         => sp1,
         cnt2_i        => '1',
         cnt2_o        => cnt2,
         cnt1_i        => '1',
         cnt1_o        => cnt1,
         iec_data_o    => iec_data,
         iec_data_i    => '1',
         iec_clk_o     => iec_clk,
         iec_clk_i     => '1',
         iec_atn_o     => iec_atn,
         cass_motor    => cass_motor,
         cass_write    => cass_write,
         cass_sense    => '1',
         cass_read     => '1',
         c64rom_clk_i  => clk,
         c64rom_we_i   => '0',
         c64rom_addr_i => (others => '0'),
         c64rom_data_i => (others => '0'),
         c64rom_data_o => rom_do
      );

   ---------------------------------------------------------------------------------------------
   -- Position in the C64 cycle, from the PHI2 output: the core sets PHI2 in CYCLE_CPU0, so the
   -- first clock period in which PHI2 is high is CYCLE_CPU1 (position 17)
   ---------------------------------------------------------------------------------------------
   pos_proc : process (clk)
   begin
      if rising_edge(clk) then
         phi2_d <= phi2;
         if phi2 = '1' and phi2_d = '0' then
            assert not pos_valid or pos = 17
               report "TB_ERROR: PHI2 rises at position " & integer'image(pos) severity failure;
            pos       <= 18;
            pos_valid <= true;
         else
            pos <= (pos + 1) mod 32;
         end if;
      end if;
   end process;

   ---------------------------------------------------------------------------------------------
   -- RAM, monitors and the report
   ---------------------------------------------------------------------------------------------
   ram_proc : process (clk)
      variable mem       : mem_t(0 to 65535);
      variable chargen   : mem_t(0 to 4095);
      variable prg       : mem_t(0 to 65535);
      variable nmem, nchar, nprg : natural := 0;
      variable loaded    : boolean := false;
      variable l         : line;
      variable a         : natural;
      variable a_ok      : boolean;
      variable n_xaddr   : natural := 0;
      variable a_prev    : natural := 65535;    -- address of the clock before: what ramDin belongs to
      variable d         : unsigned(7 downto 0);

      -- the VIC-II's byte of the current cycle, derived by the bench
      variable phi1      : unsigned(7 downto 0) := x"00";
      variable phi1_ok   : boolean := false;

      -- rule monitor
      variable n_port, n_match, n_mismatch : natural := 0;
      variable n_port0, n_port1            : natural := 0;
      variable n_char, n_ram               : natural := 0;   -- matches by source of the VIC-II's byte
      variable phi1_char                   : boolean := false;
      variable n_dma_wr, n_dma_bad         : natural := 0;
      variable n_port_req                  : natural := 0;   -- CPU writes to the port under a pending DMA request
      variable n_bus, n_bus_bad            : natural := 0;   -- clocks of CPU write cycles to the port
      variable first_mis                   : boolean := true;

      -- verdict of the program
      variable n_d7ff, n_d7ff_00, n_d7ff_ff : natural := 0;
      variable last_d7ff : unsigned(7 downto 0) := x"EE";
      variable border    : unsigned(3 downto 0) := x"E";
      variable we_d      : std_logic := '0';

      -- hash of all outputs: four independent 31 bit hashes (Lehmer steps without overflow)
      constant M         : integer := 2147483647;
      type h_t is array (0 to 3) of integer;
      variable h         : h_t := (1, 2, 3, 4);
      variable v, w      : h_t;
      file trace_f       : text;
      variable trace_on  : boolean := false;
      variable frame     : natural := 0;
      variable vsync_d   : std_logic := '0';
      variable t         : integer;

      procedure mix(variable s : inout integer; x : in integer) is
         variable r : integer;
      begin
         -- s := (16807 * s + x) mod M, Schrage's method: no intermediate value leaves 31 bits
         r := 16807 * (s mod 127773) - 2836 * (s / 127773);
         if r < 0 then
            r := r + M;
         end if;
         if r >= M - x then
            r := r - (M - x);
         else
            r := r + x;
         end if;
         s := r;
      end procedure;

      function b2i(b : std_logic) return integer is
      begin
         if b = '1' then return 1; elsif b = '0' then return 0; else return 2; end if;
      end function;

      function u2i(u : unsigned) return integer is
      begin
         if is_x(std_logic_vector(u)) then return 2 ** u'length - 1; else return to_integer(u); end if;
      end function;
   begin
      if rising_edge(clk) then
         if not loaded then
            load_hex("ram_init.hex", mem, nmem);
            load_hex("roms/chargen.mif.hex", chargen, nchar);
            assert nmem = 65536 and nchar = 4096
               report "TB_ERROR: ram_init.hex or chargen.mif.hex incomplete" severity failure;
            if G_PRG'length > 0 then
               load_hex(G_PRG, prg, nprg);
               assert nprg > 2 report "TB_ERROR: program file empty" severity failure;
            end if;
            loaded := true;
         end if;

         -- An address with an undefined bit reads undefined data and is counted once the C64 runs:
         -- the bench must never answer it with the contents of a cell.
         a_ok := not is_x(std_logic_vector(ram_addr));
         a    := 0;
         if a_ok then
            a := to_integer(ram_addr);
         elsif pos_valid and reset_n = '1' then
            n_xaddr := n_xaddr + 1;
         end if;

         -- The VIC-II's byte of this cycle. The core takes it at the end of CYCLE_VIC3; the bench
         -- takes the address that the core shows in that clock and looks the byte up itself:
         -- character ROM for $1000-$1FFF of the video banks 0 and 2 (no cartridge here), RAM
         -- otherwise.
         if pos_valid and pos = 15 then
            phi1_ok := a_ok;
            if not a_ok then
               phi1 := (others => 'X');
            elsif ram_addr(14 downto 12) = "001" then
               phi1      := chargen(to_integer(ram_addr(11 downto 0)));
               phi1_char := true;
            else
               phi1      := mem(a);
               phi1_char := false;
            end if;
         end if;

         -- The data output in every clock of a CPU write cycle to the port: the VIC-II's byte
         if a_ok and a < 2 and ram_we = '1' and dma_cycle = '0' then
            n_bus := n_bus + 1;
            if not (phi1_ok and ram_dout = phi1) then
               n_bus_bad := n_bus_bad + 1;
            end if;
         end if;

         -- RAM write: c64_ram_we_o <= c64_ram_ce and c64_ram_we in main.vhd
         if not a_ok then
            assert not (ram_ce = '1' and ram_we = '1' and reset_n = '1')
               report "TB_ERROR: RAM write with an undefined address" severity failure;
            ram_din <= (others => 'X');
         elsif ram_ce = '1' and ram_we = '1' then
            if a < 2 then
               if dma_cycle = '1' then
                  -- a DMA master drives the data bus itself
                  n_dma_wr := n_dma_wr + 1;
                  if ram_dout /= dma_dout then
                     n_dma_bad := n_dma_bad + 1;
                  end if;
               else
                  n_port := n_port + 1;
                  if a = 0 then n_port0 := n_port0 + 1; else n_port1 := n_port1 + 1; end if;
                  if dma_req = '1' then n_port_req := n_port_req + 1; end if;
                  if phi1_ok and ram_dout = phi1 then
                     n_match := n_match + 1;
                     if phi1_char then n_char := n_char + 1; else n_ram := n_ram + 1; end if;
                  else
                     n_mismatch := n_mismatch + 1;
                     if first_mis then
                        first_mis := false;
                        write(l, string'("TB: first_mismatch time_us=") & integer'image(now / 1 us)
                              & " addr=" & integer'image(a) & " stored=" & hex(ram_dout)
                              & " vic=" & hex(phi1) & " pos=" & integer'image(pos));
                        writeline(output, l);
                     end if;
                  end if;
               end if;
            end if;
            ram_din <= mem(a);                  -- read-first: the old contents
            mem(a) := ram_dout;
         else
            -- one clock of latency (tdp_ram of mega65.vhd, port A)
            ram_din <= mem(a);
         end if;

         -- verdict of the program: CPU writes to $D7FF and to the border color
         if ram_we = '1' and we_d = '0' and dma_cycle = '0' then
            if ram_addr = x"D7FF" then
               n_d7ff    := n_d7ff + 1;
               last_d7ff := ram_dout;
               if ram_dout = x"00" then n_d7ff_00 := n_d7ff_00 + 1; end if;
               if ram_dout = x"FF" then n_d7ff_ff := n_d7ff_ff + 1; end if;
            end if;
         end if;
         if ram_we = '1' and pos = 28 and ram_addr = x"D020" and dma_cycle = '0' then
            border := ram_dout(3 downto 0);
         end if;
         we_d := ram_we;

         -- BASIC waits for a key at $E5CD (LDA $C6), and READY. stands in line 5 of the screen
         if pos = 28 and ram_addr = x"E5CD" and ram_we = '0' and not at_prompt then
            if mem(16#04C8#) = x"12" and mem(16#04C9#) = x"05" and mem(16#04CA#) = x"01" and
               mem(16#04CB#) = x"04" and mem(16#04CC#) = x"19" and mem(16#04CD#) = x"2E" then
               at_prompt <= true;
            end if;
         end if;

         -- put the program into the RAM and type the start command
         if inject and not injected then
            if nprg > 2 then
               a := to_integer(prg(1)) * 256 + to_integer(prg(0));
               for i in 2 to nprg - 1 loop
                  mem(a + i - 2) := prg(i);
               end loop;
               a := a + nprg - 2;                               -- address after the last byte
               d := to_unsigned(a mod 256, 8);
               -- BASIC pointers as prg_loader.vhd sets them
               mem(16#2B#) := x"01"; mem(16#2C#) := x"08";      -- TXT
               mem(16#AC#) := x"00"; mem(16#AD#) := x"00";      -- SAVE START
               mem(16#2D#) := d; mem(16#2E#) := to_unsigned(a / 256, 8);   -- VAR
               mem(16#2F#) := d; mem(16#30#) := to_unsigned(a / 256, 8);   -- ARY
               mem(16#31#) := d; mem(16#32#) := to_unsigned(a / 256, 8);   -- STR
               mem(16#AE#) := d; mem(16#AF#) := to_unsigned(a / 256, 8);   -- LOAD END
               mem(16#BA#) := x"08";
            end if;
            for i in G_START'range loop
               mem(16#0277# + i - G_START'low) := to_unsigned(character'pos(G_START(i)), 8);
            end loop;
            mem(16#0277# + G_START'length) := x"0D";
            mem(16#C6#) := to_unsigned(G_START'length + 1, 8);
            injected <= true;
         end if;

         -- hash of all outputs, one step per clock
         if ram_we = '1' and not (ram_addr(15 downto 1) = 0 and dma_cycle = '0') then
            t := u2i(ram_dout);
         else
            t := 256;
         end if;
         v(0) := u2i(ram_addr) * 4 + b2i(ram_ce) * 2 + b2i(ram_we);
         v(1) := u2i(vr) * 65536 + u2i(vg) * 256 + u2i(vb);
         v(2) := t * 32768 + b2i(hsync) * 16384 + b2i(vsync) * 8192 + b2i(ba) * 4096 + b2i(roml) * 2048
                 + b2i(romh) * 1024 + b2i(umax_romh) * 512 + b2i(umax_nomap) * 256 + b2i(ioe) * 128
                 + b2i(iof) * 64 + b2i(dotclk) * 32 + b2i(phi2) * 16 + b2i(cpu_deferred) * 8
                 + b2i(dma_cycle) * 4 + b2i(io_cycle) * 2 + b2i(ext_cycle);
         v(3) := u2i(unsigned(cia1_pa)) * 65536 + u2i(unsigned(cia1_pb)) * 256 + u2i(user_pb);
         -- dma_din is the data bus as the CPU and a DMA master see it. While the RAM delivers one
         -- of the two cells under the port, it shows their contents (the CPU itself reads its
         -- port then), so it is left out there like the data of the writes to them.
         if a_prev < 2 then
            t := 256;
         else
            t := u2i(dma_din);
         end if;
         w(0) := t * 65536 + u2i(unsigned(rom_do)) * 256
                 + b2i(refresh) * 128 + b2i(nmi_ack) * 64 + b2i(pause_out) * 32 + b2i(pa2) * 16
                 + b2i(pc2_n) * 8 + b2i(iec_data) * 4 + b2i(iec_clk) * 2 + b2i(iec_atn);
         w(1) := b2i(sp1) * 32 + b2i(sp2) * 16 + b2i(cnt1) * 8 + b2i(cnt2) * 4
                 + b2i(cass_motor) * 2 + b2i(cass_write);
         w(2) := u2i(unsigned(audio_l));
         w(3) := u2i(unsigned(audio_r));
         for i in 0 to 3 loop
            mix(h(i), v(i));
            mix(h(i), w(i));
         end loop;

         if G_TRACE_TO_US > 0 and now >= G_TRACE_FROM_US * 1 us and now < G_TRACE_TO_US * 1 us then
            if not trace_on then
               file_open(trace_f, "trace.txt", write_mode);
               trace_on := true;
            end if;
            write(l, integer'image(now / 1 ns) & " pos=" & integer'image(pos) & " addr_ce_we=" & integer'image(v(0))
                  & " rgb=" & integer'image(v(1)) & " dout_ctl=" & integer'image(v(2))
                  & " cia=" & integer'image(v(3)) & " din_misc=" & integer'image(w(0))
                  & " ser=" & integer'image(w(1)) & " au=" & integer'image(w(2)) & "," & integer'image(w(3)));
            writeline(trace_f, l);
         end if;

         a_prev := 65535;
         if a_ok then
            a_prev := a;
         end if;

         if vsync = '1' and vsync_d = '0' then
            frame := frame + 1;
            write(l, string'("H ") & integer'image(frame) & " " & integer'image(h(0)) & " "
                  & integer'image(h(1)) & " " & integer'image(h(2)) & " " & integer'image(h(3)));
            writeline(output, l);
            h := (1, 2, 3, 4);                  -- every line stands for one frame
         end if;
         vsync_d := vsync;

         -- the report
         if report_req and not reported then
            write(l, string'("TB: rule port_writes=") & integer'image(n_port)
                  & " at0=" & integer'image(n_port0) & " at1=" & integer'image(n_port1)
                  & " match=" & integer'image(n_match) & " mismatch=" & integer'image(n_mismatch)
                  & " match_char_rom=" & integer'image(n_char) & " match_ram=" & integer'image(n_ram)
                  & " xaddr=" & integer'image(n_xaddr)
                  & " bus_clocks=" & integer'image(n_bus) & " bus_wrong=" & integer'image(n_bus_bad));
            writeline(output, l);
            write(l, string'("TB: dma_writes=") & integer'image(n_dma_wr)
                  & " dma_wrong=" & integer'image(n_dma_bad)
                  & " port_writes_under_request=" & integer'image(n_port_req));
            writeline(output, l);
            write(l, string'("TB: verdict d7ff_writes=") & integer'image(n_d7ff)
                  & " d7ff_00=" & integer'image(n_d7ff_00) & " d7ff_ff=" & integer'image(n_d7ff_ff)
                  & " d7ff_last=" & hex(last_d7ff) & " border=" & integer'image(to_integer(border)));
            writeline(output, l);
            write(l, string'("TB: ram 0000=") & hex(mem(0)) & " 0001=" & hex(mem(1))
                  & " 07E7=" & hex(mem(16#07E7#)) & " 0400=" & hex(mem(16#0400#)) & hex(mem(16#0401#))
                  & hex(mem(16#0402#)) & hex(mem(16#0403#)));
            writeline(output, l);
            -- the RAM without $0000/$0001
            h := (5, 6, 7, 8);
            for i in 2 to 65535 loop
               mix(h(i mod 4), to_integer(mem(i)) + 256 * (i mod 256));
            end loop;
            write(l, string'("TB: ramhash ") & integer'image(h(0)) & " " & integer'image(h(1)) & " "
                  & integer'image(h(2)) & " " & integer'image(h(3)) & " frames=" & integer'image(frame));
            writeline(output, l);
            reported <= true;
         end if;
      end if;
   end process;

   ---------------------------------------------------------------------------------------------
   -- Stimulus
   ---------------------------------------------------------------------------------------------
   stim : process
      variable l : line;

      -- One DMA cycle. The bench calls this right after the end of a C64 cycle (or before it has
      -- the bus), so address, data and direction are stable for the whole next cycle. It waits
      -- for a cycle that the core gives to the DMA master (dma_cycle in CYCLE_CPU0; the VIC-II
      -- may take cycles in between), takes the read data at the end of CYCLE_CPUE, where the
      -- CPU would take it, and returns at the end of the cycle.
      -- "last": the request ends in the middle of this cycle, which stays a DMA cycle (the core
      -- takes the request at two points early in a cycle).
      procedure dma_op(a : in natural; we : in std_logic; d : in natural; variable q : out unsigned(7 downto 0);
                       last : in boolean := false) is
      begin
         dma_addr <= to_unsigned(a, 16);
         dma_dout <= to_unsigned(d, 8);
         dma_we   <= we;
         loop
            wait until rising_edge(clk) and pos = 16;
            exit when dma_cycle = '1';
         end loop;
         if last then
            wait until rising_edge(clk) and pos = 20;
            dma_req <= '0';
         end if;
         wait until rising_edge(clk) and pos = 30;
         q := dma_din;
         wait until rising_edge(clk) and pos = 31;
      end procedure;

      variable q0, q1, qd : unsigned(7 downto 0);
      variable rd_before  : boolean := false;     -- the cycle before read $0000 or $0001
      variable rd_addr0   : std_logic := '0';
      variable pending    : natural := 0;
   begin
      reset_n <= '0';
      wait for 200 * TCLK;
      wait until rising_edge(clk);
      reset_n <= '1';

      -- the KERNAL starts and BASIC shows READY.
      wait until at_prompt for G_BOOT_MS * 1 ms;
      if not at_prompt then
         write(l, string'("TB: boot ready=0"));
         writeline(output, l);
         stop_clk <= true;
         wait;
      end if;
      write(l, string'("TB: boot ready=1 time_ms=") & integer'image(now / 1 ms));
      writeline(output, l);

      wait until rising_edge(clk);
      inject <= true;
      wait until injected;

      if G_DMA then
         wait for (G_RUN_MS / 2) * 1 ms;
         -- The request comes in the middle of a cycle. Without the turbo the bench picks the first
         -- of the two write cycles of INC or DEC on the port: a write to $0000/$0001 after a read of
         -- the same address (the address and the write strobe are out from CYCLE_CPU0 on, the write
         -- itself is at CYCLE_CPUC). This write is still the CPU's, and the CPU is then stopped
         -- with its second write pending. With the turbo the CPU writes one clock after its
         -- address appears, so the bench cannot pick.
         loop
            wait until rising_edge(clk) and pos = 20;
            exit when G_TURBO > 0 or (ram_we = '1' and ram_addr(15 downto 1) = 0 and dma_cycle = '0'
                                      and rd_before and ram_addr(0) = rd_addr0);
            rd_before := ram_we = '0' and ram_addr(15 downto 1) = 0;
            rd_addr0  := ram_addr(0);
         end loop;
         dma_req <= '1';
         dma_op(0, '1', 16#5A#, qd);
         dma_op(1, '1', 16#C3#, qd);
         dma_op(0, '0', 0, q0);
         dma_op(1, '0', 0, q1);
         dma_op(0, '1', 16#A6#, qd, last => true);
         dma_we  <= '0';
         -- the cycle after the DMA: the second write of INC or DEC, which the CPU still owed
         wait until rising_edge(clk) and pos = 20;
         if ram_we = '1' and ram_addr(15 downto 1) = 0 and dma_cycle = '0' then
            pending := 1;
         end if;
         write(l, string'("TB: dma read0=") & hex(q0) & " read1=" & hex(q1)
               & " pending_write_after_dma=" & integer'image(pending));
         writeline(output, l);
         wait for (G_RUN_MS - G_RUN_MS / 2) * 1 ms;
      else
         wait for G_RUN_MS * 1 ms;
      end if;

      wait until rising_edge(clk);
      report_req <= true;
      wait until reported;
      write(l, string'("TB: end time_ms=") & integer'image(now / 1 ms));
      writeline(output, l);
      stop_clk <= true;
      wait;
   end process;

end architecture sim;
