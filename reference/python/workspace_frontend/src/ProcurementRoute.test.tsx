import {act, cleanup, fireEvent, render, screen, within} from "@testing-library/react";
import {afterEach, expect, it, vi} from "vitest";
import {App} from "./App";
import {Shell} from "./Shell";
import {LanguageProvider} from "./i18n";
import type {WorkspaceContext} from "./types";

const path="/api/app/v1/procurement-reference";
const context:WorkspaceContext={
  schema:"arvectum.workspace.shell-context/1",
  release:{id:"test-ui",app_api_contract:"16",classification:"bounded-internal-provisional",public_api:false},
  organization:{label:"Fixture organization",scope_resolved_server_side:true},
  actor:{label:"Fixture reader",attributable:true,scope_resolved_server_side:true,authentication_source:"test"},
  session:{csrf_token:"test-session-a",bounded:true,revocable:true,authority_provided:false},
  navigation:[{id:"today",label:"Home",href:"/",availability:"available"},{id:"work",label:"Work",href:"/work",availability:"available"}],
  data_governance:{protected_read_revalidated:true,response_minimized:"shell-context-only",canonical_state_in_browser:false},
};
const number="00000000001", at="2026-01-02T12:00:00Z";
const row={deal_id:"DL-synthetic",procurement_number:number,workflow_status:"CANDIDATE",updated_at:at,current_legal_status:"unknown",
  recorded_decision:null,recommendation:null,submission:null,outcome:{ref:"TEST-OUT",code:"WON",at,artifact_ref:null,external_outcome_verified:false}};
const view={schema:"arvectum.workspace.internal-procurement-reference/1",source_release:"1".repeat(40),project_id:"PRJ-"+"2".repeat(32),
  coverage:"admitted-identity-set-only",canonical_authority:false,observed_at:at,items:[row]};
const response=(v:unknown,status=200)=>new Response(JSON.stringify(v),{status,headers:{"Content-Type":"application/json","Cache-Control":"no-store"}});
const clickRead=()=>fireEvent.click(screen.getByRole("button",{name:"Read procurement portfolio"}));
function shell(c=context){return <Shell context={c} onLogout={()=>undefined}/>;}
afterEach(()=>{cleanup();vi.unstubAllGlobals();window.history.replaceState({},"","/");});

it("navigates inside the real App shell, reads only on demand, filters locally and discards the snapshot on leaving",async()=>{
  const calls:string[]=[];
  vi.stubGlobal("fetch",vi.fn(async(input:RequestInfo|URL,init?:RequestInit)=>{
    const url=String(input);calls.push(url);
    if(url==="/api/app/v1/context") return response(context);
    expect(url).toBe(path);
    expect(init).toMatchObject({method:"POST",mode:"same-origin",credentials:"same-origin",cache:"no-store",redirect:"error"});
    expect(new Headers(init?.headers).get("X-Arvectum-CSRF")).toBe("test-session-a");
    expect(new Headers(init?.headers).get("X-Arvectum-Workspace-Release")).toBe(__ARVECTUM_WORKSPACE_RELEASE__);
    expect(init?.body).toBeUndefined();return response(view);
  }));
  render(<LanguageProvider initialLanguage="en"><App/></LanguageProvider>);
  const nav=await screen.findByRole("navigation");
  const entry=within(nav).getByRole("link",{name:"Procurement"});
  expect(entry.getAttribute("href")).toBe("/procurement");fireEvent.click(entry);
  await screen.findByRole("heading",{level:1,name:"Procurement"});
  expect(window.location.pathname).toBe("/procurement");expect(entry.getAttribute("aria-current")).toBe("page");
  expect(screen.getByText(/count and status are unknown/)).toBeTruthy();expect(calls).toEqual(["/api/app/v1/context"]);
  clickRead();await screen.findByRole("heading",{name:number});
  fireEvent.change(screen.getByLabelText("Find by number or ID"),{target:{value:"no-match"}});
  expect(screen.queryByRole("heading",{name:number})).toBeNull();
  fireEvent.change(screen.getByLabelText("Find by number or ID"),{target:{value:"DL-syn"}});
  fireEvent.change(screen.getByLabelText("Procurement filter"),{target:{value:"outcome"}});
  expect(screen.getByRole("heading",{name:number})).toBeTruthy();expect(screen.getByText(/do not establish current legal status/)).toBeTruthy();
  fireEvent.click(within(nav).getByRole("link",{name:"Overview"}));fireEvent.click(entry);
  expect(screen.queryByRole("heading",{name:number})).toBeNull();expect(screen.getByText(/count and status are unknown/)).toBeTruthy();
  expect(calls).toEqual(["/api/app/v1/context",path]);
});

it("blocks the reader and hides its navigation when work scope is unavailable, including a direct link",()=>{
  window.history.replaceState({},"","/procurement");
  const f=vi.fn();vi.stubGlobal("fetch",f);
  render(shell({...context,navigation:context.navigation.filter(x=>x.id!=="work")}));
  expect(screen.getByRole("alert").textContent).toMatch(/unavailable in this session/);
  expect(screen.queryByRole("link",{name:"Procurement"})).toBeNull();expect(screen.queryByRole("button",{name:"Read procurement portfolio"})).toBeNull();
  expect(f).not.toHaveBeenCalled();
});

it("cannot disclose a delayed previous-session result after the active context changes",async()=>{
  window.history.replaceState({},"","/procurement");let finish!:(r:Response)=>void;
  const f=vi.fn((_url:RequestInfo|URL,_init?:RequestInit)=>new Promise<Response>(resolve=>{finish=resolve;}));vi.stubGlobal("fetch",f);
  const page=render(shell());clickRead();
  page.rerender(shell({...context,session:{...context.session,csrf_token:"test-session-b"}}));
  expect(f.mock.calls[0][1]?.signal?.aborted).toBe(true);
  await act(async()=>{finish(response(view));});
  expect(screen.queryByRole("heading",{name:number})).toBeNull();expect(screen.getByText(/count and status are unknown/)).toBeTruthy();
});

it.each([
  ["denied",()=>response({},403),/cannot read/],["expired",()=>response({},401),/cannot read/],
  ["not admitted",()=>response({detail:"REFERENCE_NOT_ADMITTED"},503),/No source is connected/],
  ["unavailable",()=>response({detail:"REFERENCE_UNAVAILABLE"},503),/unavailable or not admitted/],
  ["bad shape",()=>response({...view,items:[{}]}),/could not be verified/],
  ["unverified outcome",()=>response({...view,items:[{...row,outcome:{...row.outcome,external_outcome_verified:true}}]}),/could not be verified/],
  ["empty source",()=>response({...view,items:[]}),/could not be verified/],
  ["no cache policy",()=>new Response(JSON.stringify(view),{headers:{"Content-Type":"application/json"}}),/could not be verified/],
] as const)("hides preceding records and counts after %s",async(_case,next,message)=>{
  window.history.replaceState({},"","/procurement");vi.stubGlobal("fetch",vi.fn().mockResolvedValueOnce(response(view)).mockResolvedValueOnce(next()));
  render(shell());clickRead();await screen.findByRole("heading",{name:number});clickRead();
  expect((await screen.findByRole("alert")).textContent).toMatch(message);
  expect(screen.queryByRole("heading",{name:number})).toBeNull();expect(screen.queryByText(/Admitted set:/)).toBeNull();
});
