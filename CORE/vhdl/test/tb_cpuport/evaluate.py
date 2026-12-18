#!/usr/bin/env python3
"""Scenarios and verdicts of tb_cpuport (GitHub issue #272, the RAM under the CPU port).

  evaluate.py jobs <set> ...             one line per simulation: <set> <scenario> <nvc generics>
  evaluate.py verdict <builddir> <set> ...   reads <builddir>/<set>/<scenario>/log.txt

Source sets: "new" is the working tree, "base" the same sources with ramDout <= cpuDo (the CPU's byte),
and the mutants of MUTANTS are variations of the assignment. run.sh makes them; this file only knows
what each of them has to show.

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import re
import sys

# name: (program, start command, generics, time after the start in ms)
SCENARIOS = {
    "test1":      ("ram0001-test1", "RUN",      "",                       400),
    "test1_ntsc": ("ram0001-test1", "RUN",      "-gG_NTSC=true",          400),
    "ef2":        ("ef2-inst4a",    "RUN",      "",                       800),
    "loop_pal":   ("portloop",      "SYS49152", "-gG_DMA=true",           300),
    "loop_ntsc":  ("portloop",      "SYS49152", "-gG_DMA=true -gG_NTSC=true", 300),
    "loop_turbo": ("portloop",      "SYS49152", "-gG_DMA=true -gG_TURBO=3", 300),
}
LOOPS = ["loop_pal", "loop_ntsc", "loop_turbo"]

# mutants of the assignment: name -> (the scenario that has to notice it, what it is). Most of them
# run in the turbo scenario, which is the shortest; two need the DMA request in a chosen cycle, which
# the bench can only pick without the turbo.
MUTANTS = {
    "m_dma":    ("loop_turbo", "a DMA write to $0000/$0001 stores the VIC-II's byte, too"),
    "m_dmareq": ("loop_pal",   "the DMA request instead of the DMA state of the core"),
    "m_cpuwe":  ("loop_pal",   "the write strobe of the stopped CPU instead of the DMA state of the core"),
    "m_addr2":  ("loop_turbo", "$0002 and $0003 are treated like the port"),
    "m_only0":  ("loop_turbo", "only $0000 is treated, $0001 stores the CPU's byte"),
    "m_only1":  ("loop_turbo", "only $0001 is treated, $0000 stores the CPU's byte"),
    "m_vicdi":  ("loop_turbo", "the VIC-II's data input of the moment instead of the byte of its fetch"),
    "m_cpuc":   ("loop_turbo", "the VIC-II's byte only for a write in the normal slot of the CPU, not in a turbo slot"),
    "m_wrclk":  ("loop_turbo", "the VIC-II's byte only in the clock of the write, the CPU's byte in the rest of the cycle"),
}


def scenarios_of(s):
    return list(SCENARIOS) if s in ("new", "base") else [MUTANTS[s][0]]


def jobs(sets):
    for s in sets:
        for name in scenarios_of(s):
            prg, start, gen, ms = SCENARIOS[name]
            print(f"{s} {name} -gG_PRG={prg}.hex -gG_START={start} -gG_RUN_MS={ms} {gen}".rstrip())


class Log:
    def __init__(self, path):
        self.kv, self.hashes, self.text = {}, [], ""
        if not os.path.exists(path):
            return
        self.text = open(path, errors="replace").read()
        for line in self.text.splitlines():
            if line.startswith("H "):
                self.hashes.append(line)
            elif line.startswith("TB: "):
                for k, v in re.findall(r"(\w+)=(\S+)", line):
                    self.kv[k] = v
                if line.startswith("TB: ramhash "):
                    self.kv["ramhash"] = " ".join(line.split()[2:6])

    def ended(self):
        """The bench reached its report and its last line."""
        return "TB: end time_ms=" in self.text

    def i(self, k):
        try:
            return int(self.kv.get(k, "-1"))
        except ValueError:
            return -1

    def s(self, k):
        return self.kv.get(k, "?")


def common(log, checks):
    """What every run has to show, whatever the source set."""
    checks.append(("the simulation ran to its end without an error of the bench",
                   log.ended() and "TB_ERROR" not in log.text and "Fatal" not in log.text
                   and "** Error" not in log.text))
    checks.append(("the KERNAL started and BASIC showed READY.", log.s("ready") == "1"))
    checks.append((f"no RAM address with an undefined bit while the C64 ran ({log.i('xaddr')})",
                   log.i("xaddr") == 0))


def check_new(name, log):
    """The fixed core: list of (text, passed)."""
    c = []
    common(log, c)
    n = log.i("port_writes")
    c.append((f"every CPU write to $0000/$0001 stored the VIC-II's byte "
              f"({log.i('match')} of {n}, {log.i('mismatch')} did not)",
              n > 0 and log.i("mismatch") == 0 and log.i("match") == n))
    c.append((f"the data output was the VIC-II's byte in every clock of these write cycles "
              f"({log.i('bus_clocks')} clocks, {log.i('bus_wrong')} with another byte)",
              log.i("bus_clocks") > n and log.i("bus_wrong") == 0))
    if name in ("test1", "test1_ntsc"):
        c.append((f"test1: $D7FF = $00 in every frame ({log.i('d7ff_00')} of {log.i('d7ff_writes')}), "
                  f"border {log.s('border')}",
                  log.i("d7ff_writes") >= 10 and log.i("d7ff_00") == log.i("d7ff_writes")
                  and log.s("border") == "5"))
    elif name == "ef2":
        c.append((f"ef2-inst4a: $D7FF = ${log.s('d7ff_last')}, border {log.s('border')}, "
                  f"RAM $0000/$0001 = ${log.s('0000')}/${log.s('0001')}",
                  log.i("d7ff_writes") == 1 and log.s("d7ff_last") == "00" and log.s("border") == "5"
                  and log.s("0000") == "A5" and log.s("0001") == "42"))
    else:
        c.append((f"at least 10000 such writes, at $0000 and at $0001 ({log.i('at0')}, {log.i('at1')}), "
                  f"with bytes from the character ROM and from the RAM "
                  f"({log.i('match_char_rom')}, {log.i('match_ram')})",
                  n >= 10000 and log.i("at0") > 1000 and log.i("at1") > 1000
                  and log.i("match_char_rom") > 100 and log.i("match_ram") > 100))
        c.append((f"DMA: the three writes stored the byte of the master ({log.i('dma_wrong')} wrong), "
                  f"read back ${log.s('read0')} and ${log.s('read1')}",
                  log.i("dma_writes") == 3 and log.i("dma_wrong") == 0
                  and log.s("read0") == "5A" and log.s("read1") == "C3"))
        if name != "loop_turbo":
            c.append((f"a CPU write to the port under a pending DMA request was among them "
                      f"({log.i('port_writes_under_request')}), and the DMA stopped the CPU between the "
                      f"two writes of INC or DEC ({log.i('pending_write_after_dma')})",
                      log.i("port_writes_under_request") >= 1 and log.i("pending_write_after_dma") == 1))
    return c


def check_base(name, log):
    """The core with ramDout <= cpuDo: the test programs fail, the RAM gets the CPU's byte."""
    c = []
    common(log, c)
    n = log.i("port_writes")
    c.append((f"CPU writes to $0000/$0001 stored the CPU's byte "
              f"({log.i('mismatch')} of {n} differ from the VIC-II's byte; data output: "
              f"{log.i('bus_wrong')} of {log.i('bus_clocks')} clocks)",
              n > 0 and log.i("mismatch") > 0 and log.i("bus_wrong") > 0))
    if name in ("test1", "test1_ntsc"):
        c.append((f"test1 fails: $D7FF = $FF in every frame ({log.i('d7ff_ff')} of {log.i('d7ff_writes')}), "
                  f"border {log.s('border')}",
                  log.i("d7ff_writes") >= 10 and log.i("d7ff_ff") == log.i("d7ff_writes")
                  and log.s("border") == "10"))
    elif name == "ef2":
        c.append((f"ef2-inst4a fails: $D7FF = ${log.s('d7ff_last')}, border {log.s('border')}, "
                  f"RAM $0000/$0001 = ${log.s('0000')}/${log.s('0001')}",
                  log.s("d7ff_last") == "FF" and log.s("border") == "2"
                  and log.s("0000") == "2F" and log.s("0001") == "35"))
    else:
        c.append((f"DMA as with the fix: {log.i('dma_wrong')} wrong, read back ${log.s('read0')} "
                  f"and ${log.s('read1')}",
                  log.i("dma_writes") == 3 and log.i("dma_wrong") == 0
                  and log.s("read0") == "5A" and log.s("read1") == "C3"))
    return c


