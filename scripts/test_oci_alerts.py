import unittest
from oci_alerts import evaluate_alerts
def f(x,units=None,status='matched'):
    return {'status':status,'value':str(x) if not isinstance(x,bool) else x,**({'units':str(units)} if units is not None else {})}
class Alerts(unittest.TestCase):
    def test_failure(self):self.assertEqual(evaluate_alerts({'status':'failed'},None,None)[0]['code'],'OBSERVATION_FAILED')
    def test_matched_supply(self):
        o={'block':2,'fields':{'token.totalSupply()':f(101),'token.MAX_SUPPLY()':f(100)}}
        self.assertIn('SUPPLY_OVER_CAP',[a['code'] for a in evaluate_alerts({'status':'matched'},o,None)])
    def test_single_no_assertion(self):
        o={'block':2,'fields':{'token.totalSupply()':f(101,status='single'),'token.MAX_SUPPLY()':f(100)}}
        self.assertNotIn('SUPPLY_OVER_CAP',[a['code'] for a in evaluate_alerts({'status':'partial'},o,None)])
    def test_owner_change(self):
        old={'block':1,'fields':{'token.owner()':f('0x1')}}
        new={'block':2,'fields':{'token.owner()':f('0x2')}}
        self.assertIn('CONTROL_CHANGE',[a['code'] for a in evaluate_alerts({'status':'matched'},new,old)])
    def test_balance(self):
        old={'block':1,'fields':{'token.balanceOf(distributor)':f(100,100000000)}}
        new={'block':2,'fields':{'token.balanceOf(distributor)':f(90,90000000)}}
        self.assertIn('BALANCE_LARGE_MOVE',[a['code'] for a in evaluate_alerts({'status':'matched'},new,old)])
    def test_counter(self):
        o={'block':2,'fields':{'distributor.totalUnlockedMiningRewards()':f(100),'distributor.totalMiningDistributed()':f(101)}}
        self.assertIn('COUNTER_OVER_UNLOCK',[a['code'] for a in evaluate_alerts({'status':'matched'},o,None)])
    def test_same_block(self):
        old={'block':2,'fields':{'token.owner()':f('0x1')}}
        new={'block':2,'fields':{'token.owner()':f('0x2')}}
        codes=[a['code'] for a in evaluate_alerts({'status':'matched'},new,old)]
        self.assertIn('NON_ADVANCING_BLOCK',codes);self.assertNotIn('CONTROL_CHANGE',codes)
if __name__=='__main__':unittest.main()
