# Bank cache bench for simulated cartridges (issue #255)

Two benches for the block RAM bank cache of simulated cartridges (`.crt`). How the cache works and why it has 32 slots per half: `doc/developers/simulated-cartridges.md`, sections "The bank cache" and "Cache misses and raster effects".

## How to run

```
CORE/vhdl/test/tb_crt_cacher/run.sh [--keep]
```

Ends with `RESULT: PASS` (exit status 0) or `RESULT: FAIL ...`, with one result line per simulation before. `--keep` keeps the build directory and prints its path. Needs GHDL (`/usr/local/bin/ghdl` or `GHDL`) and python3. `JOBS` (default 2) sets the number of parallel simulations. About 4 minutes.

## The cacher bench (`tb_crt_cacher.vhd`)

The real `crt_cacher.vhd` with the cache size that `sw_cartridge_wrapper.vhd` ships (`C_CACHE_SIZE`, read from the file by `run.sh`) and with size 3 (8 slots). Its Avalon master talks to the real HyperRAM controller state machine (`hyperram_ctrl.vhd`), so every bank load is the same 32 bursts of 128 words as in the core. A small model stands in for the HyperRAM chip; every word it returns is a function of its address, so the bench knows what each slot must hold. The two cache RAMs are modeled with the addressing of `sw_cartridge_wrapper.vhd`.

For a random sequence of bank selections (a set of frequent banks mixed with others) the bench checks after every selection:

* `bank_wait_o` is high exactly when the reference model predicts a miss (round-robin, `2**G_CACHE_SIZE` slots per half, the start bank in slot 0);
* all 4096 words of the selected ROML slot and of the selected ROMH slot are the words of the selected bank.

| Simulation | Cache size | Bank selection |
|---|---|---|
| `ship_easyflash_seed1`, `ship_easyflash_seed2` | as shipped | ROML and ROMH together (EasyFlash), 64 banks, 300 selections |
| `ship_independent_seed3` | as shipped | ROML and ROMH independently, 64 banks, 300 selections |
| `ship_40banks_seed4` | as shipped | EasyFlash, 40 banks, 1500 selections (many hits) |
| `size3_easyflash_seed5`, `size3_independent_seed6` | 3 | as above |
| `mut_pointer` | 3 | mutant: the round-robin pointer of the ROML cache never advances, must fail |
| `mut_tag` | 3 | mutant: a ROMH miss does not write its tag, must fail |

The result lines also show the length of a miss that loads both halves (`full_miss_clocks`, in clocks of the 100 MHz HyperRAM clock): about 8960 clocks, 88 PHI2 cycles of a PAL C64.

## The wrapper bench (`tb_wrapper_elab.vhd`)

The slot addresses, their clock domain crossing and the address width of the two cache RAMs in `sw_cartridge_wrapper.vhd` all derive from `C_CACHE_SIZE`. The bench elaborates the real wrapper with all its parts and runs it for 5 us with idle inputs: a width that does not fit shows as an elaboration or bound error. Only `avm_fifo` is replaced by `avm_fifo_stand_in.vhd`, because the real one needs the Xilinx xpm library. The simulation needs `--max-stack-alloc=0`: `tdp_ram` builds the initial value of a cache RAM in one local variable.

## Not covered

The arbiters between the cacher and the HyperRAM controller, the real HyperRAM chip, the sharing of the HyperRAM with the HDMI scaler on R3 (a miss takes about 100 to 115 PHI2 cycles there), the C64 core.
