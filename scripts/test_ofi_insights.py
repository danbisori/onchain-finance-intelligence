import datetime as dt
import unittest
from ofi_insights import parse_listing, insights, correlation
from research_quality import market_rows,summarize
UTC=dt.timezone.utc
class Tests(unittest.TestCase):
    def test_listing(self):
        raw='<a href="/no010101/12345?curPage=1">금융권 블록체인 활용 및 디지털 금융 서비스</a><a href="/no010101">금융권 블록체인 홈페이지</a><a href="https://www.sec.gov/no010101/12345">금융권 블록체인 외부</a>'.encode()
        items,n=parse_listing(raw,'https://www.fsc.go.kr/no010101','FSC',r'/no010101/\d+')
        self.assertEqual(n,1);self.assertEqual(items[0]['url'],'https://www.fsc.go.kr/no010101/12345')
        self.assertIsNone(items[0]['publishedAt'])
    def test_empty_listing(self):
        with self.assertRaises(ValueError):parse_listing(b'<html>blocked</html>','https://www.fsc.go.kr/no010101','FSC',r'/no010101/\d+')
    def fixture(self):
        now=dt.datetime(2026,12,30,tzinfo=UTC)
        source={'stable':'https://stablecoins.llama.fi/stablecoincharts/all','tvl':'https://api.llama.fi/v2/historicalChainTvl'}
        market={'stable':[],'tvl':[]}
        for i in range(1,30):
            stamp=int(dt.datetime(2026,12,i,tzinfo=UTC).timestamp())
            market['stable'].append({'date':stamp,'totalCirculating':{'peggedUSD':100+i*i}})
            market['tvl'].append({'date':stamp,'tvl':200+2*i*i})
        status={'market':{k:{'summary':summarize(market_rows(market[k],metric,source[k],now)[0],now)} for k,metric in [('stable','stableUsdTokens'),('tvl','defiTvlUsd')]}}
        return market,status,now,source
    def test_changes_and_correlation(self):
        m,s,n,src=self.fixture();r=insights(m,s,n,src)
        self.assertEqual(r['metrics']['stable']['changes']['7']['delta'],29**2-22**2)
        self.assertIsNone(r['metrics']['stable']['changes']['30'])
        self.assertAlmostEqual(r['correlation']['30']['value'],1)
    def test_stale(self):
        m,s,n,src=self.fixture();s['market']['stable']['summary']['status']='stale'
        r=insights(m,s,n,src);self.assertEqual(r['metrics']['stable']['points'],[]);self.assertEqual(r['correlation'],{})
    def test_gap(self):
        m,s,n,src=self.fixture();m['stable'].pop(21)
        r=insights(m,s,n,src);self.assertIsNone(r['metrics']['stable']['changes']['7'])
        self.assertEqual(r['correlation']['30']['pairs'],26)
    def test_constant_and_small(self):
        self.assertIsNone(correlation([(1,2)]*12));self.assertIsNone(correlation([(1,2),(2,3)]))
if __name__=='__main__':unittest.main()
