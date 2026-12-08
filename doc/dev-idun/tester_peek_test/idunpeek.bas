10 print "idun rom read test, version 1":print
20 dim v(4),e(4),o(4),c(4),r(30):for i=0 to 4:read v(i):c(i)=255:next
30 print "part 1: 5000 reads of 32772-32776":print "(takes about 1 minute)"
40 for n=1 to 1000:for i=0 to 4:p=peek(32772+i):if p<>v(i) then gosub 200
50 next i,n
60 print "addr good errors or and"
70 for i=0 to 4:print 32772+i;v(i);e(i);o(i);c(i):next
80 print:print "part 2: map of 32768-33263":print "(takes about 1 minute)"
90 b=32768:for ad=b to b+495:j=int((ad-b)/16):x=peek(ad)
100 for k=1 to 6:if peek(ad)<>x then r(j)=r(j)+1
110 next k,ad
120 print "rows with differing reads:":t=0
130 for j=0 to 30:if r(j)>0 then print b+j*16;r(j):t=t+1
140 next:if t=0 then print "none"
150 print "done":end
160 data 195,194,205,56,48
200 e(i)=e(i)+1:o(i)=o(i) or p:c(i)=c(i) and p:return
