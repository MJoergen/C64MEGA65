#!/usr/bin/env python3
"""Build a VIC-II variant: Fix 1 plus selected hunk groups of Fix 2.

Usage: mkvariant.py <vic_fix1.vhd> <vic_fix2.vhd> <out.vhd> <group> [<group> ...]
Groups: H1 H2 H3 H4 H5 H6 H7 H8 (H3, H6 and H7 depend on each other and are
normally given together). The declaration hunks are always applied;
declarations that the remaining Fix 1 code still needs are put back. H6 reads
fetchBMM, whose register process is part of the H1 hunk: when H6 is chosen
without H1, that register process alone is added.
"""
import os
import re
import subprocess
import sys
import tempfile

# hunk indices of `diff -u vic_fix1.vhd vic_fix2.vhd` per group
GROUPS = dict(H1=[4, 5], H2=[6], H3=[7], H4=[8], H5=[9], H6=[10, 11, 12], H7=[13, 14, 15],
              H8=[16, 17])
DECL = [0, 1, 2, 3]
KEEP = [('shiftLoadEna', '\tsignal shiftLoadEna : boolean;\n'),
        ('rasterIrqDone', '\tsignal rasterIrqDone : std_logic;\n'),
        ('multiColor', None)]


def main():
    f1, f2, out = sys.argv[1:4]
    groups = sys.argv[4:]
    diff = subprocess.run(['diff', '-u', f1, f2], capture_output=True, text=True).stdout
    lines = diff.splitlines(keepends=True)
    head = lines[:2]
    hunks = []
    for ln in lines[2:]:
        if ln.startswith('@@'):
            hunks.append([ln])
        else:
            hunks[-1].append(ln)
    assert len(hunks) == 18, len(hunks)
    sel = list(DECL)
    for g in groups:
        sel += GROUPS[g]
    with tempfile.NamedTemporaryFile('w', suffix='.diff', delete=False) as tf:
        tf.write(''.join(head))
        for i in sorted(sel):
            tf.write(''.join(hunks[i]))
        pname = tf.name
    subprocess.run(['patch', '-s', '-o', out, f1, pname], check=True)
    os.unlink(pname)
    src = open(out).read()
    for name, decl in KEEP:
        if decl is None:
            continue
        declared = re.search(r'signal\s+' + name + r'\b', src)
        used = re.search(r'\b' + name + r'\b', src)
        if used and not declared:
            src = src.replace('\tsignal stageChars : boolean;\n', '\tsignal stageChars : boolean;\n' + decl, 1)
    if 'H6' in groups and 'H1' not in groups:
        f2 = open(f2).read().replace('\r', '')
        i = f2.index('\tprocess(clk)\n\tbegin\n\t\tif rising_edge(clk) then\n\t\t\tif phi = \'0\' and enaData = \'1\' then\n\t\t\t\tfetchBMM')
        reg = f2[i:f2.index('end process;', i) + len('end process;')] + '\n\n'
        src = src.replace('\r', '')
        anchor = '-- Address generator\n-- -----------------------------------------------------------------------\n'
        j = src.index(anchor) + len(anchor)
        src = src[:j] + reg + src[j:]
    open(out, 'w').write(src)
    print('%s = Fix 1 + %s' % (out, ' '.join(groups)))


if __name__ == '__main__':
    main()
