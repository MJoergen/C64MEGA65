-- Minimal stand-in for CORE/vhdl/globals.vhd: eth_wrapper.vhd uses one constant
-- from it. Keep the value equal to the one in globals.vhd.
--
-- done by MJoergen in 2026 and licensed under GPL v3
package globals is
  constant ETH_FIFO_ADDR_BITS : natural := 12;
end package globals;
