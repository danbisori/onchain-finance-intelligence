"""Collect OFI public sources; produce evidence candidates, not approved articles."""
import datetime as dt
import json
import os
import pathlib
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from research_quality import fetch, parse_feed, verify_item, window_status, market_rows, summarize, feed_state, now_utc, iso, number

from ofi_insights import parse_listing, insights

ROOT=pathlib.Path(__file__).resolve().parents[1]/'data'
MARKETS={'prices':'https://coins.llama.fi/prices/current/coingecko:bitcoin,coingecko:ethereum','tvl':'https://api.llama.fi/v2/historicalChainTvl','chains':'https://api.llama.fi/v2/chains','stable':'https://stablecoins.llama.fi/stablecoincharts/all','stableAssets':'https://stablecoins.llama.fi/stablecoins','stableChains':'https://stablecoins.llama.fi/stablecoinchains'}
FEEDS={'BIS':'https://www.bis.org/doclist/all_pressrels.rss','BIS 연구':'https://www.bis.org/doclist/bis_fsi_publs.rss','ECB':'https://www.ecb.europa.eu/rss/press.html','SEC':'https://www.sec.gov/news/pressreleases.rss','한국은행 보도자료':'https://www.bok.or.kr/portal/bbs/B0000552/news.rss?menuNo=200690','한국은행 지급결제':'https://www.bok.or.kr/portal/bbs/B0000232/news.rss?menuNo=200706','금융위원회':'https://www.fsc.go.kr/about/fsc_bbs_rss/?fid=0111','FSB 연구':'https://www.fsb.org/wordpress/content_type/publications/feed/','미국 연준':'https://www.federalreserve.gov/feeds/press_all.xml','금융감독원 RSS':'https://www.fss.or.kr/fss/bbs/B0000188/rss.do'}
LISTINGS={'금융위원회 공식 목록':('https://www.fsc.go.kr/no010101',r'/no010101/\d+'),'IMF 공식 뉴스':('https://www.imf.org/en/News',r'/en/news/articles/\d{4}/\d{2}/\d{2}/[^/]+/?')}

def save(name,obj):
    ROOT.mkdir(exist_ok=True)
    path=ROOT/name;tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    tmp.replace(path)

def reject_constant(value):
    raise ValueError('non_finite_json')

def json_request(entry):
    name,url=entry
    raw,a=fetch(url)
    a.update(source=name,url=url)
    if raw is None:return name,None,a
    try:
        value=json.loads(raw,parse_constant=reject_constant)
        if name in ('tvl','stable','chains','stableChains') and not isinstance(value,list):raise ValueError('shape')
        if name in ('prices','stableAssets') and not isinstance(value,dict):raise ValueError('shape')
        if not value:raise ValueError('empty')
        return name,value,a
    except (ValueError,TypeError):
        a.update(status='failed',reason='json_schema')
        return name,None,a

def rss_request(entry):
    name,url=entry
    raw,a=fetch(url)
    a.update(source=name,url=url)
    if raw is None:return [],a
    try:
        items,count=parse_feed(raw,url,name)
        a.update(entries=count,relevantEntries=len(items))
        return items,a
    except Exception as e:
        a.update(status='failed',reason='feed_parse_'+type(e).__name__)
        return [],a

def listing_request(entry):
    name,(url,pattern)=entry
    raw,a=fetch(url)
    a.update(source=name,url=url,channel='official_listing')
    if raw is None:return [],a
    try:
        if a.get('contentType') not in ('text/html','application/xhtml+xml'):raise ValueError('not_html')
        items,count=parse_listing(raw,url,name,pattern)
        a.update(entries=count,relevantEntries=len(items))
        return items,a
    except Exception as e:
        a.update(status='failed',reason='listing_parse_'+type(e).__name__)
        return [],a

