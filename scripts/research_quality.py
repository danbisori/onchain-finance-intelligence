"""Bounded, read-only OFI data quality helpers; no publication or secret logging."""
import datetime as dt
import email.utils
import html
import json
import math
import re
import time
import urllib.error
import urllib.parse as up
import urllib.request as ur
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

UTC = dt.timezone.utc
LIMIT = 15_000_000
KEYS = re.compile(r'\b(stablecoins?|tokeni[sz]\w*|tokenis\w*|tokeniz\w*|digital assets?|crypto\w*|blockchain|distributed ledger|digital euro|digital currenc\w*|payments?|settlement|fintech|artificial intelligence|banking innovation|CBDC|DeFi|Web3|RWA)\b|스테이블코인|디지털\s*(?:자산|화폐|금융)|가상\s*자산|토큰|블록체인|분산원장|지급결제|전자금융|핀테크|인공지능|AI\s*에이전트|AI\s*결제|AI\s*agent', re.I)
DOMAINS = ('bis.org','ecb.europa.eu','sec.gov','bok.or.kr','fsc.go.kr','fsb.org','federalreserve.gov','llama.fi','fss.or.kr','imf.org')
TRACK = {'fbclid','gclid','mc_cid','mc_eid'}

def clean_url(raw, base=None):
    try:
        if not isinstance(raw,str) or not raw.strip():return None
        p=up.urlsplit(up.urljoin(base or '', raw.strip()))
        host=(p.hostname or '').lower()
        if p.scheme not in ('https','http') or p.username or p.password or p.port not in (None,80,443):
            return None
        if not any(host==d or host.endswith('.'+d) for d in DOMAINS):
            return None
        q=up.urlencode([(k,v) for k,v in up.parse_qsl(p.query,keep_blank_values=True) if not k.lower().startswith('utm_') and k.lower() not in TRACK])
        return up.urlunsplit(('https',host,p.path or '/',q,''))
    except (ValueError,AttributeError,TypeError):
        return None