def same_outputs(a, b):
    """Two runs gave the same outputs in every clock and the same RAM apart from $0000/$0001."""
    return (len(a.hashes) >= 30 and a.hashes == b.hashes and a.s("ramhash") == b.s("ramhash")
            and a.s("ramhash") != "?")


def verdict(build, sets):
    ok = True
    logs = {s: {n: Log(os.path.join(build, s, n, "log.txt")) for n in scenarios_of(s)} for s in sets}

    def show(title, checks):
        nonlocal ok
        good = all(p for _, p in checks)
        ok = ok and good
        print(f"[{title}] {'PASS' if good else 'FAIL'}")
        for text, p in checks:
            print(f"    {'ok  ' if p else 'FAIL'} {text}")

    for s in sets:
        if s == "new":
            for n in SCENARIOS:
                show(f"new/{n}", check_new(n, logs[s][n]))
        elif s == "base":
            for n in SCENARIOS:
                show(f"base/{n}", check_base(n, logs[s][n]))
    if "new" in sets and "base" in sets:
        c = []
        for n in LOOPS:
            a, b = logs["new"][n], logs["base"][n]
            c.append((f"{n}: every output of the core in every clock of {len(a.hashes)} frames and the "
                      f"RAM from $0002 on are the same with and without the fix",
                      same_outputs(a, b)))
        show("new versus base", c)
    for s in sets:
        if s in MUTANTS:
            n, what = MUTANTS[s]
            log = logs[s][n]
            failed = [t for t, p in check_new(n, log) if not p]
            if "base" in sets and not same_outputs(log, logs["base"][n]):
                failed.append("the outputs or the RAM differ from the base core (ramDout <= cpuDo)")
            # a mutant has to be noticed, and by a check of the subject, not by a run that broke
            ran = log.ended()
            good = ran and len(failed) > 0
            ok = ok and good
            print(f"[mutant {s}: {what}] {'noticed' if good else 'NOT NOTICED: FAIL'}")
            for t in failed[:3]:
                print(f"    by: {t}")
            if not ran:
                print("    the simulation did not reach its end")
    return ok


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "jobs":
        jobs(sys.argv[2:])
    elif len(sys.argv) >= 4 and sys.argv[1] == "verdict":
        sys.exit(0 if verdict(sys.argv[2], sys.argv[3:]) else 1)
    else:
        print(__doc__)
        sys.exit(2)
