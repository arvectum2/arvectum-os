# Requirements checklist — Draft
- [ ] R01 inventory/GAP traced to current source and actual evidence.
- [ ] R02 constitutional/RFC/ADR/roadmap compatibility and authority verified.
- [ ] R03 classification/selection checked.
- [ ] R04 registry and safe fixture selection validated.
- [ ] R05 policy conflict, scope and permission checks validated.
- [ ] R06 serial execution and recovery verified.
- [ ] R07 evidence, independent review boundary and Git controls verified.
- [ ] R08 minimal fresh context and restart verified.
- [ ] R09 resource policy and measurements verified.
- [ ] R10 governed learning and regression verified.
- [ ] R11 AMC contract and accuracy verified.
- [ ] R12 AWM bounded fixtures and conformance verified.
- [ ] R13 baseline and measured metric evaluation supplied.
- [ ] R14 closure, candidate and approvals verified.
- [ ] R15 one executor, strict order, no fabricated approval.

Traceability matrix — initial baseline at SF-014; reconcile at SF-123. Dispositions describe the whole requirement, not one tested fragment. No checkbox or admission changes. See [SF-010–013 source inventory](architecture-inventory.md) and [normative requirements and criteria](spec.md). The reference test baseline is 88/88 selected existing suites in SF-011; no new end-to-end Script-first conformance is claimed.

| Requirement | Authoritative source/version | Existing implementation | Task and criterion | Test/evidence | Disposition | Authority/decision |
|---|---|---|---|---|---|---|
| R01 | RFC-0001/0002 1.0.0; roadmap 3.04.0 | Architecture and reference inventory | SF-010–015, AC01 | SF-010–013 identify exact models, runtime surfaces, and unknown bindings; SF-015 remains | PARTIAL | Inventory only; no duplicate or promotion |
| R02 | Constitution 1.2.0; Accepted RFC/ADR; AES-001 | Source precedence and owner residual authority | SF-001–003, SF-020–024, AC03/AC10 | Startup scope verified; canonical scheduling not granted by feature proposal | PARTIAL | Existing admission unchanged |
| R03 | RFC-0005 1.0.0 §3; Spec 002 Draft | Existing side-effect classes, no verified S0/S1/A1/H1 selection | SF-021–022, SF-033, AC02 | Stock execution tests prove side-effect/authority, not selection | SPECIFIED | Proposed classification cannot grant rights |
| R04 | RFC-0004 1.0.0 §3; Capability Candidate Catalog | Existing catalog and Product Contract declaration validator | SF-030–034, AC01/AC02 | Stock declaration suite verified; capability task matching/required result schema not proven | PARTIAL | Reuse catalog; registration is not authorization |
| R05 | RFC-0003/0005 1.0.0; executor-policy v2 | Reference gates and declared authority policy | SF-040–045, AC03 | Governed Execution reference tests; Spec 002 precedence/exception regression still pending | PARTIAL | Unknown, expired or conflicting authority must HOLD |
| R06 | RFC-0005 1.0.0 §3; queue v1; watchdog v1 | Declarative queue, historical audit, stock execution semantics | SF-050–058, AC04 | SF-003 linear chain; SF-012 no checked-in queue consumer verified; no transactional restart proof | PARTIAL | No active scheduler/merge admission inferred |
| R07 | AES-001; RFC-0005/0006 1.0.0 | Existing fitness, reference CI and evidence | SF-060–065, AC10 | SF-011 selected suites and accepted exact feature diffs; no negative closure proof | PARTIAL | Independent review is separate from executor and owner consent |
| R08 | RFC-0002 1.0.0 §8; RFC-0005 1.0.0 §3 | Typed Execution Context | SF-070–075, AC05 | Stock context tests verify a record envelope; no minimal restart payload observed | PARTIAL | Pin effective sources; do not import stale private context |
| R09 | Accepted engineering/authority rules; Spec 002 Draft | No verified Spec 002 resource/fallback selection | SF-080–085, AC06 | No fallback-under-unavailable-model run or cost/token comparison | SPECIFIED | Model/authority constraints stay in force |
| R10 | RFC-0007 1.0.0 §3–5 | Reference memory/knowledge governance | SF-090–095, AC07 | Stock governance suite; no repeated actual defect before/after | PARTIAL | Promotion requires its separate decision |
| R11 | RFC-0004 1.0.0; Workspace WSF-05 | Existing read-only Mission Control projections | SF-100–104, AC08 | SF-013 scoped access contract; no verified Spec 002 projection/runtime binding | PARTIAL | Company source, OS gates, view only |
| R12 | RFC-0004 1.0.0; Spec 002 Draft | AWM domain boundary; no verified OS pilot binding | SF-110–117, AC09 | SF-013 scope unknown; no fixture execution attributed to Spec 002 | BLOCKED | Explicit bounded pilot scope and matching admitted binding required |
| R13 | OS Platform Metrics; Spec 002 Draft | Metrics vocabulary; no measured Spec 002 denominator | SF-111/SF-116, SF-120–121, AC02/AC09 | No matched operational population or repeat-defect baseline | SPECIFIED | Missing metrics stay unknown |
| R14 | AES-001; RFC-0001 1.0.0; roadmap 3.04.0 | Existing regression/testing and exact candidate reviews | SF-122–127, AC10 | Earlier exact feature review is not immutable final acceptance | PARTIAL | No canonical closure from Draft |
| R15 | Spec 002 Draft; RFC-0005 1.0.0 §3 | Sequential task dependencies and one assigned executor | SF-003, SF-054–058, SF-125–126, AC04/AC10 | Exact structural count, ordered checkpoints, independent evidence; no forced overlap/restart test | PARTIAL | One executor; blocked predecessor does not authorize skipping |

