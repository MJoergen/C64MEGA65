import sys
from PIL import Image
def load(p):
    im = Image.open(p).convert('RGB')
    w, h = im.size
    px = im.load()
    cols = {}
    rows = []
    for y in range(h):
        r = []
        for x in range(w):
            c = px[x, y]
            if c not in cols:
                cols[c] = len(cols)
            r.append(cols[c])
        rows.append(r)
    return rows, cols
def rle(r):
    out = []
    prev = None; n = 0; start = 0
    for x, v in enumerate(r):
        if v != prev:
            if prev is not None: out.append((start, prev, n))
            prev = v; n = 1; start = x
        else:
            n += 1
    out.append((start, prev, n))
    return out
if __name__ == '__main__':
    rows, cols = load(sys.argv[1])
    print('colors', {v: k for k, v in cols.items()})
    y0 = int(sys.argv[2]); y1 = int(sys.argv[3])
    for y in range(y0, y1):
        print(y, ' '.join('%d:%s*%d' % (s, chr(65 + v), n) for s, v, n in rle(rows[y])))
