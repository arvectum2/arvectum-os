# Sequential tasks — 002-script-first
Status: Draft; 80 tasks in 13 ordered phases. All initially OPEN (not admitted by this file). No [P] or parallel tasks.

Each task depends on the preceding task; first task of a phase depends on previous gate. Gates depend on all tasks in that phase. For every task read spec.md only for referenced R identifiers, plus linked canonical sources and predecessor evidence. Execute → verify → correct → verify → record evidence/checkpoint → next eligible task. Reuse verified components; do not implement duplicates. Status OPEN / IN_PROGRESS / BLOCKED / PASS / NOT_APPLICABLE (reason and authority). A gate passes only with evidence and required approvals; N/A must have explicit rationale. Mandatory independent acceptance cannot be performed by the single executor. Never skip a blocked dependency. Use AGENTS.md, AES-001 and approved task source, not this draft as independent authority.

## Phase 00 — Startup and admission (R02,R15)

- [ ] SF-000 — Check ARC status, repository identity, current commit and working tree; if unavailable follow authorized ARC-first recovery policy; do not bypass control.
  - Depends: admission to read/prepare. Acceptance/evidence: Observed access/identity and clean or explicitly reconciled state.

- [ ] SF-001 — Read AGENTS.md, full Constitution, RFC/ADR indexes and relevant Accepted texts, AES-001, decision authority, canonical roadmap, Spec Kit adoption, continuous execution policy and relevant Skills.
  - Depends: SF-000. Acceptance/evidence: Working header, source versions/SHA, conflicts and authority recorded.

- [ ] SF-002 — Check branch, worktrees, PRs, mirrors and unrelated changes read-only; preserve all work.
  - Depends: SF-001. Acceptance/evidence: Repository inventory and any blocker recorded.

- [ ] SF-003 — Verify this package under existing Spec Kit conventions, traceability and candidate roadmap linkage; obtain required admission to change canonical scheduling.
  - Depends: SF-002. Acceptance/evidence: Draft/admitted scope distinguished; source and task dependencies validated.

- [ ] GATE-00 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-003.

## Phase 01 — Existing OS inventory and GAP (R01,R02)

- [ ] SF-010 — Map current architecture, lifecycle, responsibilities: Governed Execution, Execution Context, Canonical Records, Events, Provenance, Learning and Product Contracts.
  - Depends: GATE-00. Acceptance/evidence: Source citations and boundaries recorded.

- [ ] SF-011 — Inventory current reference runtime, apps, schemas, validators, tests, CI and tools; distinguish docs/experiment/verified implementation/readiness.
  - Depends: SF-010. Acceptance/evidence: Implementation paths and executable evidence mapped.

- [ ] SF-012 — Inspect .agent/current-task.yaml, execution-queue.yaml, executor-policy.yaml, watchdog.yaml, checkpoints and actual consumers.
  - Depends: SF-011. Acceptance/evidence: Declarative versus executable coverage proven.

- [ ] SF-013 — Read scoped integration contracts with AMC, ARC, Skills, Infrastructure, AWM, Tender Agent, Data Platform.
  - Depends: SF-012. Acceptance/evidence: Interface boundaries and product ownership mapped; no unrelated reads.

- [ ] SF-014 — Complete traceability coverage for R01–R15 and AC01–AC10 using IMPLEMENTED_VERIFIED, IMPLEMENTED_UNVERIFIED, PARTIAL, SPECIFIED, MISSING, NOT_APPLICABLE, BLOCKED.
  - Depends: SF-013. Acceptance/evidence: Each row links source, implementation and evidence, or explains absence.

- [ ] SF-015 — For each real gap propose smallest reuse/repair/extension; justify any new mechanism and estimate benefit/risk.
  - Depends: SF-014. Acceptance/evidence: GAP report reconciled; no duplicate component proposed.

- [ ] GATE-01 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-015.

## Phase 02 — Normative Script-first (R02,R03)

- [ ] SF-020 — Map Script-first to existing Constitution/RFC/ADR/standards, determine whether implementation, standard update, RFC/ADR or amendment needed.
  - Depends: GATE-01. Acceptance/evidence: Normative decision path documented.

- [ ] SF-021 — Map existing operation classification or propose S0/S1/A1/H1 with examples and ambiguity handling.
  - Depends: SF-020. Acceptance/evidence: Defined, reviewable classification.

- [ ] SF-022 — Specify software-first selection and explainable fallback; retain required approval and safe hold.
  - Depends: SF-021. Acceptance/evidence: Positive and negative decision cases documented.