| Criterion | Checkpoint and measured or missing evidence | Disposition |
|---|---|---|
| AC01 | SF-010–013 mapped model, catalog, validators and existing consumers; SF-015/SF-030–034 must prove concrete reuse instead of duplication | PARTIAL |
| AC02 | SF-033/SF-085 must show one deterministic match, no LLM call, and explicit ambiguity/refusal; not witnessed | MISSING |
| AC03 | SF-011 governed gate fixtures support a bounded reference; SF-043/SF-045 must test actual Spec 002 missing, expired and conflicting scope | PARTIAL |
| AC04 | SF-003 verified linear dependencies and SF-012 inspected declarations; SF-054–058 need a duplicate-claim/hold/restart execution witness | PARTIAL |
| AC05 | SF-011 verifies typed context, not revision-normalized checkpoint restart; SF-071–075 must show conflict and staleness checked without repeated briefing | PARTIAL |
| AC06 | SF-083/SF-085 need actual unavailable-model fixture, correct approved deterministic fallback or HOLD | SPECIFIED |
| AC07 | SF-011 verifies gated learning model; SF-093/SF-095 need the same real defect reproduced before and stopped after | PARTIAL |
| AC08 | SF-013 verified existing OS-side declaration only; SF-103–104 require parity with source, stale/unknown behavior and no implied rights | PARTIAL |
| AC09 | SF-110–117 require a separately admitted reversible AWM fixture scope, bounded source binding and failure/restart measurements | BLOCKED |
| AC10 | Exact startup/feature evidence exists; SF-062/SF-065/SF-125–127 must prove final closure denies failed, stale and absent acceptance | PARTIAL |

## Smallest reuse/repair paths (SF-015)

The rows group the actual open portions of SF-014, not extra tasks or a competing schedule. Relative effort/risk is qualitative; no savings, operating SLA or coverage baseline has been measured. Preserve the ordered plan.

