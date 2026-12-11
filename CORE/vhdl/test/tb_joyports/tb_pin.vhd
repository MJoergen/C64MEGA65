----------------------------------------------------------------------------------
-- Bi-directional joystick ports (GitHub issue #98): model of one digital line of a joystick socket
--
-- A line has a pull-up and nothing that drives it high (RESEARCH-board.md section 2). It is low
-- while the board pulls it (board_n = '0', the output enable of the open-drain driver) and while a
-- device pulls it (dev_n = '0'), and for a rise time after the last of them released it; then it is
-- high. The rise time is drawn anew for every release, uniformly from rise_min_i to rise_max_i (both
-- inputs, so that a bench can change them between scenarios); a pull during the rise keeps the line
-- low and starts the next rise at its release. The fall is immediate: the falling edge of the board's
-- driver takes 17 to 39 ns, and an immediate fall is the earliest echo of the board's own pull-down.
--
-- releases_o counts the releases that ended with the line high, rise_last_o is the rise time of the
-- last of them (for the coverage checks of the benches).
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.math_real.all;

entity tb_pin is
   generic (
      G_SEED      : positive
   );
   port (
      board_n_i   : in  std_logic;                 -- '0': the board pulls the line low
      dev_n_i     : in  std_logic;                 -- '0': a device pulls the line low
      rise_min_i  : in  time;
      rise_max_i  : in  time;
      level_o     : out std_logic;                 -- the level of the line ('1': high)
      releases_o  : out natural;
      rise_last_o : out time
   );
end entity tb_pin;

architecture model of tb_pin is
   signal pulled : std_logic;
begin

   pulled <= '1' when board_n_i = '0' or dev_n_i = '0' else '0';

   line_proc : process
      variable s1      : positive := G_SEED;
      variable s2      : positive := 7919 + G_SEED * 31;
      variable r       : real;
      variable rise    : time;
      variable n       : natural := 0;
   begin
      level_o    <= '1';
      releases_o <= 0;
      loop
         if pulled /= '1' then
            wait until pulled = '1';
         end if;
         level_o <= '0';
         -- low until a release is followed by a full rise time without a new pull
         loop
            if pulled = '1' then
               wait until pulled = '0';
            end if;
            uniform(s1, s2, r);
            rise := rise_min_i + (rise_max_i - rise_min_i) * r;
            if rise = 0 fs then
               exit;
            end if;
            wait until pulled = '1' for rise;
            exit when pulled = '0';
         end loop;
         level_o     <= '1';
         n           := n + 1;
         releases_o  <= n;
         rise_last_o <= rise;
      end loop;
   end process line_proc;

end architecture model;