- [ ] SF-023 — Prepare minimal applicable standard change or RFC proposal, no status promotion without approval.
  - Depends: SF-022. Acceptance/evidence: Canonical decision references or explicit pending state.

- [ ] SF-024 — Review against accepted architecture and product boundaries, complete required decision gates.
  - Depends: SF-023. Acceptance/evidence: Admitted scope identified or sequence held.

- [ ] GATE-02 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-024.

## Phase 03 — Registered deterministic capabilities (R03,R04)

- [ ] SF-030 — Inventory existing scripts/CLI/API/validators/adapters/planners by declared interface, including tests.
  - Depends: GATE-02. Acceptance/evidence: Reusable capabilities and owners mapped.

- [ ] SF-031 — Extend existing registration/catalog contract only for missing R04 fields; no second canonical registry.
  - Depends: SF-030. Acceptance/evidence: Schema/contract and compatibility reviewed.

- [ ] SF-032 — Validate required fields, unique ID/version, permissions, compatibility, result schema and test references.
  - Depends: SF-031. Acceptance/evidence: Positive/negative schema tests PASS.

- [ ] SF-033 — Implement or verify deterministic matching against declared task requirements; unknown/unapproved capability never executed.
  - Depends: SF-032. Acceptance/evidence: Allowed match, ambiguity, absent and denied cases tested.

- [ ] SF-034 — Execute only approved local/test fixture capabilities; verify stable result and evidence.
  - Depends: SF-033. Acceptance/evidence: Reproducible fixture output with zero LLM calls.

- [ ] GATE-03 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-034.

## Phase 04 — Machine-checkable policies (R05)

- [ ] SF-040 — Inventory policies and authoritative scope, owner, source, version and approval status.
  - Depends: GATE-03. Acceptance/evidence: Policy mapping complete.

- [ ] SF-041 — Classify policy as machine-checkable, executable, interpretive, or human decision.
  - Depends: SF-040. Acceptance/evidence: Classification and examples recorded.

- [ ] SF-042 — Reuse or extend existing executor-policy mechanism with scope, precedence, conditions, exceptions and source references.
  - Depends: SF-041. Acceptance/evidence: Versioned schema and compatibility test.

- [ ] SF-043 — Verify pre-operation permission checking and denial/hold for unknown or conflicting authority.
  - Depends: SF-042. Acceptance/evidence: Allowed/denied/unknown tests PASS.

- [ ] SF-044 — Represent exception scope, authority, rationale, expiry and escalation without auto-approval.
  - Depends: SF-043. Acceptance/evidence: Expired/missing exception rejected.

- [ ] SF-045 — Run policy regression including conflicting, stale, expired and cross-scope fixtures.
  - Depends: SF-044. Acceptance/evidence: Required policy checks PASS; no authority widening.

- [ ] GATE-04 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-045.

## Phase 05 — Serial task queue (R06,R15)

- [ ] SF-050 — Verify existing queue and runtime consumers before changing them.
  - Depends: GATE-04. Acceptance/evidence: Evidence of actual behavior and gaps.

- [ ] SF-051 — Reuse Canonical Record and Execution Context with task identity, predecessor, criteria, status and evidence.
  - Depends: SF-050. Acceptance/evidence: Contract mapping with no second authority.

- [ ] SF-052 — Validate allowed transitions and invalid close prevention.
  - Depends: SF-051. Acceptance/evidence: State transition tests PASS.

- [ ] SF-053 — Verify deterministic next admitted task selection from scope, dependency, priority and authority.
  - Depends: SF-052. Acceptance/evidence: Stable selection; held predecessor blocks dependent.

- [ ] SF-054 — Enforce one active task in feature; verify duplicate claim and concurrent start rejection in isolated tests.
  - Depends: SF-053. Acceptance/evidence: Single execution verified, no additional agents.

- [ ] SF-055 — Verify checkpoint records evidence, state, exact next action and blocker, and protects prior state.
  - Depends: SF-054. Acceptance/evidence: Checkpoint validation tests PASS.

- [ ] SF-056 — Test resume after restart, session end, temporary error or resource limit without duplication.
  - Depends: SF-055. Acceptance/evidence: Recovery cases reproducible.

- [ ] SF-057 — Verify watchdog reports observable inactivity/stale checkpoint/inconsistent state; no automatic authority increase or fabricated status.
  - Depends: SF-056. Acceptance/evidence: Watchdog fixtures correctly classified.

- [ ] SF-058 — Test complete serial lifecycle including success, failure, hold, correction and resume.
  - Depends: SF-057. Acceptance/evidence: Integration evidence for full cycle.

- [ ] GATE-05 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-058.

## Phase 06 — Evidence and quality gates (R07,R14)

