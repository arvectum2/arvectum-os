"""SF-093: lost-watch regression and pure exact readback for a fictional mirror."""
from dataclasses import dataclass, replace
from enum import Enum
import re
import unittest
from unittest.mock import Mock


class _Remote(str, Enum):
    SOURCE = "source"
    MIRROR = "mirror"


@dataclass(frozen=True, slots=True)
class _HeldMirrorFixture:
    topic: str
    head: str
    baseline_main: str
    run: int


@dataclass(frozen=True, slots=True)
class _RefObservation:
    remote: _Remote
    topic: str
    head: str
    main: str


@dataclass(frozen=True, slots=True)
class _RunObservation:
    run: int
    topic: str
    head: str
    workflow: str
    status: str
    conclusion: str | None


def _sha(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def _reconcile_reference_readback(held, *, refs, workflow):
    """Review already-retrieved observations; no checkout, Git operations or resend."""
    if (
        type(held) is not _HeldMirrorFixture or held.topic != "refs/heads/fictional-sf-readback"
        or not _sha(held.head) or not _sha(held.baseline_main)
        or type(held.run) is not int or held.run < 1
        or type(refs) is not tuple or len(refs) != 2 or type(workflow) is not _RunObservation
        or not all(type(row) is _RefObservation and type(row.remote) is _Remote
                   and row.topic == held.topic and _sha(row.head) and _sha(row.main) for row in refs)
        or {row.remote for row in refs} != {_Remote.SOURCE, _Remote.MIRROR}
        or type(workflow.run) is not int or workflow.run != held.run or workflow.topic != held.topic
        or workflow.head != held.head or workflow.workflow != "mirror-to-gitverse.yml"
    ):
        return "HOLD_UNVERIFIED"
    if any((row.head, row.main) != (held.head, held.baseline_main) for row in refs):
        return "HOLD_DIVERGENCE"
    if workflow.status in ("queued", "in_progress") and workflow.conclusion is None:
        return "HOLD_PENDING"
    if workflow.status == "completed" and workflow.conclusion == "success":
        return "CONFIRMED_SNAPSHOT_ONLY"
    if workflow.status == "completed" and workflow.conclusion in ("failure", "cancelled", "timed_out"):
        return "HOLD_TERMINAL_NON_SUCCESS"
    return "HOLD_UNVERIFIED"


def _former_reference_flow(*, watch, read_refs):
    """Reproduce the prior lost observation without any publish callback."""
    try:
        watch()
    except TimeoutError:
        return "UNKNOWN_WATCH"
    return read_refs()


class MirrorReferenceReadbackTests(unittest.TestCase):
    def setUp(self):
        self.fixture = _HeldMirrorFixture("refs/heads/fictional-sf-readback", "1" * 40, "2" * 40, 37)
        self.refs = tuple(_RefObservation(remote, self.fixture.topic, self.fixture.head,
                                          self.fixture.baseline_main) for remote in _Remote)
        self.run_observation = _RunObservation(
            self.fixture.run, self.fixture.topic, self.fixture.head,
            "mirror-to-gitverse.yml", "completed", "success",
        )

    def decide(self, **overrides):
        args = dict(refs=self.refs, workflow=self.run_observation)
        args.update(overrides)
        return _reconcile_reference_readback(self.fixture, **args)

    def test_lost_watch_before_and_exact_independent_observations_after(self):
        watch = Mock(side_effect=TimeoutError("fixture lost observer reply"))
        refs = Mock(return_value=self.refs)
        native_run = Mock(return_value=self.run_observation)
        self.assertEqual(_former_reference_flow(watch=watch, read_refs=refs), "UNKNOWN_WATCH")
        watch.assert_called_once_with()
        refs.assert_not_called()
        self.assertEqual(self.decide(refs=refs(), workflow=native_run()), "CONFIRMED_SNAPSHOT_ONLY")
        watch.assert_called_once_with()
        refs.assert_called_once_with()
        native_run.assert_called_once_with()

    def test_matching_refs_alone_pending_or_failed_run_never_confirms(self):
        for state, conclusion, expected in (
            ("in_progress", None, "HOLD_PENDING"),
            ("queued", None, "HOLD_PENDING"),
            ("completed", "timed_out", "HOLD_TERMINAL_NON_SUCCESS"),
            ("completed", "failure", "HOLD_TERMINAL_NON_SUCCESS"),
            ("in_progress", "success", "HOLD_UNVERIFIED"),
        ):
            with self.subTest(state=state, conclusion=conclusion):
                self.assertEqual(self.decide(workflow=replace(self.run_observation, status=state,
                                                              conclusion=conclusion)), expected)
        self.assertEqual(self.decide(workflow=None), "HOLD_UNVERIFIED")

    def test_wrong_receipt_duplicate_remote_and_old_or_moved_ref_fail(self):
        source, mirror = self.refs
        for kwargs, expected in (
            ({"refs": (source, source)}, "HOLD_UNVERIFIED"),
            ({"refs": (source,)}, "HOLD_UNVERIFIED"),
            ({"refs": (source, replace(mirror, head="3" * 40))}, "HOLD_DIVERGENCE"),
            ({"refs": (source, replace(mirror, main="4" * 40))}, "HOLD_DIVERGENCE"),
            ({"workflow": replace(self.run_observation, run=38)}, "HOLD_UNVERIFIED"),
            ({"workflow": replace(self.run_observation, workflow="some-other-workflow.yml")}, "HOLD_UNVERIFIED"),
            ({"workflow": replace(self.run_observation, head="5" * 40)}, "HOLD_UNVERIFIED"),
        ):
            with self.subTest(keys=tuple(kwargs), expected=expected):
                self.assertEqual(self.decide(**kwargs), expected)
