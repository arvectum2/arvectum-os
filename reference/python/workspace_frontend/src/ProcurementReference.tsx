import {useEffect, useRef, useState} from "react";
import {useWorkspaceLanguage} from "./i18n";
import {isProcurementView, type Evidence, type View} from "./procurementView";

// Presentation labels only. Workflow transitions remain owned by Tender Agent.
const stageLabels: Record<string, [string,string]> = {
 NEW:["Новая закупка","New procurement"], CANDIDATE:["На рассмотрении","Candidate"],
 DOCS_ANALYSIS:["Анализ документов","Document review"], SUPPLIER_SOURCING:["Поиск поставщиков","Supplier sourcing"],
 ECONOMICS_REVIEW:["Расчёт экономики","Economics review"],
 WAITING_CEO_APPROVAL_TO_BID:["Ожидает решения об участии","Awaiting decision to bid"],
 BID_PREPARATION:["Подготовка заявки","Bid preparation"], PRE_SUBMISSION:["Проверка перед подачей","Pre-submission review"],
 SUBMISSION:["Этап подачи","Submission stage"], POST_SUBMISSION:["После этапа подачи","Post-submission stage"],
 OUTCOME_CAPTURE:["Регистрация результата","Recording outcome"], DECLINED_TO_BID:["Отказ от участия","Declined to bid"],
 REJECTED_EARLY:["Снята с рассмотрения","Rejected early"], UNKNOWN:["Неизвестно","Unknown"],
};
const outcomeLabels: Record<string, [string,string]> = {
 WON:["Победа","Won"], LOST:["Проигрыш","Lost"], REJECTED:["Отклонение","Rejected"],
 CANCELLED:["Отмена","Cancelled"], UNKNOWN:["Неизвестно","Unknown"],
};

type State = {kind:"idle"|"loading"|"denied"|"not-admitted"|"unavailable"|"invalid"} | {kind:"ready"; data:View};

