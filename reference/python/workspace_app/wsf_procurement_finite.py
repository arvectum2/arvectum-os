"""Private /3 policy checks for one owner-selected finite WSF-07B read.

No application composition, credential provisioning or transport discovery.
"""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import hashlib
import hmac
import re

from .wsf_procurement_standing import (
    FIELDS, LEGACY_SCHEMA, ProcurementStandingPin, SelectedProcurementSource,
    _doc, validate_pin,
)
from .wsf_procurement_tls import ProcurementTLSReceiver


SCHEMA = "arvectum.workspace.procurement-reference-policy/3"
RECEIPT = "arvectum.tender.internal-procurement-activation/3"
MODE = "finite_exact_one_record"
MAX_WINDOW = timedelta(hours=1)
SAME_SCOPE = {"scope", "credential_id", "purpose", "binding_id", "database_binding", "project_id"}
_UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|\+00:00)")
_DEAL = re.compile(r"DL-[A-Za-z0-9-]{1,60}")
_SHA = re.compile(r"[a-f0-9]{64}")


@dataclass(frozen=True, slots=True)
class ProcurementFiniteSelection:
    """Selected by reviewed application composition, never by a request.

    The existing pin tuple type is reused only for /2 framing and exact
    digests, not for standing admission. It takes a separately selected
    current source and native TLS receiver, as in the standing transport.
    """
    pin: ProcurementStandingPin
    selected_source: Callable[[], SelectedProcurementSource]
    tls: ProcurementTLSReceiver


@dataclass(frozen=True, slots=True)
class FiniteProcurementRelease:
    """Private response envelope; the fence is never part of the /1 payload."""
    payload: dict
    verify_current: Callable[[], None]


def _utc(value):
    if type(value) is not str or _UTC.fullmatch(value) is None:
        raise ValueError("finite procurement requires explicit UTC")
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("finite procurement requires UTC")
    return parsed


def within_window(now, start, end):
    return type(now) is datetime and now.utcoffset() == timedelta(0) and start <= now < end


def _pinned(raw, expected):
    if (type(raw) is not bytes or not 0 < len(raw) <= 8192
            or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected)):
        raise ValueError("finite procurement document pin mismatch")
    return _doc(raw)  # same bounded, duplicate-key/nonfinite rejecting parser


def validate_finite_policy(pin, raw, old_raw, receipt_raw, *,
                           legacy_draft, legacy_cap, now, legacy_stamp):
    """Verify exact evidence; the old policy is a scope ceiling, not authority."""
    validate_pin(pin, legacy_draft)
    current = _pinned(raw, pin.policy_sha256)
    old = _pinned(old_raw, pin.legacy_policy_sha256)
    receipt = _pinned(receipt_raw, pin.receipt_sha256)
    if (set(old) != FIELDS or old["schema"] != LEGACY_SCHEMA or old["draft_blob"] != legacy_draft
            or set(current) != FIELDS | {"admission_mode"} or current["schema"] != SCHEMA
            or current["admission_mode"] != MODE or current["draft_blob"] != pin.contract_blob
            or current["source_release"] != pin.producer_release
            or any(current[k] != old[k] for k in SAME_SCOPE)):
        raise ValueError("finite procurement scope changed")
    ids, historic = current["deal_ids"], old["deal_ids"]
    if (type(historic) is not list or not 1 <= len(historic) <= 21 or
            any(type(i) is not str or _DEAL.fullmatch(i) is None for i in historic)
            or len(set(historic)) != len(historic) or type(ids) is not list or len(ids) != 1
            or type(ids[0]) is not str or ids[0] not in historic):
        raise ValueError("finite procurement requires one previously admitted identity")
    tokens = (old["source_credential_sha256"], current["source_credential_sha256"])
    if (any(type(v) is not str or _SHA.fullmatch(v) is None for v in tokens)
            or tokens[0] == tokens[1] or current["grant_id"] == old["grant_id"]):
        raise ValueError("finite procurement requires separately scoped access")
    old_start, old_end = legacy_stamp(old["starts_at"]), legacy_stamp(old["expires_at"])
    start, end = _utc(current["starts_at"]), _utc(current["expires_at"])
    if (not old_start < old_end <= legacy_cap or old_end - old_start > timedelta(days=30)
            or not within_window(now, start, end)
            or start < old_end or end - start > MAX_WINDOW):
        raise ValueError("finite procurement window unavailable")
    expected = {
        "schema": RECEIPT, "decision": pin.decision, "producer_release": pin.producer_release,
        "producer_contract_blob": pin.producer_contract_blob,
        "producer_policy_sha256": pin.producer_policy_sha256,
        "consumer_policy_sha256": pin.policy_sha256,
        "legacy_manifest_sha256": pin.legacy_manifest_sha256,
        "admitted_count": 1, "admission_mode": MODE,
        "starts_at": current["starts_at"], "expires_at": current["expires_at"],
    }
    if type(receipt.get("admitted_count")) is not int or receipt != expected:
        raise ValueError("finite procurement paired receipt mismatch")
    return current, start, end
