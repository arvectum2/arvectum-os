"""SF-075: a fresh native fixture process reconstructs held context, never work."""
from datetime import timedelta
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from arvectum_os_ref.canonical_lineage import CanonicalLineage
from arvectum_os_ref.reference_context_freshness import (
    HeldReferenceContextFreshness, ReferenceContextFreshness, ReferenceContextObservation,
    check_reference_context_freshness,
)
from arvectum_os_ref.serial_task_reference import identity_token
import test_script_first_serial_restart as native
from test_script_first_fixture_selection import START
from test_script_first_minimal_context import measure_minimal_context


def _fixture_context(root, situation):
    task, stock_scope = native._scope(root)
    raw, observed, expected, view, sources = measure_minimal_context(
        checkpoint_task=task, with_sources=True, absent_clause=situation == "missing-source",
    )
    if observed != expected or view.task != stock_scope.selected_task:
        raise ValueError("context did not bind the held checkpoint task")
    witnesses = tuple(
        ReferenceContextObservation(c, CanonicalLineage((source,)), START + timedelta(seconds=4),
                                    view.organization, view.task, view.execution, view.operation)
        for c, source in zip(view.citations, sources)
    )
    held = HeldReferenceContextFreshness(view, witnesses, timedelta(seconds=10))
    freshness = check_reference_context_freshness(
        context=view, observations=witnesses, held=held,
        evaluated_at=START + timedelta(seconds=14 if situation == "stale-context" else 8),
    )
    if freshness is not ReferenceContextFreshness.CURRENT_REFERENCES:
        raise ValueError("fixture context is no longer current")
    return {
        "task_version": identity_token(view.task.version_id),
        "execution_version": identity_token(view.execution.version_id),
        "source_versions": [identity_token(item.source.version_id) for item in view.citations],
        "context_bytes": len(raw),
        "context_sha256": sha256(raw).hexdigest(),
        "reads": len(observed),
    }


def _no_effects(event, args):
    if ((event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            or event.startswith(("socket.", "subprocess."))
            or event in {"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.link", "os.symlink",
                         "os.truncate", "os.system", "os.fork", "os.posix_spawn"}):
        raise RuntimeError("context resume fixture attempted an effect")


def _worker(mode, scratch, situation):
    root = Path(scratch)
    if mode == "author" and situation == "session-end":
        code, retained = native._author(root, situation)
        out = {"stock": retained, "context": _fixture_context(root, situation)}
    elif mode == "resume" and situation in {"session-end", "missing-source", "stale-context"}:
        sys.addaudithook(_no_effects)
        try:
            held = json.load(sys.stdin)
            if type(held) is not dict or set(held) != {"stock", "context"}:
                raise ValueError("independently held receipt missing")
            code, retained = native._resume(root, held["stock"])
            if code != 0 or retained["next_action"] != "VERIFY_EVIDENCE":
                raise ValueError("checkpoint did not verify")
            restored = _fixture_context(root, situation)
            if restored != held["context"]:
                raise ValueError("exact context receipt did not verify")
            out = {"pid": os.getpid(), "status": "RECONSTRUCTED_RECORD_ONLY", "context": restored}
        except (OSError, ValueError, KeyError):
            code, out = 2, {"pid": os.getpid(), "status": "HOLD"}
    else:
        raise SystemExit(2)
    print(json.dumps(out, sort_keys=True), flush=True)
    raise SystemExit(code)


def _run(mode, root, situation, held=None):
    loader = ("import sys;sys.path[:0]=['.','tests'];"
              "from test_script_first_context_restart import _worker;_worker(*sys.argv[1:])")
    flags = ["-O"] if sys.flags.optimize else []
    done = subprocess.run(
        [sys.executable, "-I", "-S", "-B", *flags, "-c", loader, mode, str(root), situation],
        input=json.dumps(held), text=True, capture_output=True, timeout=8, check=False,
    )
    if done.stderr:
        raise AssertionError(done.stderr)
    return done.returncode, json.loads(done.stdout)


class ReferenceContextRestartTests(unittest.TestCase):
    def test_fresh_process_only_rehydrates_exact_bounded_context_and_stops_on_missing_or_stale(self):
        with TemporaryDirectory(prefix="script-first-claim-fixture.") as temp:
            scratch = Path(temp).resolve()
            code, held = _run("author", scratch, "session-end")
            self.assertEqual(code, 0)
            self.assertEqual(held["context"]["reads"], 5)
            self.assertEqual(len(held["context"]["source_versions"]), 2)
            before = {p.name: p.read_bytes() for p in scratch.iterdir()}
            self.assertEqual(set(before), {native.CLAIM_NAME, native._CHECKPOINT})
            self.assertEqual(sha256(before[native._CHECKPOINT]).hexdigest(), held["stock"]["packet_sha"])
            code, terminal = _run("resume", scratch, "session-end", held)
            self.assertEqual((code, terminal["status"]), (0, "RECONSTRUCTED_RECORD_ONLY"))
            self.assertNotEqual(terminal["pid"], held["stock"]["pid"])
            self.assertEqual(terminal["context"], held["context"])
            if os.environ.get("ARVECTUM_REF_TEST_MEASURE") == "1":
                print(json.dumps({"SF-075": {k: terminal["context"][k] for k in
                                               ("context_bytes", "context_sha256", "reads")},
                                  "fresh_process": True}, sort_keys=True), flush=True)
            altered = {"stock": held["stock"], "context": dict(held["context"], context_sha256="0" * 64)}
            for scenario, prior in (("missing-source", held), ("stale-context", held),
                                    ("session-end", altered), ("session-end", None)):
                with self.subTest(scenario=scenario, receipt_present=prior is not None):
                    code, terminal = _run("resume", scratch, scenario, prior)
                    self.assertEqual((code, terminal["status"]), (2, "HOLD"))
                    self.assertNotIn("context", terminal)
            self.assertEqual({p.name: p.read_bytes() for p in scratch.iterdir()}, before)
