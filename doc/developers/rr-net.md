# RR-Net: networking for the C64

The RR-Net is a network card for the C64: an Ethernet chip on a small board
in the Expansion Port. The core simulates it and connects it to the Ethernet
port of the MEGA65, so that network software for the C64 runs unchanged
([issue #234](https://github.com/MJoergen/C64MEGA65/issues/234)).

This chapter explains the chip for readers who have never seen it, then how a
frame travels from the C64's registers to the cable and back, what we left out,
and how the RR-Net lives next to other cartridges. You should know the layers
of the core ([Architecture](architecture.md)).

## Contents

* [What RR-Net is](#what-rr-net-is)
* [The CS8900A in five minutes](#the-cs8900a-in-five-minutes)
* [The swapped registers](#the-swapped-registers)
* [The register window](#the-register-window)
* [The PacketPage](#the-packetpage)
* [Sending a frame](#sending-a-frame)
* [Receiving a frame](#receiving-a-frame)
* [From the register file to the wire](#from-the-register-file-to-the-wire)
* [What is not modeled](#what-is-not-modeled)
* [The menu settings](#the-menu-settings)
* [Next to other cartridges](#next-to-other-cartridges)
* [Where to find it in the code](#where-to-find-it-in-the-code)
* [How to test a change](#how-to-test-a-change)
* [Known limits](#known-limits)

## What RR-Net is

Individual Computers built the RR-Net in 2003: a small board with a Cirrus
Logic CS8900A, a 10 Mbit/s Ethernet controller. It plugs onto the "clockport"
of a Retro Replay (or an MMC64, MMC Replay, Chameleon). The MK2 of 2007 is the
same card in a new layout. The MK3 of 2014 also works alone in the Expansion
Port and brings an 8 kB ROM.

The chip is a dumb network card. It sends a block of bytes as one Ethernet
frame, and it receives frames into a buffer. ARP, IP, UDP, TCP, DHCP and DNS
all run on the 6510 in software: IP65 and its tools (NetBoot65, Telnet65,
Wget65), Contiki with its web browser and servers, WarpCopy64 together with
the CodeNet server in the ROM of the MK3. All of them talk to the chip through
the same few registers, most of them with code that goes back to the
`cs8900a.s` driver of Contiki and IP65. A copy of that driver is in
`CORE/vhdl/test/tb_rrnet/cs8900a.asm`; the access sequences in this chapter
come from there.

So there is no network protocol to write in VHDL. We need two things:

```
  real C64:

  6510 --- $DE02..$DE0F ---> CS8900A ---------------------------------> network
  (TCP/IP in software)

  C64MEGA65:

  6510 --- $DE02..$DE0F ---> rrnet.vhd ---> eth_rmii.vhd ---> PHY ----> network
                             model of the   MAC, 100 Mbit/s   KSZ8081RNDCA
                             CS8900A        (FIFOs between)   on the board
```

1. A model of the CS8900A that behaves like the real chip at the registers
   that the software uses: `CORE/vhdl/rrnet.vhd`.
2. A path for whole frames between that model and the PHY of the MEGA65:
   `M2M/vhdl/controllers/ethernet/`.

The CS8900A runs at 10 Mbit/s half duplex, the MEGA65 at 100 Mbit/s full
duplex. The software never sees this: it hands over whole frames and gets
whole frames back, and a 6510 cannot fill even a 10 Mbit/s line.

## The CS8900A in five minutes

Inside, the chip has 4 kB of address space that the datasheet calls the
PacketPage. It holds the registers (configuration, status, the MAC address)
and the buffers for the frames. The CPU does not see the PacketPage directly.
It sees eight 16-bit I/O ports, 16 bytes in all, and reaches the PacketPage
through two of them: it writes an address into the PacketPage pointer and then
reads or writes the register at that address through the PacketPage data
port. This is how a driver checks for the chip: it reads the EISA number of
Crystal Semiconductor at PacketPage `$0000`:

```text
  LDA #$00
  STA $DE02     ; PacketPage pointer, low byte
  STA $DE03     ; PacketPage pointer, high byte
  LDA $DE04     ; PacketPage data, low byte   -> $0E
  LDA $DE05     ; PacketPage data, high byte  -> $63
```

If a driver reads anything other than `$630E`, it reports that there is no
card.

Three more ports are shortcuts. Whole frames go in and out word by word
through the receive/transmit data port, without the pointer. TxCMD and
TxLength start a transmission. All 16-bit ports are little endian: low byte at
the even address, high byte at the odd one. On the C64 the chip runs in 8-bit
mode, so every port is a pair of bytes, and the two ports for the upper halves
of 32-bit accesses are not used.

## The swapped registers

The datasheet numbers the I/O ports from `$00` to `$0F`. The RR-Net does not
put them onto `$DE00` to `$DE0F` in this order: address line A3 is inverted,
so the two halves of the I/O space change places.

```
 chip offset                                  C64 address

 $00-$07  receive/transmit data,  ---.   .--> $DE00-$DE07  Interrupt Status Queue,
          TxCMD, TxLength             \ /                  PacketPage pointer, data
                                       X
                                      / \
 $08-$0F  Interrupt Status Queue, ---'   '--> $DE08-$DE0F  receive/transmit data,
          PacketPage pointer, data                         TxCMD, TxLength

 C64 address = $DE00 + (chip offset XOR 8)
```

The table in the next section lists every port with its C64 address and its
chip offset.

The Interrupt Status Queue therefore lands at `$DE00`/`$DE01`, where the
Retro Replay has its own register (bit 0 of `$DE01` switches the clockport
on). Nobody misses the queue: the RR-Net has no interrupt line, and all
software polls. Other cards with the same chip, for example "The Final
Ethernet", use the unswapped layout; the core simulates only the RR-Net.

`rrnet.vhd` knows only the RR-Net view. Its constants `C_PP_PTR`,
`C_PP_DATA_0`, `C_RXTX_REG_0`, `C_TX_CMD` and `C_TX_LENGTH` are the offsets
from `$DE00` (`$02`, `$04`, `$08`, `$0C`, `$0E`). There is no XOR in the code,
and `$DE00`/`$DE01` do not reach the model at all. The driver still does its
`$DE01` OR 1 to switch the clockport on; the model never sees that write.

## The register window

`main.vhd` gives the model every CPU access to `$DE02` to `$DE0F`. This
happens in `handle_cores_expansion_port_signals_proc`: while RR-Net is on and
the address is in the window, `core_io_ext` is `'1'`, `core_io_data` carries
`rrnet_dout`, `core_io_rom` is `'0'`, and the chip select `rrnet_ioe` follows
`core_ioe`, the `/IO1` strobe of the core. A CPU read of `$DE04` returns the
byte of the model, whatever else sits at that address.

The model expects its chip select for at least two ticks and released between
two accesses. A C64 access to I/O always looks like this: the strobe is high
during the CPU half of a cycle and low during the VIC-II half. The model acts
in the second tick of the strobe, because a read needs one tick to get the
word out of the PacketPage RAM.

| Address | Chip offset | Port | Write | Read |
|---|---|---|---|---|
| `$DE00`/`$DE01` | `$08`/`$09` | Interrupt Status Queue | not in the window, the model does not see it | not in the window |
| `$DE02`/`$DE03` | `$0A`/`$0B` | PacketPage pointer | the high byte gets bits 12 and 13 set (`$3xxx`, as on the chip); bit 15 switches autoincrement on | the pointer |
| `$DE04`/`$DE05` | `$0C`/`$0D` | PacketPage data | register at the pointer; with autoincrement the pointer moves on by 2 after the high byte | register at the pointer, with the live bits of the next section; autoincrement as for writes |
| `$DE06`/`$DE07` | `$0E`/`$0F` | PacketPage data, upper half (32-bit mode only) | ignored | `$00` |
| `$DE08`/`$DE09` | `$00`/`$01` | receive/transmit data | next word of the frame to send | next word of the received frame, `$00` if there is none |
| `$DE0A`/`$DE0B` | `$02`/`$03` | receive/transmit data, upper half (32-bit mode only) | ignored | `$00` |
| `$DE0C`/`$DE0D` | `$04`/`$05` | TxCMD | a write to `$DE0C` begins a new frame | the last value written |
| `$DE0E`/`$DE0F` | `$06`/`$07` | TxLength | the length of the frame in bytes | the last value written; after a frame shorter than 60 bytes, 60 |

The PacketPage pointer addresses words: bit 0 is ignored.

## The PacketPage

The model keeps the whole PacketPage in a RAM of 4 kB, built from two
`tdp_ram` of 2048 x 8 bits, one for the low and one for the high bytes of each
word. Port A belongs to the C64 (addressed by the PacketPage pointer), port B
to the frame logic and to the reads of a received frame through
`$DE08`/`$DE09`.

```
 PacketPage of the model

 $0000 +--------------------------------+
       | bus interface                  |  $0000 EISA number $630E,
       |                                |  $0002 product ID $0700
 $0100 +--------------------------------+
       | configuration and control      |  $0102 RxCFG, $0104 RxCTL, $0112 LineCTL,
       |                                |  $0114 SelfCTL
       | status and events              |  $0124 RxEvent, $0134 LineST, $0136 SelfST,
       |                                |  $0138 BusST
       | transmit, address filter       |  $0144 TxCMD, $0146 TxLength, $0158 MAC
 $0160 +--------------------------------+
       | (unused)                       |
 $0400 +--------------------------------+
       | RxStatus, RxLength             |  $0400, $0402
       | received frame                 |  $0404 up to $09FF
 $0A00 +--------------------------------+
       | frame to send                  |  $0A00 up to $0FE9 (1514 bytes)
 $0FFF +--------------------------------+
```

At power-up the RAM holds the reset values of the chip
(`get_packet_page_init`). Each register from `$0100` to `$013F` carries its
own number in bits 0 to 5, as on the real chip: RxCTL at `$0104` reads
`$0005`, for example. The C64 can write every location. Most registers are
plain memory to the model; these are the ones that do something or that
drivers read:

| PacketPage | Register | What the model does |
|---|---|---|
| `$0000` | EISA number | `$630E` from the reset values; `$0002` (product ID) holds `$0700` |
| `$0102` | RxCFG | a write with bit 6 (Skip_1) throws away the received frame |
| `$0124` | RxEvent | bit 8 (RxOK) is live: 1 while a received frame waits. A write throws the frame away |
| `$0114` | SelfCTL | bit 6 (RESET) always reads 0, so a driver that polls it after a reset sees 0 at once. The write resets nothing |
| `$0134` | LineST | bit 7 (LinkOK) always reads 1 |
| `$0136` | SelfST | `$0096` from the reset values: bit 7 (INITD), the chip is ready |
| `$0138` | BusST | bit 8 (Rdy4TxNOW) is live: 1 while the transmitter is idle. Bit 7 (TxBidErr) is live: 1 after a write of frame data while TxLength is above 1514 (not yet after the write of TxLength); such a frame is never sent |
| `$0144` | TxCMD | a write acts like a write to `$DE0C` |
| `$0146` | TxLength | a write acts like a write to `$DE0E` |
| `$0158`-`$015D` | MAC address | stored; its first byte is the receive filter |
| `$0400` | RxStatus | `$0100` (RxOK) for every frame |
| `$0402` | RxLength | length of the received frame in bytes, without the checksum |

"Live" means that the read takes the bit from the state of the model, not from
the RAM. The other bits of the same word still come from the RAM.

## Sending a frame

Example: the C64 sends an ARP request ("who has 192.168.1.1?"), 42 bytes. The
`send` routine of the driver does this:

```text
  $DE0C/$DE0D <- $C9,$00     TxCMD: send when the whole frame is in the chip
  $DE0E/$DE0F <- $2A,$00     TxLength = 42
  $DE02/$DE03 <- $38,$01     PacketPage pointer = $0138 (BusST)
  $DE05 ->  bit 0 set?       Rdy4TxNOW: may I write the frame?
  21 x:  $DE08 <- byte, $DE09 <- byte
```

And this is what the model does:

1. The write to TxCMD sets the internal transmit pointer `reg_tx_ptr` to
   `$0A00`. The bits of TxCMD are stored and otherwise ignored: the model
   always waits for the whole frame, and that is what `$00C9` asks for.
2. TxLength goes into `reg_tx_length`.
3. BusST reads with Rdy4TxNOW = 1, because the transmitter is idle.
4. Each data write goes into the PacketPage at `reg_tx_ptr`; the high byte
   moves the pointer on by 2. The write uses port A, so it moves the
   PacketPage pointer into the transmit buffer as well. The drivers set the
   pointer before every register access, so this does not hurt them.
5. With the 21st word the pointer reaches `$0A00` + 42. The model raises
   `reg_tx_start`. A frame shorter than 60 bytes is padded with zeros to 60
   (the minimum length of an Ethernet frame without its checksum), so the
   length becomes 60.
6. `tx_proc` reads the frame out of the PacketPage through port B and hands
   it to the MAC byte by byte. The MAC adds the 4 bytes of the checksum
   (FCS): the frame on the wire has 64 bytes, after 8 bytes of preamble and
   start byte.

```
 C64        TxCMD TxLength BusST   21 words to $DE08/$DE09
 tx_state   IDLE                                             PREP, BUSY        IDLE
 Rdy4TxNOW  ~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~\_________________/~~~~~
                                          last word written ^                 ^
                                                       last byte in the TX FIFO
```

Rdy4TxNOW is 0 only while the model hands the frame to the MAC: at most about
120 µs for a frame of 1514 bytes. Writing such a frame takes a C64 many
milliseconds, so the driver hardly ever sees a 0. If it does, it skips one
received frame (Skip_1) and asks again; it gives up after eight tries.

While the transmitter works, the receiver pauses (`rx_accept` is 0), because
both use port B of the PacketPage RAM. Incoming frames wait in the FIFO in
front of the model (next sections).

## Receiving a frame

Example: the answer to the ARP request arrives, 60 bytes without the
checksum. The C64 has programmed the MAC address `00:0E:3A:64:64:64` (the
default of the driver in the bench).

`rx_proc` takes the bytes from the FIFO and decides with the first byte, the
first byte of the destination address. It keeps the frame if that byte is
`$FF` (broadcast) or equals the first byte of the C64's MAC address, here
`$00`. Everything else is dropped. The filter only takes load off the 6510:
the IP stack on the C64 checks the whole address itself. Then:

```
                     first byte $FF or MAC[0]
   +-----------> RX_IDLE_ST -------------------> RX_DATA_ST ---- last byte ---+
   |                 |                               |                        |
   |                 | other first byte              | too long for           v
   |                 v                               | the buffer       RX_HEADER_ST
   +---------- RX_DROP_ST <--------------------------+                  2 ticks: write
   |  last byte                                                         $0400, $0402
   |                                                                          |
   +---------- frame consumed (see below) <------------ RX_READY_ST <---------+
```

1. The bytes go to `$0404` and up. A frame that would run past `$09FF`
   (longer than about 1530 bytes) is dropped as a whole.
2. After the last byte the model writes RxStatus (`$0100`) to `$0400` and
   RxLength (`$003C` = 60) to `$0402`, and waits in `RX_READY_ST`.
3. The driver's `poll` routine points the PacketPage pointer at `$0124` and
   reads the high byte of RxEvent from `$DE05`. It tests the mask `$0D`; the
   model sets bit 0 of the high byte (RxOK), and that is enough.
4. The driver reads RxStatus and RxLength through `$DE09` and `$DE08`, high
   byte first. Then it reads the frame through `$DE08` and `$DE09`, low byte
   first, 30 words.
5. After the last word the model is done with the frame and returns to
   `RX_IDLE_ST`. The next frame can come in.

The model reads through `$DE08`/`$DE09` with its own pointer `reg_rx_ptr`,
which starts at `$0400` for each frame. It follows the order of the driver: in
the four header bytes the read of the low byte moves the pointer on, in the
frame the read of the high byte. A driver that reads the header low byte first
gets wrong values.

A frame counts as consumed when one of these happens:

* the CPU has read the last word of the frame through `$DE08`/`$DE09`,
* the CPU has read the last word of the frame through `$DE04`/`$DE05` with
  autoincrement (pointer set to `$8400`),
* the CPU writes to RxEvent (`$0124`),
* the CPU writes RxCFG (`$0102`) with bit 6 set (Skip_1). The driver does this
  when its buffer is too small for the frame.

The model holds one received frame at a time. More frames wait in the FIFO in
front of it.

## From the register file to the wire

Between the model and the cable there are two clock domains. The model, like
the whole C64, runs on the core clock `clk_main_i` (31.5 MHz in PAL). The MAC
runs on the 50 MHz reference clock of the RMII interface (`eth_clk` from
`clk_m2m.vhd`), and so does the PHY.

```
                 core clock (clk_main_i)                |   eth_clk (50 MHz)
                                                        |
  main.vhd        eth_wrapper.vhd (in framework.vhd)    |
                                                        |
 +-----------+                         +----------------+--+   +-------------+
 | rrnet.vhd |------------------------>| TX FIFO, 4 bytes  |-->| eth_rmii    |--> PHY
 |           |                         +----------------+--+   | preamble,   |
 | TX $0A00  |                                          |      | FCS, gap    |
 | RX $0400  |   +----------------+    +----------------+--+   |             |
 |           |<--| axis_dropper   |<---| RX FIFO, 4 bytes  |<--| CRC check,  |<-- PHY
 | filter:   |   | 4 kB, drops    |    | no back-pressure  |   | FCS off     |
 | 1st byte  |   | whole frames   |    +----------------+--+   +-------------+
 +-----------+   +----------------+                     |
                                                        |
        both FIFOs are axis_fifo_async.vhd: Gray-coded pointers cross the border
```

The signals `eth_*` pass from `main.vhd` through the ports of `mega65.vhd`
and the board's top file to `main_eth_*` of `framework.vhd`. All of them run
on the core clock; the crossing into `eth_clk` happens inside
`eth_wrapper.vhd`.

**Transmit.** `rrnet.vhd` starts a frame only when the C64 has written all of
it, and then puts one byte per tick into the TX FIFO as long as the FIFO
takes it. At 100 Mbit/s the MAC needs a new byte every 4 ticks of `eth_clk`,
12.5 MB/s. It must get each byte in time: if the FIFO runs empty in the middle
of a frame, `eth_rmii.vhd` aborts the frame. The core clock is more than twice
as fast as this byte rate, and the whole frame is ready in the PacketPage, so
this cannot happen. It also shows why the model must not start sending while
the C64 is still writing: the C64 delivers a byte every few microseconds, and
the MAC would abort the frame. `eth_rmii.vhd` sends the preamble (7 x `$55`),
the start byte `$D5`, the frame, the FCS, and then keeps the line quiet for
the gap between frames (12 byte times).

**Receive.** `eth_rmii.vhd` collects 2 bits per clock into bytes, checks the
CRC and strips the 4 FCS bytes; with the last byte it reports whether the
frame was good (`rx_ok_o`). An RMII PHY such as the KSZ8081 may toggle
CRS_DV at the end of a frame, so the MAC sees the end of the carrier only after
two samples in a row without it. The wire cannot be told to wait, so the RX FIFO
has no back-pressure: the core side takes every byte at once. Behind it,
`axis_dropper.vhd` stores complete frames, 4 kB in all
(`ETH_FIFO_ADDR_BITS` in `globals.vhd`). It drops a frame as a whole if its
CRC is bad or if the buffer runs full while it comes in, and counts it
(`core_rx_cnt_drop_o`). Only complete frames come out of it. The model takes
them one at a time; while the C64 still reads the previous frame, the model
holds `eth_rx_ready_o` low and the frames pile up in the 4 kB. A 1 MHz 6510
needs milliseconds to copy a frame, so on a busy network the 4 kB fill up and
frames are dropped. A real CS8900A does the same, and the network software is
made for it.

**PHY.** `eth_wrapper.vhd` holds the PHY in reset for 25 ms after power-up
and after every reset of the whole framework (a reset of the C64 does not
reach it), drives its 50 MHz clock through an `ODDR`, and registers the
input pins in the I/O blocks (`set_property IOB TRUE` in `M2M/common.xdc`).
We do not use MDIO: the PHY negotiates the link by itself.

**FIFOs.** `axis_fifo_async.vhd` is our own FIFO and not the
`XPM_FIFO_ASYNC` of Xilinx, because the XPM sets a false path on its Gray
pointers, which allows any skew between their bits. `M2M/common.xdc` bounds
that path with `set_max_delay` instead.

CAUTION: `M2M/common.xdc` names `eth_wrapper_inst`, its two FIFO instances
`axis_fifo_async_tx_inst` and `axis_fifo_async_rx_inst` and the input
registers `eth_rxd`, `eth_rxdv` and `eth_rxer` by their full path. If you
rename one of them, its constraint silently matches nothing.

## What is not modeled

The model does what the drivers use. Here is what a real CS8900A does and
ours does not:

| Real chip | Model | Why software does not notice |
|---|---|---|
| Receive filter after RxCTL: own address, broadcast, multicast with hash filter, promiscuous mode | first byte of the destination address only; RxCTL is stored and ignored | the IP stack on the C64 checks every frame again |
| LineCTL switches transmitter and receiver on and off | both are always on | the drivers switch them on during init and never off |
| TxCMD: start after 5, 381, 1021 bytes or after the whole frame; switch off the FCS or the padding | always after the whole frame, always with FCS and padding | the drivers send `$00C9`: whole frame, FCS, padding |
| RxStatus and RxEvent with the type of the frame (broadcast, own address, ...) | only RxOK | the drivers test a mask that RxOK alone satisfies |
| 10 Mbit/s half duplex, collisions | 100 Mbit/s full duplex | software only sees frames |
| MK3: in clockport mode `$DE0C`-`$DE0F` read the end of the MAC address stored in the card, plus two check bytes | they read the last written TxCMD and TxLength | the check fails, and the drivers take the MAC address that the MK3 ROM put into the chip, or their own |

## The menu settings

The section "RR-Net" of the submenu "Advanced Settings" has four lines.
`mega65.vhd` turns them into bits 3 and 2 of `c64_exp_port_mode` (the radio
group `R_MENU_RRNET`); `main.vhd` reads them as `R_SIM_RRNET`:

| Menu line | Bits 3-2 | CS8900A model | ROM at `$8000` |
|---|---|---|---|
| Off | `00` | held in reset, `$DE02`-`$DE0F` are free | none |
| On: MK2 | `01` | on | none |
| On: MK3 & Std ROM | `10` | on | the ROM in the bitstream, `CORE/rn-mk3.bin` |
| On: MK3 & Custom ROM | `11` | on | `/c64/rn-mk3.bin` from the SD card |

`mega65.vhd` looks only at the bits of the three "On" lines; Off means that
none of them is set. The bit of the Off line (`C_MENU_RRNET_OFF`) is used only
by the firmware, for its warning windows.

The MK3 ROM is 8 kB at `$8000`-`$9FFF`, like an 8K cartridge. While it is
visible (`rrnet_mk3_enabled`), `main.vhd` pulls `/EXROM` low and holds `/GAME`
high for the core, and `cpu_data_in_proc` answers reads of the ROML area from
the ROM. The CPU switches the ROM with writes to two addresses, as on the
real MK3:

```
 write any value to $DE80  ->  ROM visible
 write any value to $DE88  ->  ROM hidden, $8000-$9FFF is RAM again
 reset of the C64          ->  ROM visible
```

After a reset the Kernal finds the signature "CBM80" at `$8004` of the ROM
and starts it. What happens then is up to the ROM. The ROM of the MK3 sets up
the MAC address of the card, contains the CodeNet server for WarpCopy64, and
switches itself off with a write to `$DE88`. After a hard reset (long press
of the reset button) `cpu_data_in_proc` hides the signature, as it does for
every cartridge ([Clocks and resets](clocks-and-resets.md)): BASIC starts,
and the ROM stays visible at `$8000` until a program writes to `$DE88`.

The standard ROM (`CORE/rn-mk3.bin`, loaded into the bitstream from
`CORE/rn-mk3.bin.hex`) is read only. The custom ROM is a block RAM that the
Shell fills at the start of the core with `/c64/rn-mk3.bin`, if the file is
on the SD card (QNICE device `C_DEV_C64_RRNET_MK3`, `0x010B`; one of the
optional files of `C_CRTROMS_AUTO` in `globals.vhd`, like the JiffyDOS ROMs).
The C64 cannot write it. Without the file the custom ROM stays all zeros:
the C64 starts BASIC, and `$8000`-`$9FFF` read zeros until a program writes
to `$DE88`.

Every change in this section resets the C64 (`OSM_SEL_POST` in
`CORE/m2m-rom/m2m-rom.asm`). Before RR-Net is switched on, a warning window
explains that it occupies addresses that many cartridges use
([The on-screen menu](menu.md)). The CS8900A model itself is reset only while
the setting is Off, and then only its registers: the PacketPage RAM keeps its
content. A reset of the C64 does not touch the model; the drivers initialize
it themselves.

## Next to other cartridges

The RR-Net takes `$DE02` to `$DE0F` and, with the MK3 ROM visible, the ROML
area and the `/EXROM` line. With the MK3 settings, writes to `$DE80` and
`$DE88` switch the ROM, also when a cartridge uses these addresses.
Everything else stays with the rest of the Expansion Port.

**Hardware cartridge** ("Use hardware slot"). The cartridge still sees every
access: `/IO1` goes out for `$DE02`-`$DE0F` as for every other `$DExx`
access, and writes reach the cartridge and the model alike. On a read the C64
gets the byte of the model. While the MK3 ROM is visible, the C64 runs in 8K
mode whatever the cartridge does with `/GAME` and `/EXROM`, and the ROM wins
over the cartridge's ROML. So a cartridge with registers in `$DE02`-`$DE0F`
will fail, and a cartridge with ROM at `$8000` is hidden until the MK3 ROM is
switched off.

**Simulated cartridge** (`.crt`). Same picture: in the window the read data
comes from the model (`core_io_rom` is forced to `'0'`), writes go to both.
An EasyFlash, for example, has its control register at `$DE02`. The MK3 ROM
comes before the simulated cartridge in `cpu_data_in_proc`.

**Simulated REU.** No conflict: it uses `$DF00`-`$DF1F`.

**Second SID at `$DE00`.** It shares the window. Writes reach both, reads in
`$DE02`-`$DE0F` return the byte of the RR-Net. The warning window of the SID
setting warns about it.

**Turbo modes.** The registers are I/O, so they always run at 1 MHz
([Turbo modes](turbo.md)). The MK3 ROM counts as cartridge ROM: with "Use
hardware slot" it runs at 1 MHz and its `/ROML` reaches the port, with a
simulated cartridge it runs at turbo speed.

## Where to find it in the code

| What | Where |
|---|---|
| The model of the CS8900A | `CORE/vhdl/rrnet.vhd`: `fsm_proc` (CPU side), `tx_proc`, `rx_proc`, `get_packet_page_init` |
| Window `$DE02`-`$DE0F` | `main.vhd`, `handle_cores_expansion_port_signals_proc`; instance `rrnet_inst` |
| MK3 ROM | `main.vhd`: `rrnet_mk3_enabled_proc`, `mk3_rom_standard_inst`, `mk3_rom_custom_inst`, the MK3 branches of `cpu_data_in_proc` |
| Mode bits | `main.vhd`: `R_SIM_RRNET`, `C_SIM_RRNET_*`; `mega65.vhd`: `R_MENU_RRNET`, `c64_exp_port_mode` |
| Custom ROM from the SD card | `globals.vhd`: `C_DEV_C64_RRNET_MK3`, `RRNET_MK3`, `C_CRTROMS_AUTO`; `mega65.vhd`: device decoder, `qnice_rrnetmk3_*` |
| Menu, reset, warning | `config.vhd` (section "RR-Net", `OPTM_G_SIM_RRNET`), `m2m-rom.asm` (`OSM_SEL_POST`), `warnings_c64.asm` (`WRN_RRNET`) |
| Frame path, PHY | `M2M/vhdl/controllers/ethernet/eth_wrapper.vhd`, `eth_rmii.vhd`; `M2M/vhdl/axis_fifo_async.vhd`, `axis_dropper.vhd`; instance `eth_wrapper_inst` in `framework.vhd` |
| Timing constraints | `M2M/common.xdc` (Ethernet section) |

The header of `rrnet.vhd` has a link to the datasheet of the CS8900A. Its
section 4.10 describes the I/O mode that the model implements.

## How to test a change

All benches run with GHDL: `make` in their folder. `tb_rrnet_v2`,
`tb_rrnet_probe` and `tb_rrnet_chain` stop with an assertion failure when a
check fails. `tb_rrnet` reports as described below, and the two
`tb_wrapper_*` benches run with `--assert-level=none`: read their output, a
failure prints `CORRUPT FRAME` or `ERROR`.

| Bench | What it does |
|---|---|
| `CORE/vhdl/test/tb_rrnet` | a 65C02 runs the real driver `cs8900a.asm` and a test program (`rrnet.asm`) against the model, with a loopback FIFO: reset values, init, one frame out and back, two frames out and only the first one back. Needs the clone `MJoergen/65c02` next to the repository and `ca65`/`ld65` of cc65; takes seconds. Pass: "Test finished" (the program ends in its endless loop); fail: "Invalid instruction" (the program hit the illegal opcode of a failed check) |
| `CORE/vhdl/test/tb_rrnet_v2` | the model alone, driven like the driver: filter matrix, oversized frames, Skip_1, autoincrement reads, oversized TxLength, TxCMD through the PacketPage, reset values |
| `CORE/vhdl/test/tb_rrnet_probe` | the model with the Ethernet side wired as in `eth_wrapper.vhd` (level ready, back-pressure), the access sequences of `send` and `poll` |
| `CORE/vhdl/test/tb_rrnet_chain` | model, both async FIFOs and `eth_rmii.vhd` on the real clocks, wire looped back: frames of 60 to 1514 bytes go out and come back |
| `CORE/vhdl/test/tb_wrapper_rrnet` | model plus the real `eth_wrapper.vhd`, looped back; the C64 does not read while several frames arrive, the 4 kB overrun, frame boundaries must survive |
| `CORE/vhdl/test/tb_wrapper_overrun` | `eth_wrapper.vhd` alone under the same overrun |
| `M2M/vhdl/controllers/ethernet/tb_eth_rmii` | the MAC in loopback, with a PHY model that toggles CRS_DV at the end of a frame as the KSZ8081 does |

A change of the window or of the MK3 logic in `main.vhd` is also seen by the
benches of the Expansion Port, which cut processes out of `main.vhd` and tie
the RR-Net signals to defaults ([Testing without hardware](testing.md)).

On the hardware, climb this ladder: the driver finds the card (EISA number);
DHCP gets an address (frames in both directions); ping; WarpCopy64 reads a
disk; the Contiki browser fetches a page. With the MK3 settings, check that
the ROM starts after a reset and hides itself.

## Known limits

* Software that needs multicast or promiscuous mode does not work: multicast
  frames (first byte `$01`, `$33`, ...) never pass the one-byte filter.
* `eth_rmii.vhd` handles a 100 Mbit/s link only (one byte = four clocks of
  50 MHz). The PHY negotiates by itself, so the network has to offer
  100 Mbit/s.
* The count of dropped frames (`eth_rx_cnt_drop_i`) goes into the model but
  is not visible to the C64.
* A driver must not start a transmission while it still reads a received frame
  through `$DE08`/`$DE09`: while the frame goes out, port B belongs to the
  transmitter, and the reads return bytes of the frame being sent. In
  simulation `rrnet.vhd` warns about this, and it stops with a failure when the
  CPU writes frame data while a frame is being sent.
