# The simulated REU

The core can simulate a Commodore 1750 RAM Expansion Unit with 512 kB (menu
item "Simulate 1750 REU 512KB"). The logic of the REU is `reu.v` from the
MiSTer core; its memory is a region of the HyperRAM. This chapter shows how a
transfer runs cycle by cycle, how the HyperRAM keeps up with it, and how the
REU gets along with cartridges.

A genuine REU in the Expansion Port is a hardware cartridge with DMA, see
[Hardware cartridges on the Expansion Port](expansion-port.md).

## What an REU does

An REU (1700, 1764, 1750) is a RAM and a DMA controller, the MOS 8726 REC. A
program writes a C64 address, an REU address, a length and a command into the
registers at `$DF00`. Then the REC stops the CPU and copies one byte per
cycle, about 1 MB per second. A copy loop of the CPU needs at least eight
cycles per byte. There are four commands: stash (C64 to REU), fetch (REU to
C64), swap and verify.

Example: a program saves the 1000 bytes of the screen in the REU.

```
        LDA #$00
        STA $DF02       ; C64 address $0400
        LDA #$04
        STA $DF03
        LDA #$00
        STA $DF04       ; REU address $000000
        STA $DF05
        STA $DF06
        LDA #$E8
        STA $DF07       ; length $03E8 = 1000
        LDA #$03
        STA $DF08
        LDA #$90
        STA $DF01       ; bit 7: execute, bit 4: start at once, bits 1-0: 00 = stash
                        ; the CPU continues here about 1000 cycles later
```

## The parts

```
 C64 side                                   memory side

 +--------------------+  cpu_cs, cpu_we  +--------+  ram_cs, ram_addr,  +------------+
 | CPU: registers at  |----------------->|        |  ram_dout, ram_we ->| reu_mapper |
 | $DF00-$DF1F        |<-----------------| reu.v  |<- ram_din,          +------------+
 +--------------------+  cpu_din         |        |   ram_cycle               | Avalon
                                         | (the   |                   +------------+
 +--------------------+  dma_req,        |  REC)  |                   | avm_cache  |
 | fpga64_sid_iec:    |  dma_addr, ...   |        |                   | 8 words    |
 | the DMA input      |<-----------------|        |                   +------------+
 | stops the CPU      |----------------->|        |                         | avm_fifo
 +--------------------+  dma_cycle,      +--------+                         v (to hr_clk)
                         dma_din                                core arbiter, HyperRAM
                         irq -> core_irq_ext_n                  at C_HMAP_REU
```

Everything left of `avm_fifo` runs on the core clock, in `main.vhd`. The FIFO
(`main2hr_avm_fifo` in `mega65.vhd`) crosses into the HyperRAM clock domain,
and the arbiter of the core shares the HyperRAM with the simulated cartridge
and the disk images ([Who gets the HyperRAM](architecture.md)).

`reu_cfg` is `"01"` (a 1750 with 512 kB) while the REU is switched on in the
menu, and `"00"` otherwise, which holds `reu.v` in its reset state. `reu.v`
also knows 2 MB and 16 MB, which we do not offer.

