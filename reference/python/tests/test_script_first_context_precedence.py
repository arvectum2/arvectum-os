"""SF-072 precedence with pinned fictional clauses and rejected chat/cache metadata."""
from dataclasses import replace
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_context_precedence import (
    ContextConflictState, FixtureClauseClaim, FixtureClauseValue, RejectedContextHint,
    UntrustedClauseHint, UntrustedContextKind, resolve_fixture_context_clause,
)
from arvectum_os_ref.reference_task_context import ReferenceContextCitation, ReferenceContextSourceKind
import test_script_first_task_context as fixtures
from test_script_first_fixture_selection import _id, held_fixture_review


class ReferenceContextPrecedenceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ReferenceTaskContextTests()
        self.fixture.setUp()
        self.contract, self.knowledge = self.fixture.citations
        seed = self.fixture.unused
        self.rfc = replace(seed, semantic_type="example.rfc", lifecycle_status="Accepted")
        self.rfc2 = replace(
            self.rfc, subject_id=_id("fictional-rule", "other-rfc"),
            version_id=_id("fictional-rule-version", "other-rfc-v1"),
        )
        self.high = ReferenceContextCitation(
            "R08", ReferenceContextSourceKind.RFC, GovernedVersionPin.from_record(self.rfc), "fictional.section-1",
        )
        self.high2 = replace(self.high, source=GovernedVersionPin.from_record(self.rfc2))
        self.current = self.context((self.contract, self.knowledge, self.high))
        self.claims = tuple(FixtureClauseClaim(c, FixtureClauseValue.OFF) for c in (self.contract, self.high))

    def context(self, citations):
        f = self.fixture
        execution = held_fixture_review(material_inputs=(f.task, f.knowledge, self.rfc, self.rfc2)).execution
        held = replace(f.held, execution=execution, citations=citations)
        return f.project(execution=execution, held=held, citations=citations)

    def resolve(self, **overrides):
        args = dict(current=self.current, held=self.current, requirement="R08",
                    claims=self.claims, held_claims=self.claims)
        args.update(overrides)
        return resolve_fixture_context_clause(**args)

    def test_exact_governing_precedence_and_chat_cache_never_authoritative(self):
        old = replace(self.high.source, version_id=_id("fictional-rule-version", "old-rfc"))
        hints = (
            UntrustedClauseHint(UntrustedContextKind.CACHE, old, FixtureClauseValue.REVIEW_ONLY),
            UntrustedClauseHint(UntrustedContextKind.CHAT, None, FixtureClauseValue.REVIEW_ONLY),
            UntrustedClauseHint(UntrustedContextKind.CHAT, self.high.source, FixtureClauseValue.REVIEW_ONLY),
            UntrustedClauseHint(UntrustedContextKind.CACHE, self.high.source, FixtureClauseValue.OFF),
        )
        result = self.resolve(hints=hints)
        self.assertIs(result.state, ContextConflictState.CURRENT_REFERENCE)
        self.assertEqual((result.governing_citations, result.value), ((self.high,), FixtureClauseValue.OFF))
        self.assertEqual(result.rejected_hints, (
            RejectedContextHint.STALE_OR_FOREIGN, RejectedContextHint.UNPINNED,
            RejectedContextHint.CONTRADICTS_REFERENCE, RejectedContextHint.NONCANONICAL,
        ))

    def test_conflicting_lower_or_peer_governed_claim_holds_without_any_value(self):
        changed = (replace(self.claims[0], value=FixtureClauseValue.REVIEW_ONLY), self.claims[1])
        for claims in (changed, tuple(reversed(changed))):
            result = self.resolve(claims=claims, held_claims=claims)
            self.assertIs(result.state, ContextConflictState.HOLD_CONFLICT)
            self.assertEqual(result.governing_citations, (self.high,))
            self.assertIsNone(result.value)
        ctx = self.context((self.high2, self.high, self.contract, self.knowledge))
        peer = (*self.claims, FixtureClauseClaim(self.high2, FixtureClauseValue.REVIEW_ONLY))
        result = self.resolve(current=ctx, held=ctx, claims=peer, held_claims=peer)
        self.assertIs(result.state, ContextConflictState.HOLD_CONFLICT)
        self.assertEqual(set(result.governing_citations), {self.high, self.high2})
        self.assertIsNone(result.value)

    def test_cannot_omit_governance_or_promote_knowledge_or_unheld_claim(self):
        single = self.claims[:1]
        hint = (UntrustedClauseHint(UntrustedContextKind.CACHE, self.high.source, FixtureClauseValue.OFF),)
        for override in (
            {"claims": single, "held_claims": single, "hints": hint},
            {"claims": (replace(self.claims[0], value=FixtureClauseValue.REVIEW_ONLY), self.claims[1])},
            {"requirement": "AC05", "claims": (FixtureClauseClaim(self.knowledge, FixtureClauseValue.OFF),),
             "held_claims": (FixtureClauseClaim(self.knowledge, FixtureClauseValue.OFF),)},
            {"current": replace(self.current, citations=(self.contract, self.knowledge))},
            {"current": replace(self.current, citations=None), "held": replace(self.current, citations=None)},
        ):
            with self.subTest(override=tuple(override)):
                result = self.resolve(**override)
                self.assertIs(result.state, ContextConflictState.HOLD_UNVERIFIED)
                self.assertIsNone(result.value)
