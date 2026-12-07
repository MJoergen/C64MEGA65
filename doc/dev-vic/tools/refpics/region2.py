import sys
from PIL import Image
PEP = {(0,0,0):0,(255,255,255):1,(104,55,43):2,(112,164,178):3,(111,61,134):4,(88,141,67):5,(53,40,121):6,(184,199,111):7,
       (111,79,37):8,(67,57,0):9,(154,103,89):10,(68,68,68):11,(108,108,108):12,(154,210,132):13,(108,94,181):14,(149,149,149):15}
im = Image.open(sys.argv[1]).convert('RGB'); w,h = im.size; px = im.load()
y0, y1 = int(sys.argv[2]), int(sys.argv[3])
import os
BG_OLD = set(int(v) for v in os.environ["OLD"].split(","))
BG_NEW = set(int(v) for v in os.environ["NEW"].split(","))
glo = None
for y in range(y0, y1):
    r = [PEP.get(px[x,y], 99) for x in range(32, 352)]
    idx=[i for i,v in enumerate(r) if v in BG_NEW]
    if not idx: continue
    f1 = idx[0]; l1 = idx[-1]
    b_before = max([i for i in range(f1) if r[i] in BG_OLD], default=None)
    b_after = min([i for i in range(l1, len(r)) if r[i] in BG_OLD], default=None)
    if b_before is None or b_after is None: continue
    start_lo, start_hi = b_before + 1, f1
    end_lo, end_hi = l1, b_after - 1
    wmin = end_lo - start_hi + 1; wmax = end_hi - start_lo + 1
    print('y=%d start in [%d,%d] end in [%d,%d] width in [%d,%d]' % (y, start_lo+32, start_hi+32, end_lo+32, end_hi+32, wmin, wmax))
