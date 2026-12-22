"""SF-034: one actual CAP-004 fixture, via stock gated capability consumption, no live IO."""
from dataclasses import asdict, replace
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from arvectum_os_ref.audit_reconstruction_support import AuditReconstructionView, EvidenceAvailability
from arvectum_os_ref.event_provenance import ReconstructionManifest
from arvectum_os_ref.execution import GovernedVersionPin
from arvectum_os_ref.governed_execution import GovernedGateKind
from arvectum_os_ref.product_capability_consumption import consume_reconstruction
from arvectum_os_ref.product_contract import ProductContractOperationError
from arvectum_os_ref.product_contract_resolution import (
    DependencySupportDisposition,
    GovernedDependencyVersionEvidence,
    ProductContractResolutionContinuityError,
    resolve_product_contract_dependencies,
)
from arvectum_os_ref.reference_fixture_selection import FixtureSelectionState, select_reference_fixture
from test_script_first_fixture_selection import NOW, _id, fixture_contract, held_fixture_review


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def _fixture_inputs():
    actor = fixture_contract().record.creation_actor
    workflow, material, execution, result, event = (
        GovernedVersionPin(_id("source-subject", name), _id("source-version", name + "-v1"),
                           "example." + name, "fictional/source", "Retained")
        for name in ("workflow", "material", "execution", "result", "event")
    )
    pins = (workflow, material, execution, result, event)
    manifest = ReconstructionManifest(
        organization=actor.organization, execution_subject_id=execution.subject_id,
        initiating_actor_id=actor.actual_principal.principal_id,
        operation_name="fictional.source-action", workflow=workflow, material_inputs=(material,),
        product_contract=None, gate_decisions=(), execution_versions=(execution,),
        results=(result,), events=(event,), event_types=(("fictional.evidence-recorded", "1"),),
        correlation_refs=(execution.subject_id,), causation_refs=(execution.version_id,),
        provenance_refs=(actor.actual_principal.principal_id,
                         *(ref for pin in pins for ref in (pin.subject_id, pin.version_id))),
    )
    constraints = tuple((pin.version_id, "fixture-audit", ("read",), "internal") for pin in pins)
    return manifest, constraints


def _input_record(manifest, constraints):
    digest = _digest((
        asdict(manifest), [(asdict(ref), purpose, rights, classification)
                           for ref, purpose, rights, classification in constraints],
    ))
    return replace(
        fixture_contract().record,
        subject_id=_id("fixture-input", "fictional-audit-input"),
        version_id=_id("fixture-version", "fictional-audit-input-sha256-" + digest),
        semantic_type="example.script-first-fixture-input",
        authority_scope="fictional/fixture-input",
        lifecycle_status="Retained",
        payload=(("input_sha256", digest),),
    )


def _inspect_one_fixture(candidate, *, held, input_record, manifest, constraints):
    """Test-only composition; record identity and exact input bytes must match."""
    selected = select_reference_fixture((candidate,), request=held.request, held=held, now=NOW)
    if (
        selected.state is not FixtureSelectionState.MATCHED
        or input_record != _input_record(manifest, constraints)
        or GovernedVersionPin.from_record(input_record) not in held.execution.material_inputs
    ):
        raise PermissionError("fictional fixture does not match the reviewed gate and input basis")
    dep, = held.contract.dependencies
    provider = (GovernedDependencyVersionEvidence(
        dependency_id=dep.dependency_id,
        contract_version=dep.contract_version,
        disposition=DependencySupportDisposition.SUPPORTED,
        governance_reference="fictional:exact-cap004-provider-evidence",
    ),)
    resolve_product_contract_dependencies(
        contract=held.contract, effective_product_contract=held.execution.product_contract,
        governed_versions=provider, expected_fixture_contract=held.execution.product_contract,
    )
    return consume_reconstruction(
        contract=held.contract, request=held.request, manifest=manifest,
        evidence_constraints=constraints,
    )


