# Existing serial execution consumers (SF-050)

Scope: verify actual existing behavior before choosing any implementation (R06/R15). Reuse [SF-012's observed queue and external watchdog boundary](architecture-inventory.md); the relevant checked-in state/workflows are byte-identical at the bounded SF-045 terminal. No new current enrollment or external scheduler evidence was obtained.

| Existing surface | Actual boundary and reuse |
|---|---|
| [Executor-policy v2](../../../../.agent/executor-policy.yaml), [execution queue](../../../../.agent/execution-queue.yaml), [current task](../../../../.agent/current-task.yaml), [watchdog](../../../../.agent/watchdog.yaml) | Queue and operator/watchdog declarations exist. Since SF-012, added string references are descriptive in-memory policy/fixture code only. No new checked-in consumer loads or advances these files; they are not a transactional runner. Historical watchdog evidence remains historical. |
| [Workspace owner project queue return](../../../contracts/WSF-05-OWNER-PROJECT-QUEUE-v0.5.8.md) | Existing code `workspace_app/wsf_owner_queue.py` verifies a separately approved read-only Company snapshot. It is a display/inspection consumer (default uncomposed), not the executor queue, lease or next-task dispatcher. Do not redirect it. |
| [Canonical Record and lineage](../../../rfc/RFC-0002-canonical-record-kernel-metamodel.md) and [Governed Execution](../../../rfc/RFC-0005-governed-execution-workflow-model-v1.0.0.md) | Reference `canonical_lineage.py` reconstructs immutable versions, rejects conflict and resolves the exact effective version. Focused stock P2.02: 15/15 on Python 3.12.16 with network/writes denied. Reuse the existing Execution Context/gate semantics; the reference lineage is not a durable queue or concurrency proof. |

**Gap for the next single task:** map a serial task's stable identity, immutable candidate/predecessor and criteria/status/evidence to existing Canonical Record and Execution Context. No second authoritative queue, scheduler, automatic owner decision or new writer. Changes to existing queue/control or Project-level status are outside this fixture lane.
