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
