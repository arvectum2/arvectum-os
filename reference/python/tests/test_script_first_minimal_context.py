"""SF-073: measure a scoped synthetic context lookup, not a production loader."""
from dataclasses import asdict, replace
import hashlib
import json
import unittest

from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.reference_task_context import project_reference_task_context
import test_script_first_task_context as fixtures
from test_script_first_fixture_selection import held_fixture_review


def measure_minimal_context(*, unrelated_size=1024, absent_clause=False, checkpoint_task=None, with_sources=False):
    fixture = fixtures.ReferenceTaskContextTests()
    fixture.setUp()
    if checkpoint_task is not None:
        fixture.task = checkpoint_task
        fixture.predecessor = None
        execution = held_fixture_review(material_inputs=(checkpoint_task, fixture.knowledge, fixture.unused)).execution
        fixture.held = replace(fixture.held, task=checkpoint_task, execution=execution)
    task_key = ("task", GovernedVersionPin.from_record(fixture.held.task))
    clauses = tuple(("clause", item.source, item.clause) for item in fixture.held.citations)
    requirements = tuple(("requirement", item) for item in fixture.held.requirements)
    expected = (task_key, *clauses, *requirements)
    backend = {
        task_key: fixture.task,
        clauses[0]: "Synthetic capability reference only.",
        clauses[1]: "Synthetic resume with recorded context.",
        requirements[0]: "Load the task and cited clauses only.",
        requirements[1]: "Keep no reread of fictional work history.",
        ("task", "another-task"): "UNREAD_TASK",
        ("source_body", fixture.held.citations[0].source): "UNREAD_SOURCE" + "x" * unrelated_size,
        ("clause", fixture.held.citations[1].source, "unrelated"): "UNREAD_CLAUSE",
        ("requirement", "R99"): "UNREAD_REQUIREMENT",
        ("conversation", "prior"): "UNREAD_CHAT" + "y" * unrelated_size,
    }
    if absent_clause:
        del backend[clauses[1]]
    observed = []

    def read(key):
        observed.append(key)
        if key not in expected:
            raise RuntimeError("unexpected lookup outside held fixture context")
        return backend[key]

    # Existing already-held workflow, prior and execution versions are passed,
    # not rediscovered or expanded. The callback reads exact task and clauses.
    view = project_reference_task_context(
        task=read(task_key), execution=fixture.held.execution, held=fixture.held,
        predecessor=fixture.predecessor, citations=fixture.held.citations,
    )
    packet = {
        "schema": view.schema_version,
        "context": asdict(view),
        "clauses": tuple(read(key) for key in clauses),
        "requirements": tuple((key[1], read(key)) for key in requirements),
    }
    raw = json.dumps(packet, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf8")
    result = raw, tuple(observed), expected
    return (*result, view, (fixture.product.record, fixture.knowledge)) if with_sources else result


def reference_context_measurement():
    raw, observed, expected = measure_minimal_context()
    if observed != expected:
        raise RuntimeError("exact task context lookup transcript did not match")
    return {
        "fixture": "SF-073",
        "bytes_utf8": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "task_reads": sum(item[0] == "task" for item in observed),
        "clause_reads": sum(item[0] == "clause" for item in observed),
        "requirement_reads": sum(item[0] == "requirement" for item in observed),
        "other_reads": sum(item[0] not in ("task", "clause", "requirement") for item in observed),
    }


class MinimalReferenceContextMeasurements(unittest.TestCase):
    def test_exact_point_reads_and_utf8_measurement(self):
        raw, observed, expected = measure_minimal_context()
        result = reference_context_measurement()
        self.assertEqual(observed, expected)
        self.assertEqual((result["task_reads"], result["clause_reads"], result["requirement_reads"],
                          result["other_reads"]), (1, 2, 2, 0))
        self.assertGreater(result["bytes_utf8"], 0)
        self.assertEqual(result["bytes_utf8"], len(raw))
        self.assertNotIn(b"UNREAD_", raw)
        self.assertEqual(json.loads(raw)["context"]["requirements"], ["R08", "AC05"])

    def test_unrelated_data_growth_and_missing_clause_never_expand_lookup(self):
        raw, observed, _ = measure_minimal_context(unrelated_size=1)
        larger, same, _ = measure_minimal_context(unrelated_size=25_000)
        self.assertEqual((larger, same), (raw, observed))
        with self.assertRaises(KeyError):
            measure_minimal_context(absent_clause=True)