| Existing gap and trace | Smallest later change or decision | Benefit and guard |
|---|---|---|
| Inventory and normative scope (R01/R02, AC01/AC10) | Reuse Accepted RFCs, AES-001 and the source map. Determine at SF-020–024 whether guidance or a reviewed standards proposal is enough; require the prescribed governance route for any binding change. | Low implementation cost; high consequence if classification is treated as new authority. Keep canonical scheduling and lifecycle unchanged. |
| Deterministic selection (R03/R04/R09, AC02/AC06) | Start with one known routine fixture; reuse the capability catalog and typed Product Contract declaration validation. Add a narrow deterministic lookup/result check only for missing fields. Eligible match, no match, ambiguous match and model unavailable must be distinguishable before testing any fallback. | High early value: one measurable decision without an LLM, with duration/call count and no tariff estimate. No second registry or automatic LLM/provider switch; no permissions from a match. |
| Policy and exception evaluation (R05, AC03) | Keep existing authority and Workflow gates; treat policy classes separately. At SF-040–045 adapt only a proven missing effective-scope/expiry/precedence input and add deny/hold fixtures. | Prevent stale and cross-scope effects. Approval is external to the evaluator; a validation result is not organizational authority. |
| Serial queue and resume (R06/R15, AC04) | Verify the actual consumer first. Use existing `.agent` vocabulary, Canonical Record and Execution Context semantics, not a competing scheduler. Prove one isolated lock/claim, legal transitions and restart/reconciliation through existing checkpoints before proposing any write path. | Protect work against duplicates and missing evidence; concurrency/writer semantics raise risk. Do not enable or re-enroll a watchdog. |
| Evidence, approval and closure (R07/R14, AC10) | Reuse AES-001, scoped CI/fitness tests and immutable artifact review. Bind source revision, result and exact independent release to a failing/passing closure check; preserve separate operator approval. | Clear, checkable release status. “Tests passed” must not become “approved” or override stale/absent evidence. |
| Minimal context and retrieval (R08, AC05) | Use the existing typed context and a bounded projection over pinned canonical sources. Prove a restart reuses only current context and refuses stale or conflicting inputs. | Less repeated briefing without copying unnecessary private material. No new memory store or context authority. |
| Repeated defects (R10, AC07) | Record one real scoped defect via existing learning semantics and add a before/after regression to the affected component. Consider a Skill or policy change only if the actual cause warrants it. | Prevention measured by the same case; no silent knowledge, Skill or policy promotion. |
| Read-only display (R11, AC08) | Reuse existing Workspace view and admitted contract; test one exact derived projection and explicit stale/unknown result before any additional field. | Keep one source of truth. No new dashboard, grant, source activation or fabricated status. |
| Pilot and measured outcome (R12/R13, AC09) | Hold product execution until an exact reversible fixture scope and domain-owned binding are admitted at SF-110. Define denominators at SF-120 before comparing like-for-like results. | Avoid claiming that the OS harness operated AWM. No production action or cross-project write; unknown baselines stay unknown. |

## SF-123 — Reconciliation against the measured reference candidate

Snapshot `393aa5511fcc2e0003dfd23e370d17ae28180901`. Preserve the initial matrix and all checkboxes above. **Reference** means a verified bounded artifact or fixture, not end-to-end operational acceptance. **Partial** means named product or process coverage is missing. **Hold** names a blocking gate. These dispositions are evidence notes, not changes to the canonical task state.

