import { BarChart3, Clock, FileCheck2, Send, Timer } from "lucide-react";
import { CATEGORY, fmtDate, useData } from "../lib";
import { Card, Empty, Loading } from "../ui";
import { Kpi, downloadExcel } from "./Dashboard";
import { useAction } from "../lib";

function Donut({ done, late, open }) {
  const total = Math.max(done + late + open, 1);
  const r = 46, c = 2 * Math.PI * r;
  const seg = [[done, "var(--ok)"], [late, "var(--warn)"], [open, "var(--line)"]];
  let off = 0;
  return (
    <svg width="130" height="130" viewBox="0 0 120 120" role="img" aria-label={`${done} on time, ${late} late, ${open} open`}>
      {seg.map(([v, col], i) => {
        const len = (v / total) * c;
        const el = <circle key={i} cx="60" cy="60" r={r} fill="none" stroke={col} strokeWidth="14" strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-off} transform="rotate(-90 60 60)" />;
        off += len; return el;
      })}
      <text x="60" y="58" textAnchor="middle" fontSize="20" fontWeight="700" fill="var(--text)">{done + late ? Math.round((done / (done + late)) * 100) : 0}%</text>
      <text x="60" y="76" textAnchor="middle" fontSize="10" fill="var(--muted)">on time</text>
    </svg>
  );
}

export default function Analytics() {
  const { data, error, reload } = useData("/analytics");
  const [dl, dlBusy] = useAction();
  if (!data) return <Loading error={error} retry={reload} />;
  const t = data.tasks, m = data.meetings;
  const maxW = Math.max(1, ...data.weeks.map(w => Math.max(w.emails, w.completed + w.due)));
  const maxCat = Math.max(1, ...data.categories.map(c => c.count));
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Reports</h1><p>How well deadlines are met, how fast minutes arrive, and which departments respond.</p></div>
        <button className="btn" disabled={dlBusy} onClick={() => dl(() => downloadExcel())}>Download Excel log</button>
        <button className="btn" onClick={() => window.print()}>Print</button>
      </div>
      <div className="grid g-kpi">
        <Kpi icon={FileCheck2} tone="tone-ok" label="On-time rate" value={t.on_time_rate === null ? "—" : `${t.on_time_rate}%`} sub={`${t.on_time} on time, ${t.late} late`} />
        <Kpi icon={Clock} tone="tone-bad" label="Overdue now" value={t.overdue} sub={`${t.open} open of ${t.total}`} />
        <Kpi icon={BarChart3} tone="tone-brand" label="Meetings" value={m.total} sub={`${m.held} held · ${m.cancelled} cancelled`} />
        <Kpi icon={Timer} tone="tone-warn" label="Avg. time to MoM" value={m.avg_mom_hours === null ? "—" : `${m.avg_mom_hours} h`} sub={`${m.mom_received} received · ${m.mom_pending} pending`} />
        <Kpi icon={Send} tone="tone-info" label="Follow-ups sent" value={data.followups.sent} sub={`${data.followups.drafts} draft(s) waiting`} />
        <Kpi icon={FileCheck2} tone="tone-violet" label="Departments tracked" value={data.departments.length} sub={`${data.departments.reduce((a, d) => a + d.pending, 0)} replies pending`} />
      </div>
      <div className="grid g-2" style={{ marginTop: 16 }}>
        <Card title="Last 8 weeks">
          <div className="bars" style={{ height: 170 }}>{data.weeks.map(w => (
            <div className="b" key={w.week} title={`Week of ${fmtDate(w.week)}: ${w.emails} e-mails, ${w.due} due, ${w.completed} completed`}>
              <div className="row" style={{ alignItems: "flex-end", height: "100%", gap: 3, width: "100%", justifyContent: "center" }}>
                <div style={{ width: 10, height: `${(w.emails / maxW) * 100}%`, background: "var(--info)", borderRadius: 3 }} />
                <div style={{ width: 10, height: `${(w.due / maxW) * 100}%`, background: "var(--warn)", borderRadius: 3 }} />
                <div style={{ width: 10, height: `${(w.completed / maxW) * 100}%`, background: "var(--ok)", borderRadius: 3 }} />
              </div>
              <span className="lab">{fmtDate(w.week, { weekday: false })}</span>
            </div>))}</div>
          <div className="legend" style={{ marginTop: 10 }}><span><i style={{ background: "var(--info)" }} />E-mails</span><span><i style={{ background: "var(--warn)" }} />Due</span><span><i style={{ background: "var(--ok)" }} />Completed</span></div>
        </Card>
        <Card title="Deadline performance">
          <div className="row" style={{ gap: 20, flexWrap: "wrap" }}>
            <Donut done={t.on_time} late={t.late} open={t.open} />
            <div className="col" style={{ gap: 6 }}>
              <span className="row"><i className="dot" style={{ background: "var(--ok)" }} />On time: <b>{t.on_time}</b></span>
              <span className="row"><i className="dot" style={{ background: "var(--warn)" }} />Late: <b>{t.late}</b></span>
              <span className="row"><i className="dot" style={{ background: "var(--line)" }} />Still open: <b>{t.open}</b></span>
            </div>
          </div>
        </Card>
      </div>
      <div className="grid g-2" style={{ marginTop: 16 }}>
        <Card title="Department responsiveness" bodyClass="">
          {data.departments.length === 0 ? <Empty>No input requests yet</Empty> :
            <div className="tbl-wrap"><table className="t"><thead><tr><th>Department</th><th>Asked</th><th>Replied</th><th>Pending</th><th>Avg. reply</th></tr></thead>
              <tbody>{data.departments.map(d => <tr key={d.department}><td><b>{d.department}</b></td><td>{d.requests}</td><td>{d.received}</td>
                <td style={{ color: d.pending ? "var(--bad)" : undefined, fontWeight: d.pending ? 700 : 400 }}>{d.pending}</td><td>{d.avg_reply_hours === null ? "—" : `${d.avg_reply_hours} h`}</td></tr>)}</tbody></table></div>}
        </Card>
        <Card title="What the AI found in e-mail">
          {data.categories.map(c => <div className="hbar" key={c.category}><span>{(CATEGORY[c.category] || [c.category])[0]}</span>
            <span className="track"><i style={{ width: `${(c.count / maxCat) * 100}%`, background: "var(--brand)" }} /></span><b>{c.count}</b></div>)}
        </Card>
      </div>
    </>
  );
}
