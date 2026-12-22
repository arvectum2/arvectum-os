# Implementation plan — 002-script-first
Status: Draft; date 2026-12-22. Canonical source: spec.md; sequence: tasks.md. No automatic admission. Use current roadmap and existing state/quality gates.

## Order
00 startup/Spec Kit → 01 current architecture and GAP → 02 normative Script-first compatibility → 03 capability registry → 04 policies → 05 serial queue/checkpoints → 06 evidence and quality → 07 context → 08 resource policy → 09 learning → 10 AMC contract → 11 bounded AWM pilot → 12 metrics/regression/closure.
Each gate immediately follows the last task of its phase. An unmet applicable approval is a hard hold; no dependent task may begin. Checkpoint using established repository mechanism; use no competing task state. Draft work may be prepared only where existing governance permits it. No new parallel lane or automatic roadmap admission.

## Implementation strategy
- At initial admission pin actual main SHA, constitutional version, RFC/ADR and roadmap versions; use AGENTS.md working header.
- Use GAP inventory and trace matrix to determine whether to reuse with proof, repair, implement minimal bounded extension, seek RFC/ADR/contract approval, or mark N/A with rationale. Implement no architecture before review of the corresponding decision.
- For each task read only required spec requirements, source sections, predecessor evidence and current checkpoint. Follow AES-001, record validation results and next exact ID. Use existing tests before adding missing regressions.
- Scope changes to domain-neutral software contracts and safe local/test fixtures; product-specific improvements remain with product owner. Existing production gates and operational evidence stay intact. No changes to unrelated files.
- One executor, one task at a time; no delegation. Functional perspective review sequentially (max seven iterations), independent acceptance externally scheduled when required.
- Git: preserve others' work, verify allowed branch and mirrors, commit coherent tested increments, push only per approved repository policy. Target 1-1-0 where authorized; no force, destructive cleanup or gate bypass.

## Source anchors
[Constitution](../../../constitution/CONSTITUTION.md), [RFC index](../../../rfc/README.md), [ADR index](../../../adrs/README.md), [AES-001](../../../governance/ARVECTUM-ENGINEERING-STANDARD.md), [Decision Authority](../../../governance/DECISION-AUTHORITY-POLICY.md), [Roadmap](../../../roadmap/ROADMAP.md), [Spec Kit adoption](../../.specify/ADOPTION.md). Check existing .agent files from repository root and capability catalog. Roadmap linkage/admission is an explicit task; current roadmap untouched by this draft.

## Evidence and review
Traceability: one row per requirement with source section/blob, task, existing implementation, test command/result, evidence reference, disposition and approver if applicable. Use approved storage and redaction; record no secrets/customer material in public Git. Tests: positive, negative, stale/missing/conflict, duplicate/restart, integration, regression, and scoped conformance in order. Metrics must use real denominators, record unavailable data. Final publication records candidate SHA, scope, residuals, tests and acceptance state, not speculative completion.
