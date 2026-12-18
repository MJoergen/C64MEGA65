# ModelSim script of the REU bench: reu.v (Verilog) with reu_mapper.vhd, avm_cache.vhd and a memory with
# pauses. Start it with "vsim -do vsim.do" in this folder; wave.do sets up the waves.
#
# done by MJoergen in 2023 - 2026 and licensed under GPL v3

transcript file transcript.log
transcript on
onerror {resume}

# Synthesis files
vcom -2008 \
   ../../../../M2M/vhdl/memory/avm_cache.vhd \
   ../../../../M2M/vhdl/controllers/hyperram/hyperram_errata.vhd \
   ../../reu_mapper.vhd

vlog -sv \
   ../../../C64_MiSTerMEGA65/rtl/reu.v

# Simulation files
vcom -2008 \
   ../../../../M2M/vhdl/memory/avm_memory.vhd \
   ../../../../M2M/vhdl/memory/avm_pause.vhd \
   ../../../../M2M/vhdl/memory/avm_memory_pause.vhd \
   tb_reu.vhd

vlog \
   /opt/Xilinx/Vivado/2021.2/data/verilog/src/glbl.v

# Run simulation
vsim -voptargs=+acc -t ps tb_reu glbl

do wave.do
run 60us

