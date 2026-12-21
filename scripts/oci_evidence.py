"""Finalized BSC evidence. Read-only, fail closed on missing or conflicting logs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal, localcontext
from hashlib import sha256
import re

WINDOW=60000
PAGE=2000
MAX_LOGS=16000
CADENCE_MINUTES=240
STALE_MINUTES=360
HEX32=re.compile(r'0x[0-9a-f]{64}')
TRANSFER='Transfer(address,address,uint256)'
CONTROL=(
    'OwnershipTransferred(address,address)',
    'OwnershipTransferStarted(address,address)',
    'RoleGranted(bytes32,address,address)',
    'RoleRevoked(bytes32,address,address)',
    'RoleAdminChanged(bytes32,bytes32,bytes32)',
    'Upgraded(address)',
    'AdminChanged(address,address)',
    'BeaconUpgraded(address)',
    'Paused(address)',
    'Unpaused(address)',
)

def word(x):
    if not isinstance(x,str) or not HEX32.fullmatch(x.lower()):
        raise ValueError('invalid word')
    return x.lower()

def qty(x):
    if not isinstance(x,str) or not re.fullmatch(r'0x[0-9a-fA-F]{1,64}',x):
        raise ValueError('invalid quantity')
    return int(x,16)

def address_topic(x):
    y=word(x)
    if y[2:26]!='0'*24: raise ValueError('invalid indexed address')
    return '0x'+y[-40:]

def parsed(log,allowed,lo,hi):
    block=qty(log['blockNumber'])
    emitter=log['address'].lower()
    if log.get('removed') or not lo<=block<=hi or emitter not in allowed:
        raise ValueError('log outside requested range')
    topics=tuple(word(t) for t in log['topics'])
    data=log['data'].lower()
    if not topics or not re.fullmatch(r'0x(?:[0-9a-f]{2})*',data) or len(data)>8194:
        raise ValueError('invalid log payload')
    return block,qty(log['logIndex']),word(log['blockHash']),word(log['transactionHash']),emitter,topics,data

def canonical(logs,allowed,lo,hi):
    if not isinstance(logs,list) or len(logs)>=MAX_LOGS:
        raise ValueError('log limit or invalid payload')
    index={}
    for x in logs:
        k=parsed(x,allowed,lo,hi)
        key=k[:2]
        if key in index and index[key]!=k:
            raise ValueError('conflicting duplicate log')
        index[key]=k
    return tuple(index[k] for k in sorted(index))

def entries(rpc,url,lo,hi,token,dist,digest):
    addr='0x'+dist[2:].rjust(64,'0')
    transfer='0x'+digest(TRANSFER.encode())
    controls={'0x'+digest(s.encode()):s for s in CONTROL}
    all_entries={}
    for first in range(lo,hi+1,PAGE):
        last=min(first+PAGE-1,hi)
        blockrange={'fromBlock':hex(first),'toBlock':hex(last)}
        for contract,topics,allowed in [
            (token,[transfer,addr],{token}),
            (token,[transfer,None,addr],{token}),
            ([token,dist],[list(controls)],{token,dist}),
        ]:
            raw=rpc(url,'eth_getLogs',[{**blockrange,'address':contract,'topics':topics}])
            for item in canonical(raw,allowed,first,last):
                t=item[5]
                if contract==token:
                    if len(t)!=3 or t[0]!=transfer or (topics[1]==addr and t[1]!=addr) or (topics[1] is None and t[2]!=addr):
                        raise ValueError('unexpected transfer')
                    address_topic(t[1]);address_topic(t[2]);word(item[6])
                elif t[0] not in controls:
                    raise ValueError('unexpected control event')
                k=item[:2]
                if k in all_entries and all_entries[k]!=item:raise ValueError('log disagreement')
                all_entries[k]=item
            if len(all_entries)>=MAX_LOGS:raise ValueError('window exceeds record cap')
    return tuple(all_entries[k] for k in sorted(all_entries))

def compare_sources(providers,fn):
    with ThreadPoolExecutor(max_workers=min(3,max(1,len(providers)))) as pool:
        jobs={name:pool.submit(fn,url) for name,url in providers.items()}
        outcomes={}
        for name,job in jobs.items():
            try:outcomes[name]=job.result()
            except Exception:pass
    if len(outcomes)<2:return None,list(outcomes),'independent_sources_unavailable'
    vals=list(outcomes.values())
    if any(x!=vals[0] for x in vals[1:]):return None,list(outcomes),'source_mismatch'
    return vals[0],list(outcomes),None

def amount(raw,dec):
    with localcontext() as ctx:
        ctx.prec=100
        return format(Decimal(raw).scaleb(-dec),'f')

def tx_url(h):
    return 'https://bscscan.com/tx/'+word(h)

def summarize(logs,start,end,token,dist,digest,dec):
    transfer='0x'+digest(TRANSFER.encode())
    controls={'0x'+digest(s.encode()):s for s in CONTROL}
    total_in=total_out=0
    movements=[];control_events=[]
    for block,idx,block_hash,tx,emitter,topics,data in logs:
        base={'txHash':tx,'transactionUrl':tx_url(tx),'block':block,'logIndex':idx}
        if topics[0]==transfer:
            src,dst=map(address_topic,topics[1:3]);n=qty(data)
            if dst==dist:total_in+=n
            if src==dist:total_out+=n
            movements.append({**base,'from':src,'to':dst,'amount':amount(n,dec)})
        else:
            name=controls[topics[0]].split('(')[0]
            control_events.append({**base,'name':name,'contract':emitter,'topics':list(topics),'data':data})
    diff=int(end['balance'])-int(start['balance'])
    residual=diff-total_in+total_out
    return {'startBalance':amount(int(start['balance']),dec),'endBalance':amount(int(end['balance']),dec),
            'inflow':amount(total_in,dec),'outflow':amount(total_out,dec),'balanceDelta':amount(diff,dec),
            'unexplainedDelta':amount(residual,dec),'movementCount':len(movements),'controlCount':len(control_events),
            'movements':sorted(movements,key=lambda v:(Decimal(v['amount']),v['block'],v['logIndex']),reverse=True)[:30],
            'controlEvents':control_events[-30:]},control_events,residual

def track(previous,obs,providers,rpc,digest,call,token,dist):
    old=previous.get('evidence') or {}
    cursor=old.get('cursor')
    last=previous.get('latestObservation') or {}
    def state(status,reason,**args):
        return {'status':status,'reason':reason,'cursor':cursor,**args},[]
    if not obs or obs.get('providers',0)<2 or obs.get('finality')!='finalized':
        return state('coverage_gap','finalized_snapshot_unavailable')
    fields=obs['fields']
    bal=fields.get('token.balanceOf(distributor)',{});dec=fields.get('token.decimals()',{})
    if bal.get('status')!='matched' or dec.get('status')!='matched' or not 0<=int(dec['value'])<=36:
        return state('coverage_gap','matched_balance_or_decimals_unavailable')
    scale=int(dec['value']);current={'block':obs['block'],'hash':obs['hash'].lower(),'balance':bal['value'],'decimals':scale}
    bootstrap=not cursor
    if not cursor:
        b=(last.get('fields') or {}).get('token.balanceOf(distributor)',{})
        s=(last.get('fields') or {}).get('token.decimals()',{})
        if b.get('status')=='matched' and s.get('status')=='matched' and str(s.get('value'))==str(scale) and last.get('block',0)<current['block'] and last.get('hash'):
            cursor={'block':last['block'],'hash':last['hash'].lower(),'balance':b['value'],'decimals':scale}
        else:
            cursor=current
            return state('baseline_pending','first_finalized_checkpoint')
    if cursor['decimals']!=scale:
        return state('coverage_gap','decimals_changed_review_required')
    if cursor['block']==current['block'] and cursor['hash']==current['hash'] and cursor['balance']==current['balance']:
        return state('baseline_pending' if bootstrap or not old.get('summary') else 'covered','no_new_finalized_blocks',**({'summary':old['summary']} if old.get('summary') else {}))
    if cursor['block']>=current['block']:
        return state('coverage_gap','checkpoint_hash_mismatch_or_regressed')
    start=cursor
    limit=min(start['block']+WINDOW,current['block'])
    def endpoints(url):
        records=[]
        for block in (start['block'],limit):
            b=rpc(url,'eth_getBlockByNumber',[hex(block),False])
            if qty(b['number'])!=block:raise ValueError('wrong endpoint block')
            n=call(url,block,token,'balanceOf(address)','uint',dist[2:].rjust(64,'0'))
            records.append({'block':block,'hash':word(b['hash']),'balance':n,'decimals':scale})
        return records
    stamps,names,error=compare_sources(providers,endpoints)
    if error:return state('coverage_gap',error,fromBlock=start['block']+1,targetBlock=current['block'],providers=names)
    if stamps[0]!=start or (limit==current['block'] and stamps[1]!=current):
        return state('coverage_gap','checkpoint_state_mismatch',fromBlock=start['block']+1,targetBlock=current['block'],providers=names)
    end=stamps[1]
    logs,names,error=compare_sources({k:v for k,v in providers.items() if k in names},
       lambda url:entries(rpc,url,start['block']+1,limit,token,dist,digest))
    if error:return state('coverage_gap',error,fromBlock=start['block']+1,targetBlock=current['block'],providers=names)
    summary,events,residual=summarize(logs,start,end,token,dist,digest,scale)
    # Keep cursor on an unresolved range so a later observation retries it.
    if residual==0:cursor=end
    status='coverage_gap' if residual or limit<current['block'] else 'covered'
    reason='unexplained_balance_delta' if residual else ('backfill_pending' if limit<current['block'] else 'reconciled')
    return {'status':status,'reason':reason,'cursor':cursor,'fromBlock':start['block']+1,'throughBlock':limit,
            'targetBlock':current['block'],'providers':names,'summary':summary},events

def event_id(*parts):
    return 'oci-'+sha256('|'.join(str(x) for x in parts).encode()).hexdigest()[:24]

def notification(previous,attempt,obs,evidence,alerts,control_events):
    checked=attempt['attemptedAt']
    old=previous.get('notification') or {}
    prior=old.get('events') or []
    status=evidence['status']
    gap=None
    events=[]
    def make(ident,code,severity,message,**more):
        events.append({'id':ident,'code':code,'severity':severity,'message':message,'observedAt':checked,**more})
    if status=='coverage_gap':
        gap=old.get('gapSince') or checked
        make(event_id('gap',gap),'COVERAGE_GAP','warning','WFI 감시 공백: 미확인 구간 검토 필요',reason=evidence['reason'])
    if old.get('gapSince') and status=='covered':
        make(event_id('recovered',old['gapSince']),'COVERAGE_RECOVERED','info','WFI 감시 공백 복구: 대상 구간 대조 완료')
    # Confirmed matched logs can report temporary control changes that snapshots may miss.
    for ev in control_events:
        make(event_id('control-log',ev['txHash'],ev['logIndex']),'CONTROL_LOG','high','WFI 계약 통제 이벤트: '+ev['name'],
             transactionUrl=ev['transactionUrl'],block=ev['block'],contract=ev['contract'],field=None)
    # State changes without matching transaction evidence are explicitly snapshot-only.
    last=(previous.get('latestObservation') or {}).get('fields') or {}
    fields=(obs or {}).get('fields') or {}
    for a in alerts:
        code=a['code'];key=a.get('field')
        if code not in {'CONTROL_CHANGE','CLAIM_PAUSED','CLAIM_RESUMED','SUPPLY_OVER_CAP','SUPPLY_CHANGE','COUNTER_OVER_UNLOCK','COUNTER_DECREASE','BALANCE_LARGE_MOVE'}:continue
        proposed=key or 'distributor.paused()'
        left=(last.get(proposed) or {}).get('value')
        right=(fields.get(proposed) or {}).get('value')
        if code in {'CLAIM_PAUSED','SUPPLY_OVER_CAP','COUNTER_OVER_UNLOCK'}:
            base=event_id('condition',code,key)
            old_condition=(old.get('activeConditions') or {}).get(base)
            ident=old_condition or event_id(base,checked)
        else:ident=event_id('snapshot',code,key,(obs or {}).get('hash'),left,right)
        make(ident,code,'high' if code in {'CLAIM_PAUSED','CLAIM_RESUMED'} else a['severity'],
             a['message'],field=key,block=(obs or {}).get('block'),transactionUrl=None,evidence='matched_snapshot',conditionKey=base if code in {'CLAIM_PAUSED','SUPPLY_OVER_CAP','COUNTER_OVER_UNLOCK'} else None)
    active={e['conditionKey']:e['id'] for e in events if e.get('conditionKey')}
    if not obs or attempt.get('status')!='matched':
        active={**(old.get('activeConditions') or {}),**active}
    else:
        # An unavailable field does not prove a prior condition cleared.
        paused_key=event_id('condition','CLAIM_PAUSED','distributor.paused()')
        prior_pause=(old.get('activeConditions') or {}).get(paused_key)
        if prior_pause and (fields.get('distributor.paused()') or {}).get('status')!='matched':
            active[paused_key]=prior_pause
    # Retain original timestamp per ID and keep recent events for separately scheduled consumers.
    def recent(x):
        try:return (datetime.fromisoformat(checked)-datetime.fromisoformat(x['observedAt'])).total_seconds()<7*86400
        except (KeyError,ValueError,TypeError):return False
    retained={e['id']:e for e in prior if recent(e)}
    for e in events:retained.setdefault(e['id'],e)
    return {'schema':'OFI-OCI-notify-v1','checkedAt':checked,'monitorStatus':status,'gapSince':gap,
            'expectedIntervalMinutes':CADENCE_MINUTES,'staleAfterMinutes':STALE_MINUTES,
            'activeConditions':active,'latestEventIds':[e['id'] for e in events],
            'events':list(retained.values())[-120:]}
