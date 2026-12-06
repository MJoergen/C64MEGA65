import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from trun import run_many, short
cfgs = json.loads(sys.argv[1])
for c, r in zip(cfgs, run_many([tuple(x) for x in cfgs])):
    print(c[0], "T%d" % c[1], "NTSC" if c[2] else "PAL", c[3], "->", short(r))
    for m in r["msgs"][:3]: print("      ", m)