export function ProcurementReference({csrfToken}:{csrfToken:string}) {
 const {text,language}=useWorkspaceLanguage();
 const [state,setState]=useState<State>({kind:"idle"});
 const [filter,setFilter]=useState("all"), [query,setQuery]=useState("");
 const pending=useRef<AbortController|null>(null);
 useEffect(()=>{
   function clear() {
     pending.current?.abort(); pending.current=null;
     setState({kind:"idle"}); setFilter("all"); setQuery("");
   }
   const restored=(event:PageTransitionEvent)=>{if(event.persisted) clear();};
   window.addEventListener("pagehide",clear); window.addEventListener("pageshow",restored);
   return ()=>{pending.current?.abort();window.removeEventListener("pagehide",clear);window.removeEventListener("pageshow",restored);};
 },[]);
 const date=(v:string)=>new Date(v).toLocaleString(language==="ru"?"ru-RU":"en-GB");
 async function load() {
   if (!csrfToken || pending.current) return;
   const controller=new AbortController(); pending.current=controller;
   const publish=(s:State)=>{if(!controller.signal.aborted) setState(s);};
   setState({kind:"loading"}); // discard the previous snapshot before any new read
   try {
     const response=await fetch("/api/app/v1/procurement-reference",{
       method:"POST",mode:"same-origin",credentials:"same-origin",redirect:"error",cache:"no-store",
       signal:controller.signal,headers:{"X-Arvectum-Workspace-Release":__ARVECTUM_WORKSPACE_RELEASE__,"X-Arvectum-CSRF":csrfToken},
     });
     if (response.status===401 || response.status===403) {publish({kind:"denied"});return;}
     if (!response.ok) {
       const reply=response.status===503 ? await response.json().catch(()=>null) : null;
       publish({kind:reply?.detail==="REFERENCE_NOT_ADMITTED"?"not-admitted":"unavailable"});return;
     }
     if (!(response.headers.get("Cache-Control")??"").toLowerCase().split(",").some(v=>v.trim()==="no-store") ||
         response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase()!=="application/json") {
       publish({kind:"invalid"}); return;
     }
     const v:unknown=await response.json();
     publish(isProcurementView(v)?{kind:"ready",data:v}:{kind:"invalid"});
   } catch {publish({kind:"unavailable"});}
   finally {if (pending.current===controller) pending.current=null;}
 }
 const data=state.kind==="ready"?state.data:null;
 const visible=data?.items.filter(r=>{
   const needle=query.trim().toLowerCase();
   return (!needle || (r.procurement_number??"").includes(needle) || r.deal_id.toLowerCase().includes(needle)) &&
     (filter==="all" || (filter==="submitted" ? !!r.submission : filter==="outcome" ? !!r.outcome : !r.recorded_decision));
 })??[];
 return <section className="company-card" aria-labelledby="procurement-register-title">
 <h2 id="procurement-register-title">{text("Портфель закупок","Procurement portfolio")}</h2>
 <p>{text("Источник: реестр Tender Agent (WSF-07B). В портфель входят только записи, разрешённые для этого сеанса.", "Source: Tender Agent registry (WSF-07B). The portfolio covers only records admitted for this session.")}</p>
 {state.kind==="idle" && <p role="status">{text("Подключение к реестру не проверено. Количество и состояние закупок неизвестны.", "The registry connection has not been checked. Procurement count and status are unknown.")}</p>}
 {state.kind==="loading" && <p role="status">{text("Проверяем доступ и читаем согласованный набор…", "Checking access and reading the admitted set…")}</p>}
 <button type="button" disabled={state.kind==="loading" || !csrfToken} onClick={()=>void load()}>{state.kind==="loading"?text("Получаем портфель…","Reading portfolio…"):text("Получить портфель закупок","Read procurement portfolio")}</button>
 {state.kind==="not-admitted" && <p role="alert">{text("Источник не подключён для этого сеанса. Число закупок неизвестно.", "No source is connected for this session. The procurement count is unknown.")}</p>}
 {state.kind==="unavailable" && <p role="alert">{text("Реестр недоступен или источник не допущен. Прежние сведения скрыты; это не означает, что закупок нет.", "The registry is unavailable or not admitted. Previous records are hidden; this does not mean there are no procurements.")}</p>}
 {state.kind==="denied" && <p role="alert">{text("Нет доступа к реестру в этом сеансе. Сведения о закупках скрыты.", "This session cannot read the registry. Procurement information is hidden.")}</p>}
 {state.kind==="invalid" && <p role="alert">{text("Ответ реестра не подтверждён. Непроверенные сведения и счётчики не показаны.", "The registry response could not be verified. No unverified records or counts are shown.")}</p>}
 {data&&<>
  <p>{text("Получено","Observed")}: {date(data.observed_at)}. {text("Согласованный набор: ","Admitted set: ")}{data.items.length}</p>
  <p>{text("Есть запись подачи: ","Recorded submission: ")}{data.items.filter(r=>r.submission).length} · {text("Есть запись результата: ","Recorded outcome: ")}{data.items.filter(r=>r.outcome).length}</p>
  <p>{text("Записи не подтверждают текущий юридический статус, факт внешнего действия или одобрение собственника.","Records do not establish current legal status, external action or Owner approval.")}</p>
  <label>{text("Поиск по номеру или ID","Find by number or ID")} <input type="search" maxLength={70} value={query} onChange={e=>setQuery(e.target.value)}/></label>
  <label>{text("Фильтр закупок","Procurement filter")} <select value={filter} onChange={e=>setFilter(e.target.value)}>
   <option value="all">{text("Все согласованные","All admitted")}</option>
   <option value="undecided">{text("Нет записи решения","No decision record")}</option>
   <option value="submitted">{text("Есть запись подачи","Submission recorded")}</option>
   <option value="outcome">{text("Есть запись результата","Outcome recorded")}</option>
  </select></label>
  {!visible.length&&<p role="status">{text("Нет записей в выбранном представлении.","No records in this view.")}</p>}
  {visible.map(r=><article key={r.deal_id} className="company-card">
    <h3>{r.procurement_number??r.deal_id}</h3>
    <p>{text("Состояние процесса","Workflow state")}: {text(...(stageLabels[r.workflow_status]??stageLabels.UNKNOWN))} · {text("Обновлено","Updated")}: {date(r.updated_at)}</p>
    <p>{text("Зафиксированное решение","Recorded decision")}: {r.recorded_decision?<>
      {r.recorded_decision.value} · {r.recorded_decision.actor_type} · {date(r.recorded_decision.at)}
      {r.recorded_decision.actor_reference_present===false&&text(" (нет ссылки на автора)"," (actor reference missing)")}
    </>:text("Нет подтверждённой записи","No confirmed record")}</p>
    <p>{text("Рекомендация системы","System recommendation")}: {r.recommendation?.value??text("Неизвестно","Unknown")}</p>
    <p>{text("Запись подачи","Submission record")}: {r.submission?date(r.submission.at):text("Нет сведений","Unknown")}</p>
    <p>{text("Запись результата","Outcome record")}: {r.outcome?text(...(outcomeLabels[r.outcome.code??"UNKNOWN"]??outcomeLabels.UNKNOWN))+" · "+date(r.outcome.at):text("Нет сведений","Unknown")}</p>
    <details><summary>{text("Источники записи","Evidence references")}</summary><p>{r.deal_id} · {r.workflow_status}</p>
      {([r.recorded_decision,r.recommendation,r.submission,r.outcome]).filter((e):e is Evidence=>e!==null).map((e,i)=><p key={i}>{e.ref} · {date(e.at)}{e.artifact_ref?" · "+e.artifact_ref:""}</p>)}
    </details>
  </article>)}
  <details><summary>{text("Происхождение сводки","Snapshot provenance")}</summary><p>WSF-07B · <code>arvectum.workspace.internal-procurement-reference/1</code></p><p>Release <code>{data.source_release}</code></p><p>{text("Проект","Project")}: {data.project_id}</p><a href="/projects">{text("Открыть проекты","Open projects")}</a></details>
 </>}
 </section>;
}
