# Turbo modes

The core can run the 6510 two, three or four times as fast as a C64, the way
the MiSTer C64 core does it: no clock changes, only more CPU steps per C64
cycle. This chapter explains where the extra steps come from, what always
stays at 1 MHz and why, the two modes "C128" and "Smart", and what a turbo
CPU means for cartridges, DMA and the simulated REU.

Read [Clocks and resets](clocks-and-resets.md) first if you do not know the
core clock. The tick numbers of a C64 cycle are the same as in
[Hardware cartridges on the Expansion Port](expansion-port.md).

## Contents

* [The idea](#the-idea)
* [One cycle in 32 ticks](#one-cycle-in-32-ticks)
* [The turbo slots](#the-turbo-slots)
* [What always runs at 1 MHz](#what-always-runs-at-1-mhz)
* [The turbo decision](#the-turbo-decision)
* [C128 mode](#c128-mode)
* [Smart mode](#smart-mode)
* [What a hardware cartridge sees](#what-a-hardware-cartridge-sees)
* [DMA and the simulated REU](#dma-and-the-simulated-reu)
* [Simulated cartridges](#simulated-cartridges)
* [Caps Lock](#caps-lock)
* [The menu](#the-menu)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## The idea

A real C64 shares its bus between the VIC-II and the 6510: the VIC-II owns the
first half of each 1 MHz cycle, the CPU the second half. The CPU makes one
access per cycle, because its DRAM, its ROMs and its chips are not faster.

Our C64 runs on the core clock `clk_main_i` (31.5 MHz in PAL, 32.7 MHz in
NTSC), 32 ticks per C64 cycle. The C64 RAM, the BASIC, Kernal and character
ROMs and the bank cache of simulated cartridges are block RAMs. They answer in
one tick. So the CPU half of a cycle, 16 ticks long, has room for more than one
CPU access. Turbo means: let the 6510 take more steps inside the same CPU half.

Nothing else changes. `clk_main_i`, the VIC-II, the CIAs and the SID keep
their timing; the picture stays correct, the CIA timers and the time-of-day
clock keep counting at 1 MHz. Only programs that count CPU cycles notice.

## One cycle in 32 ticks

`fpga64_sid_iec.vhd` divides each C64 cycle into 32 states (`sysCycle`, type
`sysCycleDef`), one per tick:

```
 tick      0       4       8       12      16      20      24      28    31
           |       |       |       |       |       |       |       |       |
 sysCycle  EXT0-3  DMA0-3  EXT4-7  VIC0-3  CPU0-3  CPU4-7  CPU8-B  CPUC-F
 bus       |<-------- VIC-II half -------->|<---------- CPU half --------->|
 PHI2      __________________________________/~~~~~~~~~~~~~~~~~~~~~~~~~~~\_
 turbo       ^               ^   decision at EXT1 and EXT5
```

The VIC-II fetches in `CYCLE_VIC0`. The CPU owns the bus from `CYCLE_CPU0` to
`CYCLE_CPUF` (`cpuHasBus`), if BA allows it. PHI2 at the Expansion Port rises
with tick 17 and falls with tick 31.

Without turbo the CPU accesses memory once, in `CYCLE_CPUC`. The signal
`cpu_cyc` marks that tick: the RAM gets the address and the write enable
(`ramCE`). Three ticks later `enableCpu` lets the T65 take its step: it takes
the byte that the RAM delivered and puts out the address of its next access.

## The turbo slots

Turbo adds up to three more slots in the CPU half: `CYCLE_CPU0`, `CYCLE_CPU4`
and `CYCLE_CPU8`. Each slot has the same pattern: access in the slot tick (A),
step of the CPU three ticks later (S):

```
 tick        16  17  18  19  20  21  22  23  24  25  26  27  28  29  30  31
 slot        CPU0            CPU4            CPU8            CPUC
 Off                                                         A           S
 2x                          A           S                   A           S
 3x                          A           S   A           S   A           S
 4x          A           S   A           S   A           S   A           S
```

Bit 0 of `turbo_m` switches on `CPU0`, bit 1 `CPU4`, bit 2 `CPU8`. 2x is `"010"`
(CPU4), 3x `"110"` (CPU4 and CPU8), 4x `"111"` (all three). `CYCLE_CPUC` is
always there. From one slot to the next there are four ticks, about 127 ns. A
source of data may have up to three register stages and still deliver in time;
all of ours have one.

Example, at 4x, in a loop that reads a table and writes the border color:

```text
  LDA $C000,X    ; 4 accesses: opcode, address low, address high, read (all RAM)
  STA $D020      ; 4 accesses: opcode, address low, address high, write (I/O)
```

```
             CPU0         CPU4          CPU8           CPUC
 cycle n     LDA opcode   address low   address high   read $C000,X
 cycle n+1   STA opcode   address low   address high   (write waits: I/O)
 cycle n+2   -            -             -              write $D020
```

The `LDA` needs one cycle instead of four. The `STA` needs two instead of
four, because the write to the VIC-II has to wait for a cycle of its own. The
next section explains why.

## What always runs at 1 MHz

A slot is only used if the access goes to fast internal memory.
`fpga64_buslogic.vhd` decides this for the pending access and reports it as
`cs_turbo_eligible_o`:

| Access | Turbo-eligible |
|---|---|
| C64 RAM, character ROM, BASIC and Kernal (also custom Kernals) | yes |
| ROML, ROMH, Ultimax ROMH of a simulated cartridge (BRAM bank cache) | yes |
| VIC-II, SID, color RAM, CIA 1, CIA 2 | no |
| `/IO1` and `/IO2` (`$DE00`-`$DFFF`): cartridge registers, simulated REU, RR-Net | no |
| ROML, ROMH, Ultimax area of a hardware cartridge | no |
| Ultimax unmapped area (`$1000`-`$7FFF`, `$A000`-`$CFFF` in Ultimax mode) | no |
| CPU write to `$FF00` | no |

An access that is not eligible runs only in `CYCLE_CPUC` of a "clean" cycle,
a cycle in which the CPU has not taken a step yet. The flag `io_enable` keeps
track of this: it is set at the start of every cycle and cleared by the first
`enableCpu`. `cpu_cyc` has this rule for `CYCLE_CPUC`:

```vhdl
(sysCycle = CYCLE_CPUC and (io_enable = '1' or cs_turbo_eligible = '1'))
```

So after a turbo step in the same cycle, the access waits for the next cycle.
There the turbo slots skip it (not eligible), and in `CYCLE_CPUC` it runs with
the address on the bus for the whole CPU half, the same as at 1 MHz. The chip
selects of the I/O chips are gated with `io_enable` as well (`cs_vic`,
`cs_sid`, `cs_cia1`, `cs_ioE`, ...).

The reasons:

* **The chips.** The CIAs, the SID and the VIC-II are clocked at 1 MHz and
  take their register accesses at fixed ticks of the cycle. An I/O access in a
  turbo slot would come at the wrong time. This rule is upstream MiSTer.
* **Hardware cartridges.** A cartridge gets its address with the rise of PHI2
  and must deliver its data about 410 ns later. After a turbo step at `CPU8`
  the cartridge would get only about 30 ns. See
  [What a hardware cartridge sees](#what-a-hardware-cartridge-sees).
* **The write to `$FF00`.** A hardware REU can start a transfer on a write to
  `$FF00` and looks for it when PHI2 falls. A write in a turbo slot is gone
  from the pins at that moment. The write goes to RAM under the Kernal, so it
  would be eligible; `cpu_ff00_wr` takes it out.

Badlines and sprite fetches stop the CPU in turbo mode as on a real C64: the
T65 gets BA as its RDY input, and `cpuHasBus` stays `'0'` in a cycle in which
BA forbids a read. So the real speed-up is below 2, 3 or 4: it depends on how
much I/O a program does and how many badlines and sprites the VIC-II needs.

## The turbo decision

Twice per cycle, in `CYCLE_EXT1` and `CYCLE_EXT5` (ticks 1 and 9), the core
decides about the slots of the coming CPU half:

```vhdl
if sysCycle = CYCLE_EXT1 or sysCycle = CYCLE_EXT5 then
   dma_active <= dma_req;
   turbo_en   <= turbo_mode(0);
   turbo_m    <= "000";
   if cs_io = '0' and dma_req = '0' and
      ((turbo_mode(0) and turbo_state) = '1' or turbo_mode(1) = '1') then
      -- turbo_speed "00" -> turbo_m "010" (2x), "01" -> "110" (3x), "10" -> "111" (4x)
```

* `turbo_mode(0)` is C128 mode: turbo while `turbo_state` (the `$D030` bit) is 1.
* `turbo_mode(1)` is Smart mode: turbo whenever this bit is 1. `main.vhd`
  clears it while the disk is busy (see [Smart mode](#smart-mode)).
* A DMA request (`dma_req`) means no turbo in this cycle.
* `cs_io = '0'` comes from upstream MiSTer (commit `d6048db`, "Disable turbo
  while I/O access"). In this core it never has an effect: at `EXT1` and
  `EXT5` the CPU does not own the bus, so no I/O chip select can be set. We
  keep it to stay close to upstream; I/O stays at 1 MHz through `io_enable`.

A change of the menu setting therefore takes effect within one cycle, and it
never resets the C64.

## C128 mode

The C128 has a 2 MHz mode, switched by bit 0 of the VIC-II register `$D030`.
C128 software uses it, and some C64 programs use it to run faster on a C128.
At 2 MHz the VIC-II of a C128 cannot fetch the screen, so these programs switch
the fast mode on only while the raster beam is in the border.

In C128 mode the core runs turbo while a program has set this bit. The speed
of the menu (2x, 3x, 4x) replaces the 2 MHz. Ordinary C64 software never
touches `$D030` and stays at 1 MHz.

The bit lives in the VIC-II (`turbo_reg` in `video_vicII_656x.vhd`, unchanged
from upstream):

* A write to `$D030` stores bit 0. The VIC-II decodes six address bits, so the
  register repeats every 64 bytes (`$D070`, `$D0B0`, ...).
* A read returns `$FE` or `$FF` in C128 mode, and always `$FF` otherwise
  (`turbo_en`). A program that checks for a C128 this way finds one in C128
  mode.
* The latch also stores writes while C128 mode is off. If a program wrote a 1
  before, switching the menu to C128 turns the turbo on at once. Only a reset
  of the C64 clears the bit.

C128 mode has no slowdown for the disk, like MiSTer and like a real C128: a
program that keeps the fast mode on while it loads breaks the transfer.

## Smart mode

Smart mode is for everybody else: always fast, except while the disk drive
works. Loaders, and above all fast loaders, time the bits on the IEC bus with
CPU loops. At 4x they would be four times too fast for the drive.

`turbo_smart_iec_detector_proc` in `main.vhd` watches the clock lines of the
IEC bus and sets `turbo_disk_access` on every edge. 0.5 s after the last edge
(`clk_main_speed_i / 2` ticks) it falls back to 0:

```
 IEC clock          ~~~~~\_/~\_/~\_/~~\_/~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
                         |<- transfer ->|
 turbo_disk_access  _____/~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\_____________
                                        |<------ 0.5 s ------>|
 CPU                4x   | 1 MHz                              | 4x
```

`main.vhd` gives the core `core_turbo_mode(1)` = Smart AND NOT
`turbo_disk_access`. MiSTer's `c64.sv` does the same with its `disk_access`.
The detector watches three lines:

| Line | What it is |
|---|---|
| `c64_iec_clk_out` | the clock line as the C64 drives it |
| `c64_iec_clk_in` | the clock line from the simulated drives (1541, 1581, the internal 1581) |
| `hw_iec_clk_n_sync` | the clock line of the hardware IEC port (real drives, SD2IEC), through its own two flip-flops (`hw_iec_clk_sync_proc`), because the pin is asynchronous |

The detector does not depend on the resets of the C64. Its state lives in
process variables, and the lines `-- [turbo_smart_iec_detector begin]` and
`-- [turbo_smart_iec_detector end]` around it must stay: the bench `tb_turbo`
compares the process between them with its own copy and fails if they differ.

Smart breaks programs that count cycles: demos, many games, raster effects.
Use `Off` or `C128` for them.

## What a hardware cartridge sees

The rules of [What always runs at 1 MHz](#what-always-runs-at-1-mhz) make sure
that a cartridge in the Expansion Port sees a C64 that behaves like at 1 MHz,
as far as the cartridge's own accesses go:

* **PHI2** is always the 1 MHz clock, with its edges at ticks 17 and 31.
* **Accesses to the cartridge** (ROML, ROMH, Ultimax areas, `/IO1`, `/IO2`) run
  only in `CYCLE_CPUC` of a clean cycle, with the same window as at 1 MHz:
  address at the pins with the rise of PHI2, select one tick later, data
  sampled about 410 ns after the address. Code in a hardware cartridge
  therefore runs at 1 MHz; code in RAM next to it runs fast.
* **A waiting access has no select and no write.** While an access waits for
  its clean cycle, its address is already on the bus. `fpga64_buslogic.vhd`
  gates `cs_romL` and `cs_romH` with `io_enable` (in hardware-cartridge mode,
  like `cs_ioE` and `cs_ioF`), so no select goes out. The core reports the
  waiting access as `cpu_deferred`; the port then shows R/W high and does not
  drive the data bus, so a waiting write looks like a read. This is the only
  protection for the Ultimax unmapped area, which has no select;
  `cs_UMAXnomap` stays ungated, because `main.vhd` needs it to keep its data
  bus driver off. Details: [Hardware cartridges on the Expansion
  Port](expansion-port.md), section "R/W in turbo mode".
* **The address pins** show every CPU access, also the RAM accesses in the
  turbo slots: up to four addresses while PHI2 is high. They carry no select,
  and only the last access of a cycle is on the pins when PHI2 falls.
  Cartridges that watch the bus (freezers, the Kung Fu Flash) see these extra
  addresses.

```
 4x, Ultimax mode, a write to ROML ($8123, for example a flash command)
 after RAM accesses:

 cycle n     CPU0 RAM, CPU4 RAM, CPU8 RAM     CPUC: write must wait
             pins: $8123 from the end of the cycle, /ROML high, R/W high
 cycle n+1   CPU0, CPU4, CPU8: nothing        CPUC: the write runs
             pins: as at 1 MHz: address and R/W low with PHI2,
             /ROML one tick later, PHI2 falls: the cartridge takes the byte
```

**EasyFlash 3 on R3, R3A and R4.** These boards cannot see a cartridge pull
`/RESET`, so `cartridge_heuristics.vhd` recognizes the EF3 menu by its bus
pattern and does the reset for it ([Hardware cartridges on the Expansion
Port](expansion-port.md)). The pattern expects one CPU access per PHI2 fall,
which turbo destroys. So the turbo pauses while a detection is in progress,
from the write to `$DE00` until the heuristics have decided (`busy_o`,
`turbo_ef3_pause` in `main.vhd`; 200 ticks if no write to `$DE0E` follows).
This happens only in hardware-cartridge mode, only while the cartridge holds
`/GAME` and `/EXROM` low, and only on these boards.

## DMA and the simulated REU

Every DMA means 1 MHz. `dma_req` of the core collects all requests
(`core_dma` in `handle_cores_expansion_port_signals_proc`): the simulated REU,
a hardware cartridge that pulls `/DMA`, the loading of a `.crt` file and a
miss in the bank cache of a simulated cartridge. While one is active, the
turbo decision sets `turbo_m` to `"000"`. REU transfers keep their 1 MHz pace,
and the timing of the REU's HyperRAM path does not change.

The decision samples `dma_req` in ticks 1 and 9. A request that comes later
in a cycle takes effect in the next cycle; the CPU accesses of the current
CPU half still run, up to four at 4x. For the REU this does not matter: its
command and its `$FF00` trigger are writes that are not turbo-eligible, so
they run in `CYCLE_CPUC`, the last slot, and no other CPU access comes between
the trigger and the transfer.

The simulated REU sees the CPU's writes through `exp_port_we` as well (its
input `cpu_we`). A waiting write to `$FF00` therefore triggers the REU in the
clean cycle in which the CPU does the write, as with turbo off.

The registers of the REU are at `$DF00` (`/IO2`), so they run at 1 MHz like
every other I/O access. See [The simulated REU](simulated-reu.md).

## Simulated cartridges

In "Simulate cartridge" mode the core gets `sim_crt_i` = `'1'`, and ROML and
ROMH become turbo-eligible: they come from the BRAM bank cache, which answers
in one tick ([Simulated cartridges](simulated-cartridges.md)). An EasyFlash
game in Smart 4x runs its code from ROML at full turbo speed. Its bank
switches are writes to `$DE00`, I/O, so each of them waits for a clean cycle.
A bank that is not in the cache pauses the CPU through DMA, and during that
pause there is no turbo either.

The same game on a real EasyFlash 3 in the slot runs its ROM code at 1 MHz
and only its RAM code fast.

## Caps Lock

Caps Lock is the turbo key ([issue #261](https://github.com/MJoergen/C64MEGA65/issues/261)):
while its LED is on, the C64 runs Smart at 4x, whatever the menu says (also
instead of C128). With the LED off, the menu applies. The C64 itself never
sees Caps Lock (`keyboard.vhd` does not map it), so the key is free.

The MEGA65 keyboard switches Caps Lock and its LED by itself and sends the
state as a bit of its own in its serial data. `m2m_keyb.vhd` passes it on as
`capslock_n_o` (low active) and takes over a new state only after it was
stable for 4 ms (`handle_capslock`), so that one bad frame on the serial
keyboard link cannot flip it. The signal works also while the on-screen menu
is open and the C64 does not get the keyboard. Through `framework.vhd` and
the board's top file it reaches `main_kb_capslock_n_i` of `mega65.vhd`, which
decodes the turbo:

```vhdl
c64_turbo_mode(0) <= main_osm_control_i(C_MENU_TURBO_C128) and main_kb_capslock_n_i;
c64_turbo_mode(1) <= main_osm_control_i(C_MENU_TURBO_SMART) or not main_kb_capslock_n_i;
c64_turbo_speed   <= "10" when main_kb_capslock_n_i = '0' or
                               main_osm_control_i(C_MENU_TURBO_4X) = '1' else
                     "01" when main_osm_control_i(C_MENU_TURBO_3X) = '1' else
                     "00";
```

The override is not saved and does not appear in the menu. The keyboard
keeps the Caps Lock state across a restart of the core, so the LED is always
the truth, also when it is already on at power-up.

## The menu

The submenu "Model" has the radio groups "Turbo mode" (`Off`, `C128`,
`Smart`) and "Turbo speed" (`2x`, `3x`, `4x`). The speed lines are hidden
while the mode is `Off` (`OPTM_DEP2(OPTM_G_TURBO_MODE, 1, 2)` in
`config.vhd`), as on MiSTer. `mega65.vhd` reads the bits `C_MENU_TURBO_C128`,
`C_MENU_TURBO_SMART`, `C_MENU_TURBO_3X` and `C_MENU_TURBO_4X` (code above) and
passes `c64_turbo_mode` and `c64_turbo_speed` to `main.vhd`, which adds the
disk detector and the EF3 pause and feeds the core:

```
 menu --> mega65.vhd --------------> main.vhd ---------------------> fpga64_sid_iec
          C_MENU_TURBO_*             core_turbo_mode(0) = C128         turbo_mode
          Caps Lock override             AND NOT turbo_ef3_pause       turbo_speed
                                     core_turbo_mode(1) = Smart
                                         AND NOT turbo_disk_access
                                         AND NOT turbo_ef3_pause
```

The settings are saved in the config file like all others. The menu line
that opens the submenu shows an active turbo, for example `Model: PAL C128 2x`
(`SUBMENU_SUMMARY` in `CORE/m2m-rom/m2m-rom.asm`). See
[The on-screen menu](menu.md).

## Where to find it in the code

| What | Where |
|---|---|
| Cycle states, PHI2 | `fpga64_sid_iec.vhd`: `sysCycleDef`, `sysCycle`, the PHI2 process |
| Slots and the clean-cycle rule | `fpga64_sid_iec.vhd`: `cpu_cyc`, `io_enable`, `enableCpu` |
| Turbo decision | `fpga64_sid_iec.vhd`: the process after `cpu_deferred` (`turbo_m`, `dma_active`, `cs_io`) |
| Waiting access | `fpga64_sid_iec.vhd`: `cpu_deferred`; `main.vhd`: `exp_port_we` |
| Which accesses are fast | `fpga64_buslogic.vhd`: `cs_turbo_eligible_o`, `cpu_ff00_wr`, the gating of `cs_romL`, `cs_romH`, `cs_ioE`, `cs_ioF` |
| `$D030` | `video_vicII_656x.vhd`: `turbo_reg`, `turbo_en`, `turbo_state` |
| Smart detector | `main.vhd`: `turbo_smart_iec_detector_proc`, `hw_iec_clk_sync_proc` |
| Mode bits for the core | `main.vhd`: `core_turbo_mode`, `turbo_ef3_pause`; `cartridge_heuristics.vhd`: `busy_o` |
| Menu decode, Caps Lock | `mega65.vhd`: `C_MENU_TURBO_*`, `c64_turbo_mode`, `c64_turbo_speed`; `m2m_keyb.vhd`: `handle_capslock` |
| Menu | `config.vhd`: `OPTM_G_TURBO_MODE`, `OPTM_G_TURBO_SPEED`; `m2m-rom.asm`: `SUBMENU_SUMMARY` |

## How to test a change

| Bench | Start | What it checks |
|---|---|---|
| `tb_turbo` | `CORE/vhdl/test/tb_turbo/run.sh` (default `all`; single parts: `baseline`, `new`, `smart`, `static`, `d6048db`) | the real core (T65, VIC-II, PLA, ROMs) with the cartridge glue of `main.vhd` and a model of a hardware cartridge with an access time. Accesses per cycle in every speed, I/O only in clean cycles, no turbo during DMA, `$D030`, every cartridge write exactly once, no select of a waiting access, `$FF00` at the PHI2 fall, the EF3 detection on R3, the Smart detector. With turbo `Off` the trace must equal the tree without the turbo work, clock by clock. `all` takes about two minutes with `JOBS=4`; needs nvc and GHDL |
| `tb_capslock` | `CORE/vhdl/test/tb_capslock/run.sh` | the keyboard chain with a model of the MEGA65 keyboard, the decode of `mega65.vhd`, the wiring of the four boards |
| menu | `python3 M2M/rom/tests/menu_test.py verify` | the menu lines and their dependencies |

`tb_turbo` contains copies of blocks of `main.vhd` between the markers
`-- [main.vhd copy begin]` and `-- [main.vhd copy end]` and fails if they no
longer match `main.vhd`. Change both together. Its `README.md` describes the
scenarios and checks.

A change at the Expansion Port also needs the benches there with the turbo
on: `CORE/vhdl/test/tb_recirq/run.sh turbo`, and `tb_vicdma` with
`EXTRA="-gTURBO_MODE=2 -gTURBO_SPEED=2 -gCPU_LOOP=1"`
([Testing without hardware](testing.md)).

On the hardware:

* Speed: a loop that counts per frame, with the screen on and off
  (`POKE 53265,11`); benchmarks such as Synthmark64.
* C128 mode: `PRINT PEEK(53296)` gives 255 with C128 off and 254 with C128 on;
  `POKE 53296,1` switches the turbo on.
* Smart: load from a simulated 1541 and 1581, the internal 1581, a real
  drive, with JiffyDOS and with a fast loader.
* Hardware cartridges in turbo: EF3 menu and a game started from it (R3 and
  R6), flashing an EF3 with EasyProg in Smart 4x (use a spare cartridge), a
  freezer, an REU started through `$FF00`.
* With turbo `Off`, nothing may change.

## Known limits

* In C128 mode a program that writes junk to `$D030` (some initialize the
  VIC-II with a loop over all its registers) switches the turbo on. A real C128
  does the same.
* On R3, R3A and R4 every write to `$DE00` while a hardware cartridge holds
  `/GAME` and `/EXROM` low (16K mode) starts an EF3 detection and pauses the
  turbo, usually for 200 ticks (about 6 µs). Cartridges that switch banks very
  often gain less. In C128 mode `$D030` reads `$FF` during such a pause.
* Smart breaks software that counts cycles, cartridges that watch the bus see
  up to four CPU addresses per PHI2-high phase, and the real speed-up is below
  2x, 3x or 4x (see the sections above).
