import { useNavigate } from "react-router-dom";
import {
  AlarmClock, AlertOctagon, Bell, CalendarClock, CheckCircle2, ClipboardList, Download, FileWarning, MailQuestion,
  RefreshCw, Users,
} from "lucide-react";
import { MOM_STATE, SEVERITY, api, fmtDT, fmtDate, fmtTime, parse, relative, sameDay, useAction, useAuth, useData } from "../lib";
import { Badge, Card, Empty, Loading, StateBadge } from "../ui";

export function Kpi({ icon: Icon, label, value, sub, tone, onClick }) {
  return (
    <button className="card kpi" onClick={onClick}>
      <div className="k-top"><span className={`k-ic ${tone}`}><Icon size={16} /></span>{label}</div>
      <div className="k-val">{value ?? "–"}</div>
      <div className="k-sub">{sub}</div>
    </button>
  );
}

function greeting(d) {
  const h = d.getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export async function downloadExcel(toast) {
  const res = await api("/export/excel", { raw: true });
  if (!res.ok) throw new Error("Could not build the Excel file");
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = (res.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || "ORBIT_Log.xlsx";
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  toast && toast("Excel log downloaded");
}

function Workload({ days, now }) {
  const max = Math.max(1, ...days.map(d => d.meetings + d.deadlines));
  return (
    <div>
      <div className="bars" role="img" aria-label="Meetings and deadlines over the next 14 days">
        {days.map(d => {
          const dt = new Date(`${d.date}T00:00`);
          const today = sameDay(dt, now);
          return (
            <div className="b" key={d.date} title={`${fmtDate(d.date)}: ${d.meetings} meeting(s), ${d.deadlines} deadline(s)`}>
              <div className="stack" style={{ height: `${((d.meetings + d.deadlines) / max) * 100}%`, minHeight: d.meetings + d.deadlines ? 4 : 0 }}>
                <div style={{ flex: d.meetings, background: "var(--brand)" }} />
                <div style={{ flex: d.deadlines, background: "var(--warn)" }} />
              </div>
              <span className={`lab ${today ? "today" : ""}`}>{today ? "Today" : dt.toLocaleDateString("en-GB", { weekday: "narrow" })}{!today && <><br />{dt.getDate()}</>}</span>
            </div>
          );
        })}
      </div>
      <div className="legend" style={{ marginTop: 10 }}>
        <span><i style={{ background: "var(--brand)" }} />Meetings</span><span><i style={{ background: "var(--warn)" }} />Deadlines</span>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const nav = useNavigate();
  const { user, can } = useAuth();
  const { data, error, reload } = useData("/dashboard");
  const [run, busy] = useAction();
  const [dl, dlBusy] = useAction();
  if (!data) return <Loading error={error} retry={reload} />;
  const k = data.kpis;
  const now = parse(data.now);
  const next = data.upcoming_meetings[0];

  return (
    <>
      <div className="page-head">
        <div className="grow">
          <h1>{greeting(now)}, {(user.full_name || user.username).split(" ")[0]}</h1>
          <p>{now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
            {next ? ` · Next meeting ${relative(next.start_at, now)}: ${next.title}` : ""}</p>
        </div>
        {can("manager") && <button className="btn" disabled={busy} onClick={() => run(() => api("/mailbox/sync", { method: "POST" }), r => r.ok ? `Mailbox checked — ${r.new} new e-mail(s)` : r.error)}>
          <RefreshCw size={16} className={busy ? "spin" : ""} style={busy ? { animation: "spin 1s linear infinite" } : null} />Check mail now</button>}
        <button className="btn" disabled={dlBusy} onClick={() => dl(() => downloadExcel())}><Download size={16} />Excel log</button>
      </div>

      <div className="grid g-kpi">
        <Kpi icon={CalendarClock} tone="tone-brand" label="Upcoming meetings" value={k.meetings_upcoming} sub={`${k.meetings_today} today`} onClick={() => nav("/meetings?f=upcoming")} />
        <Kpi icon={FileWarning} tone="tone-warn" label="MoM pending" value={k.mom_pending} sub="Held, minutes awaited" onClick={() => nav("/meetings?f=mom_pending")} />
        <Kpi icon={AlertOctagon} tone="tone-bad" label="Overdue" value={k.overdue} sub={`${k.tasks_open} open in total`} onClick={() => nav("/tasks?f=overdue")} />
        <Kpi icon={AlarmClock} tone="tone-info" label="Due in 7 days" value={k.due_week} sub="Deadlines & actions" onClick={() => nav("/tasks?f=week")} />
        <Kpi icon={ClipboardList} tone="tone-violet" label="Inputs awaited" value={k.depts_pending} sub={`${k.inputs_open} open request(s)`} onClick={() => nav("/inputs")} />
        <Kpi icon={MailQuestion} tone={k.review ? "tone-warn" : "tone-ok"} label="Needs review" value={k.review} sub={`${k.emails_total} e-mails processed`} onClick={() => nav("/inbox?f=review")} />
      </div>

      <div className="grid g-2" style={{ marginTop: 16 }}>
        <Card title="Today & next meetings" icon={<Users size={17} className="muted" />} actions={<button className="btn ghost sm" onClick={() => nav("/calendar")}>Calendar</button>}>
          {data.today.length === 0 && data.upcoming_meetings.length === 0 && <Empty icon={CalendarClock}>No meetings coming up</Empty>}
          {data.today.length > 0 && <div className="section" style={{ marginTop: 0 }}><h3>Today</h3>
            <div className="list">{data.today.map(i => (
              <div className="li" key={`${i.type}${i.id}`} onClick={() => nav(i.type === "meeting" ? `/meetings?open=${i.id}` : `/tasks?open=${i.id}`)}>
                <div className="mono" style={{ width: 70 }}>{fmtTime(i.at)}</div>
                <div className="grow"><div className="li-title clip">{i.title}</div><div className="li-sub">{i.type === "meeting" ? i.sub || "Meeting" : `Deadline · ${i.sub}`}</div></div>
                <Badge tone={i.type === "meeting" ? "tone-brand" : i.status === "overdue" ? "tone-bad" : "tone-warn"}>{i.type === "meeting" ? "Meeting" : i.status === "overdue" ? "Overdue" : "Due today"}</Badge>
              </div>))}</div></div>}
          {data.upcoming_meetings.length > 0 && <div className="section"><h3>Coming up</h3>
            <div className="list">{data.upcoming_meetings.map(m => {
              const d = parse(m.start_at);
              return (
                <div className="li" key={m.id} onClick={() => nav(`/meetings?open=${m.id}`)}>
                  <div className="datebox"><small>{d.toLocaleDateString("en-GB", { month: "short" })}</small><b>{d.getDate()}</b></div>
                  <div className="grow"><div className="li-title clip">{m.title}</div>
                    <div className="li-sub clip">{fmtTime(m.start_at)}{m.venue ? ` · ${m.venue}` : ""}{m.agenda.length ? ` · ${m.agenda.length} agenda items` : ""}</div></div>
                  <div className="when muted">{relative(m.start_at, now)}</div>
                </div>);
            })}</div></div>}
        </Card>

        <Card title="Deadlines" icon={<AlarmClock size={17} className="muted" />} actions={<button className="btn ghost sm" onClick={() => nav("/tasks")}>All</button>}>
          {data.deadlines.length === 0 ? <Empty icon={CheckCircle2}>No open deadlines</Empty> :
            <div className="list">{data.deadlines.map(t => (
              <div className="li" key={t.id} onClick={() => nav(`/tasks?open=${t.id}`)}>
                <div className="grow"><div className="li-title clip">{t.title}</div>
                  <div className="li-sub clip">{t.owner_name || "Me"} · {fmtDT(t.due_at)}</div></div>
                <div className="when"><Badge tone={t.state === "overdue" ? "tone-bad" : parse(t.due_at) - now < 864e5 ? "tone-warn" : "gray"}>
                  {t.state === "overdue" ? `Overdue ${relative(t.due_at, now).replace(" ago", "")}` : relative(t.due_at, now)}</Badge></div>
              </div>))}</div>}
        </Card>
      </div>

      <div className="grid g-3" style={{ marginTop: 16 }}>
        <Card title="Minutes of meeting awaited" icon={<FileWarning size={17} className="muted" />}>
          {data.mom_pending.length === 0 ? <Empty icon={CheckCircle2}>All minutes received</Empty> :
            <div className="list">{data.mom_pending.map(m => (
              <div className="li" key={m.id} onClick={() => nav(`/meetings?open=${m.id}`)}>
                <div className="grow"><div className="li-title clip">{m.title}</div>
                  <div className="li-sub">Held {fmtDate(m.start_at)} · {m.followups_sent} follow-up(s)</div></div>
                <StateBadge map={MOM_STATE} value={m.mom_status} />
              </div>))}</div>}
        </Card>

        <Card title="Department inputs" icon={<ClipboardList size={17} className="muted" />}>
          {data.inputs.length === 0 ? <Empty icon={CheckCircle2}>No open input requests</Empty> :
            <div className="list">{data.inputs.map(r => (
              <div className="li" key={r.id} onClick={() => nav(`/inputs?open=${r.id}`)} style={{ display: "block" }}>
                <div className="row"><div className="li-title clip grow">{r.title}</div><span className="muted nowrap" style={{ fontSize: 12.5 }}>{r.received}/{r.total}</span></div>
                <div className="progress" style={{ margin: "7px 0 5px" }}><i style={{ width: `${(r.received / Math.max(r.total, 1)) * 100}%` }} /></div>
                <div className="li-sub">{r.due_at ? `Due ${fmtDT(r.due_at)}` : "No due date"} · waiting for {r.responses.filter(x => x.status === "pending").map(x => x.department).join(", ") || "—"}</div>
              </div>))}</div>}
        </Card>

        <Card title="Latest alerts" icon={<Bell size={17} className="muted" />} actions={<button className="btn ghost sm" onClick={() => nav("/alerts")}>All</button>}>
          {data.alerts.length === 0 ? <Empty icon={Bell}>No alerts</Empty> :
            <div className="list">{data.alerts.map(a => (
              <div className="li" key={a.id} onClick={() => nav("/alerts")}>
                <span className={`dot`} style={{ background: `var(--${a.severity === "critical" ? "bad" : a.severity === "warning" ? "warn" : "info"})` }} />
                <div className="grow"><div className="clip" style={{ fontWeight: a.read ? 500 : 650 }}>{a.title}</div>
                  <div className="li-sub">{relative(a.created_at, now)}</div></div>
                <span className={`badge ${SEVERITY[a.severity]}`} style={{ textTransform: "capitalize" }}>{a.kind}</span>
              </div>))}</div>}
        </Card>
      </div>

      <div className="grid g-2" style={{ marginTop: 16 }}>
        <Card title="Next 14 days"><Workload days={data.workload} now={now} /></Card>
        <Card title="Pending inputs by department">
          {data.dept_pending.length === 0 ? <Empty icon={CheckCircle2}>Every department has replied</Empty> :
            data.dept_pending.map(d => {
              const max = Math.max(...data.dept_pending.map(x => x.pending));
              return <div className="hbar" key={d.department}><span className="clip">{d.department}</span>
                <span className="track"><i style={{ width: `${(d.pending / max) * 100}%`, background: "var(--violet)" }} /></span><b>{d.pending}</b></div>;
            })}
        </Card>
      </div>
    </>
  );
}
