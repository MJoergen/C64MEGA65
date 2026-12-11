----------------------------------------------------------------------------------
-- Bi-directional joystick ports (GitHub issue #98): the conditioning alone (M2M/vhdl/debouncer.vhd)
--
-- DUT: debouncer, without a mapping of G_GUARD (the default of its entity, as in framework.vhd) while
-- G_DEFAULT is true, with G_GUARD of the bench otherwise. Beside it:
--   ref    debouncer_ref, the entity of commit 8398d05 (renamed by run.sh), with the same inputs
--   model  sections 4.1 and 4.2 of doc/dev-joyports/SPEC.md, written from the text: the expected
--          pull of every line (m_pull), the synchronizer (m_live), the mask as "pull is '0' in this
--          cycle or was '0' in one of the G_GUARD cycles before" (m_last0, no counter), held
--          (m_held) and the line of the device (m_dev)
--
-- Checked in the middle of every clock cycle (at the falling edge), in every part:
--   * sock_pull_1_n_o and sock_pull_2_n_o equal m_pull (SPEC.md section 7 item 2)
--   * each C64 port: '1' while it is off; the lines of ref while its socket is in Amiga mode
--     (item 1); m_dev of its socket otherwise (item 3)
--   * the four paddle outputs equal those of ref (item 1)
--   * a socket that is in Amiga mode and was in Amiga mode one clock cycle before has its five pin
--     outputs at '1' (item 1)
--
-- Parts (G_PART), each with its own stimulus and coverage requirements:
--   identity  random settings with the Amiga mode in most of the cycles, random pins with presses
--             shorter and longer than the 1 ms filter, random paddle values that press and release
--             the right and the middle button of the mice, the MEGA key, the right click switch;
--             coverage: every line of a socket in Amiga mode seen at '0' and '1', the paddle outputs
--             of a mouse changing
--   outputs   the settings (flip, Amiga, on/off, reset_n) and the ten bits of the core change at
--             random clock cycles; coverage: all 64 combinations of the six settings with a pulled
--             bit, every output seen at '0'
--   inputs    C64 mode most of the time, pulls of random length with gaps shorter and longer than
--             G_GUARD, pins that change at random times (not aligned to the clock); coverage per
--             line: cycles in which the mask decides (masked and live /= held), re-triggers of the
--             mask, both settings of the port switcher
--   edges     directed: a pull of a random length; the pin changes so that the synchronized line
--             changes in the cycle before the mask, in the first masked cycle, in the cycle after,
--             in the last masked cycle, in the one before and in the first unmasked cycle; the
--             expected line is computed by the directed process itself (held from the first to the
--             last masked cycle, live outside); every line, both port switcher settings
--   echo      tb_pin models: a line is low while the board pulls it and rises within
--             0 .. G_GUARD - 3 clock cycles after the release; no device: the C64 never sees a line
--             low (item 4); a device that starts to hold a line during a pull or its mask: '1' up to
--             the last masked cycle, '0' from the first cycle that is not masked; a device that
--             holds the line before the pull: '0' throughout; control: with a rise time beyond the
--             mask the bench has to see the echo
--   powerup   all ten pin outputs and all ten lines are '1' from time 0 (before the first clock
--             edge) with the pins high, with and without a reset at the start, also while the core
--             asks to pull (item 5)
--
-- Ends with "TB: RESULT PASS" or "TB: RESULT FAIL"; G_STOP stops at the first error.
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.env.all;

entity tb_cond is
   generic (
      G_PART     : string   := "inputs";
      G_SEED     : positive := 1;
      G_GUARD    : natural  := 96;         -- the mask of the model (and of the DUT if G_DEFAULT is false)
      G_DEFAULT  : boolean  := true;       -- true: the DUT without a mapping of G_GUARD, with the default of its
                                           -- entity as in framework.vhd; G_GUARD has to be 96, the value that ships
      G_CLK_HZ   : positive := 31_527_778;     -- clock of the bench
      G_FREQ     : positive := 31_527_778;     -- CLK_FREQ of the debouncers (times of the 1 ms filter and the mice)
      G_CYCLES   : positive := 400_000;        -- length of the random parts in clock cycles
      G_STOP     : boolean  := false
   );
end entity tb_cond;

architecture sim of tb_cond is

   constant C_T       : time := 2 * (1 sec / G_CLK_HZ / 2);    -- the clock period, a whole multiple of the half period

   subtype line5 is std_logic_vector(4 downto 0);
   type pot4 is array (0 to 3) of std_logic_vector(7 downto 0);
   type int10 is array (0 to 9) of integer;

   signal clk         : std_logic := '0';
   signal cyc         : natural := 0;          -- number of rising clock edges so far
   signal running     : boolean := true;

   -- inputs of the DUT and of ref
   signal reset_n     : std_logic := '1';
   signal flip        : std_logic := '0';
   signal on1, on2    : std_logic := '1';
   signal amiga       : std_logic_vector(1 downto 0) := "00";
   signal rclick_sw   : std_logic_vector(1 downto 0) := "00";
   signal mega_n      : std_logic := '1';
   signal pins        : std_logic_vector(9 downto 0) := (others => '1');   -- socket 1: 0 to 4, socket 2: 5 to 9
   signal c64p1       : line5 := (others => '1');
   signal c64p2       : line5 := (others => '1');
   signal pots_in     : pot4 := (others => x"FF");

   -- pins from the directed parts and from the pin models
   signal pins_rnd    : std_logic_vector(9 downto 0) := (others => '1');
   signal pins_dir    : std_logic_vector(9 downto 0) := (others => '1');
   signal pins_mod    : std_logic_vector(9 downto 0) := (others => '1');
   signal dev_n       : std_logic_vector(9 downto 0) := (others => '1');
   signal rise_min    : time := 0 ns;
   signal rise_max    : time := 0 ns;

   -- outputs
   signal d1, d2, r1, r2 : line5;               -- C64 port 1 and 2 of the DUT and of ref
   signal sp1, sp2       : line5;               -- pin outputs of the DUT
   signal dpots, rpots   : pot4;

   -- model
   signal m_pull      : std_logic_vector(9 downto 0) := (others => '1');
   signal m_d, m_live : std_logic_vector(9 downto 0) := (others => '1');
   signal m_held      : std_logic_vector(9 downto 0) := (others => '1');
   signal m_last0     : int10 := (others => -1_000_000_000);
   signal m_masked    : std_logic_vector(9 downto 0);
   signal m_dev       : std_logic_vector(9 downto 0);
   signal m_amiga_q   : std_logic_vector(1 downto 0) := "00";

   -- bookkeeping
   signal errors      : natural := 0;
   signal dir_errors  : natural := 0;
   signal echo_seen   : natural := 0;       -- control of the part echo: echoes seen with the long rise
   signal ctrl_phase  : boolean := false;

   function s_of(p : natural; f : std_logic) return natural is   -- socket (0, 1) of C64 port p (1, 2)
   begin
      if (p = 1) = (f = '0') then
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

   procedure rnd(variable s1, s2 : inout positive; variable r : out real) is
   begin
      uniform(s1, s2, r);
   end procedure;

   -- uniform integer in lo .. hi
   procedure irnd(variable s1, s2 : inout positive; lo, hi : integer; variable v : out integer) is
      variable r : real;
   begin
      uniform(s1, s2, r);
      v := lo + integer(floor(r * real(hi - lo + 1)));
      if v > hi then
         v := hi;
      end if;
   end procedure;

begin

   clk <= not clk after C_T / 2 when running;

   count_proc : process (clk)
   begin
      if rising_edge(clk) then
         cyc <= cyc + 1;
      end if;
   end process;

   pins <= pins_dir when G_PART = "edges" or G_PART = "powerup" else
           pins_mod when G_PART = "echo" else
           pins_rnd;

   ------------------------------------------------------------------------------
   -- DUT and ref
   ------------------------------------------------------------------------------

   -- the DUT with the default of G_GUARD of its entity (as framework.vhd instantiates it), or with G_GUARD
   gen_dut_default : if G_DEFAULT generate
      dut : entity work.debouncer
         generic map (CLK_FREQ => G_FREQ)
         port map (
            clk => clk, reset_n => reset_n, flip_joys_i => flip, joy_1_on => on1, joy_2_on => on2,
            joy_1_up_n => pins(0), joy_1_down_n => pins(1), joy_1_left_n => pins(2),
            joy_1_right_n => pins(3), joy_1_fire_n => pins(4),
            dbnce_joy1_up_n => d1(0), dbnce_joy1_down_n => d1(1), dbnce_joy1_left_n => d1(2),
            dbnce_joy1_right_n => d1(3), dbnce_joy1_fire_n => d1(4),
            joy_2_up_n => pins(5), joy_2_down_n => pins(6), joy_2_left_n => pins(7),
            joy_2_right_n => pins(8), joy_2_fire_n => pins(9),
            dbnce_joy2_up_n => d2(0), dbnce_joy2_down_n => d2(1), dbnce_joy2_left_n => d2(2),
            dbnce_joy2_right_n => d2(3), dbnce_joy2_fire_n => d2(4),
            c64_pull_1_n_i => c64p1, c64_pull_2_n_i => c64p2,
            sock_pull_1_n_o => sp1, sock_pull_2_n_o => sp2,
            amiga_i => amiga, amiga_rclick_i => rclick_sw, mega_key_n_i => mega_n,
            pot1_x_i => pots_in(0), pot1_y_i => pots_in(1), pot2_x_i => pots_in(2), pot2_y_i => pots_in(3),
            pot1_x_o => dpots(0), pot1_y_o => dpots(1), pot2_x_o => dpots(2), pot2_y_o => dpots(3)
         );
   end generate gen_dut_default;

   gen_dut_mapped : if not G_DEFAULT generate
      dut : entity work.debouncer
         generic map (CLK_FREQ => G_FREQ, G_GUARD => G_GUARD)
         port map (
            clk => clk, reset_n => reset_n, flip_joys_i => flip, joy_1_on => on1, joy_2_on => on2,
            joy_1_up_n => pins(0), joy_1_down_n => pins(1), joy_1_left_n => pins(2),
            joy_1_right_n => pins(3), joy_1_fire_n => pins(4),
            dbnce_joy1_up_n => d1(0), dbnce_joy1_down_n => d1(1), dbnce_joy1_left_n => d1(2),
            dbnce_joy1_right_n => d1(3), dbnce_joy1_fire_n => d1(4),
            joy_2_up_n => pins(5), joy_2_down_n => pins(6), joy_2_left_n => pins(7),
            joy_2_right_n => pins(8), joy_2_fire_n => pins(9),
            dbnce_joy2_up_n => d2(0), dbnce_joy2_down_n => d2(1), dbnce_joy2_left_n => d2(2),
            dbnce_joy2_right_n => d2(3), dbnce_joy2_fire_n => d2(4),
            c64_pull_1_n_i => c64p1, c64_pull_2_n_i => c64p2,
            sock_pull_1_n_o => sp1, sock_pull_2_n_o => sp2,
            amiga_i => amiga, amiga_rclick_i => rclick_sw, mega_key_n_i => mega_n,
            pot1_x_i => pots_in(0), pot1_y_i => pots_in(1), pot2_x_i => pots_in(2), pot2_y_i => pots_in(3),
            pot1_x_o => dpots(0), pot1_y_o => dpots(1), pot2_x_o => dpots(2), pot2_y_o => dpots(3)
         );
   end generate gen_dut_mapped;

   guard_arg_proc : process
   begin
      if G_DEFAULT and G_GUARD /= 96 then
         report "TB_ERROR: G_DEFAULT true needs G_GUARD 96, the value that ships; -gG_DEFAULT=false sweeps G_GUARD" severity error;
         report "TB: RESULT FAIL" severity note;
         stop;
      end if;
      wait;
   end process guard_arg_proc;

   ref : entity work.debouncer_ref
      generic map (CLK_FREQ => G_FREQ)
      port map (
         clk => clk, reset_n => reset_n, flip_joys_i => flip, joy_1_on => on1, joy_2_on => on2,
         joy_1_up_n => pins(0), joy_1_down_n => pins(1), joy_1_left_n => pins(2),
         joy_1_right_n => pins(3), joy_1_fire_n => pins(4),
         dbnce_joy1_up_n => r1(0), dbnce_joy1_down_n => r1(1), dbnce_joy1_left_n => r1(2),
         dbnce_joy1_right_n => r1(3), dbnce_joy1_fire_n => r1(4),
         joy_2_up_n => pins(5), joy_2_down_n => pins(6), joy_2_left_n => pins(7),
         joy_2_right_n => pins(8), joy_2_fire_n => pins(9),
         dbnce_joy2_up_n => r2(0), dbnce_joy2_down_n => r2(1), dbnce_joy2_left_n => r2(2),
         dbnce_joy2_right_n => r2(3), dbnce_joy2_fire_n => r2(4),
         amiga_i => amiga, amiga_rclick_i => rclick_sw, mega_key_n_i => mega_n,
         pot1_x_i => pots_in(0), pot1_y_i => pots_in(1), pot2_x_i => pots_in(2), pot2_y_i => pots_in(3),
         pot1_x_o => rpots(0), pot1_y_o => rpots(1), pot2_x_o => rpots(2), pot2_y_o => rpots(3)
      );

   ------------------------------------------------------------------------------
   -- Model of SPEC.md sections 4.1 and 4.2
   ------------------------------------------------------------------------------

   model_proc : process (clk)
      variable p  : natural;
      variable pon : std_logic;
      variable c  : line5;
   begin
      if rising_edge(clk) then
         -- 4.1: pull(s)(k) becomes bit k of the C64 port p of the socket if reset_n is '1', the
         -- socket is not in Amiga mode and port p is on; otherwise '1'
         for s in 0 to 1 loop
            if (s = 0) = (flip = '0') then
               p := 1;
            else
               p := 2;
            end if;
            if p = 1 then
               pon := on1;
               c  := c64p1;
            else
               pon := on2;
               c  := c64p2;
            end if;
            if reset_n = '1' and amiga(s) = '0' and pon = '1' then
               m_pull(5 * s + 4 downto 5 * s) <= c;
            else
               m_pull(5 * s + 4 downto 5 * s) <= "11111";
            end if;
         end loop;
         -- 4.2: two synchronizer flip-flops; the last cycle with pull '0'; held takes live at every
         -- edge at which the line is not masked
         m_d    <= pins;
         m_live <= m_d;
         for i in 0 to 9 loop
            if m_pull(i) = '0' then
               m_last0(i) <= cyc;
            end if;
            if m_masked(i) = '0' then
               m_held(i) <= m_live(i);
            end if;
         end loop;
         m_amiga_q <= amiga;
      end if;
   end process model_proc;

   gen_model : for i in 0 to 9 generate
      m_masked(i) <= '1' when m_pull(i) = '0' or cyc - m_last0(i) <= G_GUARD else '0';
      m_dev(i)    <= m_held(i) when m_masked(i) = '1' else m_live(i);
   end generate gen_model;

   ------------------------------------------------------------------------------
   -- Checks in the middle of every clock cycle
   ------------------------------------------------------------------------------

   check_proc : process (clk)
      variable s    : natural;
      variable exp  : line5;
      variable got  : line5;
      variable pon   : std_logic;
      variable n    : natural := 0;
      procedure fail(msg : string) is
      begin
         n := n + 1;
         if n <= 20 then
            report "TB_ERROR: cycle " & integer'image(cyc) & ": " & msg severity error;
         end if;
         errors <= n;
      end procedure;
   begin
      if falling_edge(clk) then
         -- item 2: the pin outputs
         if sp1 /= m_pull(4 downto 0) or sp2 /= m_pull(9 downto 5) then
            fail("pin outputs " & str(sp2) & " " & str(sp1) & ", expected " & str(m_pull(9 downto 5)) & " " &
                 str(m_pull(4 downto 0)) & " (socket 2, socket 1; fire .. up)");
         end if;
         -- items 1 and 3: the lines of the C64 ports
         for p in 1 to 2 loop
            s := s_of(p, flip);
            if p = 1 then
               pon  := on1;
               got := d1;
            else
               pon  := on2;
               got := d2;
            end if;
            if pon = '0' then
               exp := "11111";
            elsif amiga(s) = '1' then
               if p = 1 then
                  exp := r1;
               else
                  exp := r2;
               end if;
            else
               exp := m_dev(5 * s + 4 downto 5 * s);
            end if;
            if got /= exp then
               fail("C64 port " & integer'image(p) & " (socket " & integer'image(s + 1) & ", Amiga " &
                    std_logic'image(amiga(s)) & ", on " & std_logic'image(pon) & "): " & str(got) &
                    ", expected " & str(exp) & " (fire .. up)");
            end if;
         end loop;
         -- item 1: the paddles; a socket in Amiga mode is not pulled low
         if dpots /= rpots then
            fail("paddle outputs differ from those of 8398d05");
         end if;
         for k in 0 to 1 loop
            if amiga(k) = '1' and m_amiga_q(k) = '1' then
               if (k = 0 and sp1 /= "11111") or (k = 1 and sp2 /= "11111") then
                  fail("socket " & integer'image(k + 1) & " in Amiga mode is pulled low");
               end if;
            end if;
         end loop;
         if G_STOP and n > 0 then
            report "TB: RESULT FAIL" severity note;
            stop;
         end if;
      end if;
   end process check_proc;

   ------------------------------------------------------------------------------
   -- Random stimulus: settings, bits of the core, pins, paddles (parts identity, outputs, inputs)
   ------------------------------------------------------------------------------

   gen_random : if G_PART = "identity" or G_PART = "outputs" or G_PART = "inputs" generate

      -- settings and the bits of the core change right after a rising edge (they come from registers
      -- of the same clock domain)
      settings_proc : process
         variable s1 : positive := G_SEED;
         variable s2 : positive := 101 + G_SEED;
         variable r  : real;
         variable v  : integer;
         variable p_set, p_bit, p_amiga, p_off, p_reset : real;
         variable burst : integer := 0;
      begin
         if G_PART = "identity" then
            -- a mouse loses its "pull-up seen" when its socket leaves the Amiga mode, and it needs the
            -- confirmation time (4 ms at G_FREQ) to set it again: the settings change at a rate that
            -- scales with G_FREQ
            p_set := 1.0 / (2000.0 * real(G_FREQ / 3152778));
            p_bit := 1.0 / 60.0;  p_amiga := 0.8; p_off := 0.1; p_reset := 0.02;
         elsif G_PART = "outputs" then
            p_set := 1.0 / 40.0;   p_bit := 1.0 / 8.0;   p_amiga := 0.5; p_off := 0.5; p_reset := 0.5;
         else
            p_set := 1.0 / 1000.0; p_bit := 1.0 / 30.0;  p_amiga := 0.1; p_off := 0.05; p_reset := 0.01;
         end if;
         -- the framework starts in reset (the reset manager): the 1 ms debouncers of the fire lines,
         -- whose result has no initial value, take their value of reset
         reset_n <= '0';
         for w in 1 to 10 loop
            wait until rising_edge(clk);
         end loop;
         reset_n <= '1';
         while cyc < G_CYCLES loop
            wait until rising_edge(clk);
            -- settings
            rnd(s1, s2, r);
            if r < p_set then
               irnd(s1, s2, 0, 6, v);
               rnd(s1, s2, r);
               case v is
                  when 0 => flip <= not flip;
                  when 1 => if r < p_amiga then amiga(0) <= '1'; else amiga(0) <= '0'; end if;
                  when 2 => if r < p_amiga then amiga(1) <= '1'; else amiga(1) <= '0'; end if;
                  when 3 => if r < p_off then on1 <= '0'; else on1 <= '1'; end if;
                  when 4 => if r < p_off then on2 <= '0'; else on2 <= '1'; end if;
                  when 5 => if r < p_reset then reset_n <= '0'; else reset_n <= '1'; end if;
                  when others => rclick_sw <= std_logic_vector(to_unsigned(integer(floor(r * 4.0)) mod 4, 2));
               end case;
            end if;
            -- bits of the core: single flips, and now and then a burst in which they change often
            -- (pulls of one clock cycle and gaps shorter than G_GUARD)
            if burst > 0 then
               burst := burst - 1;
            else
               rnd(s1, s2, r);
               if r < 1.0 / 3000.0 then
                  irnd(s1, s2, 50, 400, burst);
               end if;
            end if;
            for k in 0 to 9 loop
               rnd(s1, s2, r);
               if (burst > 0 and r < 0.3) or r < p_bit / 10.0 then
                  if k < 5 then
                     c64p1(k) <= not c64p1(k);
                  else
                     c64p2(k - 5) <= not c64p2(k - 5);
                  end if;
               end if;
            end loop;
            -- MEGA key
            rnd(s1, s2, r);
            if r < 1.0 / 5000.0 then
               mega_n <= not mega_n;
            end if;
         end loop;
         wait;
      end process settings_proc;

      -- pins: each one toggles at times that are not aligned to the clock, after short, medium or
      -- long holds (the long ones are longer than the 1 ms filter at G_FREQ)
      gen_pins : for i in 0 to 9 generate
         pin_proc : process
            variable s1 : positive := G_SEED * 17 + i + 1;
            variable s2 : positive := 3 + i * 7919;
            variable r  : real;
            variable n  : integer;
            constant C_FILTER : integer := G_FREQ / 1000;   -- cycles of the 1 ms filter
         begin
            while cyc < G_CYCLES loop
               rnd(s1, s2, r);
               if r < 0.45 then
                  irnd(s1, s2, 1, 40, n);
               elsif r < 0.8 then
                  irnd(s1, s2, 40, 400, n);
               else
                  irnd(s1, s2, C_FILTER / 2, C_FILTER * 3, n);
               end if;
               -- after n clock cycles, at a time within the cycle that keeps 1 ns away from the
               -- rising edges
               rnd(s1, s2, r);
               wait for C_T * (n - 1);
               wait until rising_edge(clk);
               wait for 1 ns + (C_T - 2 ns) * r;
               pins_rnd(i) <= not pins_rnd(i);
            end loop;
            wait;
         end process pin_proc;
      end generate gen_pins;

      -- paddle values: each one held for a random time; values below 128 (a pull-up seen), above 191
      -- (a pressed button of a mouse that has pull-ups) or in between
      gen_pots : for i in 0 to 3 generate
         pot_proc : process
            variable s1 : positive := G_SEED * 31 + i + 5;
            variable s2 : positive := 77 + i * 1009;
            variable r  : real;
            variable n  : integer;
         begin
            while cyc < G_CYCLES loop
               -- the confirmation time of a button of amiga_mouse.vhd is 4 ms at G_FREQ
               irnd(s1, s2, 2000 * (G_FREQ / 3152778), 60000 * (G_FREQ / 3152778), n);
               wait for C_T * n;
               wait until rising_edge(clk);
               rnd(s1, s2, r);
               if r < 0.45 then
                  pots_in(i) <= std_logic_vector(to_unsigned(255 - integer(floor(r * 100.0)), 8));   -- true value small
               elsif r < 0.9 then
                  pots_in(i) <= std_logic_vector(to_unsigned(integer(floor((r - 0.45) * 100.0)), 8)); -- true value large
               else
                  pots_in(i) <= std_logic_vector(to_unsigned(100 + integer(floor((r - 0.9) * 300.0)), 8));
               end if;
            end loop;
            wait;
         end process pot_proc;
      end generate gen_pots;

      -- coverage
      cover_proc : process
         type cnt64 is array (0 to 63) of natural;
         variable combos    : cnt64 := (others => 0);
         variable out0      : int10 := (others => 0);
         variable decides   : int10 := (others => 0);
         variable retrig    : int10 := (others => 0);
         variable flips     : int10 := (others => 0);
         variable am0, am1  : int10 := (others => 0);      -- lines of a socket in Amiga mode at '0' / '1'
         variable potchg    : natural := 0;
         variable rpots_q   : pot4 := (others => x"00");
         variable idx, s    : natural;
         variable pulled    : boolean;
         variable lines     : line5;
         variable bad       : natural := 0;
         variable l         : std.textio.line;
         variable pull_q    : std_logic_vector(9 downto 0) := (others => '1');
      begin
         while cyc < G_CYCLES loop
            wait until falling_edge(clk);
            -- outputs
            idx := 0;
            if flip = '1' then idx := idx + 1; end if;
            if amiga(0) = '1' then idx := idx + 2; end if;
            if amiga(1) = '1' then idx := idx + 4; end if;
            if on1 = '1' then idx := idx + 8; end if;
            if on2 = '1' then idx := idx + 16; end if;
            if reset_n = '1' then idx := idx + 32; end if;
            pulled := c64p1 /= "11111" or c64p2 /= "11111";
            if pulled then
               combos(idx) := combos(idx) + 1;
            end if;
            for i in 0 to 9 loop
               if m_pull(i) = '0' then
                  out0(i) := out0(i) + 1;
               end if;
               -- inputs: the mask decides; a pull again while the guard still runs
               if m_masked(i) = '1' and m_live(i) /= m_held(i) then
                  decides(i) := decides(i) + 1;
               end if;
               if m_pull(i) = '0' and pull_q(i) = '1' and cyc - m_last0(i) <= G_GUARD then
                  retrig(i) := retrig(i) + 1;
               end if;
               if m_masked(i) = '1' and m_live(i) /= m_held(i) and flip = '1' then
                  flips(i) := flips(i) + 1;
               end if;
            end loop;
            -- identity: the lines of sockets in Amiga mode
            for p in 1 to 2 loop
               s := s_of(p, flip);
               if amiga(s) = '1' and ((p = 1 and on1 = '1') or (p = 2 and on2 = '1')) then
                  if p = 1 then lines := r1; else lines := r2; end if;
                  for k in 0 to 4 loop
                     if lines(k) = '0' then
                        am0(5 * s + k) := am0(5 * s + k) + 1;
                     else
                        am1(5 * s + k) := am1(5 * s + k) + 1;
                     end if;
                  end loop;
               end if;
            end loop;
            if (amiga(0) = '1' or amiga(1) = '1') and rpots /= rpots_q then
               potchg := potchg + 1;
            end if;
            rpots_q := rpots;
            pull_q  := m_pull;
         end loop;
         -- requirements
         if G_PART = "outputs" then
            for c in 0 to 63 loop
               if combos(c) < 20 then
                  bad := bad + 1;
                  report "TB_ERROR: coverage: combination " & integer'image(c) & " of the settings seen " &
                         integer'image(combos(c)) & " times with a pulled bit" severity error;
               end if;
            end loop;
            for i in 0 to 9 loop
               if out0(i) < 100 then
                  bad := bad + 1;
                  report "TB_ERROR: coverage: pin output " & integer'image(i) & " at '0' in " &
                         integer'image(out0(i)) & " cycles" severity error;
               end if;
            end loop;
         elsif G_PART = "inputs" then
            for i in 0 to 9 loop
               -- with G_GUARD 1 a pull right after a release is a pull in the next cycle: no re-trigger
               if decides(i) < 50 or (retrig(i) < 5 and G_GUARD >= 2) or flips(i) < 10 then
                  bad := bad + 1;
                  report "TB_ERROR: coverage: line " & integer'image(i) & ": the mask decided in " &
                         integer'image(decides(i)) & " cycles (" & integer'image(flips(i)) &
                         " with the port switcher on), " & integer'image(retrig(i)) & " re-triggers" severity error;
               end if;
            end loop;
         else
            for i in 0 to 9 loop
               -- left and right of a mouse are always released
               if (i mod 5 = 2 or i mod 5 = 3) then
                  if am1(i) < 1000 then
                     bad := bad + 1;
                     report "TB_ERROR: coverage: Amiga line " & integer'image(i) & " compared in " &
                            integer'image(am1(i)) & " cycles" severity error;
                  end if;
               elsif am0(i) < 1000 or am1(i) < 1000 then
                  bad := bad + 1;
                  report "TB_ERROR: coverage: Amiga line " & integer'image(i) & " at '0' in " &
                         integer'image(am0(i)) & " cycles, at '1' in " & integer'image(am1(i)) severity error;
               end if;
            end loop;
            if potchg < 20 then
               bad := bad + 1;
               report "TB_ERROR: coverage: the paddle outputs of a mouse changed " & integer'image(potchg) &
                      " times" severity error;
            end if;
         end if;
         std.textio.write(l, string'("TB: part " & G_PART & ": " & integer'image(G_CYCLES) & " cycles"));
         std.textio.writeline(std.textio.output, l);
         if G_PART = "inputs" then
            std.textio.write(l, string'("TB: line 0: the mask decided in " & integer'image(decides(0)) & " cycles, " &
                             integer'image(retrig(0)) & " re-triggers"));
            std.textio.writeline(std.textio.output, l);
         end if;
         if bad > 0 or errors > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors) & " errors, " & integer'image(bad) &
                   " coverage failures)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end process cover_proc;

   end generate gen_random;

   ------------------------------------------------------------------------------
   -- Directed: the first and the last masked cycle (part edges)
   ------------------------------------------------------------------------------

   gen_edges : if G_PART = "edges" generate

      -- Timing: right after the rising edge that ends cycle X the process reads cyc = X. A bit of the
      -- core that changes then is '0' from cycle X + 1; the register of the DUT pulls from cycle X + 2.
      -- A pin that changes during cycle c reaches the synchronized line (live) in cycle c + 2.
      edges_proc : process
         variable s1 : positive := G_SEED;
         variable s2 : positive := 999 + G_SEED;
         variable len, tgt, c_start, p0, pend, nxt : integer;
         variable s, p, k : integer;
         variable v_old, v_new, live, held, expv, got : std_logic;
         variable masked : boolean;
         variable n_ep : natural := 0;
         variable bad : natural := 0;
         variable l : std.textio.line;
         type offs_t is array (0 to 5) of integer;
         variable offs : offs_t;
         -- the C64 line of socket sk, line kk
         impure function c64_line(sk, kk : natural) return std_logic is
         begin
            if s_of(1, flip) = sk then
               return d1(kk);
            end if;
            return d2(kk);
         end function;
         procedure set_bit(pp, kk : natural; v : std_logic) is
         begin
            if pp = 1 then
               c64p1(kk) <= v;
            else
               c64p2(kk) <= v;
            end if;
         end procedure;
      begin
         reset_n <= '1'; on1 <= '1'; on2 <= '1'; amiga <= "00";
         for rep in 0 to 1 loop
            for i in 0 to 9 loop
               for o in 0 to 5 loop
                  s := i / 5;
                  k := i mod 5;
                  -- port switcher: off in the first round, on in the second
                  if rep = 0 then flip <= '0'; else flip <= '1'; end if;
                  -- quiet time
                  for w in 0 to G_GUARD + 10 loop
                     wait until rising_edge(clk);
                  end loop;
                  p := 1;
                  if s_of(2, flip) = s then p := 2; end if;
                  irnd(s1, s2, 1, 12, len);
                  v_old   := pins_dir(i);
                  v_new   := not v_old;
                  c_start := cyc + 5;                 -- the core's bit is '0' from this cycle
                  p0      := c_start + 1;             -- the first cycle with pull '0'
                  pend    := p0 + len - 1;            -- the last; the core's bit is '1' again in it
                  offs    := (p0 - 1, p0, p0 + 1, pend + G_GUARD - 1, pend + G_GUARD, pend + G_GUARD + 1);
                  tgt     := offs(o);                 -- the cycle in which live changes
                  loop
                     nxt := cyc + 1;
                     if nxt = c_start then set_bit(p, k, '0'); end if;
                     if nxt = pend then set_bit(p, k, '1'); end if;
                     if nxt = tgt - 2 then
                        wait for C_T / 3;
                        pins_dir(i) <= v_new;
                     end if;
                     wait until falling_edge(clk);    -- in cycle nxt
                     -- the expectation, from the cycle numbers alone
                     if nxt >= tgt then live := v_new; else live := v_old; end if;
                     if p0 - 1 >= tgt then held := v_new; else held := v_old; end if;
                     masked := nxt >= p0 and nxt <= pend + G_GUARD;
                     if masked then expv := held; else expv := live; end if;
                     got := c64_line(s, k);
                     if got /= expv then
                        bad := bad + 1;
                        if bad <= 20 then
                           report "TB_ERROR: edges: line " & integer'image(i) & ", pull from cycle " & integer'image(p0) &
                                  " to " & integer'image(pend) & ", the synchronized line changes in cycle " &
                                  integer'image(tgt) & ": in cycle " & integer'image(nxt) & " the C64 sees " &
                                  std_logic'image(got) & ", expected " & std_logic'image(expv) severity error;
                        end if;
                        if G_STOP then
                           report "TB: RESULT FAIL" severity note;
                           stop;
                        end if;
                     end if;
                     exit when nxt >= pend + G_GUARD + 3;
                     wait until rising_edge(clk);
                  end loop;
                  n_ep := n_ep + 1;
               end loop;
            end loop;
         end loop;
         dir_errors <= bad;
         wait until falling_edge(clk);
         std.textio.write(l, string'("TB: part edges: " & integer'image(n_ep) & " episodes, G_GUARD " &
                          integer'image(G_GUARD)));
         std.textio.writeline(std.textio.output, l);
         if bad > 0 or errors > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors + bad) & " errors)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end process edges_proc;

   end generate gen_edges;

   ------------------------------------------------------------------------------
   -- No echo (part echo): pin models
   ------------------------------------------------------------------------------

   gen_echo : if G_PART = "echo" generate
      signal board  : std_logic_vector(9 downto 0);
      type nat10 is array (0 to 9) of natural;
      type time10 is array (0 to 9) of time;
      signal rel    : nat10;
      signal rlast  : time10;
   begin
      board <= sp2 & sp1;

      gen_lines : for i in 0 to 9 generate
         pin_i : entity work.tb_pin
            generic map (G_SEED => G_SEED * 13 + i)
            port map (board_n_i => board(i), dev_n_i => dev_n(i), rise_min_i => rise_min, rise_max_i => rise_max,
                      level_o => pins_mod(i), releases_o => rel(i), rise_last_o => rlast(i));
      end generate gen_lines;

      echo_proc : process
         variable s1 : positive := G_SEED;
         variable s2 : positive := 4242 + G_SEED;
         variable r  : real;
         variable v, i, s, k, p, len : integer;
         variable bad : natural := 0;
         variable l : std.textio.line;
         variable n_hold, n_pre : natural := 0;
         variable c_start, p0, pend, t_dev, nxt : integer;
         variable got : std_logic;
         impure function c64_line(sk, kk : natural) return std_logic is
         begin
            if s_of(1, flip) = sk then
               return d1(kk);
            end if;
            return d2(kk);
         end function;
         procedure err(msg : string) is
         begin
            bad := bad + 1;
            if bad <= 20 then
               report "TB_ERROR: echo: cycle " & integer'image(cyc) & ": " & msg severity error;
            end if;
            if G_STOP then
               report "TB: RESULT FAIL" severity note;
               stop;
            end if;
         end procedure;
      begin
         reset_n <= '1'; on1 <= '1'; on2 <= '1'; amiga <= "00";
         -- phase 1: no device, random pulls of the core, rise within 0 .. G_GUARD - 3 cycles
         rise_min <= 0 ns;
         rise_max <= C_T * (G_GUARD - 3);
         for n in 0 to G_CYCLES - 1 loop
            wait until rising_edge(clk);
            if n mod 50_000 = 0 then
               rnd(s1, s2, r);
               if r < 0.5 then flip <= '0'; else flip <= '1'; end if;
            end if;
            for b in 0 to 9 loop
               rnd(s1, s2, r);
               if r < 1.0 / 40.0 then
                  if b < 5 then c64p1(b) <= not c64p1(b); else c64p2(b - 5) <= not c64p2(b - 5); end if;
               end if;
            end loop;
            wait until falling_edge(clk);
            if d1 /= "11111" or d2 /= "11111" then
               err("no device, the C64 sees " & str(d1) & " " & str(d2) & " (port 1, port 2; fire .. up)");
            end if;
         end loop;
         c64p1 <= "11111"; c64p2 <= "11111";
         for w in 0 to G_GUARD + 200 loop
            wait until rising_edge(clk);
         end loop;
         -- phase 2: a device starts to hold a line during a pull or its mask (or before the pull);
         -- timing as in the part edges
         for ep in 0 to 399 loop
            irnd(s1, s2, 0, 9, i);
            s := i / 5;
            k := i mod 5;
            rnd(s1, s2, r);
            if r < 0.5 then flip <= '0'; else flip <= '1'; end if;
            for w in 0 to G_GUARD + 100 loop
               wait until rising_edge(clk);
            end loop;
            p := 1;
            if s_of(2, flip) = s then p := 2; end if;
            irnd(s1, s2, 1, 200, len);
            rnd(s1, s2, r);
            c_start := cyc + 15;
            p0      := c_start + 1;
            pend    := p0 + len - 1;
            if ep mod 4 = 3 then
               t_dev := c_start - 12;    -- the device holds the line before the pull
               n_pre := n_pre + 1;
            else
               -- the device starts in the window from the first pulled cycle to 3 cycles before
               -- the end of the mask
               t_dev := p0 + integer(floor(r * real(len + G_GUARD - 3)));
               n_hold := n_hold + 1;
            end if;
            loop
               nxt := cyc + 1;
               if nxt = c_start then
                  if p = 1 then c64p1(k) <= '0'; else c64p2(k) <= '0'; end if;
               end if;
               if nxt = pend then
                  if p = 1 then c64p1(k) <= '1'; else c64p2(k) <= '1'; end if;
               end if;
               if nxt = t_dev then
                  wait for C_T / 3;
                  dev_n(i) <= '0';
               end if;
               wait until falling_edge(clk);
               got := c64_line(s, k);
               if nxt >= p0 - 1 then
                  if t_dev < p0 then
                     if got /= '0' then
                        err("a device holds line " & integer'image(i) & " since before the pull: the C64 sees '1'");
                     end if;
                  elsif nxt <= pend + G_GUARD then
                     if got /= '1' then
                        err("line " & integer'image(i) & ": a device holds it since cycle " & integer'image(t_dev) &
                            " (pull from " & integer'image(p0) & " to " & integer'image(pend) &
                            "): the C64 sees '0' while masked");
                     end if;
                  elsif got /= '0' then
                     err("line " & integer'image(i) & ": a device holds it since cycle " & integer'image(t_dev) &
                         " (pull from " & integer'image(p0) & " to " & integer'image(pend) &
                         "): the C64 sees '1' in cycle " & integer'image(nxt) & ", the mask ended with cycle " &
                         integer'image(pend + G_GUARD));
                  end if;
               end if;
               exit when nxt >= pend + G_GUARD + 20;
               wait until rising_edge(clk);
            end loop;
            dev_n(i) <= '1';
         end loop;
         -- phase 3, control: a rise time beyond the mask; the bench has to see the echo
         ctrl_phase <= true;
         rise_min <= C_T * (G_GUARD + 1);
         rise_max <= C_T * (G_GUARD + 4);
         for ep in 0 to 19 loop
            irnd(s1, s2, 0, 9, i);
            k := i mod 5;
            wait until rising_edge(clk);
            if s_of(1, flip) = i / 5 then c64p1(k) <= '0'; else c64p2(k) <= '0'; end if;
            for w in 0 to 9 loop
               wait until rising_edge(clk);
            end loop;
            c64p1 <= "11111"; c64p2 <= "11111";
            for w in 0 to G_GUARD + 20 loop
               wait until falling_edge(clk);
               if d1 /= "11111" or d2 /= "11111" then
                  echo_seen <= echo_seen + 1;
               end if;
            end loop;
         end loop;
         wait until falling_edge(clk);
         std.textio.write(l, string'("TB: part echo: " & integer'image(G_CYCLES) & " cycles without a device, " &
                          integer'image(rel(0)) & " releases of line 0, " & integer'image(n_hold) &
                          " holds that start during a pull or its mask, " & integer'image(n_pre) &
                          " that start before; control: the echo seen in " & integer'image(echo_seen) & " cycles"));
         std.textio.writeline(std.textio.output, l);
         if echo_seen = 0 then
            err("control: with a rise time of G_GUARD + 1 to G_GUARD + 4 cycles the bench saw no echo");
         end if;
         if bad > 0 or errors > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors + bad) & " errors)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end process echo_proc;

   end generate gen_echo;

   ------------------------------------------------------------------------------
   -- Power-up (part powerup)
   ------------------------------------------------------------------------------

   gen_powerup : if G_PART = "powerup" generate

      -- variant by seed: 1 no reset, core bits '1'; 2 reset for 100 cycles; 3 reset for 100 cycles
      -- while the core asks to pull every line
      reset_n <= '0', '1' after C_T * 100 when G_SEED >= 2 else '1';
      c64p1   <= "00000" when G_SEED = 3 and cyc < 100 else "11111";
      c64p2   <= "00000" when G_SEED = 3 and cyc < 100 else "11111";

      powerup_proc : process
         variable bad : natural := 0;
         variable l : std.textio.line;
      begin
         -- before the first clock edge
         wait for C_T / 4;
         for n in 0 to 2000 loop
            if sp1 /= "11111" or sp2 /= "11111" or d1 /= "11111" or d2 /= "11111" then
               bad := bad + 1;
               if bad <= 10 then
                  report "TB_ERROR: powerup: cycle " & integer'image(cyc) & ": pins " & str(sp2) & " " & str(sp1) &
                         ", C64 " & str(d2) & " " & str(d1) severity error;
               end if;
            end if;
            wait for C_T;
         end loop;
         std.textio.write(l, string'("TB: part powerup, variant " & integer'image(G_SEED) & ": 2000 cycles from time 0"));
         std.textio.writeline(std.textio.output, l);
         if bad > 0 or errors > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors + bad) & " errors)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end process powerup_proc;

   end generate gen_powerup;

end architecture sim;
