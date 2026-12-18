-------------------------------------------------------------------------------
-- Architecture "hostile" of hdmi_genlock for tb_hdmi_raw_wiring (GitHub issue #184)
--
-- run.sh puts it behind the entity declaration of the real hdmi_genlock.vhd.
-- Its line length is wrong in every clock cycle, also with enable_i = '0'. In a
-- standard mode the multiplexer in front of the htotal input of the scaler has
-- to hide it, in a raw mode the scaler has to see it.
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------

architecture hostile of hdmi_genlock is
begin
   htotal_o  <= htotal_i + 7;
   locked_o  <= '1';
   stretch_o <= 7;
end architecture hostile;
