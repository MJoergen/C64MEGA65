----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Action Replay bench (GitHub issue #69), see README.md: VHDL models of the two
-- Verilog/SystemVerilog parts of fpga64_sid_iec.vhd, so that the C64 core can be
-- simulated with a VHDL-only simulator. fpga64_sid_iec.vhd declares both as
-- components (mos6526, sid_top); these entities have the same names and ports, so
-- the instances in fpga64_sid_iec.vhd bind to them by default and its text stays
-- unchanged.
--
-- mos6526: a translation of CORE/C64_MiSTerMEGA65/rtl/mos6526.v (the CIA of the
--          core, by Rayne, timers and interrupts by slingshot) into VHDL, block by block, with the same register timing: reads
--          and writes at phi2_n (the clock edge after CYCLE_CPUC), port outputs,
--          timers, the interrupt control register and the time of day clock at
--          phi2_p (the clock edge after CYCLE_CPUF). Translated: ports A and B with
--          their data direction registers, the timer outputs on PB6 and PB7, PC,
--          both timers (latch, start and stop, one-shot and continuous, force
--          load, timer B counting phi2 cycles or timer A underflows; the CNT input
--          paths are translated, too), the time of day clock with alarm, the FLAG
--          input, the interrupt control register (mask, flags, clear on read, the
--          IRQ output, the timer B bug of the old 6526) and the "mode" input (6526
--          or 8521). Simplified: the serial port. SDR is a plain register, nothing
--          is shifted in or out, ICR bit 3 never sets, SP and CNT stay high. The
--          KERNAL, BASIC and the cartridge of this bench do not use the serial
--          port of the CIAs (no IEC device is on the bus, see README.md).
--
-- sid_top: a stub. Writes are ignored, reads return $00, no audio.
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity mos6526 is
   port (
      clk     : in  std_logic;
      mode    : in  std_logic := '0';   -- 0 - 6526 "old", 1 - 8521 "new"
      phi2_p  : in  std_logic;          -- Phi 2 positive edge
      phi2_n  : in  std_logic;          -- Phi 2 negative edge
      res_n   : in  std_logic;
      cs_n    : in  std_logic;
      rw      : in  std_logic;          -- '1' - read, '0' - write
      rs      : in  unsigned(3 downto 0);
      db_in   : in  unsigned(7 downto 0);
      db_out  : out unsigned(7 downto 0);
      pa_in   : in  unsigned(7 downto 0);
      pa_out  : out unsigned(7 downto 0);
      pa_oe   : out unsigned(7 downto 0);
      pb_in   : in  unsigned(7 downto 0);
      pb_out  : out unsigned(7 downto 0);
      pb_oe   : out unsigned(7 downto 0);
      flag_n  : in  std_logic;
      pc_n    : out std_logic;
      tod     : in  std_logic;
      sp_in   : in  std_logic;
      sp_out  : out std_logic;
      cnt_in  : in  std_logic;
      cnt_out : out std_logic;
      irq_n   : out std_logic
   );
end entity mos6526;

architecture model of mos6526 is

   -- internal registers (mos6526.v: pra .. crb)
   signal pra, prb, ddra, ddrb : unsigned(7 downto 0) := x"00";
   signal ta_lo, ta_hi         : unsigned(7 downto 0) := x"FF";
   signal tb_lo, tb_hi         : unsigned(7 downto 0) := x"FF";
   signal tod_10ths            : unsigned(3 downto 0) := x"0";
   signal tod_sec              : unsigned(6 downto 0) := (others => '0');
   signal tod_min              : unsigned(6 downto 0) := (others => '0');
   signal tod_hr               : unsigned(5 downto 0) := "000001";
   signal sdr                  : unsigned(7 downto 0) := x"00";
   signal imr                  : unsigned(4 downto 0) := (others => '0');
   signal icr                  : unsigned(4 downto 0) := (others => '0');
   signal timer_b_int          : std_logic := '0';
   signal cra, crb             : unsigned(7 downto 0) := x"00";

   -- internal signals
   signal timer_a, timer_b     : unsigned(15 downto 0) := x"FFFF";
   signal tod_prev, tod_run    : std_logic := '0';
   signal tod_count            : unsigned(2 downto 0) := "000";
   signal tod_tick             : std_logic := '0';
   signal tod_alarm            : unsigned(23 downto 0) := (others => '0');
   signal tod_alarm_reg        : std_logic := '0';
   signal tod_latch            : unsigned(23 downto 0) := (others => '0');
   signal tod_latched          : std_logic := '0';
   signal cnt_in_prev          : std_logic := '1';
   signal int_reset            : std_logic := '0';
   signal irq_n_r              : std_logic := '1';
   signal imr_reg              : unsigned(7 downto 0) := x"00";
   signal old_flag, flag       : std_logic := '0';
   signal pcr                  : std_logic := '1';

   signal countA0, countA1, countA2, countA3, loadA1, oneShotA0, timerAff : std_logic := '0';
   signal countB0, countB1, countB2, countB3, loadB1, oneShotB0, timerBff : std_logic := '0';

   signal rd, wr               : std_logic;
   signal timerAin, timerBin   : std_logic;
   signal newTimerAVal         : unsigned(15 downto 0);
   signal newTimerBVal         : unsigned(15 downto 0);
   signal timerAoverflow       : std_logic;
   signal timerBoverflow       : std_logic;
   signal icr_adj              : unsigned(4 downto 0);

begin

   rd <= phi2_n and not cs_n and rw;
   wr <= phi2_n and not cs_n and not rw;

   pa_oe   <= ddra;
   pb_oe   <= ddrb;
   irq_n   <= irq_n_r;
   sp_out  <= '1';
   cnt_out <= '1';

   timerAin       <= countA1 when cra(5) = '1' else '1';
   newTimerAVal   <= timer_a - 1 when countA3 = '1' else timer_a;
   timerAoverflow <= '1' when newTimerAVal = 0 and countA2 = '1' else '0';

   timerBin       <= (timerAoverflow and (not crb(5) or cnt_in)) when crb(6) = '1' else (not crb(5) or countB1);
   newTimerBVal   <= timer_b - 1 when countB3 = '1' else timer_b;
   timerBoverflow <= '1' when newTimerBVal = 0 and countB2 = '1' else '0';

   icr_adj <= icr(4 downto 2) & timer_b_int & icr(0);

   cia_proc : process (clk)
   begin
      if rising_edge(clk) then

         -- Register Decoding
         if res_n = '0' then
            db_out <= x"00";
         elsif rd = '1' then
            case to_integer(rs) is
               when 16#0# => db_out <= pa_in;
               when 16#1# => db_out <= pb_in;
               when 16#2# => db_out <= ddra;
               when 16#3# => db_out <= ddrb;
               when 16#4# => db_out <= timer_a(7 downto 0);
               when 16#5# => db_out <= timer_a(15 downto 8);
               when 16#6# => db_out <= timer_b(7 downto 0);
               when 16#7# => db_out <= timer_b(15 downto 8);
               when 16#8# => db_out <= x"0" & tod_latch(3 downto 0);
               when 16#9# => db_out <= '0' & tod_latch(10 downto 4);
               when 16#A# => db_out <= '0' & tod_latch(17 downto 11);
               when 16#B# => db_out <= tod_latch(23) & "00" & tod_latch(22 downto 18);
               when 16#C# => db_out <= sdr;
               when 16#D# => db_out <= (not irq_n_r) & "00" & icr;
               when 16#E# => db_out <= cra(7 downto 5) & '0' & cra(3 downto 0);
               when others => db_out <= crb(7 downto 5) & '0' & crb(3 downto 0);
            end case;
         end if;

         -- Port A Output
         if res_n = '0' then
            pra  <= x"00";
            ddra <= x"00";
         elsif wr = '1' then
            case to_integer(rs) is
               when 16#0# => pra  <= db_in;
               when 16#2# => ddra <= db_in;
               when others => null;
            end case;
         end if;
         if phi2_p = '1' then
            pa_out <= pra or not ddra;
         end if;

         -- Port B Output
         if res_n = '0' then
            prb  <= x"00";
            ddrb <= x"00";
         elsif wr = '1' then
            case to_integer(rs) is
               when 16#1# => prb  <= db_in;
               when 16#3# => ddrb <= db_in;
               when others => null;
            end case;
         end if;
         if phi2_p = '1' then
            if crb(1) = '1' then
               if crb(2) = '1' then pb_out(7) <= timerBff xor timerBoverflow; else pb_out(7) <= timerBoverflow; end if;
            else
               pb_out(7) <= prb(7) or not ddrb(7);
            end if;
            if cra(1) = '1' then
               if cra(2) = '1' then pb_out(6) <= timerAff xor timerAoverflow; else pb_out(6) <= timerAoverflow; end if;
            else
               pb_out(6) <= prb(6) or not ddrb(6);
            end if;
            pb_out(5 downto 0) <= prb(5 downto 0) or not ddrb(5 downto 0);
         end if;

         -- FLAG Input
         old_flag <= flag_n;
         if old_flag = '1' and flag_n = '0' then
            flag <= '1';
         end if;
         if res_n = '0' then
            icr(4) <= '0';
            flag   <= '0';
         elsif phi2_p = '1' then
            if int_reset = '1' then
               icr(4) <= '0';
            end if;
            if (old_flag = '1' and flag_n = '0') or flag = '1' then
               icr(4) <= '1';
               flag   <= '0';
            end if;
         end if;

         -- Port Control Output
         if cs_n = '0' and rs = x"1" then
            pcr <= '0';
         end if;
         if phi2_p = '1' then
            pc_n <= pcr;
            pcr  <= '1';
         end if;

         -- Timer A
         if res_n = '0' then
            ta_lo    <= x"FF";
            ta_hi    <= x"FF";
            cra      <= x"00";
            timer_a  <= x"FFFF";
            timerAff <= '0';
            icr(0)   <= '0';
         else
            if phi2_p = '1' then
               if int_reset = '1' then
                  icr(0) <= '0';
               end if;
               countA0   <= cnt_in and not cnt_in_prev;
               countA1   <= countA0;
               countA2   <= timerAin and cra(0);
               countA3   <= countA2;
               loadA1    <= cra(4);
               cra(4)    <= '0';
               oneShotA0 <= cra(3);
               timer_a   <= newTimerAVal;
               if timerAoverflow = '1' then
                  timerAff <= not timerAff;
                  icr(0)   <= '1';
                  timer_a  <= ta_hi & ta_lo;
                  countA3  <= '0';
                  if cra(3) = '1' or oneShotA0 = '1' then
                     cra(0)  <= '0';
                     countA2 <= '0';
                  end if;
               end if;
               if loadA1 = '1' then
                  timer_a <= ta_hi & ta_lo;
                  countA3 <= '0';
               end if;
            end if;

            if wr = '1' then
               case to_integer(rs) is
                  when 16#4# =>
                     ta_lo <= db_in;
                     if timerAoverflow = '1' then
                        timer_a <= ta_hi & db_in;
                     end if;
                  when 16#5# =>
                     ta_hi <= db_in;
                     if cra(0) = '0' then
                        timer_a <= db_in & ta_lo;
                        countA3 <= '0';
                     end if;
                  when 16#E# =>
                     cra      <= db_in;
                     timerAff <= timerAff or (db_in(0) and not cra(0));
                  when others => null;
               end case;
            end if;
         end if;

         -- Timer B
         if res_n = '0' then
            tb_lo       <= x"FF";
            tb_hi       <= x"FF";
            crb         <= x"00";
            timer_b     <= x"FFFF";
            timerBff    <= '0';
            icr(1)      <= '0';
            timer_b_int <= '0';
         else
            if phi2_p = '1' then
               if int_reset = '1' then
                  icr(1)      <= '0';
                  timer_b_int <= '0';
               end if;
               countB0   <= cnt_in and not cnt_in_prev;
               countB1   <= countB0;
               countB2   <= timerBin and crb(0);
               countB3   <= countB2;
               loadB1    <= crb(4);
               crb(4)    <= '0';
               oneShotB0 <= crb(3);
               timer_b   <= newTimerBVal;
               if timerBoverflow = '1' then
                  timerBff    <= not timerBff;
                  icr(1)      <= '1';
                  timer_b_int <= '1';
                  timer_b     <= tb_hi & tb_lo;
                  countB3     <= '0';
                  if crb(3) = '1' or oneShotB0 = '1' then
                     crb(0)  <= '0';
                     countB2 <= '0';
                  end if;
               end if;
               -- Timer B bug - INT fired, but ICR not set
               if mode = '0' and int_reset = '1' then
                  icr(1) <= '0';
               end if;
               if loadB1 = '1' then
                  timer_b <= tb_hi & tb_lo;
                  countB3 <= '0';
               end if;
            end if;

            if wr = '1' then
               case to_integer(rs) is
                  when 16#6# =>
                     tb_lo <= db_in;
                     if timerBoverflow = '1' then
                        timer_b <= tb_hi & db_in;
                     end if;
                  when 16#7# =>
                     tb_hi <= db_in;
                     if crb(0) = '0' then
                        timer_b <= db_in & tb_lo;
                        countB3 <= '0';
                     end if;
                  when 16#F# =>
                     crb      <= db_in;
                     timerBff <= timerBff or (db_in(0) and not crb(0));
                  when others => null;
               end case;
            end if;
         end if;

         -- Time of Day
         if res_n = '0' then
            tod_10ths   <= x"0";
            tod_sec     <= (others => '0');
            tod_min     <= (others => '0');
            tod_hr      <= "000001";
            tod_run     <= '0';
            tod_alarm   <= (others => '0');
            tod_latch   <= (others => '0');
            tod_latched <= '0';
            icr(2)      <= '0';
         elsif rd = '1' then
            case to_integer(rs) is
               when 16#8# => tod_latched <= '0';
               when 16#B# => tod_latched <= '1';
               when others => null;
            end case;
         elsif wr = '1' then
            case to_integer(rs) is
               when 16#8# =>
                  if crb(7) = '1' then tod_alarm(3 downto 0) <= db_in(3 downto 0);
                  else tod_run <= '1'; tod_10ths <= db_in(3 downto 0); end if;
               when 16#9# =>
                  if crb(7) = '1' then tod_alarm(10 downto 4) <= db_in(6 downto 0);
                  else tod_sec <= db_in(6 downto 0); end if;
               when 16#A# =>
                  if crb(7) = '1' then tod_alarm(17 downto 11) <= db_in(6 downto 0);
                  else tod_min <= db_in(6 downto 0); end if;
               when 16#B# =>
                  if crb(7) = '1' then tod_alarm(23 downto 18) <= db_in(7) & db_in(4 downto 0);
                  else
                     tod_run <= '0';
                     if db_in(4 downto 0) = "10010" then tod_hr <= (not db_in(7)) & db_in(4 downto 0);
                     else tod_hr <= db_in(7) & db_in(4 downto 0); end if;
                  end if;
               when others => null;
            end case;
         end if;
         tod_prev <= tod;
         tod_tick <= '0';
         if tod_run = '1' then
            if tod = '1' and tod_prev = '0' then
               tod_count <= tod_count + 1;
            end if;
            if (cra(7) = '1' and tod_count = 5) or tod_count = 6 then
               tod_tick  <= '1';
               tod_count <= "000";
            end if;
            if tod_tick = '1' then
               if tod_10ths = 9 then tod_10ths <= x"0"; else tod_10ths <= tod_10ths + 1; end if;
               if tod_10ths = 9 then
                  tod_sec(3 downto 0) <= tod_sec(3 downto 0) + 1;
                  if tod_sec(3 downto 0) = 9 then
                     tod_sec(3 downto 0) <= x"0";
                     tod_sec(6 downto 4) <= tod_sec(6 downto 4) + 1;
                  end if;
                  if tod_sec = 16#59# then
                     tod_sec(6 downto 4) <= "000";
                     tod_min(3 downto 0) <= tod_min(3 downto 0) + 1;
                  end if;
                  if tod_min(3 downto 0) = 9 and tod_sec = 16#59# then
                     tod_min(3 downto 0) <= x"0";
                     tod_min(6 downto 4) <= tod_min(6 downto 4) + 1;
                  end if;
                  if tod_min = 16#59# and tod_sec = 16#59# then
                     tod_min(6 downto 4) <= "000";
                     tod_hr(3 downto 0)  <= tod_hr(3 downto 0) + 1;
                  end if;
                  if tod_hr(3 downto 0) = 9 and tod_min = 16#59# and tod_sec = 16#59# then
                     tod_hr(4) <= '1';
                     if tod_hr(4) = '1' then tod_hr(3 downto 0) <= tod_hr(3 downto 0) + 1; else tod_hr(3 downto 0) <= x"0"; end if;
                  end if;
                  if tod_min = 16#59# and tod_sec = 16#59# then
                     if tod_hr(4 downto 0) = "10001" then tod_hr(5) <= not tod_hr(5);
                     elsif tod_hr(4 downto 0) = "10010" then tod_hr(4 downto 0) <= "00001"; end if;
                  end if;
               end if;
            end if;
         else
            tod_count <= "000";
         end if;
         if phi2_p = '1' then
            if tod_latched = '0' then
               tod_latch <= tod_hr & tod_min & tod_sec & tod_10ths;
            end if;
            if (tod_hr & tod_min & tod_sec & tod_10ths) = tod_alarm then
               tod_alarm_reg <= '1';
               if tod_alarm_reg = '0' then icr(2) <= '1'; end if;
            else
               tod_alarm_reg <= '0';
            end if;
            if int_reset = '1' then
               icr(2) <= '0';
            end if;
         end if;

         -- Serial Port: SDR is a plain register in this model (see the header)
         if res_n = '0' then
            sdr    <= x"00";
            icr(3) <= '0';
         else
            if wr = '1' and rs = x"C" then
               sdr <= db_in;
            end if;
            if phi2_p = '1' and int_reset = '1' then
               icr(3) <= '0';
            end if;
         end if;

         -- CNT Input
         cnt_in_prev <= cnt_in;

         -- Interrupt Control
         if res_n = '0' then
            imr       <= (others => '0');
            imr_reg   <= x"00";
            irq_n_r   <= '1';
            int_reset <= '0';
         else
            if wr = '1' and rs = x"D" then
               imr_reg <= db_in;
            end if;
            if rd = '1' and rs = x"D" then
               int_reset <= '1';
            end if;
            if phi2_p = '1' or mode = '1' then
               if imr_reg(7) = '1' then
                  imr <= imr or imr_reg(4 downto 0);
               else
                  imr <= imr and not imr_reg(4 downto 0);
               end if;
               if irq_n_r = '1' then
                  if (imr and icr_adj) /= 0 then irq_n_r <= '0'; else irq_n_r <= '1'; end if;
               end if;
            end if;
            if phi2_p = '1' and int_reset = '1' then
               irq_n_r   <= '1';
               int_reset <= '0';
            end if;
         end if;
      end if;
   end process cia_proc;

end architecture model;

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity sid_top is
   port (
      reset     : in  std_logic;
      clk       : in  std_logic;
      ce_1m     : in  std_logic;
      cs        : in  std_logic_vector(1 downto 0);
      we        : in  std_logic;
      addr      : in  unsigned(4 downto 0);
      data_in   : in  unsigned(7 downto 0);
      data_out  : out unsigned(7 downto 0);
      pot_x_l   : in  std_logic_vector(7 downto 0) := (others => '0');
      pot_y_l   : in  std_logic_vector(7 downto 0) := (others => '0');
      pot_x_r   : in  std_logic_vector(7 downto 0) := (others => '0');
      pot_y_r   : in  std_logic_vector(7 downto 0) := (others => '0');
      audio_l   : out std_logic_vector(17 downto 0);
      audio_r   : out std_logic_vector(17 downto 0);
      filter_en : in  std_logic_vector(1 downto 0);
      mode      : in  std_logic_vector(1 downto 0);
      cfg       : in  std_logic_vector(3 downto 0);
      ld_clk    : in  std_logic;
      ld_addr   : in  std_logic_vector(11 downto 0);
      ld_data   : in  std_logic_vector(15 downto 0);
      ld_wr     : in  std_logic
   );
end entity sid_top;

architecture stub of sid_top is
begin
   data_out <= x"00";
   audio_l  <= (others => '0');
   audio_r  <= (others => '0');
end architecture stub;
