import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CheckCircle2, Download, Pencil, Plus, Send, Trash2, Users, XCircle } from "lucide-react";
import { MEETING_STATE, MOM_STATE, OUT_STATE, api, downloadFile, fmtDT, fmtDate, fmtTime, fromInput, parse, relative, toInput, useAction, useAuth, useData } from "../lib";
import { Badge, Confirm, Drawer, Empty, Field, Loading, Modal, StateBadge, Toggle } from "../ui";

const FILTERS = [
  { id: "upcoming", label: "Upcoming" }, { id: "mom_pending", label: "MoM pending" }, { id: "held", label: "Held" },
  { id: "cancelled", label: "Cancelled" }, { id: "all", label: "All" },
];

export function MeetingForm({ meeting, onClose, onSaved }) {
  const isNew = !meeting?.id;
  const [f, setF] = useState(() => ({
    title: meeting?.title || "", start_at: meeting?.start_at || null, end_at: meeting?.end_at || null, venue: meeting?.venue || "",
    organizer_name: meeting?.organizer_name || "", organizer_email: meeting?.organizer_email || "",
    mom_owner_email: meeting?.mom_owner_email || "", agenda: (meeting?.agenda || []).join("\n"),
    participants: (meeting?.participants || []).map(p => p.email ? `${p.name} <${p.email}>` : p.name).join("\n"),
    mom_required: meeting?.mom_required ?? true, notes: meeting?.notes || "",
  }));
  const [err, setErr] = useState("");
  const [run, busy] = useAction();
  const set = (k, v) => setF(x => ({ ...x, [k]: v }));
  const save = () => {
    if (!f.title.trim()) return setErr("Title is required");
    if (!f.start_at) return setErr("Start date and time are required");
    if (f.end_at && f.end_at < f.start_at) return setErr("End is before start");
    setErr("");
    const participants = f.participants.split("\n").map(s => s.trim()).filter(Boolean).map(s => {
      const m = s.match(/^(.*?)\s*<([^>]+)>$/); return m ? { name: m[1], email: m[2].toLowerCase() } : s.includes("@") ? { name: "", email: s.toLowerCase() } : { name: s, email: "" };
    });
    const body = { ...f, agenda: f.agenda.split("\n").map(s => s.trim()).filter(Boolean), participants };
    return run(async () => {
      const r = await api(isNew ? "/meetings" : `/meetings/${meeting.id}`, { method: isNew ? "POST" : "PATCH", body });
      onSaved(r);
    }, isNew ? "Meeting added" : "Meeting updated");
  };
  return (
    <Modal wide title={isNew ? "New meeting" : "Edit meeting"} onClose={onClose} footer={<>
      {err && <span className="err right" style={{ marginRight: 8 }}>{err}</span>}
      <button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy} onClick={save}>Save</button></>}>
      <div className="form-grid">
        <Field label="Subject" className="full"><input className="in" value={f.title} onChange={e => set("title", e.target.value)} autoFocus /></Field>
        <Field label="Starts"><input className="in" type="datetime-local" value={toInput(f.start_at)} onChange={e => set("start_at", fromInput(e.target.value))} /></Field>
        <Field label="Ends"><input className="in" type="datetime-local" value={toInput(f.end_at)} onChange={e => set("end_at", fromInput(e.target.value))} /></Field>
        <Field label="Venue" className="full"><input className="in" value={f.venue} onChange={e => set("venue", e.target.value)} placeholder="e.g. Committee Room 2" /></Field>
        <Field label="Organiser name"><input className="in" value={f.organizer_name} onChange={e => set("organizer_name", e.target.value)} /></Field>
        <Field label="Organiser e-mail"><input className="in" value={f.organizer_email} onChange={e => set("organizer_email", e.target.value)} /></Field>
        <Field label="Agenda" hint="One item per line" className="full"><textarea className="in" rows={4} value={f.agenda} onChange={e => set("agenda", e.target.value)} /></Field>
        <Field label="Participants" hint="One per line: Name <email>" className="full"><textarea className="in" rows={3} value={f.participants} onChange={e => set("participants", e.target.value)} /></Field>
        <div className="full"><Toggle id="momreq" checked={f.mom_required} onChange={v => set("mom_required", v)} label="Track minutes of meeting (MoM)" /></div>
        {f.mom_required && <Field label="Ask for MoM from" hint="Defaults to the organiser" className="full"><input className="in" value={f.mom_owner_email} onChange={e => set("mom_owner_email", e.target.value)} placeholder={f.organizer_email} /></Field>}
        <Field label="Notes" className="full"><textarea className="in" rows={2} value={f.notes} onChange={e => set("notes", e.target.value)} /></Field>
      </div>
    </Modal>
  );
}

