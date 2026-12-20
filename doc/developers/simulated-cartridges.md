# Simulated cartridges: from the .crt file to the C64

A simulated cartridge is a `.crt` file on the SD card that the core shows to
the C64 as if it was plugged into the Expansion Port. This chapter follows one
file from the SD card to the CPU of the C64: how it is stored, why we need a
bank cache in block RAM, what happens when a game switches banks, and how the
freezers, the RAM of some cartridges, unloading and resets work.

You should know what ROML, ROMH, /EXROM and /GAME are. If not, read
[PLA and memory map](pla.md) first. Real cartridges in the Expansion Port are
in [Hardware cartridges on the Expansion Port](expansion-port.md).

## Contents

* [The problem](#the-problem)
* [The .crt file](#the-crt-file)
* [From the SD card to the C64](#from-the-sd-card-to-the-c64)
* [The parser](#the-parser)
* [Why the CPU cannot read from the HyperRAM](#why-the-cpu-cannot-read-from-the-hyperram)
* [The bank cache](#the-bank-cache)
* [A bank switch, step by step](#a-bank-switch-step-by-step)
* [Cache misses and raster effects](#cache-misses-and-raster-effects)
* [Cartridge types](#cartridge-types)
* [The I/O area and cartridge RAM](#the-io-area-and-cartridge-ram)
* [Freezers](#freezers)
* [Action Replay](#action-replay)
* [Unloading with Space](#unloading-with-space)
* [Resets](#resets)
* [Loading a .prg file](#loading-a-prg-file)
* [Adding a cartridge type](#adding-a-cartridge-type)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## The problem

A real cartridge is a ROM (sometimes with some RAM and a register) on the bus
of the C64. The CPU puts an address on the bus, the PLA pulls /ROML or /ROMH,
and the ROM answers within the same cycle. Small cartridges have 8 or 16 kB.
Big ones have much more and switch banks: an EasyFlash has 1 MB in 64 banks of
16 kB, and the program selects the bank by writing its number to `$DE00`.

The MiSTer core keeps the whole cartridge in SDRAM and the CPU reads from
there. We cannot do that on the MEGA65 (see
[Why the CPU cannot read from the HyperRAM](#why-the-cpu-cannot-read-from-the-hyperram)).
Our solution: the whole `.crt` file goes into the HyperRAM, and the banks that
the program has selected recently are copied into a cache in block RAM. The
CPU only ever reads from the block RAM. When a program selects a bank that is
not in the cache, the CPU is stopped until the bank is there.

As our example we take an EasyFlash game of 1 MB.

## The .crt file

The `.crt` format comes from VICE. A file is a header of 64 bytes followed by
one CHIP packet per ROM bank. All numbers are big-endian. The start of our
EasyFlash game:

```
offset   bytes                          meaning
$0000    "C64 CARTRIDGE   "             signature, 16 bytes
$0010    00 00 00 40                    length of the header: $40
$0014    01 00                          version 1.0
$0016    00 20                          hardware type 32 = EasyFlash
$0018    01                             EXROM line at power-on: 1 = high
$0019    00                             GAME line at power-on: 0 = low (Ultimax)
$001A    00 ...                         reserved
$0020    "MY GAME" 00 ...               name, 32 bytes
$0040    "CHIP"                         first CHIP packet
$0044    00 00 20 10                    length of the packet: $2010
$0048    00 02                          chip type: 2 = flash
$004A    00 00                          bank 0
$004C    80 00                          load address $8000: ROML
$004E    20 00                          size $2000 = 8 kB
$0050    ...                            8192 bytes of ROM
$2050    "CHIP" ... 00 00  A0 00  20 00 bank 0, load address $A000: ROMH
$2060    ...                            8192 bytes of ROM
$4060    "CHIP" ... 00 01  80 00  20 00 bank 1, ROML
...
```

Three fields matter to the core: the hardware type (which bank switching
logic), EXROM and GAME (the memory configuration at power-on), and for each
CHIP packet the bank number, the load address and the size. The load address
tells ROML (`$8000`) from ROMH (anything above, usually `$A000`). Our
EasyFlash says `$A000` for its ROMH as well, although the C64 sees it at `$E000`
in Ultimax mode. A packet of 16 kB at `$8000` carries ROML and ROMH of one bank.

## From the SD card to the C64

```
 SD card      QNICE (the Shell)        HyperRAM, at 3 MB          block RAM
 +--------+   +-------------------+    +-------------------+     +---------------+
 |game.crt|-->| LOAD_IMAGE copies |--->| the .crt file,    |---->| bank cache    |
 +--------+   | the file, byte by | (1)| byte for byte     | (3) | ROML 32 x 8kB |
              | byte              |    +-------------------+     | ROMH 32 x 8kB |
              +-------------------+          |                   +---------------+
                                             | (2) headers               |
                                             v                           v
                                         crt_parser  crt_cacher    cpu_data_in_proc
                                             |           ^           (main.vhd)
                                 id, EXROM,  |           | bank          |
                                 GAME        v           | numbers       v
                                         cartridge.vhd --+            C64 CPU
                                             ^
                                             | CPU writes to $DE00-$DFFF

 (1) QNICE device 0x0103, sw_cartridge_csr.vhd   (3) bursts of 128 words, on a miss
 (2) once, after the copy
```

In order:

1. The user selects `CRT:` in the menu. `OSM_SEL_PRE` in
   `CORE/m2m-rom/m2m-rom.asm` switches the Expansion Port to "Simulate
   cartridge" if it was "Use hardware slot", and resets the C64 so that it does
   not hang on a port that disappeared under it. The file browser shows only
   `.crt` files (`FILTER_FILES`).
2. The user picks a file. If a drive still holds unsaved data,
   `HANDLE_MOUNTING` in `M2M/rom/shell.asm` waits in the window "Please wait"
   until it is saved: `main.vhd` would drop the reset of step 7 otherwise (see
   [Resets](#resets)).
3. `PREP_LOAD_IMAGE` rejects a file that is larger than the space for it in
   the HyperRAM, `C_CRT_MAX_SIZE` in `globals.vhd` (3,047,424 bytes,
   [HyperRAM map](architecture.md)). `make_rom.sh` hands the number to the
   firmware as `C64_CRT_MAX_SIZE_HI` and `C64_CRT_MAX_SIZE_LO`.
4. `LOAD_IMAGE` in `M2M/rom/shell.asm` sets the status of the QNICE device
   `C_DEV_C64_CRT` to "loading" and copies the file into it, one byte per
   QNICE write. `sw_cartridge_csr.vhd` turns each write into a write of one
   byte into the HyperRAM, at `C_HMAP_CRT` plus the offset in the file. The
   file is not decoded on the way: the HyperRAM holds it byte for byte.
   `C_HMAP_CRT` is byte `$300000`, so the ROML data of bank 0 (file offset
   `$0050`) lands at byte `$300050`, which is word `$180028`.
5. `HANDLE_CRTROM_M` in `M2M/rom/crts-and-roms.asm` writes the size of the
   file and the status "OK". That starts the parser.
6. The parser reads the headers from the HyperRAM and fills the bank tables
   of the cacher. While it runs, `cart_loading` holds the CPU (it is part of
   `core_dma`) and puts `cartridge.vhd` into the start configuration of the
   new type.
7. When the parser is done, the cacher loads bank 0 into slot 0 of both
   halves, and `sw_cartridge_wrapper.vhd` resets the C64: for 66 ticks of the
   core clock, and longer while the cache is still loading. Then the Kernal
   starts the cartridge. Our EasyFlash starts in Ultimax mode, so the very
   first bytes the C64 reads from it are the reset vector at `$FFFC`, from ROMH
   of bank 0.

The Shell waits in `HANDLE_CRTROM_M` until the parser reports "OK" or
"error". The error codes and their texts are in `crt_parser.vhd` and
`sw_cartridge_csr.vhd`.

## The parser

`crt_parser.vhd` runs in the HyperRAM clock domain (100 MHz). It collects 16
bytes at a time and walks through the file like this:

```
 IDLE --status "OK"--> CRT_HEADER_00 --"C64 CARTRIDGE   "--> CRT_HEADER_10
                                                                   |
                                                                   | id, EXROM, GAME,
                                                                   v header length
             READY <--end of file-- CHIP_HEADER <------------------+
                                     |       ^
                                     +-------+ next CHIP at data + size

 Every state can end in ERROR: file shorter than 64 bytes, wrong signature,
 no "CHIP", or a file that ends in the middle of a packet.
```

For each CHIP packet it sends one `cart_bank_wr` pulse with the bank number,
the load address, the size and the HyperRAM address of the data. It does not
look at the length field of the packet: the next packet starts right after the
data, at the address plus the size. The chip type is ignored as well. The file
has to end with the last byte of a CHIP packet; a few bytes of garbage at the
end are an error.

The parser puts 16 bytes of the file into one vector, the first byte in bits 7
to 0. The numbers in the file are big-endian, so it swaps their bytes
(`bswap`).

## Why the CPU cannot read from the HyperRAM

A C64 cycle has 32 ticks of the core clock. The CPU half is 16 ticks, about
500 ns, and the data of a read has to be there before the end of it. The
HyperRAM cannot promise that. It has one controller and many users: the
cartridge, the simulated REU, the disk images of both drives, QNICE, and on R3
also the frame buffer of the HDMI scaler (ascal). A read has to wait until the
burst in front of it is done. On MiSTer the cartridge is in the SDRAM of the
core, which the scaler does not use. [Who gets the HyperRAM](architecture.md)
shows our arbiters.

Block RAM answers in one clock cycle, always. So the CPU reads from block RAM,
and the HyperRAM only has to be fast on average.

## The bank cache

The cache has two halves, one for ROML and one for ROMH, each a block RAM of
32 slots of 8 kB (`crt_lo_ram` and `crt_hi_ram` in `sw_cartridge_wrapper.vhd`,
2 times 64 RAMB36). For every slot `crt_cacher.vhd` remembers which bank is in
it (a tag).

```
       crt_lo_ram (ROML)                      crt_hi_ram (ROMH)
 slot  tag  4096 words of 16 bits       slot  tag  4096 words of 16 bits
 +----+----+-------------------+        +----+----+-------------------+
 |  0 |  0 | bank 0            |        |  0 |  0 | bank 0            |
 |  1 |  3 | bank 3            |        |  1 |  3 | bank 3            |
 |  2 | 17 | bank 17           |        |  2 | 17 | bank 17           |
 |  3 |  2 | bank 2            | <--    |  3 |  2 | bank 2            | <-- in use
 |  4 |    |                   | <--    |  4 |    |                   | <-- next to fill
 |... |    |                   |        |... |    |                   |
 | 31 |    |                   |        | 31 |    |                   |
 +----+----+-------------------+        +----+----+-------------------+

 CPU reads $9E42 (ROML):  word = address bits 12..1 = $F21
                          BRAM address = slot 3 & $F21 = $3F21
                          bit 0 = 0: bits 7..0 of the word
```

The words are 16 bits wide because the HyperRAM delivers 16 bits. Bit 0 of
the C64 address picks the byte (`crt_addr_bus_o(0)` in `cpu_data_in_proc`).

The cacher looks at the bank numbers that `cartridge.vhd` puts out
(`bank_lo_o`, `bank_hi_o`, 7 bits each, so at most 128 banks). Whenever one of
them changes, it compares the new number with all 32 tags of that half:

* Hit: the slot of that tag becomes the current slot. No waiting.
* Miss: the next slot in round-robin order gets the new tag and becomes the
  current slot, and the cacher copies the bank from the HyperRAM into it: 32
  bursts of 128 words, ROMH first, then ROML. While a copy is pending or
  running, `bank_wait_o` is high.

A new cartridge sets all tags to 0 and puts the start bank into slot 0. So
the empty slots of the picture have the tag 0, too, but the search finds slot
0 first.

The bank tables (`lobanks`, `hibanks`) tell the cacher where a bank is in the
HyperRAM. A CHIP packet with a load address up to `$8000` goes into both
tables, so that 8 kB cartridges show the same bank in ROMH; if it is larger
than 8 kB, its second half is the ROMH of that bank. Any other load address
goes into the ROMH table only.

Round-robin and not least recently used: it is simple, and with 32 slots a
game rarely runs out of them. A cartridge with 64 banks that uses all of them
in turn will miss on every switch, though.

If the bank changes again while a copy is running, the cacher stops the copy
at the end of the current burst (`restart`) and starts the copy of the new
bank.

## A bank switch, step by step

The game writes `$05` to `$DE00`. In cycle n:

```
 core clock domain                          HyperRAM clock domain (100 MHz)

 cycle n     CPU: STA $DE00 (value $05)
             cartridge.vhd: bank_lo_o = 5,
             bank_hi_o = 5 ----------------> crt_cacher: bank 5 is not in the cache.
                                             Slot 4 gets tag 5 in both halves,
                                             hi_load = lo_load = 1, bank_wait = 1
             bank_wait arrives <------------
             core_dma = 1: the CPU stops
             before its next access          copy ROMH of bank 5: 32 bursts
 n+1 ...                                     copy ROML of bank 5: 32 bursts
 ... n+88    CPU stopped. VIC-II, CIAs,
             SID and the raster go on        both done after 8962 clocks
                                             = 89.6 us, bank_wait = 0
 n+89        bank_wait is gone <------------
             the CPU fetches its next opcode
             from bank 5
```

The way to the cacher and back crosses the clock domains twice (`cdc_stable`
in both directions). That takes far less than a C64 cycle, and the core looks
at its DMA input before every CPU half, so the CPU stops before its next
access. A hit takes the same way and changes only the slot number.

`bank_wait` reaches the MiSTer core through its DMA input: in
`handle_cores_expansion_port_signals_proc` of `main.vhd`,

```vhdl
core_dma_v := cartridge_loading_i or crt_bank_wait_i;
```

The DMA input gates the clock enable of the CPU completely. A stopped CPU does
not see interrupts either. The rest of the C64 keeps running.

The numbers are from the bench `tb_crt_cacher`, which runs the real HyperRAM
controller: 8962 clocks for both halves are 88 cycles of a PAL C64, 1.4 raster
lines. A switch of one half costs half of that. On R3, where ascal uses the
HyperRAM as well, a miss takes about 100 to 115 cycles.

## Cache misses and raster effects

For most games a miss is invisible: they switch banks while they load a
level. A game that switches banks all the time is a different matter. A raster
interrupt that falls into a miss is served late, by up to the length of the
miss, and a screen split moves down by a line or more.

"Eye of the Beholder" for the EasyFlash
([issue #255](https://github.com/MJoergen/C64MEGA65/issues/255)) is the
example. It switches banks 95 to 180 times per frame, also inside its 11
raster interrupts, and uses up to 24 banks while the party walks. With 8 slots
per half it got a miss in nearly every frame, and garbage lines appeared below
the 3D view. A recorded bank sequence of the game (two minutes of walking on
level 1, cache warm) gives these misses per frame:

| Slots per half | 8 | 16 | 20 | 24 and more |
|---|---|---|---|---|
| Misses per frame | 1.03 | 0.44 | 0.09 | 0.01 (first use of a bank) |

That is why the cache has 32 slots per half (`C_CACHE_SIZE = 5` in
`sw_cartridge_wrapper.vhd`): room for scenes with more banks, for 2 x 64
RAMB36 instead of 2 x 16.

## Cartridge types

`cartridge.vhd` replaces MiSTer's `cartridge.v`. It has one branch of a `case`
per hardware type (the `cart_id_i` from the header). Each branch watches the
CPU's accesses to `$DE00-$DEFF` (`ioe_i`, "IO1") and `$DF00-$DFFF` (`iof_i`,
"IO2") and drives the bank numbers, EXROM, GAME and the I/O area. Each branch
also has a clause for `cart_loading_i` with the start configuration of the
cartridge. A type that is not in the list keeps the neutral state that every
load starts with (EXROM and GAME high): the C64 starts without a cartridge.

Modes: 8K means EXROM low and GAME high, 16K both low, Ultimax EXROM high and
GAME low (see [PLA and memory map](pla.md)).

| Type | Name | Start mode | How it switches | Special |
|---|---|---|---|---|
| 0 | Normal cartridge | from the header | does not | 8K, 16K or Ultimax, as the file says |
| 1 | Action Replay V4 to V6 | 8K | `$DE00` | freezer, 8 kB RAM, see [Action Replay](#action-replay) |
| 3 | Final Cartridge III | 16K | `$DFFF`: bank, EXROM, GAME; bit 6 NMI, bit 7 hides the cartridge | freezer; `$DE00-$DFFF` shows `$9E00-$9FFF` of the bank |
| 4 | Simons' BASIC | 16K | read of `$DE00`: 8K, write: 16K | |
| 5 | Ocean type 1 | 16K, or 8K for 512 kB | `$DE00` bits 5-0 | |
| 7 | Fun Play, Power Play | 8K | `$DE00` bits 5-0, some values switch the ROM off or on | |
| 8 | Super Games | 16K | `$DFxx`: bits 1-0 bank, bit 2 off, bit 3 locks the register until reset | |
| 15 | C64 Game System, System 3 | 8K | write to `$DExx`: bank = address bits 5-0; read: bank 0 | bank from the address |
| 17 | Dinamic | 8K | read of `$DExx`: bank = address bits 3-0 | bank from the address |
| 19 | Magic Desk, Domark, HES Australia | 8K | `$DE00` bits 6-0, bit 7 off | |
| 20 | Super Snapshot V5 | Ultimax | `$DE00` | freezer, 32 kB RAM at ROML |
| 21 | COMAL 80 | 16K | `$DE00` bits 1-0, bit 6 off | |
| 22 | Waterloo Structured BASIC | 8K | any access to `$DExx`: A1 bank, A0 EXROM | |
| 28 | Mikro Assembler | 8K | does not | `$DE00-$DFFF` shows `$9E00-$9FFF` |
| 32 | EasyFlash | Ultimax | `$DE00` bank, `$DE02` mode | 256 bytes RAM at `$DF00` |
| 60 | GMod2 | 8K | `$DE00` bits 5-0, bit 6 EXROM | reads of `$DExx` give `$80` |
| 83 | BMP-Data Turbo 2000 | 16K | write to `$DExx`: on, to `$DFxx`: off | |
| 85 | Magic Desk 16K (MD2) | 16K | `$DE00` bits 6-0, bit 7 off | up to 2 MB |

The GMod2 has an EEPROM for high scores. We do not simulate it: a read of
`$DExx` answers `$80`, which the games take as "EEPROM ready", and they go on
without saving.

For the EasyFlash, `$DE02` bit 2 says whether GAME comes from bit 0 or from
the jumper on the board. We assume the jumper is in its boot position, so
GAME is low as long as bit 2 is 0. Bit 1 is EXROM. Writing `$04` switches the
cartridge off.

## The I/O area and cartridge RAM

Many cartridges also answer in `$DE00-$DFFF`. For each of the two pages,
`cartridge.vhd` decides two things:

* `ioe_ena`, `iof_ena`: does the cartridge answer a read at all? This becomes
  `io_rom_o`, which tells the PLA of the core to take the byte from
  `cpu_data_in_proc`.
* `ioe_wr_ena_o`, `iof_wr_ena_o`: if it answers, does it show RAM or ROM? ROM
  means the page `$9Exx` or `$9Fxx` of the current ROML bank, which is what
  the Final Cartridge III, the Super Snapshot V5 and the Mikro Assembler do.

The RAM of the I/O area is `ioe_ram` and `iof_ram` in
`sw_cartridge_wrapper.vhd`, 256 bytes each. Every write to `$DExx` goes into
`ioe_ram` and every write to `$DFxx` into `iof_ram`, whether or not the
cartridge shows them; the write enables only decide what a read sees.

**The RAM of the EasyFlash.** The EasyFlash has 256 bytes of RAM at
`$DF00-$DFFF`. The flash driver of the EasyFlash (EAPI) lives at
`$DF80-$DFFF`. Its branch sets `iof_ena` and `iof_wr_ena_o` at the start, so
`$DF00-$DFFF` is `iof_ram` all the time.

**RAM at ROML.** The Action Replay and the Super Snapshot V5 have RAM that
replaces the ROM at `$8000-$9FFF`. `cartridge.vhd` sets `roml_we_o`, and
`cpu_data_in_proc` then reads `cartridge_ram` instead of the bank cache.
`cartridge_ram` has 32 kB, four banks of 8 kB selected by bits 1-0 of
`bank_lo_o`; the Super Snapshot V5 uses all four, the Action Replay bank 0.

When the read multiplexer `cpu_data_in_proc` in `main.vhd` serves a simulated
cartridge, it picks in this order:

```
 ROML and roml_we_o                    -> cartridge_ram
 IO2 ($DFxx) and Action Replay RAM on  -> cartridge_ram, page $1Fxx
 ROML                                  -> bank cache ROML
 ROMH (also VIC-II fetches in Ultimax) -> bank cache ROMH
 IO1/IO2 and no RAM there              -> bank cache ROML, page $9Exx or $9Fxx
 IO1/IO2 and RAM there                 -> ioe_ram or iof_ram
```

In Ultimax mode the VIC-II fetches `$3000-$3FFF` of its bank from ROMH. For
these fetches `handle_cores_expansion_port_signals_proc` sets bits 15-14 of
`crt_addr_bus_o` to `11`, as the pull-ups do on a real C64. The bank cache
only looks at A12 to A1, so `$3xxx` and `$Fxxx` give the same byte anyway.

## Freezers

A freezer cartridge has a button. Pressing it stops the running program and
starts the cartridge's own menu, which can save the program, change it and let
it continue. On the MEGA65 the button is a key, F9 by default
([keyboard shortcuts](keyboard-and-joysticks.md)). It only reaches
`cartridge.vhd` for the three freezer types (`crt_is_freezer` in `main.vhd`:
types 1, 3 and 20). For every other type the key does nothing.

On a real C64 the button pulls /NMI. The CPU finishes its instruction and
fetches the NMI vector from `$FFFA`. In between, the cartridge switches to
Ultimax mode, so the vector comes from the cartridge's ROM and leads into the
freezer. In the core:

```
 F9 pressed           freeze_req = 1  ->  nmi_o = 1, freeze_armed = 1
 the CPU ends its instruction and starts the NMI sequence
 T65 pushes PC        nmi_ack_i pulses (NMI_ack in T65.vhd, during the push)
                      freeze_crt = freeze_ack and freeze_armed and not Restore
                      cartridge.vhd: Ultimax, nmi_o = 0
 T65 reads $FFFA      from ROMH of the cartridge: the freezer starts
```

`NMI_ack` of T65 comes during the stack push and not at the vector fetch, so
that the cartridge is in Ultimax mode in time.

**The Restore key** goes through `cartridge.vhd` as well, for every type,
because in "Simulate cartridge" mode `nmi_o` is the NMI of the CPU
(`core_nmi_n` in `main.vhd`). Restore and the freeze key share the input
`freeze_key_i`; `suppress_freeze_i` is the Restore key alone. At the
acknowledge, `freeze_crt` looks at it: with Restore held it is a plain NMI.
This comes from MiSTer, where one key was Restore and freezer at once and a
modifier key meant "NMI without freeze".

**The Final Cartridge III** can also raise an NMI by software, with bit 6 of
`$DFFF` going from 1 to 0. `freeze_armed` is set only by the key, so such an
NMI does not freeze.

**The freeze mode.** After a freeze, the freeze key is ignored
(`allow_freeze` is 0) until the freezer software writes bit 6: of `$DE00` for
the Action Replay, of `$DFFF` for the Final Cartridge III. The Action Replay
also locks its mode bits during that time: a write to `$DE00` without bit 6
changes only the ROM bank (bits 3 and 4) and the switch-off bit 2.

## Action Replay

The Action Replay V4 to V6 (type 1) has 32 kB of ROM in four banks, 8 kB of
RAM, the freeze button and one register, written through any address in
`$DE00-$DEFF`:

| Bit | Meaning |
|---|---|
| 0 | 1 = /GAME low |
| 1 | 1 = /EXROM high |
| 2 | 1 = switch the cartridge off until the next soft reset or freeze |
| 3, 4 | ROM bank |
| 5 | 1 = RAM on |
| 6 | 1 = leave the freeze mode |

The cartridge decodes its memories itself, with a PROM, and not with the PLA of
the C64. Two rules follow, and the software of the cartridge depends on both:

1. With the RAM on, `$DF00-$DFFF` is the page `$1F00-$1FFF` of the RAM: the
   same bytes as `$9F00-$9FFF`.
2. With the RAM on, every write to `$8000-$9FFF` and to `$DF00-$DFFF` goes
   into the RAM, in every mode. Outside of Ultimax mode the PLA sends a write
   to `$8000-$9FFF` to the RAM of the C64; the cartridge takes it as well.

With its fastloader installed, a `LOAD` writes the ROM bank to return to through
`$DFB9` and executes it at `$9FB9`, so both must be the same byte
([issue #69](https://github.com/MJoergen/C64MEGA65/issues/69)). In `main.vhd`,
`crt_ar_ram` (type 1, RAM on) makes `cpu_data_in_proc` read `$DFxx` from
`cartridge_ram` and `crt_we_o` take every write to both areas, also a DMA of the
simulated REU. Both interrupt vectors of its ROM lead into the freezer, so any
interrupt in Ultimax mode is a freeze: a test gives keys through the keyboard
matrix, as a real key press arrives. If the freezer menu appears although nobody
pressed the button, then code ran in the wrong ROM bank or an interrupt was
taken in Ultimax mode. In configurations that its software does not use (reads
of `$DE00-$DEFF`, 16K or "off" with the RAM off, `$22`) the core differs from
the real cartridge.

## Unloading with Space

Space on the `CRT:` line of the menu unloads the cartridge
([issue #153](https://github.com/MJoergen/C64MEGA65/issues/153)), as if the
user pulled it out. The Shell asks the core with the callback
`UNLOAD_CRTROM` (`CORE/m2m-rom/m2m-rom.asm`); Space on `PRG:` still opens the
file browser.

In "Simulate cartridge" mode:

```
 UNLOAD_CRTROM          assert the soft reset (M2M$CSR_RESET)
                        any virtual drive with unsaved data?  yes: release the
                        reset, ignore Space (main.vhd would drop the reset anyway)
 CRTROM_M_UNLD          CSR status "idle"
   sw_cartridge_csr     status idle -> req_eject
   crt_parser           idle and req_eject: id 0, EXROM $FF, GAME $FF, size 0
                        (the values of power-on)
                        the Shell waits until the parse status reads "idle"
                        (at most 65536 polls: a device without a parser never
                        reports "idle")
 RESET_CORE             keep the reset for >= 64 cycles, release it
   cart_soft_reset      cartridge.vhd starts again with id 0: no cartridge
```

Without the reset, `cartridge.vhd` would keep its state: an EasyFlash, for
example, would still show its RAM at `$DF00`.

Space also makes the core forget the `.crt` if "Cartridge (CRT)" of "Advanced
Settings" remembers it, but only if the cartridge really is unloaded afterwards
([The on-screen menu](menu.md), section "Remembered files").

In "Use hardware slot" mode the C64 does not see the simulated cartridge, so
the Shell only unloads it and does not reset. Switching back to "Simulate
cartridge" resets the C64 anyway (`OSM_SEL_POST`).

Only "idle" ejects. "loading" and "error" do not, but the old cartridge does
not come back either: its file in the HyperRAM is overwritten, and after a
parse error `cartridge.vhd` has the type of the broken file. A loaded
cartridge stays untouched only if `PREP_LOAD_IMAGE` rejects the new file
before the copy (a file that is too large).

## Resets

[Clocks and resets](clocks-and-resets.md) explains the resets of the core and
has a table of who resets what. For a simulated cartridge the rule is: a soft
reset starts the cartridge, a hard reset leaves it.

A soft reset re-initializes `cartridge.vhd` through its `cart_loading_i`
input (`cart_soft_reset` in `main.vhd`), not through `rst_i`. The `rst_i`
block sits after the `case` in `cartridge.vhd`, and there the last assignment
wins: it would leave EXROM and GAME high, that is, no cartridge. During the
soft reset `cart_valid` of the cacher is forced low, so the cacher starts from
scratch and loads bank 0 again. A short press of the reset button also resets
the HyperRAM side, and the parser reads the file again.

`sw_cartridge_wrapper` drives `reset_soft_i` but not `cart_soft_reset_i`
(`i_main` in `mega65.vhd`): its reset comes right after the parse, when
`cartridge.vhd` already has the start configuration of the new file. It is a
soft reset, and `main.vhd` drops a soft reset while a drive holds unsaved data.
So the Shell waits for the drives before it loads the file
([Disk drives](drives.md), section "Following a SAVE: the write-back cache"),
and from there to this reset the Shell does not serve the drives, so none of
them can report unsaved data again.

A hard reset (loading a `.prg`) holds `cartridge_inst` in reset
(`not hard_reset_n`), which puts EXROM and GAME high. Most types stay hidden
until the next soft reset. Types 0, 15 and 17 set EXROM and GAME in every
clock cycle and come back when the hard reset is over. An 8K or 16K cartridge
is then too late for the Kernal's test for `CBM80`, but an Ultimax cartridge
of type 0 comes back under the running Kernal. After a long press the Shell
starts again and unloads the cartridge (`CRTROM_INIT`). With "Cartridge (CRT)"
of "Advanced Settings" on, it loads the same file again at the end of its start,
and the cartridge starts with the reset of that load ([The on-screen
menu](menu.md), section "Remembered files").

## Loading a .prg file

A `.prg` file is not a cartridge, but it goes the same way through the Shell:
the `PRG:` line of the menu is the first manually loadable "CRT/ROM" in
`globals.vhd` (`C_CRTROMS_MAN`), the device is `C_DEV_C64_PRG`, and
`prg_loader.vhd` plays the parser.

1. Status "loading": `prg_loader.vhd` gives the C64 a hard reset and holds
   QNICE (`qnice_wait_o`) for `C_RESET_DELAY`, about 2.5 s, until BASIC has
   started. The Kernal clears memory while it starts. The hard reset makes
   sure that no cartridge starts instead of BASIC. For the drives it is an
   ordinary reset: a disk image stays mounted if "Unmount on reset" of its
   drive is off ([Disk drives](drives.md), section "Drive modes and resets").
2. The Shell copies the file through the second port of `c64_ram` in
   `mega65.vhd`: byte n goes to the load address (the first two bytes) plus
   n minus 2.
3. Status "OK": `prg_loader.vhd` writes the pointers that a BASIC `LOAD`
   leaves (`$2B-$32`, `$AE/$AF`, device 8 in `$BA`), and `keyboard.vhd` types
   `RUN` and Return. The start of BASIC is always `$0801`, so a machine
   language program without a BASIC line does not start by itself.

A hard reset does not care about unsaved disk data. So before step 1, right
after the user has picked the file, the Shell waits in the window "Please
wait" until the drives have saved their data, as it does for a `.crt`.

The core never remembers a `.prg`: the line `PRG:` is no slot of the
[remembered files](menu.md#remembered-files).

## Adding a cartridge type

1. Find out how the cartridge works. VICE (`src/c64/cart/` in its sources)
   has a model of nearly every type, and MiSTer's `cartridge.v` is in the
   submodule (`CORE/C64_MiSTerMEGA65/rtl/cartridge.v`); it knows some types
   that we do not (see [Known limits](#known-limits)).
2. Add a branch `when <type> =>` to `cartridge_proc` in `cartridge.vhd`. React
   to `ioe_i`, `iof_i`, `wr_en_i`, `wr_data_i` and `addr_i`; drive
   `bank_lo_o`, `bank_hi_o`, `exrom_o`, `game_o`, and for the I/O area
   `ioe_ena`, `iof_ena`, `ioe_wr_ena_o`, `iof_wr_ena_o`. Put the start
   configuration in an `if cart_loading_i = '1'` at the end of the branch:
   it has to come after the register logic. `ioe_i`, `iof_i` and `wr_en_i`
   are levels that stay high for the 16 ticks of the CPU half, and DMA
   accesses of the simulated REU reach them, too. A branch that counts
   accesses or reacts to a change of a bit needs its own edge detection (see
   `saved_d6` of the Final Cartridge III).
3. A freezer: add the type to `crt_is_freezer` in `main.vhd` and handle
   `freeze_crt` like types 1 and 3.
4. RAM at ROML: use `roml_we_o` and `cartridge_ram` (up to 32 kB). RAM
   anywhere else needs new paths in `cpu_data_in_proc` and `crt_we_o`.
5. Check the `.crt` files of the type: bank numbers below 128, CHIP packets of
   8 or 16 kB, the load addresses, and the file size against
   `C_CRT_MAX_SIZE`.
6. Test it: run `tb_crt_eject` (it simulates `cartridge.vhd` with the real
   wrapper) and a real game on the hardware, and list the type in
   `VERSIONS.md`.

## Where to find it in the code

| File | What is there |
|---|---|
| `CORE/vhdl/sw_cartridge_wrapper.vhd` | everything below in one entity: the clock domain crossings, the reset after the parse, the bank cache RAMs (`crt_lo_ram`, `crt_hi_ram`), `ioe_ram`, `iof_ram`, `cartridge_ram`, `C_CACHE_SIZE` |
| `CORE/vhdl/sw_cartridge_csr.vhd` | the QNICE device: CSR registers, the file into the HyperRAM, `req_eject` |
| `CORE/vhdl/crt_loader.vhd` | parser and cacher with an arbiter in front of the HyperRAM; `cart_valid` |
| `CORE/vhdl/crt_parser.vhd` | headers, error codes, the neutral cartridge after an unload |
| `CORE/vhdl/crt_cacher.vhd` | bank tables, tags, round-robin, `bank_wait_o` |
| `CORE/vhdl/cartridge.vhd` | the types, freezers, NMI |
| `CORE/vhdl/main.vhd` | `cartridge_inst`, `crt_is_freezer`, `crt_ar_ram`, `crt_we_o`, `cpu_data_in_proc`, `handle_cores_expansion_port_signals_proc` (DMA hold, Ultimax VIC-II fetches), `cart_soft_reset`, `hard_reset_proc` |
| `CORE/vhdl/mega65.vhd` | `i_sw_cartridge_wrapper` (base address `C_HMAP_CRT`), `i_prg_loader`, the device `C_DEV_C64_CRT` |
| `CORE/vhdl/prg_loader.vhd` | `.prg` files |
| `CORE/vhdl/globals.vhd` | `C_HMAP_CRT`, `C_CRT_MAX_SIZE`, `C_CRTROMS_MAN` |
| `CORE/m2m-rom/m2m-rom.asm` | `FILTER_FILES`, `PREP_LOAD_IMAGE` (size check), `OSM_SEL_PRE` (switch to "Simulate cartridge"), `UNLOAD_CRTROM`, `RESET_CORE` |
| `M2M/rom/crts-and-roms.asm` | `HANDLE_CRTROM_M` (start the parser, wait), `CRTROM_M_UNLD` |
| `M2M/rom/shell.asm` | `LOAD_IMAGE`: copy the file, status "loading" |

The registers of the device `C_DEV_C64_CRT` (`0x0103`): the 4k windows from 0
on are the HyperRAM region, one byte per QNICE word. Window `0xFFFF` holds the
control and status registers of `qnice_csr.vhd`:

| Address | Register |
|---|---|
| `0x000` | status of the request: 0 idle (no cartridge), 1 loading, 2 error, 3 OK (start parsing) |
| `0x001`, `0x002` | size of the file, low and high word |
| `0x010` | status of the parser: 0 idle, 1 parsing, 2 ready, 3 error |
| `0x011` | error code of the parser |
| `0x012`, `0x013` | offset in the file where the error was found |
| `0x100` to `0x1FF` | the error texts |

## How to test a change

| Bench | What it checks | Time |
|---|---|---|
| `CORE/vhdl/test/tb_crt_cacher/run.sh` | the real cacher and HyperRAM controller against a model of the cache, every hit and miss and the contents of every slot; the wrapper elaborates with `C_CACHE_SIZE` | about 4 min |
| `CORE/vhdl/test/tb_crt_eject/run.sh` | the real wrapper and `cartridge.vhd`: load, unload, resets, errors | about 1 min |
| `CORE/vhdl/test/tb_actionreplay/run.sh` | the Action Replay V6.0 with its ROM on the real CPU, PLA and VIC-II: start menu, fastloader, `LOAD`, freezer, Restore. Needs the `.crt` in `AR_CRT` (not in the repository) | `quick` 6 min |
| `M2M/rom/tests/crt_unload_test.py` | the Shell side of unloading | minutes |
| `CORE/vhdl/test/tb_actionreplay/replay/` | the Action Replay with a `LOAD` from a 1541: plays bus logs, recorded with a patched VICE, into the real RTL (see its `README.md`) | about 3 min per log |
| `CORE/vhdl/test/tb_crt_parser/` | the parser alone against built-in images: missing or wrong CRT header, missing or wrong CHIP header, truncated CHIP, a 16 kB CHIP, a correct file (`make sim`, GHDL) | |
| `CORE/vhdl/test/tb_sw_cartridge_wrapper/` | the real wrapper and `cartridge.vhd` with a 65C02 that runs a `.crt`: by default `snappy.crt`, a test of the Super Snapshot V5 that `make sim` builds from `snappy.s` with cc65 (GHDL). Needs the clone of `MJoergen/65c02` next to the repository and the xpm library of `fransschreuder/xpm_vhdl` | |

Change `cpu_data_in_proc` with care: the benches of the hardware Expansion
Port cut it out of `main.vhd`, and a new signal in it needs a tie-off in their
generators ([Testing without hardware](testing.md)).

On the hardware: `tests/carts.md` lists cartridge releases with the result of
a regression test and where to get them. An EasyFlash game, an Ocean game and
a freezer cover most of the code. VICE (`x64sc -cartcrt` and the file) is the
reference when you are not sure what a cartridge should do.

## Known limits

* A program that uses more banks in quick succession than the cache holds
  stops the CPU often, and its raster effects flicker.
* `cartridge.vhd` knows fewer types than MiSTer's `cartridge.v`. Missing are
  9 (Atomic Power), 10 (Epyx FastLoad), 13 (Final Cartridge I), 18 (Zaxxon),
  33 (EasyFlash Xbank), 36 (Retro Replay), 43 (Prophet64), 54 (Kingsoft
  Business Basic), 57 (RGCD) and 99 (GeoRAM).
* CHIP packets must be 8 or 16 kB. This follows from the code: the cacher
  always copies 8 kB from the start of a packet, and the CPU picks the word
  with A12 to A1. A smaller ROM is not mirrored. A 4 kB Ultimax ROM at `$F000`
  would show at `$F000-$FFFF`, reset vector included, the bytes that follow it
  in the file.
* Restore and the freeze key share one input and one flip-flop in
  `cartridge.vhd`. If the CPU acknowledges the NMI only after the key is
  released (a long DMA of the REU holds it), a press of Restore counts as a
  freeze. While one of the two keys is held, the other is not seen.
* If CIA 2 already holds the NMI line low, a press of Restore or the freeze key
  creates no edge, `nmi_o` stays set and no further NMI reaches the CPU until a
  reset. A real C64 only loses that one press.
* If the bank number changes while a copy is running, the slot of the
  stopped copy keeps its tag but is only partly filled, and a hit in that
  moment makes the rest of the running copy land in the slot of the hit. The
  CPU cannot switch that fast, because it is stopped during the copy, but a DMA
  that writes the bank register during a copy could.
* The real freeze buttons switch the cartridge into its freeze mode a few
  cycles after the press, and the Action Replay and the Super Snapshot V5 pull
  /IRQ as well. We switch at the acknowledge of the NMI and pull only /NMI, so
  a program that keeps the NMI line low cannot be frozen.
