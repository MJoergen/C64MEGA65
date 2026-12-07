import sys
from PIL import Image
PEP = {(0,0,0):0,(255,255,255):1,(104,55,43):2,(112,164,178):3,(111,61,134):4,(88,141,67):5,(53,40,121):6,(184,199,111):7,
       (111,79,37):8,(67,57,0):9,(154,103,89):10,(68,68,68):11,(108,108,108):12,(154,210,132):13,(108,94,181):14,(149,149,149):15}
im = Image.open(sys.argv[1]).convert('RGB'); w,h = im.size; px = im.load()
def row(y): return [PEP.get(px[x,y], 99) for x in range(w)]
y0, y1 = int(sys.argv[2]), int(sys.argv[3])
for y in range(y0, y1):
    r = row(y)
    s = ''.join('0123456789abcdefX'[min(v,16)] for v in r[24:360])
    print('%3d %s' % (y, s))
