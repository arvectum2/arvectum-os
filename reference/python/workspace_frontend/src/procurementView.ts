// Display boundary for the existing Workspace WSF-07B projection, not source admission.
// The BFF alone checks principal, grant, expiry, timestamps and the exact identity set.
type Kind = "recorded_decision" | "recommendation" | "submission" | "outcome";
export type Evidence = {
  ref: string; at: string; code?: string; value?: string; source?: string;
  actor_type?: string; actor_reference_present?: boolean; artifact_ref?: string | null;
};
type Deal = {
  deal_id: string; procurement_number: string | null; workflow_status: string;
  updated_at: string; current_legal_status: "unknown";
} & Record<Kind, Evidence | null>;
export type View = {
  schema: "arvectum.workspace.internal-procurement-reference/1"; observed_at: string;
  source_release: string; project_id: string; coverage: "admitted-identity-set-only";
  canonical_authority: false; items: Deal[];
};

const record = (x: unknown): x is Record<string, unknown> =>
  x !== null && typeof x === "object" && !Array.isArray(x);
const keys = (x: Record<string, unknown>, allowed: string[]) =>
  Object.keys(x).length === allowed.length && allowed.every(k => Object.prototype.hasOwnProperty.call(x, k));
const matches = (x: unknown, p: RegExp): x is string => typeof x === "string" && p.test(x);
const stamp = (x: unknown): x is string => matches(x, /(?:Z|\+00:00)$/) && Number.isFinite(Date.parse(x));
const ref = (x: unknown): x is string => matches(x, /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/);
const code = (x: unknown): x is string => matches(x, /^[A-Z][A-Z0-9_]{0,63}$/);
const evidenceKinds: Kind[] = ["recorded_decision", "recommendation", "submission", "outcome"];

const evidenceKeys: Record<Kind, string[]> = {
  recorded_decision: ["ref","at","code","value","actor_type","actor_reference_present","owner_approval_verified"],
  recommendation: ["ref","at","source","value"], submission: ["ref","at","source","external_submission_verified"],
  outcome: ["ref","at","code","artifact_ref","external_outcome_verified"],
};
function evidence(x: unknown, kind: Kind): x is Evidence | null {
  if (x === null) return true;
  if (!record(x) || !keys(x, evidenceKeys[kind]) || !ref(x.ref) || !stamp(x.at)) return false;
  switch (kind) {
    case "recorded_decision": return code(x.code) && code(x.value) && code(x.actor_type) &&
      typeof x.actor_reference_present === "boolean" && x.owner_approval_verified === false;
    case "recommendation": return x.source === "AGENT_SCREENING" && code(x.value);
    case "submission": return x.source === "RECORDED_SUBMISSION_EVENT" && x.external_submission_verified === false;
    case "outcome": return code(x.code) && (x.artifact_ref === null || ref(x.artifact_ref)) && x.external_outcome_verified === false;
  }
}

export function isProcurementView(x: unknown): x is View {
  if (!record(x) || !keys(x, ["schema","observed_at","source_release","project_id","coverage","canonical_authority","items"]) ||
      x.schema !== "arvectum.workspace.internal-procurement-reference/1" ||
      x.coverage !== "admitted-identity-set-only" || x.canonical_authority !== false ||
      !matches(x.source_release, /^[0-9a-f]{40}$/) || !matches(x.project_id, /^PRJ-[0-9a-f]{32}$/) ||
      !stamp(x.observed_at) || !Array.isArray(x.items) || x.items.length < 1 || x.items.length > 21) return false;
  const seen = new Set<string>();
  return x.items.every((row: unknown) => {
    if (!record(row) || !keys(row, ["deal_id","procurement_number","workflow_status","updated_at","current_legal_status",...evidenceKinds]) ||
        !matches(row.deal_id, /^DL-[A-Za-z0-9-]{1,60}$/) || seen.has(row.deal_id) ||
        !(row.procurement_number === null || matches(row.procurement_number, /^(?:\d{11}|\d{19})$/)) ||
        !code(row.workflow_status) || !stamp(row.updated_at) || row.current_legal_status !== "unknown" ||
        !evidenceKinds.every(k => evidence(row[k], k))) return false;
    seen.add(row.deal_id);
    return true;
  });
}
