"""Read-only backup history mask for a bounded product-contract experiment.

No product reader, queue, or storage here. The trusted product reader must hold
the exact masked fact digests independently and admit completed facts only.
No source in this contract attests a current backup or a complete recovery.
"""
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import re

SCHEMA = "arvectum.pilot.backup-status/1"
TARGETS = tuple(f"homepage-{n:02}" for n in range(1, 6))
UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z", re.ASCII)
DAY = re.compile(r"\d{4}-\d{2}-\d{2}\Z", re.ASCII)
LABEL = re.compile(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}\Z", re.ASCII)
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
DIMENSIONS = {
    "CAPTURE_FILES": ("capture", ("UTC",)),
    "PAIR_PRESENT": ("capture", ("PROVIDER_LABEL",)),
    "VERIFIED_FILES_READBACK": ("files_readback", ("UTC",)),
    "VERIFIED_DB_INTEGRITY": ("db_integrity", ("UTC",)),
    "ISOLATED_FILES_ONLY": ("restore", ("UTC",)),
    "ISOLATED_HOMEPAGE_ONLY": ("restore", ("DATE_ONLY",)),
}


@dataclass(frozen=True, slots=True)
class Fact:
    target: str
    kind: str
    clock: str
    when: str
    source_sha256: str


def _utc(value):
    if type(value) is not str or not UTC.fullmatch(value):
        raise ValueError("invalid UTC time")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _hex(value):
    return type(value) is str and DIGEST.fullmatch(value) is not None


def _masked(fact):
    return (json.dumps(asdict(fact), sort_keys=True, separators=(",", ":"),
                       ensure_ascii=True) + "\n").encode("ascii")


def project_backup_status(target, as_of_utc, facts=(), held=()):
    """One fixed site's historical facets, never adaptive capture/restore."""
    if type(target) is not str or target not in TARGETS:
        raise ValueError("foreign backup status target")
    as_of = _utc(as_of_utc)
    if type(facts) is not tuple or type(held) is not tuple or not len(facts) == len(held) <= 4:
        raise ValueError("exact bounded fact bindings required")
    history = dict.fromkeys(("capture", "files_readback", "db_integrity", "restore"))
    for fact, pin in zip(facts, held, strict=True):
        if (type(fact) is not Fact or any(type(v) is not str for v in
                (fact.target, fact.kind, fact.clock, fact.when, fact.source_sha256)) or
                fact.target != target or not _hex(fact.source_sha256) or not _hex(pin) or
                fact.kind not in DIMENSIONS or len(fact.when) > 20):
            raise ValueError("invalid or foreign backup fact")
        dimension, allowed_clocks = DIMENSIONS[fact.kind]
        if fact.clock not in allowed_clocks or history[dimension] is not None:
            raise ValueError("unsupported clock or duplicate backup facet")
        if fact.clock == "UTC":
            if _utc(fact.when) > as_of:
                raise ValueError("future backup fact")
        elif fact.clock == "DATE_ONLY":
            if not DAY.fullmatch(fact.when):
                raise ValueError("invalid historical date")
            if date.fromisoformat(fact.when) > as_of.date() + timedelta(days=1):
                raise ValueError("future historical date")
        else:
            if not LABEL.fullmatch(fact.when):
                raise ValueError("invalid provider label")
            if datetime.strptime(fact.when, "%d.%m.%Y %H:%M").date() > as_of.date() + timedelta(days=1):
                raise ValueError("future provider label")
        if sha256(_masked(fact)).hexdigest() != pin:
            raise ValueError("masked backup fact differs from held receipt")
        history[dimension] = {"kind":fact.kind,"clock":fact.clock,"when":fact.when,
                              "receipt_sha256":pin}
    return {"schema":SCHEMA,"target":target,"as_of_utc":as_of_utc,
            "current_backup":"UNKNOWN","current_restore":"UNKNOWN","history":history}

@dataclass(frozen=True, slots=True)
class PinnedHistory:
    target: str
    facts: tuple[Fact, ...]
    held_fact_sha256: tuple[str, ...]


def project_backup_batch(as_of_utc, histories=()):
    """One operation for all predeclared targets, without changing site admission."""
    if type(histories) is not tuple or len(histories) > len(TARGETS):
        raise ValueError("bounded backup cohort required")
    by_target = {}
    for row in histories:
        if (type(row) is not PinnedHistory or type(row.target) is not str or
                row.target not in TARGETS or row.target in by_target):
            raise ValueError("foreign or duplicate backup target")
        by_target[row.target] = row
    results = []
    for site in TARGETS:
        row = by_target.get(site, PinnedHistory(site, (), ()))
        result = project_backup_status(site, as_of_utc, row.facts, row.held_fact_sha256)
        result["source_state"] = "HISTORY_ONLY" if any(result["history"].values()) else "UNKNOWN"
        results.append(result)
    return {"schema":"arvectum.pilot.backup-status-batch/1","as_of_utc":as_of_utc,
            "results":results}
