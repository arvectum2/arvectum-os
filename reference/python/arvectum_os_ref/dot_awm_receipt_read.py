"""One Dot-owner read task over an already completed AWM homepage queue item.
No receiver, execution callback, acquisition, authority issuance or persistence.
The independently authorized product caller supplies the stock Readback.
"""
from dataclasses import dataclass
from hashlib import sha256
from datetime import datetime
import json,re
from . import homepage_pilot_queue as q
from .homepage_pilot_bridge import TARGETS
from .homepage_pilot_result import MonitorReceipt, VisibleMainReceipt, LinkedHomepage, project_linked

SCHEMA="arvectum.os.dot-awm-receipt-read/1"
OP="READ_RECORDED_AWM_HOMEPAGE_RECEIPT"
CLAIMANT="EXISTING_AWM_HOMEPAGE_QUEUE"
REQ=re.compile(r"hourly-homepage-\d{8}t\d{4}z\Z")
MAX=32768
@dataclass(frozen=True,slots=True)
class HeldRead:
    source_request_id:str
    scope:q.Scope
    receipt_sha256:str
    task_sha256:str
def sha(b):return sha256(b).hexdigest()
def need(x):
    if not x:raise ValueError("read task unverified")
def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out);out[k]=v
    return out
def doc(raw):
    need(type(raw) is bytes and 0<len(raw)<=MAX)
    v=json.loads(raw,object_pairs_hook=unique)
    need(type(v) is dict and q._encoded(v)==raw)
    return v
def task(source_request_id,scope,receipt_sha256):
    need(type(source_request_id) is str and REQ.fullmatch(source_request_id) and
         type(scope) is q.Scope and scope.targets==TARGETS and q._safe(scope.admission_sha256,q.HEX) and q._safe(scope.renderer_sha256,q.HEX) and q._safe(receipt_sha256,q.HEX))
    moment=datetime.strptime(source_request_id,"hourly-homepage-%Y%m%dt%H%Mz");need(moment.minute==0)
    # Existing admitted queue binding is the source identity, not a new write operation.
    binding=q._binding(source_request_id,scope)
    v=dict(schema=SCHEMA,origin="DOT_OWNER",operation=OP,claimant=CLAIMANT,
           source_request_id=source_request_id,source_binding_sha256=sha(binding),receipt_sha256=receipt_sha256)
    key=sha(q._encoded(v));v.update(task_id="dot-awm-read-"+key,idempotency_key=key)
    return q._encoded(v)
def admitted(raw,held):
    need(type(held) is HeldRead and q._safe(held.task_sha256,q.HEX) and sha(raw)==held.task_sha256 and
         raw==task(held.source_request_id,held.scope,held.receipt_sha256))
    return doc(raw)
def recorded_row(row,target,started,finished):
    need(type(row) is dict and row.get("target")==target)
    m,v=row["monitor"],row["visible_main"]
    need(type(m) is dict and type(v) is dict)
    mon=None
    if "receipt_sha256" in m:
        mon=MonitorReceipt(target,m["observed_utc"],m["valid_until_utc"],m["observed_tls"],m["observed_http"],m["receipt_sha256"])
    vis=None
    if "receipt_sha256" in v:
        vis=VisibleMainReceipt(target,v["observed_utc"],v["expected_text"],v["completeness"],v["receipt_sha256"],v["navigation_http"],v["navigation_source"])
    linked=LinkedHomepage(target,mon,vis,None if mon is None else mon.sha256,None if vis is None else vis.sha256,row.get("transport_receipt_sha256"))
    reproduced=project_linked(linked,target,started,finished)
    need(q._encoded(reproduced)==q._encoded(row))
    # No new availability/freshness assertion: these values belong to the recorded acquisition.
    return dict(target=target,monitor_state_at_capture=m["state"],tls_at_capture=m["tls"],http_at_capture=m["http"],
                monitor_observed_utc=m.get("observed_utc"),monitor_valid_until_utc=m.get("valid_until_utc"),
                render_at_capture=v["render"],visible_observed_utc=v.get("observed_utc"),
                navigation_http_at_capture=v.get("navigation_http"),evidence_sha256=row["evidence_sha256"])
def acknowledge(raw=None,*,held=None,readback=None):
    """Same task and same held receipt return byte-identical masked acknowledgement.
    A missing, conflicting or in-flight existing claim returns HOLD, not a new claim.
    """
    if raw is None and held is None and readback is None:return q._encoded({"status":"OFF"})
    try:
        t=admitted(raw,held)
        need(type(readback) is q.Readback)
        if readback.status!="COMPLETED":
            need(readback.receipt is None)
            return q._encoded(dict(schema=SCHEMA+":ack/1",task_id=t["task_id"],status="HOLD_SOURCE_UNAVAILABLE"))
        need(sha(readback.receipt)==held.receipt_sha256)
        r=doc(readback.receipt);binding=q._binding(held.source_request_id,held.scope)
        need(set(r)=={"schema","request_id","binding_sha256","scope","started_utc","finished_utc","observations"} and
             r["schema"]==q.SCHEMA+":linked-result/1" and r["request_id"]==held.source_request_id and
             r["binding_sha256"]==sha(binding) and r["scope"]==q._scope(held.scope))
        need(type(r["observations"]) is list and len(r["observations"])==5)
        pins={row.get("transport_receipt_sha256") for row in r["observations"] if type(row) is dict};need(len(pins)==1 and None not in pins)
        rows=[recorded_row(row,target,r["started_utc"],r["finished_utc"]) for row,target in zip(r["observations"],TARGETS,strict=True)]
        return q._encoded(dict(schema=SCHEMA+":ack/1",task_id=t["task_id"],idempotency_key=t["idempotency_key"],status="COMPLETED_READBACK",
                 claimant=CLAIMANT,source_request_id=held.source_request_id,receipt_sha256=held.receipt_sha256,
                 source_started_utc=r["started_utc"],source_finished_utc=r["finished_utc"],
                 result_scope="RECORDED_ACQUISITION_NOT_NEW_OR_CURRENT",execution_authorized=False,
                 live_site_health="NOT_ASSERTED",observations=rows))
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RecursionError):
        return q._encoded({"status":"HOLD_UNVERIFIED"})