- [ ] SF-060 — Inventory AES-001, CI, fitness tests, conformance and mandatory acceptance checks.
  - Depends: GATE-05. Acceptance/evidence: Applicable closure checklist.

- [ ] SF-061 — Define or reuse evidence contract: input revisions, execution ID, artifacts, tests and approvals.
  - Depends: SF-060. Acceptance/evidence: Evidence schema and version binding tested.

- [ ] SF-062 — Verify gate denies missing, stale, failed evidence; test successful evidence closure.
  - Depends: SF-061. Acceptance/evidence: Gate fixtures PASS.

- [ ] SF-063 — Represent independent review requirement and waiting state separately from executor self-review.
  - Depends: SF-062. Acceptance/evidence: No self-approval; separate authority recorded.

- [ ] SF-064 — Verify read-only Git audit for branches, trees, PRs, exact SHAs and mirror divergence; do not auto-delete/force.
  - Depends: SF-063. Acceptance/evidence: Audit evidence and safe remediation proposal.

- [ ] SF-065 — Run negative closure regression, including absent approval and outdated candidate.
  - Depends: SF-064. Acceptance/evidence: Invalid closure prevented.

- [ ] GATE-06 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-065.

## Phase 07 — Context (R08)

- [ ] SF-070 — Inventory authoritative decisions, policies, tasks, contracts, knowledge and Skills.
  - Depends: GATE-06. Acceptance/evidence: Sources with precedence and version anchors.

- [ ] SF-071 — Reuse Execution Context or bounded extension with minimal necessary task context.
  - Depends: SF-070. Acceptance/evidence: Context schema and coverage test.

- [ ] SF-072 — Verify source precedence and reject conflicting stale chat/cache input.
  - Depends: SF-071. Acceptance/evidence: Conflict fixtures PASS.

- [ ] SF-073 — Load only current task, cited sources and relevant requirements; measure payload size.
  - Depends: SF-072. Acceptance/evidence: Minimal context demonstration.

- [ ] SF-074 — Check freshness, revisions, scope and applicability before relying on data.
  - Depends: SF-073. Acceptance/evidence: Stale/missing context detected.

- [ ] SF-075 — Restart test session using checkpoint and canonical references, no repeated owner explanation.
  - Depends: SF-074. Acceptance/evidence: Resume test and context evidence.

- [ ] GATE-07 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-075.

## Phase 08 — Resources (R09)

- [ ] SF-080 — Inventory available software, intellectual executors, approved environments and constraints.
  - Depends: GATE-07. Acceptance/evidence: Scope and capabilities documented.

- [ ] SF-081 — Document approved selection policy by complexity, quality, availability, cost and authority; no unapproved model change.
  - Depends: SF-080. Acceptance/evidence: Policy mapping and deterministic test cases.

- [ ] SF-082 — Collect duration, calls, available token/cost measures, limitations.
  - Depends: SF-081. Acceptance/evidence: Measurement schema and fixture evidence.

- [ ] SF-083 — Test resource limit handling: checkpoint/hold or approved alternative only.
  - Depends: SF-082. Acceptance/evidence: No unauthorized fallback.

- [ ] SF-084 — Review provider independence and bounded declared implementation dependencies.
  - Depends: SF-083. Acceptance/evidence: Portability gap disposition.

- [ ] SF-085 — Verify deterministic fixture selects software over LLM; unknown eligible alternative does not bypass gate.
  - Depends: SF-084. Acceptance/evidence: Routing regression PASS.

- [ ] GATE-08 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-085.

## Phase 09 — Governed learning (R10)

- [ ] SF-090 — Reuse governed learning to register operational defects with provenance and scope; anonymize sensitive data.
  - Depends: GATE-08. Acceptance/evidence: Defect record contract.

- [ ] SF-091 — Analyze reproducible defect root cause rather than symptom.
  - Depends: SF-090. Acceptance/evidence: Evidence-backed cause/unknown explicitly stated.

- [ ] SF-092 — Choose proportional prevention in order: check, deterministic automation, contract, policy, Skill, instruction.
  - Depends: SF-091. Acceptance/evidence: Rationale and approved change path.

- [ ] SF-093 — Create missing regression reproducing selected defect before/after repair.
  - Depends: SF-092. Acceptance/evidence: Reproducible negative and corrected test.

- [ ] SF-094 — Prepare Skill improvement if applicable, A/B and independent review per policy; no protected promotion.
  - Depends: SF-093. Acceptance/evidence: Review candidate or justified N/A.

- [ ] SF-095 — Verify repeated selected defect scenarios and record residuals.
  - Depends: SF-094. Acceptance/evidence: Regression evidence, no fabricated success.

