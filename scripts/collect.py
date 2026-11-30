import json, datetime, urllib.request, urllib.parse, xml.etree.ElementTree as ET, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parents[1]/'data'
MARKETS={'prices':'https://coins.llama.fi/prices/current/coingecko:bitcoin,coingecko:ethereum','tvl':'https://api.llama.fi/v2/historicalChainTvl','chains':'https://api.llama.fi/v2/chains','stable':'https://stablecoins.llama.fi/stablecoincharts/all'}
FEEDS={'BIS':'https://www.bis.org/doclist/all_pressrels.rss','BIS 연구':'https://www.bis.org/doclist/bis_fsi_publs.rss','ECB':'https://www.ecb.europa.eu/rss/press.html','SEC':'https://www.sec.gov/news/pressreleases.rss'}
KEYS=re.compile(r'\b(stablecoin|stablecoins|tokeni[sz]\w*|digital asset|crypto\w*|blockchain|distributed ledger|digital euro|digital currenc\w*|payment\w*|settlement|fintech|artificial intelligence|banking innovation)\b',re.I)
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'OnchainFinanceResearch/0.1 (public research prototype)'})
    with urllib.request.urlopen(req,timeout=25) as r:return r.read(15_000_000)
def save(name,obj):
    path=ROOT/name; tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(path)
now=datetime.datetime.now(datetime.timezone.utc).isoformat();market={'fetchedAt':now,'errors':[]}
for key,url in MARKETS.items():
    try:
        value=json.loads(fetch(url));market[key]=value[-120:] if key in ('tvl','stable') and isinstance(value,list) else value
    except Exception as e:market['errors'].append(key+': '+type(e).__name__)
if len(market['errors'])<len(MARKETS):save('market.json',market)
else:print('All market feeds failed; retaining existing snapshot')
items=[];errors=[];seen=set()
for name,url in FEEDS.items():
    try:
        root=ET.fromstring(fetch(url))
        for node in root.findall('.//item')+root.findall('.//{*}entry'):
            def val(k):
                e=node.find('{*}'+k);return (e.text or '').strip() if e is not None else ''
            title=val('title');link=val('link');date=val('pubDate') or val('published') or val('updated') or val('date')
            if not link:
                e=node.find('{*}link');link=e.get('href','') if e is not None else ''
            link=urllib.parse.urljoin(url,link)
            if not title or not link.startswith('https://') or link in seen or not KEYS.search(title+' '+val('description')+' '+val('summary')):continue
            seen.add(link);items.append({'source':name,'title':title,'url':link,'date':date})
    except Exception as e:errors.append(name+': '+type(e).__name__)
if len(errors)<len(FEEDS):
    save('feeds.json',{'fetchedAt':now,'items':items[:60],'errors':errors})
else:print('All RSS feeds failed; retaining existing snapshot')
print('Market errors:',market['errors'],'RSS errors:',errors,'items:',len(items))
