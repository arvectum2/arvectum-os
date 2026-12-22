# Script-first normative fit — SF-020

Scope: governance mapping, not an approved standard, new work admission or production change. Source baseline `2723d7e9c3cdaba9e590e1ea10e9d7a64c5045ee`; Constitution 1.2.0 (ratified), roadmap 3.04.0. Owner retains authority wherever no approved delegation is proven.

**Conclusion for the current proposal:** use existing rules and a small offline implementation/guidance candidate. Choosing a deterministic method for an already-eligible operation changes how it is done, not who may do it, what may be done, its consequence or the proof required. The working categories and fallback are to be defined in SF-021/022 and remain proposals until reviewed as prescribed. No Constitutional amendment, cross-cutting RFC or ADR is needed merely to run a reversible, non-binding fixture without a new architecture decision.

| If the proposal does this | Correct route |
|---|---|
| Uses an existing eligible operation/adapter under the same scope, selection criteria, side-effect semantics and controls | Implementation/guidance and exact tests under [AGENTS.md](../../../../AGENTS.md) and [AES-001 §§4, 15, 19–20](../../../governance/ARVECTUM-ENGINEERING-STANDARD.md). Do not add broad approval rituals for no consequence. |
| Makes a reusable engineering workflow mandatory or changes obligatory checks without altering Accepted architecture | A versioned **proposed standard or project policy update**, reviewed and approved through existing authority. AES-001 0.1.0 is the Bootstrap process reference, not permission to change it. |
| Adds a domain-neutral architectural primitive, changes an Accepted execution/authority or contract boundary, or binds future storage/runtime design | **RFC** for cross-cutting architecture; **ADR** for a concrete implementation choice that constrains future work, within existing Accepted scope. [RFC-0004](../../../rfc/RFC-0004-product-contract-product-experiment-extension-model-v1.0.0.md) and [RFC-0005](../../../rfc/RFC-0005-governed-execution-workflow-model-v1.0.0.md) remain binding. [ADR-0002](../../../adrs/ADR-0002-company-workspace-durable-governed-state.md) is Company Workspace-specific, not authority for a universal store. |
| Changes constitutional meaning, core authority or governance guarantees | A dedicated amendment RFC with explicit owner approval, per [Constitution](../../../constitution/CONSTITUTION.md), Articles IX–XIII and Amendment Process. Ordinary code, policy or roadmap edits cannot do this implicitly. |
| Changes a product-facing dependency or domain behavior | Respect the product owner's scope. Propose a compatible, versioned Product Contract change where governed reliance changes. Domain logic remains with the product; accepted contracts never grant authentication/authorization or approval. |

Non-negotiable in every route: pinned effective inputs and identity, authority and approval separated from method, observable consequential effects, traceable provenance without unrelated private data, and no silent learning promotion ([RFC-0006](../../../rfc/RFC-0006-event-provenance-observability-model-v1.0.0.md), [RFC-0007](../../../rfc/RFC-0007-memory-knowledge-governed-learning-lifecycle-v1.0.0.md)). The [Decision Authority Policy](../../../governance/DECISION-AUTHORITY-POLICY.md) is **Proposed** 0.2.1, not an independent delegation. No existing authority, canonical task order or product access changed.

## Classify the operation, not the executor (SF-021; proposed labels)

Record the bounded operation and its declared effect separately: read-only, transient, canonical mutation, external mutation or organizational commitment (RFC-0005 §3). S0/S1/A1/H1 describe the **method**; they do not replace that effect classification, become an authority class, or activate the task.

| Label and distinguishing test | One practical example | Required boundary |
|---|---|---|
| S0 — mechanical script: the exact eligible input, command and output are fixed; there is no material choice | Compute an inventory manifest's SHA-256 or read exact Git refs with the already approved command. | Missing pinned input, malformed output or a different destination is HOLD, not a best-effort substitute. A fixed-command write still needs the same write admission. |
| S1 — deterministic software: valid inputs go through approved, versioned rules to a bounded result or explicit refusal | Compare two exact ref manifests: equal, destination-only, divergent, or unreadable. Same pinned inputs/rules give the same result. | A valid comparison is only a decision input. It cannot issue a Git push, approve a new mirror behavior, or suppress uncertainty by itself. |
| A1 — intellectual AI: material judgment remains after applicable approved deterministic handling and tested guidance | From a sanitized divergence summary, explain plausible causes and propose the smallest reversible check. | Record why deterministic handling is insufficient; label the proposal unverified. Do not grant access, decide which lineage wins, or execute remediation. |
| H1 — required human decision: controlling rules reserve this exact decision to a named human role | The authorized owner decides whether an incompatible destination ref may be reconciled or retained. | Deliver exact evidence/options and wait for that decision; an AI opinion, test pass, or generic standing preference is not approval. |

**Ambiguity handling.** Split mixed work: inspect (S0), compare (S1), explain only if needed (A1), obtain the reserved decision (H1), and execute the separately authorized effect only afterward. Unknown or conflicting scope, permissions, input version or material rule precedence is **HOLD** until reconciled. An unclassified operation cannot escalate automatically to AI; where the existing rule requires a human, record the actor role and reason rather than relabeling a denial as a technical weakness. A tested Skill may guide execution but does not grant permission or create a fifth method class.

