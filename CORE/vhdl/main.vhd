----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Wrapper for the MiSTer core that runs in the core's clock domain (clk_main_i)
--
-- Everything that has to work in step with the C64 lives here: the Expansion Port
-- with hardware and simulated cartridges, the simulated REU, RR-Net, the IEC bus
-- with the simulated drives and the internal 1581, keyboard, audio and the resets.
-- The QNICE side of the drives and of the ROMs, and the controller of the internal
-- 1581, run on the QNICE clock (c64_clk_sd_i).
-- Map of the whole core: doc/developers/architecture.md, section "The layers"
--
-- based on C64_MiSTer by the MiSTer development team
-- port done by MJoergen and sy2002 in 2021 - 2026 and licensed under GPL v3
----------------------------------------------------------------------------------

library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;
  use ieee.numeric_std_unsigned.all;

library work;
  use work.vdrives_pkg.all;
  use work.globals.all;

entity main is
  generic (
    G_BOARD : string; -- Which platform are we running on.
    G_VDNUM : natural -- amount of virtual drives
  );
  port (
    clk_main_i             : in    std_logic;

    -- Read the RESET SEMANTICS comment below
    -- A pulse of reset_soft_i needs to be 32 clock cycles long at a minimum
    reset_soft_i           : in    std_logic;
    reset_hard_i           : in    std_logic;

    -- The hard resets that unmount all disk images (see drive_hard_reset_proc): reset_hard_i without the
    -- reset of the PRG loader
    drive_hard_reset_i     : in    std_logic;

    -- Soft reset from the reset button and from the Shell (M2M$CSR_RESET) that restarts the simulated
    -- cartridge (see cartridge_inst). The reset of sw_cartridge_wrapper after loading a .crt is not in it.
    cart_soft_reset_i      : in    std_logic;
    cart_soft_reset_o      : out   std_logic;  -- gated by prevent_reset

    -- A virtual drive holds unsaved data: the reset manager ignores a short press of the reset button
    prevent_reset_o        : out   std_logic;

    -- Pull high to pause the core
    pause_i                : in    std_logic;

    -- Trigger the sequence RUN<Return> to autostart PRG files
    trigger_run_i          : in    std_logic;

    ---------------------------
    -- Configuration options
    ---------------------------

    -- Select C64's ROM: 0=Custom, 1=Standard, 2=GS, 3=Japan
    c64_rom_i              : in    std_logic_vector(1 downto 0);

    -- Video mode selection:
    -- c64_ntsc_i: PAL/NTSC switch: VIC-II 6569 or 6567R8, CIA TOD 50 or 60 Hz, geometry of video_sync.
    --    Every change resets the C64 (mode_change_reset_proc)
    -- clk_main_speed_i: The core's clock speed depends on mode and needs to be very exact for avoiding clock drift.
    --    It is the speed of the original clock of the standard, also while the HDMI flicker-free clock runs
    --    (see iec_drive_ce_proc)
    -- video_retro15kHz_i: Analog video output configuration: Horizontal sync frequency: '0'=30 kHz ("normal" on "modern" analog monitors), '1'=retro 15 kHz
    c64_ntsc_i             : in    std_logic;                    -- 0 = PAL mode (6569), 1 = NTSC mode (6567R8)
    clk_main_speed_i       : in    natural;
    video_retro15khz_i     : in    std_logic;

    -- Turbo mode (GitHub issue #87), encoded like turbo_mode and turbo_speed of the MiSTer core. C128: turbo
    -- while a program sets bit 0 of $D030. Smart: turbo except for 0.5 s after IEC clock activity. A change
    -- never resets the C64. Details: doc/developers/turbo.md
    c64_turbo_mode_i       : in    std_logic_vector(1 downto 0); -- bit 0 = C128, bit 1 = Smart, "00" = Off
    c64_turbo_speed_i      : in    std_logic_vector(1 downto 0); -- "00" = 2x, "01" = 3x, "10" = 4x

    -- SID and CIA versions
    c64_sid_ver_i          : in    std_logic_vector(1 downto 0); -- SID version, 0=6581, 1=8580, low bit = left SID
    c64_sid_port_i         : in    unsigned(2 downto 0);         -- Right SID Port: 0=same as left, 1=DE00, 2=D420, 3=D500, 4=DF00
    c64_cia_ver_i          : in    std_logic;                    -- CIA version: 0=6526 "old", 1=8521 "new"

    -- GEOS Real-Time-Clock: the PCF8583 hangs off the cassette port, so with the RTC on the C64 sees a
    -- datasette. Therefore it is off by default, see rtcf83_inst.
    c64_rtc_geos_i         : in    std_logic;                    -- 1 = connect the RTC to the cassette port

    -- Master volume of the menu in 5% steps: 0..20 = 0%..100% (audio_volume_proc)
    audio_volume_i         : in    natural range 0 to 20;

    -- Stereo Mix (GitHub issue #247) in MiSTer's AUDIO_MIX encoding: "00" = Full Stereo, "01" = Wide Stereo,
    -- "10" = Narrow Stereo, "11" = Mono (audio_stereo_mix_proc)
    audio_stereo_mix_i     : in    std_logic_vector(1 downto 0);

    -- Mode selection for Expansion Port (aka Cartridge Port):
    -- bit 0: 1 = Simulate cartridge (.CRT file), 0 = use Physical port
    -- bit 1: Simulate REU
    -- bits 3-2: Simulate RR-NET:
    --   "00": Disabled
    --   "01": Enabled, no MK3 ROM
    --   "10": Enabled, standard MK3 ROM
    --   "11": Enabled, custom MK3 ROM
    c64_exp_port_mode_i    : in    std_logic_vector(3 downto 0);

    ---------------------------
    -- Commodore 64 I/O ports
    ---------------------------

    -- M2M Keyboard interface
    kb_key_num_i           : in    integer range 0 to 79;        -- cycles through all MEGA65 keys
    kb_key_pressed_n_i     : in    std_logic;                    -- low active: debounced feedback: is kb_key_num_i pressed right now?

    -- Keyboard shortcuts (GitHub issue #142): bit n = '1' means that F(9+n) is the freezer key: bit 0 = F9,
    -- 1 = F10, ..., 5 = F14 (F10, F12 and F14 are Shift+F9, Shift+F11 and Shift+F13). Default: F9 = Freeze
    kb_sc_freeze_i         : in    std_logic_vector(5 downto 0);

    -- MEGA65 joysticks and paddles
    joy_1_up_n_i           : in    std_logic;
    joy_1_down_n_i         : in    std_logic;
    joy_1_left_n_i         : in    std_logic;
    joy_1_right_n_i        : in    std_logic;
    joy_1_fire_n_i         : in    std_logic;
    joy_1_up_n_o           : out   std_logic;
    joy_1_down_n_o         : out   std_logic;
    joy_1_left_n_o         : out   std_logic;
    joy_1_right_n_o        : out   std_logic;
    joy_1_fire_n_o         : out   std_logic;
    joy_2_up_n_i           : in    std_logic;
    joy_2_down_n_i         : in    std_logic;
    joy_2_left_n_i         : in    std_logic;
    joy_2_right_n_i        : in    std_logic;
    joy_2_fire_n_i         : in    std_logic;
    joy_2_up_n_o           : out   std_logic;
    joy_2_down_n_o         : out   std_logic;
    joy_2_left_n_o         : out   std_logic;
    joy_2_right_n_o        : out   std_logic;
    joy_2_fire_n_o         : out   std_logic;
    pot1_x_i               : in    std_logic_vector(7 downto 0);
    pot1_y_i               : in    std_logic_vector(7 downto 0);
    pot2_x_i               : in    std_logic_vector(7 downto 0);
    pot2_y_i               : in    std_logic_vector(7 downto 0);

    -- Video output
    video_ce_o             : out   std_logic;
    video_ce_ovl_o         : out   std_logic;
    video_red_o            : out   std_logic_vector(7 downto 0);
    video_green_o          : out   std_logic_vector(7 downto 0);
    video_blue_o           : out   std_logic_vector(7 downto 0);
    video_vs_o             : out   std_logic;
    video_hs_o             : out   std_logic;
    video_hblank_o         : out   std_logic;
    video_vblank_o         : out   std_logic;

    -- Audio output (Signed PCM)
    audio_left_o           : out   signed(15 downto 0);
    audio_right_o          : out   signed(15 downto 0);

    -- C64 drive led (color is RGB)
    drive_led_o            : out   std_logic;
    drive_led_col_o        : out   std_logic_vector(23 downto 0);

    -- C64 RAM: No address latching necessary and the chip can always be enabled
    c64_ram_addr_o         : out   unsigned(15 downto 0);        -- C64 address bus
    c64_ram_data_o         : out   unsigned( 7 downto 0);        -- C64 RAM data out
    c64_ram_we_o           : out   std_logic;                    -- C64 RAM write enable
    c64_ram_data_i         : in    unsigned( 7 downto 0);        -- C64 RAM data in

    -- C64 IEC handled by QNICE
    c64_clk_sd_i           : in    std_logic;                    -- QNICE "sd card write clock" for floppy drive internal dual clock RAM buffer
    c64_qnice_addr_i       : in    std_logic_vector(27 downto 0);
    c64_qnice_data_i       : in    std_logic_vector(15 downto 0);
    c64_qnice_data_o       : out   std_logic_vector(15 downto 0);
    c64_qnice_ce_i         : in    std_logic;
    c64_qnice_we_i         : in    std_logic;

    -- CBM-488/IEC serial (hardware) port
    iec_hardware_port_en_i : in    std_logic;
    iec_reset_n_o          : out   std_logic;
    iec_atn_n_o            : out   std_logic;
    iec_clk_en_o           : out   std_logic;
    iec_clk_n_i            : in    std_logic;
    iec_clk_n_o            : out   std_logic;
    iec_data_en_o          : out   std_logic;
    iec_data_n_i           : in    std_logic;
    iec_data_n_o           : out   std_logic;
    iec_srq_en_o           : out   std_logic;
    iec_srq_n_i            : in    std_logic;
    iec_srq_n_o            : out   std_logic;

    -- "Drive Settings" of the menu (GitHub issues #90 and #93), two bits per drive:
    -- "00" = Disk Image: If mounted, "01" = Disk Image: Always, "10" = Internal 1581, "11" = Off.
    -- drive_unmount_i: "Unmount on reset" per drive; a hard reset always unmounts, apart from the one of
    -- the PRG loader (see vdrives_inst)
    drive_mode_i           : in    std_logic_vector(2 * G_VDNUM - 1 downto 0);
    drive_unmount_i        : in    std_logic_vector(G_VDNUM - 1 downto 0);

    -- The MEGA65's internal 3.5" floppy drive as a 1581 (GitHub issues #90 and #244). Its controller runs on
    -- the QNICE clock (c64_clk_sd_i). Only the controller drives the f_* pins.
    -- Details: doc/developers/the-1581-book.md
    c64_rst_sd_i           : in    std_logic;                    -- QNICE-domain (50 MHz) reset for the physical controller
    f_rdata_i              : in    std_logic;                    -- raw read flux from the drive
    f_index_i              : in    std_logic;
    f_track0_i             : in    std_logic;
    f_writeprotect_i       : in    std_logic;
    f_diskchanged_i        : in    std_logic;
    f_motora_o             : out   std_logic;
    f_selecta_o            : out   std_logic;
    f_side1_o              : out   std_logic;
    f_stepdir_o            : out   std_logic;
    f_step_o               : out   std_logic;
    f_density_o            : out   std_logic;
    f_wgate_o              : out   std_logic := '1';             -- write gate, active low (issue #244)
    f_wdata_o              : out   std_logic := '1';             -- write data pulses, active low, gated by WGATE

    -- Diagnostic device of the internal 1581 (QNICE device C_DEV_C64_PHYS1581), on the QNICE clock.
    -- See doc/developers/1581-diagnostics.md
    phys_diag_ce_i         : in    std_logic;
    phys_diag_we_i         : in    std_logic;
    phys_diag_addr_i       : in    std_logic_vector(7 downto 0);
    phys_diag_data_i       : in    std_logic_vector(15 downto 0);
    phys_diag_data_o       : out   std_logic_vector(15 downto 0);

    -- C64 Expansion Port (aka Cartridge Port)
    cart_en_o              : out   std_logic;                    -- Enable port, active high
    cart_phi2_o            : out   std_logic;
    cart_dotclock_o        : out   std_logic;
    cart_dma_i             : in    std_logic;
    cart_reset_oe_o        : out   std_logic;
    cart_reset_i           : in    std_logic;
    cart_reset_o           : out   std_logic;
    cart_game_oe_o         : out   std_logic;
    cart_game_i            : in    std_logic;
    cart_game_o            : out   std_logic;
    cart_exrom_oe_o        : out   std_logic;
    cart_exrom_i           : in    std_logic;
    cart_exrom_o           : out   std_logic;
    cart_nmi_oe_o          : out   std_logic;
    cart_nmi_i             : in    std_logic;
    cart_nmi_o             : out   std_logic;
    cart_irq_oe_o          : out   std_logic;
    cart_irq_i             : in    std_logic;
    cart_irq_o             : out   std_logic;
    cart_roml_oe_o         : out   std_logic;
    cart_roml_i            : in    std_logic;
    cart_roml_o            : out   std_logic;
    cart_romh_oe_o         : out   std_logic;
    cart_romh_i            : in    std_logic;
    cart_romh_o            : out   std_logic;
    cart_ctrl_oe_o         : out   std_logic;                    -- 0 : tristate (i.e. input), 1 : output
    cart_ba_i              : in    std_logic;
    cart_rw_i              : in    std_logic;
    cart_io1_i             : in    std_logic;
    cart_io2_i             : in    std_logic;
    cart_ba_o              : out   std_logic;
    cart_rw_o              : out   std_logic;
    cart_io1_o             : out   std_logic;
    cart_io2_o             : out   std_logic;
    cart_addr_oe_o         : out   std_logic;                    -- 0 : tristate (i.e. input), 1 : output
    cart_a_i               : in    unsigned(15 downto 0);
    cart_a_o               : out   unsigned(15 downto 0);
    cart_data_oe_o         : out   std_logic;                    -- 0 : tristate (i.e. input), 1 : output
    cart_d_i               : in    unsigned( 7 downto 0);
    cart_d_o               : out   unsigned( 7 downto 0);

    -- RAM Expansion Unit
    avm_waitrequest_i      : in    std_logic;
    avm_write_o            : out   std_logic;
    avm_read_o             : out   std_logic;
    avm_address_o          : out   std_logic_vector(31 downto 0);
    avm_writedata_o        : out   std_logic_vector(15 downto 0);
    avm_byteenable_o       : out   std_logic_vector( 1 downto 0);
    avm_burstcount_o       : out   std_logic_vector( 7 downto 0);
    avm_readdata_i         : in    std_logic_vector(15 downto 0);
    avm_readdatavalid_i    : in    std_logic;

    -- Support for software based cartridges (aka ".CRT" files)
    cartridge_loading_i    : in    std_logic;
    cartridge_id_i         : in    std_logic_vector(15 downto 0);
    cartridge_exrom_i      : in    std_logic_vector( 7 downto 0);
    cartridge_game_i       : in    std_logic_vector( 7 downto 0);
    cartridge_size_i       : in    std_logic_vector(22 downto 0);
    -- the five cartridge_bank_* inputs are not used in main.vhd
    cartridge_bank_laddr_i : in    std_logic_vector(15 downto 0);
    cartridge_bank_size_i  : in    std_logic_vector(15 downto 0);
    cartridge_bank_num_i   : in    std_logic_vector(15 downto 0);
    cartridge_bank_raddr_i : in    std_logic_vector(24 downto 0);
    cartridge_bank_wr_i    : in    std_logic;
    crt_bank_wait_i        : in    std_logic;
    crt_lo_ram_data_i      : in    std_logic_vector(15 downto 0);
    crt_hi_ram_data_i      : in    std_logic_vector(15 downto 0);
    crt_ioe_ram_data_i     : in    std_logic_vector( 7 downto 0);
    crt_iof_ram_data_i     : in    std_logic_vector( 7 downto 0);
    crt_addr_bus_o         : out   unsigned(15 downto 0);
    crt_ioe_we_o           : out   std_logic;
    crt_iof_we_o           : out   std_logic;
    crt_bank_lo_o          : out   std_logic_vector( 6 downto 0);
    crt_bank_hi_o          : out   std_logic_vector( 6 downto 0);
    crt_we_o               : out   std_logic;
    crt_ram_data_i         : in    std_logic_vector( 7 downto 0);

    -- Access custom Kernal: C64's Basic and DOS (in QNICE clock domain via c64_clk_sd_i)
    c64rom_we_i            : in    std_logic;
    c64rom_addr_i          : in    std_logic_vector(13 downto 0);
    c64rom_data_i          : in    std_logic_vector(7 downto 0);
    c64rom_data_o          : out   std_logic_vector(7 downto 0);

    -- Access custom DOS for the simulated C1541 (in QNICE clock domain via c64_clk_sd_i)
    c1541rom_we_i          : in    std_logic;
    c1541rom_addr_i        : in    std_logic_vector(15 downto 0);
    c1541rom_data_i        : in    std_logic_vector(7 downto 0);
    c1541rom_data_o        : out   std_logic_vector(7 downto 0);

    -- Custom RRNET MK3 ROM (in QNICE clock domain via c64_clk_sd_i)
    rrnetmk3_we_i          : in    std_logic;
    rrnetmk3_addr_i        : in    std_logic_vector(12 downto 0);
    rrnetmk3_data_i        : in    std_logic_vector(7 downto 0);
    rrnetmk3_data_o        : out   std_logic_vector(7 downto 0);

    -- Ethernet interface (RR-Net, core clock): a byte moves in a cycle in which valid and ready are '1'.
    -- eth_wrapper.vhd in the framework crosses into the clock of the Ethernet PHY.
    eth_rx_ready_o         : out   std_logic;                     -- RR-Net can take a byte
    eth_rx_valid_i         : in    std_logic;                     -- A received byte is there
    eth_rx_last_i          : in    std_logic;                     -- Last byte of frame
    eth_rx_data_i          : in    std_logic_vector(7 downto 0);  -- Received byte
    eth_tx_ready_i         : in    std_logic;                     -- The TX FIFO can take a byte
    eth_tx_valid_o         : out   std_logic;                     -- Client presents a byte
    eth_tx_last_o          : out   std_logic;                     -- Client marks the last byte
    eth_tx_data_o          : out   std_logic_vector(7 downto 0);  -- Byte to transmit
    eth_rx_cnt_drop_i      : in    std_logic_vector(15 downto 0); -- Number of Rx frames dropped (e.g. FIFO overrun or bad CRC)

    -- Contents of RTC (see user_io.cpp in Main_MiSTer):
    -- Bits  7 -  0 : Seconds    (BCD format, 0x00-0x60)
    -- Bits 15 -  8 : Minutes    (BCD format, 0x00-0x59)
    -- Bits 23 - 16 : Hours      (BCD format, 0x00-0x23)
    -- Bits 31 - 24 : DayOfMonth (BCD format, 0x01-0x31)
    -- Bits 39 - 32 : Month      (BCD format, 0x01-0x12)
    -- Bits 47 - 40 : Year       (BCD format, 0x00-0x99)
    -- Bits 55 - 48 : DayOfWeek  (0x00-0x06)
    -- Bits 63 - 56 : 0x40
    -- Bit       64 : Toggle flag
    rtc_i                  : in    std_logic_vector(64 downto 0)
  );
end entity main;

architecture synthesis of main is

  --------------------------------------------------------------------------------------------------
  -- SIGNAL-FAMILY LEGEND
  --------------------------------------------------------------------------------------------------
  --   core_*            the MiSTer core (fpga64_sid_iec). Decodes are active high: core_roml, core_romh,
  --                     core_ioe (/IO1, $DExx), core_iof (/IO2, $DFxx), core_ba, core_dma. Low active
  --                     lines carry _n: core_irq_n, core_nmi_n, core_exrom_n, core_game_n
  --   cart_*_i/_o/_oe_o the ports to the Expansion Port (level shifters in the board tops).
  --                     cart_*_oe_o = '1' drives the pin, '0' releases it (tristate, sense)
  --   cart_out_*,       cart_out_* goes towards the pin, cart_in_* comes from the pin. _n = low active,
  --   cart_in_*,        _q = registered. Only /ROML, /ROMH, /IO1, /IO2 pass a second register (cart_pin_*):
  --   cart_pin_*          core --> cart_out_X   --(reg)--> cart_out_X_q --> pin
  --                       core --> cart_out_X_n --(reg)--> cart_out_X_n_q --(reg)--> cart_pin_X_n_q --> pin
  --                       pin  --> cart_in_X_q  --(hardware-slot mode only)--> cart_in_X --> core
  --   crt_*             simulated cartridge (.crt): bank cache, cartridge RAM, EXROM/GAME of cartridge.vhd
  --   reu_*             simulated REU: reu_* between reu_inst and the core, sim_reu_* between reu_inst
  --   sim_reu_*, map_*  and reu_mapper, map_* between reu_mapper and avm_cache
  --   c64_iec_*         IEC lines between the C64 core and the simulated drives; iec_* the drives, their
  --   iec_*, hw_iec_*   mount interface and the hardware IEC port; hw_iec_* what that port reads.
  --                     All IEC lines are low active and get ANDed
  --   p1581_*           internal 1581: iec_drive, its controller, the FIFOs and the diagnostic device
  --   c64_ram_*         bus of the core to the C64 RAM; the CPU reads c64_ram_data (cpu_data_in_proc)
  --   vga_*             raw RGB and sync of the VIC-II; feeds HDMI as well as VGA, despite the name
  --
  --   Resets: read RESET SEMANTICS below. Use reset_core_n, never reset_soft_i or reset_hard_i.
  --------------------------------------------------------------------------------------------------

  -- Generic MiSTer C64 signals
  signal   c64_pause     : std_logic;
  signal   c64_drive_led : std_logic_vector(G_VDNUM - 1 downto 0);

  -- Power LEDs of the 1581 engines and their error blink (GitHub issue #257), see drive_led_o
  signal   c64_drive_pwr_led : std_logic_vector(G_VDNUM - 1 downto 0);   -- power LEDs of the 1581 engines
  signal   c64_drive_err_led : std_logic_vector(G_VDNUM - 1 downto 0);   -- their error blink

  -- directly connect the C64's CIA1 to the emulated keyboard matrix within keyboard.vhd
  signal   cia1_pa_in  : std_logic_vector(7 downto 0);
  signal   cia1_pa_out : std_logic_vector(7 downto 0);
  signal   cia1_pb_in  : std_logic_vector(7 downto 0);
  signal   cia1_pb_out : std_logic_vector(7 downto 0);

  -- Bit positions in c64_exp_port_mode_i
  constant C_SIM_CRT   : natural := 0;
  constant C_SIM_REU   : natural := 1;
  subtype R_SIM_RRNET is natural range 3 downto 2;
  constant C_SIM_RRNET_DISABLED     : std_logic_vector(1 downto 0) := "00";
  constant C_SIM_RRNET_NO_MK3       : std_logic_vector(1 downto 0) := "01";
  constant C_SIM_RRNET_STANDARD_MK3 : std_logic_vector(1 downto 0) := "10";
  constant C_SIM_RRNET_CUSTOM_MK3   : std_logic_vector(1 downto 0) := "11";

  -- signals for RAM
  signal   c64_ram_ce   : std_logic;
  signal   c64_ram_we   : std_logic;
  signal   c64_ram_data : unsigned(7 downto 0);

  -- 18-bit SID from C64 : Needs to go through audio processing ported from Verilog to VHDL from MiSTer's c64.sv
  signal   c64_sid_l : std_logic_vector(17 downto 0);
  signal   c64_sid_r : std_logic_vector(17 downto 0);
  signal   alo       : std_logic_vector(15 downto 0);
  signal   aro       : std_logic_vector(15 downto 0);
  signal   mix_l     : signed(15 downto 0);             -- after the Stereo Mix crossfeed (#247)
  signal   mix_r     : signed(15 downto 0);

  -- Master volume (audio_volume_proc): gain = (percent / 100) ^ 1.661 as unsigned Q15 (x"8000" = 1.0), so
  -- that 50% sounds half as loud as 100% (-10 dB). Index 0 = mute, 20 = 100% (bit-transparent).
  -- CORE/vhdl/test/tb_stereo_mix/golden.py checks the values. Details: doc/developers/audio.md
  type     vol_lut_t is array (0 to 20) of unsigned(15 downto 0);
  constant C_VOL_LUT : vol_lut_t := (
     x"0000", x"00E2", x"02CB", x"057B", x"08D6", x"0CCD", x"1154", x"1662",
     x"1BF1", x"21FB", x"287A", x"2F6C", x"36CB", x"3E96", x"46C8", x"4F60",
     x"585C", x"61B8", x"6B73", x"758C", x"8000");

  -- Special keys
  signal   restore_key_n : std_logic;   -- the Restore key is special: it creates a non maskable interrupt (NMI)
  signal   freeze_key_n  : std_logic;   -- low while the configured freezer key (default F9) is held, see kb_sc_freeze_i
  signal   crt_is_freezer : std_logic;  -- the simulated cartridge (.crt) has a freeze button, see cartridge_inst

  -- C64's IEC signals
  signal   c64_iec_clk_out  : std_logic;
  signal   c64_iec_clk_in   : std_logic;
  signal   c64_iec_atn_out  : std_logic;
  signal   c64_iec_data_out : std_logic;
  signal   c64_iec_data_in  : std_logic;

  -- Hardware IEC port
  signal   hw_iec_clk_n_in  : std_logic;
  signal   hw_iec_data_n_in : std_logic;
  signal   hw_iec_srq_n_in  : std_logic;

  -- 2-FF synchronizer for the asynchronous IEC SRQ input (see https://github.com/MJoergen/C64MEGA65/issues/219)
  signal   iec_srq_n_d      : std_logic := '1';
  signal   iec_srq_n_sync   : std_logic := '1';

  -- Simulated IEC drives
  signal   iec_drive_ce : std_logic;              -- chip enable for iec_drive (clock divider, see iec_drive_ce_proc below)
  signal   iec_dce_sum  : integer     := 0;       -- caution: we expect 32-bit integers here and we expect the initialization to 0

  signal   iec_img_mounted  : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   iec_img_readonly : std_logic;
  signal   iec_img_size     : std_logic_vector(31 downto 0);
  signal   iec_img_type     : std_logic_vector( 1 downto 0);

  signal   iec_drives_reset : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   vdrives_mounted  : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   cache_dirty      : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   prevent_reset    : std_logic;

  -- Decode of drive_mode_i, see iec_drv_reset_gen
  signal   drv_mode_if_mounted : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   drv_mode_off        : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   phys_1581_en        : std_logic_vector(G_VDNUM - 1 downto 0);

  -- iec_drive gets phys_1581_en_q, which is all zero for C_PHYS_SWITCH_GAP cycles (about 8 us) after every
  -- change of the drive modes. So the controller of the internal 1581 sees its enable fall at every switch
  -- (this re-arms its disk change latch), and the multiplexer in c1581_multi never moves while a drive
  -- engine looks at the live signals. This holds whatever the order in which the Shell changes the bits.
  constant C_PHYS_SWITCH_GAP   : natural := 255;
  signal   phys_switch_cnt     : natural range 0 to C_PHYS_SWITCH_GAP := 0;
  signal   phys_1581_en_oh     : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   phys_1581_en_d      : std_logic_vector(G_VDNUM - 1 downto 0) := (others => '0');
  signal   phys_1581_en_q      : std_logic_vector(G_VDNUM - 1 downto 0) := (others => '0');

  -- One bit per drive: busy or holding unsaved data, synchronized into the QNICE clock. The Shell reads it
  -- through the diagnostic device before it changes the mode of that drive. Per drive, so that a busy
  -- drive 9 does not block a change of drive 8.
  signal   img_drive_busy   : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   img_busy_sd_m    : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   img_busy_sd_s    : std_logic_vector(G_VDNUM - 1 downto 0);

  -- Reset of the core clock side of the two FIFOs of the internal 1581: the QNICE reset c64_rst_sd_i,
  -- synchronized. Both sides of an asynchronous FIFO must reset from the same event, or their Gray
  -- pointers disagree and the FIFO delivers stale bytes. So never reset a FIFO with reset_core_n: what is
  -- left in it after a C64 reset is drained (read FIFO by fdc1772, write FIFO by the controller).
  -- Details: doc/developers/the-1581-book.md, section "Clock domains and resets"
  signal   p1581_fiforst_m  : std_logic := '1';
  signal   p1581_fiforst_s  : std_logic := '1';

  attribute async_reg : string;
  attribute async_reg of img_busy_sd_m : signal is "true";
  attribute async_reg of img_busy_sd_s : signal is "true";
  attribute async_reg of p1581_fiforst_m : signal is "true";
  attribute async_reg of p1581_fiforst_s : signal is "true";
  signal   cart_soft_reset  : std_logic;

  signal   iec_sd_lba          : vd_vec_array(G_VDNUM - 1 downto 0)(31 downto 0);
  signal   iec_sd_blk_cnt      : vd_vec_array(G_VDNUM - 1 downto 0)( 5 downto 0);
  signal   iec_sd_rd           : vd_std_array(G_VDNUM - 1 downto 0);
  signal   iec_sd_wr           : vd_std_array(G_VDNUM - 1 downto 0);
  signal   iec_sd_ack          : vd_std_array(G_VDNUM - 1 downto 0);
  signal   iec_sd_buf_addr     : std_logic_vector(13 downto 0);
  signal   iec_sd_buf_data_in  : std_logic_vector( 7 downto 0);
  signal   iec_sd_buf_data_out : vd_vec_array(G_VDNUM - 1 downto 0)(7 downto 0);
  signal   iec_sd_buf_wr       : std_logic;

  -- Upstream M2M issue #57: the outputs sd_lba, sd_blk_cnt and sd_buff_din of iec_drive.sv are unpacked
  -- SystemVerilog arrays with an ascending range. Bound to a "downto" VHDL array, Vivado matches the
  -- elements from the left, and each drive gets the requests of the other one. So we bind them to these
  -- ascending signals and copy them element by element (iec_sd_order_gen).
  signal   iec_sd_lba_sv       : vd_vec_array(0 to G_VDNUM - 1)(31 downto 0);
  signal   iec_sd_blk_cnt_sv   : vd_vec_array(0 to G_VDNUM - 1)( 5 downto 0);
  signal   iec_sd_buf_dout_sv  : vd_vec_array(0 to G_VDNUM - 1)( 7 downto 0);
  signal   iec_par_stb_in      : std_logic;
  signal   iec_par_stb_out     : std_logic;
  signal   iec_par_data_in     : std_logic_vector(7 downto 0);
  signal   iec_par_data_out    : std_logic_vector(7 downto 0);

  --------------------------------------------------------------------------------------------------
  -- Internal 1581 (GitHub issues #90 and #244)
  --------------------------------------------------------------------------------------------------
  -- Between iec_drive (SystemVerilog: std_logic_vector), the controller and the FIFOs (unsigned). Each
  -- signal has the type of its driver, so conversions are only needed where a signal is read.
  -- Details: doc/developers/the-1581-book.md,
  --          section "The interface between the WD1772 model and the controller"
  -- iec_drive OUTPUTS -> controller / rdfifo:
  signal   p1581_active        : std_logic;
  signal   p1581_cia_motor_on  : std_logic;
  signal   p1581_cia_side      : std_logic;
  signal   p1581_step_req_tgl  : std_logic;
  signal   p1581_step_outward  : std_logic;
  signal   p1581_rd_req_tgl    : std_logic;
  signal   p1581_rd_op         : std_logic_vector(2 downto 0);
  signal   p1581_rd_track      : std_logic_vector(7 downto 0);
  signal   p1581_rd_side       : std_logic;
  signal   p1581_rd_sector     : std_logic_vector(7 downto 0);
  signal   p1581_rd_cancel_tgl : std_logic;
  signal   p1581_rd_seq        : std_logic_vector(1 downto 0);
  signal   p1581_byte_rd_en    : std_logic;
  -- controller / rdfifo OUTPUTS -> iec_drive:
  signal   p1581_step_ack_tgl  : std_logic;
  signal   p1581_rd_done_tgl   : std_logic;
  signal   p1581_rd_done_seq   : std_logic_vector(1 downto 0);
  signal   p1581_rd_result     : std_logic_vector(4 downto 0);
  signal   p1581_rd_crc_err    : std_logic;
  signal   p1581_rd_rnf        : std_logic;
  signal   p1581_rd_deleted    : std_logic;
  signal   p1581_rd_c          : unsigned(7 downto 0);
  signal   p1581_rd_h          : unsigned(7 downto 0);
  signal   p1581_rd_r          : unsigned(7 downto 0);
  signal   p1581_rd_n          : unsigned(7 downto 0);
  signal   p1581_media_ready   : std_logic;
  signal   p1581_index         : std_logic;
  signal   p1581_track0        : std_logic;
  signal   p1581_wprot         : std_logic;
  signal   p1581_change        : std_logic;
  signal   p1581_motor_on      : std_logic;
  signal   p1581_head_settled  : std_logic;
  -- read-byte FIFO data path:
  signal   p1581_fifo_wr_data  : unsigned(7 downto 0);   -- controller byte_data_o -> rdfifo wr_data_i
  signal   p1581_fifo_wr_en    : std_logic;              -- controller byte_wr_o   -> rdfifo wr_en_i
  signal   p1581_fifo_wr_full  : std_logic;              -- rdfifo wr_full_o        -> controller byte_ovf_i
  signal   p1581_byte_data     : unsigned(7 downto 0);   -- rdfifo rd_data_o        -> iec_drive phys_byte_data
  signal   p1581_byte_empty    : std_logic;              -- rdfifo rd_empty_o       -> iec_drive phys_byte_empty

  -- Event toggles of fdc1772 for the diagnostic device: made on the core clock and synchronized into the
  -- QNICE clock (p1581_dbg_sync_proc). One edge is one event. p1581_dbg_pres_cnt needs no synchronizer:
  -- it is stable around its fin toggle and is taken at the synchronized edge.
  signal   p1581_dbg_lost_tgl      : std_logic;
  signal   p1581_dbg_drain_tgl     : std_logic;
  signal   p1581_dbg_staledone_tgl : std_logic;
  signal   p1581_dbg_busycmd_tgl   : std_logic;
  signal   p1581_dbg_fin_tgl       : std_logic;
  signal   p1581_dbg_pres_cnt      : std_logic_vector(10 downto 0);
  signal   p1581_dbg_lost_sd_m      : std_logic;
  signal   p1581_dbg_lost_sd_s      : std_logic;
  signal   p1581_dbg_drain_sd_m     : std_logic;
  signal   p1581_dbg_drain_sd_s     : std_logic;
  signal   p1581_dbg_staledone_sd_m : std_logic;
  signal   p1581_dbg_staledone_sd_s : std_logic;
  signal   p1581_dbg_busycmd_sd_m   : std_logic;
  signal   p1581_dbg_busycmd_sd_s   : std_logic;
  signal   p1581_dbg_fin_sd_m       : std_logic;
  signal   p1581_dbg_fin_sd_s       : std_logic;
  attribute async_reg of p1581_dbg_lost_sd_m      : signal is "true";
  attribute async_reg of p1581_dbg_lost_sd_s      : signal is "true";
  attribute async_reg of p1581_dbg_drain_sd_m     : signal is "true";
  attribute async_reg of p1581_dbg_drain_sd_s     : signal is "true";
  attribute async_reg of p1581_dbg_staledone_sd_m : signal is "true";
  attribute async_reg of p1581_dbg_staledone_sd_s : signal is "true";
  attribute async_reg of p1581_dbg_busycmd_sd_m   : signal is "true";
  attribute async_reg of p1581_dbg_busycmd_sd_s   : signal is "true";
  attribute async_reg of p1581_dbg_fin_sd_m       : signal is "true";
  attribute async_reg of p1581_dbg_fin_sd_s       : signal is "true";
  -- The same for the three toggles of the write path (GitHub issue #244)
  signal   p1581_dbg_wr_fin_tgl     : std_logic;
  signal   p1581_dbg_wr_wp_tgl      : std_logic;
  signal   p1581_dbg_wr_drop_tgl    : std_logic;
  signal   p1581_dbg_wr_fin_sd_m    : std_logic;
  signal   p1581_dbg_wr_fin_sd_s    : std_logic;
  signal   p1581_dbg_wr_wp_sd_m     : std_logic;
  signal   p1581_dbg_wr_wp_sd_s     : std_logic;
  signal   p1581_dbg_wr_drop_sd_m   : std_logic;
  signal   p1581_dbg_wr_drop_sd_s   : std_logic;
  attribute async_reg of p1581_dbg_wr_fin_sd_m    : signal is "true";
  attribute async_reg of p1581_dbg_wr_fin_sd_s    : signal is "true";
  attribute async_reg of p1581_dbg_wr_wp_sd_m     : signal is "true";
  attribute async_reg of p1581_dbg_wr_wp_sd_s     : signal is "true";
  attribute async_reg of p1581_dbg_wr_drop_sd_m   : signal is "true";
  attribute async_reg of p1581_dbg_wr_drop_sd_s   : signal is "true";

  -- Write path (GitHub issue #244): the request travels on the read request channel (p1581_rd_op = WROP_*),
  -- the bytes cross from the core clock to the controller through physical_1581_wfifo
  signal   p1581_wr_deleted      : std_logic;              -- iec_drive -> controller wr_deleted_i
  signal   p1581_wr_precomp      : std_logic;              -- iec_drive -> controller wr_precomp_i
  signal   p1581_wr_byte_wr      : std_logic;              -- iec_drive -> wfifo wr_en_i   (drive clock)
  signal   p1581_wr_byte_data    : std_logic_vector(7 downto 0);  -- iec_drive -> wfifo wr_data_i
  signal   p1581_wr_fifo_full    : std_logic;              -- wfifo wr_full_o  -> iec_drive (drive clock)
  signal   p1581_wr_fifo_level   : unsigned(2 downto 0);   -- wfifo wr_level_o -> iec_drive (drive clock)
  signal   p1581_wbyte_data      : std_logic_vector(7 downto 0);  -- wfifo rd_data_o  -> controller (50 MHz)
  signal   p1581_wbyte_empty     : std_logic;              -- wfifo rd_empty_o -> controller
  signal   p1581_wbyte_rd        : std_logic;              -- controller wbyte_rd_o -> wfifo rd_en_i + diag
  signal   p1581_wfifo_rd_level  : unsigned(2 downto 0);   -- wfifo rd_level_o -> diag (WR_DRQ_MARGIN)
  signal   p1581_wr_feed         : std_logic;              -- controller -> iec_drive phys_wr_feed
  signal   p1581_wr_lost         : std_logic;              -- controller -> iec_drive phys_wr_lost
  signal   p1581_wr_busy         : std_logic;              -- controller -> iec_drive phys_wr_busy + diag
  signal   p1581_wr_ok           : std_logic;              -- controller -> diag
  signal   p1581_wr_precomp_mode : std_logic_vector(1 downto 0);  -- diag WR_CTRL -> controller
  signal   p1581_dec_tol_off     : std_logic;              -- diag RD_CTRL -> controller -> decoder
  signal   p1581_f_wgate         : std_logic;              -- controller pins -> f_wgate_o / f_wdata_o + diag
  signal   p1581_f_wdata         : std_logic;
  -- write-path diagnostic taps (controller -> diag, both 50 MHz)
  signal   p1581_diag_wr_phase        : std_logic_vector(3 downto 0);
  signal   p1581_diag_wr_session      : std_logic;
  signal   p1581_diag_wr_feed         : std_logic;
  signal   p1581_diag_wr_abort        : std_logic;
  signal   p1581_diag_wr_prec         : std_logic;
  signal   p1581_diag_wr_done         : std_logic;
  signal   p1581_diag_wr_last         : std_logic_vector(7 downto 0);
  signal   p1581_diag_wr_bytes        : unsigned(15 downto 0);
  signal   p1581_diag_wr_first_margin : unsigned(7 downto 0);
  signal   p1581_diag_wr_trk_cyc      : unsigned(31 downto 0);
  signal   p1581_diag_wr_gate         : std_logic;
  signal   p1581_diag_wr_gate_cyc     : unsigned(31 downto 0);
  signal   p1581_diag_wr_underrun     : unsigned(15 downto 0);
  signal   p1581_diag_wr_discard      : unsigned(15 downto 0);
  signal   p1581_diag_wr_precnt       : unsigned(15 downto 0);
  signal   p1581_diag_wr_pushfull     : unsigned(15 downto 0);
  signal   p1581_diag_wr_reason       : std_logic_vector(7 downto 0);
  signal   p1581_diag_wr_reason_acc   : std_logic_vector(7 downto 0);
  signal   p1581_diag_wr_wflags       : std_logic_vector(4 downto 0);

  -- Diagnostic taps of the controller for physical_1581_diag
  signal   p1581_head_cyl        : unsigned(7 downto 0);
  signal   p1581_locked          : std_logic;
  signal   p1581_diag_in_bits    : std_logic_vector(15 downto 0);
  signal   p1581_diag_out_bits   : std_logic_vector(15 downto 0);
  signal   p1581_diag_idx_period : unsigned(31 downto 0);
  signal   p1581_diag_idx_width  : unsigned(31 downto 0);
  signal   p1581_diag_last_gap   : unsigned(15 downto 0);
  signal   p1581_diag_calc_crc   : unsigned(15 downto 0);
  signal   p1581_diag_stored_crc : unsigned(15 downto 0);
  signal   p1581_diag_index_edge : std_logic;
  signal   p1581_diag_index_qual : std_logic;
  signal   p1581_diag_id_valid   : std_logic;
  signal   p1581_diag_id_crc_ok  : std_logic;
  signal   p1581_diag_data_end   : std_logic;
  signal   p1581_diag_data_crc_ok: std_logic;
  signal   p1581_diag_gap_error  : std_logic;
  signal   p1581_diag_rd_phase   : std_logic_vector(3 downto 0);
  signal   p1581_diag_step_phase : std_logic_vector(1 downto 0);
  signal   p1581_diag_head_valid : std_logic;
  signal   p1581_diag_head_dir   : std_logic;
  signal   p1581_diag_rd_req     : std_logic;
  signal   p1581_diag_rd_req_op  : std_logic_vector(2 downto 0);
  signal   p1581_diag_rd_req_trk : unsigned(7 downto 0);
  signal   p1581_diag_rd_req_sec : unsigned(7 downto 0);
  signal   p1581_diag_rd_req_side: std_logic;
  signal   p1581_diag_runt       : std_logic;             -- controller diag_runt_o -> diag runt_i (both 50 MHz)
  signal   p1581_diag_est        : unsigned(11 downto 0); -- adaptive estimate of the half cell, Q8.4
  signal   p1581_diag_a1_candidate : std_logic;
  signal   p1581_diag_a1_reject    : std_logic;
  signal   p1581_diag_a1_train     : std_logic;
  signal   p1581_diag_mark_fe      : std_logic;
  signal   p1581_diag_mark_dam     : std_logic;
  signal   p1581_diag_dam_unarmed  : std_logic;
  signal   p1581_diag_tol_hit      : std_logic;
  signal   p1581_diag_match_id     : std_logic;
  signal   p1581_diag_dam_miss     : std_logic;
  signal   p1581_diag_rd_ahead      : std_logic;          -- a Read Sector was served from the read-ahead buffer (map v9)
  signal   p1581_diag_rd_ahead_drop : std_logic;          -- an adoption was given up, the live path took over (map v9)
  signal   p1581_fifo_level      : unsigned(9 downto 0);  -- rdfifo wr_level_o      -> diag fifo_level_i (both 50 MHz)

  -- Turbo mode "Smart" (GitHub issue #87): turbo_disk_access = '1' while there was IEC clock activity in
  -- the last 0.5 s (turbo_smart_iec_detector_proc). hw_iec_clk_n_in comes straight from the pin, so the
  -- detector has a synchronizer of its own.
  signal   turbo_disk_access : std_logic := '0';
  signal   hw_iec_clk_n_d    : std_logic := '1';
  signal   hw_iec_clk_n_sync : std_logic := '1';
  attribute async_reg of hw_iec_clk_n_d    : signal is "true";
  attribute async_reg of hw_iec_clk_n_sync : signal is "true";

  -- Turbo mode as the core gets it (core_turbo_mode, see fpga64_sid_iec_inst): Smart is masked by
  -- turbo_disk_access, and both modes pause while the EF3 heuristics are busy (turbo_ef3_pause).
  signal   turbo_ef3_pause   : std_logic;
  signal   core_turbo_mode   : std_logic_vector(1 downto 0);

  -- unprocessed video output of the C64 core
  signal   vga_hs    : std_logic;
  signal   vga_vs    : std_logic;
  signal   vga_red   : unsigned(7 downto 0);
  signal   vga_green : unsigned(7 downto 0);
  signal   vga_blue  : unsigned(7 downto 0);

  -- clock enable to derive the C64's pixel clock from the core's main clock : divide by 4
  signal   video_ce : std_logic_vector(1 downto 0);

  -- RESET SEMANTICS
  --
  -- The C64 core implements core specific semantics: A standard reset of the core is a soft reset and
  -- will not interfere with any "reset protections". This also means that a soft reset will start
  -- soft- and hardware cartridges. A hard reset on the other hand does circumvent "reset protections"
  -- and will therefore also exit games which prevent you from exiting them via reset and you can
  -- also exit from simulated cartridges using a hard reset.
  --
  -- When pulsing reset_soft_i from the outside (mega65.vhd), then you need to ensure that this
  -- pulse is at least 32 clock cycles long. Currently (see mega65.vhd) there are two sources that
  -- trigger reset_soft_i: The framework (reset button and the M2M$CSR_RESET bit of the Shell) and
  -- sw_cartridge_wrapper. Both are ensuring that the reset pulse is at least 32 clock cycles long (the
  -- Shell with a delay loop in RESET_CORE). reset_hard_i comes from a long press of the reset button,
  -- from the start of the clocks and from the PRG loader. drive_hard_reset_i is reset_hard_i without the
  -- PRG loader, and only drive_hard_reset_proc reads it.
  --
  -- A reset that is coming from a hardware cartridge via cart_in_reset_n_q (which is low active, R5/R6
  -- only) resets the C64 like reset_soft_i, but it does not restart a simulated cartridge and it is not
  -- sent back to the cartridge (see combined_reset_proc). We can assume that the pulse will be long
  -- enough because cartridges are aware of minimum reset durations. (Example: The EF3 pulses the reset
  -- for 7xphi2, which is way longer than 32 cycles.)
  --
  -- A change between PAL and NTSC soft-resets the C64, too (mode_change_reset_proc). In contrast to the
  -- other soft resets it is not dropped while prevent_reset = '1', but delayed.
  --
  -- CAUTION: NEVER DIRECTLY USE THE INPUT SIGNALS
  --       reset_soft_i and
  --       reset_hard_i
  -- IN MAIN.VHD AS YOU WILL RISK DATA CORRUPTION!
  -- Exceptions are hard_reset_proc, handle_cartridge_triggered_resets_proc and the GEOS RTC
  -- (rtcf83_inst), which "know what they are doing".
  --
  -- The go-to signal for all standard reset situations within main.vhd:
  --       reset_core_n
  -- To prevent data corruption, there is a protected version of reset_soft_i called reset_core_n.
  -- Data corruption can for example occur, when a user presses the reset button while a simulated
  -- disk drive is still writing to the disk image on the SD card. Therefore reset_core_n is
  -- protected by using the signal prevent_reset.
  --
  -- hard_reset_n IS NOT MEANT TO BE USED IN MAIN.VHD
  -- with the exception of cpu_data_in_proc, the reset input of cartridge_inst and the
  -- reset_hard_core_i input of vdrives_inst (a hard reset unmounts all disk images, except the
  -- hard reset of the PRG loader, see drive_hard_reset_proc).
  --
  -- Details: doc/developers/clocks-and-resets.md, section "Soft and hard reset in main.vhd"
  signal   reset_core_n     : std_logic                            := '1';
  signal   reset_core_int_n : std_logic                            := '1';
  signal   hard_reset_n     : std_logic                            := '1';

  constant C_HARD_RST_DELAY : natural                              := 100_000; -- about 3 ms
  signal   hard_rst_counter : natural                              := 0;
  signal   hard_reset_n_d   : std_logic                            := '1';
  signal   cold_start_done  : std_logic                            := '0';
  signal   drive_hard_reset : std_logic                            := '0';

  -- Mode-change reset (GitHub issue #181), see mode_change_reset_proc. C_MODE_RST_LEN must be >= 32 and
  -- cover the clock switch in clk.vhd (below 1 us): 1024 cycles are about 32 us.
  constant C_MODE_RST_LEN   : natural                              := 1024;
  signal   ntsc_d           : std_logic                            := '0';   -- power-on standard is PAL
  signal   mode_rst_pending : std_logic                            := '0';
  signal   mode_rst_counter : natural range 0 to C_MODE_RST_LEN    := 0;
  signal   mode_reset       : std_logic;

  -- Core's simulated expansion port
  signal   core_roml            : std_logic;
  signal   core_romh            : std_logic;
  signal   core_ioe             : std_logic;
  signal   core_iof             : std_logic;
  signal   core_nmi_n           : std_logic;
  signal   core_nmi_ack         : std_logic;
  signal   core_ba              : std_logic;
  signal   core_irq_n           : std_logic;
  signal   core_dma             : std_logic;
  signal   core_exrom_n         : std_logic;
  signal   core_game_n          : std_logic;
  signal   core_umax_romh       : std_logic;
  signal   core_umax_unmapped   : std_logic;
  signal   core_io_rom          : std_logic;
  signal   core_io_ext          : std_logic;
  signal   core_io_data         : unsigned(7 downto 0);
  signal   core_dotclk          : std_logic;
  signal   core_phi2            : std_logic;
  signal   core_phi2_prev       : std_logic;
  signal   core_cpu_deferred    : std_logic;  -- turbo: the pending CPU access waits for the next clean 1 MHz cycle
  signal   cartridge_bank_raddr : std_logic_vector(24 downto 0);

  -- Core's DMA interface (for hardware DMA cartridges and SIMREU)
  signal   core_dma_req   : std_logic;
  signal   core_dma_cycle : std_logic;
  signal   core_dma_addr  : unsigned(15 downto 0);
  signal   core_dma_dout  : unsigned(7 downto 0);
  signal   core_dma_din   : unsigned(7 downto 0);
  signal   core_dma_we    : std_logic;
  signal   core_irq_ext_n : std_logic;

  -- Hardware DMA cartridges and the VIC-II (GitHub issue #259): see the comment above cart_dotclk_shape_proc
  constant C_CART_BA_RECHARGE_TICKS : natural := 4;             -- clk_main_i ticks BA is driven high after a VIC stall
  constant C_CART_DMA_GRACE_RD_CYCLES : natural := 3;           -- BA-low cycles with a grace read; the VIC-II takes the bus in the fourth
  constant C_CART_DMA_SENSE_TICK  : natural := 23;              -- first tick of the R/W sensing (6 ticks after PHI2 rose)
  constant C_CART_DMA_SENSE_TICKS : natural := 2;               -- ... and its length; R/W is in the input register one tick later
  signal   core_dotclk_d1       : std_logic := '0';             -- dot clock pulse delay line, see cart_dotclk_shape_proc
  signal   core_dotclk_d2       : std_logic := '0';
  signal   core_dotclk_d3       : std_logic := '0';
  signal   cart_dotclk_q        : std_logic := '0';             -- 50 % duty cycle dot clock for the Expansion Port
  signal   core_ba_q            : std_logic := '1';             -- core_ba one tick ago (edge detection)
  signal   core_dma_cycle_q     : std_logic := '0';             -- core_dma_cycle one tick ago (edge detection)
  signal   core_dma_last_we     : std_logic := '0';             -- last served hardware DMA cycle was a write
  signal   core_dma_last_valid  : std_logic := '0';             -- ... and there was such a cycle since /DMA was asserted
  signal   core_dma_last_addr_p1: unsigned(15 downto 0) := (others => '0'); -- address of that cycle plus one (registered: keeps the adder off the write-enable path)
  signal   core_dma_prev_we     : std_logic := '0';             -- direction of the served cycle before the last one
  signal   core_dma_prev_valid  : std_logic := '0';
  signal   core_dma_grace_armed : std_logic := '0';             -- a served access arms the grace cycles (not a swap's read)
  signal   core_dma_grace       : std_logic := '0';             -- BA-low cycle(s) after a served access: keep serving the cartridge
  signal   core_dma_grace_rd    : std_logic := '0';             -- ... as C_CART_DMA_GRACE_RD_CYCLES reads (stash, verify, swap) instead of one write (fetch)
  signal   core_dma_grace_cnt   : natural range 0 to C_CART_DMA_GRACE_RD_CYCLES - 1 := 0; -- grace cycles served so far
  signal   core_dma_grace_sw    : std_logic := '0';             -- the grace follows a write that followed a read (a swap)
  signal   core_dma_sense_cyc   : std_logic := '0';             -- second grace cycle after a swap's write: the cartridge holds its read or writes, R/W is sensed
  signal   core_dma_sense_rel   : std_logic := '0';             -- ... the BA/R/W transceiver is released right now (C_CART_DMA_SENSE_TICKS)
  signal   core_dma_sense_dec   : std_logic := '0';             -- ... R/W is known: the transceiver is driven again, R/W at the level that was read
  signal   core_dma_sense_wr    : std_logic := '0';             -- ... the cartridge was found writing (the grace ends with this cycle)
  signal   core_dma_sense_rd    : std_logic := '0';             -- ... the cartridge was found reading: the held read gets its data
  signal   cart_ba_recharge     : std_logic := '0';             -- BA was driven low and must be driven high again
  signal   cart_ba_drive_high   : std_logic := '0';             -- drive BA high right now (C_CART_BA_RECHARGE_TICKS)
  signal   cart_ba_recharge_cnt : natural range 0 to C_CART_BA_RECHARGE_TICKS - 1 := 0;
  signal   cart_phi_low_cnt     : natural range 0 to 31 := 0;   -- ticks since the last PHI2 falling edge (saturating)
  signal   cart_phi2_q          : std_logic := '0';             -- core_phi2 one tick ago (edge detection; core_phi2_prev is R3/R4 only)

  -- Cart-port output registration: see comment block at cart_output_pipeline_proc below
  signal   cart_out_a        : unsigned(15 downto 0); -- combinational, includes Ultimax override
  signal   cart_out_a_q      : unsigned(15 downto 0) := (others => '0'); -- initial values: quiet port
  signal   cart_out_roml_n_q : std_logic := '1';
  signal   cart_out_romh_n_q : std_logic := '1';
  signal   cart_out_io1_n_q  : std_logic := '1';
  signal   cart_out_io2_n_q  : std_logic := '1';
  signal   cart_out_rw_q     : std_logic := '1';
  signal   cart_pin_roml_n_q : std_logic := '1';      -- the four selects as they go to the pins: asserted one tick
  signal   cart_pin_romh_n_q : std_logic := '1';      -- after their registered decode cart_out_*_n_q, released with
  signal   cart_pin_io1_n_q  : std_logic := '1';      -- it (see comment block at cart_output_pipeline_proc)
  signal   cart_pin_io2_n_q  : std_logic := '1';
  signal   cart_out_d_q      : unsigned( 7 downto 0); -- held copy of the C64's outgoing write byte
  signal   cart_out_sel      : std_logic;             -- combinational: any cart-window access decoded RIGHT NOW
  signal   cart_out_sel_q    : std_logic;             -- registered:    any cart-window access still showing at the pin
  signal   exp_port_we       : std_logic;             -- C64 write enable as the expansion port sees it, see below
  signal   cart_quiet        : std_logic := '1';      -- the core's sampled reset: quiet port (cart_quiet_proc)
  signal   cart_quiet_q      : std_logic := '1';      -- cart_quiet one tick later, in phase with the pins

  -- Cart-port input registration: see comment block at cart_input_pipeline_proc below
  signal   cart_in_dma_n_q   : std_logic;
  signal   cart_in_reset_n_q : std_logic;
  signal   cart_in_game_n_q  : std_logic;
  signal   cart_in_exrom_n_q : std_logic;
  signal   cart_in_nmi_n_q   : std_logic;
  signal   cart_in_irq_n_q   : std_logic;
  signal   cart_in_roml_n_q  : std_logic;
  signal   cart_in_romh_n_q  : std_logic;
  signal   cart_in_ba_q      : std_logic;
  signal   cart_in_rw_q      : std_logic;
  signal   cart_in_io1_n_q   : std_logic;
  signal   cart_in_io2_n_q   : std_logic;
  signal   cart_in_a_q       : unsigned(15 downto 0);
  signal   cart_in_d_q       : unsigned( 7 downto 0);

  -- Hardware Expansion Port (aka Cartridge Port)
  signal   cart_out_roml_n : std_logic;
  signal   cart_out_romh_n : std_logic;
  signal   cart_out_io1_n  : std_logic;
  signal   cart_out_io2_n  : std_logic;
  signal   cart_in_nmi_n   : std_logic;
  signal   cart_in_irq_n   : std_logic;
  signal   cart_in_dma_n   : std_logic;
  signal   cart_in_exrom_n : std_logic;
  signal   cart_in_game_n  : std_logic;
  signal   cart_in_data    : unsigned(7 downto 0);

  -- Hardware Expansion Port: Handle specifics of certain cartridges
  constant C_EF3_RESET_LEN    : natural                            := 7;       -- measured in phi2 cycles
  signal   cart_reset_counter : natural range 0 to C_EF3_RESET_LEN := 0;
  signal   cart_res_flckr_ign : natural range 0 to 2;                          -- avoid a short cart_reset_o after cart_reset_counter reached zero
  signal   cart_is_an_ef3     : std_logic;
  signal   cart_heur_busy     : std_logic;                                     -- EF3 detection in progress

  -- RAM Expansion Unit (REU)
  signal   reu_cfg       : std_logic_vector(1 downto 0);
  signal   reu_dma_req   : std_logic;
  signal   reu_dma_cycle : std_logic;
  signal   reu_dma_addr  : std_logic_vector(15 downto 0);
  signal   reu_dma_dout  : std_logic_vector( 7 downto 0);
  signal   reu_dma_din   : unsigned(7 downto 0);
  signal   reu_dma_we    : std_logic;
  signal   reu_irq       : std_logic;
  signal   reu_iof       : std_logic;
  signal   reu_oe        : std_logic;
  signal   reu_dout      : unsigned(7 downto 0);

  -- SIM_RRNET
  signal   rrnet_ioe                  : std_logic;
  signal   rrnet_dout                 : std_logic_vector(7 downto 0);
  signal   rrnet_mk3_enabled          : std_logic;
  signal   rrnet_mk3_standard_rd_data : std_logic_vector(7 downto 0);
  signal   rrnet_mk3_custom_rd_data   : std_logic_vector(7 downto 0);

  -- Signals from the cartridge.vhd module (software defined cartridges)
  signal   crt_io_rom     : std_logic;
  signal   crt_io_ext     : std_logic;
  signal   crt_io_data    : std_logic_vector(7 downto 0);
  signal   crt_exrom      : std_logic;
  signal   crt_game       : std_logic;
  signal   crt_roml_we    : std_logic;
  signal   crt_nmi        : std_logic;
  signal   crt_ioe_wr_ena : std_logic;
  signal   crt_iof_wr_ena : std_logic;
  signal   crt_ar_ram     : std_logic;   -- Action Replay: the RAM of the cartridge is switched on, see cartridge_inst
  signal   crt_addr_roml  : std_logic;   -- the address bus is in $8000-$9FFF, whatever the PLA selects there

  -- RAM Expansion Unit
  signal   sim_ext_cycle : std_logic;
  signal   sim_reu_cycle : std_logic;
  signal   sim_reu_addr  : std_logic_vector(24 downto 0);
  signal   sim_reu_dout  : std_logic_vector( 7 downto 0);
  signal   sim_reu_din   : std_logic_vector( 7 downto 0);
  signal   sim_reu_we    : std_logic;
  signal   sim_reu_cs    : std_logic;

  signal   map_write         : std_logic;
  signal   map_read          : std_logic;
  signal   map_address       : std_logic_vector(31 downto 0);
  signal   map_writedata     : std_logic_vector(15 downto 0);
  signal   map_byteenable    : std_logic_vector( 1 downto 0);
  signal   map_burstcount    : std_logic_vector( 7 downto 0);
  signal   map_readdata      : std_logic_vector(15 downto 0);
  signal   map_readdatavalid : std_logic;
  signal   map_waitrequest   : std_logic;

  signal   cass_write : std_logic;
  signal   cass_motor : std_logic;
  signal   cass_rtc   : std_logic;
  signal   cass_sense : std_logic;
  signal   rtcf83_sda : std_logic;

  -- Verilog file from MiSTer core
  component reu is
    port (
      clk       : in    std_logic;
      reset     : in    std_logic;
      cfg       : in    std_logic_vector(1 downto 0);
      -- Connect to the DMA controller of the C64
      dma_req   : out   std_logic;
      dma_cycle : in    std_logic;
      dma_addr  : out   std_logic_vector(15 downto 0);
      dma_dout  : out   std_logic_vector( 7 downto 0);
      dma_din   : in    std_logic_vector( 7 downto 0);
      dma_we    : out   std_logic;
      -- Connect to the HyperRAM
      ram_cycle : in    std_logic;
      ram_addr  : out   std_logic_vector(24 downto 0);
      ram_dout  : out   std_logic_vector( 7 downto 0);
      ram_din   : in    std_logic_vector( 7 downto 0);
      ram_we    : out   std_logic;
      ram_cs    : out   std_logic;
      -- CPU register interface to the REU controller
      cpu_addr  : in    unsigned(15 downto 0);
      cpu_dout  : in    unsigned( 7 downto 0);
      cpu_din   : out   unsigned( 7 downto 0);
      cpu_we    : in    std_logic;
      cpu_cs    : in    std_logic;
      irq       : out   std_logic
    );
  end component reu;

  component rtcf83 is
    generic (
      CLOCK_RATE : integer;
      HAS_RAM    : integer
    );
    port (
      clk   : in    std_logic;
      ce    : in    std_logic;
      reset : in    std_logic;
      rtc   : in    std_logic_vector(64 downto 0);
      scl_i : in    std_logic;
      sda_i : in    std_logic;
      sda_o : out   std_logic
    );
  end component rtcf83;

  -- Convert boolean to std_logic (active high)
  pure function to_sl(arg : boolean) return std_logic is
  begin
    if arg then
      return '1';
    else
      return '0';
    end if;
  end function to_sl;

begin

  -- prevent data corruption by not allowing a soft reset to happen while the cache is still dirty
  -- since we can have more than one cache that might be dirty, we convert the std_logic_vector of length G_VDNUM
  -- into an unsigned and check for zero
  prevent_reset     <= '0' when unsigned(cache_dirty) = 0 else '1';
  prevent_reset_o   <= prevent_reset;
  -- the mode-change reset re-initializes the simulated cartridge like any OSM-driven soft reset
  cart_soft_reset   <= (cart_soft_reset_i or mode_reset) and not prevent_reset;
  cart_soft_reset_o <= cart_soft_reset;

  -- the color of the drive led is green normally, but it turns yellow
  -- when the cache is dirty and/or currently being flushed
  drive_led_col_o <= x"00FF00" when unsigned(cache_dirty) = 0 else
                     x"FFFF00";

  -- the drive led is on if a drive is active (the 1541's LED, the 1581's activity LED or its WD1772 being
  -- busy), in the lit phases of the error blink of a 1581 (a 1541 blinks its own LED), or if the cache is
  -- dirty and/or currently being flushed to the SD card
  drive_led_o     <= ((or c64_drive_led) or (or c64_drive_err_led)) when unsigned(cache_dirty) = 0 else
                     '1';

  drive_err_led_gen : for i in 0 to G_VDNUM - 1 generate

    c1581_error_led_inst : entity work.c1581_error_led
      port map (
        clk_i     => clk_main_i,
        pwr_led_i => c64_drive_pwr_led(i),
        blink_o   => c64_drive_err_led(i)
      ); -- c1581_error_led_inst

  end generate drive_err_led_gen;

  -- "This drive is busy or holds unsaved data", one bit per drive. The Shell reads it before it changes the
  -- mode of the drive. While a drive is the internal 1581, its LED shows the mechanism, which the Shell
  -- checks with another word of the diagnostic device, so the LED is masked then. The error blink is not
  -- part of it: a drive that only reports an error is idle, and its mode change must not be refused.
  -- Details: doc/developers/drives.md, section "Switching a drive to the internal 1581"
  img_drive_busy <= (c64_drive_led and not phys_1581_en) or cache_dirty;

  img_busy_sync_proc : process (c64_clk_sd_i)
  begin
    if rising_edge(c64_clk_sd_i) then
      img_busy_sd_m <= img_drive_busy;
      img_busy_sd_s <= img_busy_sd_m;
    end if;
  end process img_busy_sync_proc;

  -- FIFO reset of the internal 1581 (see p1581_fiforst_m)
  p1581_fiforst_sync_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      p1581_fiforst_m <= c64_rst_sd_i;
      p1581_fiforst_s <= p1581_fiforst_m;
    end if;
  end process p1581_fiforst_sync_proc;

  -- Synchronizers for the event toggles of fdc1772 (see p1581_dbg_lost_tgl); the diagnostic device
  -- detects the edges and counts them
  p1581_dbg_sync_proc : process (c64_clk_sd_i)
  begin
    if rising_edge(c64_clk_sd_i) then
      p1581_dbg_lost_sd_m      <= p1581_dbg_lost_tgl;
      p1581_dbg_lost_sd_s      <= p1581_dbg_lost_sd_m;
      p1581_dbg_drain_sd_m     <= p1581_dbg_drain_tgl;
      p1581_dbg_drain_sd_s     <= p1581_dbg_drain_sd_m;
      p1581_dbg_staledone_sd_m <= p1581_dbg_staledone_tgl;
      p1581_dbg_staledone_sd_s <= p1581_dbg_staledone_sd_m;
      p1581_dbg_busycmd_sd_m   <= p1581_dbg_busycmd_tgl;
      p1581_dbg_busycmd_sd_s   <= p1581_dbg_busycmd_sd_m;
      p1581_dbg_fin_sd_m       <= p1581_dbg_fin_tgl;
      p1581_dbg_fin_sd_s       <= p1581_dbg_fin_sd_m;
      p1581_dbg_wr_fin_sd_m    <= p1581_dbg_wr_fin_tgl;
      p1581_dbg_wr_fin_sd_s    <= p1581_dbg_wr_fin_sd_m;
      p1581_dbg_wr_wp_sd_m     <= p1581_dbg_wr_wp_tgl;
      p1581_dbg_wr_wp_sd_s     <= p1581_dbg_wr_wp_sd_m;
      p1581_dbg_wr_drop_sd_m   <= p1581_dbg_wr_drop_tgl;
      p1581_dbg_wr_drop_sd_s   <= p1581_dbg_wr_drop_sd_m;
    end if;
  end process p1581_dbg_sync_proc;

  --------------------------------------------------------------------------------------------------
  -- Hard reset
  --------------------------------------------------------------------------------------------------

  hard_reset_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      -- mode_reset is a soft reset like reset_soft_i: it never touches hard_reset_n
      if reset_soft_i = '1' or reset_hard_i = '1' or cart_reset_counter /= 0 or mode_reset = '1' then
        -- Due to sw_cartridge_wrapper's logic, reset_soft_i stays high longer than reset_hard_i.
        -- We need to make sure that this is not interfering with hard_reset_n
        if reset_hard_i = '1' then
          hard_rst_counter <= C_HARD_RST_DELAY;
          hard_reset_n     <= '0';
        end if;

        -- reset_core_n is low-active, so prevent_reset = 0 means execute reset
        -- but a hard reset can override
        reset_core_int_n <= prevent_reset and (not reset_hard_i);
      else
        -- The idea of the hard reset is, that while reset_core_n is back at '1' and therefore the core is
        -- running (not being reset any more), hard_reset_n stays low for C_HARD_RST_DELAY clock cycles.
        -- Reason: We need to give the KERNAL time to execute the routine $FD02 where it checks for the
        -- cartridge signature "CBM80" at $8004. In case hard_reset_n = '0' during these tests (i.e. hard
        -- reset active) we will return zero instead of "CBM80" and therefore perform a hard reset.
        reset_core_int_n <= '1';
        if hard_rst_counter = 0 then
          hard_reset_n <= '1';
        else
          hard_rst_counter <= hard_rst_counter - 1;
        end if;
      end if;
    end if;
  end process hard_reset_proc;

  -- A hard reset unmounts all disk images, also those of a drive whose "Unmount on reset" is off. Loading
  -- a .prg is a hard reset, too, but for the drives it shall be an ordinary reset, so that "Unmount on
  -- reset" decides (GitHub issue #275). hard_reset_n does not tell where a hard reset comes from, so we
  -- remember here if drive_hard_reset_i took part in it. For such a hard reset, reset_hard_core_i of
  -- vdrives_inst equals "not hard_reset_n" in every clock cycle.
  -- Details: doc/developers/drives.md, section "Drive modes and resets"
  drive_hard_reset_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      if drive_hard_reset_i = '1' then
        drive_hard_reset <= '1';
      elsif hard_reset_n = '1' then
        drive_hard_reset <= '0';
      end if;
    end if;
  end process drive_hard_reset_proc;

  -- Mode-change reset: soft-reset the C64 once per change of c64_ntsc_i, so that the KERNAL re-detects
  -- PAL/NTSC. MiSTer resets while its PLL relocks; our four MMCMs never stop, so we make the reset here.
  -- In contrast to the other soft resets it is not dropped while prevent_reset = '1' (a virtual drive
  -- writes back) but waits. A pulse that prevent_reset cuts short is repeated in full afterwards.
  -- c64_ntsc_i is a registered OSM bit, so no synchronizer is needed. ntsc_d starts as PAL, which makes
  -- the restore of a saved NTSC setting after power-on an ordinary mode change.
  -- Details: doc/developers/clocks-and-resets.md, section "Switching between PAL and NTSC"
  mode_change_reset_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      ntsc_d <= c64_ntsc_i;
      if ntsc_d /= c64_ntsc_i then
        mode_rst_pending <= '1';
      end if;

      if mode_rst_counter /= 0 then
        if prevent_reset = '1' then
          -- a write-back started inside the pulse: abort it and retry afterwards
          mode_rst_counter <= 0;
          mode_rst_pending <= '1';
        else
          mode_rst_counter <= mode_rst_counter - 1;
        end if;
      elsif mode_rst_pending = '1' and prevent_reset = '0' then
        mode_rst_counter <= C_MODE_RST_LEN;
        mode_rst_pending <= '0';
      end if;
    end if;
  end process mode_change_reset_proc;

  mode_reset <= '1' when mode_rst_counter /= 0 else '0';

  -- Combined reset signal to be used throughout main.vhd: reset triggered by the MEGA65's reset button (reset_core_int_n)
  -- and reset triggered by an external cartridge.
  combined_reset_proc : process (all)
  begin
    reset_core_n <= '1';

    -- cart_in_reset_n_q becomes cart_reset_o as soon as cart_reset_oe_o = '1', and the latter one becomes '1' as soon
    -- as reset_core_int_n = '0' so we need to ignore cart_in_reset_n_q in this case
    if reset_core_int_n = '0' then
      reset_core_n <= '0';
    elsif cart_in_reset_n_q = '0' and prevent_reset = '0' then
      reset_core_n <= '0';
    end if;
  end process combined_reset_proc;

  -- To make sure that cartridges in the Expansion Port start properly, we must not do a hard reset and mask the $8000 memory area,
  -- when the core is launched for the first time (cold start).
  handle_cold_start_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      hard_reset_n_d <= hard_reset_n;
      -- detect the rising edge of hard_reset_n_d
      if hard_reset_n = '1' and hard_reset_n_d = '0' and cold_start_done = '0' then
        cold_start_done <= '1';
      end if;
    end if;
  end process handle_cold_start_proc;

  --------------------------------------------------------------------------------------------------
  -- Access to C64's RAM and hardware/simulated cartridge ROM
  --------------------------------------------------------------------------------------------------

  cpu_data_in_proc : process (all)
  begin
    c64_ram_data <= x"00";

    -- We are emulating what is written here: https://www.c64-wiki.com/wiki/Reset_Button
    -- and avoid that the KERNAL ever sees the CBM80 signature during a hard reset.
    -- But we cannot do it like on real hardware using the exrom signal because the
    -- MiSTer core is not supporting this.
    if hard_reset_n = '0' and c64_ram_addr_o(15 downto 12) = x"8" and cold_start_done = '1' then
      c64_ram_data <= x"00";

    -- Access the MK3 ROM
    elsif c64_exp_port_mode_i(R_SIM_RRNET) = C_SIM_RRNET_STANDARD_MK3 and cart_out_roml_n = '0' and rrnet_mk3_enabled = '1' then
      c64_ram_data <= unsigned(rrnet_mk3_standard_rd_data);

    elsif c64_exp_port_mode_i(R_SIM_RRNET) = C_SIM_RRNET_CUSTOM_MK3 and cart_out_roml_n = '0' and rrnet_mk3_enabled = '1' then
      c64_ram_data <= unsigned(rrnet_mk3_custom_rd_data);

    -- Access the hardware cartridge
    elsif c64_exp_port_mode_i(C_SIM_CRT) = '0' and (cart_out_roml_n = '0' or cart_out_romh_n = '0' or core_umax_unmapped = '1') then
      c64_ram_data <= cart_in_data;

    -- Access the simulated cartridge
    elsif c64_exp_port_mode_i(C_SIM_CRT) = '1' and (cart_out_roml_n = '0' or cart_out_romh_n = '0' or core_ioe = '1' or core_iof = '1') then
      c64_ram_data <= unsigned(crt_ram_data_i)                 when cart_out_roml_n = '0' and crt_roml_we       = '1'                           else
                      unsigned(crt_ram_data_i)                 when core_iof        = '1' and crt_ar_ram        = '1'                           else
                      unsigned(crt_lo_ram_data_i(15 downto 8)) when cart_out_roml_n = '0' and crt_addr_bus_o(0) = '1'                           else
                      unsigned(crt_lo_ram_data_i( 7 downto 0)) when cart_out_roml_n = '0' and crt_addr_bus_o(0) = '0'                           else
                      unsigned(crt_hi_ram_data_i(15 downto 8)) when cart_out_romh_n = '0' and crt_addr_bus_o(0) = '1'                           else
                      unsigned(crt_hi_ram_data_i( 7 downto 0)) when cart_out_romh_n = '0' and crt_addr_bus_o(0) = '0'                           else
                      unsigned(crt_lo_ram_data_i(15 downto 8)) when core_ioe        = '1' and crt_addr_bus_o(0) = '1' and  crt_ioe_wr_ena = '0' else
                      unsigned(crt_lo_ram_data_i( 7 downto 0)) when core_ioe        = '1' and crt_addr_bus_o(0) = '0' and  crt_ioe_wr_ena = '0' else
                      unsigned(crt_lo_ram_data_i(15 downto 8)) when core_iof        = '1' and crt_addr_bus_o(0) = '1' and  crt_iof_wr_ena = '0' else
                      unsigned(crt_lo_ram_data_i( 7 downto 0)) when core_iof        = '1' and crt_addr_bus_o(0) = '0' and  crt_iof_wr_ena = '0' else
                      unsigned(crt_ioe_ram_data_i)             when core_ioe        = '1'                             and  crt_ioe_wr_ena = '1' else
                      unsigned(crt_iof_ram_data_i)             when core_iof        = '1'                             and  crt_iof_wr_ena = '1' else
                      x"EE";

    -- Standard access to the C64's RAM
    else
      c64_ram_data <= c64_ram_data_i;
    end if;
  end process cpu_data_in_proc;

  -- RAM write enable also needs to check for chip enable
  c64_ram_we_o <= c64_ram_ce and c64_ram_we;

  --------------------------------------------------------------------------------------------------
  -- MiSTer Commodore 64 core / main machine
  --------------------------------------------------------------------------------------------------

  -- Turbo mode (GitHub issue #87): like in MiSTer's c64.sv, Smart pauses while the disk is busy
  -- (turbo_disk_access). Both modes pause while the EF3 detection runs (turbo_ef3_pause).
  core_turbo_mode(0) <= c64_turbo_mode_i(0) and not turbo_ef3_pause;
  core_turbo_mode(1) <= c64_turbo_mode_i(1) and not turbo_disk_access and not turbo_ef3_pause;

  fpga64_sid_iec_inst : entity work.fpga64_sid_iec
    port map (
      clk32         => clk_main_i,
      clk32_speed   => clk_main_speed_i,
      reset_n       => reset_core_n,

      -- Select C64's ROM: 0=Custom, 1=Standard, 2=GS, 3=Japan
      bios          => c64_rom_i,

      pause         => pause_i,
      pause_out     => c64_pause,          -- unused

      -- keyboard interface: directly connect the CIA1
      cia1_pa_i     => cia1_pa_in,
      cia1_pa_o     => cia1_pa_out,
      cia1_pb_i     => cia1_pb_in,
      cia1_pb_o     => cia1_pb_out,

      -- external memory
      ramaddr       => c64_ram_addr_o,     -- output
      ramdin        => c64_ram_data,       -- input
      ramdout       => c64_ram_data_o,     -- output
      ramce         => c64_ram_ce,         -- output
      ramwe         => c64_ram_we,         -- output

      io_cycle      => open,
      ext_cycle     => sim_ext_cycle,
      refresh       => open,

      cia_mode      => c64_cia_ver_i,      -- 0 - 6526 "old", 1 - 8521 "new"

      -- Turbo Mode (issue #87): bit 0 = C128, bit 1 = Smart, see core_turbo_mode above
      turbo_mode    => core_turbo_mode,
      turbo_speed   => c64_turbo_speed_i,
      sim_crt_i     => c64_exp_port_mode_i(C_SIM_CRT), -- turbo mode for SIMCRTs and protection for hardware cartridges

      -- VGA/SCART interface
      -- PAL: 6569, 63 cycles x 312 lines. NTSC: 6567R8, 65 cycles x 263 lines. video_sync_inst shortens
      -- the wide hsync pulse of the VIC-II.
      ntscmode      => c64_ntsc_i,
      hsync         => vga_hs,
      vsync         => vga_vs,
      r             => vga_red,
      g             => vga_green,
      b             => vga_blue,

      -- cartridge port
      game          => core_game_n,        -- input: low active
      exrom         => core_exrom_n,       -- input: low active
      io_rom        => core_io_rom,        -- input
      io_ext        => core_io_ext,        -- input
      io_data       => core_io_data,       -- input
      irq_n         => core_irq_n,         -- input: low active
      nmi_n         => core_nmi_n,         -- input: low active, includes the Restore key
      nmi_ack       => core_nmi_ack,       -- output
      ba            => core_ba,            -- output
      roml          => core_roml,          -- output: CPU access to 0x8000-0x9FFF
      romh          => core_romh,          -- output: CPU access to 0xA000-0xBFFF or 0xE000-0xFFFF (ultimax)
      umaxromh      => core_umax_romh,     -- output
      umaxnomap     => core_umax_unmapped, -- output
      ioe           => core_ioe,           -- output: aka IO1. CPU access to 0xDExx
      iof           => core_iof,           -- output: aka IO2. CPU access to 0xDFxx
      dotclk        => core_dotclk,        -- output
      phi2          => core_phi2,          -- output
      cpu_deferred  => core_cpu_deferred,  -- output: turbo, the pending CPU access waits for a clean 1 MHz cycle

      -- dma access
      dma_req       => core_dma_req,       -- input
      dma_cycle     => core_dma_cycle,     -- output
      dma_addr      => core_dma_addr,      -- input
      dma_dout      => core_dma_dout,      -- input
      dma_din       => core_dma_din,       -- output
      dma_we        => core_dma_we,        -- input
      dma_grace     => core_dma_grace,     -- input, issue #259
      irq_ext_n     => core_irq_ext_n,     -- input

      -- paddle interface
      pot1          => pot1_x_i,
      pot2          => pot1_y_i,
      pot3          => pot2_x_i,
      pot4          => pot2_y_i,

      -- SID
      audio_l       => c64_sid_l,
      audio_r       => c64_sid_r,
      sid_filter    => "11",               -- filter enable = true for both SIDs, low bit = left SID
      sid_ver       => c64_sid_ver_i,      -- SID version, 0=6581, 1=8580, low bit = left SID
      sid_mode      => c64_sid_port_i,     -- Right SID Port: 0=same as left, 1=DE00, 2=D420, 3=D500, 4=DF00
      sid_cfg       => "0000",             -- filter type: 0=Default, 1=Custom 1, 2=Custom 2, 3=Custom 3, lower two bits = left SID

      -- mechanism for loading custom SID filters: not supported, yet
      sid_ld_clk    => '0',
      sid_ld_addr   => "000000000000",
      sid_ld_data   => x"0000",
      sid_ld_wr     => '0',

      -- User Port: Unused inputs need to be high
      pb_i          => x"FF",
      pb_o          => open,
      pa2_i         => '1',
      pa2_o         => open,
      pc2_n_o       => open,
      flag2_n_i     => '1',
      sp2_i         => '1',
      sp2_o         => open,
      sp1_i         => '1',
      sp1_o         => open,
      cnt2_i        => '1',
      cnt2_o        => open,
      cnt1_i        => '1',
      cnt1_o        => open,

      -- IEC
      iec_clk_i     => c64_iec_clk_in and hw_iec_clk_n_in,
      iec_clk_o     => c64_iec_clk_out,
      iec_atn_o     => c64_iec_atn_out,
      iec_data_i    => c64_iec_data_in and hw_iec_data_n_in,
      iec_data_o    => c64_iec_data_out,

      -- Cassette drive
      cass_write    => cass_write,         -- output
      cass_motor    => cass_motor,         -- output

      -- the GEOS real-time clock answers here while it is switched on (see rtcf83_inst)
      cass_sense    => cass_sense,        -- input

      -- On a real C64 the cassette read line and the IEC SRQ line share one trace to the /FLAG pin of
      -- CIA 1. We have no datasette, so this is SRQ of the hardware IEC port (GitHub issue #219).
      cass_read     => hw_iec_srq_n_in and '1',

      -- Access custom Kernal: C64's Basic and DOS
      c64rom_clk_i  => c64_clk_sd_i,
      c64rom_we_i   => c64rom_we_i,
      c64rom_addr_i => c64rom_addr_i,
      c64rom_data_i => c64rom_data_i,
      c64rom_data_o => c64rom_data_o
    ); -- fpga64_sid_iec_inst

  --------------------------------------------------------------------------------------------------
  -- Expansion Port (aka Cartridge Port) handling:
  --    * MEGA65's hardware expansion port
  --    * Simulated 1750 REU 512KB
  --    * Simulated cartridge using data from .crt file
  --------------------------------------------------------------------------------------------------

  -- Combinational pre-register address (includes Ultimax A14/A15 override).
  -- According to "The PLA Dissected", A12-A15 are pulled up by RP4 whenever the
  -- VIC-II has the bus, so they appear as %1111 to the cart in Ultimax mode.
  cart_out_a <= "11" & c64_ram_addr_o(13 downto 0) when core_umax_romh = '1'
                else c64_ram_addr_o;

  -- Is the current access for the cartridge? The live decode cart_out_sel is one tick ahead of the address
  -- pins, the registered cart_out_sel_q is in phase with them. The data direction uses both: the live
  -- one opens the window early, the registered one keeps it open until the pins change again.
  cart_out_sel <= '1' when cart_out_roml_n   = '0' or cart_out_romh_n   = '0' or
                            cart_out_io1_n    = '0' or cart_out_io2_n    = '0' or
                            core_umax_unmapped   = '1' else '0';

  -- Turbo mode (GitHub issue #87): an access to the port waits for a clean 1 MHz cycle, and
  -- core_cpu_deferred is '1' while it waits. The core gates the selects of a waiting access, but the
  -- Ultimax unmapped area and the $FF00 trigger of a hardware REU have none, and a cartridge would see a
  -- waiting write twice. So the port and the simulated REU use exp_port_we: a waiting write is a read
  -- until it runs. With turbo off exp_port_we equals c64_ram_we.
  -- Details: doc/developers/expansion-port.md, section "R/W in turbo mode"
  exp_port_we <= c64_ram_we and not core_cpu_deferred;

  -- Register everything that goes out to the cartridge. The address mux in fpga64_buslogic.vhd glitches
  -- each time the bus is handed over between the CPU and the VIC-II, and real cartridges do not forgive
  -- glitches. PHI2 and BA come from clean registers of the core, so they go out directly. The dot clock has
  -- its own register (cart_dotclk_shape_proc), and cart_out_d_q holds the byte of a write until its end.
  --
  -- /ROML, /ROMH, /IO1 and /IO2 pass a second register (cart_pin_*_n_q) and therefore fall one tick after
  -- the address and rise together with it:
  --
  --    tick     16    17    18    19
  --    PHI2     ______/~~~~~~~~~~~~~
  --    A, R/W   xxxxxx<  valid
  --    /ROML    ~~~~~~~~~~~~\_______
  --
  -- CAUTION: The Idun cartridge needs the address before the select, and the Kung Fu Flash has no time to
  -- spare. So do not "optimize" the second register away and do not delay the selects any further.
  -- Details: doc/developers/expansion-port.md, section "Address before select"
  --
  -- While the C64 is in reset, the registers keep the port quiet (cart_quiet, see cart_quiet_proc).
  cart_output_pipeline_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      if cart_quiet = '1' then
        cart_out_a_q      <= (others => '0');
        cart_out_roml_n_q <= '1';
        cart_out_romh_n_q <= '1';
        cart_out_io1_n_q  <= '1';
        cart_out_io2_n_q  <= '1';
        cart_out_rw_q     <= '1';
        cart_pin_roml_n_q <= '1';
        cart_pin_romh_n_q <= '1';
        cart_pin_io1_n_q  <= '1';
        cart_pin_io2_n_q  <= '1';
      else
        cart_out_a_q      <= cart_out_a;          -- includes Ultimax override
        cart_out_roml_n_q <= cart_out_roml_n;
        cart_out_romh_n_q <= cart_out_romh_n;
        cart_out_io1_n_q  <= cart_out_io1_n;
        cart_out_io2_n_q  <= cart_out_io2_n;
        cart_out_rw_q     <= not exp_port_we; -- R/W stays high for a waiting turbo-mode access (see exp_port_we)
        cart_pin_roml_n_q <= cart_out_roml_n or cart_out_roml_n_q;  -- falls one tick after cart_out_roml_n_q, rises with it
        cart_pin_romh_n_q <= cart_out_romh_n or cart_out_romh_n_q;
        cart_pin_io1_n_q  <= cart_out_io1_n  or cart_out_io1_n_q;
        cart_pin_io2_n_q  <= cart_out_io2_n  or cart_out_io2_n_q;
      end if;
      cart_out_d_q      <= c64_ram_data_o;
      cart_out_sel_q    <= cart_out_sel;
    end if;
  end process cart_output_pipeline_proc;

  -- Quiet port in reset (GitHub issue #233): in the cycles in which the core's reset is active, the port
  -- shows the address $0000, /ROML, /ROMH, /IO1, /IO2 and R/W high, and a released data bus. PHI2, the dot
  -- clock, BA, /RESET and /DMA go on as usual. On a busy port in reset the Kung Fu Flash 2 does not start
  -- on R5/R6, and a held Kernal address would make a 1541 Ultimate with Kernal replacement answer.
  --
  -- cart_quiet samples reset_core_n in the tick in which PHI2 falls, the same tick in which fpga64_sid_iec
  -- samples it. So the pins go quiet and come back at the edge into tick 1, where they change from one
  -- cycle to the next anyway. cart_quiet_q is one tick later, in phase with the pins, and releases the
  -- data bus.
  --
  -- CAUTION: This agrees with the core only while PHI2 runs, and pause_i stops PHI2. This core never
  -- pauses the C64 (OPTM_PAUSE in config.vhd is false). If you change that, sample without PHI2.
  -- Details: doc/developers/expansion-port.md, section "Quiet port in reset"
  cart_quiet_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      if core_phi2 = '0' and cart_phi2_q = '1' then
        cart_quiet <= not reset_core_n;
      end if;
      cart_quiet_q <= cart_quiet;
    end if;
  end process cart_quiet_proc;

  -- Cartridge input ports are treated as asynchronous to clk_main_i and must be registered to avoid metastability.
  -- From UG473 Chapter 1 we have this wonderful paragraph:
  --   The setup time of the block RAM address and write enable pins must not be violated.  Violating the address setup
  --   time (even if write enable is Low) can corrupt the data contents of the block RAM.
  -- Without these input registers we do indeed see corruption of Block RAM.
  cart_input_pipeline_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      cart_in_dma_n_q   <= cart_dma_i;
      cart_in_reset_n_q <= cart_reset_i;
      cart_in_game_n_q  <= cart_game_i;
      cart_in_exrom_n_q <= cart_exrom_i;
      cart_in_nmi_n_q   <= cart_nmi_i;
      cart_in_irq_n_q   <= cart_irq_i;
      cart_in_roml_n_q  <= cart_roml_i;
      cart_in_romh_n_q  <= cart_romh_i;
      cart_in_ba_q      <= cart_ba_i;
      cart_in_rw_q      <= cart_rw_i;
      cart_in_io1_n_q   <= cart_io1_i;
      cart_in_io2_n_q   <= cart_io2_i;
      cart_in_a_q       <= cart_a_i;
      cart_in_d_q       <= cart_d_i;
    end if;
  end process cart_input_pipeline_proc;

  -- Genuine Commodore REUs (1700, 1764, 1750) are more picky than modern DMA cartridges. The MOS 8726 in
  -- them wants to see a C64 that behaves like this (GitHub issue #259):
  --
  --    1. The dot clock is a 50% square wave and its edges keep away from the edges of PHI2
  --    2. BA goes high quickly when the VIC-II is done. The pull-up alone is too slow, so we drive it high
  --    3. After BA went low the RAM still answers for up to three cycles ("grace cycles")
  --    4. R/W, /IO1 and /IO2 are high when a DMA starts (we drive them, same reason as in 2)
  --
  -- cart_dotclk_shape_proc does 1, cart_dma_ba_proc decides 2 to 4, and handle_hardware_expansion_proc
  -- drives the pins. 2 to 4 act only in hardware-slot mode while a cartridge pulls /DMA.
  -- Details: doc/developers/expansion-port.md, sections "The dot clock", "DMA cartridges and the VIC-II"
  -- and "The start of a DMA"
  --
  -- 1. core_dotclk is a one-tick pulse whose rising edge comes with the falling edge of PHI2. Turn it into
  -- a square wave of 2 ticks high and 2 ticks low, with every PHI2 edge one tick away from a dot clock edge.
  cart_dotclk_shape_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      core_dotclk_d1 <= core_dotclk;
      core_dotclk_d2 <= core_dotclk_d1;
      core_dotclk_d3 <= core_dotclk_d2;
      cart_dotclk_q  <= core_dotclk_d2 or core_dotclk_d3;
    end if;
  end process cart_dotclk_shape_proc;

  cart_dma_ba_proc : process (clk_main_i)
    variable v_grace_end : boolean;
  begin
    if rising_edge(clk_main_i) then
      core_ba_q        <= core_ba;
      core_dma_cycle_q <= core_dma_cycle;
      cart_phi2_q      <= core_phi2;

      -- Ticks since the last PHI2 falling edge, saturating: 0..15 is the VIC half of the cycle
      -- (CYCLE_EXT0..CYCLE_VIC3 in fpga64_sid_iec), 16 and above the CPU half
      if core_phi2 = '0' and cart_phi2_q = '1' then
        cart_phi_low_cnt <= 0;
      elsif cart_phi_low_cnt < 31 then
        cart_phi_low_cnt <= cart_phi_low_cnt + 1;
      end if;

      if c64_exp_port_mode_i(C_SIM_CRT) = '0' and cart_in_dma_n_q = '0' then
        -- History of the served cycles: core_dma_last_* is the last one, core_dma_prev_* the one before.
        -- It shifts in the first tick of a served cycle, and the last tick decides. Grace cycles do not count
        -- (the FPGA drives R/W there). Every served access arms the grace, except a read that follows a
        -- write: that is the read of a swap, after which the REC stops at once, and read data driven in the
        -- next cycle could fight the write of a DMA master that does not stop.
        if core_dma_cycle = '1' and core_ba = '1' and core_dma_grace = '0' then
          if core_dma_cycle_q = '0' then          -- first tick of a served cycle: shift the history
            core_dma_prev_we    <= core_dma_last_we;
            core_dma_prev_valid <= core_dma_last_valid;
            core_dma_last_valid <= '1';
          end if;
          core_dma_last_we      <= not cart_in_rw_q;
          core_dma_last_addr_p1 <= cart_in_a_q + 1;
          core_dma_grace_armed  <= (not cart_in_rw_q) or not (core_dma_prev_valid and core_dma_prev_we);
        end if;

        -- 3. BA fell right after a served access: start the grace. Three reads after a read (stash, verify)
        --    and after a write that followed a read (swap), one write after a write that followed a write
        --    (fetch)
        if core_ba = '0' and core_ba_q = '1' and core_dma_grace_armed = '1' then
          core_dma_grace       <= '1';
          core_dma_grace_cnt   <= 0;
          core_dma_grace_rd    <= (not core_dma_last_we) or (core_dma_prev_valid and not core_dma_prev_we);
          core_dma_grace_sw    <= core_dma_last_we and core_dma_prev_valid and not core_dma_prev_we;
          core_dma_sense_wr    <= '0';
          core_dma_sense_rd    <= '0';
          core_dma_grace_armed <= '0';
        end if;
        -- The second grace cycle after a swap's write (core_dma_sense_cyc): the REC holds its read, or it
        -- writes its last byte. BA and R/W share one direction pin, so release the transceiver for
        -- C_CART_DMA_SENSE_TICKS in the middle of PHI2 high (core_dma_sense_rel), then drive it again with
        -- R/W at the level that was read (core_dma_sense_dec). One tick later the direction is registered
        -- (core_dma_sense_rd, core_dma_sense_wr), so that every port function depends on one register only.
        -- Details: doc/developers/expansion-port.md, section "The last write of a swap"
        if core_dma_grace = '1' and core_dma_sense_cyc = '1' then
          if cart_phi_low_cnt = C_CART_DMA_SENSE_TICK - 1 then
            core_dma_sense_rel <= '1';
          elsif cart_phi_low_cnt = C_CART_DMA_SENSE_TICK + C_CART_DMA_SENSE_TICKS - 1 then
            core_dma_sense_rel <= '0';
            core_dma_sense_dec <= '1';
          elsif cart_phi_low_cnt = C_CART_DMA_SENSE_TICK + C_CART_DMA_SENSE_TICKS then
            core_dma_sense_wr  <= not cart_in_rw_q;
            core_dma_sense_rd  <= cart_in_rw_q;
          end if;
        end if;
        -- End of the grace: after the one write, after C_CART_DMA_GRACE_RD_CYCLES reads (the VIC-II takes
        -- the bus in the next cycle), or when BA rises. Then the grace goes into the history: the reads as
        -- one read, a write found in the sense cycle as a write after a read.
        if core_dma_grace = '1' then
          v_grace_end := false;
          if core_ba = '1' then
            v_grace_end := true;
          elsif core_dma_cycle = '0' and core_dma_cycle_q = '1' then   -- a grace cycle has just been served
            if core_dma_grace_rd = '1' and core_dma_sense_wr = '0' and core_dma_grace_cnt < C_CART_DMA_GRACE_RD_CYCLES - 1 then
              core_dma_grace_cnt <= core_dma_grace_cnt + 1;
              if core_dma_grace_sw = '1' and core_dma_grace_cnt = 0 then
                core_dma_sense_cyc <= '1';
              else
                core_dma_sense_cyc <= '0';
              end if;
              core_dma_sense_dec <= '0';
            else
              v_grace_end := true;
            end if;
          end if;
          if v_grace_end then
            core_dma_grace     <= '0';
            core_dma_grace_cnt <= 0;
            if core_dma_sense_wr = '1' then
              core_dma_prev_we    <= '0';
              core_dma_prev_valid <= '1';
              core_dma_last_we    <= '1';
            elsif core_dma_grace_rd = '1' then
              core_dma_prev_we    <= core_dma_last_we;
              core_dma_prev_valid <= core_dma_last_valid;
              core_dma_last_we    <= '0';
            end if;
          end if;
        else
          -- one tick after the grace: the port has left the grace branch by then
          core_dma_sense_cyc <= '0';
          core_dma_sense_rel <= '0';
          core_dma_sense_dec <= '0';
        end if;

        -- 2. BA recharge: we drive BA low during the stall ...
        if core_ba = '0' then
          cart_ba_recharge     <= '1';
          cart_ba_drive_high   <= '0';
          cart_ba_recharge_cnt <= 0;
        elsif cart_ba_recharge = '1' then
          -- ... and then high for C_CART_BA_RECHARGE_TICKS: at once if the VIC-II released BA in its own
          -- half of the cycle (the normal case), otherwise at the start of the first served DMA cycle
          if (core_ba_q = '0' and cart_phi_low_cnt <= 15) or (core_dma_cycle = '1' and core_dma_cycle_q = '0') then
            cart_ba_drive_high <= '1';
          end if;
          if cart_ba_drive_high = '1' then
            if cart_ba_recharge_cnt = C_CART_BA_RECHARGE_TICKS - 1 then
              cart_ba_recharge <= '0'; -- cart_ba_drive_high follows one tick later: no decode glitch on BA
            else
              cart_ba_recharge_cnt <= cart_ba_recharge_cnt + 1;
            end if;
          end if;
        else
          cart_ba_drive_high   <= '0';
          cart_ba_recharge_cnt <= 0;
        end if;
      else
        core_dma_grace       <= '0';
        core_dma_grace_rd    <= '0';
        core_dma_grace_cnt   <= 0;
        core_dma_grace_sw    <= '0';
        core_dma_sense_cyc   <= '0';
        core_dma_sense_rel   <= '0';
        core_dma_sense_dec   <= '0';
        core_dma_sense_wr    <= '0';
        core_dma_sense_rd    <= '0';
        core_dma_grace_armed <= '0';
        core_dma_last_we     <= '0';
        core_dma_last_valid  <= '0';
        core_dma_prev_we     <= '0';
        core_dma_prev_valid  <= '0';
        -- 4. No cartridge on the bus: keep the recharge primed, so that a DMA starts like a stall ends
        cart_ba_recharge     <= '1';
        cart_ba_drive_high   <= core_ba;
        cart_ba_recharge_cnt <= 0;
      end if;
    end if;
  end process cart_dma_ba_proc;

  -- Handle signals that go to the Expansion Port hardware
  handle_hardware_expansion_proc : process (all)
  begin
    -- C64 Expansion Port (aka Cartridge Port) control lines. The board tops turn the *_oe_o into:
    -- *_en is low active else tri-state high impedance
    -- *_dir=1 means FPGA->Port, =0 means Port->FPGA

    -- Tristate all expansion port drivers that we can directly control. Hardware-slot mode switches them
    -- on below, and lets go of them while a DMA cartridge pulls /DMA.
    cart_ctrl_oe_o  <= '0';
    cart_addr_oe_o  <= '0';
    cart_data_oe_o  <= '0';

    -- Due to a bug in the R5/R6 boards, the cartridge port needs ALWAYS to be enabled,
    -- otherwise joystick port B is not working correctly
    cart_en_o       <= '1';

    -- For the time being, we are treating GAME, EXROM, NMI and IRQ as READ-ONLY on all board revisions at all times
    -- @TODO: As soon as we support more sophisticated modules, we need to become more flexible here, too
    cart_game_oe_o  <= '0';
    cart_exrom_oe_o <= '0';
    cart_nmi_oe_o   <= '0';
    cart_irq_oe_o   <= '0';

    -- For the time being, we are treating ROML and ROMH as WRITE-ONLY at all times, as soon as c64_exp_port_mode_i(C_SIM_CRT) = '0',
    -- so the "zero" here is just the deactivated output driver as long as the core is in a non-hardware cartridge mode
    -- and it will be switched to OUTPUT (WRITE-ONLY) in the code that follows below
    cart_roml_oe_o  <= '0';
    cart_romh_oe_o  <= '0';

    -- Bi-directional reset handling:
    -- The "zero" here is (similar to above) just the deactivated output in non-hardware cartridge mode.
    -- As soon as hardware cartridge mode is on, we will switch back and forth between READ and WRITE.
    -- On R3/R3A and R4 boards, we will never be able to read, because the driver is uni-directional
    -- output-only. The board tops tie cart_reset_i to '1' there, and therefore we are always "reading" the
    -- situation "no reset from the cartridge". But on R5/R6 boards, we are able to sense the reset from the
    -- cartridge and therefore we do not need cartridge_heuristics_inst and
    -- handle_cartridge_triggered_resets_proc. Instead, cartridges like the EF3 and the KFF "are just working".
    cart_reset_oe_o <= '0';

    -- Default values for all signals
    cart_phi2_o     <= '0';
    cart_reset_o    <= '1';
    cart_dotclock_o <= '0';
    cart_game_o     <= '1';
    cart_exrom_o    <= '1';
    cart_nmi_o      <= '1';
    cart_irq_o      <= '1';
    cart_roml_o     <= '0';
    cart_romh_o     <= '0';
    cart_ba_o       <= '0';     -- controlled by cart_ctrl_oe_o
    cart_rw_o       <= '0';     -- controlled by cart_ctrl_oe_o
    cart_io1_o      <= '0';     -- controlled by cart_ctrl_oe_o
    cart_io2_o      <= '0';     -- controlled by cart_ctrl_oe_o
    cart_a_o        <= (others => '0');
    cart_d_o        <= (others => '0');

    cart_in_nmi_n      <= '1';
    cart_in_irq_n      <= '1';
    cart_in_dma_n      <= '1';
    cart_in_exrom_n    <= '1';
    cart_in_game_n     <= '1';
    cart_in_data  <= x"00";

    -- memory access flags
    cart_out_roml_n     <= not core_roml;
    cart_out_romh_n     <= (not core_romh) and (not core_umax_romh);  -- normal ROMH and Ultimax VIC access ROMH
    cart_out_io1_n      <= not core_ioe;
    cart_out_io2_n      <= not core_iof;

    -- Default is to connect the CORE's DMA interface to the SIMREU
    core_dma_req    <= core_dma;
    reu_dma_cycle   <= core_dma_cycle;
    core_dma_addr   <= unsigned(reu_dma_addr);
    core_dma_dout   <= unsigned(reu_dma_dout);
    reu_dma_din     <= core_dma_din;
    core_dma_we     <= reu_dma_we;
    core_irq_ext_n  <= not reu_irq;

    -- Mode = Use hardware slot
    if c64_exp_port_mode_i(C_SIM_CRT) = '0' then
      -- Hardcoded to WRITE-ONLY (OUTPUT) for the time being
      cart_ctrl_oe_o  <= '1';
      cart_roml_oe_o  <= '1';
      cart_romh_oe_o  <= '1';

      -- Bi-directional RESET handling:
      -- Default is: READ (aka sense reset from the cartridge). We are switching this to WRITE
      -- as soon as there is a reset from the core that needs to be transmitted to the cartridge.
      -- cart_reset_o is low active, so by default, cart_reset_oe_o is zero (aka READ).
      -- We also need to ensure that we are not transmitting any reset that comes from the cartridge
      -- itself, because in such a case the cartridge wants to reset the C64 but does not want to be reset by the C64,
      -- which is why we use reset_core_int_n instead of reset_core_n.
      -- CAUTION: With reset_core_n, R5/R6 would read their own /RESET back and hold the C64 in reset for ever
      -- (see combined_reset_proc).
      cart_reset_o    <= reset_core_int_n when cart_reset_counter = 0 and cart_res_flckr_ign = 0 else '1';
      cart_reset_oe_o <= not cart_reset_o;

      -- Directly use the core's phi2 and BA signal for the physical output, the dot clock
      -- shaped to a 50 % square wave (see cart_dotclk_shape_proc, issue #259)...
      cart_phi2_o     <= core_phi2;
      cart_dotclock_o <= cart_dotclk_q;
      cart_ba_o       <= core_ba;

      -- ...but use registered versions of address, ROML, ROMH, IO1, IO2 and RW to avoid glitches.
      -- The four selects come from a second register each, see cart_output_pipeline_proc.
      cart_a_o        <= cart_out_a_q;      -- Ultimax override is baked in via cart_out_a
      cart_roml_o     <= cart_pin_roml_n_q;
      cart_romh_o     <= cart_pin_romh_n_q;
      cart_io1_o      <= cart_pin_io1_n_q;
      cart_io2_o      <= cart_pin_io2_n_q;
      cart_rw_o       <= cart_out_rw_q;

      -- Connect physical input lines (use registered signals to avoid metastability)
      cart_in_nmi_n      <= cart_in_nmi_n_q;
      cart_in_irq_n      <= cart_in_irq_n_q;
      cart_in_dma_n      <= cart_in_dma_n_q;
      cart_in_exrom_n    <= cart_in_exrom_n_q;
      cart_in_game_n     <= cart_in_game_n_q;

      -- Default in non-DMA mode
      cart_addr_oe_o  <= '1';

      -- Switch the data lines bi-directionally so that the CPU can also
      -- write to the cartridge, e.g. for bank switching.
      --
      -- The live decode cart_out_sel opens the window one tick before address and R/W change at the pins,
      -- the registered cart_out_sel_q keeps it open until they change again: the FPGA lets go of the bus
      -- early for a read, and drives the byte of a write early and until the select rises.
      -- Details: doc/developers/expansion-port.md, section "Writes and the data bus"

      if cart_in_dma_n_q = '0' then
        -- When changing to DMA mode, we first set the FPGA pins to input (tristate)
        -- because the cartridge is driving the buses
        cart_ctrl_oe_o  <= '0';
        cart_addr_oe_o  <= '0';
        cart_data_oe_o  <= '0';

        -- Sample the values on the cartridge port
        -- and forward to the CORE's DMA interface.
        core_dma_addr  <= unsigned(cart_in_a_q);
        core_dma_dout  <= unsigned(cart_in_d_q);
        core_dma_we    <= not cart_in_rw_q;
        cart_d_o       <= core_dma_din;
        cart_data_oe_o <= cart_in_rw_q;

        if core_ba = '0' and core_dma_grace = '1' then
          -- Grace cycle (GitHub issue #259, see cart_dma_ba_proc): BA is low, but a real C64 still answers
          -- the bus. Serve the cartridge in its own direction and drive R/W like the cartridge does.
          cart_ctrl_oe_o <= '1';
          cart_ba_o      <= '0';
          cart_io1_o     <= '1';
          cart_io2_o     <= '1';
          core_dma_we    <= '0';
          cart_data_oe_o <= '0';
          if core_dma_grace_rd = '1' then
            -- stash, verify, swap: drive the read data for whatever address the cartridge shows (no
            -- address gate: read data driven at an idle cartridge harms nothing)
            cart_rw_o      <= '1';
            cart_data_oe_o <= '1';
            if core_dma_sense_cyc = '1' then
              -- The second grace cycle after a swap's write: keep off the data bus, release the transceiver
              -- for C_CART_DMA_SENSE_TICKS to sense R/W, then serve the cycle in the direction that was read
              cart_ctrl_oe_o <= not core_dma_sense_rel;
              cart_data_oe_o <= core_dma_sense_rd;
              if core_dma_sense_dec = '1' then
                cart_rw_o   <= cart_in_rw_q;
                core_dma_we <= not cart_in_rw_q;
              end if;
            end if;
          else
            -- fetch: accept only the write of the next byte. An idle cartridge leaves its last address on
            -- the bus and must not write stale data into the RAM.
            cart_rw_o <= '0';
            if cart_in_a_q = core_dma_last_addr_p1 then
              core_dma_we <= '1';
            end if;
          end if;
        elsif core_ba = '0' or cart_ba_recharge = '1' then
          -- When in DMA mode we need to sense the cart_in_rw_q pin. However, we also need to drive the cart_ba_o output.
          -- Due to a hardware limitation, we can not do both at the same time. Fortunately, we don't need to,
          -- since when BA is to be driven low, we don't care about the RW signal.
          -- When VIC needs the bus, set cartridge signals to safe values.
          -- The same branch drives BA high for a few ticks after a stall and at the start of a DMA
          -- (cart_ba_drive_high, see cart_dma_ba_proc), but never while core_ba is low: no fight with the
          -- VIC-II. cart_in_rw_q then reads back our own R/W, so there is no RAM write.
          cart_ctrl_oe_o <= '1';
          cart_ba_o      <= cart_ba_drive_high and core_ba;
          cart_io1_o     <= '1';
          cart_io2_o     <= '1';
          cart_rw_o      <= '1';
          core_dma_we    <= '0';
          cart_data_oe_o <= '0'; -- Leave data bus floating
        end if;
      elsif cart_quiet_q = '1' then
        -- The C64 is in reset: the data bus is released like the other lines are quiet (cart_quiet_proc)
        cart_data_oe_o <= '0';
      -- exp_port_we instead of c64_ram_we: a waiting turbo-mode write behaves as a read (see exp_port_we)
      elsif (exp_port_we = '0' and cart_out_sel = '1') or (cart_out_rw_q = '1' and cart_out_sel_q = '1') then
        cart_data_oe_o <= '0';                  -- input (FPGA tri-stated, cart may drive)
        cart_in_data <= cart_in_d_q;
      else
        cart_data_oe_o <= '1';                  -- output (FPGA drives)
        if exp_port_we = '1' and cart_out_sel = '1' then
          cart_d_o <= c64_ram_data_o;           -- live cart write: drive byte early for setup margin
        elsif cart_out_rw_q = '0' and cart_out_sel_q = '1' then
          cart_d_o <= cart_out_d_q;                 -- registered cart write: hold byte through the pin tail
        elsif exp_port_we = '0' then
          cart_d_o <= c64_ram_data_i;           -- preserved non-cart default: mirror C64 read data
        else
          cart_d_o <= c64_ram_data_o;           -- preserved non-cart default: mirror C64 write data
        end if;
      end if;
    end if;
  end process handle_hardware_expansion_proc;

  -- What the core sees of the Expansion Port: /GAME, /EXROM, /IRQ, /NMI, the DMA request and the I/O read
  -- path (core_io_*). The simulated REU and RR-Net win the reads in their windows.
  handle_cores_expansion_port_signals_proc : process (all)
    variable core_dma_v : std_logic;
  begin
    core_io_rom    <= '0';
    core_irq_n     <= '1';
    reu_iof        <= '0';
    rrnet_ioe      <= '0';
    crt_addr_bus_o <= c64_ram_addr_o;

    core_dma_v := '0';

    if c64_exp_port_mode_i(C_SIM_CRT) = '1' then
      -- Simulated cartridge using data from .crt file
      core_game_n  <= crt_game;
      core_exrom_n <= crt_exrom;
      core_dma_v   := cartridge_loading_i or crt_bank_wait_i;
      core_io_rom  <= crt_io_rom;
      core_io_ext  <= crt_io_ext;
      core_io_data <= unsigned(crt_io_data);
      if core_umax_romh = '1' then
        -- Ultimax mode and VIC accesses the bus: we need to translate the address, see comment about "The PLA Dissected" above
        crt_addr_bus_o <= "11" & c64_ram_addr_o(13 downto 0);
      end if;
      core_nmi_n <= not crt_nmi; -- SIMCRT controls the NMI to the CPU which includes the Restore key
    else
      -- Use hardware slot
      core_game_n  <= cart_in_game_n;
      core_exrom_n <= cart_in_exrom_n;
      core_irq_n   <= cart_in_irq_n;
      core_nmi_n   <= cart_in_nmi_n and restore_key_n;
      core_io_ext  <= core_ioe or core_iof;
      core_io_data <= cart_in_data;
      core_dma_v   := not cart_in_dma_n; -- a hardware cart asserts /DMA (active low) to request a CPU DMA hold
    end if;

    if c64_exp_port_mode_i(R_SIM_RRNET) /= C_SIM_RRNET_DISABLED then
      if c64_ram_addr_o >= X"DE02" and c64_ram_addr_o <= X"DE0F" then
        -- Address range $DE02 to $DE0F is forwarded to SIM_RRNET.
        -- See issue #234.
        core_io_rom  <= '0';
        core_io_ext  <= '1';
        core_io_data <= unsigned(rrnet_dout);
        rrnet_ioe    <= core_ioe;
      end if;

      if rrnet_mk3_enabled = '1' then
        core_game_n  <= '1';
        core_exrom_n <= '0';
      end if;
    end if;

    if c64_exp_port_mode_i(C_SIM_REU) = '1' then
      -- Simulate 1750 REU 512KB
      core_dma_v   := core_dma_v or reu_dma_req;
      if c64_ram_addr_o(15 downto 5) = X"DF" & "000" then
        -- Only address range $DF00 to $DF1F is forwarded to SIMREU.
        -- See issue #208.
        core_io_ext  <= reu_oe;
        core_io_data <= reu_dout;
        reu_iof      <= core_iof;
      end if;
    end if;

    core_dma <= core_dma_v;
  end process handle_cores_expansion_port_signals_proc;

  -- Simulate RRNET
  rrnet_inst : entity work.rrnet
    port map (
      clk_i             => clk_main_i,
      rst_i             => to_sl(c64_exp_port_mode_i(R_SIM_RRNET) = C_SIM_RRNET_DISABLED),
      cs_i              => rrnet_ioe,
      addr_i            => std_logic_vector(c64_ram_addr_o(7 downto 0)),
      we_i              => c64_ram_we,
      wr_data_i         => std_logic_vector(c64_ram_data_o),
      rd_data_o         => rrnet_dout,
      eth_rx_ready_o    => eth_rx_ready_o,
      eth_rx_valid_i    => eth_rx_valid_i,
      eth_rx_last_i     => eth_rx_last_i,
      eth_rx_data_i     => eth_rx_data_i,
      eth_tx_ready_i    => eth_tx_ready_i,
      eth_tx_valid_o    => eth_tx_valid_o,
      eth_tx_last_o     => eth_tx_last_o,
      eth_tx_data_o     => eth_tx_data_o,
      eth_rx_cnt_drop_i => eth_rx_cnt_drop_i
    ); -- rrnet_inst

  -- Switch on/off the RRNET MK3 ROM
  rrnet_mk3_enabled_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      if c64_ram_we = '1' and c64_ram_addr_o = X"DE80" then
        rrnet_mk3_enabled <= '1';
      end if;
      if c64_ram_we = '1' and c64_ram_addr_o = X"DE88" then
        rrnet_mk3_enabled <= '0';
      end if;
      if reset_core_n = '0' then
        rrnet_mk3_enabled <= '1';
      end if;
      if c64_exp_port_mode_i(R_SIM_RRNET) = C_SIM_RRNET_DISABLED or
         c64_exp_port_mode_i(R_SIM_RRNET) = C_SIM_RRNET_NO_MK3 then
        rrnet_mk3_enabled <= '0';
      end if;
    end if;
  end process rrnet_mk3_enabled_proc;

  -- RRNET MK3 ROM ($8000 - $9FFF) - Standard
  -- Baked into bitstream, read-only
  mk3_rom_standard_inst : entity work.tdp_ram
    generic map (
      ADDR_WIDTH   => 13,
      DATA_WIDTH   => 8,
      ROM_PRELOAD  => true,
      ROM_FILE     => "../../CORE/rn-mk3.bin.hex",
      ROM_FILE_HEX => true
    )
    port map (
      clock_a   => clk_main_i,
      address_a => std_logic_vector(c64_ram_addr_o(12 downto 0)),
      data_a    => (others => '0'),
      wren_a    => '0',
      q_a       => rrnet_mk3_standard_rd_data,
      clock_b   => '0',
      address_b => (others => '0'),
      data_b    => (others => '0'),
      wren_b    => '0',
      q_b       => open
    ); -- mk3_rom_standard_inst

  -- RRNET MK3 ROM ($8000 - $9FFF) - Custom
  -- Read from SD card (optional)
  mk3_rom_custom_inst : entity work.tdp_ram
    generic map (
      ADDR_WIDTH   => 13,
      DATA_WIDTH   => 8,
      ROM_PRELOAD  => false
    )
    port map (
      clock_a   => clk_main_i,
      address_a => std_logic_vector(c64_ram_addr_o(12 downto 0)),
      data_a    => (others => '0'),
      wren_a    => '0',
      q_a       => rrnet_mk3_custom_rd_data,
      clock_b   => c64_clk_sd_i,
      address_b => rrnetmk3_addr_i,
      data_b    => rrnetmk3_data_i,
      wren_b    => rrnetmk3_we_i,
      q_b       => rrnetmk3_data_o
    ); -- mk3_rom_custom_inst

  -- Detect certain hardware cartridges that need a special treatment due to unidirectional reset, irq or nmi signals
  cartridge_heuristics_inst : entity work.cartridge_heuristics
    port map (
      clk_main_i     => clk_main_i,
      reset_core_n_i => reset_core_n,
      cart_exrom_n_i => cart_in_exrom_n,
      cart_game_n_i  => cart_in_game_n,
      cart_io1_n_i   => cart_out_io1_n,
      cart_io2_n_i   => cart_out_io2_n,
      c64_ram_we_i   => c64_ram_we,
      c64_ram_addr_i => std_logic_vector(c64_ram_addr_o),
      phi2_i         => core_phi2,
      is_an_ef3_o    => cart_is_an_ef3,
      busy_o         => cart_heur_busy
    ); -- cartridge_heuristics_inst

  -- Turbo mode (GitHub issue #87): the EF3 detection expects one CPU access per 1 MHz cycle, so the turbo
  -- pauses while a detection runs (a few microseconds after a write to $DE00 in 16K mode). Only where the
  -- detection is used: hardware-slot mode on R3/R3A and R4.
  turbo_ef3_pause <= cart_heur_busy when (G_BOARD = "MEGA65_R3" or G_BOARD = "MEGA65_R4") and
                                         c64_exp_port_mode_i(C_SIM_CRT) = '0' else '0';

  -- Cartridge-specific workaround due to the fact, that R3/R3A and R4 boards do not allow cartridges to pull the reset line to low (i.e. trigger a reset)
  handle_cartridge_triggered_resets_proc : process (clk_main_i)
  begin
    if G_BOARD = "MEGA65_R3" or G_BOARD = "MEGA65_R4" then
      if rising_edge(clk_main_i) then
        core_phi2_prev <= core_phi2;

        -- In contrast to what is written above in the comment RESET SEMANTICS, we cannot use
        -- reset_core_n here because as soon as cart_reset_counter is > 0 reset_core_n goes low
        -- and then cart_reset_counter would be reset back to 0 prematurely
        if reset_soft_i = '1' or reset_hard_i = '1' then
          cart_reset_counter <= 0;
          cart_res_flckr_ign <= 0;

        -- The reset duration is measured in multiples of phi2 cycles
        elsif cart_reset_counter > 0 and core_phi2_prev = '1' and core_phi2 = '0' then
          cart_reset_counter <= cart_reset_counter - 1;
        end if;

        -- Avoid the "flickering" (trailing) output of the reset to the cartridge after reset_core_n goes high again after the reset
        if reset_core_n = '0' and cart_reset_counter = 0 and cart_res_flckr_ign /= 0 then
          cart_res_flckr_ign <= cart_res_flckr_ign - 1;
        end if;

        -------------------------------------------------------------------------------------------------
        -- EasyFlash 3
        -------------------------------------------------------------------------------------------------

        -- The EF3 needs to send a reset signal to the C64 core
        -- Learn more about the exact mechanics here: https://github.com/MJoergen/C64MEGA65/issues/60
        -- And/or look at the EF3 source code:
        --   What happens when "start-entry" key is pressed in the main menu: https://gitlab.com/easyflash/easyflash3-bootimage/-/blob/master/efmenu/src/efmenu.c#L361
        --   Set the EF ROM bank and change to the given cartridge mode: https://gitlab.com/easyflash/easyflash3-bootimage/-/blob/master/efmenu/src/efmenu_asm.s#L96
        if cart_is_an_ef3 = '1' and c64_ram_we = '1' and cart_out_io1_n = '0' and c64_ram_addr_o = x"DE0F" then
          -- Modes that lead to a reset: https://gitlab.com/easyflash/easyflash3-core/-/blob/master/src/ef3.vhdl#L695
          -- We are deliberately not supporting the Kernal mode x"02" of the EF3, because in Kernal mode, the EF3 manipulates the address line A14.
          -- While we could emulate the behavior on our side of the transceiver, the problem is, that the transceiver and the EF3 would "fight" against
          -- each other: There might be situations where the core sets A14 to zero while the EF3 sets it to one and this "fight" would lead to quite
          -- some current flowing which might damage either the MEGA65's transceiver or the EF3's CPLD or other logic parts.
          if c64_ram_data_o = x"00" or c64_ram_data_o = x"04" or c64_ram_data_o = x"05" or c64_ram_data_o = x"07" then
            cart_reset_counter <= C_EF3_RESET_LEN;
            cart_res_flckr_ign <= 2; -- avoid a short cart_reset_o after cart_reset_counter reached zero
          end if;
        end if;
      end if;

    -- Boards newer than R3/R3A/R4 do not need this workaround
    else
      cart_reset_counter <= 0;
      cart_res_flckr_ign <= 0;
    end if;
  end process handle_cartridge_triggered_resets_proc;

  --------------------------------------------------------------------------------------------------
  -- Simulated REU
  --------------------------------------------------------------------------------------------------

  -- REU configuration: "00":None, "01":512k, "10":2M, "11":16M
  reu_cfg         <= "01" when c64_exp_port_mode_i(C_SIM_REU) = '1' else
                     "00";

  reu_inst : component reu
    port map (
      clk       => clk_main_i,
      reset     => not reset_core_n,
      cfg       => reu_cfg,
      dma_req   => reu_dma_req,
      dma_cycle => reu_dma_cycle,
      dma_addr  => reu_dma_addr,
      dma_dout  => reu_dma_dout,
      dma_din   => std_logic_vector(reu_dma_din),
      dma_we    => reu_dma_we,
      ram_cycle => sim_reu_cycle,
      ram_addr  => sim_reu_addr,
      ram_dout  => sim_reu_dout,
      ram_din   => sim_reu_din,
      ram_we    => sim_reu_we,
      ram_cs    => sim_reu_cs,
      cpu_addr  => c64_ram_addr_o,
      cpu_dout  => c64_ram_data_o,
      cpu_din   => reu_dout,
      cpu_we    => exp_port_we,         -- not c64_ram_we: the $FF00 trigger must fire in the clean cycle (turbo mode)
      cpu_cs    => reu_iof,
      irq       => reu_irq
    ); -- reu_inst

  reu_oe          <= reu_iof;

  --------------------------------------------------------------------------------------------------
  -- Simulated Cartridge
  --------------------------------------------------------------------------------------------------

  -- The freezer key (kb_sc_freeze_i, default F9, GitHub issue #142) only reaches cartridge_inst for the types
  -- with a freeze button: 1 = Action Replay, 3 = Final Cartridge III, 20 = Super Snapshot V5. For the other
  -- types cartridge.vhd would turn it into a plain NMI, which is the job of the Restore key.
  crt_is_freezer <= '1' when to_integer(unsigned(cartridge_id_i)) = 1 or
                             to_integer(unsigned(cartridge_id_i)) = 3 or
                             to_integer(unsigned(cartridge_id_i)) = 20 else
                    '0';

  -- This component handles the CPU writes to $DExx and $DFxx for the bank switching and contains
  -- the simulated banking, EXROM/GAME, etc. behavior of all known cartridge types.
  --
  -- IMPORTANT: The component sets the correct exrom_o and game_o while cart_loading_i='1'.
  -- During a reset signal via "rst_i" exrom_o, game_o and other stateful signals are reset
  -- to the neutral state. Due to the fact, that sw_cartridge_wrapper uses a soft reset to
  -- make sure the C64 starts the cartridge, we must not reset cartridge_inst on soft reset.
  --
  -- So cart_soft_reset (reset button, Shell, PAL/NTSC switch) goes into cart_loading_i and not into
  -- rst_i: every cartridge type then takes its start configuration again. rst_i would leave EXROM and
  -- GAME high (no cartridge), because its block sits after the case statement in cartridge.vhd.
  -- mega65.vhd gets cart_soft_reset as well (cart_soft_reset_o): the cacher starts from scratch and
  -- loads bank 0 again, so that the Kernal sees the CBM80 signature after the reset.
  -- Details: doc/developers/simulated-cartridges.md, section "Resets"
  cartridge_inst : entity work.cartridge
    port map (
      clk_i          => clk_main_i,
      rst_i          => not hard_reset_n,
      cart_loading_i => cartridge_loading_i or cart_soft_reset,
      cart_id_i      => cartridge_id_i,
      cart_exrom_i   => cartridge_exrom_i,
      cart_game_i    => cartridge_game_i,
      cart_size_i    => cartridge_size_i,
      ioe_i          => core_ioe,         -- Access to $DExx
      iof_i          => core_iof,         -- Access to $DFxx
      wr_en_i        => c64_ram_we,
      wr_data_i      => std_logic_vector(c64_ram_data_o),
      addr_i         => std_logic_vector(c64_ram_addr_o),
      bank_lo_o      => crt_bank_lo_o,
      bank_hi_o      => crt_bank_hi_o,
      ioe_wr_ena_o   => crt_ioe_wr_ena,
      iof_wr_ena_o   => crt_iof_wr_ena,
      io_rom_o       => crt_io_rom,
      io_ext_o       => crt_io_ext,
      io_data_o      => crt_io_data,
      exrom_o        => crt_exrom,
      game_o         => crt_game,
      roml_we_o      => crt_roml_we,
      freeze_key_i      => (not restore_key_n) or ((not freeze_key_n) and crt_is_freezer),
      suppress_freeze_i => not restore_key_n,
      nmi_o          => crt_nmi,
      nmi_ack_i      => core_nmi_ack
    ); -- cartridge_inst

  -- Action Replay (cartridge type 1): The cartridge decodes its 8 kB of RAM (cartridge_ram in
  -- sw_cartridge_wrapper.vhd) by itself and does not ask the PLA. As soon as the RAM is switched on via
  -- $DE00, it is visible at $8000-$9FFF and the last page of it additionally at $DF00-$DFFF. And it takes
  -- every write to these areas, no matter which mode the cartridge is in, so we cannot use core_roml as the
  -- condition. The fastloader of the cartridge depends on all of this (GitHub issue #69).
  -- Details: doc/developers/simulated-cartridges.md, section "Action Replay"
  crt_ar_ram      <= crt_roml_we when to_integer(unsigned(cartridge_id_i)) = 1 else '0';
  crt_addr_roml   <= '1' when c64_ram_addr_o(15 downto 13) = "100" else '0';

  -- ioe_ram and iof_ram in sw_cartridge_wrapper.vhd: 256 bytes each for cartridges that have RAM of their
  -- own in the I/O area (the EasyFlash at $DF00-$DFFF)
  crt_ioe_we_o    <= core_ioe and c64_ram_we;
  crt_iof_we_o    <= core_iof and c64_ram_we;
  crt_we_o        <= ((core_roml and crt_roml_we) or (crt_ar_ram and (core_iof or crt_addr_roml))) and c64_ram_we;

  --------------------------------------------------------------------------------------------------
  -- Generate video output for the M2M framework
  --------------------------------------------------------------------------------------------------

  -- The M2M framework needs the signals video_hblank_o, video_vblank_o, and video_ce_o.
  -- video_sync shortens the hsync pulse of the VIC-II and crops the picture like MiSTer's c64.sv:
  -- PAL 382 x 270, NTSC 404 x 250 visible pixels. wide stays '0': MiSTer sets it only for its 600 and
  -- 800 line HDMI modes with vertical crop.
  -- Details: doc/developers/video.md, section "The picture that leaves the C64"
  --
  -- IMPORTANT: For the C64 core, we need to use the video_sync component that is located in
  -- "C64_MiSTerMEGA65/rtl/video_sync.vhd" and NOT the version that is located in the M2M framework.
  -- Reason: See commit message for commit 99c27fa
  video_sync_inst : entity work.video_sync
    port map (
      clk32     => clk_main_i,
      pause     => '0',
      hsync     => vga_hs,
      vsync     => vga_vs,
      ntsc      => c64_ntsc_i,
      wide      => '0',
      hsync_out => video_hs_o,
      vsync_out => video_vs_o,
      hblank    => video_hblank_o,
      vblank    => video_vblank_o
    ); -- video_sync_inst

  video_red_o     <= std_logic_vector(vga_red);
  video_green_o   <= std_logic_vector(vga_green);
  video_blue_o    <= std_logic_vector(vga_blue);
  video_ce_o      <= '1' when video_ce = 0 else
                     '0';
  video_ce_ovl_o  <= '1' when video_retro15khz_i = '0' else
                     not video_ce(0);

  -- Clock divider: The core's pixel clock is 1/4 of the main clock
  video_ce_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      video_ce <= video_ce + 1;
    end if;
  end process video_ce_proc;

  --------------------------------------------------------------------------------------------------
  -- Keyboard- and joystick controller
  --------------------------------------------------------------------------------------------------

  -- Convert MEGA65 keystrokes to the C64 keyboard matrix that the CIA1 can scan
  -- and convert the MEGA65 joystick signals to CIA1 signals as well
  keyboard_inst : entity work.keyboard
    port map (
      clk_main_i      => clk_main_i,
      reset_i         => not reset_core_n,

      -- Trigger the sequence RUN<Return> to autostart PRG files
      trigger_run_i   => trigger_run_i,

      -- Interface to the MEGA65 keyboard
      key_num_i       => kb_key_num_i,
      key_pressed_n_i => kb_key_pressed_n_i,

      -- Configurable keyboard shortcuts: which of the keys F9 to F14 is the freezer key
      sc_freeze_i     => kb_sc_freeze_i,

      -- Interface to the MEGA65 joysticks
      joy_1_up_n_i    => joy_1_up_n_i,
      joy_1_down_n_i  => joy_1_down_n_i,
      joy_1_left_n_i  => joy_1_left_n_i,
      joy_1_right_n_i => joy_1_right_n_i,
      joy_1_fire_n_i  => joy_1_fire_n_i,

      joy_1_up_n_o    => joy_1_up_n_o,
      joy_1_down_n_o  => joy_1_down_n_o,
      joy_1_left_n_o  => joy_1_left_n_o,
      joy_1_right_n_o => joy_1_right_n_o,
      joy_1_fire_n_o  => joy_1_fire_n_o,

      joy_2_up_n_i    => joy_2_up_n_i,
      joy_2_down_n_i  => joy_2_down_n_i,
      joy_2_left_n_i  => joy_2_left_n_i,
      joy_2_right_n_i => joy_2_right_n_i,
      joy_2_fire_n_i  => joy_2_fire_n_i,

      joy_2_up_n_o    => joy_2_up_n_o,
      joy_2_down_n_o  => joy_2_down_n_o,
      joy_2_left_n_o  => joy_2_left_n_o,
      joy_2_right_n_o => joy_2_right_n_o,
      joy_2_fire_n_o  => joy_2_fire_n_o,

      -- Interface to the MiSTer C64 core that directly connects to the C64's CIA1 instead of
      -- going the detour of converting the MEGA65 keystrokes into PS/2 keystrokes first.
      -- This means, that the "fpga64_keyboard" entity of the original core is not used. Instead,
      -- we are modifying the "fpga64_sid_iec" entity so that we can route the CIA1's ports
      -- A and B into this keyboard driver which then emulates the behavior of the physical
      -- C64 keyboard including the possibility to "scan" via the row, i.e. pull one or more bits of
      -- port A to zero (one by one) and read via the "column" (i.e. from port B) or vice versa.
      cia1_pai_o      => cia1_pa_in,
      cia1_pao_i      => cia1_pa_out,
      cia1_pbi_o      => cia1_pb_in,
      cia1_pbo_i      => cia1_pb_out,

      -- Special keys
      restore_n       => restore_key_n,   -- Restore key = NMI
      freeze_n        => freeze_key_n     -- configurable freezer key (default F9) for simulated cartridges
    ); -- keyboard_inst

  --------------------------------------------------------------------------------------------------
  -- MiSTer audio signal processing: Convert the core's 18-bit signal to a signed 16-bit signal
  --------------------------------------------------------------------------------------------------

  audio_processing_proc : process (all)
    variable alm, arm : std_logic_vector(16 downto 0);
  begin
    -- "alm" and "arm" are used to mix various audio sources
    -- Additional to SID, MiSTer supports OPL, DAC and the noise of the tape drive. All these sound
    -- inputs are meant to be added here (see c64.sv in the MiSTER source) as soon as we support it.
    alm(16)          := c64_sid_l(17);
    alm(15 downto 0) := c64_sid_l(17 downto 2);
    arm(16)          := c64_sid_r(17);
    arm(15 downto 0) := c64_sid_r(17 downto 2);

    -- Anti-overflow mechanism for alm and arm. Right now this is not yet needed, because we are
    -- not adding multiple audio sources, but as soon as we will do that in future, we are prepared
    if alm(16) /= alm(15) then
      alo(15)          <= alm(16);
      alo(14 downto 0) <= (others => alm(15));
    else
      alo <= alm(15 downto 0);
    end if;

    if arm(16) /= arm(15) then
      aro(15)          <= arm(16);
      aro(14 downto 0) <= (others => arm(15));
    else
      aro <= arm(15 downto 0);
    end if;
  end process audio_processing_proc;

  -- Stereo Mix (GitHub issue #247): crossfeed for stereo SID setups, which are tiring on headphones. This
  -- is the arithmetic of aud_mix_top in MiSTer's sys/audio_out.v (its pre_in is the halved opposite
  -- channel, so the shifts below already contain that halving):
  --   "00" Full Stereo   (MiSTer "None"): no mix
  --   "01" Wide Stereo   (MiSTer "25%"):  87.5% own side + 12.5% opposite side
  --   "10" Narrow Stereo (MiSTer "50%"):  75% / 25%
  --   "11" Mono          (MiSTer "100%"): 50% / 50%
  -- The weights of each blend add up to one, so it cannot clip; clamp16 is only a guard.
  -- Details: doc/developers/audio.md, section "Stereo Mix"
  audio_stereo_mix_proc : process (clk_main_i)
    variable l, r   : signed(16 downto 0);
    variable lm, rm : signed(16 downto 0);

    -- 17-bit intermediate back to 16 bits, saturating (MiSTer's output clamp)
    function clamp16(v : signed(16 downto 0)) return signed is
    begin
      if v(16) /= v(15) then
        if v(16) = '0' then
          return to_signed(32767, 16);
        else
          return to_signed(-32768, 16);
        end if;
      end if;
      return v(15 downto 0);
    end function clamp16;
  begin
    if rising_edge(clk_main_i) then
      l := resize(signed(alo), 17);
      r := resize(signed(aro), 17);
      case audio_stereo_mix_i is
        when "01" =>                                            -- Wide Stereo
          lm := l - shift_right(l, 3) + shift_right(r, 3);
          rm := r - shift_right(r, 3) + shift_right(l, 3);
        when "10" =>                                            -- Narrow Stereo
          lm := l - shift_right(l, 2) + shift_right(r, 2);
          rm := r - shift_right(r, 2) + shift_right(l, 2);
        when "11" =>                                            -- Mono
          lm := shift_right(l, 1) + shift_right(r, 1);
          rm := lm;
        when others =>                                          -- Full Stereo
          lm := l;
          rm := r;
      end case;
      mix_l <= clamp16(lm);
      mix_r <= clamp16(rm);
    end if;
  end process audio_stereo_mix_proc;

  -- Apply the master volume (C_VOL_LUT) to the final mix. Registered, so that Vivado maps the two products
  -- into DSP48 slices. At 100% the multiply is bit-transparent, and the gain is never above 1.0, so the
  -- result cannot clip. This is the one point that feeds both the HDMI and the analog audio output.
  audio_volume_proc : process (clk_main_i)
    variable gain   : signed(16 downto 0);
    variable prod_l : signed(32 downto 0);
    variable prod_r : signed(32 downto 0);
  begin
    if rising_edge(clk_main_i) then
      gain          := signed('0' & std_logic_vector(C_VOL_LUT(audio_volume_i)));
      prod_l        := mix_l * gain;          -- signed(16) * signed(17) = signed(33)
      prod_r        := mix_r * gain;
      audio_left_o  <= prod_l(30 downto 15);  -- arithmetic >>15: back to signed(16)
      audio_right_o <= prod_r(30 downto 15);
    end if;
  end process audio_volume_proc;

  --------------------------------------------------------------------------------------------------
  -- Hardware IEC port
  --------------------------------------------------------------------------------------------------

  handle_hardware_iec_proc : process (all)
  begin
    iec_reset_n_o    <= '1';
    iec_atn_n_o      <= '1';
    iec_clk_en_o     <= '0';
    iec_clk_n_o      <= '1';
    iec_data_en_o    <= '0';
    iec_data_n_o     <= '1';

    -- Since IEC is a bus, we need to connect the input lines coming from the hardware port
    -- to all participants of the bus. At this time these are:
    --    C64: fpga64_sid_iec_inst using the iec_ signals
    --    Simulated disk drives: iec_drive_inst using the iec_ signals
    -- All signals are LOW active, so we need to AND them.
    -- As soon as we have more participants than just fpga64_sid_iec_inst and iec_drive_inst we will
    -- need to have some more signals for the bus instead of directly connecting them as we do today.
    hw_iec_clk_n_in  <= '1';
    hw_iec_data_n_in <= '1';

    -- SRQ: the C64 only senses it and never drives it. It goes to /FLAG of CIA 1 (see cass_read of
    -- fpga64_sid_iec_inst). Default '1' (inactive) when the hardware IEC port is not enabled.
    iec_srq_en_o     <= '0';
    iec_srq_n_o      <= '1';
    hw_iec_srq_n_in  <= '1';

    if iec_hardware_port_en_i = '1' then
      -- The IEC bus is low active. By default, we let the hardware bus lines float by setting the NC7SZ126P5X
      -- output driver's OE to zero. We hardcode all output lines to zero and as soon as we need to pull a line
      -- to zero, we activate the NC7SZ126P5X OE by setting it to one. This means that the actual signalling is
      -- done by changing the NC7SZ126P5X OE instead of changing the output lines to high/low. This ensures
      -- that the lines keep floating when we have "nothing to say" to the bus.
      iec_clk_n_o      <= '0';
      iec_data_n_o     <= '0';

      -- These lines are not connected to a NC7SZ126P5X since the C64 is supposed to be the only
      -- party in the bus who is allowed to pull this line to zero
      iec_reset_n_o    <= reset_core_n;
      iec_atn_n_o      <= c64_iec_atn_out;

      -- Read from the hardware IEC port (see comment above: We need to connect this to fpga64_sid_iec_inst and iec_drive_inst)
      hw_iec_clk_n_in  <= iec_clk_n_i;
      hw_iec_data_n_in <= iec_data_n_i;

      -- Route the synchronized SRQ input to CIA1 /FLAG (only while the hardware IEC port is active)
      hw_iec_srq_n_in  <= iec_srq_n_sync;

      -- Write to the IEC port by pulling the signals low and otherwise let them float (using the NC7SZ126P5X chip)
      -- We need to invert the logic, because if the C64 wants to pull something to LOW we need to ENABLE the NC7SZ126P5X's OE
      iec_clk_en_o     <= not c64_iec_clk_out;
      iec_data_en_o    <= not c64_iec_data_out;
    end if;
  end process handle_hardware_iec_proc;

  -- 2-FF synchronizer for the SRQ pin. No debouncing: /FLAG of CIA 1 reacts to edges, and a filter could
  -- swallow short pulses (GitHub issue #219).
  iec_srq_sync_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      iec_srq_n_d    <= iec_srq_n_i;
      iec_srq_n_sync <= iec_srq_n_d;
    end if;
  end process iec_srq_sync_proc;

  --------------------------------------------------------------------------------------------------
  -- Turbo mode "Smart": disk-activity detector (issue #87)
  --------------------------------------------------------------------------------------------------

  -- 2-FF synchronizer for the clock line of the hardware IEC port, only for the detector below
  hw_iec_clk_sync_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      hw_iec_clk_n_d    <= hw_iec_clk_n_in;
      hw_iec_clk_n_sync <= hw_iec_clk_n_d;
    end if;
  end process hw_iec_clk_sync_proc;

  -- Like disk_access in MiSTer's c64.sv: every edge of an IEC clock line sets turbo_disk_access and restarts
  -- a 0.5 s timer. While it is '1', Smart runs at 1 MHz (see core_turbo_mode), so that loading works.
  -- Watched: the clock line of the C64, the one of the simulated drives and the one of the hardware IEC
  -- port. The detector does not depend on any reset.
  -- CAUTION: Keep the marker lines. CORE/vhdl/test/tb_turbo cuts the process out between them and fails
  -- if its copy differs.
  -- [turbo_smart_iec_detector begin]
  turbo_smart_iec_detector_proc : process (clk_main_i)
    variable clk_out_prev : std_logic := '1';
    variable clk_in_prev  : std_logic := '1';
    variable hw_clk_prev  : std_logic := '1';
    variable timer        : natural range 0 to 2**25 - 1 := 0;
  begin
    if rising_edge(clk_main_i) then
      if c64_iec_clk_out /= clk_out_prev or c64_iec_clk_in /= clk_in_prev or hw_iec_clk_n_sync /= hw_clk_prev then
        turbo_disk_access <= '1';
        timer := clk_main_speed_i / 2;
      elsif timer /= 0 then
        timer := timer - 1;
      else
        turbo_disk_access <= '0';
      end if;
      clk_out_prev := c64_iec_clk_out;
      clk_in_prev  := c64_iec_clk_in;
      hw_clk_prev  := hw_iec_clk_n_sync;
    end if;
  end process turbo_smart_iec_detector_proc;
  -- [turbo_smart_iec_detector end]

  --------------------------------------------------------------------------------------------------
  -- MiSTer IEC drives
  --------------------------------------------------------------------------------------------------

  -- Parallel C1541 port: not implemented, yet
  iec_par_stb_in  <= '0';
  iec_par_data_in <= (others => '0');

  -- Reset of each drive from its "Drive Settings" (GitHub issues #90 and #93). This is MiSTer's option
  -- "Enable Drive #8: If Mounted, Always, Never" plus our "Internal 1581":
  --   Disk Image: If mounted   the drive runs only while an image is mounted
  --   Disk Image: Always       the drive also runs without an image, like a real drive without a disk
  --   Internal 1581            the drive runs without an image, because it uses the real floppy drive
  --   Off                      held in reset. A drive in reset releases the IEC lines, so its device number
  --                            is free for a real drive or an SD2IEC on the hardware IEC port
  -- Details: doc/developers/drives.md, section "Drive modes and resets"

  iec_drv_reset_gen : for i in 0 to G_VDNUM - 1 generate
    drv_mode_if_mounted(i) <= '1' when drive_mode_i(2 * i + 1 downto 2 * i) = "00" else '0';
    phys_1581_en(i)        <= '1' when drive_mode_i(2 * i + 1 downto 2 * i) = "10" else '0';
    drv_mode_off(i)        <= '1' when drive_mode_i(2 * i + 1 downto 2 * i) = "11" else '0';

    iec_drives_reset(i)    <= (not reset_core_n) or
                              drv_mode_off(i)    or
                              (drv_mode_if_mounted(i) and not vdrives_mounted(i));
  end generate iec_drv_reset_gen;

  -- M2M #57 fix: index-preserving per-element copies of the SystemVerilog unpacked-array
  -- outputs (see the iec_sd_*_sv signal declaration comment above)
  iec_sd_order_gen : for i in 0 to G_VDNUM - 1 generate
    iec_sd_lba(i)          <= iec_sd_lba_sv(i);
    iec_sd_blk_cnt(i)      <= iec_sd_blk_cnt_sv(i);
    iec_sd_buf_data_out(i) <= iec_sd_buf_dout_sv(i);
  end generate iec_sd_order_gen;

  -- At most one drive may be the internal 1581. The Shell makes sure of that (_OSM_PRE_STEAL in
  -- CORE/m2m-rom/m2m-rom.asm), but a broken or old config file could still select it for both drives:
  -- then the lower drive wins.
  phys_1581_oh_gen : for i in 0 to G_VDNUM - 1 generate
    g_first : if i = 0 generate
      phys_1581_en_oh(0) <= phys_1581_en(0);
    end generate g_first;
    g_rest : if i > 0 generate
      phys_1581_en_oh(i) <= phys_1581_en(i) when unsigned(phys_1581_en(i - 1 downto 0)) = 0 else
                            '0';
    end generate g_rest;
  end generate phys_1581_oh_gen;

  -- Physical-mode switch sequencer: see the signal declaration comment
  phys_switch_seq_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      if phys_1581_en_oh /= phys_1581_en_d then
        phys_1581_en_d  <= phys_1581_en_oh;
        phys_switch_cnt <= C_PHYS_SWITCH_GAP;
        phys_1581_en_q  <= (others => '0');
      elsif phys_switch_cnt /= 0 then
        phys_switch_cnt <= phys_switch_cnt - 1;
        phys_1581_en_q  <= (others => '0');
      else
        phys_1581_en_q  <= phys_1581_en_d;
      end if;
    end if;
  end process phys_switch_seq_proc;

  iec_drive_inst : entity work.iec_drive
    generic map (
      PARPORT => 0, -- Parallel C1541 port for faster (~20x) loading time using DolphinDOS
      DUALROM => 1, -- Two switchable ROMs: Standard DOS and JiffyDOS
      DRIVES  => G_VDNUM
    )
    port map (
      clk          => clk_main_i,
      ce           => iec_drive_ce,
      reset        => iec_drives_reset,
      pause        => pause_i,

      -- interface to the C64 core
      iec_clk_i    => c64_iec_clk_out and hw_iec_clk_n_in,
      iec_clk_o    => c64_iec_clk_in,
      iec_atn_i    => c64_iec_atn_out,
      iec_data_i   => c64_iec_data_out and hw_iec_data_n_in,
      iec_data_o   => c64_iec_data_in,

      -- disk image status
      img_mounted  => iec_img_mounted,
      img_readonly => iec_img_readonly,
      img_size     => iec_img_size,
      img_type     => iec_img_type,                 -- 00=1541 emulated GCR(D64), 01=1541 real GCR mode (G64,D64), 10=1581 (D81)

      -- QNICE SD-Card/FAT32 interface
      clk_sys      => c64_clk_sd_i,                 -- "SD card" clock for writing to the drives' internal data buffers

      sd_lba       => iec_sd_lba_sv,                -- unpacked SV arrays: bound to ascending-range signals, see M2M #57 comment
      sd_blk_cnt   => iec_sd_blk_cnt_sv,
      sd_rd        => iec_sd_rd,
      sd_wr        => iec_sd_wr,
      sd_ack       => iec_sd_ack,
      sd_buff_addr => iec_sd_buf_addr,
      sd_buff_dout => iec_sd_buf_data_in,           -- data from SD card to the buffer RAM within the drive ("dout" is a strange name)
      sd_buff_din  => iec_sd_buf_dout_sv,           -- read the buffer RAM within the drive (unpacked SV array, see M2M #57 comment)
      sd_buff_wr   => iec_sd_buf_wr,

      -- drive led: activity of each drive, and the power LED of the 1581 engines
      led          => c64_drive_led,
      pwr_led      => c64_drive_pwr_led,

      -- Parallel C1541 port
      par_stb_i    => iec_par_stb_in,
      par_stb_o    => iec_par_stb_out,
      par_data_i   => iec_par_data_in,
      par_data_o   => iec_par_data_out,

      -- Access custom rom (DOS): All in QNICE clock domain but rom_std_i is in main clock domain
      rom_std_i    => c64_rom_i(0) or c64_rom_i(1), -- 1=use the factory default ROM
      rom_addr_i   => c1541rom_addr_i,
      rom_data_i   => c1541rom_data_i,
      rom_wr_i     => c1541rom_we_i,
      rom_data_o   => c1541rom_data_o,

      -- Internal 1581 (GitHub issues #90 and #93): one bit per drive, at most one is set. The phys_* signals
      -- below connect the 1581 of that drive with the controller. All bits '0': image mode as in MiSTer.
      physical_mode      => phys_1581_en_q,

      -- phys OUTPUTS (iec_drive -> controller / rdfifo)
      phys_active        => p1581_active,
      phys_cia_motor_on  => p1581_cia_motor_on,
      phys_cia_side      => p1581_cia_side,
      phys_step_req_tgl  => p1581_step_req_tgl,
      phys_step_outward  => p1581_step_outward,
      phys_rd_req_tgl    => p1581_rd_req_tgl,
      phys_rd_op         => p1581_rd_op,
      phys_rd_track      => p1581_rd_track,
      phys_rd_side       => p1581_rd_side,
      phys_rd_sector     => p1581_rd_sector,
      phys_rd_cancel_tgl => p1581_rd_cancel_tgl,
      phys_rd_seq        => p1581_rd_seq,
      phys_byte_ovf      => open,          -- fdc1772 ties this 0; unused here
      phys_byte_rd_en    => p1581_byte_rd_en,

      -- phys INPUTS (controller / rdfifo -> iec_drive)
      phys_step_ack_tgl  => p1581_step_ack_tgl,
      phys_rd_done_tgl   => p1581_rd_done_tgl,
      phys_rd_done_seq   => p1581_rd_done_seq,
      phys_rd_result     => p1581_rd_result,
      phys_rd_crc_err    => p1581_rd_crc_err,
      phys_rd_rnf        => p1581_rd_rnf,
      phys_rd_deleted    => p1581_rd_deleted,
      phys_rd_c          => std_logic_vector(p1581_rd_c),
      phys_rd_h          => std_logic_vector(p1581_rd_h),
      phys_rd_r          => std_logic_vector(p1581_rd_r),
      phys_rd_n          => std_logic_vector(p1581_rd_n),
      phys_byte_data     => std_logic_vector(p1581_byte_data),
      phys_byte_empty    => p1581_byte_empty,
      phys_media_ready   => p1581_media_ready,
      phys_index         => p1581_index,
      phys_track0        => p1581_track0,
      phys_wprot         => p1581_wprot,
      phys_change        => p1581_change,
      phys_motor_on      => p1581_motor_on,
      phys_head_settled  => p1581_head_settled,

      -- write path (GitHub issue #244): parameters, bytes into the write FIFO and its levels (core clock),
      -- and the levels of the controller (synchronized inside fdc1772)
      phys_wr_deleted    => p1581_wr_deleted,
      phys_wr_precomp    => p1581_wr_precomp,
      phys_wr_byte_wr    => p1581_wr_byte_wr,
      phys_wr_byte_data  => p1581_wr_byte_data,
      phys_wr_fifo_full  => p1581_wr_fifo_full,
      phys_wr_fifo_level => std_logic_vector(p1581_wr_fifo_level),
      phys_wr_feed       => p1581_wr_feed,
      phys_wr_lost       => p1581_wr_lost,
      phys_wr_busy       => p1581_wr_busy,

      -- event toggles for the diagnostic device (see p1581_dbg_sync_proc)
      phys_dbg_lost_tgl      => p1581_dbg_lost_tgl,
      phys_dbg_drain_tgl     => p1581_dbg_drain_tgl,
      phys_dbg_staledone_tgl => p1581_dbg_staledone_tgl,
      phys_dbg_busycmd_tgl   => p1581_dbg_busycmd_tgl,
      phys_dbg_fin_tgl       => p1581_dbg_fin_tgl,
      phys_dbg_pres_cnt      => p1581_dbg_pres_cnt,
      phys_dbg_wr_fin_tgl    => p1581_dbg_wr_fin_tgl,
      phys_dbg_wr_wp_tgl     => p1581_dbg_wr_wp_tgl,
      phys_dbg_wr_drop_tgl   => p1581_dbg_wr_drop_tgl
    ); -- iec_drive_inst

  --------------------------------------------------------------------------------------------------
  -- Internal 1581: controller, read-byte FIFO (GitHub issue #90) and write-byte FIFO (GitHub issue #244)
  --------------------------------------------------------------------------------------------------
  -- The controller runs on the QNICE clock (c64_clk_sd_i) with the QNICE reset c64_rst_sd_i, the bytes
  -- cross between it and the core clock through the two FIFOs. G_CAPABLE is true on every board: the
  -- menu switches the internal 1581 on, not the synthesis.
  -- Details: doc/developers/the-1581-book.md, section "Clock domains and resets"
  i_physical_1581_controller : entity work.physical_1581_controller
    generic map (
      G_CAPABLE => true
    )
    port map (
      clk_i            => c64_clk_sd_i,
      rst_i            => c64_rst_sd_i,

      -- physical mechanism pins (straight through to the MEGA65_Core ports)
      f_rdata_i        => f_rdata_i,
      f_index_i        => f_index_i,
      f_track0_i       => f_track0_i,
      f_writeprotect_i => f_writeprotect_i,
      f_diskchanged_i  => f_diskchanged_i,
      f_motora_o       => f_motora_o,
      f_selecta_o      => f_selecta_o,
      f_side1_o        => f_side1_o,
      f_stepdir_o      => f_stepdir_o,
      f_step_o         => f_step_o,
      f_density_o      => f_density_o,
      f_wgate_o        => p1581_f_wgate,
      f_wdata_o        => p1581_f_wdata,

      -- mode + maintained mechanics requests (from iec_drive)
      phys_active_i    => p1581_active,
      cia_motor_on_i   => p1581_cia_motor_on,
      cia_side_i       => p1581_cia_side,

      -- Type-I step request (toggle handshake)
      step_req_tgl_i   => p1581_step_req_tgl,
      step_outward_i   => p1581_step_outward,
      step_ack_tgl_o   => p1581_step_ack_tgl,

      -- read operation request (toggle handshake)
      rd_req_tgl_i     => p1581_rd_req_tgl,
      rd_op_i          => p1581_rd_op,
      rd_track_i       => unsigned(p1581_rd_track),
      rd_side_i        => p1581_rd_side,
      rd_sector_i      => unsigned(p1581_rd_sector),
      rd_seq_i         => p1581_rd_seq,
      rd_cancel_tgl_i  => p1581_rd_cancel_tgl,
      rd_done_tgl_o    => p1581_rd_done_tgl,
      rd_done_seq_o    => p1581_rd_done_seq,
      rd_result_o      => p1581_rd_result,
      rd_crc_err_o     => p1581_rd_crc_err,
      rd_rnf_o         => p1581_rd_rnf,
      rd_deleted_o     => p1581_rd_deleted,
      rd_c_o           => p1581_rd_c,
      rd_h_o           => p1581_rd_h,
      rd_r_o           => p1581_rd_r,
      rd_n_o           => p1581_rd_n,

      -- read-byte stream to the external dual-clock FIFO (50 MHz write side)
      byte_data_o      => p1581_fifo_wr_data,
      byte_wr_o        => p1581_fifo_wr_en,
      byte_ovf_i       => p1581_fifo_wr_full,

      -- write operation: parameters (stable with the request toggle), bytes from the write FIFO, and the
      -- levels back to iec_drive
      wr_deleted_i     => p1581_wr_deleted,
      wr_precomp_i     => p1581_wr_precomp,
      wr_precomp_mode_i=> p1581_wr_precomp_mode,
      dec_tol_off_i    => p1581_dec_tol_off,
      wbyte_data_i     => p1581_wbyte_data,
      wbyte_empty_i    => p1581_wbyte_empty,
      wbyte_rd_o       => p1581_wbyte_rd,
      wr_feed_o        => p1581_wr_feed,
      wr_lost_o        => p1581_wr_lost,
      wr_busy_o        => p1581_wr_busy,
      wr_ok_o          => p1581_wr_ok,

      -- live normalized state to the drive domain
      st_media_ready_o => p1581_media_ready,
      st_index_o       => p1581_index,
      st_track0_o      => p1581_track0,
      st_wprot_o       => p1581_wprot,
      st_change_o      => p1581_change,
      st_motor_on_o    => p1581_motor_on,
      st_head_settled_o => p1581_head_settled,
      st_head_cyl_o    => p1581_head_cyl,
      st_locked_o      => p1581_locked,

      -- read-only diagnostic taps -> physical_1581_diag
      diag_index_period_o => p1581_diag_idx_period,
      diag_index_width_o  => p1581_diag_idx_width,
      diag_index_edge_o   => p1581_diag_index_edge,
      diag_index_qual_o   => p1581_diag_index_qual,
      diag_last_gap_o     => p1581_diag_last_gap,
      diag_calc_crc_o     => p1581_diag_calc_crc,
      diag_stored_crc_o   => p1581_diag_stored_crc,
      diag_id_valid_o     => p1581_diag_id_valid,
      diag_id_crc_ok_o    => p1581_diag_id_crc_ok,
      diag_data_end_o     => p1581_diag_data_end,
      diag_data_crc_ok_o  => p1581_diag_data_crc_ok,
      diag_gap_error_o    => p1581_diag_gap_error,
      diag_runt_o         => p1581_diag_runt,
      diag_a1_candidate_o => p1581_diag_a1_candidate,
      diag_a1_reject_o    => p1581_diag_a1_reject,
      diag_a1_train_o     => p1581_diag_a1_train,
      diag_mark_fe_o      => p1581_diag_mark_fe,
      diag_mark_dam_o     => p1581_diag_mark_dam,
      diag_dam_unarmed_o  => p1581_diag_dam_unarmed,
      diag_tol_hit_o      => p1581_diag_tol_hit,
      diag_match_id_o     => p1581_diag_match_id,
      diag_dam_miss_o     => p1581_diag_dam_miss,
      diag_rd_ahead_o     => p1581_diag_rd_ahead,
      diag_rd_ahead_drop_o => p1581_diag_rd_ahead_drop,
      diag_est_o          => p1581_diag_est,
      diag_rd_phase_o     => p1581_diag_rd_phase,
      diag_step_phase_o   => p1581_diag_step_phase,
      diag_head_valid_o   => p1581_diag_head_valid,
      diag_head_dir_out_o => p1581_diag_head_dir,
      diag_rd_req_o        => p1581_diag_rd_req,
      diag_rd_req_op_o     => p1581_diag_rd_req_op,
      diag_rd_req_track_o  => p1581_diag_rd_req_trk,
      diag_rd_req_sector_o => p1581_diag_rd_req_sec,
      diag_rd_req_side_o   => p1581_diag_rd_req_side,
      diag_in_bits_o      => p1581_diag_in_bits,
      diag_out_bits_o     => p1581_diag_out_bits,

      -- write-path diagnostic taps -> physical_1581_diag (map v8)
      diag_wr_phase_o        => p1581_diag_wr_phase,
      diag_wr_session_o      => p1581_diag_wr_session,
      diag_wr_feed_o         => p1581_diag_wr_feed,
      diag_wr_abort_o        => p1581_diag_wr_abort,
      diag_wr_prec_o         => p1581_diag_wr_prec,
      diag_wr_done_o         => p1581_diag_wr_done,
      diag_wr_last_o         => p1581_diag_wr_last,
      diag_wr_bytes_o        => p1581_diag_wr_bytes,
      diag_wr_first_margin_o => p1581_diag_wr_first_margin,
      diag_wr_trk_cyc_o      => p1581_diag_wr_trk_cyc,
      diag_wr_gate_o         => p1581_diag_wr_gate,
      diag_wr_gate_cyc_o     => p1581_diag_wr_gate_cyc,
      diag_wr_words_last_o   => open,   -- = WR_GATE_CYC / 1600 for a normal session
      diag_wr_underrun_o     => p1581_diag_wr_underrun,
      diag_wr_discard_o      => p1581_diag_wr_discard,
      diag_wr_gateopen_o     => open,   -- counted per op in the diag (CNT_WR_GATE)
      diag_wr_wabort_o       => open,   -- counted per op in the diag (CNT_WR_ABORT)
      diag_wr_precnt_o       => p1581_diag_wr_precnt,
      diag_wr_pushfull_o     => p1581_diag_wr_pushfull,
      diag_wr_reason_o       => p1581_diag_wr_reason,
      diag_wr_reason_acc_o   => p1581_diag_wr_reason_acc,
      diag_wr_wflags_o       => p1581_diag_wr_wflags
    ); -- i_physical_1581_controller

  -- the two write pins come straight from the registered output stage of the writer (idle '1')
  f_wgate_o <= p1581_f_wgate;
  f_wdata_o <= p1581_f_wdata;

  i_physical_1581_rdfifo : entity work.physical_1581_rdfifo
    generic map (
      -- 512 bytes, one sector: the FIFO is a quarantine. fdc1772 presents the bytes only after the CRC of
      -- the sector was good, and drains them unseen otherwise. The controller reports a byte that does not
      -- fit as a data error, so a lost byte is never silent.
      G_AW => 9
    )
    port map (
      -- write side: controller, 50 MHz (c64_clk_sd_i)
      wr_clk_i   => c64_clk_sd_i,
      wr_rst_i   => c64_rst_sd_i,
      wr_en_i    => p1581_fifo_wr_en,
      wr_data_i  => p1581_fifo_wr_data,
      wr_full_o  => p1581_fifo_wr_full,
      wr_level_o => p1581_fifo_level,
      -- read side: core clock (fdc1772 reads at the pace of its DRQ). Reset from the same event as the
      -- write side, never by reset_core_n (see p1581_fiforst_m)
      rd_clk_i   => clk_main_i,
      rd_rst_i   => p1581_fiforst_s,
      rd_en_i    => p1581_byte_rd_en,
      rd_data_o  => p1581_byte_data,
      rd_empty_o => p1581_byte_empty
    ); -- i_physical_1581_rdfifo

  -- Write-byte FIFO (GitHub issue #244): fdc1772 pushes one byte per write of its data register, the
  -- controller takes them at disk pace. Four entries. Both sides reset from the QNICE reset like the read
  -- FIFO; the controller drains what is left after an aborted operation.
  i_physical_1581_wfifo : entity work.physical_1581_wfifo
    generic map (
      G_DW => 8,
      G_AW => 2
    )
    port map (
      -- write side: drive clock (clk_main_i, the iec_drive clock)
      wr_clk_i   => clk_main_i,
      wr_rst_i   => p1581_fiforst_s,
      wr_en_i    => p1581_wr_byte_wr,
      wr_data_i  => p1581_wr_byte_data,
      wr_full_o  => p1581_wr_fifo_full,       -- the WD's DRQ is "not full"
      wr_level_o => p1581_wr_fifo_level,
      -- read side: controller, 50 MHz (c64_clk_sd_i)
      rd_clk_i   => c64_clk_sd_i,
      rd_rst_i   => c64_rst_sd_i,
      rd_en_i    => p1581_wbyte_rd,
      rd_data_o  => p1581_wbyte_data,
      rd_empty_o => p1581_wbyte_empty,
      rd_level_o => p1581_wfifo_rd_level      -- sampled at each pop by the diag (WR_DRQ_MARGIN)
    ); -- i_physical_1581_wfifo

  --------------------------------------------------------------------------------------------------
  -- Internal 1581: diagnostic device (GitHub issues #90 and #244)
  --------------------------------------------------------------------------------------------------
  -- QNICE device C_DEV_C64_PHYS1581 = 0x0108, on the QNICE clock like the controller. It only watches,
  -- with two exceptions: WR_CTRL (word 0x9A) sets the write precompensation, and RD_CTRL (word 0xA5)
  -- switches off the tolerance of the decoder for a weak sync byte.
  -- Details: doc/developers/1581-diagnostics.md
  i_physical_1581_diag : entity work.physical_1581_diag
    port map (
      clk_i             => c64_clk_sd_i,
      rst_i             => c64_rst_sd_i,

      -- live controller state
      st_media_ready_i  => p1581_media_ready,
      st_index_i        => p1581_index,
      st_track0_i       => p1581_track0,
      st_wprot_i        => p1581_wprot,
      st_change_i       => p1581_change,
      st_motor_on_i     => p1581_motor_on,
      st_head_settled_i => p1581_head_settled,
      st_locked_i       => p1581_locked,
      st_head_cyl_i     => p1581_head_cyl,

      -- read result (latched on rd_done edge inside diag) + step handshake
      rd_done_tgl_i     => p1581_rd_done_tgl,
      rd_result_i       => p1581_rd_result,
      rd_crc_err_i      => p1581_rd_crc_err,
      rd_rnf_i          => p1581_rd_rnf,
      rd_deleted_i      => p1581_rd_deleted,
      rd_c_i            => p1581_rd_c,
      rd_h_i            => p1581_rd_h,
      rd_r_i            => p1581_rd_r,
      rd_n_i            => p1581_rd_n,
      step_ack_tgl_i    => p1581_step_ack_tgl,

      -- controller diagnostic observation taps
      diag_in_bits_i      => p1581_diag_in_bits,
      diag_out_bits_i     => p1581_diag_out_bits,
      diag_index_period_i => p1581_diag_idx_period,
      diag_index_width_i  => p1581_diag_idx_width,
      diag_last_gap_i     => p1581_diag_last_gap,
      diag_calc_crc_i     => p1581_diag_calc_crc,
      diag_stored_crc_i   => p1581_diag_stored_crc,
      diag_index_edge_i   => p1581_diag_index_edge,
      diag_index_qual_i   => p1581_diag_index_qual,
      diag_id_valid_i     => p1581_diag_id_valid,
      diag_id_crc_ok_i    => p1581_diag_id_crc_ok,
      diag_data_end_i     => p1581_diag_data_end,
      diag_data_crc_ok_i  => p1581_diag_data_crc_ok,
      diag_gap_error_i    => p1581_diag_gap_error,
      diag_est_i          => p1581_diag_est,
      diag_rd_phase_i     => p1581_diag_rd_phase,
      diag_step_phase_i   => p1581_diag_step_phase,
      diag_head_valid_i   => p1581_diag_head_valid,
      diag_head_dir_out_i => p1581_diag_head_dir,

      -- image drives busy or holding unsaved data (synchronized in img_busy_sync_proc)
      img_drive_busy_i    => img_busy_sd_s,

      -- requests of the WD1772 model, for the trace ring
      rd_req_evt_i        => p1581_diag_rd_req,
      rd_req_op_i         => p1581_diag_rd_req_op,
      rd_req_track_i      => p1581_diag_rd_req_trk,
      rd_req_sector_i     => p1581_diag_rd_req_sec,
      rd_req_side_i       => p1581_diag_rd_req_side,

      -- delivery of the read bytes: the toggles are synchronized in p1581_dbg_sync_proc, the rest is on
      -- the QNICE clock
      dbg_lost_i          => p1581_dbg_lost_sd_s,
      dbg_drain_i         => p1581_dbg_drain_sd_s,
      dbg_staledone_i     => p1581_dbg_staledone_sd_s,
      dbg_busycmd_i       => p1581_dbg_busycmd_sd_s,
      dbg_fin_i           => p1581_dbg_fin_sd_s,
      dbg_pres_cnt_i      => unsigned(p1581_dbg_pres_cnt),
      fifo_level_i        => p1581_fifo_level,
      runt_i              => p1581_diag_runt,
      a1_candidate_i      => p1581_diag_a1_candidate,
      a1_span_reject_i    => p1581_diag_a1_reject,
      a1_train_i          => p1581_diag_a1_train,
      mark_fe_i           => p1581_diag_mark_fe,
      mark_dam_i          => p1581_diag_mark_dam,
      dam_unarmed_i       => p1581_diag_dam_unarmed,
      tol_hit_i           => p1581_diag_tol_hit,
      match_id_i          => p1581_diag_match_id,
      dam_miss_i          => p1581_diag_dam_miss,

      -- read-ahead buffer (GitHub issue #257)
      diag_rd_ahead_i      => p1581_diag_rd_ahead,
      diag_rd_ahead_drop_i => p1581_diag_rd_ahead_drop,

      -- write path (GitHub issue #244): controller, pins, write FIFO and the three write toggles of fdc1772
      diag_wr_phase_i        => p1581_diag_wr_phase,
      diag_wr_session_i      => p1581_diag_wr_session,
      diag_wr_feed_i         => p1581_diag_wr_feed,
      diag_wr_abort_i        => p1581_diag_wr_abort,
      diag_wr_prec_i         => p1581_diag_wr_prec,
      diag_wr_done_i         => p1581_diag_wr_done,
      diag_wr_last_i         => p1581_diag_wr_last,
      diag_wr_bytes_i        => p1581_diag_wr_bytes,
      diag_wr_first_margin_i => p1581_diag_wr_first_margin,
      diag_wr_trk_cyc_i      => p1581_diag_wr_trk_cyc,
      diag_wr_gate_i         => p1581_diag_wr_gate,
      diag_wr_gate_cyc_i     => p1581_diag_wr_gate_cyc,
      diag_wr_underrun_i     => p1581_diag_wr_underrun,
      diag_wr_discard_i      => p1581_diag_wr_discard,
      diag_wr_precnt_i       => p1581_diag_wr_precnt,
      diag_wr_pushfull_i     => p1581_diag_wr_pushfull,
      diag_wr_reason_i       => p1581_diag_wr_reason,
      diag_wr_reason_acc_i   => p1581_diag_wr_reason_acc,
      diag_wr_wflags_i       => p1581_diag_wr_wflags,
      wr_busy_i              => p1581_wr_busy,
      wr_ok_i                => p1581_wr_ok,
      f_wgate_i              => p1581_f_wgate,
      f_wdata_i              => p1581_f_wdata,
      wr_pop_i               => p1581_wbyte_rd,
      wr_fifo_level_i        => p1581_wfifo_rd_level,
      dbg_wr_fin_i           => p1581_dbg_wr_fin_sd_s,
      dbg_wr_wp_i            => p1581_dbg_wr_wp_sd_s,
      dbg_wr_drop_i          => p1581_dbg_wr_drop_sd_s,
      wr_precomp_mode_o      => p1581_wr_precomp_mode,
      dec_tol_off_o          => p1581_dec_tol_off,

      -- QNICE interface (from mega65.vhd core_specific_devices decode)
      qnice_ce_i        => phys_diag_ce_i,
      qnice_we_i        => phys_diag_we_i,
      qnice_addr_i      => phys_diag_addr_i,
      qnice_data_i      => phys_diag_data_i,
      qnice_data_o      => phys_diag_data_o
    ); -- i_physical_1581_diag

  -- 16 MHz chip enable for the IEC drives, so that ph2_r and ph2_f can be 1 MHz (C1541's CPU runs with 1 MHz)
  -- Fractional counter like drive_ce in MiSTer's c64.sv, with clk_main_speed_i as the modulus, so that the
  -- 16 MHz are right in PAL and in NTSC (the 1581 divides them down to 2 MHz for its 6502). Like in MiSTer
  -- there is no reset: the drives have their own, and the GEOS RTC (rtcf83_inst) counts these pulses also
  -- while the C64 is held in reset.
  --
  -- It is important that also in the HDMI-Flicker-Free-mode we are using the vanilla clock speed given by
  -- CORE_CLK_SPEED_PAL (or CORE_CLK_SPEED_NTSC) and not a speed-adjusted version of this speed. Reason:
  -- Otherwise the drift-compensation in iec_drive_ce_proc would compensate for the flicker-free clock and
  -- keep the chip enable at exactly 16 MHz even though the C64 itself runs slower or faster. This leads to
  -- a different frequency ratio C64 vs 1541 and therefore to incompatibilities such as the one described
  -- in this GitHub issue: https://github.com/MJoergen/C64MEGA65/issues/2
  -- Details: doc/developers/drives.md, section "The clock of the drives"
  iec_drive_ce_proc : process (all)
    variable msum, nextsum : integer;
  begin
    msum    := clk_main_speed_i;
    nextsum := iec_dce_sum + 16000000;

    if rising_edge(clk_main_i) then
      iec_drive_ce <= '0';
      iec_dce_sum  <= nextsum;
      if nextsum >= msum then
        iec_dce_sum  <= nextsum - msum;
        iec_drive_ce <= '1';
      end if;
    end if;
  end process iec_drive_ce_proc;

  vdrives_inst : entity work.vdrives
    generic map (
      VDNUM => G_VDNUM, -- amount of virtual drives
      BLKSZ => 1        -- 1 = 256 bytes block size
    )
    port map (
      clk_qnice_i      => c64_clk_sd_i,
      clk_core_i       => clk_main_i,
      reset_core_i     => not reset_core_n,

      -- "Unmount on reset" (GitHub issue #93): a drive whose bit is 0 keeps its image across a soft reset
      -- and across the hard reset of the PRG loader. Every other hard reset unmounts (one of the users of
      -- hard_reset_n, see RESET SEMANTICS and drive_hard_reset_proc).
      unmount_on_reset_i => drive_unmount_i,
      reset_hard_core_i  => (not hard_reset_n) and drive_hard_reset,

      -- MiSTer's "SD config" interface, which runs in the core's clock domain
      img_mounted_o    => iec_img_mounted,
      img_readonly_o   => iec_img_readonly,
      img_size_o       => iec_img_size,
      img_type_o       => iec_img_type,   -- 00=1541 emulated GCR(D64), 01=1541 real GCR mode (G64,D64), 10=1581 (D81)

      -- While "img_mounted_o" needs to be strobed, "drive_mounted" latches the strobe in the core's clock domain,
      -- so that it can be used for resetting (and unresetting) the drive.
      drive_mounted_o  => vdrives_mounted,

      -- Cache output signals: The dirty flags is used to enforce data consistency
      -- (for example by ignoring/delaying a reset or delaying a drive unmount/mount, etc.)
      -- and to signal via "the yellow led" to the user that the cache is not yet
      -- written to the SD card, i.e. that writing is in progress
      cache_dirty_o    => cache_dirty,
      cache_flushing_o => open,

      -- MiSTer's "SD block level access" interface, which runs in QNICE's clock domain
      -- using dedicated signal on Mister's side such as "clk_sys"
      sd_lba_i         => iec_sd_lba,
      sd_blk_cnt_i     => iec_sd_blk_cnt, -- number of blocks-1
      sd_rd_i          => iec_sd_rd,
      sd_wr_i          => iec_sd_wr,
      sd_ack_o         => iec_sd_ack,

      -- MiSTer's "SD byte level access": the MiSTer components use a combination of the drive-specific sd_ack and the sd_buff_wr
      -- to determine, which RAM buffer actually needs to be written to (using the clk_qnice_i clock domain)
      sd_buff_addr_o   => iec_sd_buf_addr,
      sd_buff_dout_o   => iec_sd_buf_data_in,
      sd_buff_din_i    => iec_sd_buf_data_out,
      sd_buff_wr_o     => iec_sd_buf_wr,

      -- QNICE interface (MMIO, 4k-segmented)
      -- qnice_addr is 28-bit because we have a 16-bit window selector and a 4k window: 65536*4096 = 268.435.456 = 2^28
      qnice_addr_i     => c64_qnice_addr_i,
      qnice_data_i     => c64_qnice_data_i,
      qnice_data_o     => c64_qnice_data_o,
      qnice_ce_i       => c64_qnice_ce_i,
      qnice_we_i       => c64_qnice_we_i
    ); -- vdrives_inst

  --------------------------------------------------------------------------------------------------
  -- RAM used by the REU inside i_main
  --------------------------------------------------------------------------------------------------

  -- Consists of a three-stage pipeline:
  -- 1) main2hr_avm_fifo (in mega65.vhd) does the CDC using a FIFO (as the name suggests) by utilizing the
  --    Xilinx specific "xpm_fifo_axis": It connects to the raw HyperRAM Avalon Memory Mapped interface that
  --    M2M's arbiter offers and converts the signals into the core's clock domain
  -- 2) avm_cache_inst optimizes latency, particularly for longer, subsequent RAM accesses
  -- 3) reu_mapper_inst: Converts the Avalon interface into the interface that the REU expects PLUS
  --    it includes an optimization ("hack") that ensures that the REU is cycle accurate
  -- The result of stage (3) goes to MiSTer's reu_inst. Details: doc/developers/simulated-reu.md
  reu_mapper_inst : entity work.reu_mapper
    generic map (
      G_BASE_ADDRESS => X"0" & C_HMAP_REU & X"000"
    )
    port map (
      clk_i               => clk_main_i,
      rst_i               => not reset_core_n,
      reu_ext_cycle_i     => sim_ext_cycle,
      reu_ext_cycle_o     => sim_reu_cycle,
      reu_addr_i          => sim_reu_addr,
      reu_dout_i          => sim_reu_dout,
      reu_din_o           => sim_reu_din,
      reu_we_i            => sim_reu_we,
      reu_cs_i            => sim_reu_cs,
      avm_write_o         => map_write,
      avm_read_o          => map_read,
      avm_address_o       => map_address,
      avm_writedata_o     => map_writedata,
      avm_byteenable_o    => map_byteenable,
      avm_burstcount_o    => map_burstcount,
      avm_readdata_i      => map_readdata,
      avm_readdatavalid_i => map_readdatavalid,
      avm_waitrequest_i   => map_waitrequest
    ); -- reu_mapper_inst

  avm_cache_inst : entity work.avm_cache
    generic map (
      G_CACHE_SIZE   => 8,
      G_ADDRESS_SIZE => 32,
      G_DATA_SIZE    => 16
    )
    port map (
      clk_i                 => clk_main_i,
      rst_i                 => not reset_core_n,
      s_avm_waitrequest_o   => map_waitrequest,
      s_avm_write_i         => map_write,
      s_avm_read_i          => map_read,
      s_avm_address_i       => map_address,
      s_avm_writedata_i     => map_writedata,
      s_avm_byteenable_i    => map_byteenable,
      s_avm_burstcount_i    => map_burstcount,
      s_avm_readdata_o      => map_readdata,
      s_avm_readdatavalid_o => map_readdatavalid,
      m_avm_waitrequest_i   => avm_waitrequest_i,
      m_avm_write_o         => avm_write_o,
      m_avm_read_o          => avm_read_o,
      m_avm_address_o       => avm_address_o,
      m_avm_writedata_o     => avm_writedata_o,
      m_avm_byteenable_o    => avm_byteenable_o,
      m_avm_burstcount_o    => avm_burstcount_o,
      m_avm_readdata_i      => avm_readdata_i,
      m_avm_readdatavalid_i => avm_readdatavalid_i
    ); -- avm_cache_inst

  -- Instantiate the PCF8583 RTC I2C emulator: GEOS uses it to read the date and time.
  --
  -- The chip is wired to the cassette port: the C64 clocks I2C out via the cassette write line (SCL) and
  -- the cassette motor line (SDA out) and reads the answer back via the cassette sense line (SDA in). The
  -- sense line is also how the C64 detects a datasette, so a connected RTC makes every program believe
  -- that a tape is attached. That broke demos, games and the TRAP16/TRAP17 tests of the C64 Emulator Test
  -- Suite, which is why the RTC is a menu option and off by default: then the sense line is held at '1'.
  -- See GitHub issues #133, #164 and #187.
  --
  -- Like in MiSTer (rtcF83 #(16000000, 0) with .ce(drive_ce)), rtcF83.sv counts the 16 MHz pulses of
  -- iec_drive_ce, which are right in PAL and NTSC and keep running while the C64 is in reset.
  rtcf83_inst : component rtcf83
    generic map (
      CLOCK_RATE => 16_000_000,
      HAS_RAM    => 0
    )
    port map (
      clk   => clk_main_i,
      ce    => iec_drive_ce,
      reset => reset_hard_i,
      rtc   => rtc_i,
      scl_i => cass_write,
      sda_i => cass_motor,
      sda_o => rtcf83_sda
    ); -- rtcF83_inst

  cass_rtc   <= not (rtcf83_sda and cass_motor);
  cass_sense <= cass_rtc when c64_rtc_geos_i = '1' else '1';

end architecture synthesis;
