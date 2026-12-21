"""OCI transport resilience; read-only RPC, bounded retries, no on-chain writes."""
import argparse, datetime as dt, hashlib, io, json, os, pathlib, re, tarfile, time
import urllib.request, urllib.parse, zipfile
import collect_oci as oci

MAX_JSON=2_000_000
MAX_ARCHIVE=80_000_000
STALE_HOURS=6
REPO='danbisori/onchain-finance-intelligence'
API='https://api.github.com/repos/'+REPO

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        new=super().redirect_request(req,fp,code,msg,headers,newurl)
        if new and urllib.parse.urlsplit(req.full_url).netloc != urllib.parse.urlsplit(newurl).netloc:
            new.remove_header('Authorization')
        if urllib.parse.urlsplit(newurl).scheme!='https':
            raise ValueError('Non-HTTPS redirect')
        return new

def fetch(url,limit,token=None):
    h={'User-Agent':'OFI-OCI-resilience/1.0','Cache-Control':'no-cache'}
    if token and urllib.parse.urlsplit(url).netloc=='api.github.com':
        h.update(Authorization='Bearer '+token,Accept='application/vnd.github+json')
    req=urllib.request.Request(url,headers=h)
    with urllib.request.build_opener(SafeRedirect()).open(req,timeout=12) as r:
        raw=r.read(limit+1)
    if len(raw)>limit: raise ValueError('Response exceeds bound')
    return raw

def utc(s):
    v=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    if v.tzinfo is None: raise ValueError('Timezone missing')
    return v.astimezone(dt.timezone.utc)

def validate(d):
    if not isinstance(d,dict) or (d.get('schema'),d.get('chainId'),d.get('token'),d.get('distributor')) != ('OFI-OCI-v0.1',56,oci.TOKEN,oci.DIST):
        raise ValueError('Wrong snapshot identity')
    a=d.get('latestAttempt'); obs=d.get('latestObservation')
    if not isinstance(a,dict) or not isinstance(obs,dict) or not isinstance(d.get('latestAlerts'),list) or not isinstance(d.get('history'),list):
        raise ValueError('Snapshot incomplete')
    if type(obs.get('block')) is not int or obs['block']<=0 or not re.fullmatch(r'0x[0-9a-fA-F]{64}',str(obs.get('hash'))):
        raise ValueError('Invalid block/hash')
    if not isinstance(obs.get('fields'),dict) or not obs['fields']:raise ValueError('No fields')
    utc(a['attemptedAt']); stamp=utc(obs['timestamp'])
    if stamp>dt.datetime.now(dt.timezone.utc)+dt.timedelta(minutes=5):raise ValueError('Future observation')
    if a.get('status')=='matched' and a.get('block')!=obs['block']:raise ValueError('Attempt/observation mismatch')
    return d

def age(d):
    return (dt.datetime.now(dt.timezone.utc)-utc(d['latestObservation']['timestamp'])).total_seconds()/3600

def public():
    return validate(json.loads(fetch(oci.PREV+'?oci_probe='+str(time.time_ns()),MAX_JSON)))

def unpack(raw,digest):
    if not isinstance(digest,str) or not digest.startswith('sha256:') or hashlib.sha256(raw).hexdigest()!=digest[7:].lower():
        raise ValueError('Missing or mismatched artifact SHA-256')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members=[x for x in z.infolist() if x.filename in ('artifact.tar','artifact.tar.gz')]
        if len(members)!=1 or members[0].file_size>MAX_ARCHIVE:raise ValueError('Unexpected artifact archive')
        with tarfile.open(fileobj=io.BytesIO(z.read(members[0])),mode='r:*') as t:
            found=None
            for m in t:
                if m.name.removeprefix('./')=='data/wfi-oci.json':
                    if found is not None or not m.isfile() or m.size>MAX_JSON:raise ValueError('Invalid snapshot member')
                    found=t.extractfile(m).read(MAX_JSON+1)
            if found is None:raise ValueError('Snapshot missing')
    return validate(json.loads(found))

