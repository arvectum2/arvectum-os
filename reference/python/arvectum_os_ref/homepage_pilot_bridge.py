"""One fixed noncanonical homepage batch over an already authenticated pipe.

This worker has no URL, browser, network, shell, path or credential channel on
the wire. The operator independently holds the exact admission and renderer
pins. This reference does not authenticate an issuer or start a live session.
"""
from datetime import datetime
from hashlib import sha256
import json
import os
import secrets
import select
import stat
from time import monotonic

from .homepage_pilot_queue import (
    HEX, UTC, Observation, Readback, Scope, _binding, _encoded, _now, _safe,
    _stamp, consume, read, submit,
)

TARGETS = ("homepage-01", "homepage-02", "homepage-03", "homepage-04", "homepage-05")
ADMISSION = "arvectum.pilot.public-homepage:admission/1"
READY = "arvectum.pilot.public-homepage:ready/1"
RETURN = "arvectum.pilot.public-homepage:return/1"
MAX_WIRE = 8192
MAX_WINDOW_SECONDS = 180


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate JSON key")
        value[key] = item
    return value


def _document(raw):
    if type(raw) is not bytes or not 1 < len(raw) <= MAX_WIRE:
        raise ValueError("wire size")
    try:
        value = json.loads(raw.decode("ascii"), object_pairs_hook=_unique)
    except RecursionError as exc:
        raise ValueError("wire depth") from exc
    if type(value) is not dict or _encoded(value) != raw:
        raise ValueError("wire encoding")
    return value


def _instant(value):
    if not _safe(value, UTC):
        raise ValueError("window")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def _admitted(raw, held_admission, held_renderer):
    if (not _safe(held_admission, HEX) or not _safe(held_renderer, HEX) or
        type(raw) is not bytes or len(raw) > MAX_WIRE or sha256(raw).hexdigest() != held_admission):
        raise ValueError("independent admission pin")
    doc = _document(raw)
    if (set(doc) != {"schema", "request_id", "targets", "contract_sha256", "source_sha256",
                    "profile_sha256", "renderer_sha256", "not_before_utc", "expires_utc"} or
        doc["schema"] != ADMISSION or doc["targets"] != list(TARGETS) or
        doc["renderer_sha256"] != held_renderer):
        raise ValueError("scope")
    start, end = _instant(doc["not_before_utc"]), _instant(doc["expires_utc"])
    if not 0 < (end - start).total_seconds() <= MAX_WINDOW_SECONDS:
        raise ValueError("window length")
    scope = Scope(doc["contract_sha256"], doc["source_sha256"], doc["profile_sha256"],
                  TARGETS, held_admission, held_renderer)
    _binding(doc["request_id"], scope)
    return doc["request_id"], scope, start, end


def _read_line(fd, seconds):
    """Wait on one pipe with a total deadline, not a per-byte timeout."""
    if type(fd) is not int or fd < 0 or not 0 < seconds <= MAX_WINDOW_SECONDS:
        raise ValueError("environment")
    mode = os.fstat(fd).st_mode
    if not (stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)):
        raise ValueError("authenticated pipe required")
    deadline = monotonic() + seconds
    result = bytearray()
    while len(result) <= MAX_WIRE:
        left = deadline - monotonic()
        if left <= 0 or not select.select([fd], [], [], left)[0]:
            raise ValueError("return deadline")
        piece = os.read(fd, MAX_WIRE + 1 - len(result))
        if not piece:
            raise ValueError("return EOF")
        result.extend(piece)
        if b"\n" in piece:
            break
    if not result.endswith(b"\n") or result.count(b"\n") != 1 or len(result) > MAX_WIRE:
        raise ValueError("return framing")
    return bytes(result)


def _return(raw, ready):
    doc = _document(raw)
    expected = {**ready, "schema": RETURN}
    if set(doc) != set(expected) | {"observations"} or any(
        doc[key] != value for key, value in expected.items()
    ):
        raise ValueError("returned claim mismatch")
    rows = doc["observations"]
    if type(rows) is not list or len(rows) != len(TARGETS):
        raise ValueError("missing observations")
    received_sha = sha256(raw).hexdigest()
    out = []
    for target, row in zip(TARGETS, rows, strict=True):
        if (type(row) is not dict or
            set(row) != {"target", "observed_utc", "tls", "http", "render", "evidence_sha256"} or
            row["target"] != target):
            raise ValueError("returned target scope")
        out.append(Observation(target, row["observed_utc"], row["tls"], row["http"],
                               row["render"], row["evidence_sha256"], received_sha))
    return tuple(out)


def run_one(root, *, admission, held_admission, held_renderer, from_renderer_fd, to_renderer,
            clock=_now) -> Readback:
    """Write READY only after the durable Beelink claim; never reissue it."""
    try:
        request, scope, start, end = _admitted(admission, held_admission, held_renderer)
        current = clock()
        if not start <= current < end:
            return Readback("HOLD_WINDOW")
        _stamp(current)
    except (ValueError, TypeError):
        return Readback("HOLD_UNADMITTED")

    def receiver(targets):
        ready = {
            "schema": READY, "request_id": request, "targets": list(targets),
            "admission_sha256": held_admission, "renderer_sha256": held_renderer,
            "correlation": secrets.token_hex(16), "expires_utc": _stamp(end),
        }
        current = clock()
        if not start <= current < end:
            raise ValueError("claim window closed")
        framed = _encoded(ready)
        if to_renderer.write(framed) != len(framed):
            raise ValueError("partial ready")
        to_renderer.flush()
        remaining = (end - clock()).total_seconds()
        raw = _read_line(from_renderer_fd, remaining)
        if not start <= clock() < end:
            raise ValueError("expired after return")
        return _return(raw, ready)

    queued = submit(root, request, scope=scope)
    if queued.status != "PENDING":
        return queued
    return consume(root, request, scope=scope, observer=receiver, clock=clock)


def read_one(root, *, admission, held_admission, held_renderer) -> Readback:
    """Independent postflight read, even after the acquisition window closed."""
    try:
        request, scope, _, _ = _admitted(admission, held_admission, held_renderer)
    except (ValueError, TypeError):
        return Readback("HOLD_UNADMITTED")
    return read(root, request, scope=scope)
