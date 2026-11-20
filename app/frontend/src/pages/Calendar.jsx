import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { fmtTime, sameDay, useData } from "../lib";
import { Loading } from "../ui";

const pad = n => String(n).padStart(2, "0");
const iso = d => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T00:00`;

export default function Calendar() {
  const nav = useNavigate();
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const { start, days } = useMemo(() => {
    const s = new Date(month);
    s.setDate(1 - ((s.getDay() + 6) % 7)); // Monday first
    return { start: s, days: Array.from({ length: 42 }, (_, i) => new Date(s.getFullYear(), s.getMonth(), s.getDate() + i)) };
  }, [month]);
  const end = new Date(start.getFullYear(), start.getMonth(), start.getDate() + 42);
  const { data, error, reload } = useData(`/calendar?from=${iso(start)}&to=${iso(end)}`);
  const today = new Date();
  const byDay = useMemo(() => {
    const m = {};
    (data || []).forEach(e => { const k = e.start.slice(0, 10); (m[k] = m[k] || []).push(e); });
    return m;
  }, [data]);
  const open = e => nav(e.type === "meeting" ? `/meetings?open=${e.id}` : e.type === "task" ? `/tasks?open=${e.id}` : `/inputs?open=${e.id}`);
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Calendar</h1><p>Meetings, deadlines and input due dates in one view.</p></div>
        <div className="row">
          <button className="icon-btn" aria-label="Previous month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft size={18} /></button>
          <b style={{ minWidth: 150, textAlign: "center" }}>{month.toLocaleDateString("en-GB", { month: "long", year: "numeric" })}</b>
          <button className="icon-btn" aria-label="Next month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight size={18} /></button>
          <button className="btn sm" onClick={() => { const d = new Date(); setMonth(new Date(d.getFullYear(), d.getMonth(), 1)); }}>Today</button>
        </div>
      </div>
      <div className="legend" style={{ marginBottom: 10 }}>
        <span><i style={{ background: "var(--brand)" }} />Meeting</span><span><i style={{ background: "var(--warn)" }} />Deadline</span>
        <span><i style={{ background: "var(--violet)" }} />Inputs due</span><span><i style={{ background: "var(--bad)" }} />Overdue</span>
      </div>
      <div className="card" style={{ overflow: "hidden" }}>
        {!data && error ? <Loading error={error} retry={reload} /> :
          <div className="cal">
            {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map(d => <div key={d} className="dh">{d}</div>)}
            {days.map(d => {
              const k = iso(d).slice(0, 10);
              const evs = byDay[k] || [];
              return (
                <div key={k} className={`day ${d.getMonth() !== month.getMonth() ? "out" : ""} ${sameDay(d, today) ? "today" : ""}`}>
                  <span className="dn">{d.getDate()}</span>
                  {evs.slice(0, 4).map(e => (
                    <div key={`${e.type}${e.id}`} className={`ev ${e.type} ${e.status}`} title={`${fmtTime(e.start)} ${e.title}`} onClick={() => open(e)}>
                      {e.type === "meeting" ? `${fmtTime(e.start)} ` : ""}{e.title}</div>))}
                  {evs.length > 4 && <span className="faint" style={{ fontSize: 11 }}>+{evs.length - 4} more</span>}
                </div>);
            })}
          </div>}
      </div>
    </>
  );
}
