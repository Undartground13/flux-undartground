import re,urllib.request,urllib.parse
B='https://www.undartground.com/'
def g(u):
    r=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0 (compatible; UndartgroundFlux/1.0)','Accept-Language':'fr'})
    x=urllib.request.urlopen(r,timeout=40);b=x.read();return b.decode(x.headers.get_content_charset() or 'utf-8','replace')
p=g(B+'figure-de-poulpe-figure-de-poulpe-xml-246_381-974.html')
def ctx(s,pat,a=500,b=900,n=4):
    for i,m in enumerate(re.finditer(pat,s,re.I)):
        if i>=n:break
        print('\n=== ',pat,m.start());print(re.sub(r'\s+',' ',s[max(0,m.start()-a):m.end()+b]))

sc=re.findall(r'<script[^>]*>(.*?)</script>',p,re.S)
seen=0
for k,x in enumerate(sc):
    for m in re.finditer(r"fa_stock|fa_options|data-pid|mod_fa_options_input|fiche_article",x):
        if seen>14: break
        seen+=1
        print('\n=== script',k,m.group(),m.start(),len(x));print(re.sub(r'\s+',' ',x[max(0,m.start()-500):m.end()+700]))
print('\n=== php endpoints',sorted(set(re.findall(r"[\w/.-]+\.php[^\"'\s<>]{0,80}",' '.join(sc))))[:80])
