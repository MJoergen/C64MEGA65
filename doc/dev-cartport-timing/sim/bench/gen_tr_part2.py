# part 2 of gen_tr.py (exec'd from there): package, programs, RAM image, ROM files, benches
# ------------------------------------------------------------------------------------------------
# 3. patterns, CPU programs, RAM image
# ------------------------------------------------------------------------------------------------
PAT = [0x00, 0xFF, 0x55, 0xAA, 0xFE, 0xFD, 0xFB, 0xF7, 0xEF, 0xDF, 0xBF, 0x7F, 0x33, 0xCC, 0x0F, 0xF0]


def rom(a):
    i = a & 0x1FFF
    return PAT[(i + i // 16) % 16]


def io1_init(i): return PAT[(i * 5 + 2) % 16]
def io2_init(i): return PAT[(i * 7 + 9) % 16]
def wval(i, io2): return PAT[(i * 3 + 5 + (8 if io2 else 0)) % 16]
def dmaw(xi, cnt): return PAT[(cnt + cnt // 16 + xi * 5) % 16]


def ram_init(a):
    return PAT[(a + (a >> 4) + (a >> 8)) % 16]


RAM0 = bytearray(ram_init(a) for a in range(65536))
RAM0[0x0002] = 0x5A
IDLE = 0x0002

# test numbers
#  1  TR: 8K cartridge, CPU reads ROML, IO1/IO2 reads and writes, RAM
#  2  TR: Ultimax, CPU loop from ROMH, VIC fetches from ROMH (display on, screen and charset in ROMH, sprites)
#  3  TR: Ultimax, CPU from RAM, the same VIC set-up
#  4  TR: DMA transfers, display off
#  5  TR: DMA transfers, display on with badlines and sprites (BA stalls)
# 11  probe: 8K cartridge program;  12 probe: Ultimax program;  13 probe: DMA (scripted by the bench)
VIC_OFF = [(0x11, 0x0B), (0x15, 0x00), (0x18, 0x14), (0x20, 0x0E), (0x21, 0x06)]
VIC_ULTI = [(2 * n, (40 + 30 * n) & 0xFF) for n in range(8)] + [(2 * n + 1, 60 + 18 * n) for n in range(8)] + \
    [(0x10, 0x00), (0x11, 0x1B), (0x16, 0x08), (0x18, 0xFC), (0x15, 0xFF), (0x17, 0x00), (0x1D, 0x00), (0x1C, 0x00),
     (0x20, 0x0E), (0x21, 0x06)]
VIC_DMA5 = [(2 * n, (40 + 30 * n) & 0xFF) for n in range(8)] + [(2 * n + 1, 60 + 18 * n) for n in range(8)] + \
    [(0x10, 0x00), (0x11, 0x1B), (0x16, 0x08), (0x18, 0x14), (0x15, 0xFF), (0x17, 0x03), (0x1D, 0x30), (0x1C, 0x0F),
     (0x20, 0x0E), (0x21, 0x06)]
VIC_PROBE13 = [(0x11, 0x1B), (0x15, 0x00), (0x18, 0x14)]

N_XFERS = 5
XFERS = [  # (read?, c64 start, length)
    (False, 0xC000, 1024),
    (True, 0xC000, 1024),
    (True, 0x4000, 256),
    (False, 0xC800, 256),
    (True, 0xC800, 256),
]


class Prog:
    def __init__(self):
        self.ops = []
        self.ram = bytearray(RAM0)
        self.io1 = [io1_init(i) for i in range(256)]
        self.io2 = [io2_init(i) for i in range(256)]
        self.mode = 'none'   # 8k | ulti | none

    def r(self, a, chk=True):
        if self.mode == '8k' and 0x8000 <= a <= 0x9FFF:
            e = rom(a)
        elif self.mode == 'ulti' and a >= 0xE000:
            e = rom(a)
        elif 0xDE00 <= a <= 0xDEFF:
            e = self.io1[a & 0xFF]
        elif 0xDF00 <= a <= 0xDFFF:
            e = self.io2[a & 0xFF]
        elif a < 0x1000 or (self.mode != 'ulti' and (a < 0x8000 or 0xC000 <= a < 0xD000)):
            e = self.ram[a]
        else:
            e, chk = 0, False
        self.ops.append((a, e, 0, 1 if chk else 0))

    def w(self, a, d):
        if 0xDE00 <= a <= 0xDEFF:
            self.io1[a & 0xFF] = d
        elif 0xDF00 <= a <= 0xDFFF:
            self.io2[a & 0xFF] = d
        elif 0xD000 <= a <= 0xDDFF:
            pass
        elif self.mode == 'ulti' and (a >= 0xE000 or 0x8000 <= a <= 0x9FFF):
            pass
        else:
            self.ram[a] = d
        self.ops.append((a, d, 1, 0))

    def vic(self, regs):
        for r, v in regs:
            self.w(0xD000 + r, v)


progs = {}


def mk(test):
    p = Prog()
    loop = None
    if test == 1:
        p.mode = '8k'
        for _ in range(4): p.r(IDLE)
        p.vic(VIC_OFF)
        for _ in range(4): p.r(IDLE)
        loop = len(p.ops)
        for i in range(32): p.r(0x8000 + i)
        for i in range(16): p.r(0x9F00 + 17 * i)
        for i in range(16): p.r(0xDE00 + i)
        for i in range(16): p.w(0xDE20 + i, wval(0x20 + i, False))
        for i in range(16): p.r(0xDE20 + i)
        for i in range(16): p.r(0xDF00 + i)
        for i in range(16): p.w(0xDF20 + i, wval(0x20 + i, True))
        for i in range(16): p.r(0xDF20 + i)
        for i in range(16): p.w(0x0400 + i, PAT[i])
        for i in range(16): p.r(0x0400 + i)
        for i in range(8): p.w(0xFF00 + i, PAT[15 - i])
    elif test in (2, 3):
        p.mode = 'ulti'
        for _ in range(4): p.r(IDLE)
        p.vic(VIC_ULTI)
        for j in range(32): p.w(0x0200 + j, PAT[j % 16])   # the loop rewrites the same values: reads are loop-invariant
        loop = len(p.ops)
        for i in range(160):
            if test == 2:
                p.r(0xE000 + ((i * 3) % 0x2000))   # opcode/operand fetches from ROMH
            else:
                p.r(0x0300 + i)
            if i % 5 == 4: p.w(0x0200 + (i % 32), PAT[(i % 32) % 16])
            if i % 7 == 6: p.r(0x0200 + ((i - 2) % 32))
    elif test in (4, 5):
        p.mode = 'none'
        for _ in range(4): p.r(IDLE)
        p.vic(VIC_OFF if test == 4 else VIC_DMA5)
        for _ in range((2750 if test == 5 else 200) - len(p.ops)): p.r(IDLE)
        for x in range(N_XFERS):
            p.w(0xDF01, x)
            for _ in range(8): p.r(IDLE)
        loop = len(p.ops)
        p.r(IDLE)
    elif test == 11:
        p.mode = '8k'
        for _ in range(4): p.r(IDLE, False)
        p.vic(VIC_OFF)
        for _ in range(4): p.r(IDLE, False)
        loop = len(p.ops)
        for a, d, we in ((0x8000, 0, 0), (IDLE, 0, 0), (0xDE00, 0, 0), (IDLE, 0, 0), (0xDF00, 0, 0), (IDLE, 0, 0),
                         (0xDE00, 0x5A, 1), (IDLE, 0, 0), (0xDF00, 0xA5, 1), (IDLE, 0, 0), (0x0400, 0x3C, 1), (IDLE, 0, 0),
                         (0xFF00, 0xC3, 1), (IDLE, 0, 0), (0x8000, 0x99, 1), (IDLE, 0, 0), (IDLE, 0, 0), (IDLE, 0, 0)):
            if we: p.w(a, d)
            else: p.r(a, False)
    elif test == 12:
        p.mode = 'ulti'
        for _ in range(4): p.r(IDLE, False)
        p.vic(VIC_ULTI)
        loop = len(p.ops)
        for a, d, we in ((0xE000, 0, 0), (IDLE, 0, 0), (0x8000, 0x66, 1), (IDLE, 0, 0), (0xE000, 0x77, 1), (IDLE, 0, 0),
                         (0xE001, 0, 0), (IDLE, 0, 0)):
            if we: p.w(a, d)
            else: p.r(a, False)
    elif test == 13:
        for _ in range(4): p.r(IDLE, False)
        p.vic(VIC_PROBE13)
        loop = len(p.ops)
        p.r(IDLE, False)
    return p, loop


ALL, START, LOOPI, END = [], {}, {}, {}
for t in (1, 2, 3, 4, 5, 11, 12, 13):
    p, loop = mk(t)
    START[t] = len(ALL)
    LOOPI[t] = START[t] + loop
    ALL += p.ops
    END[t] = len(ALL) - 1
    progs[t] = p


def arr(d):
    return "(" + ", ".join(str(d.get(i, 0)) for i in range(16)) + ")"


PROG = ",\n".join(f'    (x"{a:04X}", x"{d:02X}", \'{w}\', \'{c}\')' for a, d, w, c in ALL)
XF = ",\n".join(f"    ({'true' if r else 'false'}, 16#{a:04X}#, {n})" for r, a, n in XFERS)
PATS = ", ".join(f'x"{v:02X}"' for v in PAT)

PKG = '''library ieee;
  use ieee.std_logic_1164.all;
  use ieee.numeric_std.all;

-- generated by gen_tr.py
package tb_tr_pkg is
  type t_tb_cpu_op is record
    addr : unsigned(15 downto 0);
    data : unsigned(7 downto 0);   -- write data, or expected read data
    we   : std_logic;
    chk  : std_logic;              -- '1': check the latched read data
  end record;
  type t_tb_cpu_prog is array (natural range <>) of t_tb_cpu_op;
  constant C_TB_CPU_PROG : t_tb_cpu_prog := (
@PROG@);
  type t_nat16 is array (0 to 15) of natural;
  constant C_TB_START : t_nat16 := @START@;
  constant C_TB_LOOP  : t_nat16 := @LOOP@;
  constant C_TB_END   : t_nat16 := @END@;

  type t_pat is array (0 to 15) of unsigned(7 downto 0);
  constant C_PAT : t_pat := (@PATS@);
  type t_xfer is record
    rd   : boolean;
    addr : natural;
    len  : natural;
  end record;
  type t_xfers is array (natural range <>) of t_xfer;
  constant C_XFERS : t_xfers := (
@XF@);

  function rom(a : unsigned(15 downto 0)) return unsigned;
  function io1_init(i : natural) return unsigned;
  function io2_init(i : natural) return unsigned;
  function wval(i : natural; io2 : boolean) return unsigned;
  function dmaw(xi, cnt : natural) return unsigned;

  signal tb_test : natural := 0;
  -- read-only probes, assigned inside fpga64_sid_iec_tb.vhd
  signal tb_p_aec, tb_p_cpuHasBus, tb_p_phi0, tb_p_enaVic, tb_p_enaCpu, tb_p_dma_active, tb_p_baLoc, tb_p_reset : std_logic;
  signal tb_p_vicAddr    : unsigned(15 downto 0);
  signal tb_p_vicDi      : unsigned(7 downto 0);
  signal tb_p_cpuDi      : unsigned(7 downto 0);
  signal tb_p_cycle      : natural;
  signal tb_p_debugX     : unsigned(9 downto 0);
  signal tb_p_debugY     : unsigned(8 downto 0);
  -- CPU stub latch report
  signal tb_p_cpu_lat_v, tb_p_cpu_lat_c : std_logic := '0';
  signal tb_p_cpu_lat, tb_p_cpu_lat_e : unsigned(7 downto 0) := x"00";
  signal tb_p_cpu_lat_a : unsigned(15 downto 0) := x"0000";
  signal tb_p_cpu_ops : natural := 0;

  type t_tb_mem is protected
    procedure set(a : natural; v : unsigned(7 downto 0));
    impure function get(a : natural) return unsigned;
  end protected;
end package;

package body tb_tr_pkg is
  function rom(a : unsigned(15 downto 0)) return unsigned is
    variable i : natural;
  begin
    i := to_integer(a(12 downto 0));
    return C_PAT((i + i / 16) mod 16);
  end;
  function io1_init(i : natural) return unsigned is begin return C_PAT((i * 5 + 2) mod 16); end;
  function io2_init(i : natural) return unsigned is begin return C_PAT((i * 7 + 9) mod 16); end;
  function wval(i : natural; io2 : boolean) return unsigned is
  begin
    if io2 then return C_PAT((i * 3 + 13) mod 16); else return C_PAT((i * 3 + 5) mod 16); end if;
  end;
  function dmaw(xi, cnt : natural) return unsigned is begin return C_PAT((cnt + cnt / 16 + xi * 5) mod 16); end;
  type t_tb_mem is protected body
    type t_arr is array (0 to 65535) of unsigned(7 downto 0);
    variable m : t_arr := (others => x"00");
    procedure set(a : natural; v : unsigned(7 downto 0)) is begin m(a) := v; end;
    impure function get(a : natural) return unsigned is begin return m(a); end;
  end protected body;
end package body;
'''.replace("@PROG@", PROG).replace("@START@", arr(START)).replace("@LOOP@", arr(LOOPI)).replace("@END@", arr(END)) \
   .replace("@PATS@", PATS).replace("@XF@", XF)
open(os.path.join(out, "tb_tr_pkg.vhd"), "w").write(PKG)
open(os.path.join(out, "ram.hex"), "w").write("".join(f"{b:02X}\n" for b in RAM0))
os.makedirs(os.path.join(out, "roms"), exist_ok=True)
for name, size in (("chargen", 4096), ("chargenj", 4096), ("std_C64GS", 16384), ("std_C64", 16384), ("jap_C64", 16384)):
    open(os.path.join(out, "roms", name + ".mif.hex"), "w").write("".join(f"{(i * 11 + 5) & 0xFF:02X}\n" for i in range(size)))

NET = '''library ieee;
  use ieee.std_logic_1164.all;

-- one Expansion Port line: FPGA driver (value and enable as they arrive at the pin), cartridge driver,
-- contention ('X' when both drive different levels) and the memory of an undriven line: it keeps its
-- last level for MEM ns, then the pull-up wins ('1'); MEM < 0: forever.
entity tb_net is
  generic (MEM : integer := 90);
  port (fv, foe, tv, toe : in std_logic; pin : out std_logic := '1'; cf : out std_logic := '0');
end entity;

architecture sim of tb_net is
begin
  process (fv, foe, tv, toe)
    variable last     : std_logic := '1';
    variable floating : boolean := false;
  begin
    if foe = '1' and toe = '1' then
      floating := false;
      if fv /= tv then
        pin <= transport 'X'; last := 'X'; cf <= '1';
      else
        pin <= transport fv; last := fv; cf <= '0';
      end if;
    elsif foe = '1' then
      floating := false; pin <= transport fv; last := fv; cf <= '0';
    elsif toe = '1' then
      floating := false; pin <= transport tv; last := tv; cf <= '0';
    else
      cf <= '0';
      if not floating then
        floating := true;
        if last = '1' or MEM < 0 then
          pin <= transport last;
        elsif MEM = 0 then
          pin <= transport '1';
        else
          pin <= transport last, '1' after MEM * 1 ns;
        end if;
      end if;
    end if;
  end process;
end architecture;
'''
open(os.path.join(out, "tb_net.vhd"), "w").write(NET)

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen_tr_tb.py")).read())
