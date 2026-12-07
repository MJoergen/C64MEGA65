-- Uniform wrapper around video_vicii_656x for the lockstep bench.
-- This version is for VIC sources without the charRomBank port; the
-- charRomBank input of the wrapper is ignored.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity vic_wrap is
  port (
    clk, phi, enaData, enaPixel : in std_logic;
    ba, ba_dma                  : out std_logic;
    mode6569, mode6567R8        : in std_logic;
    turbo_state                 : out std_logic;
    variant                     : in std_logic_vector(1 downto 0);
    charRomBank                 : in std_logic;
    reset, cs, we, lp_n         : in std_logic;
    aRegisters                  : in unsigned(5 downto 0);
    diRegisters                 : in unsigned(7 downto 0);
    di                          : in unsigned(7 downto 0);
    diColor                     : in unsigned(3 downto 0);
    do                          : out unsigned(7 downto 0);
    vicAddr                     : out unsigned(13 downto 0);
    irq_n                       : out std_logic;
    hSync, vSync                : out std_logic;
    colorIndex                  : out unsigned(3 downto 0);
    debugX                      : out unsigned(9 downto 0);
    debugY                      : out unsigned(8 downto 0);
    vicRefresh, addrValid       : out std_logic
  );
end entity;

architecture wrap of vic_wrap is
begin
  u : entity work.video_vicii_656x
    generic map (registeredAddress => true, emulateRefresh => true,
                 emulateLightpen => true, emulateGraphics => true)
    port map (
      clk => clk, phi => phi, enaData => enaData, enaPixel => enaPixel,
      baSync => '0', ba => ba, ba_dma => ba_dma,
      mode6569 => mode6569, mode6567old => '0', mode6567R8 => mode6567R8, mode6572 => '0',
      turbo_en => '0', turbo_state => turbo_state,
      variant => variant, reset => reset, cs => cs, we => we, lp_n => lp_n,
      aRegisters => aRegisters, diRegisters => diRegisters, di => di, diColor => diColor,
      do => do, vicAddr => vicAddr, irq_n => irq_n, hSync => hSync, vSync => vSync,
      colorIndex => colorIndex, debugX => debugX, debugY => debugY,
      vicRefresh => vicRefresh, addrValid => addrValid);
end architecture;
