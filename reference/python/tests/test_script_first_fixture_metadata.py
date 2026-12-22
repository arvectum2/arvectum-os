"""SF-031: optional non-authoritative metadata on an existing declaration."""
from dataclasses import FrozenInstanceError, fields, replace
from datetime import datetime, timezone
import unittest

from arvectum_os_ref.identity import Identity
from arvectum_os_ref.product_contract import ReferenceFixtureMethod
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

    def test_new_synthetic_version_carries_only_descriptive_metadata(self):
        record = replace(
            self.original.record,
            version_id=Identity(
                "product-contract-version", "fixture-only-script-first-v1", "fictional-fixture"
            ),
        )
        contract = replace(
            self.original, record=record,
            operations=(replace(self.operation, reference_fixture_method=self.metadata),),
        )
        result = validate_product_contract_declaration(contract=contract)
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