class RestrictedRedirect(ur.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dest=clean_url(newurl)
        if not dest:
            raise ValueError('redirect_domain')
        return super().redirect_request(req,fp,code,msg,headers,dest)

def iso(d):
    return d.astimezone(UTC).isoformat().replace('+00:00','Z')

def now_utc():
    return dt.datetime.now(UTC)

def fetch(url, *, api_key=None, attempts=3, timeout=12, sleeper=time.sleep):
    """Return bytes and audit status. Never return credentials, raw exception messages or body on failure."""
    target=clean_url(url)
    audit={'attempts':[], 'status':'failed','checkedAt':iso(now_utc())}
    if not target:
        audit['reason']='url_not_allowed'
        return None,audit
    # Redirects cannot carry the API key to a third party: authenticated requests do not follow them.
    class NoRedirect(ur.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):
            raise ValueError('authenticated_redirect')
    opener=ur.build_opener(NoRedirect() if api_key else RestrictedRedirect())
    for i in range(attempts):
        start=now_utc()
        entry={'attempt':i+1,'at':iso(start)}
        retry=True
        try:
            headers={'User-Agent':'OFI Research Collector/2.1 (public financial research)','Accept':'application/json, application/rss+xml, application/atom+xml, text/html, application/xml;q=0.9,*/*;q=0.5'}
            if api_key:
                headers['x-api-key']=api_key
            with opener.open(ur.Request(target,headers=headers),timeout=timeout) as r:
                final=clean_url(r.geturl())
                if not final:
                    raise ValueError('redirect_domain')
                body=r.read(LIMIT+1)
                if len(body)>LIMIT:
                    raise ValueError('response_too_large')
                if not body:
                    raise ValueError('empty_response')
                entry.update(status='ok',httpStatus=r.status)
                audit['attempts'].append(entry)
                audit.update(status='ok',checkedAt=iso(now_utc()),contentType=r.headers.get_content_type())
                # The authenticated endpoint may contain a legacy path key; don't expose final URL.
                if not api_key:
                    audit['finalUrl']=final
                return body,audit
        except urllib.error.HTTPError as e:
            entry.update(status='failed',reason='HTTP_'+str(e.code),httpStatus=e.code)
            retry=e.code in (408,425,429,500,502,503,504)
        except (ValueError,TypeError) as e:
            entry.update(status='failed',reason='invalid_response_or_redirect')
            retry=False
        except Exception as e:
            entry.update(status='failed',reason=type(e).__name__)
        audit['attempts'].append(entry)
        audit.update(reason=entry['reason'],checkedAt=iso(now_utc()))
        if not retry or i+1>=attempts:
            break
        sleeper(min(2**i,4))
    return None,audit

def parse_pub(raw):
    """Do not infer a time zone or invent midnight for date-only values."""
    s=(raw or '').strip()
    if not s:
        return None,None
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',s):
        try: return dt.date.fromisoformat(s).isoformat(),None
        except ValueError: return None,None
    try: d=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    except ValueError:
        try: d=email.utils.parsedate_to_datetime(s)
        except (ValueError,TypeError,OverflowError): return None,None
    if d is None:
        return None,None
    return d.date().isoformat(),iso(d) if d.tzinfo is not None else None

def plain(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>',' ',s or '')).split())

def parse_feed(raw,base,name):
    root=ET.fromstring(raw)
    if root.tag.split('}')[-1].lower() not in ('rss','rdf','feed'):
        raise ValueError('not_feed')
    nodes=root.findall('.//{*}item')+root.findall('.//{*}entry')
    out=[]
    for node in nodes:
        def val(k):
            e=node.find('{*}'+k)
            return (e.text or '').strip() if e is not None else ''
        title=plain(val('title'))
        link=val('link')
        if not link:
            for e in node.findall('{*}link'):
                if e.get('rel','alternate')=='alternate' and e.get('href'):
                    link=e.get('href');break
        url=clean_url(link,base)
        # Updated is NOT publication time. RFC date and Atom published are kept separately.
        field=next((k for k in ('pubDate','published','date') if val(k)),None)
        raw_date=val(field) if field else ''
        day,stamp=parse_pub(raw_date)
        if field=='date':stamp=None  # ambiguous Dublin Core date is not publication proof
        desc=plain(val('description') or val('summary'))
        if not title or not url or not KEYS.search(title+' '+desc):
            continue
        # A feed entry may not substitute a home page for the actual article.
        if up.urlsplit(url).path in ('','/') and not up.urlsplit(url).query:
            continue
        out.append({'source':name,'title':title,'url':url,'date':stamp or day or '',
                    'publishedAt':stamp,'publicationDay':day,'dateSource':field,
                    'rawPublicationDate':raw_date,'updatedRaw':val('updated') or None,
                    'excerpt':desc[:500],'linkStatus':'unchecked','windowStatus':'unknown'})
    return out,len(nodes)

class PageMeta(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title='';self.h1='';self.og='';self.dates=[];self.canonical=None;self.tag=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('title','h1'): self.tag=tag
        if tag=='meta':
            name=(a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
            v=a.get('content','')
            if name in ('article:published_time','datepublished','date_published','publication_date','dc.date.issued','citation_publication_date'):
                self.dates.append(v)
            if name=='og:title':self.og=v
        if tag=='link' and 'canonical' in a.get('rel','').lower().split():
            self.canonical=a.get('href')
        if tag=='time' and a.get('itemprop','').lower()=='datepublished':
            self.dates.append(a.get('datetime',''))
    def handle_endtag(self,tag):
        if tag==self.tag:self.tag=None
    def handle_data(self,data):
        if self.tag=='title':self.title+=data
        elif self.tag=='h1':self.h1+=data

def norm(s):
    return re.sub(r'[\W_]+','',plain(s).lower())

def title_matches(title, page):
    a=norm(title)
    return len(a)>=8 and any(a in b or (len(b)>=12 and b in a) for b in map(norm,[page.og,page.h1,page.title]))

def window_status(item, start, end):
    p=item.get('publishedAt')
    if not p:return 'unknown'
    d=dt.datetime.fromisoformat(p.replace('Z','+00:00'))
    return 'future' if d>end else 'recent' if d>start else 'older'

def verify_item(item, fetcher=fetch):
    raw, audit=fetcher(item['url'],attempts=2)
    x=dict(item)
    x['linkAudit']=audit
    x['linkStatus']='failed'
    if raw is None:return x
    if audit.get('contentType') not in ('text/html','application/xhtml+xml'):
        x['linkStatus']='non_html_review'
        return x
    p=PageMeta()
    try:p.feed(raw.decode('utf-8',errors='replace'))
    except Exception:
        x['linkStatus']='parse_failed';return x
    final=audit.get('finalUrl',item['url'])
    canonical=clean_url(p.canonical,final) if p.canonical else final
    x['resolvedUrl']=final
    x['canonicalUrl']=canonical
    x['pageTitle']=plain(p.og or p.h1 or p.title)[:400]
    if not canonical or not title_matches(item['title'],p):
        x['linkStatus']='title_or_url_mismatch';return x
    # No generic landing page or different canonical document may be treated as matched.
    if up.urlsplit(canonical).path in ('','/') and not up.urlsplit(canonical).query:
        x['linkStatus']='generic_landing';return x
    x['linkStatus']='title_matched'
    explicit=[parse_pub(v) for v in p.dates]
    page_days={d for d,t in explicit if d}
    page_times={t for d,t in explicit if t}
    x['pagePublishedAt']=next(iter(page_times)) if len(page_times)==1 else None
    x['pagePublicationDays']=sorted(page_days)
    x['publicationCheck']='feed_only'
    if len(page_days)>1 or len(page_times)>1:
        x['publicationCheck']='conflict'
    elif page_times and x.get('publishedAt') and page_times!={x['publishedAt']}:
        x['publicationCheck']='conflict'
    elif page_days and x.get('publicationDay') and x['publicationDay'] not in page_days:
        x['publicationCheck']='conflict'
    elif page_times:
        x['publishedAt']=next(iter(page_times));x['date']=x['publishedAt']
        x['dateSource']='article_metadata'
        x['publicationCheck']='page_timestamp'
    elif page_days:
        x['publicationCheck']='page_date_only'
    # Even matching metadata is not a factual/editorial approval.
    return x

def number(v):
    if isinstance(v,bool) or not isinstance(v,(int,float,str)):return None
    try:n=float(v)
    except (ValueError,TypeError,OverflowError):return None
    return n if math.isfinite(n) and n>=0 else None

def market_rows(raw,metric,source,now):
    """Only original midnight UTC points from completed UTC dates, no interpolation."""
    if not isinstance(raw,list):raise ValueError('series_not_list')
    today=now.astimezone(UTC).date()
    points={};conflicts=set();invalid=0
    for x in raw:
        if not isinstance(x,dict):
            invalid+=1;continue
        t=number(x.get('date'))
        if t is None or t<=0 or t>=4102444800 or t%86400:
            invalid+=1;continue
        d=dt.datetime.fromtimestamp(t,UTC)
        if d.date()>=today:continue
        v=number(x.get('tvl') if metric=='defiTvlUsd' else (x.get('totalCirculating') or {}).get('peggedUSD') if isinstance(x.get('totalCirculating'),dict) else None)
        if v is None:invalid+=1;continue
        day=d.date().isoformat()
        if day in points and points[day]['value']!=v:conflicts.add(day)
        points[day]={'metric':metric,'date':day,'observedAt':iso(d),'value':v,'unit':'USD' if metric=='defiTvlUsd' else 'tokens','source':source}
    for d in conflicts:points.pop(d,None)
    rows=sorted(points.values(),key=lambda x:x['date'])[-120:]
    return rows,{'invalidRows':invalid,'conflictingDates':sorted(conflicts)}

def summarize(rows,now):
    if not rows:return {'status':'unavailable','latest':None,'previous':None,'changePct':None}
    end=rows[-1]
    day=dt.date.fromisoformat(end['date'])
    previous=next((x for x in rows if x['date']==(day-dt.timedelta(days=1)).isoformat() and x['source']==end['source'] and x['unit']==end['unit']),None)
    age=(now.astimezone(UTC).date()-day).days
    status='stale' if age>2 else 'received'
    return {'status':status,'latest':end,'previous':previous,'ageDays':age,
            'changePct':(end['value']/previous['value']-1)*100 if previous and previous['value']>0 and status=='received' else None}

def feed_state(source_audits,items):
    """Counts describe coverage of configured feeds, not all global news."""
    ok=sum(a.get('status')=='ok' for a in source_audits)
    recent=sum(x.get('windowStatus')=='recent' for x in items)
    unknown=sum(x.get('windowStatus') in ('unknown','future') or x.get('publicationCheck')=='conflict' for x in items)
    checked=sum(x.get('windowStatus')=='recent' and x.get('linkStatus')=='title_matched' and x.get('publicationCheck')!='conflict' for x in items)
    state='failed' if not ok else 'partial' if ok<len(source_audits) or unknown or checked<recent else 'recent_candidates' if recent else 'no_recent_candidates'
    return {'status':state,'sourceCount':len(source_audits),'successfulSources':ok,'recentCandidates':recent,'titleMatchedRecent':checked,'unknownOrConflict':unknown,
            'scope':'configured_official_feeds_and_listings_only; editorial verification required'}
