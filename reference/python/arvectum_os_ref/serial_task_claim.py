"""Feature-wide atomic claim in an independently held private fixture only.

No queue or scheduler integration, execution, lease expiry, release, or
automatic retry. An existing or uncertain marker is never read or replaced.
"""
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
import os
from pathlib import Path
import stat

from .execution import GovernedVersionPin
from .security import OrganizationScope
from .serial_task_reference import REFERENCE_TASK_SCOPE, REFERENCE_TASK_SEMANTIC, identity_token
from .serial_task_selection import SerialSelection, SerialSelectionState


CLAIM_NAME = ".script-first-reference-active.json"
_FIXTURE_PREFIX = "script-first-claim-fixture."


class ReferenceClaimState(str, Enum):
    CLAIMED = "CLAIMED"
    BUSY = "BUSY"
    HOLD = "HOLD"


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldReferenceClaimScope:
    root: Path
    device: int
    inode: int
    organization: OrganizationScope
    selected_task: GovernedVersionPin


@dataclass(frozen=True, slots=True)
class ReferenceClaimResult:
    state: ReferenceClaimState
    marker_sha256: str | None = None


def reference_claim_bytes(task: GovernedVersionPin) -> bytes:
    """Describe the exact marker bytes without creating any claim."""
    return json.dumps(
        {"schema": "reference-serial-claim/1", "task_subject": identity_token(task.subject_id),
         "task_version": identity_token(task.version_id)},
        separators=(",", ":"), sort_keys=True,
    ).encode("ascii") + b"\n"


def claim_reference_task(
    selection: SerialSelection, *, held: HeldReferenceClaimScope | None,
) -> ReferenceClaimResult:
    """Reserve the one fixed marker; NEXT alone is not write permission."""
    hold = ReferenceClaimResult(ReferenceClaimState.HOLD)
    if (
        type(held) is not HeldReferenceClaimScope
        or type(selection) is not SerialSelection or selection.state is not SerialSelectionState.NEXT
        or type(held.selected_task) is not GovernedVersionPin or selection.task != held.selected_task
        or type(held.organization) is not OrganizationScope
        or held.selected_task.subject_id.scope != held.organization.organization_id.value
        or held.selected_task.semantic_type != REFERENCE_TASK_SEMANTIC
        or held.selected_task.authority_scope != REFERENCE_TASK_SCOPE
        or not isinstance(held.root, Path) or not held.root.is_absolute()
        or not held.root.name.startswith(_FIXTURE_PREFIX)
        or type(held.device) is not int or type(held.inode) is not int
    ):
        return hold
    body = reference_claim_bytes(held.selected_task)
    if len(body) > 4096:
        return hold
    try:
        if held.root.resolve(strict=True) != held.root:
            return hold
        directory_fd = os.open(held.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except (OSError, RuntimeError):
        return hold
    try:
        root = os.fstat(directory_fd)
        if (root.st_dev, root.st_ino, root.st_uid, stat.S_IMODE(root.st_mode)) != (
            held.device, held.inode, os.getuid(), 0o700,
        ):
            return hold
        try:
            fd = os.open(CLAIM_NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory_fd)
        except FileExistsError:
            return ReferenceClaimResult(ReferenceClaimState.BUSY)
        try:
            if stat.S_IMODE(os.fstat(fd).st_mode) != 0o600 or os.write(fd, body) != len(body):
                return hold  # preserve any partial marker; another claim must not run
            os.fsync(fd)
        finally:
            os.close(fd)
        return ReferenceClaimResult(ReferenceClaimState.CLAIMED, sha256(body).hexdigest())
    except OSError:
        return hold  # do not remove or retry an uncertain reservation
    finally:
        os.close(directory_fd)
