-------------------------------------------------------------------------------
-- golden_1581_pkg.vhd: deterministic disk contents for the 1581 benches
--
-- The mechanism model (mech_model_1581) writes its flux from these functions
-- and the benches compute the expected bytes from the same functions, so no
-- file and no shared state is needed:
--
--   lba1581(cyl, side, sec)             logical block number (sec is 1..10)
--   golden_payload(cyl, side, sec, off) byte at data offset off: cylinder,
--                                       side, sector, LBA low, LBA high, then
--                                       a pseudo-random value per byte, so a
--                                       wrong sector is caught byte by byte
--
-- The writable model (mech_model_1581, G_WRITABLE) seeds its tracks with
-- seed_payload (key 0 = golden_payload, other keys a different payload, so a
-- write can be told from the old content) in the layout of the C_SEED_*
-- constants. seed_id_crc_end(r) is the position (50 MHz cycles after the
-- index) of the end of the ID CRC of record r.
--
-- done by sy2002 in 2026 and licensed under GPL v3
-------------------------------------------------------------------------------
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

package golden_1581_pkg is

  -- Logical block address. Physical 1581 geometry: 2 sides, 10 sectors/track,
  -- sector numbers 1..10. side is 0 or 1.
  function lba1581(cyl, side, sec : integer) return integer;

  -- Deterministic byte for a given cylinder / side / sector / data offset.
  function golden_payload(cyl, side, sec, off : integer) return unsigned;

  -- Seed payload of the writable model; key 0 is golden_payload.
  function seed_payload(key, cyl, side, sec, off : integer) return unsigned;

  -- seed track layout of the writable model (byte-times of 1600 cycles)
  constant C_SEED_LEAD   : integer := 32;    -- 4E after the index
  constant C_SEED_REC    : integer := 604;   -- 12+3+1+4+2 + 22 + 12+3+1+512+2 + 30
  constant C_SEED_ID_END : integer := 22;    -- ID CRC end, bytes into a record
  constant C_SEED_BYTE_CYC : integer := 1600;
  function seed_id_crc_end(r : integer) return integer;   -- r = 1..10

end package golden_1581_pkg;

package body golden_1581_pkg is

  function lba1581(cyl, side, sec : integer) return integer is
  begin
    return cyl * 20 + side * 10 + sec - 1;
  end function;

  function golden_payload(cyl, side, sec, off : integer) return unsigned is
    variable lba : integer;
  begin
    lba := lba1581(cyl, side, sec);
    case off is
      when 0      => return to_unsigned(cyl  mod 256, 8);         -- cylinder
      when 1      => return to_unsigned(side mod 256, 8);         -- side
      when 2      => return to_unsigned(sec  mod 256, 8);         -- sector
      when 3      => return to_unsigned(lba  mod 256, 8);         -- lba low
      when 4      => return to_unsigned((lba / 256) mod 256, 8);  -- lba high
      when others =>
        return to_unsigned(
          (cyl * 31 + side * 17 + sec * 7 + off * 13 + 16#5A#) mod 256, 8);
    end case;
  end function;

  function seed_payload(key, cyl, side, sec, off : integer) return unsigned is
  begin
    if key = 0 then
      return golden_payload(cyl, side, sec, off);
    end if;
    return to_unsigned((to_integer(golden_payload(cyl, side, sec, off))
                        + key * 41 + off * (2 * key + 1) + sec * 3) mod 256, 8);
  end function;

  function seed_id_crc_end(r : integer) return integer is
  begin
    return (C_SEED_LEAD + (r - 1) * C_SEED_REC + C_SEED_ID_END) * C_SEED_BYTE_CYC;
  end function;

end package body golden_1581_pkg;
