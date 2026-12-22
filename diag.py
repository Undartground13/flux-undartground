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
ctx(p,'exemplaire',700,500);ctx(p,r'<option[^>]*>\s*XS',900,900,2)
ctx(p,r'<form[^>]*(panier|cart|produit|article)[^>]*>',50,1500,2)
ctx(p,'ajax',300,700,8)
js=[urllib.parse.urljoin(B,u) for u in re.findall(r'<script[^>]+src="([^"]+)"',p)]
print(js)
for u in js:
    if 'undartground' not in u: continue
    try:s=g(u)
    except Exception as e: print(u,e);continue
    print('\n######',u,len(s));ctx(s,r'ajax\.php|id_attribut|attribut|options_id|stock',250,900,6)