## Software-first selection and explainable fallback (SF-022; proposed guidance)

1. Pin the operation, effect, input versions, governing rules and scope. Apply existing authority, access, environment, validation and required human approval gates first. A proposed allowed method cannot cure a denial or an unknown gate.
2. For an already-admitted operation, prefer the exact existing approved software; if genuinely missing, propose the smallest deterministic automation and verify it in the admitted fixture. Do not deploy an unapproved substitute. If suitable, use the exact applicable tested Skill as guidance, not a grant. An absent, incompatible or ambiguous match must be observable.
3. Use authorized AI only for a concrete residual judgment and with minimum permitted context; require validation of its output and record why software and applicable guidance were insufficient. Where the governing decision is reserved to a human, prepare evidence and stop at that role's decision. Do not send private data or change model/provider/authority by fallback.
4. After an uncertain or partial consequential result, reconcile the original execution and recorded effects before doing anything that could duplicate them. Do not retry on a different executor just to obtain a success status.

A decision record should cite the operation/effect, input and rule pins, gate result, selected capability and version (or no selection), reason and evidence reference. Keep the exact uncertainty and next authorized action; do not retain unnecessary payload or treat a decision record as execution evidence. For an eligible deterministic fixture count actual LLM calls separately; only the measured zero is a zero.

| Case | Expected review outcome |
|---|---|
| SF-FB-01: Approved exact validator matches pinned input and scope | Use the existing deterministic validator; do not consult an LLM, and record the actual run separately. |
| SF-FB-02: No eligible implementation exists, but the rule is complete and reproducible | Propose and test the smallest deterministic fixture first. Missing deployment approval still blocks operational execution. |
| SF-FB-03: A tested Skill applies but points to a command outside the current authority | HOLD that action; the Skill supplies guidance only. |
| SF-FB-04: Two candidates match with no controlling precedence, or authorization is unknown/expired | HOLD; record the conflicting pins or missing decision. No arbitrary match, alternate provider or automatic AI escalation. |
| SF-FB-05: Direct tools and tested guidance cannot answer a permitted, narrowly scoped judgment | Permit A1 as a labeled draft only when its authorized context and validation are identified; no consequential effect. |
| SF-FB-06: Governing rule requires a human or the intellectual service is unavailable | Await the reserved human decision with evidence; if no already-approved deterministic way satisfies the authorized operation, checkpoint/HOLD rather than substitute scope, credentials or model. |
| SF-FB-07: A previous invocation might already have made a consequential change | Reconcile exact prior evidence and scope; no duplicate or blind retry through any fallback. |

## Candidate AES-001 insertion (SF-023; PENDING adoption)

Proposed location: end of [AES-001 §4](../../../governance/ARVECTUM-ENGINEERING-STANDARD.md), before §5. The existing Bootstrap v0.1.0 text (blob `55e73f89dc75d3c9b3728a668eaf121e45d04078`) is unchanged. If adopted as a new compatible engineering requirement, AES-001 §20 implies a minor version proposal; this record does not assign or publish that version.

> **Выбор метода исполнения.** Для уже допущенной операции сначала применяют существующее проверенное программное средство с подходящим контрактом. Если готового средства нет, проверяют возможность небольшого детерминированного решения на допущенном стенде. Применимый проверенный Skill — руководство, а не разрешение.
>
> ИИ используют только для оставшегося содержательного суждения в допустимом контексте, с указанием причины и проверкой результата. Действие, требующее человеческого решения, остаётся за надлежащей ролью. Неопределённость в допуске или последствиях прежнего запуска требует остановки и сверки, а не альтернативного исполнения.
>
> В существующем проверяемом результате фиксируют вход и версию правил, выбранный метод или причину остановки и ссылку на доказательство. Новый порядок контроля, самостоятельный реестр или изменение полномочий этим пунктом не вводятся.

**Decision state:** PENDING exact adoption decision. Use the approved source/governance process and cite the immutable decision if the text is to become binding. There is no change to Constitution, RFC, ADR, governing checks, project scope, schedules or lifecycle. Until adoption, the current controlled reference fixture and guidance may proceed only under existing eligibility and approvals; do not enforce this draft on other projects.

## Phase 02 review and decision boundary (SF-024)

SF-020–023 was reviewed against Constitution Articles IX–XIII, Accepted RFC-0004/0005/0006/0007, ADR-0002 and AES-001. The exact phase changes only this feature note. Current Constitution, RFCs/ADRs, policies, Product Contracts, catalogs, queue, CI and reference runtime remain unchanged. The labels and examples do not add authority or replace domain ownership. No conflict was found within this nonbinding scope.

**Admitted existing scope:** continue the ordered next reference inventory and, when indicated by its own task, a contained reversible synthetic fixture under existing source/approval rules. Start with SF-030 after phase review, no live product binding, authority change, or external effect. **Not admitted:** making the proposed AES text binding; obtain a separate exact owner-governed decision before any such activation. No additional standard is required to reuse an already eligible local fixture.
