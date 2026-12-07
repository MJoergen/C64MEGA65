import sys
from PIL import Image
a = Image.open(sys.argv[1]).convert('RGB'); b = Image.open(sys.argv[2]).convert('RGB')
w, h = a.size; pa = a.load(); pb = b.load()
diffs = [(x, y) for y in range(h) for x in range(w) if pa[x, y] != pb[x, y]]
print('n diff', len(diffs))
rows = {}
for x, y in diffs: rows.setdefault(y, []).append(x)
for y in sorted(rows)[:40]:
    xs = rows[y]; print(y, xs[:20], [(pa[x,y], pb[x,y]) for x in xs[:3]])
