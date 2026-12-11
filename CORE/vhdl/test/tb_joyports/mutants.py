#!/usr/bin/env python3
# --------------------------------------------------------------------------------------------------
# Bi-directional joystick ports (GitHub issue #98): the mutants of the simulation benches, used by
# run.sh
#
#   mutants.py list <part>               name|kind|file|unit|bench arguments for the mutants of a part
#                                        (cond, keyb, chain or all); kind is "mutant" (must be rejected),
#                                        "survivor" (an equivalent mutant, reported, not judged) or
#                                        "starved" (no change of the source, a run too short for the
#                                        coverage requirements: must fail)
#   mutants.py make <name> <src> <dst>   copy src to dst with the text of the mutant replaced; every old
#                                        text must occur exactly once, else the mutant fails to build
#                                        (and run.sh reports that as a failure)
#
# Each mutant is one or more exact text replacements in M2M/vhdl/debouncer.vhd or
# CORE/vhdl/keyboard.vhd and names the bench run that has to reject it. The mutants of the wiring
# (framework.vhd, the board files, main.vhd, mega65.vhd) are in wiring.py.
#
# done by sy2002 in 2026 and licensed under GPL v3
# --------------------------------------------------------------------------------------------------

import sys

TC, TK, TCH = "tb_cond", "tb_keyboard", "tb_chain"
OUT = "-gG_PART=outputs"
INP = "-gG_PART=inputs"
EDG = "-gG_PART=edges"
ECHO = "-gG_PART=echo"
POW = "-gG_PART=powerup -gG_SEED=1"
IDT = "-gG_PART=identity -gG_FREQ=3152778"
KG = "-gG_PART=guard"
KI = "-gG_PART=ident"

# lines of debouncer.vhd
PORTS = """   c64_pull_n(4 downto 0) <= c64_pull_1_n_i when flip_joys_i = '0' else c64_pull_2_n_i;
   c64_pull_n(9 downto 5) <= c64_pull_2_n_i when flip_joys_i = '0' else c64_pull_1_n_i;
   port_on(0)             <= joy_1_on       when flip_joys_i = '0' else joy_2_on;
   port_on(1)             <= joy_2_on       when flip_joys_i = '0' else joy_1_on;"""
PORTS_FIXED = """   c64_pull_n(4 downto 0) <= c64_pull_1_n_i;
   c64_pull_n(9 downto 5) <= c64_pull_2_n_i;
   port_on(0)             <= joy_1_on;
   port_on(1)             <= joy_2_on;"""
IF0 = "         if reset_n = '1' and amiga_i(0) = '0' and port_on(0) = '1' then"
IF1 = "         if reset_n = '1' and amiga_i(1) = '0' and port_on(1) = '1' then"
PULL0 = "            pull_n(4 downto 0) <= c64_pull_n(4 downto 0);"
MASK = "      masked(i) <= '1' when pull_n(i) = '0' or guard_cnt(i) /= 0 else '0';"
LOAD = "               guard_cnt(i) <= G_GUARD;"
HELD = "            if masked(i) = '0' then\n               held_n(i) <= live_n(i);"
CNT_IF = "            if pull_n(i) = '0' then\n               guard_cnt(i) <= G_GUARD;"
F1 = "   s1_f <= j1_f or rclick(0)   when amiga_i(0) = '1' else dev_n(4);"
F2 = "   s2_f <= j2_f or rclick(1)   when amiga_i(1) = '1' else dev_n(9);"
U1 = "   s1_u <= mouse_up_n(0)       when amiga_i(0) = '1' else dev_n(0);"
SWITCH = []
for p, a, b in ((1, "1", "2"), (2, "2", "1")):
    for n, k in (("up", "u"), ("down", "d"), ("left", "l"), ("right", "r"), ("fire", "f")):
        pad = " " * (8 - len(n))
        SWITCH.append((f"         dbnce_joy{p}_{n}_n{pad}<= s{a}_{k} when flip_joys_i = '0' else s{b}_{k};",
                       f"         dbnce_joy{p}_{n}_n{pad}<= s{a}_{k};"))