def run_reference_fixture_demo():
    reviewed_manifest, reviewed_constraints = _fixture_inputs()
    source = _input_record(reviewed_manifest, reviewed_constraints)
    held = held_fixture_review(material_inputs=(source,))
    manifest, constraints = _fixture_inputs()
    result = _inspect_one_fixture(fixture_contract(), held=held, input_record=source,
                                  manifest=manifest, constraints=constraints)
    receipt = {
        "schema": "os-ref.audit-reconstruction-fixture-result/1",
        "input_sha256": dict(source.payload)["input_sha256"],
        "complete": result.complete,
        "evidence": tuple((item.role, item.version_id.value, item.availability.value)
                          for item in result.evidence),
    }
    return result, _digest(receipt), receipt


class ReferenceFixtureExecutionTests(unittest.TestCase):
    def test_stock_consumption_runs_and_produces_stable_exact_view(self):
        result, digest, receipt = run_reference_fixture_demo()
        repeat_result, repeat_digest, _ = run_reference_fixture_demo()
        self.assertIs(type(result), AuditReconstructionView)
        self.assertTrue(result.complete)
        self.assertEqual(result.execution_subject_id, _id("source-subject", "execution"))
        self.assertEqual(len(result.evidence), 5)
        self.assertTrue(all(item.availability is EvidenceAvailability.AVAILABLE for item in result.evidence))
        self.assertEqual((result, digest), (repeat_result, repeat_digest))
        self.assertEqual(receipt["schema"], synthetic_result_schema())

    def test_stock_rights_still_redact_reviewed_fixture_evidence(self):
        manifest, original = _fixture_inputs()
        version, purpose, _, classification = original[-1]
        constraints = original[:-1] + ((version, purpose, ("write",), classification),)
        source = _input_record(manifest, constraints)
        held = held_fixture_review(material_inputs=(source,))
        result = _inspect_one_fixture(fixture_contract(), held=held, input_record=source,
                                      manifest=manifest, constraints=constraints)
        item, = (item for item in result.evidence if item.version_id == version)
        self.assertEqual(item.availability, EvidenceAvailability.REDACTED)
        self.assertIsNone(item.source)
        self.assertFalse(result.complete)

    def test_fixture_resolution_is_off_by_default_and_rejects_unrelated_pin(self):
        contract = fixture_contract()
        held = contract.version_pin
        args = dict(contract=contract, effective_product_contract=held, governed_versions=())
        with self.assertRaisesRegex(ProductContractOperationError, "exact held Product Contract Version"):
            resolve_product_contract_dependencies(**args)
        unrelated = replace(held, version_id=_id("product-contract-version", "unrelated"))
        with self.assertRaisesRegex(ProductContractResolutionContinuityError, "must match"):
            resolve_product_contract_dependencies(**args, expected_fixture_contract=unrelated)

    def test_denied_or_changed_input_stops_before_stock_adapter(self):
        manifest, constraints = _fixture_inputs()
        source = _input_record(manifest, constraints)
        denied = held_fixture_review(deny=GovernedGateKind.DATA_GOVERNANCE, material_inputs=(source,))
        allowed = held_fixture_review(material_inputs=(source,))
        changed = replace(manifest, operation_name="fictional.unreviewed-action")
        with patch(__name__ + ".consume_reconstruction",
                   side_effect=AssertionError("no unauthorized fixture dispatch")) as adapter:
            altered_source = _input_record(changed, constraints)
            alias = replace(altered_source, version_id=source.version_id)
            for held, actual_manifest, claimed_source in (
                (denied, manifest, source), (allowed, changed, source),
                (allowed, changed, altered_source), (allowed, changed, alias),
            ):
                with self.assertRaises(PermissionError):
                    _inspect_one_fixture(fixture_contract(), held=held, input_record=claimed_source,
                                         manifest=actual_manifest, constraints=constraints)
            adapter.assert_not_called()


def synthetic_result_schema():
    return fixture_contract().operations[0].reference_fixture_method.result_schema
