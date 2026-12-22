# Governed learning: delayed delivery confirmation (SF-090)

R10 / AC07. Preserve a redacted **Observation** and attributed **Organizational Memory**, not validated Knowledge or an automatically applied correction. The [Accepted RFC-0007](../../../rfc/RFC-0007-memory-knowledge-governed-learning-lifecycle-v1.0.0.md) and existing [CAP-002 reference](../../../../reference/python/arvectum_os_ref/memory_knowledge_governance.py) keep observation, validation and approval separate.

| Field | Bounded observation |
|---|---|
| Defect ID and scope | `SF-DEFECT-01`: one source-topic mirror readback during SF-085. No customer work, credentials, private paths, process logs or operator chat copied. |
| Observation | The bounded watch did not confirm the result (unknown). An independent read then matched the expected branch tip on both remotes while the job still ran. A later exact workflow read confirmed success for that same head. There was no second push. |
| Provenance | Keep three distinct role references: watcher outcome, both-authority ref readback, separately read exact terminal workflow. The public synthetic record carries only role IDs and allowlisted dispositions; actual receipt anchors are retained in scoped phase evidence. |
| Initial status | Captured for analysis. This is not a failed mirror, claim of underlying cause, assertion of retry safety, change of approval rules, or remedy. An unknown observation is not a failed effect. |
| Retention and purpose | One sanitized fixture record for reproduction and prevention review; no raw input or ability to promote it. A validated cause, a tested change and any governing approval remain separate. |

The [defect registration fixture](../../../../reference/python/tests/test_script_first_defect_registration.py) binds source-role provenance in the existing Memory/Knowledge contract; the next step is bounded cause analysis, not a runtime change.

## SF-091 — Causal analysis and remaining unknown

The failure to confirm was in observation, not established in the mirrored effect. The original command sequence waited for the workflow before checking the remote refs; if its wait did not return, that invocation could not deliver the subsequent exact-ref evidence. The workflow and remote refs existed independently of that watching command. Independent readback established first matching refs with the job still running and then exact terminal success. It did not establish which timeout, transport or scheduler condition caused the original missing result.

A fixture with an interrupted watcher reproduced the ordering: zero ref checks through that call, exact matching refs and terminal success through separate reads, zero publication actions in the reproduction. This demonstrates the bounded control-flow defect, not the original transport's internal cause. A missing/failed watch must stay unknown until independent readback; it is not evidence to resend, undo, or mark complete.

## SF-092 — Smallest prevention and approval boundary

Use the existing read-only check first: keep the intended topic SHA, baseline main SHA and exact existing mirror run pin; read authoritative GitHub/GitVerse refs and independently read that run's status for the exact topic head. Treat time/order as a bounded observation. Confirm only if both exact topic and baseline main refs match and the exact run is terminal success. A still-running, unknown, mismatched, ambiguous or failed receipt remains HOLD, even if one source or both refs already match. Capture the reason; do not repeat the effect.

A deterministic local check around these three observations is the next reference-only regression, not a new deployment or watcher. No contract, policy, Skill or instruction rewrite is needed to solve this instance. Any future live integration requires its own exact review and existing operational scope. Current mirror, push/hook behavior, polling cadence, owner authority and protected Skills are unchanged.

## SF-094 — Skill change not applicable to this defect

The wrong inference is preventable with the exact independent readback check already covered by the [regression](../../../../reference/python/tests/test_script_first_mirror_readback.py). It does not require residual reasoning, a replacement instruction, a different model or promotion of a Skill. The [existing source inventory](context-inventory.md) does not establish an eligible OS-bound Skill release for this path; this scoped finding is not a statement about external Skill deployments.

Disposition: **N/A for a new Skill candidate and A/B**, because an existing deterministic check meets the selected fixture criterion and no new Skill is proposed. Keep the recorded defect and regression separate from Knowledge, deployment and governing rules. If distinct future evidence actually justifies Skill work, use the appropriate versioned, authorized review path and compare exact cases without changing protected behavior automatically.

## SF-095 — Repeated fixture verification and residuals

Against `f490ce88b9e17c5b95d3a747dc693dd3a266a03c`, run the [existing lost-watch and receipt regression](../../../../reference/python/tests/test_script_first_mirror_readback.py) plus the defect provenance test, and repeat eight receipt combinations in both source/mirror observation orders. CPython 3.12.16 and 3.15.3, normal and optimized: 5/5 tests and 16/16 additional matrix rows in each regime, with network, writes and subprocesses denied. Each matrix confirmed only the two exact successful snapshot rows; the other 14 remained HOLD (4 divergent, 2 pending, 2 terminal non-success, 6 unverified). No live workflow, push or verification was replayed for this result.

Residual: distinct remote observations are not an atomic distributed read; later changes or stale/false upstream metadata are not ruled out. The native cause of the original lost watch remains unknown. The corrected criteria are a reference-only readback check, not deployment, incident closure, automatic retry, proof of ongoing mirror health, or a claim that the defect rate fell.
