# PLA and memory map

The C64 has 64 kB of RAM, 20 kB of ROM, the I/O chips and room for a cartridge,
all in an address space of 64 kB. A small chip, the PLA, decides for every
access who answers. This chapter explains what the PLA does, how the MiSTer
core does the same in `fpga64_buslogic.vhd`, what we fixed there, and what
happens to the RAM below the CPU port at `$0000`/`$0001`.

How a cartridge uses the PLA is in
[Simulated cartridges](simulated-cartridges.md) and
[Hardware cartridges on the Expansion Port](expansion-port.md).

## Contents

* [What the PLA does](#what-the-pla-does)
* [An example](#an-example)
* [The memory map](#the-memory-map)
* [How the core does it](#how-the-core-does-it)
* [What we changed against MiSTer](#what-we-changed-against-mister)
* [The RAM under the CPU port](#the-ram-under-the-cpu-port)
* [The equations](#the-equations)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known differences](#known-differences)

## What the PLA does

The PLA of the C64 (an 82S100, U17 on the board) is a programmable logic
array: 16 inputs, 8 outputs, and in between AND terms whose results are ORed.
The program of the C64 uses 32 AND terms. The inputs:

```
 CPU port $0001:  LORAM (bit 0), HIRAM (bit 1), CHAREN (bit 2)
 cartridge:       /GAME, /EXROM
 address:         A15..A12 of the CPU; VA13, VA12 of the VIC-II;
                  VA14 (the bank bit from CIA 2)
 bus:             AEC (who has the bus), R/W, BA, /CAS
```

Its outputs select the BASIC ROM, the Kernal ROM, the character ROM, the I/O
area, the cartridge (/ROML, /ROMH) and the RAM (/CASRAM), and give the color
RAM a write strobe. The PLA sees only the top four address bits, so it works
in blocks of 4 kB. Inside the I/O area `$D000-$DFFF` a 74LS139 on the board
splits /IO further into the VIC-II, the SID, the color RAM, CIA 1, CIA 2, and
the two cartridge selects /IO1 (`$DE00-$DEFF`) and /IO2 (`$DF00-$DFFF`).

So the memory map is not fixed. A program changes it with the three bits of
`$0001`, and a cartridge with its two lines /EXROM and /GAME.

## An example

A game sits in an 8K cartridge: /EXROM is low, the ROM is at `$8000-$9FFF`. It
needs the RAM under the Kernal and writes `$35` to `$01`, which is LORAM 1,
HIRAM 0, CHAREN 1. What does the CPU read at `$8000` now?

The PLA selects ROML for a read of `$8000-$9FFF` only if LORAM and HIRAM are
both 1 (term `p19` below). HIRAM is 0, so ROML stays high, /CASRAM goes low,
and the CPU reads RAM. The game has switched itself off, and its next opcode
fetch from `$8xxx` crashes it. A cartridge game that needs the RAM under the
Kernal has to copy its code into RAM first.

## The memory map

For CPU accesses, with `$01` at its default `$37` (all three bits 1):

```
            no cartridge      8K                16K               Ultimax
            EXROM=1 GAME=1    EXROM=0 GAME=1    EXROM=0 GAME=0    EXROM=1 GAME=0
 $FFFF  +-----------------+-----------------+-----------------+-----------------+
        | Kernal ROM      | Kernal ROM      | Kernal ROM      | ROMH            |
 $E000  +-----------------+-----------------+-----------------+-----------------+
        | I/O             | I/O             | I/O             | I/O             |
 $D000  +-----------------+-----------------+-----------------+-----------------+
        | RAM             | RAM             | RAM             | -               |
 $C000  +-----------------+-----------------+-----------------+-----------------+
        | BASIC ROM       | BASIC ROM       | ROMH            | -               |
 $A000  +-----------------+-----------------+-----------------+-----------------+
        | RAM             | ROML            | ROML            | ROML            |
 $8000  +-----------------+-----------------+-----------------+-----------------+
        | RAM             | RAM             | RAM             | -               |
 $1000  +-----------------+-----------------+-----------------+-----------------+
        | RAM             | RAM             | RAM             | RAM             |
 $0000  +-----------------+-----------------+-----------------+-----------------+

 -   unmapped: neither RAM nor ROM; the cartridge may answer there
 The ROMs and ROML/ROMH of 8K and 16K answer reads. A write goes to the RAM below.
 In Ultimax mode ROML and ROMH answer reads and writes.
```

Ultimax mode comes from the Commodore MAX Machine, which had only 2 kB of RAM.
The PLA hides nearly all RAM in this mode, ignores `$0001` and always maps the
I/O area. It is the mode of freezers (they need their own vectors at
`$FFFA-$FFFF`) and of the EasyFlash at power-on.

Without a cartridge the three bits of `$0001` give this map:

| `$01` bits 2-0 (CHAREN, HIRAM, LORAM) | `$A000-$BFFF` | `$D000-$DFFF` | `$E000-$FFFF` |
|---|---|---|---|
| `x00` | RAM | RAM | RAM |
| `001` | RAM | character ROM | RAM |
| `101` | RAM | I/O | RAM |
| `010` | RAM | character ROM | Kernal |
| `110` | RAM | I/O | Kernal |
| `011` | BASIC | character ROM | Kernal |
| `111` (default) | BASIC | I/O | Kernal |

With a cartridge the rules for the cartridge areas are:

* ROML at `$8000-$9FFF`: 8K and 16K mode with LORAM and HIRAM both 1; Ultimax
  always.
* ROMH at `$A000-$BFFF`: 16K mode with HIRAM 1. LORAM does not matter, so with
  LORAM 0 the C64 has RAM at `$8000` and ROMH at `$A000`.
* ROMH at `$E000-$FFFF`: Ultimax only.

The VIC-II sees the RAM, except for the character ROM at `$1000-$1FFF` in its
banks 0 and 2 (not in Ultimax mode). In Ultimax mode it fetches `$3000-$3FFF`
of each bank from ROMH. The address lines A15 to A12 are pulled high on the
board while the VIC-II has the bus, so the cartridge sees `$F000-$FFFF`: the
top 4 kB of ROMH.

## How the core does it

The MiSTer core has no PLA entity. `fpga64_buslogic.vhd` does the job of the
PLA, the ROMs and the data bus in one file:

```
                    +------------------ fpga64_buslogic.vhd -----------------+
 cpuAddr, vicAddr ->| decode: case cpuAddr(15:12)                            |
 bankSwitch ($01) ->|   cs_ramLoc, cs_romLoc (BASIC, Kernal), cs_CharLoc,    |
 game, exrom ------>|   cs_vicLoc ... cs_cia2Loc, cs_ioELoc, cs_ioFLoc,      |-> chip selects
 cpuHasBus, aec --->|   cs_romLLoc, cs_romHLoc, cs_UMAXromHLoc,              |   to the chips
 cpuWe ------------>|   cs_UMAXnomapLoc                                      |   and main.vhd
                    | ROMs: BASIC/Kernal (standard, GS, Japan, custom), char |
 ramData ---------->| data mux: dataToCpu, dataToVic                         |-> CPU, VIC-II
                    +--------------------------------------------------------+
```

The decode process is combinational. While the CPU has the bus
(`cpuHasBus = '1'`) it decodes `cpuAddr`; otherwise it looks at `vicAddr` and
only decides between RAM, the character ROM and the Ultimax ROMH window.

`ramData` is the byte that `main.vhd` delivers for the address on the bus:
the C64 RAM, or, for ROML and ROMH, the byte of the cartridge. In
`cpu_data_in_proc` of `main.vhd` that is the data bus of the Expansion Port for
a hardware cartridge, or the bank cache for a simulated one. So the cartridge
reaches the CPU through the input that is called RAM data, and `dataToCpu`
takes `ramData` for `cs_romLLoc` and `cs_romHLoc`.

The outputs that concern cartridges:

| Output | Meaning |
|---|---|
| `cs_romL`, `cs_romH` | ROML and ROMH for CPU accesses (`not aec`) |
| `cs_UMAXromH` | ROMH for a VIC-II fetch in Ultimax mode (`aec`) |
| `cs_UMAXnomap` | a CPU access to an unmapped area in Ultimax mode |
| `cs_ioE`, `cs_ioF` | /IO1 and /IO2 |
| `cs_ram` | not a clean RAM select, see below |
| `cs_turbo_eligible_o` | the access may run in a turbo slot ([Turbo modes](turbo.md)) |

`cs_ram` is also 1 for ROML, ROMH, the ROMs and the character ROM. Upstream
MiSTer paces the CPU with it; our core uses `cs_turbo_eligible_o` for that
([Turbo modes](turbo.md)). So `cs_ram` cannot be the chip enable of the RAM,
and `fpga64_sid_iec.vhd` removes the cartridge selects from it:

```vhdl
ramCE <= cs_ram when (sysCycle = CYCLE_VIC0 or cpu_cyc = '1') and
         (romL = '0' and romH = '0' and UMAXromH = '0' and UMAXnomap = '0') else '0';
```

## What we changed against MiSTer

For a simulated cartridge small errors in the decode rarely show, because the
cartridge model sits inside the FPGA next to it. A real cartridge in the
Expansion Port sees every select. We matched the decode to "The C64 PLA
Dissected" by Thomas 'skoe' Giesel (Revision 1.1, 2012), who read out the fuse
map of a real PLA. The headers of `fpga64_buslogic.vhd` and
`fpga64_sid_iec.vhd` list the changes, and comments with dates mark them in
the code.

**Ultimax mode: writes to `$E000-$FFFF` select ROMH.** Term `p22` has no R/W
input. MiSTer selects ROMH for reads only. The EasyFlash 1CR needs this to
write its flash.

**8K and 16K mode: a write never selects the cartridge.** Terms `p19` and
`p21` contain "read". A write to `$8000-$BFFF` goes to the RAM below, also
while the cartridge's ROM is visible there. In Ultimax mode ROML and ROMH take
reads and writes.

**AEC.** ROML and ROMH are for CPU accesses, the Ultimax ROMH window is for the
VIC-II. `cs_romL` and `cs_romH` are gated with `not aec`, `cs_UMAXromH` with
`aec`.

**No RAM while the cartridge answers (`ramCE`).** Without the condition above,
the C64 RAM would take a write while a cartridge is selected at the same
address. With a real cartridge this goes wrong in a visible way: EasyProg, the
flash tool of the EasyFlash, overwrites itself while it flashes a cartridge.

**Unmapped areas in Ultimax mode.** `$1000-$7FFF` and `$A000-$CFFF` belong to
nobody in Ultimax mode. The IDE64 puts its own RAM and ROM there
([issue #176](https://github.com/MJoergen/C64MEGA65/issues/176)). The decode
gives these areas `cs_UMAXnomapLoc`: no RAM enable and no ROMH. With a
hardware cartridge, `cpu_data_in_proc` in `main.vhd` takes the byte from the
data bus of the Expansion Port (`core_umax_unmapped`), and the port does not
drive the bus there, so the cartridge can answer.

**Turbo.** In turbo mode, an access to a hardware cartridge has to wait for a
clean 1 MHz cycle. `cs_romL` and `cs_romH` are gated with `io_enable` in
"Use hardware slot" mode, and `cs_turbo_eligible_o` tells the core which
accesses may run fast. Details: [Turbo modes](turbo.md).

If a hardware cartridge "almost works", look here first.

## The RAM under the CPU port

The 6510 has an I/O port of its own at `$0000` (data direction) and `$0001`
(data). A write to these two addresses goes into the port. The 6510 still puts
the address on the bus and pulls R/W low, so the RAM cell underneath is written
too. But the 6510 does not drive the data bus in this cycle, so the RAM stores
whatever the bus still holds: the byte that the VIC-II fetched in the first
half of the same cycle.

```
 one C64 cycle   |---- VIC-II half -----|------ CPU half ------|
 data bus        | the VIC-II reads     | nobody drives it,    |
                 | $3FFF: $A5           | $A5 is still there   |
 CPU             |                      | STA $01 (value $35)  |

 result: port $01 = $35, RAM cell $0001 = $A5
```

The CPU cannot see the RAM cell: it reads its port. But the VIC-II can show it,
and a DMA (an REU, the freezer of a cartridge) can read it. Programs that refuse
to run on an emulator test this, for example Emu-Fuxx0r v2 by Plush; no game or
demo is known to need it ([issue #272](https://github.com/MJoergen/C64MEGA65/issues/272)).
Sources: "64doc" by Marko Mäkelä and others, section "Accessing the memory
places 0 and 1"; Christian Bauer's article on the VIC-II, section 4; VICE
`x64sc` (`zero_store()` in `src/c64/c64memsc.c`).

In the core it is one line in `fpga64_sid_iec.vhd`, the same as pull request
241 of upstream MiSTer:

```vhdl
ramDout <= lastVicDi when cpuAddr(15 downto 1) = 0 and dma_active = '0' else cpuDo;
```

`lastVicDi` takes the VIC-II's byte at `CYCLE_VIC3`, the last tick of the
VIC-II half. It is also the value of the open bus for CPU reads of unmapped
addresses. A DMA write drives the bus itself, so it is stored as it is
(`dma_active`). With the CPU turbo all CPU writes of one 1 MHz cycle store the
VIC-II's byte of that cycle.

`ramDout` is also what `main.vhd` puts on the data lines of the Expansion Port
during a write. So during a CPU write to `$0000`/`$0001` a hardware cartridge
sees the VIC-II's byte there, as on a real C64, where the bus holds that byte.

## The equations

This is the reference: the product terms of the PLA as skoe read them from the
fuse map, written high-active. `&` is AND, `#` OR, `!` NOT.

The inputs: `loram`, `hiram`, `charen` are the bits of `$0001`. `game` and
`exrom` are 1 when the cartridge leaves the line high. `aec` is 1 when the
VIC-II has the bus. `rd` is 1 for a read. `ba` is 1 while the CPU may use the
bus. `cas` is 1 while /CAS is inactive. `va14` is the bank bit of CIA 2 before
the inverter (1 for the VIC-II banks 0 and 2); `va13` and `va12` come from the
VIC-II. `addr:[a000..bfff]` means "A15 to A12 of the CPU are in this range". In
a VIC-II cycle A15 to A12 are pulled high on the board.

Modes: `cart16k = !game & !exrom` and `ultimax = !game & exrom`. `game` alone
means "no cartridge or 8K".

```
BASIC
p0  = addr:[a000..bfff] & loram & hiram & !aec & rd & game

KERNAL
p1  = addr:[e000..ffff] & hiram & !aec & rd & game
p2  = addr:[e000..ffff] & hiram & !aec & rd & cart16k

CHARROM
p3  = addr:[d000..dfff] & hiram & !charen & !aec & rd & game
p4  = addr:[d000..dfff] & loram & !charen & !aec & rd & game
p5  = addr:[d000..dfff] & hiram & !charen & !aec & rd & cart16k
p6  = va14 & !va13 & va12 & aec & game        VIC-II at $1000, $9000
p7  = va14 & !va13 & va12 & aec & cart16k

IO (for a read only while BA is high)
p9  = addr:[d000..dfff] & hiram & charen & !aec & ba & rd & game
p10 = addr:[d000..dfff] & hiram & charen & !aec & !rd & game
p11 = addr:[d000..dfff] & loram & charen & !aec & ba & rd & game
p12 = addr:[d000..dfff] & loram & charen & !aec & !rd & game
p13 = addr:[d000..dfff] & hiram & charen & !aec & ba & rd & cart16k
p14 = addr:[d000..dfff] & hiram & charen & !aec & !rd & cart16k
p15 = addr:[d000..dfff] & loram & charen & !aec & ba & rd & cart16k
p16 = addr:[d000..dfff] & loram & charen & !aec & !rd & cart16k
p17 = addr:[d000..dfff] & !aec & ba & rd & ultimax
p18 = addr:[d000..dfff] & !aec & !rd & ultimax

ROML
p19 = addr:[8000..9fff] & loram & hiram & !aec & rd & !exrom
p20 = addr:[8000..9fff] & !aec & ultimax

ROMH
p21 = addr:[a000..bfff] & hiram & !aec & rd & cart16k
p22 = addr:[e000..ffff] & !aec & ultimax
p23 = va13 & va12 & aec & ultimax                VIC-II at $3000 of a bank

RAM hidden in Ultimax mode (CPU and VIC-II)
p24 = addr:[1000..1fff,3000..3fff] & ultimax
p25 = addr:[2000..3fff] & ultimax
p26 = addr:[4000..7fff] & ultimax
p27 = addr:[a000..bfff] & ultimax
p28 = addr:[c000..cfff] & ultimax

/CAS of the VIC-II is inactive
p30 = cas

color RAM write strobe
p31 = !cas & addr:[d000..dfff] & !aec & !rd

not used by any output: p8 = cas & addr:[d000..dfff] & !aec & !rd,  p29 = !cas
```

The outputs, low-active:

```
o_casram  = p0 # p1 # ... # p7 # p9 # ... # p28 # p30   (RAM off when anything else answers)
o_basic   = !p0
o_kernal  = !(p1 # p2)
o_charrom = !(p3 # p4 # p5 # p6 # p7)
o_io      = !(p9 # p10 # ... # p18)
o_roml    = !(p19 # p20)
o_romh    = !(p21 # p22 # p23)
o_grw     = !p31
```

## Where to find it in the code

| File | What is there |
|---|---|
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_buslogic.vhd` | the decode process (`case cpuAddr(15 downto 12)`), the ROMs, `dataToCpu`, `cs_ram`, the gating of `cs_romL`, `cs_romH`, `cs_UMAXromH`, `cs_turbo_eligible_o`; our changes are listed in its header |
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` | `ramCE`, `ramDout`, `lastVicDi` |
| `CORE/C64_MiSTerMEGA65/rtl/cpu_6510.vhd` | the CPU port at `$0000`/`$0001` (`bankSwitch` comes from it) |
| `CORE/vhdl/main.vhd` | `cpu_data_in_proc` (the byte behind `ramData`), `core_umax_unmapped`, `core_umax_romh`, EXROM and GAME into the core in `handle_cores_expansion_port_signals_proc` |

## How to test a change

* `tests/platest/platest.prg` by Daniël Mantione tests the PLA on the
  hardware. It needs an EasyFlash 1CR in the Expansion Port ("Use hardware
  slot"), uses it to drive /EXROM and /GAME, and checks what the CPU sees in
  the modes. `make` in that folder builds it (cc65 and `petcat`).
* `tests/cpu-port/` has the two test programs of VICE for the RAM under the
  CPU port. `ram0001-test1.prg` (PAL and NTSC) shows a green stripe at the top
  of the border when it passes, `ef2-inst4a.prg` (PAL) a green border.
* `CORE/vhdl/test/tb_cpuport/run.sh quick` runs these programs on the RTL of the
  core, with the line above and without it (`quick` about 10 minutes with 6
  jobs, `all` with its variants about 15). Needs nvc.
* The decode reaches the pins of the Expansion Port. After a change, run the
  benches of the port ([Hardware cartridges on the Expansion Port](expansion-port.md)),
  `tb_turbo` ([Turbo modes](turbo.md)) and, for the simulated cartridges,
  `tb_actionreplay`.

## Known differences

* In 16K mode with LORAM 1, HIRAM 0 and CHAREN 0 (bits 2-0 of `$01` are
  `001`), a CPU read of `$D000-$DFFF` gets the character ROM from
  `fpga64_buslogic.vhd`. By the equations neither `p4` (needs GAME high) nor
  `p5` (needs HIRAM) is active, so the real PLA shows RAM there.
* In "Simulate cartridge" mode a read of an unmapped area in Ultimax mode gets
  the byte of the C64 RAM below, which is not written there. On a real C64
  nothing answers and the CPU reads the open bus.
* The RAM under the CPU port: in the last raster line the VIC-II of the core
  reads `$3FFF` in all five refresh cycles (cycles 11 to 15), because
  `video_vicII_656x.vhd` holds its refresh counter there. VICE counts on. A CPU
  write to the port in one of these cycles stores another byte than in VICE.
  The VIC-II file stays as upstream has it ([The VIC-II](vic-ii.md)).
* Real C64s differ: the bus is not driven during a write to the CPU port, and
  some machines are reported to keep mostly 1 bits. The core, like VICE,
  stores the VIC-II's byte exactly.
