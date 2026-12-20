import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Shell } from "./Shell";
import type { MyWorkProjection, WorkspaceContext } from "./types";

const context: WorkspaceContext = {
  schema: "arvectum.workspace.shell-context/1",
  release: { id: "p9.04.1", app_api_contract: "2", classification: "bounded-internal-provisional", public_api: false },
  organization: { label: "ООО «Арвектум»", scope_resolved_server_side: true },
  actor: { label: "Owner operator", attributable: true, scope_resolved_server_side: true, authentication_source: "P7.04 owner-local credential" },
  session: { csrf_token: "test-only", bounded: true, revocable: true, authority_provided: false },
  navigation: [
    { id: "today", label: "Home", href: "/", availability: "available" },
    { id: "work", label: "Work", href: "/work", availability: "available" },
  ],
  data_governance: { protected_read_revalidated: true, response_minimized: "shell-context-only", canonical_state_in_browser: false }
};

const projection: MyWorkProjection = {
  schema: "arvectum.workspace.my-work/1",
  generated_at: "2026-08-21T10:00:00Z",
  projection: {
    derived: true,
    canonical_authority: false,
    organizational_authority_provided: false,
    consequential_action_available: false,
    visibility_implies_permission: false,
  },
  scope: {
    organization_resolved_server_side: true,
    actor_resolved_server_side: true,
    denied_item_counts_exposed: false,
  },
  health: {
    state: "fresh",
    code: "OK",
    message: "Attention sources are current.",
    observed_at: "2026-08-21T10:00:00Z",
    heartbeat_age_seconds: 1,
  },
  items: [{
    id: "11111111111111111111",
    kind: "waiting-input",
    group: "decision-required",
    urgency: "high",
    title: "Governed preflight is waiting",
    reason: "Decision evidence is missing.",
    source: "ЕИС / zakupki.gov.ru",
    next_step: "Inspect blockers through the governed flow.",
    evidence_mode: "live",
    observed_at: "2026-08-21T10:00:00Z",
    open_href: "/my-work?focus=11111111111111111111",
    interaction: "inspect-only",
    technical_evidence_available: true,
    authority_provided: false,
  }],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState({}, "", "/");
});

describe("P9.04 shell", () => {
  it("presents explicit context and a useful Needs Attention projection on Home", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(projection), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    })));
    window.history.replaceState({}, "", "/");
    render(<Shell context={context} onLogout={() => undefined} />);
    expect(screen.getByLabelText("Organization: ООО «Арвектум»")).toBeTruthy();
    expect(screen.getByLabelText("User: Owner operator")).toBeTruthy();
    expect(screen.getByRole("navigation", { name: "Workspace navigation" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Work" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Company overview" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button",{name:"Read summary"}));
    fireEvent.click(screen.getByRole("button",{name:"Technical records and evidence (audit)"}));
    expect(await screen.findByRole("link",{name:"Governed preflight is waiting"})).toBeTruthy();
    expect(screen.getByText(/Partial coverage: missing records/)).toBeTruthy();
  });
});

it("focused changes entry reads only the saved inbox, never portfolio or procurement",async()=>{
 window.history.replaceState({},"","/information-hub?view=changes");
 const f=vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
  expect(String(input)).toBe("/api/app/v1/roadmap-inbox");
  expect(init?.method??"GET").toBe("GET");
  expect(init?.cache).toBe("no-store");
  return new Response(JSON.stringify({coverage:"partial",pending_count:0,backup_status:"verified",items:[],sources:[]}),{status:200});
 });
 vi.stubGlobal("fetch",f);
 render(<Shell context={context} onLogout={()=>undefined}/>);
 expect(screen.getByRole("heading",{name:"Change inbox"})).toBeTruthy();
 await screen.findByText("No saved changes pending review.");
 expect(f).toHaveBeenCalledTimes(1);
 expect(screen.getByRole("link",{name:"All incoming information and sources"}).getAttribute("href")).toBe("/information-hub");
 expect(screen.queryByRole("button",{name:"Refresh sources"})).toBeNull();
 fireEvent.click(screen.getByRole("button",{name:"Refresh inbox"}));
 await screen.findByText("No saved changes pending review.");
 expect(f).toHaveBeenCalledTimes(2);
});

it.each([
  { failure: "forbidden read", status: 403 },
  { failure: "non-admitted source", status: 503 },
  { failure: "inadmissible projection", status: 200 },
])("hides the previous procurement observation in Inbox after $failure", async ({ status }) => {
  window.history.replaceState({}, "", "/information-hub");
  const deal = "DL-FICTION-SHELL-ONE";
  const observed = "2026-11-17T12:00:00Z";
  const procurement = {
    schema: "arvectum.workspace.internal-procurement-reference/1",
    source_release: "a".repeat(40),
    project_id: "PRJ-" + "b".repeat(32),
    observed_at: observed,
    coverage: "admitted-identity-set-only",
    canonical_authority: false,
    items: [{
      deal_id: deal, procurement_number: null, workflow_status: "POST_SUBMISSION",
      updated_at: observed, current_legal_status: "unknown",
      recorded_decision: null, recommendation: null, submission: null, outcome: null,
    }],
  };
  const companyUrl = "/api/app/v1/company/portfolio";
  const procurementUrl = "/api/app/v1/procurement-reference";
  const reply = (value: unknown, code = 200) =>
    new Response(JSON.stringify(value), { status: code, headers: { "Content-Type": "application/json" } });
  let finishRefresh!: (r: Response) => void;
  const refresh = new Promise<Response>((resolve) => { finishRefresh = resolve; });
  let reads = 0;
  const fetchFake = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input) === companyUrl) return reply({ projects: [] });
    expect(String(input)).toBe(procurementUrl);
    expect(init?.method).toBe("POST");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.body).toBeUndefined();
    const headers = new Headers(init?.headers);
    expect(headers.get("X-Arvectum-CSRF")).toBe(context.session.csrf_token);
    expect(headers.get("X-Arvectum-Workspace-Release")).toBe(__ARVECTUM_WORKSPACE_RELEASE__);
    reads += 1;
    return reads === 1 ? reply(procurement) : refresh;
  });
  vi.stubGlobal("fetch", fetchFake);

  render(<Shell context={context} onLogout={() => undefined} />);
  await screen.findByText("Source status and latest snapshots");
  expect(fetchFake.mock.calls.map(([input]) => String(input))).toEqual([companyUrl]);
  const card = screen.getByRole("heading", { name: "Arvectum procurements" }).closest("section");
  if (!card) throw Error("procurement section unavailable");
  const portfolio = within(card);

  fireEvent.click(portfolio.getByRole("button", { name: "Read procurement portfolio" }));
  await portfolio.findByRole("heading", { name: deal });
  fireEvent.click(portfolio.getByRole("button", { name: "Read procurement portfolio" }));
  expect(portfolio.queryByRole("heading", { name: deal })).toBeNull();
  expect(portfolio.queryByText(/Admitted set:/)).toBeNull();

  finishRefresh(status === 200 ? reply({ ...procurement, canonical_authority: true }) : reply({}, status));
  expect((await portfolio.findByRole("alert")).textContent).toContain("Previous information hidden");
  expect(portfolio.queryByRole("heading", { name: deal })).toBeNull();
  expect(portfolio.queryByText(/Admitted set:|No records in this view/)).toBeNull();
  expect(fetchFake.mock.calls.map(([input]) => String(input))).toEqual([companyUrl, procurementUrl, procurementUrl]);
});
