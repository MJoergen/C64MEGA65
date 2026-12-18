-------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Internal 1581: the write FIFO. fdc1772 pushes one byte per write of its
-- data register (core clock), the controller takes one byte per word slot of
-- 32 us (50 MHz). Four entries, and DRQ means "not full": the DOS has more
-- slack than with the one data register of a real WD1772, never less.
--
-- A Gray-code FIFO after Cummings (SNUG 2002). The Gray pointer of each side
-- crosses into the other clock domain through two flip-flops, both with
-- ASYNC_REG. rd_data_o always shows the head (first word fall through). Each
-- side computes its own fill level in its own clock domain, so no level has to
-- cross clocks:
--
--     wr_level_o  >=  true fill level  >=  rd_level_o
--
-- Both sides must be reset by the same event. A reset of one side alone leaves
-- the pointers out of step, and the FIFO delivers wrong data from then on.
-- Details: doc/developers/the-1581-book.md, section "Clock domains and resets"
--
-- Adapted from AExp physical_fdd_wfifo.vhd (sy2002 2026, GPLv3), which in
-- turn is physical_1581_rdfifo.vhd with the read-side level tap; changes:
-- generic data width G_DW, synchronizers cleared by their domain's reset.
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity physical_1581_wfifo is
  generic (
    G_DW : natural := 8;   -- data width
    G_AW : natural := 2    -- depth = 2**G_AW = 4 entries, G_AW >= 2
  );
  port (
    wr_clk_i   : in  std_logic;
    wr_rst_i   : in  std_logic;
    wr_en_i    : in  std_logic;
    wr_data_i  : in  std_logic_vector(G_DW - 1 downto 0);
    wr_full_o  : out std_logic;                 -- the DRQ of the WD1772 model is "not full"
    wr_level_o : out unsigned(G_AW downto 0);   -- fill level as the write side sees it: never too low
    rd_clk_i   : in  std_logic;
    rd_rst_i   : in  std_logic;
    rd_en_i    : in  std_logic;
    rd_data_o  : out std_logic_vector(G_DW - 1 downto 0);
    rd_empty_o : out std_logic;
    rd_level_o : out unsigned(G_AW downto 0)    -- fill level as the read side sees it: never too high
  );
end entity physical_1581_wfifo;

architecture rtl of physical_1581_wfifo is

  -- Binary -> Gray (g = (b srl 1) xor b).
  function bin2gray(b : unsigned) return unsigned is
  begin
    return shift_right(b, 1) xor b;
  end function;

  -- Gray -> binary (b(i) = xor of g(high downto i)).
  function gray2bin(g : unsigned) return unsigned is
    variable b : unsigned(g'range);
  begin
    b(g'high) := g(g'high);
    for i in g'high - 1 downto g'low loop
      b(i) := b(i + 1) xor g(i);
    end loop;
    return b;
  end function;

  type mem_t is array (0 to 2**G_AW - 1) of std_logic_vector(G_DW - 1 downto 0);
  signal mem : mem_t := (others => (others => '0'));
  attribute ram_style : string;
  attribute ram_style of mem : signal is "distributed";

  -- Write domain.
  signal wbin       : unsigned(G_AW downto 0) := (others => '0');
  signal wgray      : unsigned(G_AW downto 0) := (others => '0');
  signal wbin_next  : unsigned(G_AW downto 0);
  signal wgray_next : unsigned(G_AW downto 0);
  signal w_do_write : std_logic;
  signal full_q     : std_logic := '0';

  -- Read domain.
  signal rbin       : unsigned(G_AW downto 0) := (others => '0');
  signal rgray      : unsigned(G_AW downto 0) := (others => '0');
  signal rbin_next  : unsigned(G_AW downto 0);
  signal rgray_next : unsigned(G_AW downto 0);
  signal r_do_read  : std_logic;
  signal empty_q    : std_logic := '1';

  -- Cross-domain 2-FF synchronizers.
  signal rq1_wgray  : unsigned(G_AW downto 0) := (others => '0');  -- write-Gray into read domain
  signal rq2_wgray  : unsigned(G_AW downto 0) := (others => '0');
  signal wq1_rgray  : unsigned(G_AW downto 0) := (others => '0');  -- read-Gray into write domain
  signal wq2_rgray  : unsigned(G_AW downto 0) := (others => '0');

  attribute async_reg              : string;
  attribute async_reg of rq1_wgray : signal is "true";
  attribute async_reg of rq2_wgray : signal is "true";
  attribute async_reg of wq1_rgray : signal is "true";
  attribute async_reg of wq2_rgray : signal is "true";

begin

  -----------------------------------------------------------------------------
  -- Write domain (wr_clk_i)
  -----------------------------------------------------------------------------
  w_do_write <= wr_en_i and not full_q;
  wbin_next  <= wbin + 1 when w_do_write = '1' else wbin;
  wgray_next <= bin2gray(wbin_next);

  wr_full_o <= full_q;

  -- Write-side occupancy tap. The pointer difference is taken modulo
  -- 2**(G_AW+1), which is exact for any fill level 0..2**G_AW.
  wr_level_o <= wbin - gray2bin(wq2_rgray);

  wr_domain : process (wr_clk_i)
  begin
    if rising_edge(wr_clk_i) then
      if wr_rst_i = '1' then
        wq1_rgray <= (others => '0');
        wq2_rgray <= (others => '0');
        wbin      <= (others => '0');
        wgray     <= (others => '0');
        full_q    <= '0';
      else
        -- Synchronize the read Gray pointer into the write domain.
        wq1_rgray <= rgray;
        wq2_rgray <= wq1_rgray;
        if w_do_write = '1' then
          mem(to_integer(wbin(G_AW - 1 downto 0))) <= wr_data_i;
        end if;
        wbin  <= wbin_next;
        wgray <= wgray_next;
        -- FULL: next write-Gray equals synced read-Gray with top two bits flipped.
        if wgray_next =
             ((not wq2_rgray(G_AW)) & (not wq2_rgray(G_AW - 1)) &
              wq2_rgray(G_AW - 2 downto 0)) then
          full_q <= '1';
        else
          full_q <= '0';
        end if;
      end if;
    end if;
  end process;

  -----------------------------------------------------------------------------
  -- Read domain (rd_clk_i)
  -----------------------------------------------------------------------------
  r_do_read  <= rd_en_i and not empty_q;
  rbin_next  <= rbin + 1 when r_do_read = '1' else rbin;
  rgray_next <= bin2gray(rbin_next);

  rd_empty_o <= empty_q;
  -- Asynchronous head read (first-word-fall-through).
  rd_data_o  <= mem(to_integer(rbin(G_AW - 1 downto 0)));

  -- Read-side occupancy tap (the mirror of wr_level_o).
  rd_level_o <= gray2bin(rq2_wgray) - rbin;

  rd_domain : process (rd_clk_i)
  begin
    if rising_edge(rd_clk_i) then
      if rd_rst_i = '1' then
        rq1_wgray <= (others => '0');
        rq2_wgray <= (others => '0');
        rbin      <= (others => '0');
        rgray     <= (others => '0');
        empty_q   <= '1';
      else
        -- Synchronize the write Gray pointer into the read domain.
        rq1_wgray <= wgray;
        rq2_wgray <= rq1_wgray;
        rbin  <= rbin_next;
        rgray <= rgray_next;
        -- EMPTY: next read-Gray equals synced write-Gray.
        if rgray_next = rq2_wgray then
          empty_q <= '1';
        else
          empty_q <= '0';
        end if;
      end if;
    end if;
  end process;

end architecture rtl;
