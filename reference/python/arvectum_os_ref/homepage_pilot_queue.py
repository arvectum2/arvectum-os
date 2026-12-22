"""One manually admitted, noncanonical public-homepage observation batch.

The product provides a separately authorised and fixed reader.  This module has
no URLs, browser/network imports, scheduler, process runner, or adapter lookup.
A scope pin binds provenance; it is not an authorization token.
"""
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from typing import Callable

from .homepage_pilot_result import LinkedHomepage, project_linked

SCHEMA = "arvectum.pilot.public-homepage/1"
DB = "homepage-pilot.sqlite3"
APPLICATION_ID = 0x41575048
TOKEN = re.compile(r"[a-z0-9][a-z0-9._/-]{0,95}\Z")
HEX = re.compile(r"[0-9a-f]{64}\Z")
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
SQL = """CREATE TABLE tasks (
    request TEXT PRIMARY KEY NOT NULL, binding BLOB NOT NULL,
    phase INTEGER NOT NULL CHECK(phase IN (0,1,2)),
    receipt BLOB, CHECK((phase=2)=(receipt IS NOT NULL))) STRICT"""


@dataclass(frozen=True, slots=True)
class Scope:
    contract_sha256: str
    source_sha256: str
    profile_sha256: str
    targets: tuple[str, ...]
    admission_sha256: str | None = None
    renderer_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class Observation:
    target: str
    observed_utc: str
    tls: str
    http: int | None
    render: str
    source_sha256: str
    transport_sha256: str | None = None


@dataclass(frozen=True, slots=True)
class Readback:
    status: str
    receipt: bytes | None = None


def _safe(value, pattern) -> bool:
    return type(value) is str and pattern.fullmatch(value) is not None


def _encoded(data) -> bytes:
    return json.dumps(data, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":")).encode("ascii") + b"\n"


def _scope(scope: Scope):
    if (type(scope) is not Scope or
        not all(_safe(value, HEX) for value in
                (scope.contract_sha256, scope.source_sha256, scope.profile_sha256)) or
        type(scope.targets) is not tuple or not 1 <= len(scope.targets) <= 5 or
        not all(_safe(value, TOKEN) for value in scope.targets) or
        len(set(scope.targets)) != len(scope.targets)):
        raise ValueError("scope")
    bound = {
        "contract_sha256": scope.contract_sha256, "source_sha256": scope.source_sha256,
        "profile_sha256": scope.profile_sha256, "targets": list(scope.targets),
    }
    if scope.admission_sha256 is not None or scope.renderer_sha256 is not None:
        if not _safe(scope.admission_sha256, HEX) or not _safe(scope.renderer_sha256, HEX):
            raise ValueError("incomplete source admission")
        bound.update(admission_sha256=scope.admission_sha256, renderer_sha256=scope.renderer_sha256)
    return bound


def _binding(request: str, scope: Scope) -> bytes:
    if not _safe(request, TOKEN) or "/" in request:
        raise ValueError("request identity")
    return _encoded({"schema": SCHEMA, "request_id": request, "scope": _scope(scope)})


def _folder(root: Path) -> None:
    if (not isinstance(root, Path) or not root.is_absolute() or
        not root.name.startswith("awm-homepage-pilot.") or root.resolve(strict=True) != root):
        raise ValueError("private pilot directory")
    meta = root.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(meta.st_mode) or meta.st_uid != os.getuid() or
        stat.S_IMODE(meta.st_mode) != 0o700):
        raise ValueError("directory ownership or mode")


def _connection(root: Path, *, write: bool):
    _folder(root)
    db = root / DB
    meta = db.stat(follow_symlinks=False)
    if (not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or
        stat.S_IMODE(meta.st_mode) != 0o600 or meta.st_nlink != 1):
        raise ValueError("file ownership or mode")
    # The caller exclusively owns the physical pilot directory. No live DB,
    # alternate URI, symlink, hardlink or new database can be selected here.
    connection = sqlite3.connect(db.as_uri() + ("?mode=rw" if write else "?mode=ro"),
                                 uri=True, isolation_level=None, timeout=1.0)
    try:
        if (connection.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,) or
            connection.execute("PRAGMA user_version").fetchone() != (1,) or
            connection.execute("SELECT sql FROM sqlite_schema WHERE name='tasks'").fetchone() != (SQL,)):
            raise ValueError("foreign or incomplete schema")
        if write:
            # Use SQLite durable transaction boundaries before invoking the reader.
            connection.execute("PRAGMA synchronous=EXTRA")
        return connection
    except BaseException:
        connection.close()
        raise


@contextmanager
def _transaction(connection):
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.rollback()
        raise


def initialize(root: Path) -> None:
    """Initialize only a new owner-only pilot store; no replacement on error."""
    _folder(root)
    db = root / DB
    fd = os.open(db, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_RDWR, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True,
                                 isolation_level=None, timeout=1.0)) as connection:
        connection.execute("PRAGMA synchronous=EXTRA")
        with _transaction(connection):
            connection.execute(SQL)
            connection.execute("PRAGMA application_id=" + str(APPLICATION_ID))
            connection.execute("PRAGMA user_version=1")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _row(connection, request):
    return connection.execute(
        "SELECT binding,phase,receipt FROM tasks WHERE request=?", (request,)
    ).fetchone()


