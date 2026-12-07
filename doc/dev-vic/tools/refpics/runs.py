import sys
from PIL import Image
PEP = {(0,0,0):0,(255,255,255):1,(104,55,43):2,(112,164,178):3,(111,61,134):4,(88,141,67):5,(53,40,121):6,(184,199,111):7,
       (111,79,37):8,(67,57,0):9,(154,103,89):10,(68,68,68):11,(108,108,108):12,(154,210,132):13,(108,94,181):14,(149,149,149):15}
im = Image.open(sys.argv[1]).convert('RGB'); w,h = im.size; px = im.load()
col = int(sys.argv[4])
for y in range(int(sys.argv[2]), int(sys.argv[3])):
    r = [PEP.get(px[x,y], 99) for x in range(w)]
    runs = []; x = 0
    while x < w:
        if r[x] == col:
            s = x
            while x < w and r[x] == col: x += 1
            if x - s >= 3: runs.append('%d..%d(%d) prev=%d next=%d' % (s, x-1, x-s, r[s-1], r[x] if x < w else -1))
        else:
            x += 1
    print(y, '; '.join(runs))