def collect():
    start=now_utc()
    market={'fetchedAt':iso(start),'errors':[]}
    status={'schemaVersion':2,'startedAt':iso(start),'windowStart':iso(start-dt.timedelta(hours=24)),'windowEnd':iso(start),'market':{},'feedSources':[]}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for key,value,a in pool.map(json_request,MARKETS.items()):
            status['market'][key]={'request':a}
            if value is None:
                market['errors'].append(key+': '+a.get('reason','failed'))
                continue
            if key in ('stable','tvl'):
                metric='stableUsdTokens' if key=='stable' else 'defiTvlUsd'
                rows,quality=market_rows(value,metric,MARKETS[key],start)
                summary=summarize(rows,start)
                status['market'][key].update(summary=summary,quality=quality)
                # Exclude a conflicting or provisional latest date from a verified daily comparison.
                if quality['conflictingDates'] and rows and quality['conflictingDates'][-1]>=rows[-1]['date']:
                    status['market'][key]['summary'].update(status='conflict',changePct=None)
                market[key]=[{'date':int(dt.datetime.fromisoformat(r['observedAt'].replace('Z','+00:00')).timestamp()),**({'tvl':r['value']} if key=='tvl' else {'totalCirculating':{'peggedUSD':r['value']}})} for r in rows]
                if status['market'][key]['summary']['status']!='received':
                    market['errors'].append(key+': '+status['market'][key]['summary']['status'])
            else:
                market[key]=value
    # Keep the existing optional RWA provider integration; collection time is NOT an observation timestamp.
    market['rwaStatus']='not_configured'
    key=os.getenv('DEFILLAMA_API_KEY','').strip()
    status['market']['rwa']={'summary':{'status':'not_configured','latest':None,'changePct':None}}
    if key:
        raw,a=fetch('https://pro-api.llama.fi/'+urllib.parse.quote(key,safe='')+'/rwa/stats',api_key=key)
        status['market']['rwa']['request']=a
        try:
            v=json.loads(raw,parse_constant=reject_constant)
            if not isinstance(v,dict) or number(v.get('totalOnChainMcap')) is None:raise ValueError('schema')
            allowed=('totalOnChainMcap','totalActiveMcap','totalDefiActiveTvl','assetCount')
            market['rwa']={k:number(v[k]) for k in allowed if k in v and number(v[k]) is not None}
            by=v.get('byCategory',{})
            market['rwa']['byCategory']={str(k):{'base':{'onChainMcap':number(x['base'].get('onChainMcap'))}} for k,x in by.items() if isinstance(x,dict) and isinstance(x.get('base'),dict)} if isinstance(by,dict) else {}
            market['rwaStatus']='received'
            status['market']['rwa']['summary']['status']='timestamp_unverified'
        except (ValueError,TypeError,AttributeError):
            market['rwaStatus']='failed'
            status['market']['rwa']['summary']['status']='failed'
            market['errors'].append('rwa: unavailable')
    # Never treat a prior successful fetch as a new one. Status is written even on complete failure.
    market['fetchedAt']=iso(now_utc())
    save('market.json',market)
    items=[]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for found,a in pool.map(rss_request,FEEDS.items()):
            items.extend(found);status['feedSources'].append(a)
        for found,a in pool.map(listing_request,LISTINGS.items()):
            items.extend(found);status['feedSources'].append(a)
    items.sort(key=lambda x:(x.get('publishedAt') or x.get('publicationDay') or '',x['url']),reverse=True)
    distinct={}
    for x in items:
        distinct.setdefault(x['url'],x)
    items=list(distinct.values())
    for x in items:x['windowStatus']=window_status(x,start-dt.timedelta(hours=24),start)
    # Check recent and undated items before old ones; bounded number of requests.
    candidates=sorted(items,key=lambda x:({'recent':3,'unknown':2,'future':1,'older':0}[x['windowStatus']],x['date']),reverse=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        checked=list(pool.map(verify_item,candidates[:24]))
    by_url={x['url']:x for x in checked}
    items=[by_url.get(x['url'],x) for x in items]
    for x in items:x['windowStatus']=window_status(x,start-dt.timedelta(hours=24),start)
    # Deduplicate by canonical document only after successful original-title comparison.
    unique={}
    for x in sorted(items,key=lambda x:x['date'],reverse=True):
        ident=x.get('canonicalUrl') if x['linkStatus']=='title_matched' else x['url']
        unique.setdefault(ident,x)
    items=list(unique.values())
    status['news']=feed_state(status['feedSources'],items)
    status['news']['checkedLinks']=len(checked)
    status['candidates']=sorted(items,key=lambda x:({'recent':3,'unknown':2,'future':1,'older':0}[x['windowStatus']],x['date']),reverse=True)[:60]
    status['finishedAt']=iso(now_utc())
    errors=[a['source']+': '+a.get('reason','failed') for a in status['feedSources'] if a['status']!='ok']
    # Homepage keeps its existing schema; only matched direct pages, no unverified home-page links.
    public_items=[x for x in items if x['linkStatus']=='title_matched' and x.get('publicationCheck')!='conflict' and x['windowStatus']!='future']
    save('feeds.json',{'fetchedAt':status['finishedAt'],'items':public_items[:60],'errors':errors,'coverage':status['news']})
    # Compact machine-readable outputs for the morning research task; no giant raw series parsing.
    compact_market={'schemaVersion':1,'generatedAt':status['finishedAt'],'metrics':{k:status['market'].get(k,{}).get('summary',{'status':'unavailable','latest':None,'previous':None,'changePct':None}) for k in ('stable','tvl','rwa')},'note':'Provider original UTC points on completed UTC dates. Not independent block-level verification. Never use stale/conflicting values as new data.'}
    compact_news={'schemaVersion':1,'generatedAt':status['finishedAt'],'windowStart':status['windowStart'],'windowEnd':status['windowEnd'],'coverage':status['news'],'sources':[{'source':a['source'],'status':a['status'],'reason':a.get('reason'),'attempts':len(a['attempts'])} for a in status['feedSources']],'items':[{k:x.get(k) for k in ('source','title','url','date','publishedAt','dateSource','publicationDay','windowStatus','linkStatus','publicationCheck','pagePublishedAt','pageTitle','canonicalUrl')} for x in status['candidates'][:30]],'note':'Candidates only; verify actual source text, event date, novelty and publication window before editorial approval.'}
    save('market-verified.json',compact_market)
    save('news-candidates.json',compact_news)
    save('research-status.json',status)
    save('market-insights.json',insights(market,status,now_utc(),MARKETS))
    print('Research quality:',status['news'],'market errors:',market['errors'])

if __name__=='__main__':
    collect()