function MeetingDrawer({ id, onClose }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: m, error, reload } = useData(`/meetings/${id}`);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [run, busy] = useAction();
  if (!m) return <Drawer title="Meeting" onClose={onClose}><Loading error={error} retry={reload} /></Drawer>;
  const patch = (body, msg) => run(async () => { await api(`/meetings/${m.id}`, { method: "PATCH", body }); reload(); }, msg);
  const mgr = can("manager");
  const past = parse(m.start_at) < new Date();
  return (
    <Drawer onClose={onClose} title={m.title}
      sub={<>{fmtDT(m.start_at, { year: true })}{m.end_at ? ` – ${fmtTime(m.end_at)}` : ""}{m.venue ? ` · ${m.venue}` : ""}</>}
      badges={<><Badge tone="gray">{m.ref}</Badge><StateBadge map={MEETING_STATE} value={m.status} />{m.status !== "cancelled" && m.mom_required && <StateBadge map={MOM_STATE} value={m.mom_status} />}</>}
      footer={<>
        {mgr && m.status !== "cancelled" && m.mom_required && m.mom_status === "pending" && past && <>
          <button className="btn primary" disabled={busy} onClick={() => setConfirm("followup")}><Send size={16} />Ask for MoM now</button>
          <button className="btn ok" disabled={busy} onClick={() => patch({ mom_status: "received" }, "MoM marked as received")}><CheckCircle2 size={16} />MoM received</button></>}
        {mgr && <button className="btn" onClick={() => setEditing(true)}><Pencil size={16} />Edit</button>}
        <button className="btn ghost" onClick={() => run(() => downloadFile(`/meetings/${m.id}/ics`, "meeting.ics"))}><Download size={16} />Add to calendar</button>
        {mgr && m.status !== "cancelled" && <button className="btn ghost danger" onClick={() => setConfirm("cancel")}><XCircle size={16} />Cancel meeting</button>}
        {can("admin") && <button className="btn ghost danger" onClick={() => setConfirm("delete")}><Trash2 size={16} />Delete</button>}
      </>}>
      <dl className="kv">
        <dt>When</dt><dd>{fmtDT(m.start_at, { year: true })} <span className="muted">({relative(m.start_at)})</span></dd>
        <dt>Venue</dt><dd>{m.venue || <span className="faint">Not stated</span>}</dd>
        <dt>Organiser</dt><dd>{m.organizer_name || "—"}{m.organizer_email ? <span className="muted"> · {m.organizer_email}</span> : null}</dd>
        {m.mom_required && <><dt>MoM</dt><dd>{m.mom_status === "received" ? `Received ${fmtDT(m.mom_received_at)}` : m.mom_status === "pending" ? `Awaited from ${m.mom_owner_email || m.organizer_email || "—"} · ${m.followups_sent} follow-up(s) sent` : "Not required"}
          {m.mom_email && <div><a href="#" onClick={e => { e.preventDefault(); nav(`/inbox?open=${m.mom_email.id}`); }}>Open MoM e-mail</a></div>}</dd></>}
        <dt>Source</dt><dd>{m.email ? <a href="#" onClick={e => { e.preventDefault(); nav(`/inbox?open=${m.email.id}`); }}>{m.email.subject}</a> : "Added by hand"}</dd>
      </dl>
      <div className="section"><h3>Agenda</h3>
        {m.agenda.length ? <ol style={{ margin: 0, paddingLeft: 20, lineHeight: 1.7 }}>{m.agenda.map((a, i) => <li key={i}>{a}</li>)}</ol> : <div className="faint">No agenda in the e-mail</div>}</div>
      <div className="section"><h3>Participants ({m.participants.length})</h3>
        {m.participants.length ? <div className="row wrap">{m.participants.map((p, i) => <Badge key={i} tone="gray" title={p.email}>{p.name || p.email}</Badge>)}</div> : <div className="faint">None listed</div>}</div>
      {m.tasks.length > 0 && <div className="section"><h3>Related deadlines</h3><div className="list">{m.tasks.map(t =>
        <div className="li" key={t.id} onClick={() => nav(`/tasks?open=${t.id}`)}><div className="grow"><div className="li-title">{t.title}</div><div className="li-sub">{t.due_at ? `Due ${fmtDT(t.due_at)}` : "No due date"}</div></div></div>)}</div></div>}
      {m.notes && <div className="section"><h3>Notes</h3><div style={{ whiteSpace: "pre-wrap" }}>{m.notes}</div></div>}
      {(m.outbox.length > 0 || m.alerts.length > 0) && <div className="section"><h3>Follow-up history</h3><div className="timeline">
        {[...m.outbox.map(o => ({ at: o.created_at, el: <><b>{o.subject}</b><div className="li-sub">To {o.to.join(", ")} · <StateBadge map={OUT_STATE} value={o.status} /></div></> })),
          ...m.alerts.map(a => ({ at: a.created_at, el: <><span>{a.title}</span><div className="li-sub">{a.message}</div></> }))]
          .sort((a, b) => (a.at < b.at ? 1 : -1)).map((x, i) => <div key={i}><div className="faint" style={{ fontSize: 12 }}>{fmtDT(x.at)}</div>{x.el}</div>)}
      </div></div>}
      {editing && <MeetingForm meeting={m} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />}
      {confirm === "followup" && <Confirm title="Ask for the minutes?" confirmLabel="Send request" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { const o = await api(`/meetings/${m.id}/followup`, { method: "POST" }); setConfirm(null); reload(); return o; }, o => o.status === "sent" ? "Request sent" : `Not sent: ${o.error}`)}>
        A polite e-mail asking for the Minutes of Meeting will be sent to <b>{m.mom_owner_email || m.organizer_email || "the organiser"}</b> now.</Confirm>}
      {confirm === "cancel" && <Confirm title="Cancel this meeting?" danger confirmLabel="Cancel meeting" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { await api(`/meetings/${m.id}`, { method: "PATCH", body: { status: "cancelled" } }); setConfirm(null); reload(); }, "Meeting cancelled")}>
        Reminders and MoM follow-ups for this meeting will stop.</Confirm>}
      {confirm === "delete" && <Confirm title="Delete this meeting?" danger confirmLabel="Delete" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { await api(`/meetings/${m.id}`, { method: "DELETE" }); setConfirm(null); onClose(); }, "Meeting deleted")}>
        This removes the meeting from ORBIT and the Excel log. The e-mail stays in the inbox. This cannot be undone.</Confirm>}
    </Drawer>
  );
}

