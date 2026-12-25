# AWM paired homepage release handoff (OS reference adapter)

This adapter is the source-only boundary between AWM's paired-release review and the established Arvectum OS authorized release workflow. One deterministic handoff identifies the Beelink renderer, Mac mini reader, and exact prior pair used as the rollback reference. It does not grant authority; the existing release authority must separately authenticate the exact handoff and permit the fixed transition.

## Workflow

1. AWM produces `awm.homepage.paired-release-review/1`, after ordinary component tests and independent review. The OS reference adapter validates the schema and review digest; it rejects partially specified, tampered or extra-scope records. It emits `arvectum.os.awm.homepage-release-handoff/1`, scoped only to the existing public homepage observation version. This is one handoff, not a new admission or an executable command.
2. The existing authorized read-only inventory supplies the active and staged renderer/reader digests. The adapter describes the state. When both staged components match and both active components match the previous pair, it reports `STAGED_AWAIT_EXISTING_RELEASE_DECISION`. Only the existing authenticated release executor is responsible for approving and performing the actual transition. No new target, command, credential, schedule or authority is implied.
3. During a transition, a mixed or unknown active pair stops automatic progress. If a failure is reported, the reference retains the known previous pair for the existing authorized recovery process; an unknown state must be reconciled rather than blindly retried. When the new pair matches, the adapter still reports that real verification is required. No state emits operational GO. Real fresh receipts and panel verification remain with the established chain.

Two machines cannot be atomically switched by a local reference function. The actual fixed, authorized deployment adapter, control integration and rollback at the service boundary are still implementation tasks. Do not substitute the reference handoff for the running hourly coordinator or change its trust/admission files by hand.

## Reference verification

From `reference/python`:

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_homepage_release_handoff.py -v

The fixtures model ready, mixed, failed, restored, unknown, tampered and candidate states. They never execute remote operations. A current staged pair can be classified with read-only inventory without changing it. The digest of the handoff is a binding reference, not a signature or permission.
