"""SF-090: one low-data learning observation, not validated Knowledge."""
from dataclasses import replace
from enum import Enum
import unittest

from arvectum_os_ref.canonical import CanonicalRecord
from arvectum_os_ref.identity import Identity
from arvectum_os_ref.memory_knowledge_governance import (
    KnowledgeConstraints, LearningRole, MEMORY_SEMANTIC_TYPE, MemoryItem, Observation,
)
from test_script_first_fixture_selection import _id, fixture_contract


class _EvidenceRole(str, Enum):
    WATCH_UNKNOWN = "watch-unknown"
    EXACT_REFS_MATCH = "exact-refs-match"
    EXACT_TERMINAL_SUCCESS = "exact-terminal-success"


_ROLE = tuple(_EvidenceRole)
_SCOPE = "reference-fixture/governed-learning"


def register_reference_defect(basis, *, evidence):
    """Create a fixture Observation/MemoryItem pair with no raw-log input."""
    if (
        type(basis) is not CanonicalRecord
        or basis != fixture_contract().record
        or type(evidence) is not tuple or len(evidence) != len(_ROLE)
        or any(type(item) is not tuple or len(item) != 2 for item in evidence)
        or any(type(role) is not _EvidenceRole for role, _ in evidence)
        or tuple(role for role, _ in evidence) != _ROLE
        or any(type(ref) is not Identity or ref != _id("fictional-evidence-version", role.value + "-v1")
               for role, ref in evidence)
    ):
        raise ValueError("fixture requires three exact distinct sanitized evidence roles")
    refs = tuple(ref for _, ref in evidence)
    observation_id = _id("fictional-observation", "sf-defect-01")
    observation = Observation(
        observation_id, basis.organization, refs,
        "Unknown watch result followed by exact matching refs and separate terminal success.",
    )
    memory = MemoryItem(
        replace(basis, subject_id=_id("fictional-memory", "sf-defect-01"),
                version_id=_id("fictional-memory-version", "sf-defect-01-v1"),
                semantic_type=MEMORY_SEMANTIC_TYPE, authority_scope=_SCOPE,
                schema_version="reference-defect-observation/1", lifecycle_status="Captured",
                predecessor_version_id=None, provenance_refs=(observation_id, *refs),
                payload=(("defect", "SF-DEFECT-01"), ("scope", "mirrored-feature-readback"),
                         ("cause", "UNKNOWN"))),
        LearningRole.OBSERVATION, refs,
        KnowledgeConstraints("fixture-defect-analysis", "source-safe-fictional", ("read",), "review-required"),
    )
    return observation, memory


class ReferenceDefectRegistrationTests(unittest.TestCase):
    def setUp(self):
        self.basis = fixture_contract().record
        self.evidence = tuple((role, _id("fictional-evidence-version", role.value + "-v1")) for role in _ROLE)

    def test_sanitized_roles_and_source_refs_reuse_observation_and_memory_not_knowledge(self):
        observed, item = register_reference_defect(self.basis, evidence=self.evidence)
        self.assertIs(type(observed), Observation)
        self.assertIs(type(item), MemoryItem)
        self.assertEqual(item.remembered_role, LearningRole.OBSERVATION)
        self.assertEqual(item.source_refs, observed.source_refs)
        self.assertEqual(item.canonical_record.provenance_refs, (observed.observation_id, *observed.source_refs))
        self.assertEqual(dict(item.canonical_record.payload)["cause"], "UNKNOWN")
        self.assertFalse(hasattr(item, "approval_ref") or hasattr(item, "validation_result"))

    def test_missing_duplicate_misbound_or_raw_source_records_cannot_be_saved(self):
        for candidate in (
            self.evidence[:2], (self.evidence[0], self.evidence[1], self.evidence[1]),
            ((self.evidence[0][0], self.evidence[1][1]), *self.evidence[1:]),
            ((self.evidence[0][0], "raw watch log"), *self.evidence[1:]),
        ):
            with self.subTest(size=len(candidate)):
                with self.assertRaises(ValueError):
                    register_reference_defect(self.basis, evidence=candidate)