export default function Meetings() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const f = params.get("f") || "upcoming";
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const path = f === "all" ? "" : f === "upcoming" ? "status=scheduled" : `status=${f}`;
  const { data, error, reload } = useData(`/meetings?${path}&q=${encodeURIComponent(q)}`);
  const open = params.get("open");
  const setOpen = id => { const p = new URLSearchParams(params); if (id) p.set("open", id); else p.delete("open"); setParams(p, { replace: !id }); };
  let rows = data || [];
  if (f === "upcoming") rows = [...rows].sort((a, b) => (a.start_at > b.start_at ? 1 : -1));
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Meetings</h1><p>Every meeting found in e-mail — time, venue, agenda, participants and minutes.</p></div>
        {can("manager") && <button className="btn primary" onClick={() => setAdding(true)}><Plus size={16} />New meeting</button>}
      </div>
      <div className="toolbar">
        {FILTERS.map(x => <button key={x.id} className={`chip ${f === x.id ? "on" : ""}`} onClick={() => setParams({ f: x.id })}>{x.label}</button>)}
        <input className="in right" style={{ maxWidth: 260 }} placeholder="Search meetings" value={q} onChange={e => setQ(e.target.value)} />
      </div>
      <div className="card">
        {!data ? <Loading error={error} retry={reload} /> : rows.length === 0 ? <Empty icon={Users}>{f === "mom_pending" ? "No minutes are awaited" : "No meetings"}</Empty> :
          <div className="tbl-wrap"><table className="t"><thead><tr><th>Date</th><th>Meeting</th><th className="hide-sm">Venue</th><th>Status</th></tr></thead>
            <tbody>{rows.map(m => {
              const d = parse(m.start_at);
              return (
                <tr key={m.id} className="click" onClick={() => setOpen(m.id)}>
                  <td className="nowrap"><div className="row"><div className="datebox"><small>{d?.toLocaleDateString("en-GB", { month: "short" })}</small><b>{d?.getDate()}</b></div>
                    <div><div style={{ fontWeight: 600 }}>{fmtDate(m.start_at, { weekday: true })}</div><div className="li-sub">{fmtTime(m.start_at)}</div></div></div></td>
                  <td style={{ maxWidth: 460 }}><b className="clip" style={{ display: "block" }}>{m.title}</b><div className="li-sub clip">{m.organizer_name || m.organizer_email}{m.agenda.length ? ` · ${m.agenda.length} agenda items` : ""}{m.participants.length ? ` · ${m.participants.length} people` : ""}</div></td>
                  <td className="hide-sm muted" style={{ maxWidth: 220 }}><span className="clip" style={{ display: "block" }}>{m.venue || "—"}</span></td>
                  <td><div className="row wrap"><StateBadge map={MEETING_STATE} value={m.status} />{m.status === "held" && m.mom_required && <StateBadge map={MOM_STATE} value={m.mom_status} />}</div></td>
                </tr>);
            })}</tbody></table></div>}
      </div>
      {open && <MeetingDrawer key={open} id={open} onClose={() => setOpen(null)} />}
      {adding && <MeetingForm onClose={() => setAdding(false)} onSaved={r => { setAdding(false); reload(); setOpen(r.id); }} />}
    </>
  );
}
