"""SF-102: exact fictional metrics projection; null never means measured zero."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
import re

from .canonical import AuthorityMode, CanonicalRecord
from .execution import GovernedVersionPin
from .security import OrganizationScope
from .serial_task_reference import identity_token


METRICS_SCHEMA = "arvectum.workspace.script-first-reference-metrics/1"
METRICS_SEMANTIC = "example.script-first-metrics-observation"
METRICS_SOURCE_SCOPE = "reference-fixture/workspace-metrics"
_FIELDS = ("eligible_operations", "deterministic_without_llm", "provider_model_calls", "local_wall_ns", "provider_tokens")


class ReferenceWorkspaceMetricsError(ValueError):
    """The proposed fixture metrics cannot represent the separately held observation."""


@dataclass(frozen=True, slots=True)
class HeldWorkspaceMetricsSource:
    organization: OrganizationScope
    execution: GovernedVersionPin
    window_start: datetime
    window_end: datetime
    observation: CanonicalRecord | None


def _utc(at) -> bool:
    return type(at) is datetime and at.utcoffset() == timedelta(0)


def project_workspace_reference_metrics(
    observation: CanonicalRecord | None, *, held: HeldWorkspaceMetricsSource,
) -> bytes:
    """Project fixture facts only. An absent authorized sample is displayed as unknown."""
    if (
        type(held) is not HeldWorkspaceMetricsSource or type(held.organization) is not OrganizationScope
        or type(held.execution) is not GovernedVersionPin
        or held.execution.semantic_type != "platform.execution-context"
        or held.execution.version_id.scope != held.organization.organization_id.value
        or not _utc(held.window_start) or not _utc(held.window_end) or held.window_start >= held.window_end
    ):
        raise ReferenceWorkspaceMetricsError("exact held reference metrics window and scope are required")
    values = {key: None for key in _FIELDS}
    version = None
    source_state = "UNKNOWN_MISSING"
    if observation is not None:
        if (
            type(observation) is not CanonicalRecord or observation != held.observation
            or observation.semantic_type != METRICS_SEMANTIC or observation.authority_scope != METRICS_SOURCE_SCOPE
            or observation.schema_version != "reference-workspace-metrics-observation/1"
            or observation.authority_mode is not AuthorityMode.NATIVE or observation.lifecycle_status != "Observed"
            or observation.organization != held.organization or not _utc(observation.created_at)
            or observation.created_at != held.window_end
            or held.execution.version_id not in observation.provenance_refs
            or observation.subject_id.scope != held.organization.organization_id.value
            or observation.version_id.scope != held.organization.organization_id.value
        ):
            raise ReferenceWorkspaceMetricsError("exact held observation or source scope does not match")
        fields = dict(observation.payload)
        if (
            len(fields) != len(observation.payload)
            or fields.pop("execution_version", None) != identity_token(held.execution.version_id)
            or any(key not in _FIELDS or not re.fullmatch(r"0|[1-9][0-9]{0,11}", value)
                   for key, value in fields.items())
            or not fields
        ):
            raise ReferenceWorkspaceMetricsError("fictional observation has invalid metric fields")
        values.update({key: int(value) for key, value in fields.items()})
        version = identity_token(observation.version_id)
        source_state = "OBSERVED_FIXTURE" if len(fields) == len(_FIELDS) else "OBSERVED_PARTIAL"
    eligible, deterministic = values["eligible_operations"], values["deterministic_without_llm"]
    ratio = None
    ratio_state = "UNKNOWN"
    if eligible is not None and deterministic is not None:
        if deterministic > eligible:
            raise ReferenceWorkspaceMetricsError("observed numerator cannot exceed its exact denominator")
        if eligible == 0:
            ratio_state = "NO_ELIGIBLE_OPERATIONS"
        else:
            ratio = {"numerator": deterministic, "denominator": eligible}
            ratio_state = "OBSERVED_RATIO"
    projected = {
        "schema": METRICS_SCHEMA, "derived": True, "canonical_authority": False,
        "organizational_authority_provided": False, "execution_authorized": False,
        "source_state": source_state, "source_version": version,
        "execution_version": identity_token(held.execution.version_id),
        "window_start": held.window_start.isoformat(), "window_end": held.window_end.isoformat(),
        "metrics": {**values, "provider_cost": None, "deterministic_share": ratio},
        "deterministic_share_state": ratio_state,
    }
    body = json.dumps(projected, separators=(",", ":"), sort_keys=True, ensure_ascii=True).encode("ascii")
    if len(body) > 8192:
        raise ReferenceWorkspaceMetricsError("bounded fixture metrics projection is too large")
    return body
