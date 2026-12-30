"""Read-only provider analytics and official listing discovery; never approves articles."""
import datetime as dt
import math
import re
import urllib.parse as up
from html.parser import HTMLParser
from research_quality import clean_url, KEYS, market_rows, iso

class Listing(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current=None
        self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':
            self.current=[dict(attrs).get('href',''),[]]
    def handle_data(self,data):
        if self.current:self.current[1].append(data)
    def handle_endtag(self,tag):
        if tag=='a' and self.current:
            self.links.append(self.current)
            self.current=None

def parse_listing(raw,base,name,pattern):
    """Only explicit article links; no guessed dates from URL or collection time."""
    p=Listing()
    p.feed(raw.decode('utf-8',errors='replace'))
    seen={}
    for href,parts in p.links:
        url=clean_url(href,base)
        if not url or up.urlsplit(url).hostname!=up.urlsplit(base).hostname:continue
        if not re.fullmatch(pattern,up.urlsplit(url).path,re.I):continue
        title=' '.join(' '.join(parts).split())
        title=re.sub(r'\s*금일 등록된 게시글\s*$','',title).strip()
        if len(title)<12:continue
        # Keep longest text for duplicate article links; strip tracking/list query.
        url=up.urlunsplit((*up.urlsplit(url)[:3],'',''))
        if url not in seen or len(title)>len(seen[url]):seen[url]=title
    if not seen:raise ValueError('no_article_links')
    out=[{'source':name,'title':title,'url':url,'date':'','publishedAt':None,
          'publicationDay':None,'dateSource':None,'rawPublicationDate':'',
          'updatedRaw':None,'excerpt':'','linkStatus':'unchecked','windowStatus':'unknown'}
         for url,title in seen.items() if KEYS.search(title)]
    return out,len(seen)

def correlation(pairs):
    if len(pairs)<10:return None
    x,y=zip(*pairs)
    mx,my=sum(x)/len(x),sum(y)/len(y)
    dx,dy=[v-mx for v in x],[v-my for v in y]
    den=math.sqrt(sum(v*v for v in dx)*sum(v*v for v in dy))
    return max(-1,min(1,sum(a*b for a,b in zip(dx,dy))/den)) if den else None

def insights(market,status,now,sources):
    result={'schemaVersion':1,'generatedAt':iso(now),'metrics':{},'correlation':{},
            'note':'Rolling provider observations, not an immutable archive. Changes in supply/TVL are not net capital flows. Correlation is not causation.'}
    maps={}
    for key,metric,unit in [('stable','stableUsdTokens','tokens'),('tvl','defiTvlUsd','USD')]:
        summary=status.get('market',{}).get(key,{}).get('summary',{})
        state=summary.get('status','unavailable')
        rows,_=market_rows(market.get(key,[]),metric,sources[key],now)
        points={r['date']:r['value'] for r in rows}
        latest=summary.get('latest') or {}
        if state=='received' and (not rows or latest.get('date')!=rows[-1]['date'] or latest.get('value')!=rows[-1]['value']):state='conflict'
        changes={}
        if state=='received':
            end=dt.date.fromisoformat(rows[-1]['date'])
            for n in (1,7,30):
                prior=points.get((end-dt.timedelta(days=n)).isoformat())
                value=rows[-1]['value']
                changes[str(n)]={'delta':value-prior,'pct':(value/prior-1)*100 if prior>0 else None} if prior is not None else None
            maps[key]=points
        result['metrics'][key]={'status':state,'unit':unit,'source':sources[key],
             'latestDate':rows[-1]['date'] if rows else None,'points':rows if state=='received' else [],'changes':changes}
    if len(maps)==2:
        common=sorted(set(maps['stable']) & set(maps['tvl']))
        if common:
            end=dt.date.fromisoformat(common[-1])
            for n in (30,90):
                pairs=[]
                for day in common:
                    d=dt.date.fromisoformat(day)
                    if not end-dt.timedelta(days=n-1)<=d<=end:continue
                    prev=(d-dt.timedelta(days=1)).isoformat()
                    if all(prev in m and m[prev]>0 for m in maps.values()):
                        pairs.append(tuple(m[day]/m[prev]-1 for m in maps.values()))
                result['correlation'][str(n)]={'value':correlation(pairs),'pairs':len(pairs),'endDate':end.isoformat(),'method':'Pearson of paired consecutive UTC daily percentage changes; minimum 10 pairs'}
    return result
