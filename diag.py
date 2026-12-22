import re,itertools,urllib.request,urllib.parse,time,html
B='https://www.undartground.com/'
def g(u,d=None):
    r=urllib.request.Request(u,data=urllib.parse.urlencode(d).encode() if d else None,headers={'User-Agent':'Mozilla/5.0 (compatible; UndartgroundFlux/1.0)','Accept-Language':'fr','X-Requested-With':'XMLHttpRequest'})
    x=urllib.request.urlopen(r,timeout=40);b=x.read();return b.decode(x.headers.get_content_charset() or 'utf-8','replace')
U='''figure-de-poulpe-figure-de-poulpe-xml-246_381-974.html
undartground-oui-ma-gatee-xml-246_386-3310.html
undartground-ambiance-scandale-xml-246_386-3309.html
pierre-piech-marseille-v1-xml-427_442-1611.html
wunderkey-classic-xml-245_449-2058.html
kount-drockula-pinup-xml-246_454-1539.html
undartground-tag-xml-246_386-2717.html
tshirt-waddle-xml-246_386-1406.html
undartground-youpi-sardines-xml-246_386-1293.html
figure-de-poulpe-oh-fada-xml-246_381-1555.html
pull-undartground-marseille-city-xml-246_386-4249.html
oai-of-life-marseille-good-mother-xml-246_390-1296.html'''.split()
raw=0
for u in U:
    try:p=g(B+u)
    except Exception as e: print('!!',u,e);continue
    z=p[p.find('id="cart_quantity"'):];z=z[:z.find('Tous les articles')]
    m=re.search(r'id="fa_stock">(.*?)</div></div>',z,re.S)
    pid=re.search(r'name="products_id" value="(\d+)"',z).group(1)
    print('\n###',u,pid,'| page:',re.sub(r'\s+',' ',re.sub('<[^>]+>',' ',m.group(1))) if m else None)
    sel=[(n,[(v,html.unescape(re.sub('<[^>]+>','',t)).strip()) for v,t in re.findall(r'<option[^>]*value="([^"]*)"[^>]*>(.*?)</option>',b,re.S)]) for n,b in re.findall(r'<select[^>]*name="(id\[[^"]+\])"[^>]*>(.*?)</select>',z,re.S)]
    if raw==0: print('radio?',len(re.findall(r'type="radio"',z)))
    for c in itertools.islice(itertools.product(*[v for _,v in sel]),14):
        d={'quantity':'1','products_id':pid};d.update({n:v for (n,_),(v,_) in zip(sel,c)})
        out=[]
        for a in ('updateStock','updatePrice'):
            try:r=g(B+'ajax.php?page=fa',{'action':a,'data':urllib.parse.urlencode(d)})
            except Exception as e:r='ERR %s'%e
            if raw<4: print('RAW',a,repr(r[:600]));raw+=1
            out.append(re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]+>',' ',r))).strip()[:90]);time.sleep(.3)
        print([t for _,t in c],out)
