import unittest
from hashlib import sha3_256
from oci_evidence import track, notification, TRANSFER, WINDOW

TOKEN='0x'+'99'*20
DIST='0x'+'11'*20
OTHER='0x'+'22'*20
hashfn=lambda b:sha3_256(b).hexdigest()  # Fixture only; prod passes Keccak-256.
H=lambda n: '0x'+format(n,'064x')
A=lambda a:'0x'+a[2:].rjust(64,'0')
def obs(block,bal):
    return {'block':block,'hash':H(block),'providers':2,'finality':'finalized','fields':{
        'token.balanceOf(distributor)':{'status':'matched','value':str(bal)},
        'token.decimals()':{'status':'matched','value':'2'}}}
def transfer(i,src,dst,amount):
    return {'address':TOKEN,'blockNumber':hex(101),'blockHash':H(101),'logIndex':hex(i),'transactionHash':H(i+900),
            'topics':['0x'+hashfn(TRANSFER.encode()),A(src),A(dst)],'data':H(amount)}
class Evidence(unittest.TestCase):
    def setUp(self):
        self.balances={100:10000,102:9600}
        self.providers={'first':'A','second':'B'}
        self.records=[transfer(1,DIST,OTHER,500),transfer(2,OTHER,DIST,100),transfer(3,DIST,DIST,250)]
        self.fault=None
        self.previous={'latestObservation':obs(100,10000)}
    def rpc(self,url,method,params):
        if method=='eth_getBlockByNumber':
            n=int(params[0],16);return {'number':hex(n),'hash':H(n)}
        if method!='eth_getLogs':raise AssertionError(method)
        args=params[0]
        if isinstance(args['address'],list):return []
        if self.fault=='offline' and url=='B':raise ValueError('unavailable')
        out=[]
        for r in self.records:
            if int(args['fromBlock'],16)<=101<=int(args['toBlock'],16) and all(t is None or r['topics'][i]==t for i,t in enumerate(args['topics'])):
                out.append(r)
        if self.fault=='mismatch' and url=='B':return []
        return out
    def call(self,url,block,*args):return str(self.balances[block])
    def run_track(self,current=None):
        return track(self.previous,current or obs(102,9600),self.providers,self.rpc,hashfn,self.call,TOKEN,DIST)[0]
    def test_dual_source_reconciles_without_double_counting_self_transfer(self):
        d=self.run_track();self.assertEqual(d['status'],'covered')
        self.assertEqual(d['summary']['movementCount'],3);self.assertEqual(d['summary']['balanceDelta'],'-4.00')
        self.assertEqual(d['summary']['unexplainedDelta'],'0.00');self.assertEqual(d['cursor']['block'],102)
    def test_missing_and_mismatched_sources_do_not_advance(self):
        for fault,reason in [('offline','independent_sources_unavailable'),('mismatch','source_mismatch')]:
            self.fault=fault;d=self.run_track();self.assertEqual((d['status'],d['reason'],d['cursor']['block']),('coverage_gap',reason,100))
    def test_two_servers_missing_identical_logs_is_not_success(self):
        self.records=[]
        d=self.run_track();self.assertEqual((d['reason'],d['summary']['unexplainedDelta'],d['cursor']['block']),('unexplained_balance_delta','-4.00',100))
    def test_backfill_is_bounded_and_revisited(self):
        end=100+WINDOW;target=end+12
        self.balances[end]=9600
        d=self.run_track(obs(target,9600))
        self.assertEqual((d['reason'],d['cursor']['block'],d['targetBlock']),('backfill_pending',end,target))
        self.previous={'evidence':d};self.balances[target]=9600
        self.assertEqual(self.run_track(obs(target,9600))['status'],'covered')
    def test_first_baseline_no_false_success(self):
        self.previous={}
        d=self.run_track();self.assertEqual(d['status'],'baseline_pending')
    def test_snapshot_changes_notify_even_during_coverage_outage(self):
        t={'attemptedAt':'2026-12-22T01:00:00+00:00','status':'matched'}
        evidence={'status':'coverage_gap','reason':'independent_sources_unavailable'}
        change={'code':'CONTROL_CHANGE','severity':'high','field':'token.owner()','message':'change'}
        n=notification({},t,obs(102,9600),evidence,[change],[])
        self.assertEqual({e['code'] for e in n['events']},{'CONTROL_CHANGE','COVERAGE_GAP'})
        t['attemptedAt']='2026-12-22T05:00:00+00:00'
        later=notification({'notification':n},t,obs(102,9600),evidence,[],[])
        self.assertEqual(later['events'],n['events'])
        self.assertEqual(later['latestEventIds'],[n['events'][0]['id']])
if __name__=='__main__':unittest.main()
