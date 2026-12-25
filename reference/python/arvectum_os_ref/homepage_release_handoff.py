"""Reference adapter: one AWM pair review -> one fixed OS release handoff.

This module is inert. It neither authenticates a decision nor changes a host.
Only an existing authorized executor may act on a separately approved handoff.
"""
from __future__ import annotations

import hashlib
import json
import re

_SHA = re.compile(r"[0-9a-f]{64}\Z")
_ROLES = ("renderer_sha256", "reader_sha256")
_PAIR_KEYS = {"schema", "previous", "candidate", "rollback_reference", "mode",
              "activation", "compatibility_verified", "authority_verified", "release_review_sha256"}


def _digest(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _pair(value: dict, *, unknown: bool = False) -> bool:
    return (type(value) is dict and set(value) == set(_ROLES)
            and all((unknown and value[k] is None)
                    or (type(value[k]) is str and _SHA.fullmatch(value[k])) for k in _ROLES))


def prepare_handoff(review: dict) -> dict:
    """Translate an exact review record, not authority, into fixed release intent."""
    if type(review) is not dict or set(review) != _PAIR_KEYS:
        raise ValueError("unsupported pair review")
    prior, candidate = review["previous"], review["candidate"]
    if (review["schema"] != "awm.homepage.paired-release-review/1"
            or review["mode"] != "OFFLINE_REVIEW_ONLY"
            or any(review[k] is not False for k in ("activation", "compatibility_verified", "authority_verified"))
            or not _pair(prior) or not _pair(candidate) or prior == candidate
            or review["rollback_reference"] != prior):
        raise ValueError("invalid pair review contents")
    unsigned = {k: v for k, v in review.items() if k != "release_review_sha256"}
    if review["release_review_sha256"] != _digest(unsigned):
        raise ValueError("review reference mismatch")
    body = {
        "schema": "arvectum.os.awm.homepage-release-handoff/1",
        "purpose": "awm-public-homepage-observation-version-update",
        "review_sha256": review["release_review_sha256"],
        "roles": {"beelink": "renderer", "mac_mini": "reader"},
        "previous": dict(prior), "candidate": dict(candidate),
        "rollback_reference": dict(prior),
        "mode": "REFERENCE_ONLY", "authority_verified": False, "activation": False,
    }
    return {**body, "handoff_sha256": _digest(body)}


def observe_transition(review: dict, active: dict, staged: dict, *, failure_reported: bool = False) -> dict:
    """Non-authorizing state description from independently collected observations.

    Inputs are not authenticated here. Never replay a step based on this result.
    """
    handoff = prepare_handoff(review)
    if not _pair(active, unknown=True) or not _pair(staged, unknown=True) or type(failure_reported) is not bool:
        raise ValueError("invalid transition observations")
    old, new = handoff["previous"], handoff["candidate"]
    known = all(active[k] in (old[k], new[k]) for k in _ROLES)
    if not known:
        state = "STOP_UNKNOWN_ACTIVE_VERSION"
    elif failure_reported:
        state = "PREVIOUS_PAIR_MATCHED_AFTER_FAILURE" if active == old else "RECONCILE_PREVIOUS_PAIR_REQUIRED"
    elif active == old:
        if staged == new:
            state = "STAGED_AWAIT_EXISTING_RELEASE_DECISION"
        elif any(staged[k] is None for k in _ROLES):
            state = "AWAIT_STAGING_OBSERVATIONS"
        else:
            state = "STOP_STAGING_MISMATCH"
    elif active == new:
        state = "CANDIDATE_PAIR_MATCHED_AWAIT_REAL_VERIFICATION"
    else:
        state = "STOP_PARTIAL_TRANSITION"
    evidence = {"handoff_sha256": handoff["handoff_sha256"], "active": dict(active),
                "staged": dict(staged), "failure_reported": failure_reported, "state": state,
                "rollback_reference": dict(old), "observations_authenticated": False, "operational_go": False}
    return {**evidence, "observation_sha256": _digest(evidence)}