| Requirement | Current evidence compared with SF-014/015 | Remaining disposition |
|---|---|---|
| R01 | [Inventory and reuse map](architecture-inventory.md), SF-010–015 locate governed records, contracts, existing queue and product read interfaces before implementing narrow reference seams. | Reference inventory completed; no continuous live enrollment inventory. |
| R02 | [Normative fit](normative-fit.md), SF-020–024: exact rules, effects/authority split, proposed AES text not adopted. | Reference verified; actual amendment/adoption and unknown AM4 approval not inferred. |
| R03 | SF-021–022 and SF-085 `30639bfa`: stock deterministic candidate chosen with scoped authority; unknown and unavailable alternatives hold. | Reference only; no real A1/H1 dispatcher. |
| R04 | SF-030–034 `c491e6d9`: existing contract declaration, pure exact selection and one stock CAP-004 readback across four regimes. | Reference only; CAP-004 remains Incubating/Provisional, no new registry. |
| R05 | [Policy boundary](policy-boundary.md), SF-040–045 `418a62d2`: exact policy/gate, expiry, denial, stale/conflict and no exception activation. | Reference only; issuer and actual live authority remain external. |
| R06 | [Serial lane](serial-lane.md), SF-050–058 `97449b89`: strict predecessor, one exclusive fixture claim, exact checkpoint and read-only fresh process. | Partial: no actual persistent scheduler, coordinated primary/reserve fence or real host failover. |
| R07 | [Evidence/quality](evidence-closure.md), SF-060–065 `1374c449`: exact revisions, missing/failure/expiry holds, independent review, inactive Git audit/no cleanup. | Reference only; actual R14 checks separately HOLD. |
| R08 | [Context map](context-inventory.md), SF-070–075 `094dd216`: pinned scope, precedence and effective sources, one rehydrated 2,565-byte fixture with five point reads. | Reference only; source enrollment and real operator adoption unknown. |
| R09 | [Resource inventory](resource-inventory.md), SF-080–085 `30639bfa`: small actual local measured operation, limit checkpoint and no unauthorized fallback. | Reference only; real costs/tokens/platform quotas/provider changes unmeasured. |
| R10 | [Learning record](learning-evidence.md), SF-090–095 `c39f529a`: attributed sanitized observation and repeated interrupted-reader regression, no Skill promotion. | Reference prevention proof; original internal transport cause and actual recurrence rate unknown. |
| R11 | [Workspace boundary](workspace-boundary.md), SF-100–104 `6642661f`: versioned snapshot/metrics/unknown, three exact isolated consumer checks. | Partial: deployed product interface, supported write ingress and genuine adapter compatibility not admitted. |
| R12 | [Pilot scope](awm-pilot-boundary.md) and [draft statement](pilot-conformance-statement.md), SF-110–117 `7640f389`: actual contained OS receipt and distinct admitted neutral product fixture evidence. | Hold real pilot: six product families and operational source/contract/task-result binding not established. |
| R13 | [Measured versus unknown](metrics-method.md), SF-111/116/120/121 `c4c2890b`: same 1/1 fictional denominator, historical/operator/token rates unknown. | Partial reference measurement; real thresholds not evaluated. |
| R14 | SF-122 `393aa551`: actual stock 1,496, 110/110 feature cases, full local HOLD; reference reviews and mirrored pins are not all acceptance. | Hold: exact hosted/full regression, independent final acceptance, authority and canonical deployment/closure separate. |
| R15 | SF-003 and SF-054–058: one ordered executor with reviewed snapshots; cross-review is not independent authorization; no claimed shared scheduler. | Reference process verified; preserve serial method, real canonical enrollment not established. |

| Acceptance criterion | Current disposition |
|---|---|
| AC01 | Reference verified: existing components/contract/adapter reused; no competing registry. |
| AC02 | Reference verified: exact actual stock deterministic fixture with no LLM and explicit hold on absence/conflicts. |
| AC03 | Reference verified: denied/unknown/expired policies do not produce effects; no real issuer claim. |
| AC04 | Reference verified: strict prefix and one retained same-attempt claim, read-only fresh-process checks; live queue remains HOLD. |
| AC05 | Reference verified: small exact context, stale/hint rejection and no repeated briefing in fresh fixture. |
| AC06 | Reference verified: permitted software proceeds without a model; absence or resource limit holds; no model substitution. |
| AC07 | Reference verified: actual observation separated from synthetic repeated cause/control tests; no automatic promotion. |
| AC08 | Partial: isolated projections match pinned fixture source; existing Workspace consumer protects dated/unknown data and rejects unrelated schemas; new product endpoint/adapter not integrated. |
| AC09 | Partial fixture only: one OS no-LLM readback, separate four existing AWM availability tests, duplicate/restart/negative fixtures. Real pilot and six families HOLD. |
| AC10 | Reference closure negatives verified; actual final acceptance, stock hosted result, canonical closure and operational criteria HOLD. |

For final progression, retain documented stock validation and current roadmap/approval gates. Never treat a touched documentation or scoped review as a closed canonical item, active capability or permission.
