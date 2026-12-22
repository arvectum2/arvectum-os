"""SF-074: stock half-open effective resolution with a bounded observation window."""
from dataclasses import replace
from datetime import timedelta
import unittest

from arvectum_os_ref.canonical_lineage import CanonicalLineage
from arvectum_os_ref.reference_context_freshness import (
    HeldReferenceContextFreshness, ReferenceContextFreshness, ReferenceContextObservation,
    check_reference_context_freshness,
)
from arvectum_os_ref.security import OrganizationScope
import test_script_first_task_context as fixtures
from test_script_first_fixture_selection import START, _id


class ReferenceContextFreshnessTests(unittest.TestCase):
    def setUp(self):
        f = fixtures.ReferenceTaskContextTests()
        f.setUp()
        self.context = f.project()
        self.contract = f.product.record
        self.knowledge = f.knowledge
        self.observed = START + timedelta(seconds=4)
        self.now = START + timedelta(seconds=8)
        self.witnesses = tuple(
            ReferenceContextObservation(citation, CanonicalLineage((source,)), self.observed,
                                        self.context.organization, self.context.task, self.context.execution,
                                        self.context.operation)
            for citation, source in zip(self.context.citations, (self.contract, self.knowledge))
        )
        self.held = HeldReferenceContextFreshness(self.context, self.witnesses, timedelta(seconds=10))

    def check(self, **overrides):
        args = dict(context=self.context, observations=self.witnesses, held=self.held, evaluated_at=self.now)
        args.update(overrides)
        return check_reference_context_freshness(**args)

    def check_source(self, *versions, **other):
        one = replace(self.witnesses[1], lineage=CanonicalLineage(versions), **other)
        witnesses = (self.witnesses[0], one)
        return self.check(observations=witnesses, held=replace(self.held, observations=witnesses))

    def test_effective_exact_proof_passes_not_latest_future_version(self):
        boundary = START + timedelta(seconds=9)
        before = replace(self.knowledge, effective_until=boundary)
        future = replace(self.knowledge, version_id=_id("fictional-knowledge-version", "future-scope-v2"),
                         predecessor_version_id=self.knowledge.version_id, effective_from=boundary)
        self.assertIs(self.check(), ReferenceContextFreshness.CURRENT_REFERENCES)
        self.assertIs(self.check_source(before, future), ReferenceContextFreshness.CURRENT_REFERENCES)

    def test_changed_missing_expired_and_ambiguously_effective_source_refused(self):
        next_version = replace(self.knowledge, version_id=_id("fictional-knowledge-version", "changed-scope-v2"),
                               predecessor_version_id=self.knowledge.version_id, effective_from=self.now)
        expired = replace(self.knowledge, effective_until=self.now)
        absent = replace(next_version, predecessor_version_id=None)
        self.assertIs(self.check_source(expired, next_version), ReferenceContextFreshness.HOLD_REVISION)
        self.assertIs(self.check_source(self.knowledge, next_version), ReferenceContextFreshness.HOLD_AMBIGUOUS)
        self.assertIs(self.check_source(absent), ReferenceContextFreshness.HOLD_REVISION)
        self.assertIs(self.check_source(expired), ReferenceContextFreshness.HOLD_STALE)
        not_yet_effective_when_read = replace(self.knowledge, effective_from=self.now)
        self.assertIs(self.check_source(not_yet_effective_when_read), ReferenceContextFreshness.HOLD_STALE)

    def test_expiry_missing_foreign_and_altered_observer_bytes_hold(self):
        one = self.witnesses[:1]
        self.assertIs(self.check(observations=one, held=replace(self.held, observations=one)),
                      ReferenceContextFreshness.HOLD_MISSING)
        self.assertIs(self.check(evaluated_at=self.observed + self.held.max_age),
                      ReferenceContextFreshness.HOLD_STALE)
        self.assertIs(self.check_source(self.knowledge, observed_at=self.now + timedelta(microseconds=1)),
                      ReferenceContextFreshness.HOLD_STALE)
        foreign = OrganizationScope(_id("organization", "another-fictional-organization"))
        for kwargs in ({"organization": foreign}, {"operation": "another-operation"},
                       {"task": self.context.execution}, {"execution": self.context.task}):
            with self.subTest(fields=tuple(kwargs)):
                self.assertIs(self.check_source(self.knowledge, **kwargs), ReferenceContextFreshness.HOLD_SCOPE)
        same_id_edit = replace(self.knowledge, payload=(("body", "altered"),))
        forged = (self.witnesses[0], replace(self.witnesses[1], lineage=CanonicalLineage((same_id_edit,))))
        self.assertIs(self.check(observations=forged), ReferenceContextFreshness.HOLD_UNVERIFIED)
