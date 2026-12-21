#!/usr/bin/env python3
"""Runs test suites of C64MEGA65 one after the other and prints one line per
suite with its result and wall time.

    suites.py <step-name> <suite> [<suite> ...]

A suite can also be one of the groups "fw0", "fw", "tb", "hdmi_raw" and "all" (see GROUPS).
The groups are meant for a release candidate; for an everyday change pick the suites by scope.
Logs go to <system temp folder>/c64mega65-suites/<step-name>/<suite>.log. The clipboard tools are
replaced by no-ops (make_rom.sh and the asm wrapper of QNICE call pbcopy).
Optional environment: REPO (default: the repository of this file), JOBS (default 2).

done by sy2002 in 2026 and licensed under GPL v3
"""
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get("REPO", os.path.abspath(os.path.join(HERE, "..", "..", "..")))
JOBS = os.environ.get("JOBS", "2")

# name: (cwd relative to REPO, command, regex that the output must contain, timeout s)
SUITES = {
    "make_rom":    ("CORE/m2m-rom", ["bash", "make_rom.sh"], r"^Shell ROM: \d+/28672 words\.$", 300),
    "menu_run":    (".", ["python3", "M2M/rom/tests/menu_test.py", "run"], r"^ALL TESTS PASSED", 900),
    "menu_verify": (".", ["python3", "M2M/rom/tests/menu_test.py", "verify"], r"VHDL DECODER TB: OK", 600),
    "strrom":      (".", ["python3", "M2M/rom/tests/strrom_test.py"], None, 900),
    "strrom_tool": (".", ["python3", "M2M/rom/tests/strrom_tool_test.py"], None, 900),
    "strrom_sim":  (".", ["python3", "M2M/rom/tests/strrom_sim_test.py", "--jobs", JOBS], None, 3600),
    "browser_scroll": (".", ["python3", "M2M/rom/tests/browser_scroll_test.py", "--jobs", JOBS],
                       r"^RESULT: PASS", 3600),
    "rosm":        (".", ["python3", "M2M/rom/tests/rosm_save_test.py"], r"ROSM_SAVE TEST OK", 600),
    "jiffy":       (".", ["python3", "M2M/rom/tests/jiffy_test.py"], r"JIFFY TEST OK", 600),
    "summary":     (".", ["python3", "M2M/rom/tests/summary_test.py"], r"PASS: summary_test", 600),
    "crt_unload":  (".", ["python3", "M2M/rom/tests/crt_unload_test.py"], r"RESULT: PASS", 1800),
    "shortcuts":   (".", ["python3", "M2M/rom/tests/shortcuts_test.py"], r"PASS: shortcuts_test", 600),
    "next_disk":   (".", ["python3", "M2M/rom/tests/next_disk_test.py"], r"PASS: \d+ cases", 600),
    "cfm":         (".", ["python3", "M2M/rom/tests/cfm_test.py"], r"CFM TEST OK", 1800),
    "saving_text": (".", ["python3", "M2M/rom/tests/saving_text_test.py"], r"RESULT: PASS", 600),
    "hidden_redraw": (".", ["python3", "M2M/rom/tests/hidden_redraw_test.py"], r"RESULT: PASS", 600),
    "keyrepeat":   (".", ["python3", "M2M/rom/tests/keyrepeat_test.py"], r"^RESULT: PASS$", 600),
    "help":        (".", ["python3", "M2M/rom/tests/help_test.py"], r"HELP TEST: OK", 600),
    "warnings":    (".", ["python3", "M2M/rom/tests/warnings_test.py"], r"^RESULT: PASS$", 1800),
    "config_file": (".", ["python3", "M2M/rom/tests/config_file_test.py"], r"^RESULT: PASS$", 600),
    "bankdepth":   (".", ["python3", "M2M/rom/tests/bankdepth_test.py"], r"BANKDEPTH TEST OK", 600),
    "stack_room":  (".", ["python3", "M2M/rom/tests/stack_room_test.py"], r"STACK ROOM TEST OK", 600),
    "mount_reject": (".", ["python3", "M2M/rom/tests/mount_reject_test.py"], r"^RESULT: PASS", 900),
    "load_wait":   (".", ["python3", "M2M/rom/tests/load_wait_test.py"], r"^RESULT: PASS$", 900),
    "remember_path": (".", ["python3", "M2M/rom/tests/remember_path_test.py"], r"^RESULT: PASS$", 900),
    "remember":    (".", ["python3", "M2M/rom/tests/remember_test.py"], r"^RESULT: PASS$", 1800),
    "tb_capslock": (".", ["bash", "CORE/vhdl/test/tb_capslock/run.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_turbo":    (".", ["bash", "CORE/vhdl/test/tb_turbo/run.sh", "all"], r"^RESULT: PASS", 3600),
    "tb_ntsc":     (".", ["bash", "CORE/vhdl/test/tb_ntsc/run.sh", "all"], r"^RESULT: PASS", 3600),
    "tb_ntsc_w1":  (".", ["bash", "CORE/vhdl/test/tb_ntsc/run_w1.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_ntsc_w2":  (".", ["bash", "CORE/vhdl/test/tb_ntsc/run_w2.sh", "all"], r"^RESULT: PASS", 3600),
    "tb_ntsc_w3":  (".", ["bash", "CORE/vhdl/test/tb_ntsc/run_w3.sh"], r"^RESULT: PASS", 1800),
    "tb_vic_timing": (".", ["bash", "CORE/vhdl/test/tb_vic_timing/run.sh"], r"^RESULT: PASS", 3600),
    "tb_drive_led":  (".", ["bash", "CORE/vhdl/test/tb_drive_led/run.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_reset_manager": (".", ["bash", "CORE/vhdl/test/tb_reset_manager/run.sh", "all"], r"^RESULT: PASS", 600),
    "tb_drive_reset": (".", ["bash", "CORE/vhdl/test/tb_drive_reset/run.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_stereo_mix": (".", ["bash", "CORE/vhdl/test/tb_stereo_mix/run.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_audio_out":  (".", ["bash", "CORE/vhdl/test/tb_audio_out/run.sh"], r"^RESULT: PASS", 1800),
    "tb_crt_cacher": (".", ["bash", "CORE/vhdl/test/tb_crt_cacher/run.sh"], r"^RESULT: PASS", 3600),
    "tb_crt_eject":  (".", ["bash", "CORE/vhdl/test/tb_crt_eject/run.sh"], r"^RESULT: PASS", 3600),
    "tb_shortcuts":  (".", ["bash", "CORE/vhdl/test/tb_shortcuts/run.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_amiga_mouse": (".", ["bash", "CORE/vhdl/test/tb_amiga_mouse/run.sh", "all", "--jobs", JOBS], r"^RESULT: PASS", 3600),
    "tb_paddles":    (".", ["bash", "CORE/vhdl/test/tb_paddles/run.sh", "all"], r"^RESULT: PASS", 3600),
    "tb_joyports":   (".", ["bash", "CORE/vhdl/test/tb_joyports/run.sh", "all", "--quick", "--jobs", JOBS], r"^RESULT: PASS", 3600),
    "tb_joyflip":    (".", ["bash", "CORE/vhdl/test/tb_joyflip/run.sh"], r"^RESULT: PASS", 1800),
    # HDMI at the frame rate of the C64 (#184); a new bench needs one line here and its name in
    # the group "hdmi_raw" below
    "tb_hdmi_raw_menu": (".", ["bash", "CORE/vhdl/test/tb_hdmi_raw_menu/run.sh", "all"], r"^RESULT: PASS", 600),
    "tb_hdmi_raw_clock": (".", ["bash", "CORE/vhdl/test/tb_hdmi_raw_clock/run.sh", "all"], r"^RESULT: PASS", 1800),
    "tb_hdmi_raw_wiring": (".", ["bash", "CORE/vhdl/test/tb_hdmi_raw_wiring/run.sh", "all"], r"^RESULT: PASS", 3600),
    "tb_old_modes_diff": (".", ["bash", "CORE/vhdl/test/tb_hdmi_raw_clock/old_modes_diff.sh"], r"^RESULT: PASS", 1800),
    # the quick sets; the complete sets ("all" and "full") take 40 minutes or more
    "tb_hdmi_genlock": (".", ["bash", "CORE/vhdl/test/tb_hdmi_genlock/run.sh", "quick"], r"^RESULT: PASS", 3600),
    "tb_hdmi_raw":     (".", ["bash", "CORE/vhdl/test/tb_hdmi_raw/run.sh", "quick"], r"^RESULT: PASS", 3600),
    # the Expansion Port (issues #259 and #233); tb_ef3reset needs EF3_SRC and is not here
    "tb_cartport":  (".", ["bash", "CORE/vhdl/test/tb_cartport/run.sh"], r"^RESULT: PASS", 600),
    "tb_cartsel":   (".", ["bash", "CORE/vhdl/test/tb_cartsel/run.sh", "default"], r"^RESULT: PASS", 1800),
    "tb_cartquiet": (".", ["bash", "CORE/vhdl/test/tb_cartquiet/run.sh"], r"^RESULT: PASS", 3600),
    "tb_vicdma":    (".", ["bash", "CORE/vhdl/test/tb_vicdma/run.sh"], r"^RESULT: PASS", 3600),
    "tb_recirq":    (".", ["bash", "CORE/vhdl/test/tb_recirq/run.sh", "default"], r"^RESULT: PASS", 3600),
    "tb_idun":      (".", ["bash", "CORE/vhdl/test/tb_idun/run.sh", "default"], r"^RESULT: PASS", 1800),
}
GROUPS = {
    "fw0": ["make_rom", "menu_run", "menu_verify", "strrom", "strrom_tool", "rosm", "jiffy"],
    "hdmi_raw": ["tb_hdmi_raw_menu", "tb_hdmi_raw_clock", "tb_hdmi_raw_wiring", "tb_old_modes_diff", "tb_hdmi_genlock",
                 "tb_hdmi_raw"],
    # derived from SUITES, so that a new suite is part of them without a change here
    "fw": [n for n in SUITES if not n.startswith("tb_")],
    "tb": [n for n in SUITES if n.startswith("tb_")],
    "all": list(SUITES),
}


def main():
    step = sys.argv[1]
    names = []
    for a in sys.argv[2:]:
        names += GROUPS.get(a, [a])
    import tempfile
    work = os.path.join(tempfile.gettempdir(), "c64mega65-suites")
    logdir = os.path.join(work, step)
    os.makedirs(logdir, exist_ok=True)
    shim = os.path.join(work, "shim")
    os.makedirs(shim, exist_ok=True)
    for tool in ("pbcopy", "xclip"):
        p = os.path.join(shim, tool)
        if not os.path.exists(p):
            with open(p, "w") as f:
                f.write("#!/bin/sh\ncat > /dev/null\nexit 0\n")
            os.chmod(p, 0o755)
    env = dict(os.environ)
    env["PATH"] = shim + os.pathsep + env.get("PATH", "")
    env["JOBS"] = JOBS
    bad = 0
    for n in names:
        cwd, cmd, rx, tmo = SUITES[n]
        log = os.path.join(logdir, n + ".log")
        t0 = time.time()
        try:
            r = subprocess.run(cmd, cwd=os.path.join(REPO, cwd), env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=tmo)
            out = r.stdout.decode("utf-8", "replace")
            rc = r.returncode
        except subprocess.TimeoutExpired as e:
            out = (e.stdout or b"").decode("utf-8", "replace") + "\n*** TIMEOUT after %d s\n" % tmo
            rc = 999
        with open(log, "w") as f:
            f.write(out)
        dt = time.time() - t0
        lines = [l for l in out.splitlines() if l.strip()]
        last = lines[-1] if lines else ""
        ok = rc == 0 and (rx is None or re.search(rx, out, re.M) is not None)
        if not ok:
            bad += 1
        extra = ""
        if n in ("make_rom", "strrom"):
            extra = " | " + " | ".join(l.strip() for l in lines if l.strip().startswith(("String ROM:", "Shell ROM:")))
        print("%-13s %s rc=%-3d %5.0fs  last: %s%s" % (n, "PASS" if ok else "FAIL", rc, dt, last[:150], extra), flush=True)
    print("STEP %s: %s" % (step, "ALL GREEN" if bad == 0 else "%d SUITE(S) FAILED" % bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
