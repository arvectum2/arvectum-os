"""SF-031: optional non-authoritative metadata on an existing declaration."""
from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timezone
import unittest

from arvectum_os_ref.identity import Identity
from arvectum_os_ref.governed_execution import GovernedGateKind
from arvectum_os_ref.product_contract import (
    ProductContractDependencyError,
    ProductContractOperationError,
    ProductContractSecurityBoundaryError,
    ReferenceFixtureMethod,
)
from arvectum_os_ref.product_contract_declaration import validate_product_contract_declaration
from arvectum_os_ref.security import ActorContext, OrganizationScope, Principal
from arvectum_os_ref.workflow import OperationSideEffectClass
from evidence_extension_ref.contract import build_p5_09_product_contract


def synthetic_fixture_method():
    return ReferenceFixtureMethod(
        method_class="S1",
        purpose="reconstruct one fictional exact-reference audit view",
        input_schemas=("os-ref.reconstruction-manifest/1", "os-ref.organization-scope/1"),
        output_schema="os-ref.audit-reconstruction-view/1",
        result_schema="os-ref.audit-reconstruction-fixture-result/1",
        environment="reference-python-local-fixture",
        timeout_ms=1000,
        retry_policy="never",
        idempotency="pure-read",
        implementation_ref="arvectum_os_ref.audit_reconstruction_support:reconstruct_audit_view",
        test_refs=("test_p3_06_audit_reconstruction_support",),
    )


class ReferenceFixtureMetadataTests(unittest.TestCase):
    def setUp(self):
        self.actor = ActorContext(
            Principal(Identity("principal", "fictional-reviewer", "platform")),
            OrganizationScope(Identity("organization", "fictional-fixture", "platform")),
        )
        self.original = build_p5_09_product_contract(
            actor=self.actor, created_at=datetime(2026, 1, 1, tzinfo=timezone.utc)
        )
        self.operation = self.original.operations[0]
        self.metadata = synthetic_fixture_method()

    def test_optional_metadata_does_not_change_legacy_declaration(self):
        result = validate_product_contract_declaration(contract=self.original)
        self.assertIsNone(self.operation.reference_fixture_method)
        self.assertIsNone(result.operations[0].reference_fixture_method)
        self.assertEqual(result.operations[0].required_gates, self.operation.required_gates)

    def _fixture_contract(self, metadata=None):
        record = replace(
            self.original.record,
            version_id=Identity(
                "product-contract-version", "fixture-only-script-first-v1", "fictional-fixture"
            ),
        )
        return replace(
            self.original, record=record,
            operations=(replace(
                self.operation, reference_fixture_method=self.metadata if metadata is None else metadata,
            ),),
        )

    def test_new_synthetic_version_carries_only_descriptive_metadata(self):
        contract = self._fixture_contract()
        result = validate_product_contract_declaration(
            contract=contract, expected_fixture_contract=contract.version_pin,
        )
        declared = result.operations[0]
        self.assertNotEqual(result.product_contract, self.original.version_pin)
        self.assertEqual(result.product_contract, contract.version_pin)
        self.assertEqual(declared.dependency_id, self.operation.dependency_id)
        self.assertEqual(declared.required_gates, self.operation.required_gates)
        self.assertIs(declared.reference_fixture_method, self.metadata)
        self.assertFalse({"authority", "approval", "permission", "callable"} & {
            f.name for f in fields(self.metadata)
        })
        with self.assertRaises(FrozenInstanceError):
            self.metadata.environment = "changed"

    def test_metadata_cannot_annotate_effectful_operation_or_carry_mutable_input(self):
        with self.assertRaisesRegex(ValueError, "derived read-only"):
            replace(self.operation, reference_fixture_method=self.metadata,
                    side_effect_classes=(OperationSideEffectClass.EXTERNAL_MUTATION,))
        with self.assertRaisesRegex(ValueError, "immutable text tuples"):
            replace(self.metadata, input_schemas=["fictional-mutable"])

    def test_fixture_requires_held_exact_version_and_one_operation(self):
        contract = self._fixture_contract()
        for pin in (None, self.original.version_pin):
            with self.subTest(pin=pin):
                with self.assertRaisesRegex(ProductContractOperationError, "exact held Product Contract Version"):
                    validate_product_contract_declaration(contract=contract, expected_fixture_contract=pin)
        with self.assertRaisesRegex(ProductContractOperationError, "one exact reference fixture"):
            validate_product_contract_declaration(
                contract=self.original, expected_fixture_contract=self.original.version_pin,
            )
        with self.assertRaisesRegex(ValueError, "operation names must be unique"):
            replace(contract, operations=contract.operations * 2)

    def test_invalid_reference_field_values_fail_closed(self):
        cases = {
            "no purpose": ({"purpose": " "}, "purpose"),
            "control in purpose": ({"purpose": "audit\nview"}, "purpose"),
            "AI method": ({"method_class": "A1"}, "method or environment"),
            "production scope": ({"environment": "production"}, "method or environment"),
            "duplicate argument": ({"input_schemas": ("os-ref.reconstruction-manifest/1",) * 2}, "schemas"),
            "unknown output": ({"output_schema": "os-ref.audit-reconstruction-view/2"}, "schemas"),
            "unknown result": ({"result_schema": "missing/1"}, "schemas"),
            "zero timeout": ({"timeout_ms": 0}, "timeout"),
            "unbounded timeout": ({"timeout_ms": 1001}, "timeout"),
            "fallback retry": ({"retry_policy": "retry-on-other-provider"}, "timeout"),
            "side effect disguised": ({"idempotency": "replay"}, "timeout"),
            "arbitrary program": ({"implementation_ref": "arbitrary:program"}, "references"),
            "missing test": ({"test_refs": ()}, "references"),
            "unrelated test": ({"test_refs": ("unrelated",)}, "references"),
        }
        for label, (kwargs, reason) in cases.items():
            with self.subTest(case=label):
                contract = self._fixture_contract(replace(self.metadata, **kwargs))
                with self.assertRaisesRegex(ProductContractOperationError, reason):
                    validate_product_contract_declaration(
                        contract=contract, expected_fixture_contract=contract.version_pin,
                    )
        with self.assertRaisesRegex(ValueError, "integer"):
            replace(self.metadata, timeout_ms=True)

    def test_dependency_version_operation_and_required_gates_must_match(self):
        contract = self._fixture_contract()
        dep, = contract.dependencies
        op, = contract.operations
        with self.assertRaisesRegex(ProductContractDependencyError, "version"):
            validate_product_contract_declaration(
                contract=replace(contract, dependencies=(replace(dep, contract_version="99.0.0"),)),
                expected_fixture_contract=contract.version_pin,
            )
        foreign = "fixture.non-catalog-operation"
        with self.assertRaisesRegex(ProductContractOperationError, "exact CAP-004 declaration"):
            validate_product_contract_declaration(
                contract=replace(contract,
                                 dependencies=(replace(dep, allowed_operations=(foreign,)),),
                                 operations=(replace(op, operation_name=foreign),)),
                expected_fixture_contract=contract.version_pin,
            )
        with self.assertRaisesRegex(ProductContractSecurityBoundaryError, "Authorization and DataGovernance"):
            validate_product_contract_declaration(
                contract=replace(contract, operations=(replace(
                    op, required_gates=(GovernedGateKind.AUTHORIZATION,),
                ),)),
                expected_fixture_contract=contract.version_pin,
            )