def artifact():
    token=os.getenv('GH_TOKEN') or os.getenv('GITHUB_TOKEN')
    if not token:raise ValueError('Artifact read credential unavailable')
    runs=json.loads(fetch(API+'/actions/workflows/publish.yml/runs?status=completed&per_page=8',MAX_JSON,token))['workflow_runs']
    for r in runs:
        if str(r['id'])==os.getenv('GITHUB_RUN_ID') or r.get('conclusion') not in ('success','failure'):continue
        try:
            items=json.loads(fetch(API+'/actions/runs/'+str(r['id'])+'/artifacts?per_page=100',MAX_JSON,token))['artifacts']
            expected='github-pages-'+str(r['id'])+'-'+str(r['run_attempt'])
            for a in items:
                if a.get('expired') or a.get('name')!=expected:continue
                url=API+'/actions/artifacts/'+str(a['id'])+'/zip'
                d=unpack(fetch(url,MAX_ARCHIVE,token),a.get('digest'))
                return d,{'runId':r['id'],'artifactId':a['id'],'digest':a['digest'],'runUrl':r['html_url'],'runConclusion':r.get('conclusion')}
        except Exception:continue
    raise ValueError('No verified recent artifact')

def baseline():
    paths={}
    candidates=[]
    try:
        p=public(); candidates.append(('public_json',p)); paths['public_json']={'status':'fresh' if age(p)<=STALE_HOURS else 'stale','block':p['latestObservation']['block']}
    except Exception as e:paths['public_json']={'status':'unavailable','reason':type(e).__name__}
    if not candidates or age(candidates[0][1])>STALE_HOURS:
        try:
            p,meta=artifact(); candidates.append(('verified_artifact',p));paths['verified_artifact']={'status':'fresh' if age(p)<=STALE_HOURS else 'stale','block':p['latestObservation']['block'],**meta}
        except Exception as e:paths['verified_artifact']={'status':'unavailable','reason':type(e).__name__}
    else:paths['verified_artifact']={'status':'not_needed'}
    if not candidates:return {},'none',paths
    candidates.sort(key=lambda item:(item[1]['latestObservation']['block'],utc(item[1]['latestAttempt']['attemptedAt'])),reverse=True)
    if len(candidates)>1:
        x,y=(v['latestObservation'] for _,v in candidates)
        if x['block']==y['block'] and x['hash'].lower()!=y['hash'].lower():
            paths['baseline_conflict']={'status':'conflict','block':x['block']}
            return {},'none',paths
    source,p=candidates[0]
    return p,source,paths

def run():
    p,source,paths=baseline()
    # Preserve existing alert rules and finalized same-block RPC logic.
    oci.readprev=lambda:p
    retries=[]
    for n in range(3):
        oci.main()
        d=json.loads(oci.DEST.read_text(encoding='utf-8'))
        a=d['latestAttempt']
        retries.append({k:a.get(k) for k in ('attemptedAt','status','block','providers','alertCount')})
        if a.get('status')=='matched' or (a.get('status')!='failed' and a.get('alertCount',0)>0):break
        if n<2:time.sleep(4*(n+1))
    obs=d.get('latestObservation') or {}
    current=a.get('status')=='matched' and a.get('block')==obs.get('block')
    counts={s:sum(v.get('status')==s for v in obs.get('fields',{}).values()) for s in ('matched','single','conflict','unavailable')}
    d['transportHealth']={'checkedAt':oci.now(),'baselineSource':source,'baselineAvailable':bool(p),'baselineAgeHours':round(age(p),2) if p else None,'paths':paths,'rpc':{'status':a.get('status'),'currentMatched':current,'fieldCounts':counts,'attempts':retries},'freshnessThresholdHours':STALE_HOURS,'runId':os.getenv('GITHUB_RUN_ID'),'runUrl':'https://github.com/'+REPO+'/actions/runs/'+os.environ['GITHUB_RUN_ID'] if os.getenv('GITHUB_RUN_ID') else None}
    oci.DEST.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
    print('OCI transport:',source,'baseline available:',bool(p),'RPC:',a.get('status'))

def probe():
    # After deployment, compare the actual public bytes to the locally packaged snapshot.
    expected=oci.DEST.read_bytes()
    expected_sha=hashlib.sha256(expected).hexdigest()
    for delay in (0,5,10,20,30):
        if delay:time.sleep(delay)
        try:
            raw=fetch(oci.PREV+'?oci_probe='+str(time.time_ns()),MAX_JSON)
            if hashlib.sha256(raw).hexdigest()!=expected_sha:raise ValueError('Public bytes differ')
            d=validate(json.loads(raw))
            if age(d)>STALE_HOURS:raise ValueError('Stale observation')
            a=d['latestAttempt']
            if a.get('status')!='matched':raise ValueError('RPC not matched')
            print('OCI public verification: exact bytes, fresh matched block',d['latestObservation']['block'])
            return
        except Exception as e: print('OCI public verification retry:',type(e).__name__,str(e)[:160])
    raise SystemExit('OCI public verification failed; inspect deployment / RPC. No infinite rerun.')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--probe',action='store_true')
    probe() if ap.parse_args().probe else run()
