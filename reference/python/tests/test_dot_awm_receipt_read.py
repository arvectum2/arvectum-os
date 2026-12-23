import datetime as dt,hashlib,json,os,tempfile,unittest
from pathlib import Path
from arvectum_os_ref import dot_awm_receipt_read as d,homepage_pilot_queue as q
from arvectum_os_ref.homepage_pilot_bridge import TARGETS
from arvectum_os_ref.homepage_pilot_result import MonitorReceipt,VisibleMainReceipt,LinkedHomepage
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(prefix="awm-homepage-pilot.")
        self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
        self.request="hourly-homepage-20300101t1200z"
        self.scope=q.Scope("a"*64,"b"*64,"c"*64,TARGETS,"d"*64,"e"*64)
        self.at="2030-01-01T12:08:00Z";self.clock=lambda:dt.datetime(2030,1,1,12,8,tzinfo=dt.timezone.utc)
        q.initialize(self.root);q.submit(self.root,self.request,scope=self.scope)
        self.calls=0
        def observe(targets):
            self.calls+=1
            rows=[]
            for n, target in enumerate(targets):
                m=MonitorReceipt(target,self.at,"2030-01-01T12:15:00Z","VERIFIED",200,hashlib.sha256(("monitor"+target).encode()).hexdigest())
                v=VisibleMainReceipt(target,self.at,"MATCH","LIMITED",hashlib.sha256(("display"+target).encode()).hexdigest(),200,"CHROMEDRIVER_COMMITTED_DOCUMENT")
                rows.append(LinkedHomepage(target,m,v,m.sha256,v.sha256,"f"*64))
            return tuple(rows)
        self.result=q.consume(self.root,self.request,scope=self.scope,observer=observe,clock=self.clock)
        self.assertEqual(self.result.status,"COMPLETED")
        self.raw,self.held=self.bind(self.result.receipt)
    def bind(self,receipt):
        pin=d.sha(receipt);raw=d.task(self.request,self.scope,pin)
        return raw,d.HeldRead(self.request,self.scope,pin,d.sha(raw))
    def ack(self,raw=None,held=None,readback=None):
        return json.loads(d.acknowledge(self.raw if raw is None else raw,held=self.held if held is None else held,readback=self.result if readback is None else readback))
    def test_exact_read_idempotent_no_new_claim(self):
        before=(self.root/q.DB).read_bytes()
        a=d.acknowledge(self.raw,held=self.held,readback=q.read(self.root,self.request,scope=self.scope))
        b=d.acknowledge(self.raw,held=self.held,readback=q.read(self.root,self.request,scope=self.scope))
        self.assertEqual(a,b);v=json.loads(a)
        self.assertEqual(v["status"],"COMPLETED_READBACK")
        self.assertEqual(v["result_scope"],"RECORDED_ACQUISITION_NOT_NEW_OR_CURRENT")
        self.assertFalse(v["execution_authorized"]);self.assertEqual(len(v["observations"]),5)
        self.assertEqual(v["observations"][0]["render_at_capture"],"PARTIAL")
        self.assertEqual(self.calls,1);self.assertEqual((self.root/q.DB).read_bytes(),before)
    def test_pending_and_missing_never_acquire(self):
        for status in ("ABSENT","PENDING","HOLD_NO_REPLAY","SCOPE_CONFLICT"):
            x=self.ack(readback=q.Readback(status));self.assertEqual(x["status"],"HOLD_SOURCE_UNAVAILABLE");self.assertNotIn("observations",x)
        self.assertEqual(self.calls,1)
    def test_foreign_task_and_receipt(self):
        x=json.loads(self.raw);x["operation"]="RUN_BROWSER"
        self.assertEqual(self.ack(raw=q._encoded(x))["status"],"HOLD_UNVERIFIED")
        self.assertEqual(self.ack(readback=q.Readback("COMPLETED",b"foreign"))["status"],"HOLD_UNVERIFIED")
        self.assertEqual(self.ack(held=d.HeldRead(self.request,self.scope,self.held.receipt_sha256,"0"*64))["status"],"HOLD_UNVERIFIED")
    def test_resealed_invalid_closed_result(self):
        for edit in ("foreign","wrong-target","raw-content"):
            r=json.loads(self.result.receipt)
            if edit=="foreign":r["scope"]["targets"]=["other"]
            elif edit=="wrong-target":r["observations"][0]["target"]="homepage-02"
            else:r["observations"][0]["private_content"]="fictional"
            b=q._encoded(r);raw,held=self.bind(b)
            self.assertEqual(self.ack(raw,held,q.Readback("COMPLETED",b))["status"],"HOLD_UNVERIFIED")
    def test_off_and_closed_source_scope(self):
        self.assertEqual(json.loads(d.acknowledge()),{"status":"OFF"})
        with self.assertRaises(ValueError):d.task("hourly-homepage-20300101t1201z",self.scope,self.held.receipt_sha256)
        with self.assertRaises(ValueError):d.task(self.request,q.Scope("a"*64,"b"*64,"c"*64,TARGETS),self.held.receipt_sha256)
if __name__=="__main__":unittest.main()
