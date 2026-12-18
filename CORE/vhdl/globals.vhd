----------------------------------------------------------------------------------
-- MiSTer2MEGA65 Framework
--
-- C64 for MEGA65
-- Global Constants
--
-- MiSTer2MEGA65 done by sy2002 and MJoergen in 2022 - 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library IEEE;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
use ieee.numeric_std_unsigned.all;

library work;
use work.qnice_tools.all;
use work.video_modes_pkg.all;

package globals is

----------------------------------------------------------------------------------------------------------
-- QNICE Firmware
----------------------------------------------------------------------------------------------------------

-- QNICE Firmware: Use the regular QNICE "operating system" called "Monitor" while developing and
-- debugging the firmware/ROM itself. If you are using the M2M ROM (the "Shell") as provided by the
-- framework, then always use the release version of the M2M firmware: QNICE_FIRMWARE_M2M
--
-- Hint: You need to run QNICE/tools/make-toolchain.sh to obtain "monitor.rom" and
-- you need to run CORE/m2m-rom/make_rom.sh to obtain the .rom file
constant QNICE_FIRMWARE_MONITOR   : string  := "../../../M2M/QNICE/monitor/monitor.rom";    -- debug/development
constant QNICE_FIRMWARE_M2M       : string  := "../../../CORE/m2m-rom/m2m-rom.rom";         -- release

-- Select firmware here
constant QNICE_FIRMWARE           : string  := QNICE_FIRMWARE_M2M;

----------------------------------------------------------------------------------------------------------
-- Clock Speed(s)
--
-- Important: Make sure that you use very exact numbers - down to the actual Hertz - because some cores
-- rely on these exact numbers. By default M2M supports one core clock speed. In case you need more,
-- then add all the clocks speeds here by adding more constants.
----------------------------------------------------------------------------------------------------------

