----------------------------------------------------------------------------------
-- Bi-directional joystick ports (GitHub issue #98): CORE/vhdl/keyboard.vhd alone
--
-- DUT: keyboard. Beside it keyboard_ref, the entity of commit 8398d05 (renamed by run.sh), with the
-- same inputs. Checked in the middle of every clock cycle:
--   * cia1_pai_o, cia1_pbi_o, restore_n and freeze_n equal those of keyboard_ref (SPEC.md section 6,
--     "Keyboard")
--   * the ten joystick outputs against a model of SPEC.md section 3: a flag (initial value '0', never
--     cleared) is set at the first rising clock edge at which cia1_pao_i(4 downto 0) and
--     cia1_pbo_i(4 downto 0) are all '1'; an output is '1' while the flag is '0' and its CIA bit
--     otherwise, also while reset_i is '1' (joy_1_*: cia1_pbo_i(0 to 4), joy_2_*: cia1_pao_i(0 to 4))
--
-- Parts (G_PART):
--   guard   directed, from time 0 (before the first clock edge): the CIA outputs at 0 for 1000
--           cycles; then each of the ten combinations in which exactly one of the ten bits is 0, for
--           200 cycles each; then all ten bits at '1' for one clock cycle and back to 0 (the outputs
--           pull from the next cycle on); resets of random length while the CIA holds zeros and
--           while it holds random values, through which the outputs keep following the CIA
--           (SPEC.md section 7 item 6, the part without the CIA)
--   ident   random: the CIA outputs, the keys, the joystick inputs, the freezer key setting, reset_i
--           and trigger_run_i; coverage: every bit of both CIA inputs seen at '0' and '1', the
--           freezer and the restore key seen pressed, the outputs seen pulling
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.math_real.all;
use std.env.all;

entity tb_keyboard is
   generic (
      G_PART     : string   := "guard";
      G_SEED     : positive := 1;
      G_CYCLES   : positive := 300_000;
      G_STOP     : boolean  := false
   );
end entity tb_keyboard;

architecture sim of tb_keyboard is

   constant C_T       : time := 2 * (1 sec / 31_527_778 / 2);    -- the clock period, a whole multiple of the half period

   subtype line10 is std_logic_vector(9 downto 0);

   signal clk         : std_logic := '0';
   signal cyc         : natural := 0;
   signal running     : boolean := true;

   signal reset       : std_logic := '0';
   signal trigger_run : std_logic := '0';
   signal key_num     : integer range 0 to 79 := 0;
   signal key_n       : std_logic := '1';
   signal keys_n      : std_logic_vector(79 downto 0) := (others => '1');
   signal sc_freeze   : std_logic_vector(5 downto 0) := "000001";
   signal joy_in      : line10 := (others => '1');   -- joy_1 up .. fire at 0 to 4, joy_2 at 5 to 9
   signal pao, pbo    : std_logic_vector(7 downto 0) := (others => '0');

   signal joy_out     : line10;
   signal pai, pbi    : std_logic_vector(7 downto 0);
   signal r_pai, r_pbi : std_logic_vector(7 downto 0);
   signal restore_n, freeze_n, r_restore_n, r_freeze_n : std_logic;
   signal r_joy_out   : line10;

   -- model of the guard
   signal m_flag      : std_logic := '0';
   signal m_out       : line10;

   signal errors      : natural := 0;
   signal done        : boolean := false;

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

begin

   clk <= not clk after C_T / 2 when running;

   count_proc : process (clk)
   begin
      if rising_edge(clk) then
         cyc <= cyc + 1;
      end if;
   end process;

   -- the keys: key_num runs through 0 to 79 like the scan of m2m_keyb, one key per clock cycle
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

   dut : entity work.keyboard
      port map (
         clk_main_i => clk, reset_i => reset, trigger_run_i => trigger_run,
         key_num_i => key_num, key_pressed_n_i => key_n, sc_freeze_i => sc_freeze,
         joy_1_up_n_i => joy_in(0), joy_1_down_n_i => joy_in(1), joy_1_left_n_i => joy_in(2),
         joy_1_right_n_i => joy_in(3), joy_1_fire_n_i => joy_in(4),
         joy_1_up_n_o => joy_out(0), joy_1_down_n_o => joy_out(1), joy_1_left_n_o => joy_out(2),
         joy_1_right_n_o => joy_out(3), joy_1_fire_n_o => joy_out(4),
         joy_2_up_n_i => joy_in(5), joy_2_down_n_i => joy_in(6), joy_2_left_n_i => joy_in(7),
         joy_2_right_n_i => joy_in(8), joy_2_fire_n_i => joy_in(9),
         joy_2_up_n_o => joy_out(5), joy_2_down_n_o => joy_out(6), joy_2_left_n_o => joy_out(7),
         joy_2_right_n_o => joy_out(8), joy_2_fire_n_o => joy_out(9),
         cia1_pai_o => pai, cia1_pao_i => pao, cia1_pbi_o => pbi, cia1_pbo_i => pbo,
         restore_n => restore_n, freeze_n => freeze_n
      );

   ref : entity work.keyboard_ref
      port map (
         clk_main_i => clk, reset_i => reset, trigger_run_i => trigger_run,
         key_num_i => key_num, key_pressed_n_i => key_n, sc_freeze_i => sc_freeze,
         joy_1_up_n_i => joy_in(0), joy_1_down_n_i => joy_in(1), joy_1_left_n_i => joy_in(2),
         joy_1_right_n_i => joy_in(3), joy_1_fire_n_i => joy_in(4),
         joy_1_up_n_o => r_joy_out(0), joy_1_down_n_o => r_joy_out(1), joy_1_left_n_o => r_joy_out(2),
         joy_1_right_n_o => r_joy_out(3), joy_1_fire_n_o => r_joy_out(4),
         joy_2_up_n_i => joy_in(5), joy_2_down_n_i => joy_in(6), joy_2_left_n_i => joy_in(7),
         joy_2_right_n_i => joy_in(8), joy_2_fire_n_i => joy_in(9),
         joy_2_up_n_o => r_joy_out(5), joy_2_down_n_o => r_joy_out(6), joy_2_left_n_o => r_joy_out(7),
         joy_2_right_n_o => r_joy_out(8), joy_2_fire_n_o => r_joy_out(9),
         cia1_pai_o => r_pai, cia1_pao_i => pao, cia1_pbi_o => r_pbi, cia1_pbo_i => pbo,
         restore_n => r_restore_n, freeze_n => r_freeze_n
      );

   -- model of SPEC.md section 3
   model_proc : process (clk)
   begin
      if rising_edge(clk) then
         if pao(4 downto 0) = "11111" and pbo(4 downto 0) = "11111" then
            m_flag <= '1';
         end if;
      end if;
   end process;
   m_out <= (others => '1') when m_flag = '0' else pao(4 downto 0) & pbo(4 downto 0);

   check_proc : process
      variable n : natural := 0;
      procedure fail(msg : string) is
      begin
         n := n + 1;
         if n <= 20 then
            report "TB_ERROR: cycle " & integer'image(cyc) & ": " & msg severity error;
         end if;
         errors <= n;
         if G_STOP then
            report "TB: RESULT FAIL" severity note;
            stop;
         end if;
      end procedure;
   begin
      -- the first check before the first clock edge
      wait for C_T / 4;
      loop
         if joy_out /= m_out then
            fail("joystick outputs " & str(joy_out) & ", expected " & str(m_out) & " (port 2 fire .. up, port 1 fire .. up)" &
                 ", flag " & std_logic'image(m_flag) & ", reset " & std_logic'image(reset));
         end if;
         if pai /= r_pai or pbi /= r_pbi then
            fail("CIA inputs " & str(pai) & " " & str(pbi) & ", 8398d05: " & str(r_pai) & " " & str(r_pbi));
         end if;
         if restore_n /= r_restore_n or freeze_n /= r_freeze_n then
            fail("restore_n or freeze_n differ from 8398d05");
         end if;
         exit when done;
         wait until falling_edge(clk);
      end loop;
      wait;
   end process check_proc;

   gen_guard : if G_PART = "guard" generate
      guard_proc : process
         variable s1 : positive := G_SEED;
         variable s2 : positive := 55 + G_SEED;
         variable r  : real;
         variable len : integer;
         variable v  : line10;
         variable l  : std.textio.line;
         variable pulled : natural := 0;
         procedure cycles(k : natural) is
         begin
            for i in 1 to k loop
               wait until rising_edge(clk);
            end loop;
         end procedure;
         procedure set_cia(x : line10) is
            variable hi : real;
         begin
            uniform(s1, s2, hi);
            pao <= std_logic_vector(to_unsigned(integer(floor(hi * 8.0)), 3)) & x(9 downto 5);
            uniform(s1, s2, hi);
            pbo <= std_logic_vector(to_unsigned(integer(floor(hi * 8.0)), 3)) & x(4 downto 0);
         end procedure;
      begin
         -- zeros from time 0, then one of the ten bits at 0
         pao <= x"00"; pbo <= x"00";
         cycles(1000);
         for b in 0 to 9 loop
            v := (others => '1');
            v(b) := '0';
            set_cia(v);
            cycles(200);
         end loop;
         -- all ten bits at '1' for one clock cycle, then zeros: the outputs pull from the next cycle
         set_cia((others => '1'));
         cycles(1);
         set_cia((others => '0'));
         cycles(100);
         -- resets while the CIA holds zeros or random values
         for ep in 0 to 199 loop
            uniform(s1, s2, r);
            if ep mod 2 = 0 then
               set_cia((others => '0'));
            else
               for b in 0 to 9 loop
                  uniform(s1, s2, r);
                  if r < 0.5 then v(b) := '0'; else v(b) := '1'; end if;
               end loop;
               set_cia(v);
            end if;
            uniform(s1, s2, r);
            len := 1 + integer(floor(r * 80.0));
            reset <= '1';
            cycles(len);
            reset <= '0';
            uniform(s1, s2, r);
            cycles(1 + integer(floor(r * 40.0)));
         end loop;
         for i in 0 to 9 loop
            if joy_out(i) = '0' then
               pulled := pulled + 1;
            end if;
         end loop;
         done <= true;
         wait until falling_edge(clk);
         std.textio.write(l, string'("TB: part guard: " & integer'image(cyc) & " cycles"));
         std.textio.writeline(std.textio.output, l);
         if errors > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors) & " errors)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end process guard_proc;
   end generate gen_guard;

   gen_ident : if G_PART = "ident" generate
      ident_proc : process
         variable s1 : positive := G_SEED;
         variable s2 : positive := 77 + G_SEED;
         variable r  : real;
         variable k  : integer;
         variable l  : std.textio.line;
         variable lo_a, lo_b, hi_a, hi_b : natural := 0;
         variable pulls, freezes, restores : natural := 0;
         variable bad : natural := 0;
      begin
         -- the keys get defined values first
         cycles_loop : for i in 0 to 199 loop
            wait until rising_edge(clk);
         end loop;
         uniform(s1, s2, r);
         trigger_run <= '1';
         wait until rising_edge(clk);
         trigger_run <= '0';
         for n in 0 to G_CYCLES - 1 loop
            wait until rising_edge(clk);
            uniform(s1, s2, r);
            if r < 0.05 then
               uniform(s1, s2, r);
               pao <= std_logic_vector(to_unsigned(integer(floor(r * 256.0)), 8));
            end if;
            uniform(s1, s2, r);
            if r < 0.05 then
               uniform(s1, s2, r);
               pbo <= std_logic_vector(to_unsigned(integer(floor(r * 256.0)), 8));
            end if;
            uniform(s1, s2, r);
            if r < 0.002 then
               -- a key is pressed or released (the restore key and the function keys more often)
               uniform(s1, s2, r);
               k := integer(floor(r * 80.0));
               uniform(s1, s2, r);
               if r < 0.3 then
                  k := 67 + integer(floor(r * 30.0)) mod 9;      -- 67 .. 75: help, F9, F11, F13, ...
               end if;
               keys_n(k) <= not keys_n(k);
            end if;
            for j in 0 to 9 loop
               uniform(s1, s2, r);
               if r < 0.01 then
                  joy_in(j) <= not joy_in(j);
               end if;
            end loop;
            uniform(s1, s2, r);
            if r < 0.0005 then
               uniform(s1, s2, r);
               sc_freeze <= std_logic_vector(to_unsigned(integer(floor(r * 64.0)), 6));
            end if;
            uniform(s1, s2, r);
            if r < 0.0005 then
               reset <= not reset;
            end if;
            wait until falling_edge(clk);
            for b in 0 to 7 loop
               if pai(b) = '0' then lo_a := lo_a + 1; else hi_a := hi_a + 1; end if;
               if pbi(b) = '0' then lo_b := lo_b + 1; else hi_b := hi_b + 1; end if;
            end loop;
            if joy_out /= "1111111111" then pulls := pulls + 1; end if;
            if freeze_n = '0' then freezes := freezes + 1; end if;
            if restore_n = '0' then restores := restores + 1; end if;
         end loop;
         done <= true;
         if lo_a < 1000 or lo_b < 1000 or hi_a < 1000 or hi_b < 1000 or pulls < 1000 or freezes < 100 or
            restores < 100 then
            bad := 1;
            report "TB_ERROR: coverage: CIA inputs at 0/1 " & integer'image(lo_a) & "/" & integer'image(hi_a) & ", " &
                   integer'image(lo_b) & "/" & integer'image(hi_b) & "; cycles with a pull " & integer'image(pulls) &
                   ", freeze " & integer'image(freezes) & ", restore " & integer'image(restores) severity error;
         end if;
         wait until falling_edge(clk);
         std.textio.write(l, string'("TB: part ident: " & integer'image(G_CYCLES) & " cycles, " & integer'image(pulls) &
                          " with a pulled line, freezer key " & integer'image(freezes) & ", restore " &
                          integer'image(restores)));
         std.textio.writeline(std.textio.output, l);
         if errors > 0 or bad > 0 then
            report "TB: RESULT FAIL (" & integer'image(errors) & " errors)" severity note;
         else
            report "TB: RESULT PASS" severity note;
         end if;
         running <= false;
         wait;
      end process ident_proc;
   end generate gen_ident;

end architecture sim;