- [ ] GATE-09 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-095.

## Phase 10 — AMC (R11)

- [ ] SF-100 — Inspect applicable AMC contracts and existing UI/state projection; no competing dashboard.
  - Depends: GATE-09. Acceptance/evidence: Boundary and reuse analysis.

- [ ] SF-101 — Specify or verify versioned read-only task/status/checkpoint/policy/evidence projection.
  - Depends: SF-100. Acceptance/evidence: Contract validated.

- [ ] SF-102 — Specify or verify metrics projection using source data and missing-data semantics.
  - Depends: SF-101. Acceptance/evidence: Metric contract tested.

- [ ] SF-103 — Compare projection with authoritative state and stale/unknown status cases.
  - Depends: SF-102. Acceptance/evidence: Consistency tests PASS.

- [ ] SF-104 — Run permitted isolated contract/integration test.
  - Depends: SF-103. Acceptance/evidence: Integration evidence or explicit hold.

- [ ] GATE-10 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-104.

## Phase 11 — Bounded AWM pilot (R12,R13)

- [ ] SF-110 — Select reversible test scope and obtain required pilot/admission authority; no production or real customer action implied.
  - Depends: GATE-10. Acceptance/evidence: Scope, environment, approval and rollback documented.

- [ ] SF-111 — Measure baseline for eligible operations, time, LLM use and owner involvement; explicitly mark missing values.
  - Depends: SF-110. Acceptance/evidence: Baseline dataset and denominator.

- [ ] SF-112 — Verify existing domain adapters with fixtures: availability, SSL, backup, mail events, ticket deduplication/registration, SLA and reports.
  - Depends: SF-111. Acceptance/evidence: Per-scenario actual test results; no real customer calls.

- [ ] SF-113 — Map integration through approved Product Contracts; keep AWM logic in AWM.
  - Depends: SF-112. Acceptance/evidence: Boundary, schema and compatibility checks.

- [ ] SF-114 — Run eligible fixture sequence with LLM unavailable.
  - Depends: SF-113. Acceptance/evidence: Results and LLM count recorded.

- [ ] SF-115 — Test failed source, operation error, duplicate event and restart with fixtures.
  - Depends: SF-114. Acceptance/evidence: No false success/duplicate; recovery evidence.

- [ ] SF-116 — Compare measured results to baseline for like scope; state any missing data.
  - Depends: SF-115. Acceptance/evidence: Metric evaluation with limitations.

- [ ] SF-117 — Write scoped Conformance Statement with lifecycle, environment, maturity, boundaries, gaps, authority and review.
  - Depends: SF-116. Acceptance/evidence: Reviewable statement; no unsupported operational claim.

- [ ] GATE-11 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-117.

## Phase 12 — Metrics and closure (R13,R14,R15)

- [ ] SF-120 — Define each metric formula, denominator, source, period and missing-data semantics.
  - Depends: GATE-11. Acceptance/evidence: Method reproducible.

- [ ] SF-121 — Compare against R13 proposed targets; do not invent baseline or outcomes.
  - Depends: SF-120. Acceptance/evidence: Measured results or explicit unknown.

- [ ] SF-122 — Run required affected architecture, policy, queue, contracts, security, recovery, compatibility and regression checks.
  - Depends: SF-121. Acceptance/evidence: Command/results and candidate identity recorded.

- [ ] SF-123 — Reconcile initial and final GAP traceability rows.
  - Depends: SF-122. Acceptance/evidence: All requirements have disposition/evidence.

- [ ] SF-124 — Update approved canonical documentation, catalog and roadmap status only within authority; preserve history and gates.
  - Depends: SF-123. Acceptance/evidence: No competing source of truth.

- [ ] SF-125 — Prepare immutable candidate, evidence and instructions for authorized independent reviewer; hold if mandatory reviewer unavailable.
  - Depends: SF-124. Acceptance/evidence: Candidate exact SHA and review/approval state.

- [ ] SF-126 — Use authorized Git procedures to commit/push changes after required checks, verify GitHub/GitVerse corresponding SHA and 1-1-0 when approved.
  - Depends: SF-125. Acceptance/evidence: Actual remote and local evidence; failures not hidden.

- [ ] SF-127 — Report fulfilled requirements, reuse/new components, tests, metrics, residual risks, decisions, review state and actual readiness.
  - Depends: SF-126. Acceptance/evidence: Accurate final status, no DONE unless all applicable gates PASS.

- [ ] GATE-12 — verify all phase tasks, applicable requirements, source traceability and required approvals. Hold on material deficiencies; evidence: phase review and next allowed task. Depends: SF-127.
