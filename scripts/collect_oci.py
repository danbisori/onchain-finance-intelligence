"""Read-only BSC snapshot. No signing, no private keys; source probes are not an ABI audit."""
import datetime as dt,json,pathlib,urllib.request,urllib.parse,concurrent.futures,decimal,os
from Crypto.Hash import keccak
from oci_alerts import evaluate_alerts
from oci_evidence import track, notification
ROOT=pathlib.Path(__file__).resolve().parents[1]
DEST=ROOT/'data'/'wfi-oci.json'
PREV='https://danbisori.github.io/onchain-finance-intelligence/data/wfi-oci.json'
TOKEN='0x90c48855bb69f9d2c261efd0d8c7f35990f2dd6f'
DIST='0x904ad7c1d9a9c22eb6028fbc888eb25cc0e9fcf2'
RPCS={'BNB Chain':'https://bsc-dataseed.bnbchain.org','PublicNode':'https://bsc-rpc.publicnode.com','dRPC':'https://bsc.drpc.org'}
# Optional separately operated archival endpoint supplied by the repository owner.
# Use it in place of the default dRPC service, not as an additional matching vote.
LOG_RPC=os.getenv('WFI_BSC_LOG_RPC_URL','').strip()
if LOG_RPC:
    u=urllib.parse.urlsplit(LOG_RPC)
    if u.scheme=='https' and u.hostname and u.hostname not in {'bsc-rpc.publicnode.com','bsc-dataseed.bnbchain.org','localhost'} and not u.username and not u.password:
        RPCS.pop('dRPC')
        RPCS['Configured log provider']=LOG_RPC
ZERO='0x'+'0'*40
SLOTS={'erc1967_implementation':'0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc','erc1967_admin':'0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103'}
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def hash_hex(b):
    h=keccak.new(digest_bits=256);h.update(b);return h.hexdigest()
def rpc(url,m,p):
    req=urllib.request.Request(url,data=json.dumps({'jsonrpc':'2.0','id':1,'method':m,'params':p}).encode(),headers={'Content-Type':'application/json','User-Agent':'OFI-readonly/1.0'})
    with urllib.request.urlopen(req,timeout=9) as res:raw=res.read(16_000_001)
    if len(raw)>16_000_000:raise ValueError('RPC response too large')
    j=json.loads(raw)
    if 'error' in j or j.get('result') is None:raise ValueError('RPC response unavailable')
    return j['result']
def header(url):
    if int(rpc(url,'eth_chainId',[]),16)!=56:raise ValueError('Wrong chain')
    b=rpc(url,'eth_getBlockByNumber',['finalized',False])
    n=int(b['number'],16)
    stamp=int(b['timestamp'],16)
    t=dt.datetime.now(dt.timezone.utc).timestamp()
    if n<=0 or not t-3600<=stamp<=t+60:raise ValueError('Finalized head age invalid')
    return n
