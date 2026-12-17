import datetime as dt, hashlib, io, json, tarfile, unittest, zipfile
from unittest.mock import patch
import oci_resilience as r

def sample(block=100, hours=1):
    now=dt.datetime.now(dt.timezone.utc)
    return {'schema':'OFI-OCI-v0.1','chainId':56,'token':r.oci.TOKEN,'distributor':r.oci.DIST,
      'latestAttempt':{'status':'matched','block':block,'attemptedAt':now.isoformat()},
      'latestObservation':{'block':block,'hash':'0x'+'a'*64,'timestamp':(now-dt.timedelta(hours=hours)).isoformat(),'fields':{'x':{'status':'matched','value':'1'}}},'latestAlerts':[],'history':[]}

def archive(d):
    raw=json.dumps(d).encode(); t=io.BytesIO()
    with tarfile.open(fileobj=t,mode='w') as f:
        m=tarfile.TarInfo('./data/wfi-oci.json');m.size=len(raw);f.addfile(m,io.BytesIO(raw))
    z=io.BytesIO()
    with zipfile.ZipFile(z,'w') as f:f.writestr('artifact.tar',t.getvalue())
    return z.getvalue()

class Tests(unittest.TestCase):
    def test_digest(self):
        raw=archive(sample()); self.assertEqual(r.unpack(raw,'sha256:'+hashlib.sha256(raw).hexdigest())['chainId'],56)
        with self.assertRaises(ValueError):r.unpack(raw,'sha256:'+'0'*64)
    def test_identity(self):
        d=sample();d['chainId']=1
        with self.assertRaises(ValueError):r.validate(d)
    def test_fresh_public(self):
        with patch.object(r,'public',return_value=sample()),patch.object(r,'artifact') as a:
            self.assertEqual(r.baseline()[1],'public_json');a.assert_not_called()
    def test_public_down(self):
        with patch.object(r,'public',side_effect=OSError),patch.object(r,'artifact',return_value=(sample(),{})):
            self.assertEqual(r.baseline()[1],'verified_artifact')
    def test_stale_public(self):
        with patch.object(r,'public',return_value=sample(100,48)),patch.object(r,'artifact',return_value=(sample(200),{})):
            self.assertEqual(r.baseline()[0]['latestObservation']['block'],200)
    def test_both_down(self):
        with patch.object(r,'public',side_effect=OSError),patch.object(r,'artifact',side_effect=OSError):
            self.assertEqual(r.baseline()[1],'none')
    def test_conflicting_block(self):
        a=sample(100,48);b=sample(100);b['latestObservation']['hash']='0x'+'b'*64
        with patch.object(r,'public',return_value=a),patch.object(r,'artifact',return_value=(b,{})):
            self.assertEqual(r.baseline()[1],'none')
    def test_mismatched_attempt(self):
        d=sample();d['latestAttempt']['block']=101
        with self.assertRaises(ValueError):r.validate(d)
if __name__=='__main__':unittest.main()
