import sys, re, html
for p in sys.argv[1:]:
    s = open(p, encoding='utf-8', errors='replace').read()
    t = re.findall(r'<text[^>]*>(.*?)</text>', s, re.S)
    t = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in t]
    print("==", p.split('/')[-1], ":", " | ".join(x for x in t if x))
