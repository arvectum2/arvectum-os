"""Pure selection of one reviewed CAP-004 reference fixture.

The holder supplies an independently verified immutable declaration, request,
and gate evidence out of band. This module does not provision that trust,
authenticate evidence, read a registry, dispatch a command, or create approval.
Do not populate the held inputs from the candidate list.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .canonical import CanonicalRecord
from .execution import GovernedVersionPin
from .governed_execution import (
    GovernedExecutionContext,
    GovernedGateDecision,
    evaluate_required_gates,
)
from .product_capability_consumption import (
    CapabilityConsumptionRequest,
    validate_capability_consumption,
)
from .product_contract import ProductContract, ProductContractValidationError
from .product_contract_declaration import validate_product_contract_declaration


class FixtureSelectionState(str, Enum):
    MATCHED = "MATCHED"
    AMBIGUOUS = "AMBIGUOUS"
    ABSENT = "ABSENT"
    DENIED = "DENIED"
    HOLD = "HOLD"


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldFixtureReview:
    contract: ProductContract
    request: CapabilityConsumptionRequest
    execution: GovernedExecutionContext
    decisions: tuple[GovernedGateDecision, ...]
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class FixtureSelection:
    state: FixtureSelectionState
    contract_version: GovernedVersionPin | None = None


def _utc(value: datetime) -> bool:
    return type(value) is datetime and value.utcoffset() == timedelta(0)


def _current(record: CanonicalRecord, now: datetime) -> bool:
    return (
        record.created_at <= now
        and (record.effective_from is None or record.effective_from <= now)
        and (record.effective_until is None or now < record.effective_until)
    )


def select_reference_fixture(
    candidates: tuple[ProductContract, ...],
    *,
    request: CapabilityConsumptionRequest,
    held: HeldFixtureReview | None,
    now: datetime,
) -> FixtureSelection:
    """Compare immutable candidates to held inputs and evaluate stock gates only."""
    hold = FixtureSelection(FixtureSelectionState.HOLD)
    if (
        type(held) is not HeldFixtureReview
        or type(request) is not CapabilityConsumptionRequest
        or type(held.contract) is not ProductContract
        or type(held.execution) is not GovernedExecutionContext
        or type(held.request) is not CapabilityConsumptionRequest
        or request != held.request
        or request.access.required_right != "read"
        or type(held.decisions) is not tuple
        or any(type(decision) is not GovernedGateDecision for decision in held.decisions)
        or type(candidates) is not tuple
        or any(type(candidate) is not ProductContract for candidate in candidates)
        or not (_utc(now) and _utc(held.expires_at) and now < held.expires_at)
    ):
        return hold

    execution = held.execution
    if (
        execution.organization != request.organization
        or execution.record.creation_actor != request.access.actor
        or execution.operation_name != request.operation_name
        or execution.product_contract != held.contract.version_pin
        or not _current(held.contract.record, now)
        or not _current(execution.record, now)
        or any(
            not _current(decision.record, now)
            or decision.record.created_at < execution.record.created_at
            for decision in held.decisions
        )
    ):
        return hold
    try:
        validate_capability_consumption(contract=held.contract, request=request)
        validated = validate_product_contract_declaration(
            contract=held.contract, expected_fixture_contract=execution.product_contract,
        )
        declaration = next(op for op in validated.operations if op.operation_name == request.operation_name)
        if (
            declaration.reference_fixture_method is None
            or execution.operation_side_effects != declaration.side_effect_classes
            or set(execution.required_gates) != set(declaration.required_gates)
        ):
            return hold
        evaluation = evaluate_required_gates(execution=execution, decisions=held.decisions)
    except (ProductContractValidationError, TypeError, ValueError, StopIteration):
        return hold

    if evaluation.denied_gates:
        return FixtureSelection(FixtureSelectionState.DENIED)
    if evaluation.unresolved_gates:
        return hold
    matches = tuple(candidate for candidate in candidates if (
        candidate.organization == request.organization
        and candidate.product_id == request.product_id
        and candidate.product_version == request.product_version
        and any(
            op.operation_name == request.operation_name and op.dependency_id == request.dependency_id
            for op in candidate.operations
        )
    ))
    if len(matches) > 1:
        return FixtureSelection(FixtureSelectionState.AMBIGUOUS)
    if not matches:
        return FixtureSelection(FixtureSelectionState.ABSENT)
    if matches[0] != held.contract:
        return hold  # matching Version Identity is not a match of the immutable content
    return FixtureSelection(FixtureSelectionState.MATCHED, execution.product_contract)