`reu.v` is MiSTer's file with three changes of ours: `ram_addr` follows the
REU address register at all times, so that `reu_mapper` sees a new address as
soon as the program writes it; the new output `ram_cs` marks the REU's own
memory accesses; and the register writes of issue #180 (see
[Registers](#registers)). Keep them when you take a newer `reu.v` from
upstream.

## One transfer, cycle by cycle

Every C64 cycle of the MiSTer core has a slot for external memory, and a DMA
master can take over the CPU half. `reu.v` uses both:

```
 tick               0       4       8       12      16                            31
 sysCycle           EXT0    DMA0    EXT4    VIC0    CPU0                          CPUF
 ram_cycle (REU)            |######|
 dma_cycle (C64)                                    |##############################|
```

* `ext_cycle` of `fpga64_sid_iec.vhd` is high in the ticks 4 to 7
  (`CYCLE_DMA0` to `CYCLE_DMA3`). `reu_mapper` turns it into `ram_cycle`, the
  slot for the REU's own memory. `reu.v` needs four ticks of it for one access.
* `dma_cycle` is high in the CPU half (`CYCLE_CPU0` to `CYCLE_CPUF`) while the
  DMA has the bus. `reu.v` reads or writes the C64 there instead of the CPU.

A stash of our 1000 bytes: in cycle n the REU reads byte k from the C64 in the
CPU half; in cycle n+1 it writes byte k into its memory at ticks 4 to 7 and
reads byte k+1 from the C64. One byte per cycle, as on the real REU. A fetch
reads the REU memory first and writes the C64 in the same cycle. A swap needs
two C64 accesses per byte and takes two cycles. A verify stops at the first
byte that differs and sets the fault bit.

When BA falls for sprites, `dma_cycle` stays low and the REU waits. In a bad
line, `ba_dma` of `video_vicII_656x.vhd` (MiSTer's model) gives the REU one
more BA-low cycle before the VIC-II takes the bus. A genuine 8726 behaves
differently in these cycles, see
[Hardware cartridges on the Expansion Port](expansion-port.md), section "What
a genuine REU does while BA is low".

The request goes in through the DMA input of the core (`core_dma` in
`handle_cores_expansion_port_signals_proc` of `main.vhd`, together with the
simulated cartridge). The core looks at it at the start of each cycle and
stops the CPU. At the end the REU sets bit 6 of its status register and, if
`$DF09` allows it, raises its interrupt (`core_irq_ext_n`).

## The way to the HyperRAM

The REU's memory has to answer within its slot of four ticks. `reu.v` asks for
the next byte at tick 2 and needs it at tick 4: about 60 ns. The HyperRAM
cannot do that, so the byte has to be waiting in a cache:

1. `avm_cache` keeps 8 words (16 bytes) and reads ahead: when the REU reads
   past the middle of the line, the cache shifts it by half and fetches the
   next 4 words. A transfer walks through the REU memory in order, so after
   the first word the bytes are waiting in the cache. Writes go through to the
   HyperRAM and update the cache.
2. `reu_mapper` reads early. When the REU address jumps (it is neither the old
   address nor the old address plus 1), the mapper reads the new address at
   once and throws the answer away (`p_preemptive`, `avm_preemptive_block`).
   The program writes the address registers some time before it starts the
   transfer, so the first line is in the cache when the transfer starts. The
   comment in the file calls this "a massive hack".

If the byte is late anyway, `reu_mapper` holds the REU back. It gives the REU
its slot only if the data is ready at the first tick of the slot: the write
was taken, or the read data is there (`active`). Otherwise `ram_cycle` stays
low and the REU waits for the slot of the next cycle (see
[Known limits](#known-limits)).

The HyperRAM is 16 bits wide. Bits 18 to 1 of the REU address are the word
address, bit 0 picks the byte (`avm_byteenable_o` for a write, the half of
`avm_readdata_i` for a read). The higher bits are dropped, so the memory wraps
at 512 kB, as in `reu.v`, which masks the address with `$7FFFF` in this
configuration.

## Where the 512 kB are

`C_HMAP_REU` in `globals.vhd` places the REU at byte address `$77E000` of the
HyperRAM, up to `$7FDFFF`. The last 8 kB of the HyperRAM, from `$7FE000` on
(`C_HMAP_REU_GUARD`), stay free. The whole map is in
[Architecture](architecture.md).

The reason is the way to the HyperRAM
([issue #214](https://github.com/MJoergen/C64MEGA65/issues/214)). A read miss
of `avm_cache` fetches 8 words from the requested one on, and the read-ahead
fetches more. The HyperRAM controller turns a write of one word into a burst of
two words with a masked second word (`G_ERRATA_ISSI_D_FIX`, for the ISSI
HyperRAM of revision D). So an access to the last byte of the REU touches a few
words behind it. At the very end of the 8 MB they would wrap around to address
0, the frame buffer of ascal on R3.

Programs do use the last bytes. The freezer monitor of the Final Cartridge III
101% saves the state of the C64 at REU addresses `$FFF3D1` to `$FFFFFF`, which
on a 512 kB REU wrap to the top of its memory.

## Registers

`reu.v` decodes the address bits 4 to 0:

| Address | Register |
|---|---|
| `$DF00` | status, read only, cleared by reading: bit 7 interrupt, bit 6 end of block, bit 5 verify error, bit 4 always 1, bits 3-0 version 0 |
| `$DF01` | command: bit 7 execute, bit 5 autoload, bit 4 start at once (0: wait for a write to `$FF00`), bits 1-0: 00 stash, 01 fetch, 10 swap, 11 verify |
| `$DF02`, `$DF03` | C64 address |
| `$DF04` to `$DF06` | REU address; `$DF06` reads with the unused upper bits set |
| `$DF07`, `$DF08` | length |
| `$DF09` | interrupt mask: bit 7 on, bit 6 end of block, bit 5 verify error |
| `$DF0A` | address control: bit 7 fix the C64 address, bit 6 fix the REU address |
| `$DF0B` to `$DF1F` | read `$FF` |

**Writing one byte of an address or the length.** Each of these registers has
a working copy that counts during a transfer and a copy that keeps the value
the program wrote (for autoload). A write of one byte loads both bytes of its
pair (`$DF02/03`, `$DF04/05`, `$DF07/08`): the new byte plus the other byte
from the kept copy. Example: a stash of 256 bytes from `$0400` without
autoload leaves the C64 address at `$0500`. The program then writes only
`$DF02`; the address is `$0400` again, not `$0500`. The demo fREUd
needs this ([issue #180](https://github.com/MJoergen/C64MEGA65/issues/180), the
same change as pull request 202 of MiSTer).

**The `$FF00` trigger.** With bit 4 of the command at 0 the transfer waits for
the next CPU write to `$FF00` (`ff00_wr` in `reu.v`). Programs use it to move
data under the I/O area: they write the command while the I/O area is visible,
switch it off, and the write to `$FF00`, which lands in RAM, starts the
transfer. `reu.v` gets `exp_port_we` of `main.vhd` as its write strobe, not
`c64_ram_we`. In turbo mode a write to `$FF00` waits for a clean 1 MHz cycle,
and `exp_port_we` stays low while it waits, so the REU starts in the cycle in
which the write happens, as with turbo off ([Turbo modes](turbo.md)).

## Next to other cartridges

A real 1750 repeats its registers every 32 bytes through `$DF00-$DFFF`. The
core passes only `$DF00-$DF1F` to the REU (`handle_cores_expansion_port_signals_proc`,
[issue #208](https://github.com/MJoergen/C64MEGA65/issues/208)), so that the
rest of `$DF00-$DFFF` stays free for a cartridge that uses it: the Final
Cartridge III 101% or the RAM of an EasyFlash.

**With a hardware cartridge** ("Use hardware slot"): a read of `$DF00-$DF1F`
gets the REU's byte, through the `io_ext` input of the core. The cartridge
still sees /IO2 and every write. A genuine REU must not be in the slot at the
same time.

**With a simulated cartridge:** the cartridge comes first. If it answers
in `$DF00-$DFFF` itself (the EasyFlash with its RAM, the Action Replay, the
Final Cartridge III, the Mikro Assembler), it wins the reads of `$DF00-$DF1F`,
because `fpga64_buslogic.vhd` takes `io_rom` before `io_ext`, and the program
cannot read the REU's registers. Writes reach both. Most game cartridges do not
use `$DFxx`, and the REU works with them.

The REU's DMA reaches whatever the CPU could reach. A fetch to `$DE00`
switches the bank of a simulated cartridge, and with the RAM of an Action
Replay switched on, a fetch to `$8000-$9FFF` lands in that RAM.

Switching the REU on or off resets the C64 (`OSM_SEL_POST` in
`CORE/m2m-rom/m2m-rom.asm`), and before it is switched on a warning window
explains the side effects ([The on-screen menu](menu.md)).

## Accuracy

`reu.v` moves one byte per cycle, waits for the VIC-II and takes two cycles
per byte for a swap. TreuLove by Booze Design (the version for a real 1750,
[issue #150](https://github.com/MJoergen/C64MEGA65/issues/150)) and fREUd by
Hoaxers run on it, and so does GEOS.

Where it can differ from a real 1750: in the BA-low cycles of a bad line (see
[One transfer, cycle by cycle](#one-transfer-cycle-by-cycle)) and when the
HyperRAM is late ([Known limits](#known-limits)).

## Where to find it in the code

| File | What is there |
|---|---|
| `CORE/C64_MiSTerMEGA65/rtl/reu.v` | the REC: registers, the state machine, `$FF00`, the interrupt |
| `CORE/vhdl/reu_mapper.vhd` | REU memory to Avalon, early read, the gate of `ram_cycle`, 512 kB |
| `M2M/vhdl/memory/avm_cache.vhd` | read-ahead cache of 8 words |
| `CORE/vhdl/main.vhd` | `reu_inst`, `reu_cfg`, `reu_mapper_inst`, `avm_cache_inst`; the window `$DF00-$DF1F` and the DMA request in `handle_cores_expansion_port_signals_proc`; DMA data and interrupt in `handle_hardware_expansion_proc` |
| `CORE/vhdl/mega65.vhd` | `main2hr_avm_fifo`, the core arbiter (master 0) |
| `CORE/vhdl/globals.vhd` | `C_HMAP_REU`, `C_HMAP_REU_GUARD` |
| `CORE/C64_MiSTerMEGA65/rtl/fpga64_sid_iec.vhd` | `ext_cycle`, `dma_cycle`, the DMA input |
| `CORE/C64_MiSTerMEGA65/rtl/video_vicII_656x.vhd` | `ba_dma`: the BA-low cycle of a bad line that the DMA still gets |

## How to test a change

* `CORE/vhdl/test/tb_reu/` runs `reu.v` with `reu_mapper`, `avm_cache` and a
  memory model with pauses. Its script `vsim.do` is for ModelSim, because
  `reu.v` is Verilog and the rest VHDL.
* On the hardware: TreuLove (`TreuLove_ForReal1750Reu.d64`), fREUd, GEOS with
  the REU, and the Final Cartridge III 101% as a `.crt` with its freezer
  monitor (it uses the top of the REU).
* `handle_cores_expansion_port_signals_proc` is cut out of `main.vhd` by the
  benches of the Expansion Port. A change there needs them
  ([Testing without hardware](testing.md)).

## Known limits

* 512 kB only.
* Each byte whose memory access is late costs one cycle more than on a real
  1750.
* A simulated cartridge that answers at `$DF00-$DFFF` hides the registers of
  the REU from reads.
