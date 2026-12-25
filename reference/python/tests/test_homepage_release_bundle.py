import hashlib,json,pathlib,tempfile,unittest,subprocess,sys
from arvectum_os_ref.homepage_release_bundle import prepare_source_bundle,write_new_review_bundle,sha


def fixture():
    sources={k:f'# {k}\n'.encode() for k in ('previous/renderer.py','previous/reader.py','candidate/renderer.py','candidate/reader.py')}
    old={r+'_sha256':sha(sources['previous/'+r+'.py']) for r in ('renderer','reader')}
    new={r+'_sha256':sha(sources['candidate/'+r+'.py']) for r in ('renderer','reader')}
    r={'schema':'awm.homepage.paired-release-review/1','previous':old,'candidate':new,'rollback_reference':dict(old),'mode':'OFFLINE_REVIEW_ONLY','activation':False,'compatibility_verified':False,'authority_verified':False}
    r['release_review_sha256']=sha(json.dumps(r,sort_keys=True,separators=(',',':')).encode())
    return (json.dumps(r,sort_keys=True,indent=2)+'\n').encode(),sources

class BundleTests(unittest.TestCase):
    def test_exact_reproducible(self):
        r,s=fixture();b=prepare_source_bundle(r,s)
        self.assertEqual(b,prepare_source_bundle(r,s));self.assertEqual(len(b),6)
        m=json.loads(b['BUNDLE-MANIFEST.json']);self.assertFalse(m['activation'])
        self.assertEqual(m['files'],{k:sha(v) for k,v in b.items() if k!='BUNDLE-MANIFEST.json'})
    def test_mixed_pair_fails_before_output(self):
        r,s=fixture();s['candidate/reader.py']=s['previous/reader.py']
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp)/'new';self.assertFalse(d.exists())
            with self.assertRaises(ValueError):write_new_review_bundle(d,r,s)
            self.assertFalse(d.exists())
    def test_no_overwrite(self):
        r,s=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp)/'new';digest=write_new_review_bundle(d,r,s)
            self.assertEqual(digest,sha((d/'BUNDLE-MANIFEST.json').read_bytes()))
            with self.assertRaises(FileExistsError):write_new_review_bundle(d,r,s)
            self.assertEqual({k:(d/k).read_bytes() for k in s},s)
    def test_tampered_or_duplicate_review(self):
        r,s=fixture();bad=json.loads(r);bad['activation']=True
        with self.assertRaises(ValueError):prepare_source_bundle(json.dumps(bad).encode(),s)
        with self.assertRaises(ValueError):prepare_source_bundle(b'{"activation":false,"activation":true}',s)
    def test_extra_source_rejected(self):
        r,s=fixture();s['activation.py']=b'pass\n'
        with self.assertRaises(ValueError):prepare_source_bundle(r,s)
    def test_cli(self):
        r,s=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp);(d/'review.json').write_bytes(r)
            args=[sys.executable,'-B','-m','arvectum_os_ref.homepage_release_bundle','--review',str(d/'review.json'),'--output',str(d/'out')]
            for k,v in s.items():
                p=d/k.replace('/','-');p.write_bytes(v);args+=['--'+k.replace('/','-').removesuffix('.py'),str(p)]
            result=subprocess.run(args,capture_output=True,text=True,check=True)
            self.assertFalse(json.loads(result.stdout)['activation'])

if __name__=='__main__':unittest.main()
