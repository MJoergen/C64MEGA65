----------------------------------------------------------------------------------
-- Commodore 64 for MEGA65
--
-- Wrapper for the MiSTer core that runs exclusively in the core's clock domain
--
-- based on C64_MiSTer by the MiSTer development team
-- port done by MJoergen and sy2002 in 2023 and licensed under GPL v3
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

    -- Soft-reset that comes from the MEGA65's reset button or from the
    -- QNICE M2M$CSR_RESET reset pulse but not from sw_cartridge_wrapper. Used
    -- in the auto-reset scenarios where toggling SIMREU or switching between
    -- the hardware expansion slot and SIMCRT triggers an auto-reset. We need
    -- this to reliably start the SIMCRT cartridges after such an auto-reset.
    cart_soft_reset_i      : in    std_logic;
    cart_soft_reset_o      : out   std_logic;  -- gated by prevent_reset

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
    -- c64_ntsc_i: PAL/NTSC switch: selects the VIC-II (6569 or 6567R8), the CIA TOD reference (50 or 60 Hz)
    --    and the video_sync geometry; every change triggers the mode-change reset (mode_change_reset_proc)
    -- clk_main_speed_i: The core's clock speed depends on mode and needs to be very exact for avoiding clock drift.
    --    It is always the vanilla speed of the active standard (CORE_CLK_SPEED_PAL or CORE_CLK_SPEED_NTSC),
    --    also while the HDMI flicker-free clock is running, and it changes in the same cycle as c64_ntsc_i
    -- video_retro15kHz_i: Analog video output configuration: Horizontal sync frequency: '0'=30 kHz ("normal" on "modern" analog monitors), '1'=retro 15 kHz
    c64_ntsc_i             : in    std_logic;                    -- 0 = PAL mode (6569), 1 = NTSC mode (6567R8)
    clk_main_speed_i       : in    natural;
    video_retro15khz_i     : in    std_logic;

    -- Turbo mode (GitHub issue #87), encoded like the turbo_mode and turbo_speed ports of the MiSTer core:
    -- c64_turbo_mode_i: bit 0 = C128 (turbo while a program sets bit 0 of $D030), bit 1 = Smart (turbo except
    --    for 0.5 s after any IEC clock activity, see turbo_smart_iec_detector_proc), "00" = Off.
    --    A change never resets the C64 and takes effect within one 1 MHz cycle.
    -- c64_turbo_speed_i: "00" = 2x, "01" = 3x, "10" = 4x (up to 2, 3 or 4 CPU accesses per 1 MHz cycle)
    c64_turbo_mode_i       : in    std_logic_vector(1 downto 0); -- bit 0 = C128, bit 1 = Smart, "00" = Off
    c64_turbo_speed_i      : in    std_logic_vector(1 downto 0); -- "00" = 2x, "01" = 3x, "10" = 4x

    -- SID and CIA versions
    c64_sid_ver_i          : in    std_logic_vector(1 downto 0); -- SID version, 0=6581, 1=8580, low bit = left SID
    c64_sid_port_i         : in    unsigned(2 downto 0);         -- Right SID Port: 0=same as left, 1=DE00, 2=D420, 3=D500, 4=DF00
    c64_cia_ver_i          : in    std_logic;                    -- CIA version: 0=6526 "old", 1=8521 "new"

    -- GEOS Real-Time-Clock: the emulated PCF8583 hangs off the cassette port, so switching it on
    -- makes the C64 see a datasette. That breaks software which expects an empty tape port, which
    -- is why this is an OSM option that defaults to off. See issues #133, #164 and #187.
    c64_rtc_geos_i         : in    std_logic;                    -- 1 = connect the RTC to the cassette port

    -- Master volume from the OSM "Volume" slider (5% steps): 0..20 = 0%..100%.
    -- Applied as a perceptual, loudness-linear attenuation to the final audio
    -- mix below, so it affects the HDMI and the analog audio output equally.
    audio_volume_i         : in    natural range 0 to 20;

    -- Stereo Mix from the OSM "Stereo: %s" submenu inside the Volume submenu (issue #247), in
    -- MiSTer's AUDIO_MIX encoding: "00" = Full Stereo (no mix), "01" = Wide Stereo (25%),
    -- "10" = Narrow Stereo (50%), "11" = Mono (100%). Applied in front of the master volume.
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

    -- Configurable keyboard shortcuts (GitHub issue #142): bit n = '1' means that the function key F(9+n)
    -- is configured as the freezer key: bit 0 = F9, 1 = F10, 2 = F11, 3 = F12, 4 = F13, 5 = F14 (F10, F12
    -- and F14 are Shift+F9, Shift+F11 and Shift+F13). The default configuration is F9 = Freeze.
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

    -- Per-drive mode from the "Drive Settings" OSM submenu (issues #90 and #93),
    -- 2 bits per drive: "00" = Disk Image: If mounted, "01" = Disk Image: Always,
    -- "10" = Internal 1581 (this drive is backed by the real internal 3.5" DD
    -- floppy; the Shell enforces at most one drive in this state), "11" = Off
    -- (drive held in reset so its IEC device number stays free for the hardware
    -- IEC port). drive_unmount_i = 1 keeps the pre-V6 behavior of unmounting the
    -- drive's disk image on a soft core reset; 0 keeps the image mounted (hard
    -- resets always unmount, see vdrives_inst).
    drive_mode_i           : in    std_logic_vector(2 * G_VDNUM - 1 downto 0);
    drive_unmount_i        : in    std_logic_vector(G_VDNUM - 1 downto 0);

    -- MEGA65 physical internal 1581 (issues #90 and #244): one drive backed by
    -- the real internal 3.5" DD floppy, read and write. The physical controller
    -- runs in the QNICE 50 MHz clock domain (c64_clk_sd_i); c64_rst_sd_i is its
    -- reset. The f_* pins connect ONLY to the controller; f_wgate_o / f_wdata_o
    -- come straight from the registered output stage of its writer (idle '1').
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

    -- Physical internal 1581 QNICE diagnostic device (issues #90 and #244;
    -- C_DEV_C64_PHYS1581 = 0x0108). Same QNICE 50 MHz domain (c64_clk_sd_i) as
    -- the controller, so no CDC. Observational, no wait-state; the only
    -- writable word is WR_CTRL (0x9A, precomp override), writes elsewhere are
    -- ignored.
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

    -- Ethernet interface
    eth_rx_ready_o         : out   std_logic;                     -- One-cycle strobe per received byte
    eth_rx_valid_i         : in    std_logic;                     -- One-cycle strobe per received byte
    eth_rx_last_i          : in    std_logic;                     -- Last byte of frame
    eth_rx_data_i          : in    std_logic_vector(7 downto 0);  -- Received byte
    eth_tx_ready_i         : in    std_logic;                     -- Pulses '1' on the byte-boundary cycle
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
  -- SIGNAL-FAMILY LEGEND (read this before the declarations below)
  --------------------------------------------------------------------------------------------------
  --
  -- Signals in this architecture are grouped by name prefix. Each family has its own direction and
  -- polarity conventions; the prefix tells you which "world" a signal lives in:
  --
  --   core_*        MiSTer C64 core side (fpga64_sid_iec). Bus-access decodes/strobes are
  --                 ACTIVE-HIGH (core_roml, core_romh, core_ioe [= IO1 = $DExx],
  --                 core_iof [= IO2 = $DFxx], core_ba, core_dma); the genuinely low-active lines
  --                 carry _n (core_irq_n, core_nmi_n, core_exrom_n, core_game_n).
  --
  --   cart_out_* /  Physical Expansion Port (connector-pin) side. cart_out_* is driven OUT toward
  --   cart_in_*     the pin (or the core-side decode of such an access); cart_in_* is sensed IN from
  --                 the pin. Suffix _n = active-low (the slash lines /ROML /ROMH /IO1 /IO2 /DMA
  --                 /RESET /GAME /EXROM /NMI /IRQ); _q = registered, the register nearest the
  --                 connector except for /ROML, /ROMH, /IO1 and /IO2, which pass a second register
  --                 cart_pin_*_n_q (asserted one tick after the address, issue #259);
  --                 bare = combinational / core-facing. Pipeline shape:
  --                     core --> cart_out_X  --(flop)--> cart_out_X_q --> pin
  --                     core --> cart_out_X_n --(flop)--> cart_out_X_n_q --(flop)--> cart_pin_X_n_q --> pin
  --                     pin  --> cart_in_X_q --(gate)--> cart_in_X    --> core
  --
  --   cart_*_i /    The actual entity PORTS to the level-shifted connector (wired up in mega65.vhd).
  --   cart_*_o /    cart_*_oe_o is the output-enable: '1' drives the pin, '0' tristates / senses it.
  --   cart_*_oe_o
  --
  --   crt_*         Simulated ".crt" cartridge path (SIMCRT): BRAM bank-cache data, exrom/game,
  --                 IO write-enables. Fed from sw_cartridge_wrapper / cartridge.vhd in mega65.vhd.
  --
  --   reu_* /       Simulated 1750 REU. reu_dma_* = DMA between MiSTer's reu and the C64 core;
  --   sim_reu_* /   sim_reu_* = reu <-> reu_mapper; map_* = the reu_mapper <-> avm_cache Avalon
  --   map_*         bridge out to HyperRAM (see the avm_* top-level ports).
  --
  --   c64_iec_* /   Serial IEC bus (all lines low-active, hence the ANDing). c64_iec_* = the C64
  --   iec_* /       core's bus lines; hw_iec_* = sensed from the hardware CBM-488 port; iec_* = the
  --   hw_iec_*      simulated drives plus the SD/mount interface and the hardware-port entity ports.
  --
  --   c64_ram_* /   The core's external RAM bus, the raw (unprocessed, pre-scaler) video output, and
  --   vga_* /       the SID audio. NB: vga_* is just pre-pipeline RGB and feeds BOTH the analog VGA
  --   audio_*       and the HDMI path downstream, despite the name.
  --
  --   Resets: see the RESET SEMANTICS block further down. reset_core_n is the go-to reset for this
  --   file; NEVER use reset_soft_i / reset_hard_i directly.
  --------------------------------------------------------------------------------------------------

  -- Generic MiSTer C64 signals
  signal   c64_pause     : std_logic;
  signal   c64_drive_led : std_logic_vector(G_VDNUM - 1 downto 0);

  -- Error indication of the 1581 engines (issue #257): the 1581 DOS blinks its POWER LED (CIA PA5)
  -- while an error is pending. c1581_error_led turns that into "blinks and is lit right now", and
  -- the drive LED of the MEGA65 shows it in addition to the activity (see drive_led_o).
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

  -- Master-volume LUT (used by audio_volume_proc): perceptual, loudness-linear
  -- attenuation for the OSM "Volume" slider. Each 5% step is a 5 percentage-point
  -- change in *perceived* loudness, so 50% sounds half as loud as 100% (-10 dB),
  -- 25% a quarter (-20 dB), and so on. The amplitude gain therefore follows
  -- (percent/100)^1.661, stored here as unsigned Q15 (0x8000 = gain 1.0).
  -- Index 0 = 0% (mute) .. index 20 = 100% (bit-transparent). Generated by
  -- M2M/rom/tests/menu_test.py's LUT derivation; keep in sync with the slider.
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

  -- Per-drive decode of drive_mode_i (see the port comment; issues #90 and #93).
  -- All in the main clock domain (drive_mode_i is derived from CDC-d OSM bits).
  signal   drv_mode_if_mounted : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   drv_mode_off        : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   phys_1581_en        : std_logic_vector(G_VDNUM - 1 downto 0);

  -- Physical-mode switch sequencer (issue #93): iec_drive's physical_mode input
  -- gets the SEQUENCED vector phys_1581_en_q, which is forced to all-zeros for
  -- C_PHYS_SWITCH_GAP cycles whenever the decoded vector changes. The all-zero
  -- gap (~8 us, invisible to the C64 and to the 1581 DOS) guarantees that the
  -- 50 MHz physical_1581_controller sees its enable drop on EVERY source
  -- switch -- re-arming its conservative disk-change latch and idling its FSMs
  -- -- and that the phys mux select inside c1581_multi never moves while any
  -- drive engine observes live phys signals. This holds by construction,
  -- independent of the order in which the Shell flips the OSM bits.
  constant C_PHYS_SWITCH_GAP   : natural := 255;
  signal   phys_switch_cnt     : natural range 0 to C_PHYS_SWITCH_GAP := 0;
  signal   phys_1581_en_oh     : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   phys_1581_en_d      : std_logic_vector(G_VDNUM - 1 downto 0) := (others => '0');
  signal   phys_1581_en_q      : std_logic_vector(G_VDNUM - 1 downto 0) := (others => '0');

  -- Per-drive image-drive busy/dirty flags for the source-toggle idle-gate (issues #90
  -- and #93): drive LED (activity of the 1541 and 1581 image engines, incl. WD1772
  -- command-busy) OR that drive's dirty write-back cache. Per drive, so the Shell can
  -- scope its mode-change gate to the drive that is actually being changed (hardware-
  -- testing finding: a global gate let drive 9's lingering physical activity veto
  -- harmless drive-8 mode changes). Generated in the main clock domain, 2-FF-synced
  -- into the 50 MHz diag domain (c64_clk_sd_i) where the QNICE Shell reads it as a level.
  signal   img_drive_busy   : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   img_busy_sd_m    : std_logic_vector(G_VDNUM - 1 downto 0);
  signal   img_busy_sd_s    : std_logic_vector(G_VDNUM - 1 downto 0);

  -- Read-side reset for the physical-1581 read FIFO: the SAME reset event as the
  -- write side (c64_rst_sd_i = QNICE/framework reset), 2-FF-synchronized into the
  -- read clock domain (clk_main_i). Both Gray-pointer pairs of an async FIFO must
  -- reset from ONE common event or the pointers desynchronize permanently; a
  -- core-only reset (reset_core_n) must NOT reset either side -- residual bytes
  -- after an aborted operation are drained by the WD front end (fdc1772) instead.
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

  -- Upstream M2M issue #57: an UNPACKED SystemVerilog array port ("sd_lba[NDR]" is
  -- [0:NDR-1], ascending) that is associated with a VHDL "downto" array actual gets its
  -- elements cross-wired in mixed-language elaboration (elements match leftmost-to-
  -- leftmost), so with two drives each drive would read/write the track the OTHER drive
  -- addressed -- observed in the wild in the MegaPET core. Therefore the three unpacked
  -- array outputs of iec_drive.sv are bound to ASCENDING-range signals (leftmost-to-
  -- leftmost = index-preserving) and copied per element in iec_sd_order_gen below.
  signal   iec_sd_lba_sv       : vd_vec_array(0 to G_VDNUM - 1)(31 downto 0);
  signal   iec_sd_blk_cnt_sv   : vd_vec_array(0 to G_VDNUM - 1)( 5 downto 0);
  signal   iec_sd_buf_dout_sv  : vd_vec_array(0 to G_VDNUM - 1)( 7 downto 0);
  signal   iec_par_stb_in      : std_logic;
  signal   iec_par_stb_out     : std_logic;
  signal   iec_par_data_in     : std_logic_vector(7 downto 0);
  signal   iec_par_data_out    : std_logic_vector(7 downto 0);

  --------------------------------------------------------------------------------------------------
  -- Physical internal 1581 ABI (issue #90)
  --------------------------------------------------------------------------------------------------
  -- Intermediate signals bridging the SystemVerilog iec_drive (all ports appear
  -- as std_logic / std_logic_vector on the VHDL side) with the VHDL
  -- physical_1581_controller (numeric_std.unsigned data buses) and the dual-clock
  -- read FIFO. Each signal is typed to match its DRIVER, so the only type
  -- conversions needed are on the CONSUMER (input-side) associations.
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

  -- fdc1772 delivery-v2 diagnostic taps (issue #90 round 10). The five event
  -- toggles are generated in the drive clock domain (clk_main_i) and 2-FF-synced
  -- below into the 50 MHz diag domain (c64_clk_sd_i), same precedent as
  -- img_drive_busy: a toggle is a slow, quasi-static level, so a plain 2-FF sync
  -- is sufficient and each edge marks exactly one event. p1581_dbg_pres_cnt is
  -- NOT synced: it is quasi-static long before (and after) its fin toggle and is
  -- captured inside physical_1581_diag on the synced fin edge.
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
  -- issue #244: the three write-path event toggles of fdc1772 (drive clock),
  -- 2-FF-synced like the five above and counted in the diag (map v8)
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

  -- Physical write path (issue #244, WRITE-SPEC 5.2). The write request rides on
  -- the read request channel (p1581_rd_op = WROP_*); deleted/precomp are
  -- quasi-static with it, like p1581_rd_track/_sector. The data bytes cross from
  -- the drive clock (clk_main_i) to the 50 MHz controller through
  -- physical_1581_wfifo; full/level are native on the drive side (the DRQ
  -- source), the read side is first-word-fall-through. feed/lost/busy are 50 MHz
  -- levels, 2-FF-synced inside fdc1772.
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

  -- physical_1581 read-only diagnostics (issue #90): controller diag_* taps and
  -- the two previously-open st_* outputs, fed to physical_1581_diag (device 0x0108).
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
  signal   p1581_diag_est        : unsigned(11 downto 0); -- adaptive quantiser half-cell estimate, Q8.4 (round 12)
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

  -- Turbo mode (issue #87): Smart disk-activity detector (turbo_smart_iec_detector_proc).
  -- turbo_disk_access = '1' while there was IEC clock activity within the last 0.5 s; it switches
  -- the Smart mode back to 1 MHz. hw_iec_clk_n_in comes straight from the asynchronous pin of the
  -- hardware IEC port (handle_hardware_iec_proc), so the detector reads it through its own 2-FF
  -- synchronizer (hw_iec_clk_n_d, hw_iec_clk_n_sync); the existing IEC paths stay untouched.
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
  -- Three-tier reset hierarchy (each tier strictly contains the one below):
  --    long  MEGA65 reset button (>= 1.5 s) => framework reset_m2m_n  (asserts reset_hard_i)
  --    short MEGA65 reset button            => framework reset_core_n (asserts reset_soft_i + hr_rst)
  --    QNICE Shell M2M$CSR_RESET pulse      => reset_soft_i only (no hr_rst, no AV-pipeline glitch)
  -- The QNICE pulse (issued via the RESET_CORE helper in CORE/m2m-rom/m2m-rom.asm) is intentionally
  -- a strict subset of a short button press: it soft-resets the C64 only and does not disturb the
  -- ASCAL/HDMI pipeline, so OSM-driven resets (kernal swap, EXP_PORT/REU toggle, .crt mount) keep
  -- the picture stable. See the routing in M2M/vhdl/top_mega65-r{3,4,5,6}.vhd and the rationale
  -- comment in M2M/vhdl/QNICE/qnice.vhd:96-110.
  --
  -- When pulsing reset_soft_i from the outside (mega65.vhd), then you need to ensure that this
  -- pulse is at least 32 clock cycles long. Currently (see mega65.vhd) there are three sources that
  -- trigger reset_soft_i: The M2M reset manager, sw_cartridge_wrapper, and the QNICE Shell's
  -- M2M$CSR_RESET write pulse (via RESET_CORE in CORE/m2m-rom/m2m-rom.asm, which inserts a small
  -- QNICE delay loop between the OR/AND CSR writes to widen the pulse to >= 64 main_clk cycles
  -- after the 2-stage CDC in framework.vhd). All three sources honor the 32-cycle minimum.
  --
  -- A fourth source of soft resets lives inside main.vhd: the mode-change reset (mode_change_reset_proc).
  -- Every change of c64_ntsc_i (PAL <-> NTSC, including the change that happens when the Shell restores a
  -- saved NTSC setting after power-on) produces exactly one mode_reset pulse of C_MODE_RST_LEN = 1024
  -- cycles, so that the KERNAL re-runs its PAL/NTSC detection ($02A6) under the new VIC-II and clock.
  -- mode_reset joins hard_reset_proc next to reset_soft_i (it pulls reset_core_n low, never hard_reset_n)
  -- and cart_soft_reset (re-initializes the simulated cartridge). The other soft resets are silently
  -- dropped while prevent_reset = '1'; the mode-change reset is deferred instead and fires as soon as
  -- prevent_reset = '0', because a lost mode-change reset would leave the KERNAL in the wrong region.
  -- For the same reason a pulse that is running when prevent_reset rises is aborted and re-armed: the
  -- C64 always gets one complete C_MODE_RST_LEN pulse after the write-back.
  --
  -- Changes of the turbo settings (c64_turbo_mode_i, c64_turbo_speed_i, issue #87) never reset the C64:
  -- the core picks them up at its next turbo decision, i.e. within one 1 MHz cycle.
  --
  -- A reset that is coming from a hardware cartridge via cart_in_reset_n_q (which is low active) is treated
  -- just like reset_soft_i. We can assume that the pulse will be long enough because cartridges are
  -- aware of minimum reset durations. (Example: The EF3 pulses the reset for 7xphi2, which is way longer
  -- then 32 cycles.)
  --
  -- CAUTION: NEVER DIRECTLY USE THE INPUT SIGNALS
  --       reset_soft_i and
  --       reset_hard_i
  -- IN MAIN.VHD AS YOU WILL RISK DATA CORRUPTION!
  -- Exceptions are the processes "hard_reset" and "handle_cartridge_triggered_resets",
  -- which "know what they are doing". (mode_change_reset_proc is no exception: it only reads
  -- c64_ntsc_i and prevent_reset, and hard_reset_proc turns its mode_reset into a protected reset.)
  --
  -- The go-to signal for all standard reset situations within main.vhd:
  --       reset_core_n
  -- To prevent data corruption, there is a protected version of reset_soft_i called reset_core_n.
  -- Data corruption can for example occur, when a user presses the reset button while a simulated
  -- disk drive is still writing to the disk image on the SD card. Therefore reset_core_n is
  -- protected by using the signal prevent_reset.
  --
  -- hard_reset_n IS NOT MEANT TO BE USED IN MAIN.VHD
  -- with the exception of the "cpu_data_in", the reset input of "cartridge_inst" and the
  -- reset_hard_core_i input of vdrives_inst (a hard reset must always unmount the disk
  -- images, even for drives whose "Unmount on reset" OSM setting is off).
  signal   reset_core_n     : std_logic                            := '1';
  signal   reset_core_int_n : std_logic                            := '1';
  signal   hard_reset_n     : std_logic                            := '1';

  constant C_HARD_RST_DELAY : natural                              := 100_000; -- roundabout 1/30 of a second
  signal   hard_rst_counter : natural                              := 0;
  signal   hard_reset_n_d   : std_logic                            := '1';
  signal   cold_start_done  : std_logic                            := '0';

  -- Mode-change reset (issue #181): PAL <-> NTSC switches re-run the KERNAL's region detection.
  -- C_MODE_RST_LEN must be >= 32 (RESET SEMANTICS) and long enough to cover the clock switch in
  -- clk.vhd (a few hr_clk cycles, below 1 us); 1024 cycles = 31 us.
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

  -- Hardware DMA cartridges and the VIC-II (issue #259): see comment block at cart_dma_ba_proc below
  constant C_CART_BA_RECHARGE_TICKS : natural := 4;             -- clk_main_i ticks BA is driven high after a VIC stall
  constant C_CART_DMA_GRACE_RD_CYCLES : natural := 3;           -- BA-low cycles in which a cartridge read is still served: the VIC takes the bus in the fourth
  constant C_CART_DMA_SENSE_TICK  : natural := 23;              -- cart_phi_low_cnt of the first tick in which the BA/R/W transceiver is released to sense R/W (6 ticks after PHI2 rose)
  constant C_CART_DMA_SENSE_TICKS : natural := 2;               -- ... and the number of such ticks; R/W is valid in the input register in the tick after them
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
  -- the mode-change reset re-initializes the simulated cartridge like any OSM-driven soft reset
  cart_soft_reset   <= (cart_soft_reset_i or mode_reset) and not prevent_reset;
  cart_soft_reset_o <= cart_soft_reset;

  -- the color of the drive led is green normally, but it turns yellow
  -- when the cache is dirty and/or currently being flushed
  drive_led_col_o <= x"00FF00" when unsigned(cache_dirty) = 0 else
                     x"FFFF00";

  -- the drive led is on if a drive is active (the 1541's LED, the 1581's activity LED or its WD1772
  -- being busy), in the lit phases of a 1581's error blink, or if the dirty cache is dirty and/or
  -- currently being flushed to the SD card. (A 1541 blinks its one LED itself on an error, that is
  -- part of c64_drive_led.)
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

  -- "This image drive is busy or holds unsaved data" for the idle-gate (issues #90 and
  -- #93), one bit per drive: consulted by the QNICE Shell (via the phys-1581 diag device)
  -- before it allows a mode change of THAT drive. The LED covers live drive activity of
  -- both image engines; the per-drive dirty flag covers a write cache awaiting SD flush.
  -- While the INTERNAL drive is the active source its LED reflects PHYSICAL activity,
  -- which the physical busy word already covers -- so mask each drive's LED with its mode
  -- bit. The error blink of a 1581 (c64_drive_err_led) is deliberately not part of this
  -- word: a drive that only reports an error is idle, and a mode change must not be
  -- refused in the lit phases of a blink. (A 1541 blinks its own LED on an error, which is
  -- part of c64_drive_led.) Slow, quasi-static levels, so a plain 2-FF sync into the diag
  -- clock domain is sufficient.
  img_drive_busy <= (c64_drive_led and not phys_1581_en) or cache_dirty;

  img_busy_sync_proc : process (c64_clk_sd_i)
  begin
    if rising_edge(c64_clk_sd_i) then
      img_busy_sd_m <= img_drive_busy;
      img_busy_sd_s <= img_busy_sd_m;
    end if;
  end process img_busy_sync_proc;

  -- common-event FIFO read-side reset (see the signal declaration comment)
  p1581_fiforst_sync_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      p1581_fiforst_m <= c64_rst_sd_i;
      p1581_fiforst_s <= p1581_fiforst_m;
    end if;
  end process p1581_fiforst_sync_proc;

  -- 2-FF sync of the fdc1772 delivery-v2 diagnostic event toggles and of the
  -- three write-path toggles (issue #244) from the drive clock domain into the
  -- 50 MHz diag domain; edge detection and counting happen inside
  -- physical_1581_diag (see the signal declaration comments)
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
      -- mode_reset is a soft reset: it reaches reset_core_n (protected by prevent_reset) but never
      -- hard_reset_n; mode_change_reset_proc only raises it while prevent_reset = '0' and aborts and
      -- re-arms it when prevent_reset rises during the pulse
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
        -- cartridge signature "CBM80" in $8003 onwards. In case reset_n = '0' during these tests (i.e. hard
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

  -- Mode-change reset: soft-reset the C64 once per change of c64_ntsc_i, so that the KERNAL re-detects
  -- PAL/NTSC. MiSTer resets while its PLL relocks; we have four permanently running MMCMs instead, so
  -- the reset is generated here. A change that arrives while prevent_reset = '1' (a virtual drive still
  -- writes back) stays pending and fires afterwards; several changes inside that window give one reset.
  -- If prevent_reset rises while the pulse runs, hard_reset_proc releases reset_core_int_n at once and
  -- the C64 would see only a few cycles of reset; the pulse is therefore aborted and re-armed, so that a
  -- complete pulse follows as soon as prevent_reset = '0' again.
  -- c64_ntsc_i is a registered OSM bit, so no synchronizer is needed. ntsc_d starts as PAL, which makes
  -- the restore of a saved NTSC setting after power-on an ordinary mode change.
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
    -- and avoid that the KERNAL ever sees the CBM80 signature during hard reset reset.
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

  -- Turbo mode (issue #87), bit 0 = C128, bit 1 = Smart: like MiSTer's c64.sv, Smart is masked while the
  -- Smart disk-activity detector sees IEC clock activity (turbo_disk_access). Both modes pause while the
  -- EF3 heuristics are busy (turbo_ef3_pause, see cartridge_heuristics_inst).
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
      -- PAL (6569, 63 cycles x 312 lines): the hsync frequency is 15.64 kHz (period 63.94 us).
      -- NTSC (6567R8, 65 cycles x 263 lines): the hsync frequency is 15.73 kHz (period 63.56 us).
      -- The VIC-II's hsync pulse is wide (12.69 us in PAL); video_sync_inst shortens it, see below.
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
      nmi_n         => core_nmi_n,         -- input: important: in parallel with SIMCRT's or HW CRT's NMI, we always need to deliver the Restore key here, too. Otherwise Restore will never generate an NMI as it should.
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

      -- The emulated PCF8583 real-time-clock for GEOS answers on this line; it is only
      -- connected when the user switches the RTC on in the OSM (see cass_sense below).
      cass_sense    => cass_sense,        -- input

      -- On a real C64 the cassette read line and the IEC SRQ line share the same PCB trace and
      -- both feed CIA1's /FLAG pin (edge-triggered IRQ source). We route the IEC SRQ here so that
      -- IEC devices using SRQ (e.g. the Meatloaf modem emulation) work. Both lines are low active,
      -- so we AND them; the cassette read line is hardcoded '1' (inactive) as we do not emulate
      -- a datasette. See https://github.com/MJoergen/C64MEGA65/issues/219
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

  -- Live (combinational) and registered (one-cycle-held) "is the current access targeting
  -- the cart"? The live view leads the address and R/W pins by one clk_main_i tick; the
  -- registered view is in phase with them and with the release of /ROML, /ROMH, /IO1, /IO2
  -- (these four are asserted one tick later, see cart_output_pipeline_proc).
  -- The data-direction envelope below uses both: live opens the window for early release /
  -- early write-data setup, registered holds the window closed through the pin tail.
  cart_out_sel <= '1' when cart_out_roml_n   = '0' or cart_out_romh_n   = '0' or
                            cart_out_io1_n    = '0' or cart_out_io2_n    = '0' or
                            core_umax_unmapped   = '1' else '0';

  -- Turbo mode (issue #87): the C64's write enable as the expansion port sees it.
  -- In turbo mode, a CPU access that is not turbo-eligible (I/O, IO1/IO2, the cartridge areas, the write
  -- to $FF00) waits for the next clean 1 MHz cycle, and core_cpu_deferred is '1' while it waits. Such a
  -- waiting write must not reach the port: a cartridge that samples R/W at the falling edge of PHI2 would
  -- see it twice, in the waiting cycle and again in the clean cycle. The core already gates the strobes
  -- ROML, ROMH, IO1 and IO2 of a waiting access; this covers the areas without a strobe, i.e. the Ultimax
  -- unmapped area and the $FF00 trigger of a hardware REU. While core_cpu_deferred = '1', R/W stays high
  -- and the data bus behaves as for a read. The simulated REU uses exp_port_we, too, so that its $FF00
  -- trigger fires in the clean cycle in which the CPU actually writes, as with turbo off.
  -- With turbo off, core_cpu_deferred is constantly '0', so exp_port_we equals c64_ram_we.
  exp_port_we <= c64_ram_we and not core_cpu_deferred;

  -- The address mux in fpga64_buslogic.vhd has multiple inputs (cpuHasBus, aec, cpuAddr,
  -- vicAddr) that change on the same clock edge, producing combinational glitches during
  -- CPU<->VIC bus handoffs. These glitches reach the Expansion Port connector on address,
  -- ROML, ROMH, IO1, IO2, and R/W and would corrupt edge-triggered cart sampling.
  --
  -- We register the address, the four selects and R/W here through a single flip-flop stage, which
  -- filters out the transient values and keeps only stable, post-settling values
  -- (cart_out_a_q, cart_out_roml_n_q, cart_out_romh_n_q, cart_out_io1_n_q, cart_out_io2_n_q, cart_out_rw_q).
  --
  -- Address before select (issue #259, doc/dev-idun/README.md): the address and R/W go to the pins
  -- from this stage, but /ROML, /ROMH, /IO1 and /IO2 go there from a second register each
  -- (cart_pin_roml_n_q, cart_pin_romh_n_q, cart_pin_io1_n_q, cart_pin_io2_n_q), which samples the
  -- decode ORed with its registered copy: it falls one tick after the registered copy and rises
  -- with it. So the select of a CPU access is asserted one clk_main_i tick after the address and
  -- R/W of that access reach the pins (the edge at which PHI2 rises), and it is released at the
  -- edge at which they change again. A decode that is low for a single tick does not reach the
  -- pin. On a real C64 the PLA and the I/O decoder derive the selects from the address, which is
  -- therefore valid 25 to 40 ns before /ROML and /ROMH and longer before /IO1 and /IO2. If address
  -- and selects leave the FPGA at the same clock edge instead, a few nanoseconds of routing and
  -- driver delay, different for every line and every build, decide which of them a cartridge sees
  -- first, and a cartridge that reacts to a select at once may still see the address of the bus
  -- phase before: the Idun cartridge then answered a ROM read with two of its handlers at the same
  -- time. One tick (31.7 ns in PAL, 30.6 ns in NTSC) is several times what these differences are
  -- expected to be (a few nanoseconds; they were not measured on a build). PHI2, the address, R/W,
  -- the write data, the data bus direction, the sample points of the read data and the release of
  -- the selects are not affected by this rule.
  --
  -- The price is one tick of every time that starts at a select. In particular a cartridge that
  -- times its bus access from the falling edge of PHI2 (Kung Fu Flash) finds the select of a CPU
  -- access 19 instead of 18 ticks after that edge, which is still earlier than measured on real C64s but
  -- leaves such a cartridge less margin than before: do not delay the selects any further.
  --
  -- /ROMH of a VIC-II fetch in Ultimax mode is delayed in the same way, but there the rule is not
  -- exact: the address of the fetch reaches the pins one tick after the bus has switched to the
  -- VIC-II, and in the tick before the pins show the VIC-II's address of the cycle before. If that
  -- address selects ROMH as well (the usual case), /ROMH falls at the edge at which the address of
  -- the fetch appears (without the second register: one tick ahead of it), otherwise one tick
  -- after it. A VIC-II fetch from ROMH that is followed by a CPU access of ROMH keeps /ROMH low
  -- across the change of the address.
  --
  -- We also register cart_out_d_q, a one-cycle-delayed copy of the C64's outgoing write byte,
  -- to hold valid write data during the registered tail of a cart write.
  --
  -- BA is NOT registered because it comes from a clean register output in the core (VIC-II
  -- output); in hardware-DMA mode it is additionally driven by the registered BA recharge
  -- logic (cart_dma_ba_proc, issue #259). The dot clock is shaped and registered in
  -- cart_dotclk_shape_proc below (issue #259).
  --
  -- PHI2 is NOT registered as it is already generated cart-port-faithful in fpga64_sid_iec.vhd
  --
  -- While the C64 is in reset (cart_quiet, see cart_quiet_proc) the registers keep the port quiet:
  -- the address is $0000, /ROML, /ROMH, /IO1, /IO2 and R/W are high. The gate acts on the inputs of
  -- the registers, so the pins remain plain register outputs. The data bus is released by
  -- handle_hardware_expansion_proc (cart_quiet_q), which makes cart_out_sel_q irrelevant meanwhile.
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

  -- ---------------------------------------------------------------------------------------------
  -- A quiet Expansion Port while the C64 is in reset (issue #233, doc/dev-kff2/STATUS.md)
  --
  -- In hardware-slot mode, in the C64 cycles in which the core's reset is active, the address lines
  -- show $0000 (what the CPU half of a reset cycle shows anyway), /ROML, /ROMH, /IO1, /IO2 and R/W
  -- are high and the data bus is released. PHI2, the dot clock, BA, /RESET, the sensing of the
  -- cartridge's lines and the handling of /DMA are not affected by this rule; during a DMA only
  -- /ROML and /ROMH stay high. Without this rule the VIC-II keeps fetching in reset, so the address
  -- bus, the data bus direction and, in Ultimax mode, /ROMH switch twice per cycle. The Kung Fu
  -- Flash 2 holds the C64 in reset until it has measured 100 clean PHI2 periods and on an R5/R6 does
  -- not finish that check on such a port; on the C128 core, whose port is static in reset, it does.
  -- Likely cause, not proven (issue #233). The address is not held at its last value: after a reset
  -- at READY that is a Kernal address, and a 1541 Ultimate with Kernal replacement probes, outside
  -- Ultimax mode, every PHI2-high read of $E000-$FFFF with BA high, select or not.
  --
  -- cart_quiet is the core's sampled reset: fpga64_sid_iec samples reset_n once per cycle, in the
  -- tick in which PHI2 falls (CYCLE_CPUF), and cart_quiet_proc samples reset_core_n, the same input,
  -- in the same tick, in every Expansion Port mode. Both change at the edge into tick 0. cart_quiet
  -- gates the inputs of the pin-facing registers, so the pins go quiet and come back at the edge into
  -- tick 1, the edge at which they change from the CPU half of one cycle to the VIC half of the next:
  -- the last cycle before a reset and the first cycle after it appear on the port as complete as any
  -- other. cart_quiet_q is one tick later, in phase with the pins, and releases the data bus. Both
  -- start as '1', like the core's reset, and so do the registers: the port is quiet from the start.
  --
  -- The two samplers agree as long as the core is not paused: with pause_i = '1' PHI2 stops, so
  -- cart_quiet keeps its value, while fpga64_sid_iec goes on sampling reset_n. A reset that begins
  -- or ends during a pause would reach the port only with the first PHI2 fall after the pause. This
  -- core never pauses the C64 (OPTM_PAUSE in config.vhd is false); whoever changes that has to give
  -- cart_quiet_proc a sampling condition that does not depend on PHI2.
  -- ---------------------------------------------------------------------------------------------
  cart_quiet_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      if core_phi2 = '0' and cart_phi2_q = '1' then
        cart_quiet <= not reset_core_n;
      end if;
      cart_quiet_q <= cart_quiet;
    end if;
  end process cart_quiet_proc;

  -- Cartridge input ports are treated as asynchronuous to clk_main_i and must be registered to avoid metastability.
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

  -- ---------------------------------------------------------------------------------------------
  -- Hardware DMA cartridges and the VIC-II (issue #259)
  --
  -- Three things that a real C64 does and that the MOS 8726 REC in the Commodore 1700/1764/1750
  -- REUs turned out to depend on. Modern DMA cartridges (REU Grande, RAD, TeensyROM, Ultimate)
  -- are indifferent to all three, which is why they worked before:
  --
  --   1. DOTCLK is a 50 % square wave on a real C64 and the REC derives its DRAM control timing
  --      from it. The core's internal pixel enable (core_dotclk) is a single clk_main_i pulse,
  --      i.e. a 25 % duty cycle, and its rising edge coincides with the falling edge of PHI2.
  --      cart_dotclk_shape_proc turns it into a square wave (2 ticks high, 2 ticks low) and
  --      places it so that both PHI2 edges sit one full clk_main_i tick away from the nearest
  --      DOTCLK edge: PHI2 rises one tick after a DOTCLK falling edge and falls one tick after a
  --      DOTCLK rising edge. The internal pixel enable is untouched.
  --
  --   2. The VIC-II drives BA actively high when it releases the bus. During a hardware DMA the
  --      FPGA keeps the BA/R/W/IO1/IO2 transceiver in input mode to sense R/W, so after a VIC
  --      stall the FPGA used to release BA from a driven low and the line crawled up through
  --      its pull-up, right into the window in which the cartridge samples it. Now the FPGA
  --      drives BA high for C_CART_BA_RECHARGE_TICKS before it hands the transceiver back to
  --      input mode (cart_ba_recharge, cart_ba_drive_high). The VIC model releases BA at the
  --      start of the VIC half of a cycle, for badlines and sprites alike, so this happens at
  --      once and the cartridge sees a clean high long before PHI2 rises, like on a real C64;
  --      the core serves the CPU half of that very cycle. Should BA ever rise at the very end of
  --      the VIC half instead (a DMA write to $D011 can do that), the core serves only the next
  --      cycle: then BA is kept low until that cycle starts and driven high at its beginning.
  --      While the FPGA drives the transceiver, R/W is driven high, the fail-safe level (the
  --      cartridge does not drive R/W in the VIC half, and a line left high after the release
  --      can never turn a floating bus into a RAM write), and no RAM write is performed.
  --
  --   3. After BA drops, the REC keeps accessing the bus. A real C64 accepts this because the
  --      VIC only takes the bus in the fourth BA-low cycle (AEC stays high in the CPU half of the
  --      first three, the RAM answers; the VIC model does the same: baCnt, addrValid). Measured
  --      (VICE x64sc, reu_clk_inc_post_write; dw/style's badoublewrite test; the test programs
  --      of issue #259 on a 1764): after a write the REC performs one more counted access in the
  --      first BA-low cycle, i.e. the next write of a fetch, or the next read of a swap, and then
  --      stops. A read that is on the bus while BA is low is held like a 6510 holds a read cycle
  --      with RDY low: the REC keeps it on the bus until the VIC takes it and latches the data of
  --      every such cycle. For a stash or a verify this is the read of the next byte, which does
  --      not count (stashes are never corrupted by stalls) and whose data the verify comparator
  --      judges. For a swap it is the counted read of the first BA-low cycle, whose latch the REC
  --      writes into the REU after the stall. One exception: if that read of a swap is the last
  --      one of the transfer, the REC does not hold it. It writes the byte to the C64 in the
  --      second BA-low cycle and the transfer is over (real C64s in VICE's test programs
  --      REU/reutiming2, reference data f3, f4, g3, g4: such a transfer ends before the stall
  --      does and stores the value of the first BA-low cycle; found on a 1764 by the C128 core,
  --      eilers/c128Mega65 commit 76077dd). Where the FPGA releases the data bus in such a
  --      cycle, the port pull-ups pull it to $FF within the cycle: every verify that a stall
  --      interrupts then reports a FAULT on the first stalled byte (uniform $FF data never does,
  --      the REU data stays intact, and serving the first BA-low cycle alone changes nothing),
  --      and a swap stores $FF in the REU for the byte it read in the first BA-low cycle, while
  --      the C64 receives the correct byte. cart_dma_ba_proc therefore raises core_dma_grace
  --      after every served access except a swap's read (a read that follows a write: the REC
  --      stops at once there, its next access is a write, and a served read could fight it):
  --      fpga64_sid_iec grants the CPU half of each grace cycle and handle_hardware_expansion_proc
  --      serves it in the cartridge's direction, told apart by the direction of the two
  --      preceding served cycles. After a fetch's write: exactly one grace cycle, served as a
  --      write, gated on the cartridge addressing the byte after the previous write (an idle
  --      cartridge that merely leaves its last address on the bus is never served, and a fetch
  --      to a fixed C64 address still loses this one write). After a read (stash, verify, the
  --      first access of a session) and after a swap's write: C_CART_DMA_GRACE_RD_CYCLES = 3
  --      grace cycles, the whole AEC window of a real C64, each served as a read with the read
  --      data driven for whatever address the cartridge shows (a fixed-C64-address transfer
  --      reads the same address again; read data driven at an idle cartridge harms nothing).
  --      After a swap's write the second of these cycles can be the REC's last write instead
  --      of a held read, and BA shares its transceiver direction with R/W, so the FPGA cannot
  --      watch R/W while it drives BA low. In that one cycle it keeps off the data bus, lets
  --      go of the transceiver for C_CART_DMA_SENSE_TICKS in the middle of PHI2 high, reads
  --      R/W two ticks after the release (one tick is not safely enough for the transceiver
  --      to turn around) and from that tick on drives the transceiver again, BA low and R/W
  --      at the level it reads: a write goes to the RAM in the tick of every DMA write and
  --      ends the grace; a held read gets its read data one tick later, which is later than
  --      in the other grace cycles and does not need to be in time: the REC stores what it
  --      latches in the third BA-low cycle. BA is without a driver for about 63 ns, in which
  --      the 4.7 kOhm pull-up works against the transceiver's bus hold; how far the line
  --      rises in that time depends on the board. So the two ticks lie where a REC is least
  --      likely to look at BA: six ticks away from both PHI2 edges and between two rising
  --      edges of the dot clock, one tick away from each, with the falling edge between them
  --      one tick after the release (the C128 core lets go of BA for three ticks at this
  --      point of the cycle on a MEGA65, with a 1764).
  --      The grace ends early if BA rises before that.
  --
  --   4. On a real C64 the PLA and the address decoder drive /IO1 and /IO2 at all times. Here
  --      they share the transceiver with BA and R/W, which is in input mode while a cartridge
  --      has the bus. A REC takes the bus right after the CPU's write to its command register,
  --      and if its /DMA arrives while the FPGA still drives that write at the pins (until two
  --      ticks after PHI2 fell), releasing the transceiver at once would leave /IO2 and R/W
  --      low, with nothing but the 4.7 kOhm pull-ups to raise them against the transceiver's
  --      bus hold (the crawl of item 2), possibly into the PHI2 phase of the REC's first DMA
  --      cycle, where a low /IO2 means a register access. So a DMA begins like a stall ends:
  --      for C_CART_BA_RECHARGE_TICKS the FPGA keeps the transceiver and drives BA as the VIC
  --      has it and R/W, /IO1 and /IO2 high, and only then lets go (cart_dma_ba_proc primes
  --      cart_ba_recharge while no cartridge has the bus). No access that the core serves
  --      falls into these ticks: a /DMA that fpga64_sid_iec takes at its second sampling
  --      point, tick 9, is served from tick 16 of that cycle, and the transceiver is released
  --      in tick 13 then.
  --
  -- 2, 3 and 4 are confined to c64_exp_port_mode_i(C_SIM_CRT) = '0' with /DMA asserted, 1 to the
  -- DOTCLK pin. SIMCRT, SIMREU and non-DMA cartridges see no change apart from the dot clock.
  -- ---------------------------------------------------------------------------------------------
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
        -- Remember what the cartridge did in its last served cycle (not during a grace cycle,
        -- where the FPGA drives R/W itself) and in the one before. A served access arms the grace
        -- cycles, except a read that follows a write (a swap's read: the REC stops at
        -- once when BA drops after it, and the FPGA must not drive read data against the write
        -- a DMA master of another make might perform there). The history is shifted in the
        -- first tick of the served cycle, so from the second tick on core_dma_prev_* describe
        -- the cycle before this one; the last tick decides.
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

        -- 3. BA dropped right after a served access: keep serving the cartridge, as reads for
        --    C_CART_DMA_GRACE_RD_CYCLES cycles after a read (stash, verify, or the first access of
        --    a session) and after a write that followed a read (a swap, whose next access is a
        --    read that the REC holds like any other, or follows with its last write), as one
        --    write after a write that followed a write (a fetch).
        if core_ba = '0' and core_ba_q = '1' and core_dma_grace_armed = '1' then
          core_dma_grace       <= '1';
          core_dma_grace_cnt   <= 0;
          core_dma_grace_rd    <= (not core_dma_last_we) or (core_dma_prev_valid and not core_dma_prev_we);
          core_dma_grace_sw    <= core_dma_last_we and core_dma_prev_valid and not core_dma_prev_we;
          core_dma_sense_wr    <= '0';
          core_dma_sense_rd    <= '0';
          core_dma_grace_armed <= '0';
        end if;
        -- The second grace cycle after a swap's write (core_dma_sense_cyc): the REC holds its read,
        -- or it writes, if that read was the last one of its transfer. The FPGA cannot sense R/W
        -- while it drives BA (one transceiver direction for both), so it releases the transceiver
        -- for C_CART_DMA_SENSE_TICKS in the middle of PHI2 high (core_dma_sense_rel). In the tick
        -- after them cart_in_rw_q holds the cartridge's R/W, read two ticks after the release:
        -- from that tick on (core_dma_sense_dec) the transceiver is driven again, with R/W at the
        -- level of cart_in_rw_q, which from then on reads back what the FPGA drives. One tick
        -- later the direction is registered for the data bus and for the end of the grace
        -- (core_dma_sense_rd, core_dma_sense_wr). Each port function depends on one registered
        -- flag at a time, so that the transceiver controls change without decode glitches.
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
        -- ... which ends with the served DMA cycle for a write, after C_CART_DMA_GRACE_RD_CYCLES
        -- served cycles for a read (the VIC takes the bus in the next one), or as soon as BA rises
        -- (never within a VIC stall, which keeps BA low for at least three cycles). Grace reads
        -- count as a served read for the history (the swap continues with a write); after a grace
        -- write core_dma_last_we stays set, the fetch continues with writes; a write found in
        -- the second grace cycle after a swap's write ends the grace as a write after a read.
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
          -- ... and then high for C_CART_BA_RECHARGE_TICKS: at once when the VIC released BA in
          -- its own half of the cycle (the normal case: the core serves the CPU half of this very
          -- cycle, and the cartridge sees BA high long before PHI2 rises, like on a real C64),
          -- otherwise (BA released at the very end of the VIC half, which the core serves only
          -- one cycle later) at the start of the first served DMA cycle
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
        -- 4. No cartridge on the bus: keep the recharge primed, so that the first ticks of a
        --    DMA are spent like the ticks after a stall, with the transceiver driven: BA as the
        --    VIC has it, R/W, /IO1 and /IO2 high. See the comment block above.
        cart_ba_recharge     <= '1';
        cart_ba_drive_high   <= core_ba;
        cart_ba_recharge_cnt <= 0;
      end if;
    end if;
  end process cart_dma_ba_proc;

  -- Handle signals that go to the Expansion Port hardware
  handle_hardware_expansion_proc : process (all)
  begin
    -- C64 Expansion Port (aka Cartridge Port) control lines
    -- *_en is low active else tri-state high impedance
    -- *_dir=1 means FPGA->Port, =0 means Port->FPGA

    -- Tristate all expansion port drivers that we can directly control
    -- @TODO: As soon as we support modules that can act as busmaster, we need to become more flexible here
    cart_ctrl_oe_o  <= '0';
    cart_addr_oe_o  <= '0';
    cart_data_oe_o  <= '0';

    -- Due to a bug in the R5/R6 boards, the cartridge port needs ALWAYS to be enabled,
    -- otherwise joystick port B is not working correctly
    cart_en_o       <= '1';

    -- For the time being, we are treating GAME, EXROM, NMI and IRQ as READ-ONLY on all board revisions at all times
    -- @TODO: As soon as we support more sophisticted modules, we need to become more flexible here, too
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
    -- On R3/R3A boards, we will never be able to read, because the driver is uni-directional output-only.
    -- This fact is mitigated by top_mega65-r3.vhd setting cart_in_reset_n_q to '1' and therefore we are always
    -- "reading" the situation "no reset from the cartridge" on R3/R3A boards.
    -- But on R5/R6 and newer boards, we will be able to sense the reset from the cartridge and therefore we will
    -- not need cartridge_heuristics_inst and handle_cartridge_triggered_resets. Instead, cartridges like the EF3
    -- and the KFF "are just working" on these newer boards.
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
      cart_reset_o    <= reset_core_int_n when cart_reset_counter = 0 and cart_res_flckr_ign = 0 else '1';
      cart_reset_oe_o <= not cart_reset_o;

      -- Directly use the core's phi2 and BA signal for the physical output, the dot clock
      -- shaped to a 50 % square wave (see cart_dotclk_shape_proc, issue #259)...
      cart_phi2_o     <= core_phi2;
      cart_dotclock_o <= cart_dotclk_q;
      cart_ba_o       <= core_ba;

      -- ...but use registered versions of address, ROML, ROMH, IO1, IO2 and RW to avoid glitches.
      -- ROML, ROMH, IO1 and IO2 come from registers of their own (cart_pin_*_n_q), so that the select
      -- of a CPU access is asserted one tick after its address.
      --
      -- See comment block before cart_output_pipeline_proc to understand the separation
      -- of unregistered and registered signals here.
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
      -- Envelope on the level-shifter direction (cart_data_oe_o) AND on the outgoing
      -- write data (cart_d_o): the live decode opens the cart-read / cart-write window
      -- one clk_main_i tick before the cart pins R/W and A0..A15 update and two ticks
      -- before /ROML, /ROMH, /IO1 or /IO2 is asserted, and the registered decode keeps
      -- it open until the pins update again (the edge into tick 1, at which the selects
      -- rise). That gives the cart "release early" / "drive early" at the leading edge
      -- of an access (a bus-settle margin before /ROML asserts) and "hold late" at the
      -- trailing edge (the FPGA drives the data bus again only at the edge at which
      -- /ROML rises). Also kills combinational-glitch propagation onto F_DATA_DIR for
      -- the same reason the strobe pipeline kills it onto the strobes.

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
          -- Issue #259: grace cycle(s) after a served cartridge access, the part of a VIC stall in
          -- which a real C64 still answers the bus (AEC high). The MOS 8726 REC still accesses the
          -- bus there: the next write of a fetch in the first BA-low cycle, or a read that it
          -- holds through the first three (the next read of a stash or a verify, or the read a
          -- swap performs in the first one; see comment block at cart_dma_ba_proc). Serve it in
          -- the cartridge's own direction, and drive R/W like the cartridge does, so there is no
          -- bus fight.
          cart_ctrl_oe_o <= '1';
          cart_ba_o      <= '0';
          cart_io1_o     <= '1';
          cart_io2_o     <= '1';
          core_dma_we    <= '0';
          cart_data_oe_o <= '0';
          if core_dma_grace_rd = '1' then
            -- stash, verify, swap: the cartridge reads, in this and in the next grace cycles.
            -- Drive the read data (cart_d_o carries core_dma_din for the address the cartridge
            -- shows, see above) without an address gate: a fixed-C64-address transfer reads the
            -- same address again, and read data driven at an idle cartridge harms nothing.
            cart_rw_o      <= '1';
            cart_data_oe_o <= '1';
            if core_dma_sense_cyc = '1' then
              -- The second grace cycle after a swap's write. The REC holds the read of the first
              -- BA-low cycle here, unless that read was the last one of its transfer: then it
              -- writes the byte in this cycle and the transfer is over (see comment block at
              -- cart_dma_ba_proc). So the data bus is left to the cartridge, the transceiver is
              -- released for C_CART_DMA_SENSE_TICKS to sense R/W, and from the tick after them
              -- the cycle is served in the direction that cart_in_rw_q shows: BA low again and
              -- R/W driven at that level (cart_in_rw_q then reads back the FPGA's own drive and
              -- keeps it), a write reaches the RAM like any DMA write, a held read gets its data
              -- one tick later for the rest of the cycle (the REC latches again in the third
              -- BA-low cycle, which is served as a read from its start).
              cart_ctrl_oe_o <= not core_dma_sense_rel;
              cart_data_oe_o <= core_dma_sense_rd;
              if core_dma_sense_dec = '1' then
                cart_rw_o   <= cart_in_rw_q;
                core_dma_we <= not cart_in_rw_q;
              end if;
            end if;
          else
            -- fetch: accept the write of the next byte. The same address gate keeps an idle
            -- cartridge (bus-held previous address) from writing stale data into RAM; a fetch to
            -- a fixed C64 address therefore still loses this one write, as before.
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
          -- Issue #259: after the stall the same branch drives BA actively HIGH for
          -- C_CART_BA_RECHARGE_TICKS (cart_ba_recharge, cart_ba_drive_high, see comment block at
          -- cart_dma_ba_proc). As long as the FPGA drives the transceiver, cart_in_rw_q only
          -- reads back our own level, so the RAM write enable is forced off explicitly.
          -- BA is never driven high against the VIC: when a stall begins while a DMA is being
          -- handed over, cart_ba_drive_high (primed with core_ba while no cartridge has the bus,
          -- cleared one tick after BA fell) is one tick behind.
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

  -- Turbo mode (issue #87): the EF3 detection expects one CPU access per 1 MHz cycle
  -- (see cartridge_heuristics.vhd), so the turbo mode pauses while a detection is in progress, i.e. for a
  -- few microseconds after a write to $DE00 while a 16K cartridge is in the expansion port. This applies
  -- only where the detection is used: in hardware-cartridge mode on the boards that need
  -- handle_cartridge_triggered_resets_proc (R3/R3A/R4).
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
          -- While we could emulate the behavior on our side of the transciever, the problem is, that the transciever and the EF3 would fight" against
          -- each other: There might be situations where the core sets A14 to zero while the EF3 sets it to one and this "fight" would lead to quite
          -- some current flowing which might damage either the MEGA65's transciever or the EF3's CPLD or other logic parts.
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

  -- The freezer key (configurable via kb_sc_freeze_i, default F9, GitHub issue #142) only reaches
  -- cartridge_inst if the simulated cartridge has a freeze button, i.e. for the cartridge types that
  -- cartridge.vhd implements freezing for: 1 = Action Replay, 3 = Final Cartridge III and
  -- 20 = Super Snapshot V5. For every other type cartridge.vhd would answer the freezer key with a
  -- plain NMI, which is the job of the Restore key. The Restore key path is unchanged: it always
  -- creates an NMI without entering the freezer (suppress_freeze_i).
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
  -- cart_soft_reset is OR'd into cart_loading_i (NOT into rst_i): on OSM-driven soft resets
  -- this re-runs the global init block AND the per-cart case-arm's cart_loading_i='1'
  -- sub-clause, leaving cartridge_inst in the cart's autostart configuration. Using rst_i
  -- would leave exrom_o=1/game_o=1 (no cart visible) because the rst_i block sits AFTER
  -- the case statement and last-assignment-wins. Required for bank-switched carts.
  --
  -- Additionally we are outputting cart_soft_reset via cart_soft_reset_o, so that in mega65.vhd
  -- we can trigger a bank 0 cache reload in i_sw_cartridge_wrapper so that the CBM80 signature
  -- can be seen after the OSM-driven reset.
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

  -- The RAM of the Action Replay (cartridge type 1, GitHub issue #69)
  --
  -- The cartridge has one RAM of 8 kB. Its own decoder (an 82S129 PROM that sees A13 to A15, /IO2, three
  -- bits of the register $DE00 and the freeze flip-flop) selects it, not the PLA of the C64, and it does not
  -- care who drives the bus. While the RAM is switched on (bit 5 of $DE00, which is crt_roml_we for this
  -- cartridge type):
  --   * It answers at $8000-$9FFF and at $DF00-$DFFF, and $DF00-$DFFF is the page $1F00-$1FFF of the RAM,
  --     i.e. the same bytes as $9F00-$9FFF. The software of the cartridge relies on that: with its fastloader
  --     installed, a LOAD stores the ROM bank that it has to return to through $DFB9 and executes that byte
  --     as the operand of an "LDA #" at $9FB8.
  --   * It takes every write to $8000-$9FFF and to $DF00-$DFFF, whatever the mode of the cartridge is. Outside
  --     of Ultimax mode the PLA does not select ROML for a write (the byte goes to the RAM of the C64, too),
  --     so core_roml cannot be the condition for these writes.
  -- The RAM is cartridge_ram in sw_cartridge_wrapper.vhd. Its address is the low 13 bits of the address bus
  -- ($1Fxx for an access to $DFxx) below the bank crt_bank_lo_o: cartridge.vhd selects bank 0 with every
  -- write to $DE00 that switches the RAM on. The read side is in cpu_data_in_proc. crt_addr_roml looks at
  -- the address bus of the core, which also carries the addresses of the VIC-II and of a DMA; c64_ram_we
  -- makes a write of it, so a DMA write (simulated REU) to these areas lands in the RAM of the cartridge,
  -- too, as it would with the real one. The schematic of the cartridge:
  -- https://www.zimmers.net/anonftp/pub/cbm/schematics/cartridges/c64/freezer/MK.gif
  -- The record with the table of the PROM and the known corner cases: doc/dev-actionreplay/STATUS.md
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

  -- The M2M framework needs the signals vga_hblank_o, vga_vblank_o, and vga_ce_o.
  -- video_sync counts one dot per four clk32 cycles and follows c64_ntsc_i (like MiSTer's c64.sv):
  --    PAL : 504 dots per line, 312 lines; hsync pulse shortened to 4.821 us (period 63.94 us);
  --          cropped to 382x270 via hblank and vblank
  --    NTSC: 520 dots per line, 263 lines; hsync pulse shortened to 4.644 us (period 63.56 us);
  --          cropped to 404x250 via hblank and vblank (MiSTer: "NTSC mode has 250 visible lines only")
  -- These numbers are measured by CORE/vhdl/test/tb_ntsc/run.sh video (real VIC-II plus video_sync).
  -- wide stays '0': MiSTer sets it only for 600 and 800 line HDMI modes with vertical crop.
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

  -- Stereo Mix (issue #247): crossfeed for the hard-panned stereo SID setups, which
  -- can be tiring on headphones. The arithmetic is that of aud_mix_top in MiSTer's
  -- sys/audio_out.sv, i.e. what MiSTer's C64 core offers as "Stereo Mix" (there,
  -- pre_in is the halved opposite channel, so the shift amounts below already
  -- include that halving):
  --   "00" Full Stereo   (MiSTer "None"): no mix
  --   "01" Wide Stereo   (MiSTer "25%"):  87.5% own side + 12.5% opposite side
  --   "10" Narrow Stereo (MiSTer "50%"):  75% / 25%
  --   "11" Mono          (MiSTer "100%"): 50% / 50%
  -- Every blend is a weighted average whose weights sum to one, so it cannot clip:
  -- even with the rounding of the shifts the result stays within the signed 16-bit
  -- range, and the 17-bit intermediate plus clamp16 (MiSTer's output clamp) are a
  -- guard only. A mono SID setup
  -- drives both channels with the same signal, which Full, Wide and Narrow pass
  -- through unchanged and Mono changes by one LSB at most, so the setting is only
  -- audible with a stereo SID. Registered on the main clock in front of the
  -- master volume; the extra cycle of latency is inaudible.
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

  -- Apply the OSM master-volume attenuation to the final mix. Registered on the
  -- main clock so Vivado maps the two 16x17 products to pipelined DSP48 slices;
  -- the one-cycle latency (~32 ns) is inaudible. At 100% (Q15 gain 0x8000) the
  -- multiply is bit-transparent, and the gain is always <= 1.0 so the result can
  -- never clip. This is the single point that feeds both the HDMI and the analog
  -- audio path, so the slider (and the Stereo Mix in front of it) works
  -- identically on both outputs.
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

    -- SRQ: on a real C64 this line is connected to the cassette read line and feeds CIA1's /FLAG pin,
    -- generating an IRQ on falling edges. The C64 itself never drives SRQ (it only senses it), so we
    -- keep the output driver disabled and only read iec_srq_n_i. Some IEC devices use SRQ to interrupt
    -- the C64 (e.g. the Meatloaf modem emulation), so we route the (synchronized) input to CIA1 /FLAG
    -- via hw_iec_srq_n_in below. Default '1' (inactive) when the hardware IEC port is not enabled.
    -- See https://github.com/MJoergen/C64MEGA65/issues/219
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

  -- 2-FF synchronizer for the asynchronous IEC SRQ pin into the main clock domain.
  -- We deliberately do NOT debounce: SRQ feeds CIA1's edge-triggered /FLAG pin and debouncing
  -- could swallow short but legitimate pulses. The ~2 cycle latency (~63 ns) is irrelevant
  -- compared to the C64's ~1 us CPU cycle. See https://github.com/MJoergen/C64MEGA65/issues/219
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

  -- 2-FF synchronizer for the clock line of the hardware IEC port, used only by the detector below.
  -- hw_iec_clk_n_in is the asynchronous pin iec_clk_n_i while the hardware IEC port is enabled and
  -- '1' otherwise (handle_hardware_iec_proc).
  hw_iec_clk_sync_proc : process (clk_main_i)
  begin
    if rising_edge(clk_main_i) then
      hw_iec_clk_n_d    <= hw_iec_clk_n_in;
      hw_iec_clk_n_sync <= hw_iec_clk_n_d;
    end if;
  end process hw_iec_clk_sync_proc;

  -- Same semantics as disk_access in MiSTer's c64.sv: every edge of an IEC clock line sets
  -- turbo_disk_access and restarts a 0.5 s timer (clk_main_speed_i / 2 cycles of clk_main_i); when the
  -- timer has expired, turbo_disk_access returns to '0'. While it is '1', the Smart mode runs at 1 MHz
  -- (see core_turbo_mode), so that loading from disk keeps working.
  -- Watched lines: c64_iec_clk_out (C64 -> bus), c64_iec_clk_in (simulated drives -> C64) and the
  -- clock line of the hardware IEC port (real drives); there is no parallel cable (PARPORT => 0).
  -- The detector is independent of the C64 resets. Its internal state lives in process variables and
  -- the marker lines must stay as they are: the testbench in CORE/vhdl/test/tb_turbo/ extracts the
  -- process between them and fails if its copy differs.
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

  -- Per-drive mode decode (issues #90 and #93). Everything in this block is in the main
  -- clock domain (drive_mode_i is derived from CDC-d OSM bits in mega65.vhd).
  --
  -- The reset equation implements all four "Drive Settings" states and thereby the MiSTer
  -- options "P2oPQ,Enable Drive #8,If Mounted,Always,Never;" (c64.sv:228-231, reset wiring
  -- c64.sv:1076-1080), plus our "Internal 1581" state:
  --   * "Disk Image: If mounted": the drive runs only while an image is mounted (this was
  --     the only implemented behavior before V6/issue #93).
  --   * "Disk Image: Always": the drive also runs unmounted and answers on the IEC bus
  --     like a real drive without a disk inserted.
  --   * "Internal 1581": the drive is backed by the REAL internal mechanism, so there is
  --     no disk image to mount -- the drive must run unmounted (issue #90). Without this
  --     exception the drive (and with it the forced-active 1581 engine inside iec_drive.sv)
  --     would stay in reset until a D81 image is mounted, making the physical drive dead.
  --   * "Off" (MiSTer's "Never"): the drive is held in reset permanently. A drive in reset
  --     is provably inert on the AND-wired IEC bus (c1541_multi.sv/c1581_multi.sv drive
  --     their outputs to '1' while in reset), so its device number stays free, e.g. for a
  --     real drive or an SD2IEC on the hardware IEC port.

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

  -- Defense in depth: at most ONE drive may be in physical mode. The Shell
  -- enforces this (see _OSM_PRE_STEAL in CORE/m2m-rom/m2m-rom.asm), but a
  -- corrupt config file -- or one saved before the per-drive modes existed --
  -- restored into M2M$CFM_DATA could select "Internal 1581" for both drives.
  -- Keep the lowest-numbered drive in that case.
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

      -- MEGA65 physical internal 1581 (issues #90 and #93): per-drive mode vector; the
      -- phys_* bundle below is shared and driven by the ONE drive whose bit is set (the
      -- Shell enforces at most one; the switch sequencer above additionally forces an
      -- all-zero gap on every change). Connects to the VHDL physical_1581_controller +
      -- rdfifo (both in the c64_clk_sd_i 50 MHz domain). Inert while all bits are 0, so
      -- image-mode behavior is unchanged.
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

      -- physical write path (issue #244): the op parameters to the controller,
      -- the byte push into the write FIFO and its drive-side full/level (all on
      -- this module's clock), and the controller's feed/lost/busy levels
      -- (2-FF-synced inside fdc1772)
      phys_wr_deleted    => p1581_wr_deleted,
      phys_wr_precomp    => p1581_wr_precomp,
      phys_wr_byte_wr    => p1581_wr_byte_wr,
      phys_wr_byte_data  => p1581_wr_byte_data,
      phys_wr_fifo_full  => p1581_wr_fifo_full,
      phys_wr_fifo_level => std_logic_vector(p1581_wr_fifo_level),
      phys_wr_feed       => p1581_wr_feed,
      phys_wr_lost       => p1581_wr_lost,
      phys_wr_busy       => p1581_wr_busy,

      -- fdc1772 delivery-v2 diagnostic taps (drive clock; synced/captured above
      -- and inside physical_1581_diag, see the p1581_dbg_* declarations)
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
  -- Physical internal 1581 controller + read-byte FIFO (issue #90) + write-byte FIFO (issue #244)
  --------------------------------------------------------------------------------------------------
  -- The controller lives in the QNICE 50 MHz domain (c64_clk_sd_i); its reset is
  -- c64_rst_sd_i (== qnice_rst one level up). The f_* mechanism pins connect ONLY
  -- here. The read-byte stream crosses back to the drive clock (clk_main_i) through
  -- the dual-clock rdfifo, the write-byte stream comes in through the dual-clock
  -- wfifo. The controller owns the MFM encoder and the writer, so f_wgate/f_wdata
  -- come from its writer's registered output stage. G_CAPABLE=true on every board
  -- (feature gated by the OSM "Internal 1581" drive mode via phys_1581_en, not by
  -- synthesis).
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

      -- write operation parameters (quasi-static with the request toggle, like
      -- rd_track_i) + the write-byte stream (wfifo read side, FWFT, 50 MHz) +
      -- the levels back to the drive domain (synced inside fdc1772)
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

  -- the two write pins: straight from the writer's registered output stage
  -- (reset and idle '1'; WGATE opens only under the WRITE-SPEC 6.1 conjunction)
  f_wgate_o <= p1581_f_wgate;
  f_wdata_o <= p1581_f_wdata;

  i_physical_1581_rdfifo : entity work.physical_1581_rdfifo
    generic map (
      -- Depth = 512 = one full physical sector. The FIFO is a CRC quarantine:
      -- the controller can capture a complete field without any drive-CPU
      -- consumption, then fdc1772 releases it only after a clean result (or
      -- drains it unseen on error). The controller additionally reports any
      -- write-while-full as a data error so a drop can never be silent.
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
      -- read side: drive clock, clk_main_i (fdc1772 drains at its DRQ cadence).
      -- Reset by the SAME event as the write side (QNICE reset, synced into this
      -- domain) -- never by reset_core_n alone: a one-sided reset would zero the
      -- read Gray pointer against a live write pointer and permanently
      -- desynchronize the FIFO (stale/shifted CRC-clean sector data). Leftover
      -- bytes after a core reset are drained by fdc1772 while no op is delivering.
      rd_clk_i   => clk_main_i,
      rd_rst_i   => p1581_fiforst_s,
      rd_en_i    => p1581_byte_rd_en,
      rd_data_o  => p1581_byte_data,
      rd_empty_o => p1581_byte_empty
    ); -- i_physical_1581_rdfifo

  -- Write-byte FIFO (issue #244, WRITE-SPEC 3.3/5.4): fdc1772 pushes one byte per
  -- data-register write on the drive clock; the controller pops them at disk pace
  -- on the 50 MHz clock. Four entries (G_AW = 2), LUTRAM, Gray-coded pointers. Both
  -- sides reset from the SAME event as the rdfifo -- the QNICE reset, synchronized
  -- into each side's own clock -- and never from reset_core_n: residue after an
  -- aborted or reset operation is drained by the controller, which pops in every
  -- state that does not consume (the disabled state included).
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
  -- Physical internal 1581 QNICE diagnostic register bank (issues #90 and #244)
  --------------------------------------------------------------------------------------------------
  -- Device C_DEV_C64_PHYS1581 = 0x0108. Runs on c64_clk_sd_i (== QNICE clock ==
  -- controller clock), so it observes the controller with zero CDC. Observational
  -- with two exceptions: WR_CTRL (word 0x9A, map v8) drives the controller's
  -- precomp override, and RD_CTRL (word 0xA5, map v10) switches the decoder's
  -- tolerance for a weak sync byte off. It never touches the gate. See
  -- doc/1581_dd_debug_device.md for the register map and how to read it from QNICE.
  i_physical_1581_diag : entity work.physical_1581_diag
    port map (
      clk_i             => c64_clk_sd_i,
      rst_i             => c64_rst_sd_i,

      -- live controller state (existing st_* outputs)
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

      -- image-drive busy/dirty (main clock domain, 2-FF-synced above; issue #90 idle-gate)
      img_drive_busy_i    => img_busy_sd_s,

      -- WD-dialogue trace taps (issue #90 bring-up)
      rd_req_evt_i        => p1581_diag_rd_req,
      rd_req_op_i         => p1581_diag_rd_req_op,
      rd_req_track_i      => p1581_diag_rd_req_trk,
      rd_req_sector_i     => p1581_diag_rd_req_sec,
      rd_req_side_i       => p1581_diag_rd_req_side,

      -- delivery-v2 observability (map v4, issue #90 round 10): the five event
      -- toggles are 2-FF-synced above (p1581_dbg_sync_proc); pres_cnt crosses
      -- unsynced as a quasi-static bus captured inside on the synced fin edge;
      -- fifo level and runt pulse are native 50 MHz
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

      -- map v9 read-ahead strobes (issue #257), native 50 MHz
      diag_rd_ahead_i      => p1581_diag_rd_ahead,
      diag_rd_ahead_drop_i => p1581_diag_rd_ahead_drop,

      -- map v8 write instruments (issue #244): controller taps (50 MHz), the pin
      -- levels, the wfifo pop + read-side level, and the three fdc1772 write
      -- toggles (2-FF-synced above in p1581_dbg_sync_proc)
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
  -- Uses a fractional counter to compensate for the input clock not being exactly 32 MHz: the same algorithm
  -- as MiSTer's drive_ce in c64.sv (msum = ntsc ? 32727264 : 31527954), with our MMCM-exact clock speeds.
  -- clk_main_speed_i is CORE_CLK_SPEED_PAL (31.527778 MHz) in PAL and CORE_CLK_SPEED_NTSC (32.727273 MHz)
  -- in NTSC, so the drives run at 1 MHz in both standards. Like MiSTer's drive_ce (c64.sv has no reset
  -- there), the chip enable runs freely and is not affected by any reset: the drives have their own reset
  -- input, and the GEOS RTC (rtcf83_inst), which counts these pulses, keeps time while the C64 is held in
  -- reset. iec_dce_sum stays below msum by construction, also when msum drops at a switch from NTSC to
  -- PAL: the sum is below 32727273, nextsum below 48727273, and one subtraction of 31527778 leaves less
  -- than 17200000, which is below msum again.
  --
  -- It is important that also in the HDMI-Flicker-Free-mode we are using the vanilla clock speed given by
  -- CORE_CLK_SPEED_PAL (or CORE_CLK_SPEED_NTSC) and not a speed-adjusted version of this speed. Reason:
  -- Otherwise the drift-compensation in iec_drive_ce_proc would compensate for the flicker-free clock
  -- (slower than the original clock in PAL, faster in NTSC) and keep the chip enable at exactly 16 MHz
  -- even though the C64 itself runs slower or faster. This leads to a different frequency ratio C64 vs
  -- 1541 and therefore to incompatibilities such as the one described in this GitHub issue:
  -- https://github.com/MJoergen/C64MEGA65/issues/2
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

      -- "Unmount on reset" (issue #93): a drive whose bit is 0 keeps its disk image
      -- mounted across a soft core reset; reset_hard_core_i qualifies the reset so that a
      -- HARD reset (the universal escape hatch) still unmounts everything. This is one of
      -- the documented hard_reset_n exceptions, see the RESET SEMANTICS block above.
      unmount_on_reset_i => drive_unmount_i,
      reset_hard_core_i  => not hard_reset_n,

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
  -- 1) main2hr_avm_fifo does the CDC using a FIFO (as the name suggests) by utilizing Xilinx the specific "xpm_fifo_axis":
  --    It connects to the raw HyperRAM Avalon Memory Mapped interface that M2M's arbiter offers and converts the
  --    signals into the core's clock domain
  -- 2) avm_cache_inst optimizes latency, particularly for longer, subsequent RAM accesses
  -- 3) reu_mapper_inst: Converts the Avalon interface into the interface that the REU expects PLUS
  --    it includes an optimization ("hack") that ensures that the REU is cycle accurate
  -- The result of stage (3) is then passed to i_main which uses these signals directly with MiSTer's reu_inst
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
  -- The chip is wired to the cassette port: the C64 clocks I2C out via the cassette write line
  -- (SCL) and the cassette motor line (SDA out) and reads the answer back via the cassette sense
  -- line (SDA in). All three are low active.
  --
  -- Since the sense line is also how the C64 detects a datasette, having the RTC permanently
  -- connected makes every program believe that a tape is attached. That broke several demos and
  -- games plus the TRAP16/TRAP17 tests of the C64 Emulator Test Suite, which is why the RTC is
  -- switchable via the OSM and defaults to off: when it is off, the sense line is held at '1'
  -- (inactive) and the C64 sees an empty cassette port.
  --
  -- See https://github.com/MJoergen/C64MEGA65/issues/133,
  --     https://github.com/MJoergen/C64MEGA65/issues/164 and
  --     https://github.com/MJoergen/C64MEGA65/issues/187
  --
  -- Timing is wired the way MiSTer does it (c64.sv line 1560: rtcF83 #(16000000, 0) with .ce(drive_ce)):
  -- rtcF83.sv advances its seconds counter only on ce, so it counts the 16 MHz pulses of iec_drive_ce,
  -- which are exact in PAL and in NTSC (see iec_drive_ce_proc). This keeps the PCF8583 correct in both
  -- standards without a mode-dependent generic. The I2C side of rtcF83.sv is sampled on every clk.
  -- While the HDMI flicker-free clock runs, the RTC follows the speed of the C64 like the CIA TOD clock
  -- does. iec_drive_ce runs freely like MiSTer's drive_ce, so the RTC keeps counting while the C64 is
  -- held in reset (for example during the SD card wait of the Shell after power-on).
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
