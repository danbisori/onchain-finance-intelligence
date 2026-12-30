import pathlib,json,html,hashlib,re,xml.etree.ElementTree as ET,datetime,struct,zlib,shutil
root=pathlib.Path('public')
base='https://danbisori.github.io/onchain-finance-intelligence/'
esc=lambda s:html.escape(str(s),quote=True)
def safe_url(s):return isinstance(s,str) and s.startswith('https://')
def png(path,seed):
    # Original geometric editorial art, not a photograph or a data chart.
    w,h=1200,630
    v=int(seed[:8],16)
    bg=(10+(v%12),23+((v>>4)%20),43+((v>>9)%24))
    accent=(200,170,112)
    pix=bytearray()
    for y in range(h):
        pix.append(0)
        for x in range(w):
            dx=x-880;dy=y-315
            rr=dx*dx+dy*dy
            ring=any(abs(rr-r*r)<r*2 for r in (90,150,215))
            grid=(x+2*y+v%110)%160<2
            line=abs(dx)<2 or abs(dy)<2
            if ring or (line and rr<215*215):c=accent
            elif grid:c=tuple(min(255,k+16) for k in bg)
            else:c=tuple(min(255,k+int(x/w*13)) for k in bg)
            pix.extend(c)
    def chunk(t,d):return struct.pack('!I',len(d))+t+d+struct.pack('!I',zlib.crc32(t+d)&0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(pix,6))+chunk(b'IEND',b''))
def diagram_html(d):
    if not isinstance(d,dict) or not isinstance(d.get('nodes'),list):return ''
    nodes=[x for x in d['nodes'] if isinstance(x,list) and len(x)==2][:6]
    if not nodes:return ''
    cards='<span class="diagram-arrow" aria-hidden="true">→</span>'.join('<div class="diagram-node"><b>'+esc(x[0])+'</b><span>'+esc(x[1])+'</span></div>' for x in nodes)
    return '<figure class="diagram"><figcaption>'+esc(d.get('title','연구 개념도'))+'</figcaption><div class="diagram-flow">'+cards+'</div><p>'+esc(d.get('note',''))+'</p></figure>'
articles=json.loads((root/'data/articles.json').read_text(encoding='utf-8'))
(root/'research').mkdir(exist_ok=True)
(root/'media').mkdir(exist_ok=True)
shutil.copyfile(pathlib.Path(__file__).resolve().parents[1]/'ofi-v2.html',root/'ofi-v2.html')
pages=['','operations.html','ofi-v2.html','archive.html','terminal.html','flows.html','regulation.html','trust.html','ai-desk.html','intelligence.html','assessment.html','onchain.html','oci-status.html','publications.html']
for item in articles.get('items',[]):
    if item.get('status')!='approved' or not safe_url(item.get('url')):continue
    title=item.get('title','');summary=item.get('summary','');body=item.get('body','');date=item.get('date','')
    if not isinstance(title,str) or not title.strip() or not isinstance(body,str) or not body.strip():continue
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(date)):continue
    try:datetime.date.fromisoformat(date)
    except ValueError:continue
    digest=hashlib.sha256((date+'|'+title).encode()).hexdigest()[:16]
    slug='research/'+date+'-'+digest+'.html'; image='media/'+digest+'.png'; item['page']=slug;item['thumbnail']=image
    png(root/image,digest)
    refs=item.get('sources') or [{'label':'공식 원문','url':item['url']}]
    refs_html=''.join('<li><a href="'+esc(x['url'])+'" rel="noopener">'+esc(x.get('label',x['url']))+'</a></li>' for x in refs if isinstance(x,dict) and safe_url(x.get('url')))
    schema={'@context':'https://schema.org','@type':'Article','headline':title,'description':summary,'datePublished':date,'author':{'@type':'Organization','name':'한국디지털자산연구소'},'publisher':{'@type':'Organization','name':'한국디지털자산연구소'},'mainEntityOfPage':base+slug,'image':[base+image],'inLanguage':'ko'}
    schema_text=json.dumps(schema,ensure_ascii=False).replace('<','\\u003c')
    doc='<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'+esc(title)+' | OFI</title><meta name="description" content="'+esc(summary)+'"><link rel="canonical" href="'+base+slug+'"><meta property="og:type" content="article"><meta property="og:title" content="'+esc(title)+'"><meta property="og:description" content="'+esc(summary)+'"><meta property="og:url" content="'+base+slug+'"><meta property="og:image" content="'+base+image+'"><meta name="twitter:card" content="summary_large_image"><script type="application/ld+json">'+schema_text+'</script><style>body{margin:0;background:#f3f5f8;color:#132138;font:17px/1.85 system-ui,sans-serif}header{background:#0a172b;color:#d4b675;padding:20px}main{max-width:850px;margin:28px auto;background:white;padding:clamp(18px,5vw,48px)}h1{font-size:clamp(26px,4vw,43px);line-height:1.25;letter-spacing:-.035em}a{color:#245f9c;overflow-wrap:anywhere}.body{white-space:pre-wrap;overflow-wrap:anywhere}.diagram{margin:28px 0;padding:22px;background:#f1f5f8;border-top:3px solid #c8aa70}.diagram figcaption{font-weight:750;color:#0a172b;margin-bottom:14px}.diagram-flow{display:flex;align-items:center;gap:8px}.diagram-node{flex:1;min-width:0;background:#173650;color:#fff;padding:12px;border-radius:5px;text-align:center;line-height:1.5}.diagram-node span{display:block;font-size:12px;color:#d9e6f0;margin-top:5px}.diagram-arrow{color:#64748b}.diagram p{font-size:12px;color:#65758b;margin:12px 0 0}@media(max-width:600px){.diagram-flow{flex-direction:column}.diagram-node{width:90%}.diagram-arrow{transform:rotate(90deg)}}img{width:100%;height:auto}small{color:#65758b}</style></head><body><header>한국디지털자산연구소 | ONCHAIN FINANCE INTELLIGENCE</header><main><nav><a href="../index.html">홈</a> · <a href="../archive.html">연구 아카이브</a></nav><p><small>'+esc(item.get('category',''))+' · '+esc(date)+' · 편집 승인</small></p><h1>'+esc(title)+'</h1><p>'+esc(summary)+'</p><img src="../'+image+'" alt="연구기사 전용 추상 금융 일러스트" width="1200" height="630">'+diagram_html(item.get('diagram'))+'<article class="body">'+esc(body)+'</article><h2>원문 및 출처</h2><ul>'+refs_html+'</ul><p><small>연구 및 정보 제공 목적 · 투자 권유 아님</small></p></main></body></html>'
    (root/slug).write_text(doc,encoding='utf-8')
    pages.append(slug)
(root/'data/articles.json').write_text(json.dumps(articles,ensure_ascii=False,indent=2),encoding='utf-8')
ns='http://www.sitemaps.org/schemas/sitemap/0.9'
ET.register_namespace('',ns)
tree=ET.Element('{'+ns+'}urlset')
for p in pages:
    u=ET.SubElement(tree,'{'+ns+'}url');ET.SubElement(u,'{'+ns+'}loc').text=base+p
ET.ElementTree(tree).write(root/'sitemap.xml',encoding='utf-8',xml_declaration=True)
# Server-root robots.txt is not controlled by this project Pages subdirectory.
# Sitemap can be submitted directly via verified webmaster tools.
print('Generated public pages:',len(pages))
