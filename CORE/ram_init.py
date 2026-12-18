#! /usr/bin/env python

#
# Generate the initial (power-on) value of all 64 kB RAM cells.
#
# We cannot clear all RAM cells: the game Q-Bert fails then (GitHub issue #125).
# See discussion here : https://csdb.dk/forums/?roomid=11&topicid=116800&showallposts=1
#
# The actual pattern chosen here is the default pattern from VICE.
#
# Running this script (over)writes the file ram_init.hex, which is used in
# CORE/vhdl/mega65.vhd
#
# done by MJoergen in 2026 and licensed under GPL v3
#

def write_pattern(f, b, l):
    assert l % len(b) == 0
    for i in range(0, l, len(b)):
        for bb in b:
            f.write("%0.2X\n" % bb)

ram_file = open("ram_init.hex", "w")
write_pattern(ram_file, [0x00, 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00], 0x4000)
write_pattern(ram_file, [0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xFF], 0x4000)
write_pattern(ram_file, [0x00, 0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0x00, 0x00], 0x4000)
write_pattern(ram_file, [0xFF, 0xFF, 0x00, 0x00, 0x00, 0x00, 0xFF, 0xFF], 0x4000)
ram_file.close()


