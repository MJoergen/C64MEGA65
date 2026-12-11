----------------------------------------------------------------------------------
-- Bi-directional joystick ports (GitHub issue #98): model of the port part of CIA 1
--
-- The CIA of the core is Verilog (CORE/C64_MiSTerMEGA65/rtl/mos6526.v) and GHDL
-- simulates VHDL only. This entity models what the joystick ports need of it, in
-- the clock domain of the core (clk32):
--
--    * the state machine of the C64 cycle and the strobes enableCia_n and
--      enableCia_p of fpga64_sid_iec.vhd, and its register "reset" that the CIA
--      gets as res_n => not reset: copied verbatim (the blocks between
--      VERBATIM-BEGIN and VERBATIM-END; run.sh checks that they are still in
--      fpga64_sid_iec.vhd), except the process of the cycle state machine,
--      which is translated (see there);
--    * the data and direction registers of ports A and B, pa_out and pb_out
--      (updated at phi2_p), and the read of pa_in, pb_in, ddra, ddrb into db_out
--      (at phi2_n): translated from mos6526.v. Every line of the Verilog that is
--      translated stands next to its translation as a comment "--SRC <file>|";
--      consecutive such lines form a block, and run.sh checks that every block is
--      still in the source file (whitespace normalized).
--
-- Not modeled: the timers, TOD, the serial port, the interrupts, the PC line.
-- pb_out(7) and pb_out(6) are the timer outputs only while bit 1 of CRB or CRA
-- is set; this model has no timers, both bits are 0 after a reset and the bench
-- never writes CRA or CRB, so both bits follow the data and direction register.
--
-- The CPU side: cs_n, rw, rs and db_in are the bus of the current C64 cycle; the
-- CIA takes them at the clock edge that ends CYCLE_CPUD (phi2_n = enableCia_n).
-- In the core, the CPU presents a new bus cycle after the clock edge that ends
-- CYCLE_CPUF (enableCpu); tb_chain.vhd does the same.
--
-- done by sy2002 in 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity tb_cia_model is
   port (
      clk32       : in  std_logic;
      reset_n     : in  std_logic;                 -- reset of fpga64_sid_iec, low active

      -- CPU side of the CIA (the bus of the current C64 cycle)
      cs_n        : in  std_logic;
      rw          : in  std_logic;                 -- '1': read
      rs          : in  unsigned(3 downto 0);
      db_in       : in  unsigned(7 downto 0);
      db_out      : out unsigned(7 downto 0);

      -- ports
      pa_in       : in  unsigned(7 downto 0);
      pa_out      : out unsigned(7 downto 0);
      pb_in       : in  unsigned(7 downto 0);
      pb_out      : out unsigned(7 downto 0);

      -- for the bench
      cycle_o     : out natural range 0 to 31;     -- position of sysCycle in the C64 cycle (0: CYCLE_EXT0)
      cia_n_o     : out std_logic;                 -- enableCia_n
      cia_p_o     : out std_logic;                 -- enableCia_p
      res_n_o     : out std_logic                  -- res_n of the CIA
   );
end entity tb_cia_model;

architecture model of tb_cia_model is

--VERBATIM-BEGIN fpga64_sid_iec.vhd
type sysCycleDef is (
	CYCLE_EXT0, CYCLE_EXT1, CYCLE_EXT2, CYCLE_EXT3,
	CYCLE_DMA0, CYCLE_DMA1, CYCLE_DMA2, CYCLE_DMA3,
	CYCLE_EXT4, CYCLE_EXT5, CYCLE_EXT6, CYCLE_EXT7,
	CYCLE_VIC0, CYCLE_VIC1, CYCLE_VIC2, CYCLE_VIC3,
	CYCLE_CPU0, CYCLE_CPU1, CYCLE_CPU2, CYCLE_CPU3,
	CYCLE_CPU4, CYCLE_CPU5, CYCLE_CPU6, CYCLE_CPU7,
	CYCLE_CPU8, CYCLE_CPU9, CYCLE_CPUA, CYCLE_CPUB,
	CYCLE_CPUC, CYCLE_CPUD, CYCLE_CPUE, CYCLE_CPUF
);

signal sysCycle     : sysCycleDef := sysCycleDef'low;
signal preCycle     : sysCycleDef := sysCycleDef'low;
--VERBATIM-END

--VERBATIM-BEGIN fpga64_sid_iec.vhd
signal reset        : std_logic := '1';
--VERBATIM-END

-- declared without an initial value in fpga64_sid_iec.vhd: their values after the configuration of the FPGA
signal sysEnable    : std_logic := '0';
signal rfsh_cycle   : unsigned(1 downto 0) := "00";
signal enableVic    : std_logic := '0';
signal enableSid    : std_logic := '0';
signal enableCia_p  : std_logic := '0';
signal enableCia_n  : std_logic := '0';
-- ports of fpga64_sid_iec
signal pause        : std_logic := '0';
signal pause_out    : std_logic;
signal refresh      : std_logic := '0';

-- mos6526.v: registers without an initial value, their values after the configuration of the FPGA
signal pra, prb     : unsigned(7 downto 0) := (others => '0');
signal ddra, ddrb   : unsigned(7 downto 0) := (others => '0');
signal pa_out_r     : unsigned(7 downto 0) := (others => '0');
signal pb_out_r     : unsigned(7 downto 0) := (others => '0');
signal db_out_r     : unsigned(7 downto 0) := (others => '0');

-- the CIA's view of its ports (cia1 of fpga64_sid_iec.vhd)
signal phi2_p, phi2_n, res_n, rd, wr : std_logic;

begin

   cycle_o <= sysCycleDef'pos(sysCycle);
   cia_n_o <= enableCia_n;
   cia_p_o <= enableCia_p;
   res_n_o <= res_n;
   pa_out  <= pa_out_r;
   pb_out  <= pb_out_r;
   db_out  <= db_out_r;

   ------------------------------------------------------------------------------
   -- fpga64_sid_iec.vhd: the C64 cycle, the reset register and the strobes
   ------------------------------------------------------------------------------

   -- The state machine of the C64 cycle. The source takes sysCycleDef'succ(preCycle) and overrides it
   -- with sysCycleDef'low for the last value; GHDL checks the bound of 'succ before the override, so
   -- the translation selects first.
   --SRC fpga64_sid_iec.vhd|sysCycle <= preCycle when sysEnable = '1' else CYCLE_EXT4;
   --SRC fpga64_sid_iec.vhd|pause_out <= not sysEnable;
   --SRC fpga64_sid_iec.vhd|process(clk32)
   --SRC fpga64_sid_iec.vhd|begin
   --SRC fpga64_sid_iec.vhd|	if rising_edge(clk32) then
   --SRC fpga64_sid_iec.vhd|		preCycle <= sysCycleDef'succ(preCycle);
   --SRC fpga64_sid_iec.vhd|		if preCycle = sysCycleDef'high then
   --SRC fpga64_sid_iec.vhd|			preCycle <= sysCycleDef'low;
   --SRC fpga64_sid_iec.vhd|			if sysEnable = '1' then
   --SRC fpga64_sid_iec.vhd|				rfsh_cycle <= rfsh_cycle + 1;
   --SRC fpga64_sid_iec.vhd|			end if;
   --SRC fpga64_sid_iec.vhd|		end if;
   --SRC fpga64_sid_iec.vhd|		refresh <= '0';
   --SRC fpga64_sid_iec.vhd|		if preCycle = sysCycleDef'pred(CYCLE_EXT4) and rfsh_cycle = "00" then
   --SRC fpga64_sid_iec.vhd|			sysEnable <= not pause;
   --SRC fpga64_sid_iec.vhd|			refresh <= '1';
   --SRC fpga64_sid_iec.vhd|		end if;
   --SRC fpga64_sid_iec.vhd|	end if;
   --SRC fpga64_sid_iec.vhd|end process;
   sysCycle  <= preCycle when sysEnable = '1' else CYCLE_EXT4;
   pause_out <= not sysEnable;

   cycle_proc : process (clk32)
   begin
      if rising_edge(clk32) then
         if preCycle = sysCycleDef'high then
            preCycle <= sysCycleDef'low;
            if sysEnable = '1' then
               rfsh_cycle <= rfsh_cycle + 1;
            end if;
         else
            preCycle <= sysCycleDef'succ(preCycle);
         end if;

         refresh <= '0';
         if preCycle = sysCycleDef'pred(CYCLE_EXT4) and rfsh_cycle = "00" then
            sysEnable <= not pause;
            refresh <= '1';
         end if;
      end if;
   end process cycle_proc;

--VERBATIM-BEGIN fpga64_sid_iec.vhd
process(clk32)
begin
	if rising_edge(clk32) then
		if preCycle = sysCycleDef'high then
			reset <= not reset_n;
		end if;
	end if;
end process;
--VERBATIM-END

--VERBATIM-BEGIN fpga64_sid_iec.vhd
process(clk32)
begin
	if rising_edge(clk32) then
		enableVic <= '0';
		enableCia_n <= '0';
		enableCia_p <= '0';
		enableSid <= '0';

		case sysCycle is
		when CYCLE_VIC2 =>
			enableVic <= '1';
		when CYCLE_CPUE =>
			enableVic <= '1';
		when CYCLE_CPUC =>
			enableCia_n <= '1';
		when CYCLE_CPUF =>
			enableCia_p <= '1';
			enableSid <= '1';
		when others =>
			null;
		end case;
	end if;
end process;
--VERBATIM-END

   -- the port map of cia1 in fpga64_sid_iec.vhd (cs_n, rw, the bus and the ports come from the bench)
   --SRC fpga64_sid_iec.vhd|	phi2_p => enableCia_p,
   --SRC fpga64_sid_iec.vhd|	phi2_n => enableCia_n,
   --SRC fpga64_sid_iec.vhd|	res_n => not reset,
   --SRC fpga64_sid_iec.vhd|	cs_n => not cs_cia1,
   --SRC fpga64_sid_iec.vhd|	rw => not cpuWe,
   phi2_p <= enableCia_p;
   phi2_n <= enableCia_n;
   res_n  <= not reset;

   ------------------------------------------------------------------------------
   -- mos6526.v
   ------------------------------------------------------------------------------

   --SRC mos6526.v|wire       rd = phi2_n & !cs_n & rw;
   --SRC mos6526.v|wire       wr = phi2_n & !cs_n & !rw;
   rd <= phi2_n and not cs_n and rw;
   wr <= phi2_n and not cs_n and not rw;

   --SRC mos6526.v|always @(posedge clk) begin
   --SRC mos6526.v|  if (!res_n) db_out <= 8'h00;
   --SRC mos6526.v|  else if (rd)
   --SRC mos6526.v|    case (rs)
   --SRC mos6526.v|      4'h0: db_out <= pa_in;
   --SRC mos6526.v|      4'h1: db_out <= pb_in;
   --SRC mos6526.v|      4'h2: db_out <= ddra;
   --SRC mos6526.v|      4'h3: db_out <= ddrb;
   register_decoding : process (clk32)
   begin
      if rising_edge(clk32) then
         if res_n = '0' then
            db_out_r <= x"00";
         elsif rd = '1' then
            case to_integer(rs) is
               when 0      => db_out_r <= pa_in;
               when 1      => db_out_r <= pb_in;
               when 2      => db_out_r <= ddra;
               when 3      => db_out_r <= ddrb;
               when others => db_out_r <= (others => 'X');    -- not modeled
            end case;
         end if;
      end if;
   end process register_decoding;

   --SRC mos6526.v|// Port A Output
   --SRC mos6526.v|always @(posedge clk) begin
   --SRC mos6526.v|  if (!res_n) begin
   --SRC mos6526.v|    pra  <= 8'h00;
   --SRC mos6526.v|    ddra <= 8'h00;
   --SRC mos6526.v|  end
   --SRC mos6526.v|  else if (wr)
   --SRC mos6526.v|    case (rs)
   --SRC mos6526.v|      4'h0: pra  <= db_in;
   --SRC mos6526.v|      4'h2: ddra <= db_in;
   --SRC mos6526.v|      default: ;
   --SRC mos6526.v|    endcase
   --SRC mos6526.v|  if (phi2_p) pa_out <= pra | ~ddra;
   --SRC mos6526.v|end
   port_a_output : process (clk32)
   begin
      if rising_edge(clk32) then
         if res_n = '0' then
            pra  <= x"00";
            ddra <= x"00";
         elsif wr = '1' then
            case to_integer(rs) is
               when 0      => pra  <= db_in;
               when 2      => ddra <= db_in;
               when others => null;
            end case;
         end if;
         if phi2_p = '1' then
            pa_out_r <= pra or not ddra;
         end if;
      end if;
   end process port_a_output;

   --SRC mos6526.v|// Port B Output
   --SRC mos6526.v|always @(posedge clk) begin
   --SRC mos6526.v|  if (!res_n) begin
   --SRC mos6526.v|    prb  <= 8'h00;
   --SRC mos6526.v|    ddrb <= 8'h00;
   --SRC mos6526.v|  end
   --SRC mos6526.v|  else if (wr)
   --SRC mos6526.v|    case (rs)
   --SRC mos6526.v|      4'h1: prb  <= db_in;
   --SRC mos6526.v|      4'h3: ddrb <= db_in;
   --SRC mos6526.v|      default: ;
   --SRC mos6526.v|    endcase
   --SRC mos6526.v|  if (phi2_p) begin
   --SRC mos6526.v|    pb_out[7]   <= crb[1] ? (crb[2] ? timerBff ^ timerBoverflow : timerBoverflow) : prb[7] | ~ddrb[7];
   --SRC mos6526.v|    pb_out[6]   <= cra[1] ? (cra[2] ? timerAff ^ timerAoverflow : timerAoverflow) : prb[6] | ~ddrb[6];
   --SRC mos6526.v|    pb_out[5:0] <= prb[5:0] | ~ddrb[5:0];
   --SRC mos6526.v|  end
   --SRC mos6526.v|end
   port_b_output : process (clk32)
   begin
      if rising_edge(clk32) then
         if res_n = '0' then
            prb  <= x"00";
            ddrb <= x"00";
         elsif wr = '1' then
            case to_integer(rs) is
               when 1      => prb  <= db_in;
               when 3      => ddrb <= db_in;
               when others => null;
            end case;
         end if;
         if phi2_p = '1' then
            -- crb[1] and cra[1] are 0 in this bench (see the header)
            pb_out_r <= prb or not ddrb;
         end if;
      end if;
   end process port_b_output;

end architecture model;
