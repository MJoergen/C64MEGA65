# Hardware cartridges on the Expansion Port

Real cartridges, from a Commodore EPROM of 1983 to a microcontroller cartridge
of 2024, plug into the MEGA65 and expect a real C64. This chapter explains what
the core puts on the Expansion Port, tick by tick, and why. It covers the mode
"Use hardware slot" of the menu. Simulated cartridges (`.crt` files) are in
[Simulated cartridges](simulated-cartridges.md), the simulated REU is in
[The simulated REU](simulated-reu.md).

You should know the layers of the core from [Architecture](architecture.md).
The memory map modes and the PLA are explained in
[PLA and memory map](pla.md). Users find practical advice for many cartridges
in [cartridges.md](../cartridges.md).

* [What a cartridge expects](#what-a-cartridge-expects)
* [Between the FPGA and the slot](#between-the-fpga-and-the-slot)
* [Memory map modes and the two read paths](#memory-map-modes-and-the-two-read-paths)
* [One C64 cycle in 32 ticks](#one-c64-cycle-in-32-ticks)
* [A read from cartridge ROM, register by register](#a-read-from-cartridge-rom-register-by-register)
* [Address before select](#address-before-select)
* [Writes and the data bus](#writes-and-the-data-bus)
* [R/W in turbo mode](#rw-in-turbo-mode)
* [Quiet port in reset](#quiet-port-in-reset)
* [Reset in both directions](#reset-in-both-directions)
* [EasyFlash 3 on boards that cannot sense /RESET](#easyflash-3-on-boards-that-cannot-sense-reset)
* [The dot clock](#the-dot-clock)
* [DMA: a cartridge takes the bus](#dma-a-cartridge-takes-the-bus)
* [DMA cartridges and the VIC-II](#dma-cartridges-and-the-vic-ii)
* [The start of a DMA](#the-start-of-a-dma)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)
* [Cartridges that taught us something](#cartridges-that-taught-us-something)

## What a cartridge expects

The Expansion Port of a C64 is the 6510's bus, brought out to a 44 pin edge
connector. The CPU drives the address, the PLA derives the selects from it,
the VIC-II drives BA and makes the clocks. The makers of cartridges built
against the timing of these chips in real machines.

| Pin | Signal | On a C64 | What for |
|---|---|---|---|
| F, H, J ... Y | A15 ... A0 | out, in during DMA | address bus |
| 14 ... 21 | D7 ... D0 | both | data bus |
| 5 | R/W | out, in during DMA | high = read, low = write |
| E | PHI2 | out | system clock, about 1 MHz |
| 6 | DOT CLOCK | out | pixel clock, 8 times PHI2 |
| 12 | BA | out | low: the VIC-II needs the bus soon |
| 13 | /DMA | in | low: a cartridge takes the bus |
| 11, B | /ROML, /ROMH | out | select `$8000`-`$9FFF`; `$A000`-`$BFFF` or `$E000`-`$FFFF` |
| 7, 10 | /IO1, /IO2 | out | select `$DE00`-`$DEFF`, `$DF00`-`$DFFF` |
| 8, 9 | /GAME, /EXROM | in | the cartridge chooses the memory map |
| 4, D | /IRQ, /NMI | both (open collector) | interrupts |
| C | /RESET | both (open collector) | reset |
| 2, 3 / 1, 22, A, Z | +5 V / GND | | power |

The cartridges fall into three groups:

* **Plain ROM cartridges** (an EPROM and maybe a latch for the bank) answer
  within a few hundred nanoseconds and do not care much about exact moments.
* **Microcontroller cartridges** (Kung Fu Flash, TeensyROM, SideKick64, Idun)
  look at the pins every few nanoseconds and act on what they see in that
  moment. They are timed against the edges of PHI2 and against the order in
  which the lines change.
* **DMA cartridges** (Commodore REUs, 1541 Ultimate, TeensyROM, REU Grande)
  stop the CPU with /DMA and drive the bus themselves.

Our core makes every signal from one clock, `clk_main_i`, about 31.5 MHz in
PAL and 32.7 MHz in NTSC. So everything on the port happens at a clock edge.
The rest of this chapter is about which edge, and why.

## Between the FPGA and the slot

The FPGA has 3.3 V pins, the port has 5 V lines. In between are level shifters.
The picture shows the R6; the other boards differ in the single lines (table
below).

```text
     FPGA (main.vhd)                    MEGA65 board                    slot
 +-----------------------+
 | cart_a_o, cart_a_i    |<==> 16 bit transceiver, dir. cart_addr_oe_o <==> A15-A0
 | cart_d_o, cart_d_i    |<==> transceiver, dir. cart_data_oe_o        <==> D7-D0
 | BA, R/W, /IO1, /IO2   |<==> transceiver, ONE dir. cart_ctrl_oe_o    <==> BA, R/W,
 |                       |     for all four lines                           /IO1, /IO2
 | PHI2, DOT CLOCK       |---> buffer ------------------------------------> PHI2, DOT CLOCK
 | /DMA                  |<--- buffer <------------------------------------ /DMA
 | /ROML, /ROMH, /RESET, |<--> single gate buffers, one enable per line <--> /ROML ...
 | /GAME, /EXROM, /NMI,  |                                                  /IRQ
 | /IRQ                  |
 | cart_en_o             |---> enable of the buffers, 5 V of the slot
 +-----------------------+
        R6: every port line has a pull-up to 5 V, 4.7 kOhm (3.3 kOhm on /GAME, /EXROM)
```

On the R6 the transceivers are SN74LVCH16T245. The "H" means bus hold: a weak
latch keeps the last level of a line that nobody drives. Three facts about this
circuit decide a lot of what follows:

1. **BA, R/W, /IO1 and /IO2 share one direction pin.** The FPGA can only drive
   all four or listen to all four. During a DMA we want to listen to the R/W of
   the cartridge and at the same time drive BA. That does not work, and several
   sections below are about living with it.
2. **A line that is let go while it is low does not stay low.** The pull-up
   wins against the bus hold, in practice after roughly 100 ns, but this
   differs from board to board and from line to line, and the data sheet does
   not even guarantee it. A released data bus reads `$FF` within a C64 cycle.
   A line that is let go while it is high stays high. Therefore we drive a
   control line to its inactive level before we let go of it.
3. **The port has no output timing constraints** in the XDC files. The routes
   from the output registers to the pins differ for every line and every build,
   so two lines that leave the FPGA at the same clock edge arrive at the
   cartridge in an order that nobody controls. Never rely on that order.

The boards differ in the single lines:

| Line | R3, R3A, R4 | R5, R6 |
|---|---|---|
| /RESET | output only | both directions: driven only when low, sensed otherwise |
| /GAME, /EXROM, /NMI, /IRQ | input only | both directions (the core uses them as inputs only) |
| /ROML, /ROMH | output, released together with the BA/R/W/IO transceiver | output, own enable |
| 5 V of the slot | always on | switched by `cart_en_o` |

The top files (`M2M/vhdl/top_mega65-r3.vhd` to `top_mega65-r6.vhd`) turn the
`*_oe_o` signals of `main.vhd` into tri-state buffers and direction pins.

On R5 and R6, `cart_en_o` switches the 5 V of the slot and enables the buffer
that also carries the lines of joystick port B. That is why
`handle_hardware_expansion_proc` sets `cart_en_o` to `'1'` in every mode:

```vhdl
-- Due to a bug in the R5/R6 boards, the cartridge port needs ALWAYS to be enabled,
-- otherwise joystick port B is not working correctly
cart_en_o       <= '1';
```

Do not "fix" this. A side effect on R5 and R6: while the FPGA is being
configured, the slot has no power, so every start of a core is a power cycle
for the cartridge.

All inputs pass one register first (`cart_input_pipeline_proc`, signals
`cart_in_*_q`). The lines are asynchronous to `clk_main_i`, and during a DMA
the address lines go straight to the block RAM of the C64 RAM. A block RAM
whose address setup time is violated can corrupt its contents even when it is
not written (Xilinx UG473), and without these registers we saw that happen.

In "Simulate cartridge" mode the core lets go of every line that it can let
go of, and PHI2 and the dot clock stay low. A cartridge in the slot has power,
but no clock.

## Memory map modes and the two read paths

The cartridge chooses the memory map (8K, 16K or Ultimax) with /GAME and
/EXROM. The decoding is done by `fpga64_buslogic.vhd` inside the MiSTer core,
with our fixes; [PLA and memory map](pla.md) explains the modes. For the port,
two things of the Ultimax mode are important:

* **The VIC-II fetches from the cartridge.** In Ultimax mode a VIC-II access to
  `$3000`-`$3FFF` of its bank selects /ROMH. The VIC-II has 14 address lines,
  but on a real C64 only A0 to A11 of them reach the bus of the port. Nobody
  drives A12 to A15 while the VIC-II has the bus, and pull-ups make them 1
  ("The C64 PLA Dissected"). So `cart_out_a` forces A15 and A14 to 1 when
  `core_umax_romh` is set, and the cartridge sees `$F000`-`$FFFF`. In all
  other VIC-II cycles our port shows the full address of the VIC-II, with the
  bank bits of CIA 2, where a real C64 shows `$Fxxx`.
* **The unmapped areas belong to the cartridge.** In Ultimax mode most of the
  address space has no RAM and no select. A cartridge like the IDE64 decodes
  the address itself and answers there (GitHub issue #176). The core reads
  these areas from the port (`core_umax_unmapped`) and does not write its own
  RAM there.

A CPU read from the cartridge reaches the CPU on one of two paths:

* **ROM areas** (/ROML, /ROMH, Ultimax unmapped): `cpu_data_in_proc` puts
  `cart_in_data` on `c64_ram_data`, the data input of the core's RAM port.
* **I/O areas** (/IO1, /IO2): `handle_cores_expansion_port_signals_proc` gives
  `cart_in_data` to the I/O multiplexer of the core (`core_io_data`,
  `core_io_ext`). The simulated REU (`$DF00`-`$DF1F`) and RR-Net
  (`$DE02`-`$DE0F`) use the same path and win in their windows, while the
  cartridge in the slot still sees its select.

A new simulated I/O device that has to answer while a hardware cartridge sits
in the slot does it the same way: in its window it sets `core_io_ext` and
`core_io_data` and keeps `core_io_rom` at `'0'`, because the bus logic tests
`io_rom` first. The simulated REU is the template.

## One C64 cycle in 32 ticks

The MiSTer core runs a state machine `sysCycle` with 32 states per C64 cycle,
one per clock tick of `clk_main_i`. Ticks 0 to 15 are, in this order,
`CYCLE_EXT0`-`CYCLE_EXT3`, `CYCLE_DMA0`-`CYCLE_DMA3`, `CYCLE_EXT4`-`CYCLE_EXT7`
and `CYCLE_VIC0`-`CYCLE_VIC3`, so `CYCLE_EXT5` is tick 9. Ticks 16 to 31 are
`CYCLE_CPU0` to `CYCLE_CPUF` (`CYCLE_CPUC` is tick 28). A tick is 31.7 ns in
PAL and 30.6 ns in NTSC. We write "edge n" for the rising clock edge into
tick n, and 0' for tick 0 of the next cycle.

This is the picture that we use for the rest of the chapter. It shows one CPU
write cycle and the moments at which the core samples something.

```text
               <-- VIC-II half, ticks 0-15 ---><--- CPU half, ticks 16-31 ---->
tick           0       4       8       12      16      20      24      28      0'
PHI2           __________________________________/~~~~~~~~~~~~~~~~~~~~~~~~~~~\_____
DOT CLOCK      ____/~~~\___/~~~\___/~~~\___/~~~\___/~~~\___/~~~\___/~~~\___/~~~\___
address pins   ==X= VIC-II address ==============X= CPU address =================X=
R/W (write)    ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\_______________________________/~
/ROML ... /IO2 ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\_____________________________/~
data (write)   --------------------------------X= write byte ====================X-
                 ^ BA changes
                 ^ /DMA taken    ^ /DMA taken
                                             ^ VIC-II fetch from the cartridge
                                                                       ^ DMA write
                                                                             ^ CPU read
```

| Event | Edge | Notes |
|---|---|---|
| PHI2 rises, falls | 17, 31 | high for 14 ticks (444 ns PAL, 428 ns NTSC), low for 18 |
| Address and R/W of a CPU access | 17 until 1' | registered, see the next section |
| /ROML, /ROMH, /IO1, /IO2 of a CPU access | 18 until 1' | one tick after the address |
| Write data of the CPU | 16 until 1' | one tick before PHI2 rises; one exception in [Writes and the data bus](#writes-and-the-data-bus) |
| The core takes the byte of a CPU read | 31 | the edge at which PHI2 falls |
| VIC-II address | 2 until 17 | tick 1 still shows the VIC-II address of the cycle before |
| The core takes the byte of a VIC-II fetch from the cartridge | 15 | two ticks before PHI2 rises |
| BA | 1 | badlines and sprites alike |
| /DMA is taken | 1 and 9 | see [DMA: a cartridge takes the bus](#dma-a-cartridge-takes-the-bus) |
| A DMA write reaches the C64 RAM | 28 | address, data and R/W sampled at edge 28 |

PHI2 is made in `fpga64_sid_iec.vhd`: it is set when `sysCycle` is `CYCLE_CPU0`
and cleared when it is `CYCLE_CPUE`, so it is high in ticks 17 to 30. A real C64
has a PHI2 of about 50 % duty cycle; ours is low for 18 ticks and high for 14.
The frequency is the clock of the core divided by 32: 985,243 Hz in PAL and
1,022,727 Hz in NTSC. With HDMI flicker-free on, the core switches now and then
to a slightly different clock (PHI2 982,781 Hz in PAL, 1,024,678 Hz in NTSC,
see [Clocks and resets](clocks-and-resets.md)).

PHI2 and BA go to the pins without a register of `main.vhd`: PHI2 is a
register inside the core, and BA comes from registers of the VIC-II. The
address, R/W and the four selects go through registers in `main.vhd`. The
reason is the address multiplexer in `fpga64_buslogic.vhd`: its inputs
(`cpuHasBus`, `aec`, the CPU address, the VIC-II address) change at the same
clock edge when the bus goes from the CPU to the VIC-II or back, and the
multiplexer glitches in that moment. A cartridge that latches something on an
edge of a select takes such a glitch for real. The registers show only the
settled value, one tick later.

## A read from cartridge ROM, register by register

Let us follow one read. At reset the Kernal looks for the signature "CBM80" at
`$8004` to find out whether a cartridge wants to start. An 8K cartridge is in
the slot, and the CPU reads `$8004`.

```text
  bus of the core in tick 16      registers in main.vhd                            pins
  c64_ram_addr_o = $8004 ------> [cart_out_a_q] ---------------------------------> A15-A0
  not exp_port_we -------------> [cart_out_rw_q] --------------------------------> R/W
  cart_out_roml_n = 0 ---+-----> [cart_out_roml_n_q] --+
                         |                            OR --> [cart_pin_roml_n_q] --> /ROML
                         +-----------------------------+
  cart_out_sel = 1 -------------> data bus released at once
  CPU <-- c64_ram_data <-- cart_in_data <-- [cart_in_d_q] <------------------------ D7-D0
```

Tick by tick:

* **Tick 16** (`CYCLE_CPU0`): the CPU gets the bus (`cpuHasBus`), the bus logic
  decodes `$8004` and sets `core_roml`. The live decode `cart_out_sel` lets go
  of the data bus at once, one tick before anything else changes at the pins.
* **Edge 17**: `cart_out_a_q` shows `$8004`, `cart_out_rw_q` shows a read, and
  PHI2 rises. `cart_out_roml_n_q` is low now, but the pin is not driven from it.
* **Edge 18**: `cart_pin_roml_n_q` falls, so /ROML falls at the pin. The EPROM
  of the cartridge starts to put its byte on the bus.
* **Edge 31**: the input register `cart_in_d_q` takes the byte from the pins.
  In tick 31, `handle_hardware_expansion_proc` routes it through
  `cart_in_data` and `cpu_data_in_proc` to the CPU, which latches it at edge 0'
  (its `enableCpu` is high in tick 31). PHI2 falls at the same edge 31. A real
  6510 latches its data at the falling edge of PHI2, too.
* **Edge 1'**: the address of the VIC-II replaces `$8004`, /ROML rises with it,
  and the FPGA drives the data bus again (`cart_out_sel_q`, the registered
  decode, kept it released until here).

When the C64 reads something that is not a cartridge, the FPGA drives the data
bus with what the RAM of the C64 delivers (`c64_ram_data_i`), and with the
CPU's byte in a write cycle. So the port carries every transfer of the bus,
like on a real C64.

The same register chain serves the VIC-II when it fetches from the cartridge in
Ultimax mode. In the PHI2-low half its address is on the pins from edge 2, and
the core takes the byte at edge 15, two ticks before PHI2 rises. In the PHI2-high
half (a badline or a sprite fetch) the address comes one tick after the PHI2
rise, and the byte is taken at edge 31 like a CPU read.

## Address before select

On a real C64 the PLA and the I/O decoder make /ROML, /ROMH, /IO1 and /IO2 out
of the address. So the address is always there first: 25 to 40 ns before /ROML
and /ROMH, longer before /IO1 and /IO2. Cartridges rely on this, mostly without
knowing it.

The Idun cartridge is a good example. It answers ROM reads with a Propeller
microcontroller that looks at its pins every 10 ns, and it uses two program
loops for its ROM: one waits for "PHI2 high, R/W high, /ROML low, A8 low" and
answers `$8000`-`$80FF`, the other waits for the same with A8 high and answers
`$8100`-`$81EF`. The outputs of both loops are ORed onto the data bus. Now take
our read of `$8004`. In the cycle before, the VIC-II had the bus with an
address that had A8 high. If /ROML and PHI2 reach the cartridge one nanosecond
before A8 falls, the loop for `$81xx` starts. It reads A0 to A7 a little
later, finds `$04` and puts byte 4 of its own table on the bus, a piece of its
program code. The loop for `$80xx` starts 10 ns later and puts the right byte
`$C3` there. The C64 reads `$C3` ORed with the wrong byte, for example `$E7`.
The Kernal does not find "CBM80" and starts BASIC.

Our port puts the address and the selects out through registers, and two
registers that change at the same clock edge arrive in an order that only the
routing decides (see [Between the FPGA and the slot](#between-the-fpga-and-the-slot)).
So the rule is: **the select of an access is asserted one tick after its
address, and released together with it.**

```text
tick                 16      20      24      28      0'
PHI2           ________/~~~~~~~~~~~~~~~~~~~~~~~~~~~\_________
address, R/W   ========X= $8004, read =================X=====
/ROML          ~~~~~~~~~~\_____________________________/~~~~~
                       |<>| one tick: 31.7 ns PAL, 30.6 ns NTSC
```

`cart_output_pipeline_proc` has two registers for each select. The first one
(`cart_out_roml_n_q` and so on) changes with the address. The second one, which
drives the pin (`cart_pin_roml_n_q`, `cart_pin_romh_n_q`, `cart_pin_io1_n_q`,
`cart_pin_io2_n_q`), samples the decode ORed with the first register:

```vhdl
cart_pin_roml_n_q <= cart_out_roml_n or cart_out_roml_n_q;
```

So it falls one tick after the first register and rises together with it. As
a side effect, a decode that is low for one tick only never reaches the pin. In
Ultimax mode the decode of /ROMH has such pulses whenever the stale VIC-II
address at the start of a cycle selects ROMH and the new one does not. Nothing
else on the port changes.

**The price.** Every time that starts at a select is one tick shorter. A real
C64 gives less time in all cases but one: the Kung Fu Flash 1 and 2 start a
timer at the falling edge of PHI2 and look at the selects at a fixed time
after it. Our select comes 19 ticks after that edge, earlier than on the real
C64s that were measured. What gives the Kung Fu Flash its margin is its own
reaction time, which is not in its source code. We believe that it is enough,
but we cannot prove it.

| Time | Our port | Real C64 |
|---|---|---|
| Address valid before /ROML, /ROMH | one tick | 25 to 40 ns |
| Select after the PHI2 rise | one tick | about 100 to 165 ns |
| Select to the core taking a CPU read (edge 18 to 31) | about 410 ns PAL, 395 ns NTSC | about 225 to 350 ns |
| Select after the PHI2 fall of the cycle before | about 600 ns PAL, 580 ns NTSC | about 595 to 695 ns |

> **CAUTION:** Never move a select back onto the clock edge of its address: the
> Idun fails again. And do not delay the selects any further: the Kung Fu Flash
> has no time to spare.

**VIC-II fetches in Ultimax mode.** /ROMH of a VIC-II fetch passes the same
second register, but there the rule is not exact. The VIC-II model registers
its address, so the bus still has the address of the cycle before in tick 0,
and the pins show it in tick 1; the address of the fetch reaches the pins at
edge 2. If the old address selected ROMH as well (the usual case: the idle
address `$3FFF`, refresh addresses, graphics in `$3000`-`$3FFF`), /ROMH falls
at edge 2 together with the new address, otherwise at edge 3. A ROM takes its
access time from the later of address and select, so this does not hurt. A
VIC-II fetch from ROMH that is followed by a CPU access of ROMH keeps /ROMH low
across the change of the address, as on a real C64.

## Writes and the data bus

A CPU write, for example `STA $DE00` with `$5A` (a bank switch of many
cartridges):

| Edge | Pins |
|---|---|
| 16 | the FPGA drives `$5A` on the data bus |
| 17 | address `$DE00`, R/W low; PHI2 rises |
| 18 | /IO1 falls |
| 31 | PHI2 falls: the cartridge takes the byte here at the latest |
| 1' | address, R/W, /IO1 and the data change to the next transfer |

The direction of the data bus (`cart_data_oe_o`) and the byte on it
(`cart_d_o`) are controlled by two versions of the decode "this access is for
the cartridge":

* the live decode `cart_out_sel`, one tick ahead of the address pins. It opens
  the window early: the FPGA lets go of the data bus one tick before the
  address of a read appears, and puts the byte of a write on the bus one tick
  before R/W falls.
* the registered decode `cart_out_sel_q`, in phase with the address pins. It
  keeps the window open until edge 1', where the address changes and the
  select rises.

In tick 0' the core already works on the next cycle and its data output may
have changed. That is why `cart_out_d_q` keeps a copy of the written byte for
this last tick.

One exception: in Ultimax mode the stale VIC-II address of tick 0' can select
ROMH. Then the live decode turns the data bus to input already in tick 0', one
tick before the select of the write rises. The bus hold keeps the byte for
that tick.

### R/W in turbo mode

In the turbo modes the CPU runs up to four accesses in one C64 cycle (see
[Turbo modes](turbo.md)). A cartridge cannot follow that, so every access to
the port waits for a "clean" cycle: one in which the CPU has not run yet. There
it runs in the normal slot at `CYCLE_CPUC` and the cartridge gets the same
window as with the turbo off. Such accesses are /ROML, /ROMH, /IO1, /IO2, the
Ultimax unmapped area and the write to `$FF00` that triggers a hardware REU.

While such an access waits, the CPU already has the bus with it, and
`fpga64_sid_iec.vhd` sets `cpu_deferred`. The bus logic gates the four selects
while the access waits. But the Ultimax unmapped area and `$FF00` have no
select, and a cartridge that samples R/W at the falling edge of PHI2 would see
a waiting write twice: in the waiting cycle and in the clean one. So the port
does not use `c64_ram_we` but

```vhdl
exp_port_we <= c64_ram_we and not core_cpu_deferred;
```

`exp_port_we` feeds the R/W register and the direction of the data bus, so a
waiting write looks like a read at the port until it runs. With the turbo off,
`core_cpu_deferred` is always `'0'`. The simulated REU uses `exp_port_we` as
well, so its `$FF00` trigger fires in the same cycle as the one of a real REU.

The RAM accesses of the turbo slots still put their addresses on the pins, up
to four per PHI2-high half, without a select; see
[What a hardware cartridge sees](turbo.md#what-a-hardware-cartridge-sees).

## Quiet port in reset

A real C64 is not quiet during a reset: the CPU is held, but the VIC-II goes on
fetching, so the address bus changes twice per cycle. Our core does the same.
With a cartridge that asserts Ultimax, every VIC-II fetch at `$3xxx` also
pulses /ROMH, and 16 address lines, /ROMH and the data direction all change at
the edge at which PHI2 rises.

The Kung Fu Flash 2 holds the C64 in reset after its power-up and measures
PHI2 until it has seen 100 periods in a row that fit into a narrow window. One
bad period restarts the count. On an R5 or R6 it does not finish that check on
such a busy port: its LED blinks and the screen stays black. The C128 core for
the MEGA65 keeps its port static in reset, and there the cartridge starts on
the same machine. Our best explanation is that the many edges at the PHI2 rise
disturb its measurement of PHI2 (ground bounce or crosstalk). This is likely,
but nobody has seen it on an oscilloscope.

So in hardware-slot mode the port is quiet in every C64 cycle in which the
core's reset is active (GitHub issue #233):

* the address lines show `$0000` (the CPU half of a reset cycle shows that
  anyway),
* /ROML, /ROMH, /IO1, /IO2 and R/W are high,
* the data bus is released.

PHI2, the dot clock, BA, /RESET, the sensing of the cartridge's lines and the
whole handling of /DMA go on as usual. During a DMA in reset only /ROML and
/ROMH stay high (on R5 and R6; on R3 and R4 a DMA releases them anyway).

Why `$0000` and not the last address before the reset? After a reset at the
READY prompt the last address is in the Kernal. A 1541 Ultimate with its Kernal
replacement switched on probes, outside Ultimax mode, every write and every
PHI2-high read with BA high in `$E000`-`$FFFF`, without looking at any select.
A held Kernal address would make it probe in every cycle of the reset.
Released address lines would float to `$FFFF` through the pull-ups, which is
as bad.

**When the port goes quiet.** `fpga64_sid_iec` samples its `reset_n` input
once per cycle, in tick 31, the tick in which PHI2 falls. `cart_quiet_proc`
samples the same signal, `reset_core_n`, in the same tick, so `cart_quiet` is
the core's own view of the reset. It changes at edge 0 and gates the inputs of
the pin registers in `cart_output_pipeline_proc`, so the pins go quiet, and
come back, at edge 1, where they change from one cycle to the next anyway. The
last cycle before a reset and the first one after it appear on the port
complete. `cart_quiet_q`, one tick later, releases the data bus.

```text
tick             26  28  30  0   2   4            26  28  30  0   2   4
PHI2           ~~~~~~~~~~~~\_____________  ...  ~~~~~~~~~~~~\_____________
reset_core_n   ~~~~\_____________________  ...  ______/~~~~~~~~~~~~~~~~~~~
cart_quiet     ______________/~~~~~~~~~~~  ...  ~~~~~~~~~~~~~~\___________
port quiet     ________________/~~~~~~~~~  ...  ~~~~~~~~~~~~~~~~\_________
               last live cycle | in reset              in reset | live again
```

A reset that is shorter than a cycle and does not cover tick 31 is seen
neither by the core nor by the port. The gate acts on the inputs of the
registers, so the pins stay plain register outputs. The registers and
`cart_quiet` start with the quiet values: the port is quiet from the first
clock edge.

> **CAUTION:** The two samplers only agree as long as the core is not paused.
> With `pause_i = '1'` PHI2 stops, `cart_quiet` keeps its value, but the core
> goes on sampling its reset. This core never pauses the C64 (`OPTM_PAUSE` is
> false in `config.vhd`). If you change that, give `cart_quiet_proc` a sampling
> condition that does not depend on PHI2.

The EasyFlash 3 holds /GAME low during the resets that it makes itself and
releases it at the first /ROMH after them. With the quiet port that /ROMH can
only come from the first live cycles, and that is still early enough: the EF3
releases /GAME at least three cycles before the CPU fetches the reset vector,
at every raster position (`tb_ef3reset` checks this).

## Reset in both directions

**From the core to the cartridge.** In hardware-slot mode
`handle_hardware_expansion_proc` drives

```vhdl
cart_reset_o    <= reset_core_int_n when cart_reset_counter = 0 and
                                         cart_res_flckr_ign = 0 else '1';
cart_reset_oe_o <= not cart_reset_o;
```

`reset_core_int_n` is the reset that the core itself wants: the reset button of
the MEGA65, the soft resets of the Shell, the hard reset, the reset after a
change between PAL and NTSC. It is not `reset_core_n`, which also contains the
reset that a cartridge makes. A cartridge that pulls /RESET wants to reset the
C64, not itself, so we must not echo its reset back. On R5 and R6 the output
enable makes /RESET an open-collector line: we drive it only while it is low.
On R3 and R4 the pin is a plain output.

> **CAUTION:** Never drive /RESET from `reset_core_n`. On R5 and R6 the core
> reads its own low /RESET back through `cart_in_reset_n_q`, and
> `combined_reset_proc` would then hold `reset_core_n` low for ever.

**From the cartridge to the core.** On R5 and R6 `combined_reset_proc` turns a
low `cart_in_reset_n_q` into `reset_core_n = '0'`, the normal soft reset of the
C64, in both modes of the menu. Like every soft reset it is ignored while a
virtual drive writes its data back to the SD card (`prevent_reset`). On R3 and
R4 the core cannot see it: the top files tie `cart_reset_i` to `'1'`. The
reset buttons of cartridges do not work there (see
[cartridges.md](../cartridges.md) for what users can do), with one exception,
the next section.

A soft reset starts a cartridge, a hard reset (a long press of the reset
button) leaves it, for hardware cartridges as well; see
[The CBM80 trick](clocks-and-resets.md#the-cbm80-trick).

## EasyFlash 3 on boards that cannot sense /RESET

The menu of the EasyFlash 3 starts a slot like this: it writes the mode of the
slot to its register at `$DE0F` and then pulls /RESET, so that the C64 starts
again with the new cartridge. On R3, R3A and R4 the core does not see that
reset. So we recognize the EF3 by what its menu does on the bus, and then
reset the C64 ourselves when it writes `$DE0F` (GitHub issue #60).

`cartridge_heuristics.vhd` waits for this pattern while /GAME and /EXROM are low
(16K mode):

```text
IDLE --write to $DE00 (falling /IO1)-->  STAGE1
     --write to $DE0E within 200 ticks--> STAGE2
     --/IO1 rises------------------------> STAGE3
     --next PHI2 fall: address $0108-----> STAGE4
     --next PHI2 fall: address $0109-----> STAGE5
     --next PHI2 fall: address $0013-----> DONE: is_an_ef3_o = '1'
```

Any other address in stages 3 to 5, a timeout in stage 1, a reset, or /GAME or
/EXROM going high sends it back to `IDLE`. The last three stages are the stack
and zero page accesses of the EF3 menu's code right after the write.

Once the EF3 is recognized, `handle_cartridge_triggered_resets_proc` (it acts
only for `G_BOARD` = `MEGA65_R3` or `MEGA65_R4`) watches for a write via /IO1
to `$DE0F` with one of the values `$00`, `$04`, `$05` or `$07`: the EF3 modes
that end in a reset. Then it loads `cart_reset_counter` with `C_EF3_RESET_LEN`
(7 PHI2 cycles, the reset length of the EF3). While the counter runs,
`hard_reset_proc` holds `reset_core_int_n` low (unless `prevent_reset`), and
`cart_reset_o` stays high: the EF3 resets the C64, not itself.
`cart_res_flckr_ign` keeps /RESET high for the moment in which the core's
reset is still low after the counter has run out.

This process uses `reset_soft_i` and `reset_hard_i` directly, against the rule
of `main.vhd`. It cannot use `reset_core_n`: that goes low as soon as the
counter runs, and would clear the counter at once.

The Kernal mode of the EF3 (`$02`) is not supported. In that mode the EF3 drives
address line A14 against the C64 to replace the Kernal. Behind the MEGA65's
transceivers this becomes a fight between two drivers, which could damage the
transceiver or the cartridge.

The heuristics expect one CPU access per PHI2 cycle. In turbo mode the core
therefore pauses the turbo while a detection runs (`turbo_ef3_pause`, a few
microseconds after each write to `$DE00`), on R3 and R4 in hardware-slot mode
only. On R5 and R6 none of this is needed, and `cart_reset_counter` stays 0.

## The dot clock

On a real C64 the dot clock is the pixel clock of the VIC-II: eight periods per
PHI2 cycle (7.88 MHz in PAL), a 50 % square wave. Inside our core the pixel
clock is a clock enable, `enablePixel`, which is high for one tick in four
(`core_dotclk`). Its rising edge comes at the same clock edge as the falling
edge of PHI2.

The MOS 8726 in the Commodore REUs makes the control signals of its DRAM from
the dot clock. So `cart_dotclk_shape_proc` turns the pulse into a square wave of
2 ticks high and 2 ticks low and places it so that each PHI2 edge is one full
tick away from the nearest dot clock edge (GitHub issue #259):

```text
tick           12      16      20      24      28      0'
core_dotclk    ______/~\_____/~\_____/~\_____/~\_____/~\_____
DOT CLOCK pin  ____/~~~\___/~~~\___/~~~\___/~~~\___/~~~\___/~
PHI2           __________/~~~~~~~~~~~~~~~~~~~~~~~~~~~\_______
```

The pin rises at the edges into ticks 2, 6, ..., 30 and falls at 0, 4, ..., 28.
PHI2 rises one tick after a falling edge (16, 17) and falls one tick after a
rising edge (30, 31). The pixel enable inside the core is not touched.

The selects of a CPU access fall at edge 18, which is a rising edge of the
dot clock. Only a cartridge that samples a select with the dot clock, without a
synchronizer, could notice that. We do not know of one.

## DMA: a cartridge takes the bus

A DMA cartridge pulls /DMA low. On a real C64 this takes the 6510's address
and data lines off the bus at once and stops the CPU at its next read. The
cartridge drives address, data and R/W in the PHI2-high half of each cycle; the
VIC-II keeps its PHI2-low half.

In our core:

* `fpga64_sid_iec.vhd` takes /DMA into `dma_active` at two points of the
  cycle, `CYCLE_EXT1` and `CYCLE_EXT5` (ticks 1 and 9). With the input
  register this means: a /DMA that is low at the pin before edge 1 becomes
  active at edge 2, one that is low before edge 9 becomes active at edge 10.
  A later one waits for edge 2 of the next cycle. The CPU half of that cycle
  belongs to the cartridge.
* While `dma_active` is set, the CPU is held, and the address, the data and
  the write enable of the core's bus come from the port: `core_dma_addr`,
  `core_dma_dout` and `core_dma_we` are the input registers of the address,
  data and R/W pins.
* The FPGA lets go of the address and the data bus as soon as it sees /DMA
  low, and of the BA/R/W/IO transceiver four ticks later (see
  [The start of a DMA](#the-start-of-a-dma)).
* From then on, while the cartridge's R/W is high (it reads, or it waits), the
  FPGA drives the data bus with the data of the C64 RAM
  (`cart_d_o <= core_dma_din`), in both halves of the cycle, as a real C64 does.

```text
DMA read:   from edge 16 on, an address that is on the pins at edge n
            has its RAM byte on D7-D0 from edge n+1, until edge 1'
DMA write:  address, data and R/W sampled at edge 28 --> C64 RAM written in tick 28
```

The C64 RAM is read at every clock edge. It is written only in the tick of
`CYCLE_CPUC`, the one tick of the CPU half in which `ramCE` is active, so a
cartridge that writes has to have address, data and R/W valid at edge 28,
three ticks (95 ns PAL) before PHI2 falls.

The same DMA interface of the MiSTer core also serves the simulated REU and the
bank switching of simulated cartridges. In hardware-slot mode
`handle_hardware_expansion_proc` connects it to the port while
`cart_in_dma_n_q` is low, and to the simulated REU otherwise.

## DMA cartridges and the VIC-II

A badline needs 40 extra memory accesses of the VIC-II in the PHI2-high half,
a sprite two per line. The VIC-II pulls BA low three cycles before it takes the
bus. In these three cycles a real C64 still answers whoever drives the bus:
AEC, the input of the 6510 that switches its address and R/W drivers off, goes
low in the PHI2-high half only from the fourth BA-low cycle on. A 6510 uses
the three cycles for its writes and stops at its first read. The VIC-II of the
core does the same: `baCnt` counts the BA-low cycles, and `addrValid` (`aec`
in `fpga64_sid_iec.vhd`; 1 means that the VIC-II drives the address, the
opposite polarity of AEC) goes high in the PHI2-high half only when the count
has reached four. A badline, cycle by cycle:

```text
cycle            c      c+1    c+2    c+3    c+4    ...    c+43   c+44
BA               ~~~~~~~\_________________________________________/~~~~~
baCnt            0      1      2      3      4      ...    4      0
PHI2-high half   CPU    CPU*   CPU*   CPU*   VIC    ...    VIC    CPU
DMA cartridge    DMA    grace  grace  grace  stall  ...    stall  DMA
                        * a 6510 only for its writes; grace: see below
```

Modern DMA cartridges (REU Grande, TeensyROM, 1541 Ultimate) stop as soon as
BA falls and wait until it rises. For them it is enough that the core does not
serve DMA cycles while BA is low. The Commodore REUs 1700, 1764 and 1750 are
different.

A Commodore REU holds up to 512 kB of RAM and a DMA controller, the MOS 8726
REC (RAM Expansion Controller). The C64 programs it through its registers at
`$DF00`-`$DF0A` and starts a transfer with a write to `$DF01`. Then the REC
pulls /DMA and does one access per cycle in the PHI2-high half:

```text
transfer  the REC on the C64 bus   what it does
stash     R  R  R  R  R  ...       C64 RAM -> REU
fetch     W  W  W  W  W  ...       REU -> C64 RAM
swap      R  W  R  W  R  W  ...    exchanges the two, a read and a write per byte
verify    R  R  R  R  R  ...       compares C64 RAM with the REU
```

What the REC does while BA is low is known from the cycle exact REU model of
VICE and from VICE's test programs with reference data of real C64s.
Everything in this section happens only in hardware-slot mode while a
cartridge holds /DMA low.

### What a genuine REU does while BA is low

1. **After a write**, the REC does one more access in the first BA-low cycle:
   the next write of a fetch, or the next read of a swap.
2. **A read that is on the bus while BA is low is held**, like a 6510 holds a
   read with RDY low, until the VIC-II takes the bus. The REC latches the data
   bus in every one of these cycles. In a stash or a verify this is the read
   of the next byte, which does not count, but the verify compares what it
   latched. In a swap it is the counted read of the first BA-low cycle, and the
   REC stores what it latched in the third cycle into the REU.
3. **The last byte of a swap is an exception.** If the read of the first
   BA-low cycle was the last read of the swap, the REC does not hold it. It
   writes the byte to the C64 in the second BA-low cycle, and the transfer is
   over.

If the core does not answer these cycles, the data bus floats and reads `$FF`
through the pull-ups. Then a verify reports a FAULT on the first byte after
each stall (`$FF` itself never fails), a swap stores `$FF` in the REU, and a
fetch loses a byte. The REU test program of CMD's 1750XL shows these faults
whenever the screen is on.

### Grace cycles

So the core goes on serving the cartridge in the BA-low cycles in which a real
C64 still answers. We call them grace cycles. `cart_dma_ba_proc` decides
whether there is a grace and what kind; it remembers the direction of the last
two served cycles (`core_dma_last_we`, `core_dma_prev_we`) to tell the three
transfer types apart:

| The last served cycle was | Transfer | Grace when BA falls |
|---|---|---|
| a read after a read (or the first access) | stash, verify | 3 grace cycles, each a read |
| a write after a read | swap | 3 grace cycles, each a read; the second one senses R/W |
| a write after a write (or the first access) | fetch | 1 grace cycle, a write, only at the next address |
| a read after a write | swap | none: the REC stops at once |

Three cycles, because the VIC-II takes the bus in the fourth. A grace ends
early when BA rises, and everything is cleared when /DMA goes high. Only cycles
served with BA high go into the history. At the end of a grace the grace goes
in as well (grace reads as one read, a write found in the sense cycle as a
write after a read), so that the transfer goes on right after the stall.

`core_dma_grace` goes into the `dma_grace` input of `fpga64_sid_iec.vhd`, which
gives the CPU half of that cycle to the DMA master although BA is low (like
`ba_dma` of the VIC-II does for the simulated REU). In a grace cycle
`handle_hardware_expansion_proc` drives the BA/R/W/IO transceiver itself: BA
low, /IO1 and /IO2 high, and R/W in the direction of the cartridge. A read
grace drives the RAM byte for whatever address the cartridge shows. A write
grace accepts the write only if the cartridge addresses the byte after its last
write (`core_dma_last_addr_p1`), so that an idle cartridge that leaves its last
address on the bus cannot write stale data into the RAM.

Let us follow a verify of 256 bytes that a badline meets after byte 5:

```text
cycle   BA    the REC on the bus                core
c       high  read byte 5 (counted)             normal DMA read
c+1     low   read byte 6 (held, not counted)   grace read 1: RAM byte driven
c+2     low   read byte 6 (held)                grace read 2: RAM byte driven
c+3     low   read byte 6 (held)                grace read 3: RAM byte driven
c+4     low   waits                             stall: the VIC-II has the bus
...     low   waits                             stall
c+44    high  read byte 6 (counted)             normal DMA read
```

The REC compares what it latched in c+1 to c+3 with the byte in the REU. With
the RAM byte on the bus, the compare is right.

A swap that a badline meets after the write of byte 5:

```text
cycle   BA    the REC on the bus                      core
c       high  write byte 5 into the C64               normal DMA write
c+1     low   read byte 6 (counted, held)             grace read 1: RAM byte driven
c+2     low   read byte 6 (held)                      grace 2: R/W sensed, then read
c+3     low   read byte 6 (held, this latch counts)   grace read 3: RAM byte driven
c+4     low   waits                                   stall: the VIC-II has the bus
...     low   waits                                   stall
c+44    high  write byte 6 into the C64               normal DMA write
```

If byte 6 is the last byte of the swap, the REC writes it into the C64 in c+2
instead (item 3), and the transfer is over. The next section shows how the
core finds out which of the two it is.

### The last write of a swap

In a swap, the second grace cycle is either a held read or the last write
(item 3 above). The core cannot tell in advance, and it cannot look at R/W
while it drives BA: they share the direction pin. So in that cycle
(`core_dma_sense_cyc`) the FPGA keeps off the data bus and lets go of the
transceiver for two ticks in the middle of PHI2 high:

```text
tick               16      20      24      28      0'
PHI2           ______/~~~~~~~~~~~~~~~~~~~~~~~~~~~\_______
DOT CLOCK      ~~~~\___/~~~\___/~~~\___/~~~\___/~~~\___/~
transceiver    = driven, BA low =XoffX= driven, BA low, R/W as read
                                     ^ R/W taken at edge 25
```

* Ticks 23 and 24 (`C_CART_DMA_SENSE_TICK`, `C_CART_DMA_SENSE_TICKS`): the
  transceiver is released (`core_dma_sense_rel`).
* Edge 25: R/W of the cartridge is in the input register, two ticks after the
  release. One tick is not safely enough for the transceiver to turn around.
  From this tick on the FPGA drives the transceiver again, BA low and R/W at
  the level it read (`core_dma_sense_dec`).
* A write: the RAM is written in tick 28 like by any DMA write, and the grace
  ends. A held read: the read data is driven from tick 26. That is late, but it
  does not matter: the REC stores what it latches in the third cycle, which is
  served as a read from its start.

BA has no driver for those two ticks (about 63 ns). The pull-up works against
the bus hold, and how far the line rises depends on the board. The window is
placed where a REC is least likely to look at BA: six ticks away from both PHI2
edges, and between two rising edges of the dot clock, one tick away from each.

### BA recharge

After a stall the VIC-II releases BA. If the FPGA only let go of the
transceiver, BA would crawl up through the pull-up, right into the time in
which the cartridge looks at it. On a real C64 the VIC-II drives BA high. So
`cart_dma_ba_proc` drives BA high for `C_CART_BA_RECHARGE_TICKS` (4) ticks
before it gives the transceiver back to the cartridge (`cart_ba_recharge`,
`cart_ba_drive_high`):

```text
tick               0'      4'      8'
PHI2           ~~\_____________________
core_ba        ______/~~~~~~~~~~~~~~~~~
BA at the pin  ________/~~~~~~~~~~~~~~~
transceiver    = driven =======X released
```

The VIC-II of the core releases BA at edge 1, for badlines and sprites alike.
BA is still driven low in tick 1, driven high in ticks 2 to 5, and the
transceiver is released at edge 6. The core serves the CPU half of this same
cycle, and the cartridge sees a clean high long before PHI2 rises. If BA ever
rises at the very end of the VIC-II half instead (a DMA write to `$D011` can
do that), the core serves only the next cycle: BA stays driven low until the
PHI2 rise of that cycle, is driven high from edge 17 for four ticks, and the
transceiver is let go at edge 21.

While the FPGA drives the transceiver, R/W is driven high. That is the safe
level: the cartridge does not drive R/W in the VIC-II half (only in the rare
case above do these ticks fall into PHI2 high), and a high R/W can never turn
a floating bus into a RAM write. The RAM write enable is forced off as well,
because the input register of R/W only reads back the FPGA's own level.

Two rules keep the transceiver free of glitches. Each of its controls changes
with one registered flag at a time, never with a decode of several. And
`cart_ba_drive_high` is cleared one tick after `cart_ba_recharge`, so that BA
is still high in the tick in which the transceiver is let go. Keep both when
you change this logic.

A last detail: in a badline the VIC-II model also gives the CPU half of its
second BA-low cycle to a DMA master (`ba_dma`, made for MiSTer's simulated REU).
Without a grace, a hardware cartridge gets that cycle with R/W driven high and
no data driven, so nothing happens.

## The start of a DMA

On a real C64 the PLA and the I/O decoder drive /IO1 and /IO2 all the time.
Here they share the transceiver with BA and R/W, and that transceiver listens
while a cartridge has the bus.

A REC takes the bus right after the CPU's write to its command register, for
example `$B2` to `$DF01` (execute a swap). The FPGA shows that write at the pins
until edge 1', two ticks after PHI2 fell, with /IO2 and R/W low. If the /DMA
of the REC arrived in these two ticks and the FPGA let go at once, /IO2 and R/W
would be released low and would crawl up, maybe into the PHI2-high half of the
first DMA cycle. A low /IO2 there means a register access to the REC; a read of
its status register clears its interrupt flags.

So a DMA begins like a stall ends: for `C_CART_BA_RECHARGE_TICKS` the FPGA keeps
the transceiver and drives BA as the VIC-II has it and R/W, /IO1 and /IO2 high.
Then it lets go. `cart_dma_ba_proc` keeps the recharge primed while no
cartridge has the bus. The address and the data bus are released at once.

```text
tick               8       12      16
PHI2           ______________________/~~~~~
/DMA register  ~~~~~~\_____________________
address, data  ======X released ===========
dma_active     ________/~~~~~~~~~~~~~~~~~~~
transceiver    ======X=drivenX released====
```

No served access falls into these four ticks. A /DMA that the core takes at
edge 9 gets ticks 9 to 12 driven and the transceiver is released at edge 13;
the first DMA cycle is served from tick 16, and R/W is in the input register
from tick 15. BA is never driven high against the VIC-II: if a stall begins
during the hand-over, `cart_ba_drive_high` (one tick behind the VIC-II) and
`core_ba` together bring BA low in the same tick.

## Where to find it in the code

| Where | What |
|---|---|
| `main.vhd`, `cart_input_pipeline_proc` | one register for every input of the port |
| `main.vhd`, `cart_output_pipeline_proc` | registers for the address, R/W and the selects; the second select register (address before select); the quiet gate |
| `main.vhd`, `cart_quiet_proc` | the core's sampled reset for the quiet port |
| `main.vhd`, `exp_port_we` | the write enable as the port sees it (turbo) |
| `main.vhd`, `cart_dotclk_shape_proc` | the dot clock |
| `main.vhd`, `cart_dma_ba_proc` | grace cycles, sensing of R/W, BA recharge, hand-over at the start of a DMA, `cart_phi_low_cnt` |
| `main.vhd`, `handle_hardware_expansion_proc` | everything that goes to the pins: enables, data direction, DMA branch |
| `main.vhd`, `handle_cores_expansion_port_signals_proc` | /GAME, /EXROM, /IRQ, /NMI and /DMA into the core; I/O read path |
| `main.vhd`, `cpu_data_in_proc` | ROM read path, CBM80 mask of the hard reset |
| `main.vhd`, `combined_reset_proc`, `hard_reset_proc` | reset from and to the cartridge |
| `main.vhd`, `handle_cartridge_triggered_resets_proc`, `turbo_ef3_pause` | EF3 reset on R3 and R4 |
| `CORE/vhdl/cartridge_heuristics.vhd` | recognizes the EF3 menu |
| `fpga64_sid_iec.vhd` | `sysCycle`, PHI2, `enablePixel`, `dma_active`, `dma_grace`, `cpuHasBus`, `cpu_deferred`, the reset sample |
| `fpga64_buslogic.vhd` | chip selects, Ultimax unmapped area, gating of /ROML and /ROMH in turbo mode |
| `video_vicII_656x.vhd` | BA, `baCnt`, `addrValid`, `ba_dma` |
| `M2M/vhdl/top_mega65-r3.vhd` ... `top_mega65-r6.vhd` | tri-state buffers and direction pins per board |
| `M2M/MEGA65-R3.xdc` ... `M2M/MEGA65-R6.xdc` | pins of the port |

## How to test a change

The benches of the port build their unit under test from the real code: their
generators cut named processes out of `main.vhd` and `fpga64_sid_iec.vhd`, put
the real VIC-II, bus logic and RAM around them, and tie everything that they do
not cut to a default.

> **IMPORTANT:** A new signal between the core and the port has to be added to
> the lists of pieces in the generators (`gen_tb.py`; `tb_cartsel` uses the one
> of `tb_cartquiet`). If you forget it, the benches either fail for no reason
> of the RTL, or they test a port that does not exist. The generators find each
> piece by its first and its last line: renaming a process or changing such an
> end line (`); -- fpga64_sid_iec_inst`) breaks them.

The benches are in `CORE/vhdl/test/` and print `RESULT: PASS` or
`RESULT: FAIL ...`. All of them run with GHDL, except `tb_turbo`, which needs
nvc. [Testing without hardware](testing.md) explains how they work in general.

| Bench | What it checks | Run it for | Time |
|---|---|---|---|
| `tb_cartport/run.sh` | dot clock, grace cycles, R/W sensing, BA recharge, hand-over, cycle by cycle | the DMA logic | seconds |
| `tb_cartsel/run.sh [default\|full]` | address before select, in every tick | select and address registers | 1 to 2 min |
| `tb_idun/run.sh [default\|mutants\|all\|...]` | a model of the Idun on the real CPU, VIC-II and Kernal; the time from address to select, with the resolution of the simulator | select and address registers | 1.5 min, `mutants` 3 to 6 min |
| `tb_cartquiet/run.sh` | quiet port in reset: resets at every tick, from every source, on R3, R4 and R6, with /DMA; the Kung Fu Flash 2's start | anything in reset, select registers | minutes (the random scenario about 15 min) |
| `tb_ef3reset/run.sh` | the EF3's start of a slot with the real VHDL of its CPLD, on R6 and R3; needs `EF3_SRC` | anything in reset | 20 s at 4 jobs |
| `tb_vicdma/run.sh` | a behavioral 8726 under badlines and sprites; the VIC-II's picture must not change; `EXTRA=-gNTSC=1` for NTSC | the DMA logic | about 4 min |
| `tb_recirq/run.sh [default\|release\|turbo\|...]` | the interrupt step of the CMD REU test on the real CPU; `release`: the hand-over at the start of a DMA | the DMA logic | minutes per mode |
| `tb_turbo/run.sh` | every write reaches the port once in turbo mode | R/W, data direction | minutes |

For a DMA cartridge with the turbo on, run `tb_recirq/run.sh turbo` and
`tb_vicdma` with `EXTRA="-gTURBO_MODE=2 -gTURBO_SPEED=2 -gCPU_LOOP=1"`.
`tb_cartquiet`, `tb_idun` and `tb_turbo` take a reference text from git, so
they need a clone with history.

`tb_cartport`, `tb_cartquiet` and `tb_cartsel` have a mutant runner next to
them (`mutants.py`). It makes small changes to a copy of `main.vhd` (a window
one tick too late, a flag that is not cleared, ...), and every one of them has
to fail the bench. Run it once when a change is finished. If its text
substitutions do not find their text after your change, the runner stops and
needs an update.

**What only real hardware can tell.** The benches know nothing about the
nanoseconds between the FPGA and the connector, about how fast a released line
rises on a given board, or about cartridges whose firmware is not public, and
their 8726 is a model. After a change of the port, test on hardware with as many
kinds of cartridges as you can get: plain ROM and Ultimax cartridges, EasyFlash
1 and 3, Kung Fu Flash 1 and 2 (in PAL and NTSC), TeensyROM, SideKick64, 1541
Ultimate, Idun, freezer cartridges, cartridges with I/O chips, and a genuine
1764 or 1750 with the test disk in `tests/reu/` (its `README.md` explains the
programs). Try R3 and R6 at least: their ports are different.

## Known limits

**A /DMA late in the cycle** ([issue #274](https://github.com/MJoergen/C64MEGA65/issues/274)).
The core takes /DMA only at edges 1 and 9. When a cartridge pulls /DMA later
in a cycle, the FPGA releases the address pins at once, but the CPU still
completes its access of that cycle. A CPU read of the cartridge area then gets
`$00` (`cart_in_data` has no source in the DMA branch), and on R5 and R6
/ROML or /ROMH still falls for the CPU's address. On a real C64 /DMA takes the
bus at once. A REC pulls /DMA early enough; a master that takes the bus at any
time is at risk. A related detail: at the end of the hand-over the FPGA drives
the data bus for one tick after it let go of R/W, because the input register
of R/W still shows the FPGA's own high level.

**/GAME, /EXROM, /IRQ and /NMI are inputs only, on all boards**
(`cart_game_oe_o` and friends are `'0'`, with a `@TODO`). R5 and R6 could drive
them. So the interrupts of the C64 itself (VIC-II, CIAs) are not visible on the
port.

**A cartridge that holds the bus all the time**, like the CP/M cartridge with
its Z80, does not work yet. The cause is not known
([issue #238](https://github.com/MJoergen/C64MEGA65/issues/238)).

**Address line A14 driven by a cartridge.** The Kernal mode of the EasyFlash 3
and the default Kernal replacement of the TeensyROM pull A14 against the C64's
address driver. Behind the MEGA65's transceivers the C64 side never sees it.

**VIC-II fetches from a microcontroller cartridge.** In Ultimax mode the core
takes the byte of a PHI2-low VIC-II fetch at edge 15, about 507 ns (PAL) after
PHI2 fell. A TeensyROM stops driving such a byte about 400 ns after PHI2 fell
(its constant of 370 ns counts from the moment it notices the edge), so for
about 100 ns the byte only lives on as the level of released lines. No failure
is known; [Ideas and known limits](ideas.md) has a proposal.

**DMA reads from a mapped cartridge ROM.** A DMA read of `$8000`-`$BFFF` or
`$E000`-`$FFFF` while a cartridge ROM is mapped there gets `$00`. On R5 and R6
the FPGA also asserts the select and drives that `$00` against the ROM of the
cartridge. A genuine REU never does this; a 1541 Ultimate with a cartridge
image and its REU could.

**The data bus after a cartridge read.** The FPGA drives the data bus again at
edge 1', two ticks (63 ns) after PHI2 fell. A cartridge that keeps its driver
on longer works against the FPGA for that time.

**The write grace and the sense cycle.** A fetch to a fixed C64 address loses
one write per stall, because the write grace only accepts the next address.
The sense cycle after a swap's write has no such gate: it takes a write at any
address, like a real C64.

**A grace read at an I/O address is a real read.** A DMA master that idles with
an I/O address on the bus would read that register up to three times per stall
(reading `$DC0D` clears the interrupt flags of CIA 1).

## Cartridges that taught us something

| Cartridge | What it depends on | Section |
|---|---|---|
| Idun | address valid before /ROML | [Address before select](#address-before-select) |
| Kung Fu Flash 1 and 2 | the time from the falling edge of PHI2 to the select; the KFF2 also a quiet port while it holds the C64 in reset | [Address before select](#address-before-select), [Quiet port in reset](#quiet-port-in-reset) |
| 1541 Ultimate II+ | no Kernal address on the port during a reset (Kernal replacement) | [Quiet port in reset](#quiet-port-in-reset) |
| Commodore 1700, 1764, 1750 (MOS 8726) | square wave dot clock, grace cycles, BA driven high, inactive control lines at the start of a DMA | [The dot clock](#the-dot-clock), [DMA cartridges and the VIC-II](#dma-cartridges-and-the-vic-ii), [The start of a DMA](#the-start-of-a-dma) |
| EasyFlash 3 | resets the C64 from its menu; Kernal mode drives A14; releases /GAME at the first /ROMH after its reset | [EasyFlash 3 on boards that cannot sense /RESET](#easyflash-3-on-boards-that-cannot-sense-reset), [Quiet port in reset](#quiet-port-in-reset) |
| TeensyROM | released lines keep their level only for a short time | [Between the FPGA and the slot](#between-the-fpga-and-the-slot), [Known limits](#known-limits) |
| IDE64 | Ultimax unmapped areas read and written on the port | [Memory map modes and the two read paths](#memory-map-modes-and-the-two-read-paths) |
| EasyFlash with EasyProg | the C64 RAM must not be written while a cartridge ROM is selected (`ramCE` in `fpga64_sid_iec.vhd`) | [PLA and memory map](pla.md) |
| any cartridge on R5/R6 | `cart_en_o` always `'1'`, or joystick port B breaks | [Between the FPGA and the slot](#between-the-fpga-and-the-slot) |
| CP/M cartridge | a busmaster that never lets go | [Known limits](#known-limits) |
