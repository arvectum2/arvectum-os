"""Typed join of two separately attributed homepage observations.

This module does no I/O. A caller must independently admit each source and
supply its held receipt digest; equality is not authority or authentication.
"""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
import re

UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True, slots=True)
class MonitorReceipt:
    target: str
    observed_utc: str
    valid_until_utc: str
    tls: str
    http: int | None
    sha256: str


@dataclass(frozen=True, slots=True)
class VisibleMainReceipt:
    target: str
    observed_utc: str
    expected_text: str
    completeness: str
    sha256: str
    navigation_http: int | None = None
    navigation_source: str | None = None


@dataclass(frozen=True, slots=True)
class LinkedHomepage:
    target: str
    monitor: MonitorReceipt | None
    visible_main: VisibleMainReceipt | None
    held_monitor_sha256: str | None
    held_visible_sha256: str | None
    transport_sha256: str | None = None


def _instant(value):
    if type(value) is not str or not UTC.fullmatch(value):
        raise ValueError("noncanonical receipt instant")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _pinned(observed, held):
    if type(observed) is not str or not SHA.fullmatch(observed) or type(held) is not str or observed != held:
        raise ValueError("receipt not independently pinned")


def _monitor(item, held, target, evaluated):
    if item is None and held is None:
        return {"source":"AWM_STOCK_MONITOR","state":"UNKNOWN","tls":"UNKNOWN","http":None}
    if type(item) is not MonitorReceipt or item.target != target:
        raise ValueError("foreign monitoring receipt")
    _pinned(item.sha256, held)
    seen, until = _instant(item.observed_utc), _instant(item.valid_until_utc)
    if seen > evaluated or until <= seen:
        raise ValueError("invalid monitoring window")
    tls, code = item.tls, item.http
    if (type(tls) is not str or tls not in ("VERIFIED","UNTRUSTED","UNKNOWN") or
        (code is not None and (type(code) is not int or not 200 <= code <= 599 or tls != "VERIFIED"))):
        raise ValueError("HTTP without verified TLS")
    current = evaluated < until
    return {"source":"AWM_STOCK_MONITOR","state":"CURRENT" if current else "STALE",
            "tls":tls if current else "UNKNOWN","http":code if current else None,
            "observed_utc":item.observed_utc,"valid_until_utc":item.valid_until_utc,
            "observed_tls":tls,"observed_http":code,"receipt_sha256":item.sha256}


def _visible(item, held, target, started, finished):
    if item is None and held is None:
        return {"source":"SELENIUM_VISIBLE_MAIN","expected_text":"UNKNOWN","render":"UNKNOWN"}
    if type(item) is not VisibleMainReceipt or item.target != target:
        raise ValueError("foreign display receipt")
    _pinned(item.sha256, held)
    instant = _instant(item.observed_utc)
    if not started <= instant <= finished:
        raise ValueError("display receipt outside execution")
    text, completeness = item.expected_text, item.completeness
    if (type(text) is not str or text not in ("MATCH","UNKNOWN") or
        type(completeness) is not str or completeness not in ("COMPLETE","LIMITED","UNKNOWN") or
        (text == "UNKNOWN" and completeness == "COMPLETE")):
        raise ValueError("invalid display assertion")
    render = "UNKNOWN" if text == "UNKNOWN" else "PAINTED" if completeness == "COMPLETE" else "PARTIAL"
    code, source = item.navigation_http, item.navigation_source
    if not ((code is None and source is None) or
            (type(code) is int and 100 <= code <= 599 and source == "CHROMEDRIVER_COMMITTED_DOCUMENT")):
        raise ValueError("navigation evidence is not a committed browser document")
    return {"source":"SELENIUM_VISIBLE_MAIN","expected_text":text,"render":render,
            "scope":"EXPECTED_MAIN_TEXT_ONLY","completeness":completeness,
            "observed_utc":item.observed_utc,"receipt_sha256":item.sha256,
            "navigation_http":code,"navigation_source":source}


def project_linked(row, target, started, finished):
    if type(row) is not LinkedHomepage or row.target != target:
        raise ValueError("wrong homepage result target")
    before, after = _instant(started), _instant(finished)
    if after < before:
        raise ValueError("invalid execution window")
    monitor = _monitor(row.monitor, row.held_monitor_sha256, target, after)
    visible = _visible(row.visible_main, row.held_visible_sha256, target, before, after)
    if row.held_monitor_sha256 is not None and row.held_monitor_sha256 == row.held_visible_sha256:
        raise ValueError("two independent receipts required")
    result = {"target":target,"monitor":monitor,"visible_main":visible}
    raw = json.dumps(result,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
    result["evidence_sha256"] = sha256(raw).hexdigest()
    if row.transport_sha256 is not None:
        if type(row.transport_sha256) is not str or not SHA.fullmatch(row.transport_sha256):
            raise ValueError("invalid linked transport provenance")
        result["transport_receipt_sha256"] = row.transport_sha256
    return result