def _view(row, binding) -> Readback:
    if row is None:
        return Readback("ABSENT")
    if row[0] != binding:
        return Readback("SCOPE_CONFLICT")
    return (Readback("PENDING") if row[1] == 0 else
            Readback("HOLD_NO_REPLAY") if row[1] == 1 else
            Readback("COMPLETED", bytes(row[2])))


def submit(root: Path, request: str, *, scope: Scope) -> Readback:
    binding = _binding(request, scope)
    with closing(_connection(root, write=True)) as conn, _transaction(conn):
        row = _row(conn, request)
        if row is not None:
            return _view(row, binding)
        if conn.execute("SELECT 1 FROM tasks WHERE phase<>2 LIMIT 1").fetchone():
            return Readback("HOLD_PREDECESSOR")
        conn.execute("INSERT INTO tasks VALUES(?,?,0,NULL)", (request, binding))
        return Readback("PENDING")


def read(root: Path, request: str, *, scope: Scope) -> Readback:
    binding = _binding(request, scope)
    with closing(_connection(root, write=False)) as conn:
        return _view(_row(conn, request), binding)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _stamp(moment: datetime) -> str:
    if (type(moment) is not datetime or moment.tzinfo != timezone.utc or
        moment.microsecond != 0):
        raise ValueError("clock")
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _result_row(row, target, started, finished):
    if (type(row) is not Observation or row.target != target or
        not _safe(row.observed_utc, UTC) or
        not started <= row.observed_utc <= finished or
        not _safe(row.source_sha256, HEX) or
        type(row.tls) is not str or row.tls not in ("VERIFIED", "UNTRUSTED", "UNKNOWN") or
        type(row.render) is not str or
        row.render not in ("PAINTED", "NO_VISIBLE_CONTENT", "PARTIAL", "UNKNOWN", "UNSUPPORTED")):
        raise ValueError("observation binding")
    datetime.fromisoformat(row.observed_utc[:-1] + "+00:00")
    if (row.http is not None and
        (type(row.http) is not int or not 100 <= row.http <= 599 or row.tls != "VERIFIED")):
        raise ValueError("HTTP evidence without verified TLS")
    if row.render in ("PAINTED", "NO_VISIBLE_CONTENT", "PARTIAL") and row.http != 200:
        raise ValueError("visible-homepage evidence without HTTPS HTTP 200")
    bounded = {
        "target": target, "observed_utc": row.observed_utc, "tls": row.tls,
        "http": row.http, "render": row.render, "evidence_sha256": row.source_sha256,
    }
    if row.transport_sha256 is not None:
        if not _safe(row.transport_sha256, HEX):
            raise ValueError("invalid receipt provenance")
        bounded["transport_receipt_sha256"] = row.transport_sha256
    return bounded


def consume(
    root: Path, request: str, *, scope: Scope,
    observer: Callable[[tuple[str, ...]], tuple[Observation | LinkedHomepage, ...]] | None,
    clock: Callable[[], datetime] = _now,
) -> Readback:
    """Durably claim once; do not replay work once dispatch might have occurred."""
    binding = _binding(request, scope)
    if not callable(observer):
        return Readback("HOLD_NO_APPROVED_ADAPTER")
    started = _stamp(clock())
    with closing(_connection(root, write=True)) as conn, _transaction(conn):
        prior = _view(_row(conn, request), binding)
        if prior.status != "PENDING":
            return prior
        conn.execute("UPDATE tasks SET phase=1 WHERE request=?", (request,))
    # Process death or any uncertainty beyond this point deliberately leaves
    # the reservation untouched, blocking this and new request IDs.
    try:
        rows = observer(scope.targets)
        finished = _stamp(clock())
        if (type(rows) is not tuple or len(rows) != len(scope.targets) or finished < started):
            raise ValueError("incomplete batch or reversed clock")
        shapes = {type(row) for row in rows}
        if shapes == {LinkedHomepage}:
            facts = [project_linked(row, target, started, finished)
                     for target, row in zip(scope.targets, rows, strict=True)]
            schema = SCHEMA + ":linked-result/1"
        elif shapes == {Observation}:
            facts = [_result_row(row, target, started, finished)
                     for target, row in zip(scope.targets, rows, strict=True)]
            schema = SCHEMA + ":result"
        else:
            raise ValueError("mixed or unsupported result schema")
        transport_pins = {fact.get("transport_receipt_sha256") for fact in facts}
        if len(transport_pins) != 1 or (scope.admission_sha256 is not None and None in transport_pins):
            raise ValueError("incomplete or mixed receipt provenance")
        if len({fact["evidence_sha256"] for fact in facts}) != len(facts):
            raise ValueError("one evidence identity reused across different targets")
        envelope = {
            "schema": schema,
            "request_id": request, "binding_sha256": sha256(binding).hexdigest(),
            "scope": _scope(scope), "started_utc": started, "finished_utc": finished,
            "observations": facts,
        }
        receipt = _encoded(envelope)
        with closing(_connection(root, write=True)) as conn, _transaction(conn):
            if _row(conn, request) != (binding, 1, None):
                raise ValueError("lost claim")
            conn.execute("UPDATE tasks SET phase=2,receipt=? WHERE request=?", (receipt, request))
    except (ValueError, OSError, sqlite3.Error, TypeError, RuntimeError):
        return Readback("HOLD_NO_REPLAY")
    return Readback("COMPLETED", receipt)