def runparallel(inputs,fn,workers=8):
    out={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futures={ex.submit(fn,v):k for k,v in inputs.items()}
        for f in concurrent.futures.as_completed(futures):
            try:out[futures[f]]=f.result()
            except Exception:pass
    return out
def call(url,block,addr,sig,kind='uint',args=''):
    x=rpc(url,'eth_call',[{'to':addr,'data':'0x'+hash_hex(sig.encode())[:8]+args},hex(block)])
    if not isinstance(x,str) or len(x)!=66 or not x.startswith('0x'):raise ValueError('Unexpected ABI word')
    n=int(x,16)
    if kind=='address':
        if n>=2**160:raise ValueError('Invalid address')
        return '0x'+x[-40:].lower()
    if kind=='bool':
        if n not in (0,1):raise ValueError('Invalid bool')
        return bool(n)
    return str(n)
def collect(url,block):
    b=rpc(url,'eth_getBlockByNumber',[hex(block),False])
    if int(b['number'],16)!=block:raise ValueError('Wrong block')
    fields={}
    for group,addr in [('token',TOKEN),('distributor',DIST)]:
        code=rpc(url,'eth_getCode',[addr,hex(block)])
        if not code or code=='0x':raise ValueError('No contract code')
        fields[group+'.runtime_code_hash']='0x'+hash_hex(bytes.fromhex(code[2:]))
    jobs={}
    for group,addr in [('token',TOKEN),('distributor',DIST)]:
        for sig,kind in [('owner()','address'),('pendingOwner()','address')]:jobs[group+'.'+sig]=(addr,sig,kind,'')
        for k,slot in SLOTS.items():jobs[group+'.'+k]=(addr,slot,'slot','')
    for sig in ('totalSupply()','MAX_SUPPLY()','decimals()'):jobs['token.'+sig]=(TOKEN,sig,'uint','')
    jobs['token.balanceOf(distributor)']=(TOKEN,'balanceOf(address)','uint',DIST[2:].rjust(64,'0'))
    for sig,kind in [('launchTimestamp()','uint'),('totalUnlockedMiningRewards()','uint'),('totalMiningDistributed()','uint'),('totalUnlockedReferralRewards()','uint'),('totalReferralDistributed()','uint'),('paused()','bool'),('signer()','address'),('authorizedSigner()','address'),('blockchainMigrationTimestamp()','uint'),('currentMiningRate()','uint')]:jobs['distributor.'+sig]=(DIST,sig,kind,'')
    def probe(t):
        addr,sig,kind,args=t
        if kind=='slot':return rpc(url,'eth_getStorageAt',[addr,sig,hex(block)])
        return call(url,block,addr,sig,kind,args)
    fields.update(runparallel(jobs,probe,5))
    return {'hash':b['hash'],'timestamp':dt.datetime.fromtimestamp(int(b['timestamp'],16),dt.timezone.utc).isoformat(),'fields':fields}
def readprev():
    try:
        with urllib.request.urlopen(PREV,timeout=8) as r:d=json.loads(r.read(2000000))
        if d.get('schema')=='OFI-OCI-v0.1' and d.get('chainId')==56 and d.get('token')==TOKEN and d.get('distributor')==DIST:return d
    except Exception:pass
    return {}
def main():
    p=readprev();history=p.get('history',[]);history=history if isinstance(history,list) else []
    previous=p.get('latestObservation');previous=previous if isinstance(previous,dict) else None
    attempt={'attemptedAt':now(),'status':'failed','message':'Finalized RPC unavailable or block/hash mismatch'}
    obs=None
    heads=runparallel(RPCS,header,2)
    if heads:
        block=min(heads.values())
        snaps=runparallel({k:RPCS[k] for k in heads},lambda u:collect(u,block),2)
        if snaps and len({(v['hash'],v['timestamp']) for v in snaps.values()})==1:
            vals=list(snaps.values());keys=set().union(*(v['fields'] for v in vals));fields={}
            for k in keys:
                found=[v['fields'][k] for v in vals if k in v['fields']]
                if not found:fields[k]={'status':'unavailable'}
                elif any(x!=found[0] for x in found):fields[k]={'status':'conflict'}
                else:fields[k]={'status':'matched' if len(found)>=2 else 'single','value':found[0]}
            for k in ['token.totalSupply()','token.MAX_SUPPLY()','token.decimals()','token.balanceOf(distributor)','token.owner()','token.pendingOwner()','distributor.owner()','distributor.pendingOwner()','distributor.launchTimestamp()','distributor.totalUnlockedMiningRewards()','distributor.totalMiningDistributed()','distributor.totalUnlockedReferralRewards()','distributor.totalReferralDistributed()','distributor.paused()','distributor.signer()','distributor.authorizedSigner()','distributor.blockchainMigrationTimestamp()','distributor.currentMiningRate()']:fields.setdefault(k,{'status':'unavailable'})
            dec=fields['token.decimals()']
            if dec.get('status') in ('matched','single') and 0<=int(dec['value'])<=36:
                decimal.getcontext().prec=100
                scale=decimal.Decimal(10)**int(dec['value'])
                for k in ['token.totalSupply()','token.MAX_SUPPLY()','token.balanceOf(distributor)','distributor.totalUnlockedMiningRewards()','distributor.totalMiningDistributed()','distributor.totalUnlockedReferralRewards()','distributor.totalReferralDistributed()']:
                    f=fields[k]
                    if f.get('status') in ('matched','single'):f['units']=format(decimal.Decimal(f['value'])/scale,'f')
            changes=[]
            if previous and isinstance(previous.get('fields'),dict):
                for k in ['token.owner()','token.pendingOwner()','distributor.owner()','distributor.pendingOwner()','distributor.signer()','distributor.authorizedSigner()','distributor.paused()','token.runtime_code_hash','distributor.runtime_code_hash','token.erc1967_implementation','distributor.erc1967_implementation','token.totalSupply()','token.balanceOf(distributor)','distributor.totalUnlockedMiningRewards()','distributor.totalMiningDistributed()']:
                    old=previous['fields'].get(k,{});new=fields.get(k,{})
                    if old.get('status') in ('matched','single') and new.get('status') in ('matched','single') and old.get('value')!=new.get('value'):
                        changes.append(k+': '+str(old.get('units',old.get('value')))+' → '+str(new.get('units',new.get('value'))))
            obs={'block':block,'finality':'finalized','hash':vals[0]['hash'],'timestamp':vals[0]['timestamp'],'providers':len(vals),'providerNames':list(snaps),'fields':fields,'changes':changes}
            critical=['token.totalSupply()','token.balanceOf(distributor)','token.owner()','distributor.owner()','distributor.totalUnlockedMiningRewards()','distributor.totalMiningDistributed()']
            attempt.update(status='matched' if len(vals)>=2 and all(fields[k]['status']=='matched' for k in critical) else 'partial',message='Finalized block reads; field-level status distinguishes unavailable/conflict/single/matched',block=block,providers=len(vals))
            attempt['balance']=fields['token.balanceOf(distributor)'].get('units');attempt['paid']=fields['distributor.totalMiningDistributed()'].get('units')
    alerts=evaluate_alerts(attempt,obs,previous)
    attempt['alertCount']=len(alerts)
    if obs:obs['alerts']=alerts
    # Public RPC state probe and log comparison have independent completeness statuses.
    # BNB Chain public endpoints intentionally disable eth_getLogs.
    evidence,events=track(p,obs,{k:RPCS[k] for k in heads if k!='BNB Chain'},rpc,hash_hex,call,TOKEN,DIST)
    if attempt['status']!='matched' and evidence['status']=='covered':
        evidence.update(status='coverage_gap',reason='core_snapshot_incomplete')
    notices=notification(p,attempt,obs,evidence,alerts,events)
    result={'evidence':evidence,'notification':notices,'latestAlerts':alerts,'schema':'OFI-OCI-v0.1','chainId':56,'token':TOKEN,'distributor':DIST,'latestAttempt':attempt,'latestObservation':obs or previous,'history':(history+[attempt])[-120:]}
    DEST.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('OCI attempt:',attempt['status'],'block:',attempt.get('block'),'providers:',attempt.get('providers'),'alerts:',len(alerts))
if __name__=='__main__':main()
