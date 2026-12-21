import datetime as dt
import unittest
from unittest.mock import patch
from research_quality import *

NOW=dt.datetime(2026,12,22,1,tzinfo=UTC)
SRC='https://api.llama.fi/v2/historicalChainTvl'
def t(day):return int(dt.datetime(2026,12,day,tzinfo=UTC).timestamp())
def row(day,value):return {'date':t(day),'tvl':value}
class QualityTests(unittest.TestCase):
    def test_utc(self):
        self.assertEqual(parse_pub('2026-12-21T10:00:00+09:00'),('2026-12-21','2026-12-21T01:00:00Z'))
        self.assertEqual(parse_pub('Mon, 21 Dec 2026 10:00:00 +0900')[1],'2026-12-21T01:00:00Z')
    def test_no_invented_time(self):
        self.assertEqual(parse_pub('2026-12-21'),('2026-12-21',None))
        self.assertEqual(parse_pub('2026-12-21T10:00:00'),('2026-12-21',None))
    def test_url(self):
        self.assertIsNone(clean_url('https://sec.gov.evil.example/a'))
        self.assertIsNone(clean_url('https://www.sec.gov@evil.example/a'))
        self.assertIsNone(clean_url('', 'https://www.sec.gov/feed'))
        self.assertEqual(clean_url('http://www.sec.gov/a?utm_source=z&id=7#x'),'https://www.sec.gov/a?id=7')
    def test_atom_updated_only(self):
        raw=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Digital asset settlement</title><link href="https://www.sec.gov/a"/><updated>2026-12-21T22:00:00Z</updated></entry></feed>'
        items,count=parse_feed(raw,'https://www.sec.gov/rss','SEC')
        self.assertEqual(count,1);self.assertIsNone(items[0]['publishedAt'])
    def test_feed_korean(self):
        raw='<rss><channel><item><title>스테이블코인 지급결제</title><link>https://www.bok.or.kr/a</link><pubDate>Mon, 21 Dec 2026 18:00:00 +0900</pubDate></item></channel></rss>'.encode()
        items,_=parse_feed(raw,'https://www.bok.or.kr/rss','BOK')
        self.assertEqual(items[0]['publishedAt'],'2026-12-21T09:00:00Z')
    def test_market_order_and_provisional(self):
        rows,q=market_rows([row(22,900),row(21,110),row(20,100),row(21,110),row(23,999)],'defiTvlUsd',SRC,NOW)
        self.assertEqual(len(rows),2)
        self.assertAlmostEqual(summarize(rows,NOW)['changePct'],10)
    def test_conflict_and_invalid(self):
        rows,q=market_rows([row(21,110),row(21,120),row(20,100),row(19,float('nan')),row(18,True)],'defiTvlUsd',SRC,NOW)
        self.assertEqual(q['conflictingDates'],['2026-12-21'])
        self.assertEqual(q['invalidRows'],2)
        self.assertIsNone(summarize(rows,NOW)['changePct'])
    def test_no_gap_fill(self):
        rows,_=market_rows([row(21,110),row(19,100)],'defiTvlUsd',SRC,NOW)
        self.assertIsNone(summarize(rows,NOW)['changePct'])
    def test_stable_units(self):
        rows,_=market_rows([{'date':str(t(21)),'totalCirculating':{'peggedUSD':'100.5','peggedEUR':42}}],'stableUsdTokens','https://stablecoins.llama.fi/stablecoincharts/all',NOW)
        self.assertEqual(rows[0]['value'],100.5);self.assertEqual(rows[0]['unit'],'tokens')
    def test_original_conflict(self):
        item={'url':'https://www.sec.gov/a','title':'Digital asset settlement','publishedAt':'2026-12-21T09:00:00Z','publicationDay':'2026-12-21'}
        def fake(url,**kw):
            return b'<html><h1>Digital asset settlement</h1><meta property="article:published_time" content="2026-12-20T09:00:00Z"></html>',{'contentType':'text/html','finalUrl':url}
        self.assertEqual(verify_item(item,fake)['publicationCheck'],'conflict')
    def test_generic_page(self):
        item={'url':'https://www.sec.gov/a','title':'Digital asset settlement'}
        def fake(url,**kw):return b'<html><title>SEC homepage</title></html>',{'contentType':'text/html','finalUrl':'https://www.sec.gov/'}
        self.assertEqual(verify_item(item,fake)['linkStatus'],'title_or_url_mismatch')
    def test_feed_states(self):
        self.assertEqual(feed_state([{'status':'ok'}],[])['status'],'no_recent_candidates')
        self.assertEqual(feed_state([{'status':'failed'}],[])['status'],'failed')
        self.assertEqual(feed_state([{'status':'ok'},{'status':'failed'}],[])['status'],'partial')
    def test_retry(self):
        from urllib.error import URLError
        with patch('research_quality.ur.build_opener') as factory:
            factory.return_value.open.side_effect=URLError('temporary')
            body,a=fetch(SRC,sleeper=lambda _:None)
            self.assertIsNone(body);self.assertEqual(len(a['attempts']),3)
    def test_stale(self):
        rows,_=market_rows([row(18,100),row(19,110)],'defiTvlUsd',SRC,NOW)
        self.assertEqual(summarize(rows,NOW)['status'],'stale')
        self.assertIsNone(summarize(rows,NOW)['changePct'])
if __name__=='__main__':unittest.main()
