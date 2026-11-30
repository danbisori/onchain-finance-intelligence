"""Evidence-based OCI rule engine; matched fields only for numeric assertions."""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
def evaluate_alerts(attempt, observation, previous):
    alerts=[]
    def add(code,severity,message,field=None):
        alerts.append({'code':code,'severity':severity,'message':message,'field':field})
    if attempt.get('status')=='failed' or not observation:
        add('OBSERVATION_FAILED','warning','이번 수집 실패: 기존 관측은 최신 상태가 아닙니다.')
        return alerts
    fields=observation.get('fields',{})
    prev=(previous or {}).get('fields',{})
    def val(k,source=fields):
        f=source.get(k,{})
        return f.get('value') if f.get('status')=='matched' else None
    def num(k,source=fields,units=False):
        f=source.get(k,{})
        if f.get('status')!='matched':return None
        try:
            x=Decimal(str(f.get('units') if units else f.get('value')))
            return x if x.is_finite() and x>=0 else None
        except (InvalidOperation,TypeError,ValueError):return None
    critical=['token.totalSupply()','token.MAX_SUPPLY()','token.balanceOf(distributor)','token.owner()','distributor.owner()','distributor.totalUnlockedMiningRewards()','distributor.totalMiningDistributed()']
    for k in critical:
        if fields.get(k,{}).get('status')!='matched':add('EVIDENCE_GAP','warning','핵심 항목 복수 RPC 일치 미확인',k)
    for k,f in fields.items():
        if f.get('status')=='conflict':add('RPC_CONFLICT','warning','동일 블록 RPC 응답 불일치',k)
    if observation.get('block',0)<=(previous or {}).get('block',-1):
        add('NON_ADVANCING_BLOCK','warning','직전 관측보다 블록이 진행하지 않음')
        prev={}
    control=['token.owner()','token.pendingOwner()','distributor.owner()','distributor.pendingOwner()','distributor.signer()','distributor.authorizedSigner()','token.runtime_code_hash','distributor.runtime_code_hash','token.erc1967_implementation','distributor.erc1967_implementation','token.erc1967_admin','distributor.erc1967_admin','distributor.blockchainMigrationTimestamp()']
    for k in control:
        old,new=val(k,prev),val(k)
        if old is not None and new is not None and old!=new:add('CONTROL_CHANGE','high','권한·코드·이전 설정 변경 관측: '+str(old)+' → '+str(new),k)
    if val('distributor.paused()') is True:add('CLAIM_PAUSED','warning','보상 청구 일시정지 상태 관측','distributor.paused()')
    if val('distributor.paused()',prev) is True and val('distributor.paused()') is False:add('CLAIM_RESUMED','info','보상 청구 재개 상태 관측')
    supply,cap=num('token.totalSupply()'),num('token.MAX_SUPPLY()')
    if supply is not None and cap is not None and supply>cap:add('SUPPLY_OVER_CAP','high','총공급량이 조회된 최대 공급량을 초과함')
    for k in ['token.totalSupply()','token.MAX_SUPPLY()']:
        old,new=num(k,prev),num(k)
        if old is not None and new is not None and old!=new:add('SUPPLY_CHANGE','high','공급량 또는 공급상한 변경: 원인 거래 검증 필요',k)
    for group in ['Mining','Referral']:
        uk='distributor.totalUnlocked'+group+'Rewards()'
        pk='distributor.total'+group+'Distributed()'
        u,p=num(uk),num(pk)
        if u is not None and p is not None and p>u:add('COUNTER_OVER_UNLOCK','high',group+' 지급 카운터가 해제 카운터를 초과함: 함수 의미 및 계약 버전 대조 필요',pk)
        for k in (uk,pk):
            old,new=num(k,prev),num(k)
            if old is not None and new is not None and new<old:add('COUNTER_DECREASE','high','누적 카운터 감소: 이전·업그레이드·정의 변경 확인 필요',k)
    b,old=num('token.balanceOf(distributor)',units=True),num('token.balanceOf(distributor)',prev,True)
    # Threshold is per comparable observation, not a daily normalized rate.
    if b is not None and old is not None and old>0:
        delta=b-old
        if abs(delta)>=Decimal(10000000) or abs(delta)/old>=Decimal('0.05'):add('BALANCE_LARGE_MOVE','warning','직전 관측 대비 잔액 변화 1천만 WFI 또는 5% 이상: 정상 배분/이전 가능, 원인 이벤트 확인','token.balanceOf(distributor)')
    rate='distributor.currentMiningRate()'
    old,new=val(rate,prev),val(rate)
    if old is not None and new is not None and old!=new:add('RATE_CHANGE','warning','조회된 보상 속도 원시값 변경: ABI 단위·반감기 정책 확인 필요',rate)
    # Compare the two explicitly conditional schedules; never infer a confirmed deviation.
    launch=num('distributor.launchTimestamp()')
    if launch is not None and 0<launch<4102444800:
        try:
            t=int(datetime.fromisoformat(observation['timestamp'].replace('Z','+00:00')).timestamp())
            oldt=int(datetime.fromisoformat(previous['timestamp'].replace('Z','+00:00')).timestamp()) if previous and prev else None
            for duration,label in [(57471264,'과거 인덱스 57,471,264초'),(63072000,'2×365일 근사')]:
                for i in range(1,4):
                    boundary=int(launch)+duration*i
                    if oldt is not None and oldt<boundary<=t:add('CONDITIONAL_HALVING_BOUNDARY','info',label+' 가정의 '+str(i)+'차 경계 통과. 실제 배포 스케줄 확정 아님')
        except (ValueError,KeyError,TypeError,OverflowError):pass
    return alerts