-- C64 core clock speeds
-- Make sure that you specify very exact values here, because these values will be used in counters
-- in main.vhd and in fpga64_sid_iec.vhd to avoid clock drift at derived clocks
--
-- These are the original clocks of clk.vhd (the C64 runs at 1/32 of them):
--    PAL:  100 MHz x 56.75 / 6 / 30 = 31,527,777.8 Hz (MiSTer: 31,527,954 Hz)
--    NTSC: 100 MHz x 36 / 5 / 22    = 32,727,272.7 Hz (MiSTer: 32,727,264 Hz)
-- On the flicker-free clocks the counters keep these values, so that the C64 and the drives speed up
-- and slow down together (GitHub issue #2).
-- Details: doc/developers/clocks-and-resets.md, section "Counters that need the clock speed"
constant CORE_CLK_SPEED_PAL   : natural := 31_527_778;
constant CORE_CLK_SPEED_NTSC  : natural := 32_727_273;

-- One value for both standards: used by the joystick debouncer and the keyboard scanner in framework.vhd
-- (they do not mind the 3.8% faster NTSC clock) and for the reset delay in prg_loader.vhd
-- (counted in QNICE cycles there, so it is just a number)
constant CORE_CLK_SPEED       : natural := CORE_CLK_SPEED_PAL;

-- System clock speed (crystal that is driving the FPGA) and QNICE clock speed
-- !!! Do not touch !!!
constant BOARD_CLK_SPEED      : natural := 100_000_000;
constant QNICE_CLK_SPEED      : natural := 50_000_000;   -- a change here has dependencies in qnice_globals.vhd

----------------------------------------------------------------------------------------------------------
-- Video Mode
----------------------------------------------------------------------------------------------------------

-- Rendering constants (in pixels)
--    VGA_*   size of the core's target output post scandoubler
--    FONT_*  size of one OSM character
-- After MiSTer crops the border, we receive 382x270 pixels in PAL. Multiply by two and we have
-- 764x540. But we need to go for 720x540 so that in the 5:4 and 4:3 modes everything looks correctly.
-- Details: doc/developers/video.md, section "The on-screen menu in both outputs"
constant VGA_DX               : natural := 720;
constant VGA_DY               : natural := 540;
constant FONT_FILE            : string  := "../font/Anikki-16x16-m2m.rom";
constant FONT_DX              : natural := 16;
constant FONT_DY              : natural := 16;

-- Constants for the OSM screen memory
constant CHARS_DX             : natural := VGA_DX / FONT_DX;
constant CHARS_DY             : natural := VGA_DY / FONT_DY;
constant CHAR_MEM_SIZE        : natural := CHARS_DX * CHARS_DY;
constant VRAM_ADDR_WIDTH      : natural := f_log2(CHAR_MEM_SIZE);

----------------------------------------------------------------------------------------------------------
-- Commodore 64 specific devices
----------------------------------------------------------------------------------------------------------

constant C_DEV_C64_RAM           : std_logic_vector(15 downto 0) := x"0100";     -- C64's main RAM
constant C_DEV_C64_VDRIVES       : std_logic_vector(15 downto 0) := x"0101";     -- Virtual Device Management System
constant C_DEV_C64_MOUNT         : std_logic_vector(15 downto 0) := x"0102";     -- RAM to buffer disk images
constant C_DEV_C64_CRT           : std_logic_vector(15 downto 0) := x"0103";     -- SW cartridges (*.CRT)
constant C_DEV_C64_PRG           : std_logic_vector(15 downto 0) := x"0104";     -- PRG loader
constant C_DEV_C64_KERNAL_C64    : std_logic_vector(15 downto 0) := x"0105";     -- Custom Kernal: C64
constant C_DEV_C64_KERNAL_C1541  : std_logic_vector(15 downto 0) := x"0106";     -- Custom Kernal: (simulated) C1541
constant C_DEV_C64_KERNAL_C1581  : std_logic_vector(15 downto 0) := x"0107";     -- Custom Kernal: (simulated) C1581 (D81 enable)
constant C_DEV_C64_PHYS1581      : std_logic_vector(15 downto 0) := x"0108";     -- Internal 1581: diagnostic registers, WR_CTRL and RD_CTRL are writable (issue #90)
constant C_DEV_C64_MOUNT2        : std_logic_vector(15 downto 0) := x"0109";     -- RAM to buffer disk images: drive 9 (issue #93)
constant C_DEV_C64_VFILTERS      : std_logic_vector(15 downto 0) := x"010A";     -- Core-only polyphase filter coefficients (read-only BRAM, video_filters.vhd)
constant C_DEV_C64_RRNET_MK3     : std_logic_vector(15 downto 0) := x"010B";     -- RR-NET MK3 ROM (simulated)

----------------------------------------------------------------------------------------------------------
-- HyperRAM memory map (in units of 4 kW = 8 kB)
----------------------------------------------------------------------------------------------------------

-- The concept of "guards" is a fallout of the currently still unresolved discussion:
-- https://github.com/MJoergen/C64MEGA65/issues/218
--
-- It works. There is a theory why (see the link below), but the theory is an unproven AI assumption -
-- that happens to work reliably - which is why issue 218 is still open as a research issue to either
-- confirm this or find the ground truth.
--
-- Until then, every region except M2M (which needs less than its 3 MB) is followed by a guard of one
-- unit (8 kB) that nobody uses. For the guard above the REU (issue #214) the theory is: an REU access
-- to its last byte touches a few words beyond it, and these would wrap around to the M2M region at
-- x"0000".
-- Details: doc/developers/architecture.md, section "HyperRAM"
constant C_HMAP_M2M              : std_logic_vector(15 downto 0) := x"0000";     -- Reserved for the M2M framework (384 windows = 3 MB), ends x"017F"
constant C_HMAP_CRT              : std_logic_vector(15 downto 0) := x"0180";     -- Used for SIMCRT (372 windows = 2.90 MB; >= 2 MB MD2 ceiling), ends x"02F3"
constant C_HMAP_CRT_GUARD        : std_logic_vector(15 downto 0) := x"02F4";     -- 8 kB guard
constant C_HMAP_VD0              : std_logic_vector(15 downto 0) := x"02F5";     -- Drive 8 disk image (100 windows = 819,200 B = one D81), ends x"0358"
constant C_HMAP_VD0_GUARD        : std_logic_vector(15 downto 0) := x"0359";     -- 8 kB guard
constant C_HMAP_VD1              : std_logic_vector(15 downto 0) := x"035A";     -- Drive 9 disk image (100 windows = 819,200 B = one D81), ends x"03BD"
constant C_HMAP_VD1_GUARD        : std_logic_vector(15 downto 0) := x"03BE";     -- 8 kB guard
constant C_HMAP_REU              : std_logic_vector(15 downto 0) := x"03BF";     -- Used for SIMREU (64 windows = 0.5 MB), ends x"03FE"
constant C_HMAP_REU_GUARD        : std_logic_vector(15 downto 0) := x"03FF";     -- 8 kB guard for REU bursts (issue #214)
constant C_HMAP_SIZE             : std_logic_vector(15 downto 0) := x"0400";     -- Total size of HyperRAM (8 MB)

-- Max .crt file size: the size of the SIMCRT region in bytes. make_rom.sh exports it to the Shell
-- (C64_CRT_MAX_SIZE_HI/LO in globals.asm) and PREP_LOAD_IMAGE in m2m-rom.asm rejects larger files.
constant C_CRT_MAX_SIZE          : natural :=
   (to_integer(unsigned(C_HMAP_CRT_GUARD)) - to_integer(unsigned(C_HMAP_CRT))) * 8192;  -- = 372*8192 = 3,047,424

----------------------------------------------------------------------------------------------------------
-- Virtual Drive Management System
----------------------------------------------------------------------------------------------------------

-- Virtual drive management system (handled by vdrives.vhd and the firmware)
-- If you are not using virtual drives, make sure that:
--    C_VDNUM        is 0
--    C_VD_DEVICE    is x"EEEE"
--    C_VD_BUFFER    is (x"EEEE", x"EEEE")
-- Otherwise make sure that you wire C_VD_DEVICE in the qnice_ramrom_devices process and that you
-- have as many appropriately sized RAM buffers for disk images as you have drives
type vd_buf_array is array(natural range <>) of std_logic_vector;
constant C_VDNUM              : natural := 2;                                          -- amount of virtual drives, maximum is 15
constant C_VD_DEVICE          : std_logic_vector(15 downto 0) := C_DEV_C64_VDRIVES;    -- device number of vdrives.vhd device
constant C_VD_BUFFER          : vd_buf_array := (  C_DEV_C64_MOUNT,
                                                   C_DEV_C64_MOUNT2,
                                                   x"EEEE");                           -- Always finish the array using x"EEEE"

----------------------------------------------------------------------------------------------------------
-- System for handling simulated cartridges and ROM loaders
----------------------------------------------------------------------------------------------------------

type crtrom_buf_array is array(natural range<>) of std_logic_vector;
constant ENDSTR : character := character'val(0);

-- Cartridges and ROMs can be stored into QNICE devices, HyperRAM and SDRAM
constant C_CRTROMTYPE_DEVICE     : std_logic_vector(15 downto 0) := x"0000";
constant C_CRTROMTYPE_HYPERRAM   : std_logic_vector(15 downto 0) := x"0001";
constant C_CRTROMTYPE_SDRAM      : std_logic_vector(15 downto 0) := x"0002";           -- @TODO: not implemented, the Shell goes fatal

-- Types of automatically loaded ROMs:
-- If a mandatory file is missing, then the core outputs the missing file and goes fatal
constant C_CRTROMTYPE_MANDATORY  : std_logic_vector(15 downto 0) := x"0003";
constant C_CRTROMTYPE_OPTIONAL   : std_logic_vector(15 downto 0) := x"0004";

-- Manually loadable ROMs and cartridges as defined in config.vhd
--
-- If you are not using this, then make sure that:
--    C_CRTROMS_MAN_NUM   is 0
--    C_CRTROMS_MAN       is (x"EEEE", x"EEEE", x"EEEE")
-- Each entry of the array consists of two constants:
--    1) Type of CRT or ROM: Load to a QNICE device, load into HyperRAM, load into SDRAM
--    2) If (1) = QNICE device, then this is the device ID
--       else it is a 4k window in HyperRAM or in SDRAM
-- In case we are loading to a QNICE device, then the control and status register is located at the 4k window 0xFFFF.
-- @TODO: See @TODO for more details about the control and status register
constant C_CRTROMS_MAN_NUM       : natural := 2;                                       -- Amount of manually loadable ROMs and carts, maximum is 16
constant C_CRTROMS_MAN           : crtrom_buf_array := ( C_CRTROMTYPE_DEVICE, C_DEV_C64_PRG,
                                                         C_CRTROMTYPE_DEVICE, C_DEV_C64_CRT,
                                                         x"EEEE");                     -- Always finish the array using x"EEEE"

-- Automatically loaded ROMs: These ROMs are loaded before the core starts
--
-- Works similar to manually loadable ROMs and cartridges and each line item has two additional parameters:
--    1) and 2) see above
--    3) Mandatory or optional ROM
--    4) Start address of ROM file name within C_CRTROM_AUTO_NAMES
-- If you are not using this, then make sure that:
--    C_CRTROMS_AUTO_NUM  is 0
--    C_CRTROMS_AUTO      is (x"EEEE", x"EEEE", x"EEEE", x"EEEE", x"EEEE")
-- How to pass the filenames of the ROMs to the framework:
-- C_CRTROMS_AUTO_NAMES is a concatenation of all filenames (see config.vhd's WHS_DATA for an example of how to concatenate)
--    The start addresses of the filename can be determined similarly to how it is done in config.vhd's HELP_x_START
--    using a concatenated addition and VHDL's string length operator.    
--    IMPORTANT: a) The framework is not doing any consistency or error check when it comes to C_CRTROMS_AUTO_NAMES, so you
--                  need to be extra careful that the string itself plus the start position of the namex are correct.
--               b) Don't forget to zero-terminate each of your substrings of C_CRTROMS_AUTO_NAMES by adding "& ENDSTR;"
--               c) Don't forget to finish the C_CRTROMS_AUTO array with x"EEEE"

