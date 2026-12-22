"""SF-081 deterministic policy mapping fixture, not an executor or model chooser."""
from dataclasses import dataclass, replace
from enum import Enum
import unittest


class _Authority(str, Enum):
    HELD = "held-fixture"
    UNKNOWN = "unknown"
    DENIED = "denied"
    HUMAN_REQUIRED = "human-required"


class _Complexity(str, Enum):
    MECHANICAL = "mechanical"
    RULED = "ruled"
    RESIDUAL_JUDGMENT = "residual-judgment"
    UNKNOWN = "unknown"


class _Software(str, Enum):
    EXACT_QUALITY = "exact-quality-matched"
    UNVERIFIED = "unverified"
    PROVEN_ABSENT = "proven-absent"


class _Resource(str, Enum):
    AVAILABLE_WITHIN_BOUND = "available-within-bound"
    LIMIT = "limit"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class _ModelFixture:
    identity: str
    effort: str


@dataclass(frozen=True, slots=True)
class _Case:
    authority: _Authority
    complexity: _Complexity
    software: _Software
    software_resource: _Resource
    intellectual_resource: _Resource
    held_model: _ModelFixture | None = None
    proposed_model: _ModelFixture | None = None
    draft_scope_and_validation: bool = False


def _reference_table(case: _Case) -> str:
    """No IO, effects, choosing models or turning a fixture value into permission."""
    if (
        type(case) is not _Case or type(case.authority) is not _Authority
        or type(case.complexity) is not _Complexity or type(case.software) is not _Software
        or type(case.software_resource) is not _Resource or type(case.intellectual_resource) is not _Resource
    ):
        return "HOLD_SCOPE"
    if case.authority is _Authority.HUMAN_REQUIRED:
        return "AWAIT_HUMAN"
    if case.authority is not _Authority.HELD or case.complexity is _Complexity.UNKNOWN:
        return "HOLD_SCOPE"
    if case.software is _Software.EXACT_QUALITY:
        if case.software_resource is not _Resource.AVAILABLE_WITHIN_BOUND:
            return "HOLD_SOFTWARE"
        return "S0_REFERENCE" if case.complexity is _Complexity.MECHANICAL else "S1_REFERENCE"
    if case.software is not _Software.PROVEN_ABSENT or case.complexity is not _Complexity.RESIDUAL_JUDGMENT:
        return "HOLD_QUALITY"
    if (
        type(case.held_model) is not _ModelFixture or type(case.proposed_model) is not _ModelFixture
        or case.held_model != case.proposed_model
        or not all(type(value) is str and bool(value.strip()) for value in (case.held_model.identity, case.held_model.effort))
        or case.draft_scope_and_validation is not True
        or case.intellectual_resource is not _Resource.AVAILABLE_WITHIN_BOUND
    ):
        return "HOLD_INTELLECTUAL"
    return "A1_REFERENCE_DRAFT"


class ReferenceResourcePolicyMappingTests(unittest.TestCase):
    def setUp(self):
        self.fixture_model = _ModelFixture("fictional-locked-model", "fictional-fixed-effort")
        self.software = _Case(_Authority.HELD, _Complexity.RULED, _Software.EXACT_QUALITY,
                              _Resource.AVAILABLE_WITHIN_BOUND, _Resource.UNKNOWN)
        self.draft = replace(
            self.software, complexity=_Complexity.RESIDUAL_JUDGMENT, software=_Software.PROVEN_ABSENT,
            intellectual_resource=_Resource.AVAILABLE_WITHIN_BOUND, held_model=self.fixture_model,
            proposed_model=self.fixture_model, draft_scope_and_validation=True,
        )

    def test_existing_software_does_not_depend_on_unknown_model_budgets(self):
        rows = (
            (self.software, "S1_REFERENCE"),
            (replace(self.software, complexity=_Complexity.MECHANICAL), "S0_REFERENCE"),
            (replace(self.draft, software=_Software.EXACT_QUALITY), "S1_REFERENCE"),
            (replace(self.draft, software=_Software.EXACT_QUALITY,
                     software_resource=_Resource.LIMIT), "HOLD_SOFTWARE"),
            (replace(self.draft, software=_Software.UNVERIFIED), "HOLD_QUALITY"),
            (replace(self.software, complexity=_Complexity.UNKNOWN), "HOLD_SCOPE"),
            (replace(self.software, complexity="ruled"), "HOLD_SCOPE"),
        )
        for case, expected in rows:
            with self.subTest(expected=expected):
                self.assertEqual(_reference_table(case), expected)

    def test_reserved_human_denial_and_unknown_precede_method(self):
        for authority, expected in ((_Authority.HUMAN_REQUIRED, "AWAIT_HUMAN"),
                                    (_Authority.DENIED, "HOLD_SCOPE"), (_Authority.UNKNOWN, "HOLD_SCOPE")):
            for case in (self.draft, self.software):
                with self.subTest(authority=authority):
                    self.assertEqual(_reference_table(replace(case, authority=authority)), expected)

    def test_even_known_availability_does_not_grant_changed_model_or_effort(self):
        self.assertEqual(_reference_table(self.draft), "A1_REFERENCE_DRAFT")
        for changes in (
            {"proposed_model": replace(self.fixture_model, identity="fictional-alternate")},
            {"proposed_model": replace(self.fixture_model, effort="fictional-changed")},
            {"held_model": None}, {"draft_scope_and_validation": False},
            {"held_model": _ModelFixture("", ""), "proposed_model": _ModelFixture("", "")},
            {"intellectual_resource": _Resource.UNKNOWN}, {"intellectual_resource": _Resource.LIMIT},
        ):
            with self.subTest(keys=tuple(changes)):
                self.assertEqual(_reference_table(replace(self.draft, **changes)), "HOLD_INTELLECTUAL")
