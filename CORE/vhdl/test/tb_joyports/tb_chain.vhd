----------------------------------------------------------------------------------
-- Bi-directional joystick ports (GitHub issue #98): the chain from the CIA to the pins and back
--
--    tb_cia_model (CIA 1: ports, strobes, reset) --pa_out, pb_out--> keyboard (DUT)
--       --joy_*_n_o--> debouncer (DUT) --sock_pull--> tb_pin x 10 <--> device models
--       --pins--> debouncer --dbnce_joy*--> keyboard --cia1_pai_o, cia1_pbi_o--> CIA pa_in, pb_in
--
-- The connections between the CIA and keyboard.vhd are those of main.vhd and fpga64_sid_iec.vhd (the
-- lines marked "--SRC <file>|" are checked by run.sh). A "CPU" process performs bus cycles on the CIA
-- with the cycle counts of the real routines: every instruction is a number of cycles without an
-- access to the CIA followed by the cycle that accesses it (6502 timing, no page crossings).
--
-- Checked in every clock cycle, in every part:
--   * the ten outputs of keyboard.vhd against the model of SPEC.md section 3 (flag set at the first
--     edge at which the CIA shows bits 0 to 4 of both ports at '1'; '1' while the flag is '0', the CIA
--     bit otherwise, in and out of reset)
--   * the pin outputs of the debouncer: the outputs of keyboard.vhd one clock cycle earlier, port 1
--     on the socket that the port switcher connects to it
--
-- Parts (G_PART); G_FLIP is the port switcher, G_PORT the C64 port of the device:
--   guard     power-up with the CIA's registers at 0 until its first enableCia_p, with and without
--             the C64 in reset at the start; then 256 resets while a program pulls all ten lines, at
--             every phase of the C64 cycle, of 1 to 31, 32 to 64 and 65 to 200 clock cycles: through
--             a reset that reaches the CIA (always one of at least 32 clock cycles) every pin changes
--             exactly once, to released, at the latest 66 clock cycles after the start of the reset,
--             and stays released; through a reset that does not reach the CIA no pin changes
--             (SPEC.md section 7 item 6); reports the longest time to the release
--   snes      a SNES pad as the Trap Them controller (two CD4021 shift registers: latch on pin 6,
--             clock on pin 4, data on pin 3) read with the routine of Joyride (display-trapthem.s):
--             no button, all, each alone, random patterns; released lines rise within 2 us (item 7)
--   multijoy  MultiJoy (74LS138 and diodes, the device only pulls low), the routine of Joyride
--             (multijoy.s): the address on one C64 port, the joystick read 4 cycles after the write
--             on the other; eight joysticks with different states; G_VARIANT 0 the original (control
--             on C64 port 1), 1 the Protovision variant; control lines rise within 1 us (TTL inputs
--             of the 74LS138), data lines within 2 us (item 8)
--   keypad    the Atari CX21 keypad (A2600-Keyboard) on C64 port 1, the routine of Joyride
--             (keypad-cx21.s, extra_read_pots): rows on bits 0 to 3, the third column on the fire line
--             read as Joyride does; the two other columns are checked as the levels of the paddle pins
--             at the moment Joyride reads the SID (item 9)
--   protopad  the handshake of the Protopad (display-protopad.s): the five lines low, bits 0 to 2
--             released, read 10 cycles later: low with a pad, high with a released passive joystick;
--             with a pad also the four groups of three buttons that follow the toggles of bit 3
--             (item 10)
--   kernal    the keyboard scan of the KERNAL (SCNKEY: $00 to $DC00, $DC01 read 4 cycles later, the
--             column walk with the double reads of $DC01) between reads of $DC00 and $DC01 of a
--             program, with a joystick on C64 port 2 that changes at random and keys pressed at
--             random: every read equals what keyboard_ref (8398d05) returns for the same CIA outputs
--             and keys and the joystick without any delay (a bit whose joystick line changed less
--             than its rise time plus 4 clock cycles before the sample may have either value); the
--             pins of the socket of C64 port 2 show the scan, those of the other socket stay
--             released (item 11)
--   filter    the five lines of C64 port 2 held low for 5 ms by the program, released, read four
--             cycles later with a released joystick: all released (item 12)
--   timing    the numbers of RESEARCH-board.md section 10 and SPEC.md section 4.2, measured in the
--             model: the write, the change of pa_out, the pin, the sample of the read 4 cycles later;
--             the longest rise time of a released line that the read still sees as high (a sweep);
--             the read 2 cycles after the write (turbo) gets the value from before the pull-down
--
-- G_CLK_HZ is the clock of the bench (the PAL core clock by default; NTSC 32,727,273). The debouncer has
-- no mapping of G_GUARD: it runs with the default of its entity, as in framework.vhd. G_KBCHECK false
-- leaves out the check of the outputs of keyboard.vhd in every cycle, so that a mutant of the guard has
-- to be found by the checks of the pins alone.
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.env.all;

entity tb_chain is
   generic (
      G_PART     : string   := "snes";
      G_SEED     : positive := 1;
      G_CLK_HZ   : positive := 31_527_778;
      G_FLIP     : natural  := 0;          -- port switcher: 0 off, 1 on
      G_PORT     : natural  := 2;          -- the C64 port of a device on one port
      G_VARIANT  : natural  := 0;          -- multijoy: 0 original, 1 Protovision
      G_ROUNDS   : positive := 20;
      G_KBCHECK  : boolean  := true;       -- false: no check of the outputs of keyboard.vhd in every cycle
      G_STOP     : boolean  := false
   );
end entity tb_chain;

architecture sim of tb_chain is

   constant C_T       : time := 2 * (1 sec / G_CLK_HZ / 2);    -- the clock period, a whole multiple of the half period
   constant C_PRA     : natural := 0;
   constant C_PRB     : natural := 1;
   constant C_DDRA    : natural := 2;
   constant C_DDRB    : natural := 3;

   subtype line5  is std_logic_vector(4 downto 0);
   subtype line10 is std_logic_vector(9 downto 0);
   type time10 is array (0 to 9) of time;
   type nat10  is array (0 to 9) of natural;

   function s_of(p : natural; f : natural) return natural is   -- socket (0, 1) of C64 port p (1, 2)
   begin
      if (p = 1) = (f = 0) then
         return 0;
      end if;
      return 1;
   end function;

   function str(v : std_logic_vector) return string is
      variable s : string(1 to v'length);
      variable k : natural := 1;
   begin
      for i in v'range loop
         s(k) := std_logic'image(v(i))(2);
         k := k + 1;
      end loop;
      return s;
   end function;

   function hex(v : natural) return string is
      constant H : string(1 to 16) := "0123456789ABCDEF";
   begin
      return "$" & H(v / 16 mod 16 + 1) & H(v mod 16 + 1);
   end function;

   function to_sl(b : boolean) return std_logic is
   begin
      if b then
         return '1';
      end if;
      return '0';
   end function;

   constant C_FLIP    : std_logic := to_sl(G_FLIP = 1);
   constant C_S1      : natural := s_of(1, G_FLIP);     -- socket of C64 port 1
   constant C_S2      : natural := s_of(2, G_FLIP);     -- socket of C64 port 2
   constant C_SD      : natural := s_of(G_PORT, G_FLIP);   -- socket of the device

   signal clk         : std_logic := '0';
   signal cyc         : natural := 0;
   signal running     : boolean := true;

   -- C64 (reset_core_n of main.vhd) and framework reset
   signal c64_reset_n : std_logic := '1';

   -- CIA
   signal cs_n, rw    : std_logic := '1';
   signal rs          : unsigned(3 downto 0) := x"0";
   signal db_in       : unsigned(7 downto 0) := x"00";
   signal db_out      : unsigned(7 downto 0);
   signal pa_out_u, pb_out_u : unsigned(7 downto 0);
   signal pa_in_u, pb_in_u   : unsigned(7 downto 0);
   signal cyc32       : natural range 0 to 31;
   signal cia_n, cia_p, cia_res_n : std_logic;

   -- main.vhd
   signal cia1_pa_in, cia1_pa_out, cia1_pb_in, cia1_pb_out : std_logic_vector(7 downto 0);

   -- keyboard
   signal key_num     : integer range 0 to 79 := 0;
   signal keys_n      : std_logic_vector(79 downto 0) := (others => '1');
   signal key_n       : std_logic;
   signal kb_out      : line10;                 -- joy_1 up .. fire at 0 to 4, joy_2 at 5 to 9 (C64 ports)
   signal kb_in       : line10;                 -- lines of the C64 ports from the debouncer
   signal restore_n, freeze_n : std_logic;
   signal r_pai, r_pbi : std_logic_vector(7 downto 0);
   signal r_joy_out   : line10;
   signal r_restore_n, r_freeze_n : std_logic;
   signal ideal       : line10;                 -- the devices of the C64 ports without any delay

   -- debouncer and pins (socket 1 at 0 to 4, socket 2 at 5 to 9)
   signal sp          : line10;
   signal lvl         : line10;
   signal dev_n       : line10;
   signal rmin, rmax  : time10 := (others => 0 ns);
   signal rel         : nat10;
   signal rlast       : time10;

   -- device outputs of the parts
   signal dev_snes, dev_mj, dev_kp, dev_pp, dev_joy, dev_t : line10 := (others => '1');
   type pad_t is array (0 to 7) of line5;
   signal snes_n      : std_logic_vector(11 downto 0) := (others => '1');   -- B, Y, Select, Start, Up, Down, Left, Right, A, X, L, R
   signal mj_joys     : pad_t := (others => (others => '1'));
   signal kp_keys     : std_logic_vector(11 downto 0) := (others => '0');   -- '1': pressed; 3 * row + column
   signal kp_pot      : std_logic_vector(1 downto 0);                       -- levels of pin 5 (POT Y) and pin 9 (POT X)
   signal kp_pot_chg  : time := 0 ns;
   signal pp_present  : boolean := false;
   signal pp_buttons  : std_logic_vector(11 downto 0) := (others => '0');   -- '1': pressed
   signal joy_state_n : line5 := (others => '1');                           -- the joystick of the part kernal
   type time5 is array (0 to 4) of time;
   signal joy_unsure  : time5 := (others => 0 ns);                          -- a sample before this time may see either value

   -- checks
   signal m_flag      : std_logic := '0';
   signal m_kb        : line10;
   signal kb_out_q    : line10 := (others => '1');
   signal errors      : natural := 0;
   signal prog_errors : natural := 0;
   signal t_pa_chg    : time := 0 ns;       -- last change of pa_out(0)
   signal t_sp_chg    : time := 0 ns;       -- last change of the pin output of line 0 of the socket of C64 port 2
   signal t_ff        : time := -1 ns;      -- the first time at which pa_out and pb_out were both $FF
   signal n_scan_pins : natural := 0;       -- part kernal: cycles in which the socket of C64 port 2 is pulled
   signal n_other_pins : natural := 0;      -- part kernal: cycles in which the socket of C64 port 1 is pulled

begin

   clk <= not clk after C_T / 2 when running;

   count_proc : process (clk)
   begin
      if rising_edge(clk) then
         cyc <= cyc + 1;
      end if;
   end process;

   ------------------------------------------------------------------------------
   -- CIA 1, main.vhd, keyboard.vhd
   ------------------------------------------------------------------------------

   cia : entity work.tb_cia_model
      port map (
         clk32 => clk, reset_n => c64_reset_n,
         cs_n => cs_n, rw => rw, rs => rs, db_in => db_in, db_out => db_out,
         pa_in => pa_in_u, pa_out => pa_out_u, pb_in => pb_in_u, pb_out => pb_out_u,
         cycle_o => cyc32, cia_n_o => cia_n, cia_p_o => cia_p, res_n_o => cia_res_n
      );

   -- fpga64_sid_iec.vhd: the ports of cia1
   --SRC fpga64_sid_iec.vhd|	pa_in => unsigned(cia1_pa_i),
   --SRC fpga64_sid_iec.vhd|	pa_out => cia1_pao,
   --SRC fpga64_sid_iec.vhd|	pb_in => unsigned(cia1_pb_i),
   --SRC fpga64_sid_iec.vhd|	pb_out => cia1_pbo,
   --
   --SRC fpga64_sid_iec.vhd|cia1_pa_o <= std_logic_vector(cia1_pao);
   --SRC fpga64_sid_iec.vhd|cia1_pb_o <= std_logic_vector(cia1_pbo);
   -- main.vhd: fpga64_sid_iec_inst and keyboard_inst
   --SRC main.vhd|      reset_n       => reset_core_n,
   --
   --SRC main.vhd|      cia1_pa_i     => cia1_pa_in,
   --SRC main.vhd|      cia1_pa_o     => cia1_pa_out,
   --SRC main.vhd|      cia1_pb_i     => cia1_pb_in,
   --SRC main.vhd|      cia1_pb_o     => cia1_pb_out,
   --
   --SRC main.vhd|      reset_i         => not reset_core_n,
   --
   --SRC main.vhd|      cia1_pai_o      => cia1_pa_in,
   --SRC main.vhd|      cia1_pao_i      => cia1_pa_out,
   --SRC main.vhd|      cia1_pbi_o      => cia1_pb_in,
   --SRC main.vhd|      cia1_pbo_i      => cia1_pb_out,
   cia1_pa_out <= std_logic_vector(pa_out_u);
   cia1_pb_out <= std_logic_vector(pb_out_u);
   pa_in_u     <= unsigned(cia1_pa_in);
   pb_in_u     <= unsigned(cia1_pb_in);

   key_proc : process (clk)
   begin
      if rising_edge(clk) then
         if key_num = 79 then
            key_num <= 0;
         else
            key_num <= key_num + 1;
         end if;
      end if;
   end process;
   key_n <= keys_n(key_num);

   kb : entity work.keyboard
      port map (
         clk_main_i => clk, reset_i => not c64_reset_n, trigger_run_i => '0',
         key_num_i => key_num, key_pressed_n_i => key_n, sc_freeze_i => "000001",
         joy_1_up_n_i => kb_in(0), joy_1_down_n_i => kb_in(1), joy_1_left_n_i => kb_in(2),
         joy_1_right_n_i => kb_in(3), joy_1_fire_n_i => kb_in(4),
         joy_1_up_n_o => kb_out(0), joy_1_down_n_o => kb_out(1), joy_1_left_n_o => kb_out(2),
         joy_1_right_n_o => kb_out(3), joy_1_fire_n_o => kb_out(4),
         joy_2_up_n_i => kb_in(5), joy_2_down_n_i => kb_in(6), joy_2_left_n_i => kb_in(7),
         joy_2_right_n_i => kb_in(8), joy_2_fire_n_i => kb_in(9),
         joy_2_up_n_o => kb_out(5), joy_2_down_n_o => kb_out(6), joy_2_left_n_o => kb_out(7),
         joy_2_right_n_o => kb_out(8), joy_2_fire_n_o => kb_out(9),
         cia1_pai_o => cia1_pa_in, cia1_pao_i => cia1_pa_out, cia1_pbi_o => cia1_pb_in, cia1_pbo_i => cia1_pb_out,
         restore_n => restore_n, freeze_n => freeze_n
      );

   -- the machine without any delay: keyboard_ref with the devices as they are
   ideal(4 downto 0) <= dev_n(5 * C_S1 + 4 downto 5 * C_S1);
   ideal(9 downto 5) <= dev_n(5 * C_S2 + 4 downto 5 * C_S2);

   kb_ref : entity work.keyboard_ref
      port map (
         clk_main_i => clk, reset_i => not c64_reset_n, trigger_run_i => '0',
         key_num_i => key_num, key_pressed_n_i => key_n, sc_freeze_i => "000001",
         joy_1_up_n_i => ideal(0), joy_1_down_n_i => ideal(1), joy_1_left_n_i => ideal(2),
         joy_1_right_n_i => ideal(3), joy_1_fire_n_i => ideal(4),
         joy_1_up_n_o => r_joy_out(0), joy_1_down_n_o => r_joy_out(1), joy_1_left_n_o => r_joy_out(2),
         joy_1_right_n_o => r_joy_out(3), joy_1_fire_n_o => r_joy_out(4),
         joy_2_up_n_i => ideal(5), joy_2_down_n_i => ideal(6), joy_2_left_n_i => ideal(7),
         joy_2_right_n_i => ideal(8), joy_2_fire_n_i => ideal(9),
         joy_2_up_n_o => r_joy_out(5), joy_2_down_n_o => r_joy_out(6), joy_2_left_n_o => r_joy_out(7),
         joy_2_right_n_o => r_joy_out(8), joy_2_fire_n_o => r_joy_out(9),
         cia1_pai_o => r_pai, cia1_pao_i => cia1_pa_out, cia1_pbi_o => r_pbi, cia1_pbo_i => cia1_pb_out,
         restore_n => r_restore_n, freeze_n => r_freeze_n
      );

   ------------------------------------------------------------------------------
   -- debouncer (the framework of a board with drivers: the core's outputs to c64_pull_*_n_i)
   ------------------------------------------------------------------------------

   deb : entity work.debouncer
      generic map (CLK_FREQ => 31_527_778)                  -- G_GUARD: the default of the entity, as in framework.vhd
      port map (
         clk => clk, reset_n => '1', flip_joys_i => C_FLIP, joy_1_on => '1', joy_2_on => '1',
         joy_1_up_n => lvl(0), joy_1_down_n => lvl(1), joy_1_left_n => lvl(2),
         joy_1_right_n => lvl(3), joy_1_fire_n => lvl(4),
         dbnce_joy1_up_n => kb_in(0), dbnce_joy1_down_n => kb_in(1), dbnce_joy1_left_n => kb_in(2),
         dbnce_joy1_right_n => kb_in(3), dbnce_joy1_fire_n => kb_in(4),
         joy_2_up_n => lvl(5), joy_2_down_n => lvl(6), joy_2_left_n => lvl(7),
         joy_2_right_n => lvl(8), joy_2_fire_n => lvl(9),
         dbnce_joy2_up_n => kb_in(5), dbnce_joy2_down_n => kb_in(6), dbnce_joy2_left_n => kb_in(7),
         dbnce_joy2_right_n => kb_in(8), dbnce_joy2_fire_n => kb_in(9),
         c64_pull_1_n_i => kb_out(4 downto 0), c64_pull_2_n_i => kb_out(9 downto 5),
         sock_pull_1_n_o => sp(4 downto 0), sock_pull_2_n_o => sp(9 downto 5),
         amiga_i => "00", amiga_rclick_i => "00", mega_key_n_i => '1',
         pot1_x_i => x"FF", pot1_y_i => x"FF", pot2_x_i => x"FF", pot2_y_i => x"FF",
         pot1_x_o => open, pot1_y_o => open, pot2_x_o => open, pot2_y_o => open
      );

   gen_pins : for i in 0 to 9 generate
      pin_i : entity work.tb_pin
         generic map (G_SEED => G_SEED * 11 + i)
         port map (board_n_i => sp(i), dev_n_i => dev_n(i), rise_min_i => rmin(i), rise_max_i => rmax(i),
                   level_o => lvl(i), releases_o => rel(i), rise_last_o => rlast(i));
   end generate gen_pins;

   dev_n <= dev_snes when G_PART = "snes" else
            dev_mj   when G_PART = "multijoy" else
            dev_kp   when G_PART = "keypad" else
            dev_pp   when G_PART = "protopad" else
            dev_t    when G_PART = "timing" else
            dev_joy;

   ------------------------------------------------------------------------------
   -- Checks in every clock cycle: the guard of keyboard.vhd and the pin outputs
   ------------------------------------------------------------------------------

   model_proc : process (clk)
   begin
      if rising_edge(clk) then
         if cia1_pa_out(4 downto 0) = "11111" and cia1_pb_out(4 downto 0) = "11111" then
            m_flag <= '1';
         end if;
         kb_out_q <= kb_out;
      end if;
   end process;
   m_kb <= (others => '1') when m_flag = '0' else cia1_pa_out(4 downto 0) & cia1_pb_out(4 downto 0);

   check_proc : process
      variable n   : natural := 0;
      variable exp : line10;
   begin
      wait for C_T / 4;      -- before the first clock edge
      loop
         if G_KBCHECK and kb_out /= m_kb then
            n := n + 1;
            if n <= 20 then
               report "TB_ERROR: cycle " & integer'image(cyc) & ": outputs of keyboard.vhd " & str(kb_out) &
                      ", expected " & str(m_kb) & " (port 2 fire .. up, port 1 fire .. up)" severity error;
            end if;
         end if;
         exp(5 * C_S1 + 4 downto 5 * C_S1) := kb_out_q(4 downto 0);
         exp(5 * C_S2 + 4 downto 5 * C_S2) := kb_out_q(9 downto 5);
         if sp /= exp then
            n := n + 1;
            if n <= 20 then
               report "TB_ERROR: cycle " & integer'image(cyc) & ": pin outputs " & str(sp) & ", expected " & str(exp) &
                      " (socket 2 fire .. up, socket 1 fire .. up)" severity error;
            end if;
         end if;
         errors <= n;
         if G_STOP and n > 0 then
            report "TB: RESULT FAIL" severity note;
            stop;
         end if;
         wait until falling_edge(clk);
      end loop;
   end process check_proc;

   ------------------------------------------------------------------------------
   -- Device models
   ------------------------------------------------------------------------------

   -- SNES pad: two CD4021 in a row (16 bits); while the latch is high the registers take the buttons
   -- (bits 12 to 15 are '1'), each rising edge of the clock while the latch is low shifts by one, a 0
   -- comes in at the end; the data output is the last stage, valid 250 ns after a change
   gen_snes : if G_PART = "snes" generate
      snes_proc : process
         variable sr      : std_logic_vector(15 downto 0) := (others => '1');
         variable clock_q : std_logic := '1';
         variable latch, clock : std_logic;
      begin
         wait on lvl, snes_n;
         latch := lvl(5 * C_SD + 4);
         clock := lvl(5 * C_SD + 3);
         if latch = '1' then
            sr := "1111" & snes_n;
         elsif clock = '1' and clock_q = '0' then
            sr := '0' & sr(15 downto 1);
         end if;
         clock_q := clock;
         dev_snes(5 * C_SD + 2) <= transport sr(0) after 250 ns;
      end process snes_proc;
   end generate gen_snes;

   -- MultiJoy: the control connector (bits 0 to 2 the address, bit 3 the enable, low active) drives a
   -- 74LS138; the selected joystick pulls the data lines low through diodes (30 ns)
   gen_mj : if G_PART = "multijoy" generate
      constant C_CTRL_PORT : natural := 1 + G_VARIANT;          -- original: control on C64 port 1
      constant C_DATA_PORT : natural := 2 - G_VARIANT;
      constant C_SC : natural := s_of(C_CTRL_PORT, G_FLIP);
      constant C_SDT : natural := s_of(C_DATA_PORT, G_FLIP);
      signal raw : line10 := (others => '1');
   begin
      mj_proc : process (lvl, mj_joys)
         variable sel : natural;
      begin
         raw <= (others => '1');
         if lvl(5 * C_SC + 3) = '0' then
            sel := to_integer(unsigned(lvl(5 * C_SC + 2 downto 5 * C_SC)));
            for k in 0 to 4 loop
               if mj_joys(sel)(k) = '0' then
                  raw(5 * C_SDT + k) <= '0';
               end if;
            end loop;
         end if;
      end process mj_proc;
      dev_mj <= transport raw after 30 ns;
   end generate gen_mj;

   -- Keypad: a pressed key connects its row (bits 0 to 3) to its column (0: pin 5, POT Y; 1: pin 9,
   -- POT X; 2: pin 6, the fire line). A column and every row connected to it through pressed keys
   -- are low while the board pulls one of these rows low.
   gen_kp : if G_PART = "keypad" generate
      kp_proc : process (sp, kp_keys)
         variable col_low : std_logic_vector(2 downto 0);
         variable row_low : std_logic_vector(3 downto 0);
         variable d : line10;
      begin
         -- the rows that the board pulls, then everything connected to them through pressed keys
         for r in 0 to 3 loop
            row_low(r) := not sp(5 * C_SD + r);
         end loop;
         col_low := "000";
         for pass in 1 to 4 loop
            for c in 0 to 2 loop
               for r in 0 to 3 loop
                  if kp_keys(3 * r + c) = '1' and row_low(r) = '1' then
                     col_low(c) := '1';
                  end if;
               end loop;
            end loop;
            for r in 0 to 3 loop
               for c in 0 to 2 loop
                  if kp_keys(3 * r + c) = '1' and col_low(c) = '1' then
                     row_low(r) := '1';
                  end if;
               end loop;
            end loop;
         end loop;
         d := (others => '1');
         if col_low(2) = '1' then
            d(5 * C_SD + 4) := '0';
         end if;
         for r in 0 to 3 loop
            if row_low(r) = '1' and sp(5 * C_SD + r) = '1' then
               d(5 * C_SD + r) := '0';
            end if;
         end loop;
         dev_kp <= d;
         kp_pot <= not col_low(1) & not col_low(0);
      end process kp_proc;

      pot_chg_proc : process (kp_pot)
      begin
         kp_pot_chg <= now;
      end process;
   end generate gen_kp;

   -- Protopad: sees all five lines low for 1 us: latches the buttons and holds bits 0 to 2 low
   -- (handshake); every toggle of bit 3 presents the next group of three buttons after 1 us; bit 4
   -- high ends the transaction. Without a pad the socket has a passive joystick with nothing pressed.
   gen_pp : if G_PART = "protopad" generate
      pp_proc : process
         variable latched : std_logic_vector(11 downto 0);
         variable l3 : std_logic;
         variable g  : natural;
         constant B  : natural := 5 * C_SD;
      begin
         dev_pp <= (others => '1');
         loop
            if not (pp_present and lvl(B + 4 downto B) = "00000") then
               wait until pp_present and lvl(B + 4 downto B) = "00000";
            end if;
            wait for 1 us;
            if pp_present and lvl(B + 4 downto B) = "00000" then
               latched := pp_buttons;
               dev_pp(B + 2 downto B) <= "000";
               g  := 0;
               l3 := lvl(B + 3);
               loop
                  wait on lvl, pp_present;
                  exit when lvl(B + 4) = '1' or not pp_present;
                  if lvl(B + 3) /= l3 then
                     l3 := lvl(B + 3);
                     wait for 1 us;
                     exit when lvl(B + 4) = '1' or not pp_present;
                     dev_pp(B + 2 downto B) <= not latched(3 * g + 2 downto 3 * g);
                     g := (g + 1) mod 4;
                  end if;
               end loop;
               dev_pp <= (others => '1');
            end if;
         end loop;
      end process pp_proc;
   end generate gen_pp;

   -- Joystick of the part kernal on the socket of C64 port 2: random presses and releases at times
   -- that are not aligned to the clock; joy_unsure marks the time up to which a sample may see
   -- either value (the rise after a release, the synchronizer)
   gen_joy : if G_PART = "kernal" generate
      joy_proc : process
         variable s1 : positive := G_SEED * 5 + 3;
         variable s2 : positive := 999 + G_SEED;
         variable r  : real;
         variable k  : natural;
         variable n  : time;
      begin
         wait for 50 us;
         while running loop
            uniform(s1, s2, r);
            if r < 0.3 then
               n := 1 us + 20 us * r;            -- short: bounce
            else
               n := 30 us + 2 ms * r;
            end if;
            wait for n;
            uniform(s1, s2, r);
            k := integer(floor(r * 5.0)) mod 5;
            if joy_state_n(k) = '0' then
               joy_unsure(k) <= now + rmax(5 * C_S2 + k) + 4 * C_T;
            else
               joy_unsure(k) <= now + 4 * C_T;
            end if;
            joy_state_n(k) <= not joy_state_n(k);
         end loop;
         wait;
      end process joy_proc;
      dev_joy(5 * C_S2 + 4 downto 5 * C_S2) <= joy_state_n;
   end generate gen_joy;

   ------------------------------------------------------------------------------
   -- Times of the last changes of pa_out(0) and of the pin output of line 0 of the socket of C64
   -- port 2 (part timing)
   ------------------------------------------------------------------------------

   ff_proc : process (pa_out_u, pb_out_u)
   begin
      if t_ff < 0 ns and pa_out_u = x"FF" and pb_out_u = x"FF" then
         t_ff <= now;
      end if;
   end process ff_proc;

   pins_proc : process (clk)
   begin
      if falling_edge(clk) then
         if sp(5 * C_S2 + 4 downto 5 * C_S2) /= "11111" then
            n_scan_pins <= n_scan_pins + 1;
         end if;
         if sp(5 * C_S1 + 4 downto 5 * C_S1) /= "11111" then
            n_other_pins <= n_other_pins + 1;
         end if;
      end if;
   end process pins_proc;

   mon_proc : process (pa_out_u, sp)
   begin
      if pa_out_u(0)'event then
         t_pa_chg <= now;
      end if;
      if sp(5 * C_S2)'event then
         t_sp_chg <= now;
      end if;
   end process mon_proc;

   ------------------------------------------------------------------------------
   -- The CPU: the programs of the parts
   ------------------------------------------------------------------------------

   cpu_proc : process
      variable s1 : positive := G_SEED;
      variable s2 : positive := 31337 + G_SEED;
      variable r  : real;
      variable bad : natural := 0;
      variable l  : std.textio.line;
      variable t_sample : time := 0 ns;    -- the clock edge at which the CIA took the last read
      variable t_write  : time := 0 ns;    -- the clock edge at which the CIA took the last write
      variable r_ref    : natural := 0;    -- what keyboard_ref returned at the last read
      variable ref_ok   : natural := 0;    -- bits of the last read that may have either value
      variable n_reads, n_strict, n_loose : natural := 0;

      procedure err(msg : string) is
      begin
         bad := bad + 1;
         if bad <= 30 then
            report "TB_ERROR: " & msg severity error;
         end if;
         prog_errors <= bad;
         if G_STOP then
            report "TB: RESULT FAIL" severity note;
            stop;
         end if;
      end procedure;

      procedure note(msg : string) is
      begin
         std.textio.write(l, msg);
         std.textio.writeline(std.textio.output, l);
      end procedure;

      function bitv(v, k : natural) return natural is
      begin
         return (v / 2 ** k) mod 2;
      end function;

      -- uniform integer in lo .. hi
      procedure irnd(lo, hi : integer; v : out integer) is
         variable x : real;
      begin
         uniform(s1, s2, x);
         v := lo + integer(floor(x * real(hi - lo + 1)));
         if v > hi then
            v := hi;
         end if;
      end procedure;

      -- one C64 cycle; starts right after the clock edge that ends CYCLE_CPUF of the cycle before
      -- acc: 'i' no access to the CIA, 'r' read, 'w' write
      procedure bus_cycle(acc : character; reg : natural; wdata : natural; rdata : out natural) is
         variable pa_ref, pb_ref : std_logic_vector(7 downto 0);
      begin
         if acc = 'i' then
            cs_n <= '1';
            rw   <= '1';
         else
            cs_n <= '0';
            rs   <= to_unsigned(reg, 4);
            if acc = 'w' then
               rw    <= '0';
               db_in <= to_unsigned(wdata, 8);
            else
               rw <= '1';
            end if;
         end if;
         wait until rising_edge(clk) and cia_n = '1';       -- the edge that ends CYCLE_CPUD
         rdata := 0;
         if acc = 'r' then
            t_sample := now;
            pa_ref := r_pai;
            pb_ref := r_pbi;
            -- the bits of the joystick that changed too recently for a strict comparison
            ref_ok := 0;
            if G_PART = "kernal" and reg = C_PRA then
               for kk in 0 to 4 loop
                  if now < joy_unsure(kk) then
                     ref_ok := ref_ok + 2 ** kk;
                  end if;
               end loop;
            end if;
            if reg = C_PRA then
               r_ref := to_integer(unsigned(pa_ref));
            elsif reg = C_PRB then
               r_ref := to_integer(unsigned(pb_ref));
            else
               r_ref := 0;
            end if;
            wait for 1 ns;
            rdata := to_integer(db_out);
         elsif acc = 'w' then
            t_write := now;
         end if;
         wait until rising_edge(clk) and cyc32 = 31;        -- the edge that ends CYCLE_CPUF
      end procedure;

      procedure idle(n : natural) is
         variable d : natural;
      begin
         for i in 1 to n loop
            bus_cycle('i', 0, 0, d);
         end loop;
      end procedure;

      -- an instruction with absolute addressing: three cycles, then the access
      procedure sta(reg, val : natural) is
         variable d : natural;
      begin
         idle(3);
         bus_cycle('w', reg, val, d);
      end procedure;

      -- STA abs,X: three cycles, a read of the target (no page crossing), the write
      procedure sta_x(reg, val : natural) is
         variable d : natural;
      begin
         idle(3);
         bus_cycle('r', reg, 0, d);
         bus_cycle('w', reg, val, d);
      end procedure;

      procedure lda(reg : natural; val : out natural) is
      begin
         idle(3);
         bus_cycle('r', reg, 0, val);
      end procedure;

      -- a read of $DC00 or $DC01 compared with the machine without any delay
      procedure lda_cmp(reg : natural; val : out natural; what : string) is
         variable got  : natural;
         variable diff : boolean;
      begin
         lda(reg, got);
         val := got;
         n_reads := n_reads + 1;
         diff := false;
         for kk in 0 to 7 loop
            if bitv(got, kk) /= bitv(r_ref, kk) and bitv(ref_ok, kk) = 0 then
               diff := true;
            end if;
         end loop;
         if ref_ok = 0 then
            n_strict := n_strict + 1;
         else
            n_loose := n_loose + 1;
         end if;
         if diff then
            err(what & ": the read of $DC0" & integer'image(reg) & " at " & time'image(t_sample) & " gave " & hex(got) &
                ", the machine without delay " & hex(r_ref) & " (bits that may differ: " & hex(ref_ok) & ")");
         end if;
      end procedure;

      -- wait until the next clock edge that ends CYCLE_CPUF
      procedure sync is
      begin
         wait until rising_edge(clk) and cyc32 = 31;
      end procedure;

      procedure set_rise(lo, hi : time) is
      begin
         for i in 0 to 9 loop
            rmin(i) <= lo;
            rmax(i) <= hi;
         end loop;
      end procedure;

      procedure finish(what : string) is
      begin
         wait until falling_edge(clk);
         note("TB: part " & G_PART & ": " & what);
         if bad > 0 or errors > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors) & " errors in the checks of every cycle, " &
                   integer'image(bad) & " in the program)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- guard (item 6)
      ---------------------------------------------------------------------------------------------
      procedure prog_guard is
         constant C_EPISODES : natural := 256;
         type int10 is array (0 to 9) of integer;
         variable v, ph, x0, c, d : integer;
         variable sp_q       : line10;
         variable trans      : int10;
         variable when1, when2, when3 : int10;     -- cycles of the first three changes of each pin
         variable reached    : boolean;            -- the reset reached the CIA (res_n of the CIA was '0')
         variable max_delay  : integer := 0;
         variable n_short_reached, n_short_kept, n_mid, n_long : natural := 0;
         variable ok         : boolean;
      begin
         -- G_SEED 1: no reset at the start; 2 or more: the C64 is in reset for the first 3000 cycles
         set_rise(0 ns, 2 us);
         if G_SEED >= 2 then
            c64_reset_n <= '0';
            for w in 1 to 3000 loop
               wait until rising_edge(clk);
            end loop;
            c64_reset_n <= '1';
         end if;
         -- the CIA's registers are 0 until its first enableCia_p
         if t_ff < 0 ns then
            wait until t_ff >= 0 ns;
         end if;
         note("TB: pa_out and pb_out are $FF from " & time'image(t_ff) & " on (" & integer'image(t_ff / C_T) &
              " clock cycles after time 0)");
         sync;
         -- resets while a program pulls all ten lines: the class of the length by ep mod 4 (1 to 31, 32 to
         -- 64 twice, 65 to 200), the phase in the C64 cycle by ep / 4 (every phase twice per class)
         for ep in 0 to C_EPISODES - 1 loop
            sta(C_DDRA, 16#FF#);
            sta(C_PRA, 16#00#);
            sta(C_DDRB, 16#FF#);
            sta(C_PRB, 16#00#);
            idle(5);
            if sp /= "0000000000" then
               err("guard: the program pulls all ten lines, the pins show " & str(sp));
            end if;
            ph := (ep / 4) mod 32;
            for w in 1 to ph loop
               wait until rising_edge(clk);
            end loop;
            case ep mod 4 is
               when 0      => irnd(1, 31, v);
               when 3      => irnd(65, 200, v);
               when others => irnd(32, 64, v);
            end case;
            -- right after the clock edge that ends cycle x0: the reset is '0' in the cycles x0 + 1 to x0 + v
            x0 := cyc;
            sp_q := sp;
            c64_reset_n <= '0';
            trans := (others => 0);
            when1 := (others => -1); when2 := (others => -1); when3 := (others => -1);
            reached := false;
            for w in 1 to v + 400 loop
               wait until rising_edge(clk);
               c := cyc;                              -- the values of cycle c = x0 + w
               if w = v then
                  c64_reset_n <= '1';
               end if;
               if cia_res_n = '0' then
                  reached := true;
               end if;
               for i in 0 to 9 loop
                  if sp(i) /= sp_q(i) then
                     trans(i) := trans(i) + 1;
                     if trans(i) = 1 then when1(i) := c; elsif trans(i) = 2 then when2(i) := c;
                     elsif trans(i) = 3 then when3(i) := c; end if;
                  end if;
               end loop;
               sp_q := sp;
            end loop;
            if v >= 32 and not reached then
               err("guard: a reset of " & integer'image(v) & " clock cycles did not reach the CIA");
            end if;
            ok := true;
            for i in 0 to 9 loop
               if reached then
                  d := when1(i) - (x0 + 1);
                  if trans(i) /= 1 or d > 66 then
                     ok := false;
                     err("guard: reset of " & integer'image(v) & " clock cycles from cycle " & integer'image(x0 + 1) &
                         " (phase " & integer'image(ph) & "), the CIA cleared: pin " & integer'image(i) & " changed " &
                         integer'image(trans(i)) & " times, in the cycles " & integer'image(when1(i)) & ", " &
                         integer'image(when2(i)) & ", " & integer'image(when3(i)) & " (" &
                         integer'image(when1(i) - x0 - 1) & ", " & integer'image(when2(i) - x0 - 1) & ", " &
                         integer'image(when3(i) - x0 - 1) & " after the start of the reset); expected once, to " &
                         "released, at the latest 66 cycles after the start");
                  elsif d > max_delay then
                     max_delay := d;
                  end if;
               elsif trans(i) /= 0 then
                  ok := false;
                  err("guard: reset of " & integer'image(v) & " clock cycles from cycle " & integer'image(x0 + 1) &
                      " that did not reach the CIA: pin " & integer'image(i) & " changed " & integer'image(trans(i)) &
                      " times, first in cycle " & integer'image(when1(i)));
               end if;
            end loop;
            if v < 32 and reached then
               n_short_reached := n_short_reached + 1;
            elsif v < 32 then
               n_short_kept := n_short_kept + 1;
            elsif v <= 64 then
               n_mid := n_mid + 1;
            else
               n_long := n_long + 1;
            end if;
            sync;
         end loop;
         -- coverage: both kinds of short resets; the worst phase reached (65 clock cycles of the CIA's
         -- output and the register of debouncer.vhd)
         if n_short_reached < 10 or n_short_kept < 10 or max_delay /= 66 then
            err("guard: coverage: " & integer'image(n_short_reached) & " short resets that reached the CIA, " &
                integer'image(n_short_kept) & " that did not, the longest time to the release " &
                integer'image(max_delay) & " clock cycles (expected the worst phase, 66)");
         end if;
         finish(integer'image(C_EPISODES) & " resets while all ten lines were pulled: " & integer'image(n_mid) &
                " of 32 to 64 clock cycles, " & integer'image(n_long) & " of 65 to 200, " &
                integer'image(n_short_reached) & " shorter ones that reached the CIA, " & integer'image(n_short_kept) &
                " that did not; every pin released once through a reset that reached the CIA, at the latest " &
                integer'image(max_delay) & " clock cycles after its start; no pin changed through the others");
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- snes (item 7): Joyride, display-trapthem.s; xr = 0: port A (C64 port 2), 1: port B (port 1)
      ---------------------------------------------------------------------------------------------
      procedure trapthem(xr : natural; bits : out std_logic_vector(1 to 24)) is
         variable d, yy : natural;
      begin
         idle(2);  sta_x(C_DDRA + xr, 16#18#);                 -- lda #$18, sta CIA1_DDRA,x
         idle(2);  sta_x(C_PRA + xr, 16#10#);                  -- lda #$10, sta CIA1_PRA,x (latch high)
         idle(2);  sta_x(C_PRA + xr, 16#00#);                  -- lda #$00, sta CIA1_PRA,x (latch low)
         idle(2 + 4 + 2);                                       -- lda #<, sta rotate + 1, ldy #24
         yy := 24;
         for bit in 1 to 24 loop
            lda(C_PRA + xr, d);                                 -- lda CIA1_PRA,x
            if bitv(d, 2) = 1 then bits(bit) := '1'; else bits(bit) := '0'; end if;
            idle(2 + 2 + 2 + 6);                                -- ror, ror, ror, rol abs
            idle(2);  sta_x(C_PRA + xr, 16#08#);               -- lda #$08, sta CIA1_PRA,x (clock high)
            idle(2);  sta_x(C_PRA + xr, 16#00#);               -- lda #$00, sta CIA1_PRA,x (clock low)
            yy := yy - 1;
            if yy = 0 then
               idle(2 + 3);                                     -- dey, beq end (taken)
               exit;
            end if;
            idle(2 + 2 + 2 + 2);                                -- dey, beq, tya, and #7
            if yy mod 8 /= 0 then
               idle(3);                                         -- bne loop
            else
               idle(2 + 6 + 3);                                 -- bne (not taken), inc rotate + 1, bne loop
            end if;
         end loop;
         idle(2);  sta_x(C_PRA + xr, 16#10#);                  -- end: the last latch pulse
         idle(2);  sta_x(C_PRA + xr, 16#00#);
      end procedure;

      procedure prog_snes is
         variable bits, exp : std_logic_vector(1 to 24);
         variable btn : std_logic_vector(11 downto 0);
         variable xr, v : natural;
      begin
         set_rise(0 ns, 2 us);
         if G_PORT = 2 then xr := 0; else xr := 1; end if;
         sync;
         for rnd in 0 to 13 + G_ROUNDS loop
            -- 0: no button, 1: all, 2 .. 13: each alone, then random patterns
            btn := (others => '1');
            if rnd = 1 then
               btn := (others => '0');
            elsif rnd >= 2 and rnd <= 13 then
               btn(rnd - 2) := '0';
            elsif rnd > 13 then
               for i in 0 to 11 loop
                  uniform(s1, s2, r);
                  if r < 0.4 then btn(i) := '0'; end if;
               end loop;
            end if;
            snes_n <= btn;
            idle(20);
            for i in 1 to 12 loop
               exp(i) := btn(i - 1);
            end loop;
            exp(13 to 16) := "1111";
            exp(17 to 24) := (others => '0');
            -- two reads in a row, as Joyride does it once per frame
            for rep in 0 to 1 loop
               trapthem(xr, bits);
               if bits /= exp then
                  err("snes: buttons " & str(btn) & " (R .. B, '0' pressed): read " & str(bits) & ", expected " & str(exp));
               end if;
               irnd(50, 400, v);
               idle(v);
            end loop;
         end loop;
         finish(integer'image(2 * (14 + G_ROUNDS)) & " reads of the pad on C64 port " & integer'image(G_PORT) &
                " (socket " & integer'image(C_SD + 1) & "), " & integer'image(rel(5 * C_SD + 4)) &
                " releases of the latch line");
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- multijoy (item 8): Joyride, multijoy.s (G_VARIANT 0) and protovision_multijoy_top (1)
      ---------------------------------------------------------------------------------------------
      procedure prog_multijoy is
         variable ctrl_ddr, ctrl_pr, data_ddr, data_pr : natural;
         variable cs, ds, got, v, y : natural;
         type st_t is array (0 to 7) of line5;
         variable st : st_t;
         variable dup : boolean;
         variable n_reads_mj : natural := 0;
      begin
         if G_VARIANT = 0 then
            ctrl_ddr := C_DDRB; ctrl_pr := C_PRB; data_ddr := C_DDRA; data_pr := C_PRA;
            cs := C_S1; ds := C_S2;
         else
            ctrl_ddr := C_DDRA; ctrl_pr := C_PRA; data_ddr := C_DDRB; data_pr := C_PRB;
            cs := C_S2; ds := C_S1;
         end if;
         -- the control lines reach TTL inputs (74LS138) within 1 us, the data lines rise within 2 us
         for k in 0 to 4 loop
            rmin(5 * cs + k) <= 0 ns;  rmax(5 * cs + k) <= 1 us;
            rmin(5 * ds + k) <= 0 ns;  rmax(5 * ds + k) <= 2 us;
         end loop;
         sync;
         for rnd in 0 to G_ROUNDS - 1 loop
            -- eight different states; in the first rounds joystick j has only button (j + rnd) mod 5
            -- pressed or nothing, then random
            for j in 0 to 7 loop
               loop
                  if rnd < 5 then
                     st(j) := (others => '1');
                     if j < 5 then
                        st(j)((j + rnd) mod 5) := '0';
                     elsif j = 5 then
                        st(j) := "00000";
                     elsif j = 6 then
                        st(j) := "01010";
                     end if;
                  else
                     for k in 0 to 4 loop
                        uniform(s1, s2, r);
                        if r < 0.5 then st(j)(k) := '0'; else st(j)(k) := '1'; end if;
                     end loop;
                  end if;
                  dup := false;
                  for jj in 0 to j - 1 loop
                     if st(jj) = st(j) then dup := true; end if;
                  end loop;
                  exit when not dup or rnd < 5;
               end loop;
               mj_joys(j) <= st(j);
            end loop;
            idle(20);
            for page in 0 to 1 loop
               idle(2);  sta(ctrl_ddr, 16#0F#);                   -- lda #$0f, sta CIA1_DDRB
               idle(2);  sta(data_ddr, 16#00#);                   -- lda #$00, sta CIA1_DDRA
               idle(2 + 4 + 2 + 2 + 2);                           -- ldx #0, lda abs, asl, asl, tay
               for xx in 0 to 3 loop
                  y := 4 * page + xx;
                  sta(ctrl_pr, y);                                -- sta CIA1_PRB
                  lda(data_pr, got);                              -- lda CIA1_PRA, 4 cycles after the write
                  n_reads_mj := n_reads_mj + 1;
                  if std_logic_vector(to_unsigned(got mod 32, 5)) /= st(y) then
                     err("multijoy: joystick " & integer'image(y) & " has " & str(st(y)) & " (fire .. up, '0' pressed), read " &
                         str(std_logic_vector(to_unsigned(got mod 32, 5))));
                  end if;
                  idle(2 + 2 + 5 + 2 + 2 + 2 + 2);                -- and, eor, sta abs,y, iny, tya, inx, cpx
                  if xx < 3 then
                     idle(3);                                     -- bcc loop
                  else
                     idle(2 + 6);                                 -- bcc, rts
                  end if;
               end loop;
               irnd(20, 300, v);
               idle(v);
            end loop;
            irnd(200, 2000, v);
            idle(v);
         end loop;
         finish(integer'image(n_reads_mj) & " reads of a joystick, variant " & integer'image(G_VARIANT) &
                ", control on socket " & integer'image(cs + 1) & ", data on socket " & integer'image(ds + 1));
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- keypad (item 9): Joyride, read_cx21 and extra_read_pots
      ---------------------------------------------------------------------------------------------
      procedure prog_keypad is
         variable keys : std_logic_vector(11 downto 0);
         variable got, rowpat, v : natural;
         variable exp_fire : natural;
         variable exp_pot : std_logic_vector(1 downto 0);
         variable n_single : natural := 0;
      begin
         set_rise(0 ns, 2 us);
         sync;
         for rnd in 0 to 12 + G_ROUNDS loop
            -- 0: no key, 1 .. 12: each key alone, then random sets of keys
            keys := (others => '0');
            if rnd >= 1 and rnd <= 12 then
               keys(rnd - 1) := '1';
            elsif rnd > 12 then
               for i in 0 to 11 loop
                  uniform(s1, s2, r);
                  if r < 0.2 then keys(i) := '1'; end if;
               end loop;
            end if;
            kp_keys <= keys;
            idle(50);
            idle(2);  sta(C_DDRB, 16#0F#);                        -- lda #$0f, sta CIA1_DDRB
            idle(2);  sta(C_PRB, 16#FF#);                         -- lda #$ff, sta CIA1_PRB
            idle(2 + 2);                                          -- lda #$fe, ldx #0
            rowpat := 16#FE#;
            for row in 0 to 3 loop
               idle(3);                                           -- sta temp
               sta(C_PRB, rowpat);                                -- sta CIA1_PRB
               -- jsr extra_read_pots
               idle(6);
               idle(2);  sta(C_DDRA, 16#FF#);                     -- lda #$ff, sta CIA1_DDRA
               idle(2);  sta(C_PRA, 16#7F#);                      -- lda #$7f, sta CIA1_PRA
               idle(4 + 2 + 2);                                   -- lda VIC_RASTER, clc, adc #13
               irnd(12 * 63, 13 * 63 - 1, v);                    -- cmp VIC_RASTER, bne: 12 to 13 raster lines
               idle(v);
               -- lda SID_POT_X, ldy SID_POT_Y: the paddle pins, stable for a measurement of the SID
               exp_pot := "11";
               if keys(3 * row + 0) = '1' then exp_pot(0) := '0'; end if;   -- pin 5, POT Y
               if keys(3 * row + 1) = '1' then exp_pot(1) := '0'; end if;   -- pin 9, POT X
               if rnd <= 12 and kp_pot /= exp_pot then
                  err("keypad: key " & integer'image(rnd - 1) & ", row " & integer'image(row) & ": the paddle pins (X, Y) are " &
                      str(kp_pot) & ", expected " & str(exp_pot));
               end if;
               if now - kp_pot_chg < 512 us then
                  err("keypad: the paddle pins changed " & time'image(now - kp_pot_chg) & " before the read of the SID");
               end if;
               idle(4 + 4 + 6);                                   -- lda, ldy, rts
               idle(2 + 5 + 2 + 2 + 5);                           -- and #$80, sta abs,x, tya, and #$80, sta abs,x
               lda_cmp(C_PRB, got, "keypad");                     -- lda CIA1_PRB: bit 4 is the third column
               if rnd <= 12 then
                  n_single := n_single + 1;
                  if keys(3 * row + 2) = '1' then exp_fire := 0; else exp_fire := 1; end if;
                  if bitv(got, 4) /= exp_fire then
                     err("keypad: key " & integer'image(rnd - 1) & ", row " & integer'image(row) & ": bit 4 of $DC01 is " &
                         integer'image(bitv(got, 4)) & ", expected " & integer'image(exp_fire));
                  end if;
               end if;
               idle(2 + 2 + 2 + 2 + 2 + 2 + 3);                   -- eor, and, sta, lda temp, sec, rol, inx (x3), cpx, bne
               rowpat := (rowpat * 2 + 1) mod 256;
            end loop;
            idle(2);  sta(C_DDRA, 0);                             -- lda #$00, sta CIA1_DDRA
            sta(C_DDRB, 0);                                       -- sta CIA1_DDRB
            irnd(200, 2000, v);
            idle(v);
         end loop;
         finish(integer'image(13 + G_ROUNDS) & " scans of the keypad on socket " & integer'image(C_SD + 1) & ", " &
                integer'image(n_single) & " rows checked against the single key, every read against the machine without delay");
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- protopad (item 10): Joyride, display-protopad.s
      ---------------------------------------------------------------------------------------------
      procedure prog_protopad is
         variable xr, got, v : natural;
         variable btn : std_logic_vector(11 downto 0);
         variable exp : natural;
         variable n_with, n_without : natural := 0;
      begin
         set_rise(0 ns, 2 us);
         if G_PORT = 2 then xr := 0; else xr := 1; end if;
         sync;
         for rnd in 0 to G_ROUNDS - 1 loop
            pp_present <= (rnd mod 3) /= 2;
            for i in 0 to 11 loop
               uniform(s1, s2, r);
               if r < 0.4 then btn(i) := '1'; else btn(i) := '0'; end if;
            end loop;
            pp_buttons <= btn;
            idle(50);
            idle(2 + 3 + 3);                                      -- lda #0, sta zp, sta zp
            idle(2);  sta_x(C_PRA + xr, 16#00#);                  -- lda #$00, sta CIA1_PRA,x
            idle(2);  sta_x(C_DDRA + xr, 16#1F#);                 -- lda #%00011111, sta CIA1_DDRA,x
            idle(6);                                              -- protopad_delay
            idle(2);  sta_x(C_DDRA + xr, 16#18#);                 -- lda #%00011000, sta CIA1_DDRA,x
            idle(6);                                              -- protopad_delay
            lda(C_PRA + xr, got);                                 -- lda CIA1_PRA,x
            if (t_sample - t_write) / C_T /= 10 * 32 then
               err("protopad: the read is " & integer'image((t_sample - t_write) / C_T) & " clock cycles after the write");
            end if;
            if (rnd mod 3) /= 2 then
               n_with := n_with + 1;
               if got mod 8 /= 0 then
                  err("protopad: handshake with a pad: bits 0 to 2 read " & integer'image(got mod 8) & ", expected 0");
               end if;
            else
               n_without := n_without + 1;
               if got mod 8 /= 7 then
                  err("protopad: handshake without a pad: bits 0 to 2 read " & integer'image(got mod 8) & ", expected 7");
               end if;
            end if;
            idle(2);                                              -- and #$07
            if got mod 8 /= 0 then
               idle(2 + 3);                                       -- beq (not taken), jmp not_connected
               idle(3 + 2 + 3);                                   -- ldy port, lda #, jmp change_port_view
            else
               idle(3);                                           -- beq (taken)
               for g in 0 to 3 loop
                  if g mod 2 = 0 then
                     idle(2);  sta_x(C_PRA + xr, 16#08#);         -- lda #%00001000, sta CIA1_PRA,x
                  else
                     idle(2);  sta_x(C_PRA + xr, 16#00#);         -- lda #%00000000, sta CIA1_PRA,x
                  end if;
                  idle(6);                                        -- protopad_delay
                  lda(C_PRA + xr, got);                           -- lda CIA1_PRA,x
                  exp := 0;
                  for k in 0 to 2 loop
                     if btn(3 * g + k) = '0' then exp := exp + 2 ** k; end if;
                  end loop;
                  if got mod 8 /= exp then
                     err("protopad: group " & integer'image(g) & ": bits 0 to 2 read " & integer'image(got mod 8) &
                         ", expected " & integer'image(exp));
                  end if;
                  idle(2 + 2 + 2 + 2 + 4 + 3 + 3 + 4 + 3 + 3);    -- and, eor, asl, tay, lda, ora, sta, lda, ora, sta
               end loop;
               idle(2);  sta_x(C_DDRA + xr, 16#00#);              -- lda #0, sta CIA1_DDRA,x
            end if;
            irnd(500, 3000, v);
            idle(v);
         end loop;
         finish(integer'image(n_with) & " handshakes with a pad (and their four groups), " & integer'image(n_without) &
                " without, on C64 port " & integer'image(G_PORT) & " (socket " & integer'image(C_SD + 1) & ")");
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- kernal (item 11)
      ---------------------------------------------------------------------------------------------
      procedure scnkey is
         variable row, row2, col, y : natural;
         variable done : boolean;
      begin
         idle(2 + 4 + 2 + 3);                                   -- lda #0, sta $028d, ldy #$40, sty $cb
         sta(C_PRA, 16#00#);                                    -- $EA90 sta $dc00
         lda_cmp(C_PRB, row, "SCNKEY");                         -- $EA93 ldx $dc01
         idle(2);                                               -- cpx #$ff
         if row = 255 then
            idle(3);                                            -- beq (taken)
            idle(90);                                           -- the rest of the path without a key
            idle(2);  sta(C_PRA, 16#7F#);                       -- lda #$7f, sta $dc00
            return;
         end if;
         idle(2 + 2 + 2 + 3 + 2 + 3 + 2);                       -- beq, tay, lda #, sta zp, lda #, sta zp, lda #$fe
         col := 16#FE#;
         sta(C_PRA, col);                                       -- $EAA5 sta $dc00
         done := false;
         y := 0;
         while not done loop
            idle(2 + 3);                                        -- ldx #8, pha
            loop
               lda_cmp(C_PRB, row, "SCNKEY");                   -- lda $dc01
               lda_cmp(C_PRB, row2, "SCNKEY");                  -- cmp $dc01
               exit when row = row2;
               idle(3);                                         -- bne (taken)
            end loop;
            idle(2);                                            -- bne (not taken)
            for bit in 0 to 7 loop
               if bitv(row, bit) = 1 then
                  idle(2 + 3);                                  -- lsr, bcs (taken)
               else
                  idle(2 + 2 + 3 + 5 + 2 + 2 + 2 + 2 + 4 + 4 + 3 + 4);   -- the path of a pressed key
               end if;
               y := y + 1;
               idle(2 + 2);                                     -- iny, cpy #$41
               if y >= 65 then
                  idle(3);                                      -- bcs (taken)
                  done := true;
                  exit;
               end if;
               idle(2 + 2);                                     -- bcs, dex
               if bit < 7 then
                  idle(3);                                      -- bne (taken)
               else
                  idle(2);                                      -- bne (not taken)
               end if;
            end loop;
            if not done then
               idle(2 + 4 + 2);                                 -- sec, pla, rol a
               col := (col * 2 + 1) mod 256;
               sta(C_PRA, col);                                 -- sta $dc00
               idle(3);                                         -- bne
            end if;
         end loop;
         idle(4 + 5 + 150);                                     -- pla, jmp ($028f), the decoding
         idle(2);  sta(C_PRA, 16#7F#);                          -- lda #$7f, sta $dc00
      end procedure;

      procedure prog_kernal is
         variable v, n, got, k : integer;
         variable n_scan, n_keys : natural := 0;
         variable pulled_seen : natural := 0;
      begin
         set_rise(0 ns, 2 us);
         sync;
         -- IOINIT: port A outputs with $7F, port B inputs
         sta(C_DDRA, 16#FF#);
         sta(C_PRA, 16#7F#);
         sta(C_DDRB, 16#00#);
         for irq in 0 to G_ROUNDS - 1 loop
            -- the program: reads of $DC00 (and now and then of $DC01) at 1 MHz distances
            irnd(200, 2500, n);
            while n > 0 loop
               uniform(s1, s2, r);
               if r < 0.15 then
                  lda_cmp(C_PRB, got, "program");
               else
                  lda_cmp(C_PRA, got, "program");
               end if;
               irnd(0, 12, v);
               idle(v);
               n := n - 4 - v;
            end loop;
            -- the interrupt: a key now and then, the scan
            uniform(s1, s2, r);
            if r < 0.15 then
               irnd(0, 63, k);
               keys_n(k) <= not keys_n(k);
            elsif r < 0.25 then
               keys_n <= (others => '1');
            end if;
            if keys_n /= (79 downto 0 => '1') then
               n_keys := n_keys + 1;
            end if;
            idle(40);                                           -- the entry of the interrupt
            scnkey;
            n_scan := n_scan + 1;
         end loop;
         if n_strict < 1000 or n_keys < G_ROUNDS / 10 or n_scan_pins < 100 * G_ROUNDS then
            err("kernal: coverage: " & integer'image(n_strict) & " strict reads, " & integer'image(n_keys) &
                " scans with a key, " & integer'image(n_scan_pins) & " cycles with a pulled pin of socket " &
                integer'image(C_S2 + 1));
         end if;
         if n_other_pins /= 0 then
            err("kernal: the pins of socket " & integer'image(C_S1 + 1) & " (C64 port 1) were pulled in " &
                integer'image(n_other_pins) & " cycles");
         end if;
         finish(integer'image(n_scan) & " scans (" & integer'image(n_keys) & " with a key pressed), " &
                integer'image(n_reads) & " reads, " & integer'image(n_strict) & " compared in all bits, " &
                integer'image(n_loose) & " with a joystick line that had just changed; joystick on socket " &
                integer'image(C_S2 + 1) & ", its pins pulled in " & integer'image(n_scan_pins) & " cycles, those of socket " &
                integer'image(C_S1 + 1) & " in " & integer'image(n_other_pins));
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- filter (item 12)
      ---------------------------------------------------------------------------------------------
      procedure prog_filter is
         variable got, v : integer;
      begin
         set_rise(0 ns, 2 us);
         sync;
         sta(C_DDRA, 16#FF#);
         sta(C_PRA, 16#FF#);
         for ep in 0 to G_ROUNDS - 1 loop
            sta(C_PRA, 16#E0#);                                 -- the five lines of C64 port 2 low
            for w in 0 to 4 loop                                -- 5 ms: 5 x 985 cycles plus the reads
               idle(981);
               lda_cmp(C_PRA, got, "filter");
               if got mod 32 /= 0 then
                  err("filter: the program holds the lines low, $DC00 reads " & hex(got));
               end if;
            end loop;
            sta(C_PRA, 16#FF#);                                 -- released
            lda_cmp(C_PRA, got, "filter");                      -- read four cycles later
            if got mod 32 /= 31 then
               err("filter: four cycles after the release of lines held low for 5 ms, $DC00 reads " & hex(got));
            end if;
            irnd(10, 500, v);
            idle(v);
         end loop;
         finish(integer'image(G_ROUNDS) & " releases after 5 ms, read 4 cycles later, joystick released, socket " &
                integer'image(C_S2 + 1));
      end procedure;

      ---------------------------------------------------------------------------------------------
      -- timing (RESEARCH-board.md section 10, SPEC.md section 4.2)
      ---------------------------------------------------------------------------------------------
      procedure prog_timing is
         constant LN : natural := 5 * C_S2;          -- line 0 (up) of the socket of C64 port 2
         variable got, d : natural;
         variable d_pa, d_smp, d_pin : integer;
         type sweep_t is array (0 to 6) of real;
         constant SWEEP : sweep_t := (100.0, 121.0, 121.9, 121.99, 122.01, 122.1, 130.0);
         variable exp : natural;
         variable rl : real;
         function nsec(n : integer) return string is
         begin
            return integer'image(integer(real(n) * 1.0e9 / real(G_CLK_HZ))) & " ns";
         end function;
      begin
         set_rise(0 ns, 0 ns);
         sync;
         sta(C_DDRA, 16#FF#);
         sta(C_PRA, 16#FF#);
         idle(10);
         -- 1. the distances: line 0 pulled, released by STA $DC00, read by LDA $DC00 right after it
         sta(C_PRA, 16#FE#);
         idle(200);
         sta(C_PRA, 16#FF#);
         lda(C_PRA, got);
         d_pa  := (t_pa_chg - t_write) / C_T;
         d_smp := (t_sample - t_pa_chg) / C_T;
         d_pin := (t_sample - t_sp_chg) / C_T;
         note("TB: STA $DC00 then LDA $DC00: pa_out changes " & integer'image(d_pa) & " clock cycles after the edge that " &
              "takes the write; the CIA samples the read " & integer'image(d_smp) & " clock cycles (" & nsec(d_smp) &
              ") after the change of pa_out; the register has released the pin for " & integer'image(d_pin) &
              " clock cycles; the mask (96 cycles) ended " & integer'image(d_pin - 96) &
              " clock cycles before the sample; the pin had " & integer'image(d_pin - 2) & " clock cycles (" &
              nsec(d_pin - 2) & ") to rise before the first synchronizer stage took the value that the CIA reads");
         if d_pa /= 3 or d_smp /= 125 or d_pin /= 124 then
            err("timing: expected 3, 125 and 124 clock cycles (RESEARCH-board.md section 10, SPEC.md section 4.2)");
         end if;
         -- 2. the longest rise time of the released line that this read still sees as high
         for i in SWEEP'range loop
            rmin(LN) <= SWEEP(i) * C_T;
            rmax(LN) <= SWEEP(i) * C_T;
            sta(C_PRA, 16#FE#);
            idle(200);
            sta(C_PRA, 16#FF#);
            lda(C_PRA, got);
            if SWEEP(i) < 122.0 then exp := 1; else exp := 0; end if;
            note("TB: rise time " & real'image(SWEEP(i)) & " clock cycles: the read 4 cycles after the release gives " &
                 "bit 0 = " & integer'image(bitv(got, 0)));
            if bitv(got, 0) /= exp then
               err("timing: rise time " & real'image(SWEEP(i)) & " clock cycles: bit 0 = " & integer'image(bitv(got, 0)) &
                   ", expected " & integer'image(exp));
            end if;
            idle(300);
         end loop;
         set_rise(0 ns, 2 us);
         idle(100);
         -- 3. a read 2 cycles after the write (as in turbo mode): 61 clock cycles, the value from before
         --    the pull-down; the device presses during the pull
         for ep in 0 to 2 loop
            if ep = 2 then
               dev_t(LN) <= '0';                  -- pressed before the pull
               idle(20);
            end if;
            sta(C_PRA, 16#FE#);
            idle(50);
            dev_t(LN) <= '0';                     -- pressed during the pull
            idle(50);
            idle(3);
            bus_cycle('w', C_PRA, 16#FF#, d);
            if ep = 1 then
               idle(3);                          -- the read 4 cycles after the write
            else
               idle(1);                          -- 2 cycles after the write
            end if;
            bus_cycle('r', C_PRA, 0, got);
            d_smp := (t_sample - t_pa_chg) / C_T;
            if ep = 0 then
               note("TB: a read 2 cycles after the write samples " & integer'image(d_smp) & " clock cycles (" & nsec(d_smp) &
                    ") after the change of pa_out and gives bit 0 = " & integer'image(bitv(got, 0)) &
                    " (the device pressed during the pull: the value from before the pull-down)");
               if d_smp /= 61 or bitv(got, 0) /= 1 then
                  err("timing: the read 2 cycles after the write: expected 61 clock cycles and bit 0 = 1");
               end if;
            elsif ep = 1 then
               note("TB: the same read 4 cycles after the write gives bit 0 = " & integer'image(bitv(got, 0)) &
                    " (the device, after the mask)");
               if bitv(got, 0) /= 0 then
                  err("timing: the read 4 cycles after the write: expected bit 0 = 0");
               end if;
            else
               note("TB: a read 2 cycles after the write with the device pressed before the pull gives bit 0 = " &
                    integer'image(bitv(got, 0)));
               if bitv(got, 0) /= 0 then
                  err("timing: the read 2 cycles after the write, the device pressed before: expected bit 0 = 0");
               end if;
            end if;
            dev_t(LN) <= '1';
            idle(300);
         end loop;
         finish("clock " & integer'image(G_CLK_HZ) & " Hz");
      end procedure;

   begin
      if G_PART = "guard" then
         prog_guard;
      elsif G_PART = "snes" then
         prog_snes;
      elsif G_PART = "multijoy" then
         prog_multijoy;
      elsif G_PART = "keypad" then
         prog_keypad;
      elsif G_PART = "protopad" then
         prog_protopad;
      elsif G_PART = "kernal" then
         prog_kernal;
      elsif G_PART = "filter" then
         prog_filter;
      elsif G_PART = "timing" then
         prog_timing;
      end if;
      err("unknown part " & G_PART);
      finish("unknown part");
   end process cpu_proc;

end architecture sim;