-- C64 core specific ROMs
-- jd-c1581.bin is a complete 32 kB 1581 DOS ROM. If it is missing, the 1581 runs the standard DOS.
-- CAUTION: Keep the order of C_CRTROMS_AUTO: m2m-rom.asm finds the ROMs by their position (CRTROM_AUT_LDF).
constant JIFFY_DOS_C64           : string  := "/c64/jd-c64.bin"   & ENDSTR;
constant JIFFY_DOS_C1541         : string  := "/c64/jd-c1541.bin" & ENDSTR;
constant JIFFY_DOS_C1581         : string  := "/c64/jd-c1581.bin" & ENDSTR;
constant RRNET_MK3               : string  := "/c64/rn-mk3.bin"   & ENDSTR;
constant JIFFY_DOS_C64_START     : std_logic_vector(15 downto 0) := x"0000";
constant JIFFY_DOS_C1541_START   : std_logic_vector(15 downto 0) := JIFFY_DOS_C64_START   + std_logic_vector(to_unsigned(JIFFY_DOS_C64'length, 16));
constant JIFFY_DOS_C1581_START   : std_logic_vector(15 downto 0) := JIFFY_DOS_C1541_START + std_logic_vector(to_unsigned(JIFFY_DOS_C1541'length, 16));
constant RRNET_MK3_START         : std_logic_vector(15 downto 0) := JIFFY_DOS_C1581_START + std_logic_vector(to_unsigned(JIFFY_DOS_C1581'length, 16));

-- M2M framework constants
constant C_CRTROMS_AUTO_NUM      : natural := 4;                                       -- Amount of automatically loadable ROMs and carts, maximum is 16
constant C_CRTROMS_AUTO_NAMES    : string  := JIFFY_DOS_C64 & JIFFY_DOS_C1541 & JIFFY_DOS_C1581 & RRNET_MK3;
constant C_CRTROMS_AUTO          : crtrom_buf_array := ( C_CRTROMTYPE_DEVICE, C_DEV_C64_KERNAL_C64,   C_CRTROMTYPE_OPTIONAL, JIFFY_DOS_C64_START,
                                                         C_CRTROMTYPE_DEVICE, C_DEV_C64_KERNAL_C1541, C_CRTROMTYPE_OPTIONAL, JIFFY_DOS_C1541_START,
                                                         C_CRTROMTYPE_DEVICE, C_DEV_C64_KERNAL_C1581, C_CRTROMTYPE_OPTIONAL, JIFFY_DOS_C1581_START,
                                                         C_CRTROMTYPE_DEVICE, C_DEV_C64_RRNET_MK3,    C_CRTROMTYPE_OPTIONAL, RRNET_MK3_START,
                                                         x"EEEE");                     -- Always finish the array using x"EEEE"

----------------------------------------------------------------------------------------------------------
-- Audio filters
--
-- If you use audio filters, then you need to copy the correct values from the MiSTer core
-- that you are porting: sys/sys_top.v
----------------------------------------------------------------------------------------------------------
                                                   
-- Sample values from the C64: @TODO: Adjust to your needs 
constant audio_flt_rate : std_logic_vector(31 downto 0) := std_logic_vector(to_signed(7056000, 32));
constant audio_cx       : std_logic_vector(39 downto 0) := std_logic_vector(to_signed(4258969, 40));
constant audio_cx0      : std_logic_vector( 7 downto 0) := std_logic_vector(to_signed(3, 8));
constant audio_cx1      : std_logic_vector( 7 downto 0) := std_logic_vector(to_signed(2, 8));
constant audio_cx2      : std_logic_vector( 7 downto 0) := std_logic_vector(to_signed(1, 8));
constant audio_cy0      : std_logic_vector(23 downto 0) := std_logic_vector(to_signed(-6216759, 24));
constant audio_cy1      : std_logic_vector(23 downto 0) := std_logic_vector(to_signed( 6143386, 24));
constant audio_cy2      : std_logic_vector(23 downto 0) := std_logic_vector(to_signed(-2023767, 24));
constant audio_att      : std_logic_vector( 4 downto 0) := "00000";
constant audio_mix      : std_logic_vector( 1 downto 0) := "00"; -- 0 - no mix, 1 - 25%, 2 - 50%, 3 - 100% (mono)
-- Keep audio_mix at "00": The Stereo Mix of the menu is done in main.vhd (audio_stereo_mix_proc), because
-- the AV pipeline uses this mixer only while "Audio improvements" is on. Both together would mix twice.

-- Ethernet reception FIFO size.
-- The total number of bytes in the FIFO is 2**ETH_FIFO_ADDR_BITS.
constant ETH_FIFO_ADDR_BITS : natural := 12;

end package globals;
