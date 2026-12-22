"""Inert projection of the existing executor-policy v2, not a second policy.

The caller supplies parsed data from the independently pinned source, never
untrusted policy text as authority. This module loads no file, delegates nothing,
does not handle actual exceptions, and cannot admit individual operations.
"""
from dataclasses import dataclass
from datetime import date
import re
from typing import ClassVar

from .security import OrganizationScope


_POLICY_PATH = ".agent/executor-policy.yaml"
_REPOSITORY = "arvectum2/arvectum-os"
_SOURCE_LINKS = (
    ("current_task", ".agent/current-task.yaml"),
    ("execution_queue", ".agent/execution-queue.yaml"),
    ("canonical_roadmap", "docs/roadmap/ROADMAP.md"),
    ("constitution", "docs/constitution/CONSTITUTION.md"),
    ("rfc_index", "docs/rfc/README.md"),
)
_SOURCE_PRECEDENCE = (
    "constitution", "accepted_rfc", "accepted_adr", "approved_governance",
    "product_contract", "implementation", "roadmap", "task_material", "chat_memory",
)


class ExecutorPolicyProjectionError(ValueError):
    """A source is incompatible with the bounded executor-policy projection."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorPolicySource:
    revision: str
    sha256: str
    path: str = _POLICY_PATH

    def __post_init__(self) -> None:
        if (
            type(self.revision) is not str or not re.fullmatch(r"[0-9a-f]{40}", self.revision)
            or type(self.sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", self.sha256)
            or self.path != _POLICY_PATH
        ):
            raise ExecutorPolicyProjectionError("exact executor-policy source reference required")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorFixtureScope:
    organization: OrganizationScope
    operation_name: str
    environment: str = "reference-python-local-fixture"

    def __post_init__(self) -> None:
        if (
            type(self.organization) is not OrganizationScope
            or type(self.operation_name) is not str or not self.operation_name.strip()
            or self.environment != "reference-python-local-fixture"
        ):
            raise ExecutorPolicyProjectionError("only explicit local reference fixture scope is supported")


@dataclass(frozen=True, slots=True, kw_only=True)
class ExecutorPolicyProjection:
    schema_version: ClassVar[int] = 1
    executor_policy_version: ClassVar[int] = 2
    source: ExecutorPolicySource
    scope: ExecutorFixtureScope
    source_links: tuple[tuple[str, str], ...]
    precedence: tuple[str, ...]
    conditions: tuple[str, ...]
    authority_review_due: date
    fail_closed_mode: str
    exception_refs: tuple[str, ...] = ()


def _section(raw: dict, key: str) -> dict:
    value = raw.get(key)
    if type(value) is not dict:
        raise ExecutorPolicyProjectionError("required executor-policy section missing or malformed")
    return value


def project_executor_policy_v2(
    raw: dict, *, source: ExecutorPolicySource, scope: ExecutorFixtureScope,
) -> ExecutorPolicyProjection:
    """Describe inherited requirements without accessing a source or making a decision."""
    if (
        type(raw) is not dict or type(raw.get("version")) is not int or raw["version"] != 2
        or raw.get("repository") != _REPOSITORY or raw.get("mode") != "roadmap_executor"
        or type(source) is not ExecutorPolicySource or type(scope) is not ExecutorFixtureScope
    ):
        raise ExecutorPolicyProjectionError("unrecognized executor-policy v2 source or scope")
    sources = _section(raw, "sources")
    selection = _section(raw, "selection")
    authority = _section(raw, "company_authority_gate")
    if any(sources.get(name) != path for name, path in _SOURCE_LINKS):
        raise ExecutorPolicyProjectionError("executor-policy source links are not the known references")
    if (
        selection.get("dependencies_must_be_satisfied") is not True
        or selection.get("executor_may_reorder_queue") is not False
        or selection.get("executor_may_change_authority_class") is not False
        or selection.get("executor_may_create_new_priorities") is not False
        or authority.get("required_for_automatic_merge") is not True
        or authority.get("authority_mode") != "AM-4"
        or authority.get("fail_closed_if_authority_missing_unavailable_revoked_superseded_or_review_due") is not True
        or authority.get("fail_closed_mode") != "REVIEW"
        or "precedence" in raw or "exceptions" in raw
    ):
        raise ExecutorPolicyProjectionError("policy is missing a required fence or carries an unsupported exception")
    deadline = authority.get("mandatory_review_deadline")
    try:
        if type(deadline) is not str:
            raise ValueError
        recorded_date = date.fromisoformat(deadline)
        if recorded_date.isoformat() != deadline:
            raise ValueError
    except ValueError as exc:
        raise ExecutorPolicyProjectionError("executor-policy review deadline must be an exact date") from exc

    return ExecutorPolicyProjection(
        source=source, scope=scope, source_links=_SOURCE_LINKS, precedence=_SOURCE_PRECEDENCE,
        conditions=("satisfied-dependencies", "no-reorder", "no-new-priority", "no-authority-escalation",
                    "separate-auto-merge-authority", "review-on-unverified-authority"),
        authority_review_due=recorded_date, fail_closed_mode="REVIEW",
    )
