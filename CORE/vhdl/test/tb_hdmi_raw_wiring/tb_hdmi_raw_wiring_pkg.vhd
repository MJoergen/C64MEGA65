-------------------------------------------------------------------------------
-- tb_hdmi_raw_wiring_pkg: the stand-in of the scaler (ascal_timing.vhd) shows its
-- output syncs to the bench, which times the start of its core model by them
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------

library ieee;
use ieee.std_logic_1164.all;

package tb_hdmi_raw_wiring_pkg is
   signal scaler_vs : std_logic := '0';    -- o_vs of the scaler
   signal scaler_de : std_logic := '0';    -- o_de of the scaler
end package tb_hdmi_raw_wiring_pkg;