# lines of keyboard.vhd
FLAG = "signal joy_out_seen  : std_logic := '0';"
SEEN = """         if cia1_pao_i(4 downto 0) = "11111" and cia1_pbo_i(4 downto 0) = "11111" then"""
# the rule before the correction of SPEC.md section 3: the outputs forced to '1' while reset_i is '1'
OLD_RULE = []
for p, port in ((1, "pbo"), (2, "pao")):
    for k, n in enumerate(("up", "down", "left", "right", "fire")):
        pad = " " * (6 - len(n))
        OLD_RULE.append((f"   joy_{p}_{n}_n_o{pad}<= cia1_{port}_i({k}) when joy_out_seen = '1' else '1';",
                         f"   joy_{p}_{n}_n_o{pad}<= cia1_{port}_i({k}) when joy_out_seen = '1' and reset_i = '0' else '1';"))

# name, file, unit, bench arguments, [(old, new), ...] [, kind]
MUTANTS = [
    # ---- outputs (item 2)
    ("out_other_port", "debouncer", TC, OUT,
     [("   c64_pull_n(4 downto 0) <= c64_pull_1_n_i when flip_joys_i = '0' else c64_pull_2_n_i;",
       "   c64_pull_n(4 downto 0) <= c64_pull_2_n_i when flip_joys_i = '0' else c64_pull_1_n_i;")]),
    ("out_other_bit", "debouncer", TC, OUT,
     [(PULL0, "            pull_n(4 downto 0) <= c64_pull_n(3 downto 0) & c64_pull_n(4);")]),
    ("switch_inputs_only", "debouncer", TC, OUT, [(PORTS, PORTS_FIXED)]),
    ("switch_inputs_only_snes", "debouncer", TCH, "-gG_PART=snes -gG_PORT=2 -gG_FLIP=1 -gG_ROUNDS=2", [(PORTS, PORTS_FIXED)]),
    ("switch_outputs_only", "debouncer", TC, INP, SWITCH),
    ("switch_outputs_only_multijoy", "debouncer", TCH, "-gG_PART=multijoy -gG_FLIP=1 -gG_ROUNDS=2", SWITCH),
    ("amiga_still_pulled", "debouncer", TC, OUT,
     [(IF0, "         if reset_n = '1' and port_on(0) = '1' then")]),
    ("off_still_pulled", "debouncer", TC, OUT,
     [(IF1, "         if reset_n = '1' and amiga_i(1) = '0' then")]),
    ("not_released_in_reset", "debouncer", TC, OUT,
     [(IF0, "         if amiga_i(0) = '0' and port_on(0) = '1' then"),
      (IF1, "         if amiga_i(1) = '0' and port_on(1) = '1' then")]),
    ("polarity_inverted", "debouncer", TC, OUT,
     [(PULL0, "            pull_n(4 downto 0) <= not c64_pull_n(4 downto 0);")]),
    ("pull_not_registered", "debouncer", TC, OUT,
     [("   sock_pull_1_n_o <= pull_n(4 downto 0);",
       "   sock_pull_1_n_o <= c64_pull_n(4 downto 0) when reset_n = '1' and amiga_i(0) = '0' and port_on(0) = '1' else \"11111\";")]),
    # ---- inputs (items 3 and 4)
    ("mask_missing", "debouncer", TC, ECHO, [(MASK, "      masked(i) <= '0';")]),
    ("mask_missing_inputs", "debouncer", TC, INP, [(MASK, "      masked(i) <= '0';")]),
    ("mask_missing_timing", "debouncer", TCH, "-gG_PART=timing", [(MASK, "      masked(i) <= '0';")]),
    ("mask_start_one_short", "debouncer", TC, EDG,
     [(MASK, "      masked(i) <= '1' when guard_cnt(i) /= 0 else '0';")]),
    ("mask_end_one_short", "debouncer", TC, EDG, [(LOAD, "               guard_cnt(i) <= G_GUARD - 1;")]),
    ("mask_end_one_short_g1", "debouncer", TC, EDG + " -gG_GUARD=1 -gG_DEFAULT=false", [(LOAD, "               guard_cnt(i) <= G_GUARD - 1;")]),
    # the value that ships: the default of G_GUARD in the entity (framework.vhd maps none)
    ("guard_default_64", "debouncer", TC, EDG,
     [("   G_GUARD            : in natural := 96", "   G_GUARD            : in natural := 64")]),
    ("guard_default_0", "debouncer", TC, EDG,
     [("   G_GUARD            : in natural := 96", "   G_GUARD            : in natural := 0")]),
    ("mask_per_socket", "debouncer", TC, INP,
     [(MASK, "      masked(i) <= '1' when pull_n(5 * (i / 5) + 4 downto 5 * (i / 5)) /= \"11111\" or guard_cnt(i) /= 0 else '0';"),
      (CNT_IF, "            if pull_n(5 * (i / 5) + 4 downto 5 * (i / 5)) /= \"11111\" then\n               guard_cnt(i) <= G_GUARD;")]),
    ("held_not_held", "debouncer", TC, EDG,
     [(HELD, "            if true then\n               held_n(i) <= live_n(i);")]),
    ("input_behind_debouncer", "debouncer", TC, INP, [(F1, F1.replace("else dev_n(4);", "else j1_f;"))]),
    ("input_behind_debouncer_filter", "debouncer", TCH, "-gG_PART=filter -gG_ROUNDS=2",
     [(F2, F2.replace("else dev_n(9);", "else j2_f;"))]),
    ("one_synchronizer_stage", "debouncer", TC, INP, [("         live_n <= pins_d;", "         live_n <= pins_n;")]),
    ("pins_in_wrong_order", "debouncer", TC, INP,
     [("joy_1_fire_n & joy_1_right_n & joy_1_left_n & joy_1_down_n & joy_1_up_n;",
       "joy_1_fire_n & joy_1_right_n & joy_1_down_n & joy_1_left_n & joy_1_up_n;")]),
    # ---- power-up (item 5)
    ("pull_initially_low", "debouncer", TC, POW,
     [("signal pull_n                 : std_logic_vector(9 downto 0) := (others => '1');",
       "signal pull_n                 : std_logic_vector(9 downto 0) := (others => '0');")]),
    ("synchronizer_initially_low", "debouncer", TC, POW,
     [("signal pins_d                 : std_logic_vector(9 downto 0) := (others => '1');",
       "signal pins_d                 : std_logic_vector(9 downto 0) := (others => '0');")]),
    ("live_initially_low", "debouncer", TC, POW,
     [("signal live_n                 : std_logic_vector(9 downto 0) := (others => '1');",
       "signal live_n                 : std_logic_vector(9 downto 0) := (others => '0');")]),
    # Equivalent: held_n is selected only while a line is masked; in the first clock cycle pull_n and
    # guard_cnt hold their initial values '1' and 0, so no line is masked and held_n takes live_n at the
    # first clock edge, before any cycle in which it could be selected. Its initial value is never seen.
    ("held_initially_low", "debouncer", TC, INP,
     [("signal held_n                 : std_logic_vector(9 downto 0) := (others => '1');",
       "signal held_n                 : std_logic_vector(9 downto 0) := (others => '0');")], "survivor"),
    # ---- Amiga mode and paddles unchanged (item 1)
    ("amiga_fire_not_debounced", "debouncer", TC, IDT, [(F1, "   s1_f <= dev_n(4) or rclick(0) when amiga_i(0) = '1' else dev_n(4);")]),
    ("amiga_up_from_the_pin", "debouncer", TC, IDT, [(U1, "   s1_u <= dev_n(0);")]),
    ("paddle_not_inverted", "debouncer", TC, IDT,
     [("         pot1_x_o <= not mouse_x(s1);", "         pot1_x_o <= mouse_x(s1);")]),
    # ---- keyboard.vhd: the guard (item 6) and the outputs
    ("kb_guard_missing", "keyboard", TCH, "-gG_PART=guard -gG_SEED=1", [(FLAG, FLAG.replace(":= '0'", ":= '1'"))]),
    ("kb_guard_missing_directed", "keyboard", TK, KG, [(FLAG, FLAG.replace(":= '0'", ":= '1'"))]),
    ("kb_reset_forces_release", "keyboard", TK, KG, OLD_RULE),
    ("kb_reset_forces_release_pins", "keyboard", TCH, "-gG_PART=guard -gG_SEED=1 -gG_KBCHECK=false", OLD_RULE),
    ("kb_guard_port_a_only", "keyboard", TK, KG,
     [(SEEN, """         if cia1_pao_i(4 downto 0) = "11111" then""")]),
    ("kb_guard_one_bit_ignored", "keyboard", TK, KG,
     [(SEEN, """         if cia1_pao_i(4 downto 0) = "11111" and cia1_pbo_i(3 downto 0) = "1111" then""")]),
    ("kb_guard_not_sticky", "keyboard", TK, KG,
     [("            joy_out_seen <= '1';\n         end if;", "            joy_out_seen <= '1';\n         else\n            joy_out_seen <= '0';\n         end if;")]),
    ("kb_output_other_port", "keyboard", TK, KG,
     [("   joy_1_up_n_o    <= cia1_pbo_i(0) when", "   joy_1_up_n_o    <= cia1_pao_i(0) when")]),
    ("kb_output_other_port_multijoy", "keyboard", TCH, "-gG_PART=multijoy -gG_ROUNDS=2",
     [("   joy_1_up_n_o    <= cia1_pbo_i(0) when", "   joy_1_up_n_o    <= cia1_pao_i(0) when")]),
    ("kb_output_other_bit", "keyboard", TK, KG,
     [("   joy_2_left_n_o  <= cia1_pao_i(2) when", "   joy_2_left_n_o  <= cia1_pao_i(3) when")]),
    ("kb_output_other_bit_snes", "keyboard", TCH, "-gG_PART=snes -gG_PORT=2 -gG_ROUNDS=2",
     [("   joy_2_left_n_o  <= cia1_pao_i(2) when", "   joy_2_left_n_o  <= cia1_pao_i(3) when")]),
    ("kb_output_polarity", "keyboard", TK, KG,
     [("   joy_2_fire_n_o  <= cia1_pao_i(4) when", "   joy_2_fire_n_o  <= not cia1_pao_i(4) when")]),
    ("kb_matrix_changed", "keyboard", TK, KI,
     [("                     joy_2_up_n_i;", "                     joy_1_up_n_i;")]),
    # ---- the model of the KERNAL in tb_chain.vhd (also rejected before the build by romcheck.py, which
    # ---- run.sh runs on the real tb_chain.vhd and on changed copies of it): the assertions of the part
    ("kernal_cpx_value", "tb_chain", TCH, "-gG_PART=kernal -gG_ROUNDS=20",
     [("--ROM $EA96 e0 ff       CPX #$FF\n         if x = 255 then", "--ROM $EA96 e0 ff       CPX #$FF\n         if x = 254 then")]),
    ("kernal_line_deleted", "tb_chain", TCH, "-gG_PART=kernal -gG_ROUNDS=20",
     [("            ins(16#EB26#, 3);             --ROM $EB26 a4 cb       LDY $CB\n", "")]),
    ("kernal_unmarked_idle", "tb_chain", TCH, "-gG_PART=kernal -gG_ROUNDS=20",
     [("            ins(16#EB28#, 3);             --ROM $EB28 84 c5       STY $C5\n",
       "            ins(16#EB28#, 3);             --ROM $EB28 84 c5       STY $C5\n            idle(60);\n")]),
    ("kernal_step_longer", "tb_chain", TCH, "-gG_PART=kernal -gG_ROUNDS=20",
     [("ins(16#EAD1#, 2);       --ROM $EAD1 ca          DEX", "ins(16#EAD1#, 3);       --ROM $EAD1 ca          DEX")]),
    # ---- starved runs: no change, too short for the coverage requirements
    ("starved_outputs", "debouncer", TC, OUT + " -gG_CYCLES=3000", [], "starved"),
    ("starved_inputs", "debouncer", TC, INP + " -gG_CYCLES=3000", [], "starved"),
    ("starved_identity", "debouncer", TC, IDT + " -gG_CYCLES=3000", [], "starved"),
    ("starved_kernal", "debouncer", TCH, "-gG_PART=kernal -gG_ROUNDS=2", [], "starved"),
]

PART_OF = {TC: "cond", TK: "keyb", TCH: "chain"}


def main():
    if sys.argv[1] == "list":
        part = sys.argv[2]
        for m in MUTANTS:
            name, f, unit, args, reps = m[:5]
            kind = m[5] if len(m) > 5 else "mutant"
            if part in ("all", PART_OF[unit]):
                print(f"{name}|{kind}|{f}|{unit}|{args}")
        return 0
    if sys.argv[1] == "make":
        name, src, dst = sys.argv[2:5]
        m = [x for x in MUTANTS if x[0] == name]
        if len(m) != 1:
            print(f"    mutant {name}: not in the table")
            return 1
        text = open(src).read()
        for old, new in m[0][4]:
            n = text.count(old)
            if n != 1:
                print(f"    mutant {name}: the text to replace is found {n} times: {old[:80]!r}")
                return 1
            text = text.replace(old, new)
        open(dst, "w").write(text)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
