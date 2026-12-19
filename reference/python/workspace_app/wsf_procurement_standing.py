"""Pure receipt checks for a separately admitted, revocable WSF-07B consumer."""
from dataclasses import dataclass
from datetime import timedelta
import hashlib
import hmac
import json
import re

HEADER = "x-arvectum-wsf07b-successor"
LEGACY_SCHEMA = "arvectum.workspace.procurement-reference-policy/1"
SCHEMA = "arvectum.workspace.procurement-reference-policy/2"
RECEIPT = "arvectum.tender.internal-procurement-activation/2"
MODE = "standing_revocable"
FIELDS = {
    "schema", "draft_blob", "scope", "credential_id", "grant_id", "purpose", "binding_id",
    "source_release", "database_binding", "deal_ids", "project_id", "starts_at", "expires_at",
    "source_credential_sha256",
}
SAME_SCOPE = {
    "scope", "credential_id", "grant_id", "purpose", "binding_id", "database_binding",
    "project_id", "source_credential_sha256",
}


@dataclass(frozen=True, slots=True)
class ProcurementStandingPin:
    """Selected by reviewed composition, never a request- or env-supplied capability."""

    contract_blob: str
    decision: str
    policy_sha256: str
    producer_release: str
    producer_contract_blob: str
    producer_policy_sha256: str
    receipt_sha256: str
    legacy_policy_sha256: str
    legacy_manifest_sha256: str

    def wire(self) -> str:
        return ":".join((
            "2", self.producer_release, self.producer_contract_blob,
            self.producer_policy_sha256, self.policy_sha256,
        ))


@dataclass(frozen=True, slots=True)
class SelectedProcurementSource:
    """Observation from an independently qualified process/route selector."""

    release: str
    contract_blob: str
    policy_sha256: str
    path: str


def _matches(value, pattern):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def _doc(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= 8192:
        raise ValueError("unbounded standing document")

    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("duplicate document key")
            result[key] = value
        return result

    def invalid_number(_):
        raise ValueError("nonfinite JSON")

    obj = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid_number)
    if type(obj) is not dict:
        raise ValueError("standing document is not an object")
    return obj


def validate_pin(pin, legacy_draft):
    if type(pin) is not ProcurementStandingPin:
        raise ValueError("explicit standing pin required")
    if (not all(_matches(value, r"[a-f0-9]{40}") for value in (
            pin.contract_blob, pin.producer_release, pin.producer_contract_blob))
            or legacy_draft in (pin.contract_blob, pin.producer_contract_blob)
            or not _matches(pin.decision, r"[A-Z0-9-]{12,160}")
            or not all(_matches(value, r"[a-f0-9]{64}") for value in (
                pin.policy_sha256, pin.producer_policy_sha256, pin.receipt_sha256,
                pin.legacy_policy_sha256, pin.legacy_manifest_sha256))):
        raise ValueError("standing pin shape")


def validate_policy(pin, raw, old_raw, receipt_raw, *, legacy_draft, legacy_cap, now, stamp):
    validate_pin(pin, legacy_draft)
    for value, expected in ((raw, pin.policy_sha256), (old_raw, pin.legacy_policy_sha256),
                            (receipt_raw, pin.receipt_sha256)):
        if type(value) is not bytes or not 0 < len(value) <= 8192:
            raise ValueError("unbounded standing document")
        if not hmac.compare_digest(hashlib.sha256(value).hexdigest(), expected):
            raise ValueError("standing document pin mismatch")
    policy, old, receipt = map(_doc, (raw, old_raw, receipt_raw))
    if (set(old) != FIELDS or old["schema"] != LEGACY_SCHEMA
            or old["draft_blob"] != legacy_draft
            or set(policy) != FIELDS | {"admission_mode"} or policy["schema"] != SCHEMA
            or policy["draft_blob"] != pin.contract_blob
            or policy["source_release"] != pin.producer_release
            or policy["admission_mode"] != MODE or policy["expires_at"] is not None
            or any(policy[k] != old[k] for k in SAME_SCOPE)):
        raise ValueError("standing policy changed its admitted scope")
    for doc in (policy, old):
        ids = doc["deal_ids"]
        if (type(ids) is not list or len(ids) != 12
                or any(not _matches(value, r"DL-[A-Za-z0-9-]{1,60}") for value in ids)
                or len(set(ids)) != 12):
            raise ValueError("invalid standing identity set")
    if set(policy["deal_ids"]) != set(old["deal_ids"]):
        raise ValueError("standing identity set changed")
    old_start, old_end = stamp(old["starts_at"]), stamp(old["expires_at"])
    if (not old_start < old_end <= legacy_cap or old_end-old_start > timedelta(days=30)
            or now.utcoffset() != timedelta(0)
            or not old_start <= stamp(policy["starts_at"]) <= now):
        raise ValueError("standing interval mismatch")
    expected = {
        "schema": RECEIPT, "decision": pin.decision, "producer_release": pin.producer_release,
        "producer_contract_blob": pin.producer_contract_blob,
        "producer_policy_sha256": pin.producer_policy_sha256,
        "consumer_policy_sha256": pin.policy_sha256,
        "legacy_manifest_sha256": pin.legacy_manifest_sha256,
        "admitted_count": 12, "excluded_count": 9, "admission_mode": MODE, "expires_at": None,
    }
    if receipt != expected:
        raise ValueError("standing paired receipt mismatch")
    return policy
