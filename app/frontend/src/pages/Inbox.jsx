import { Fragment, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowDownLeft, ArrowUpRight, Ban, Check, FlaskConical, Mail, Paperclip, Plus, RotateCcw, Sparkles, Trash2 } from "lucide-react";
import { CATEGORY, api, fmtDT, fromInput, toInput, useAction, useAuth, useData } from "../lib";
import { Badge, Confidence, Drawer, Empty, Field, Loading, Modal, Tabs, TagInput } from "../ui";

const TABS = [
  { id: "", label: "All" }, { id: "review", label: "Needs review" }, { id: "meeting", label: "Meetings" },
  { id: "deadline", label: "Deadlines" }, { id: "input_request", label: "Input requests" }, { id: "reply", label: "Replies" },
  { id: "info", label: "Info" }, { id: "ignored", label: "Ignored" },
];
const HL_LABEL = { "meeting time": "Meeting time", deadline: "Deadline", venue: "Venue", department: "Department", agenda: "Agenda", participants: "Participants" };

function Highlighted({ email }) {
  const ex = email.extraction || {};
  const text = `${email.subject}\n${email.body}`;
  const subjLen = email.subject.length;
  const parts = useMemo(() => {
    const hs = (ex.highlights || []).filter(h => h.end <= text.length);
    const out = [];
    let pos = 0;
    hs.forEach((h, i) => {
      if (h.start > pos) out.push({ t: text.slice(pos, h.start), s: pos });
      out.push({ t: text.slice(h.start, h.end), s: h.start, label: h.label, k: i });
      pos = h.end;
    });
    if (pos < text.length) out.push({ t: text.slice(pos), s: pos });
    return out;
  }, [text, ex.highlights]);
  // split the first segment(s) at the subject boundary so the subject renders bold
  const render = [];
  parts.forEach((p, i) => {
    const end = p.s + p.t.length;
    const node = (txt, key, bold) => p.label
      ? <mark key={key} className={`h h-${p.label.replace(" ", "-")}`} title={HL_LABEL[p.label]}>{txt}</mark>
      : bold ? <span key={key} className="subj" style={{ display: "inline", fontWeight: 700 }}>{txt}</span> : <span key={key}>{txt}</span>;
    if (p.s < subjLen && end > subjLen) {
      render.push(node(p.t.slice(0, subjLen - p.s), `${i}a`, true));
      render.push(<span key={`${i}b`}>{p.t.slice(subjLen - p.s)}</span>);
    } else render.push(node(p.t, i, p.s < subjLen));
  });
  return <div className="mail">{render}</div>;
}

function Legend() {
  return <div className="legend">{[["meeting-time", "Meeting time"], ["deadline", "Deadline"], ["venue", "Venue"], ["department", "Department"], ["agenda", "Agenda"], ["participants", "People"]].map(([k, l]) =>
    <span key={k}><mark className={`h h-${k}`} style={{ width: 12, height: 12, display: "inline-block" }} />{l}</span>)}</div>;
}

/** Editable view of what the AI understood. Used for review/approval. */
function ExtractionEditor({ value, onChange, departments, direction }) {
  const x = value;
  const set = (k, v) => onChange({ ...x, [k]: v });
  const m = x.meeting;
  const tasks = x.tasks || [];
  const ir = x.input_request;
  return (
    <div className="col" style={{ gap: 14 }}>
      <Field label="Type">
        <select className="in" value={x.category} onChange={e => set("category", e.target.value)}>
          {Object.entries(CATEGORY).filter(([k]) => k !== "ignored").map(([k, [l]]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </Field>
      <div className="card" style={{ padding: 12 }}>
        <div className="row between"><b>Meeting</b>
          {m ? <button className="btn ghost sm" onClick={() => set("meeting", null)}><Trash2 size={14} />Remove</button>
            : <button className="btn sm" onClick={() => set("meeting", { title: x.title || "", start_at: null, end_at: null, venue: "", agenda: [], participants: [] })}><Plus size={14} />Add meeting</button>}
        </div>
        {m && <div className="form-grid" style={{ marginTop: 10 }}>
          <Field label="Title" className="full"><input className="in" value={m.title || ""} onChange={e => set("meeting", { ...m, title: e.target.value })} /></Field>
          <Field label="Starts"><input className="in" type="datetime-local" value={toInput(m.start_at)} onChange={e => set("meeting", { ...m, start_at: fromInput(e.target.value) })} /></Field>
          <Field label="Ends"><input className="in" type="datetime-local" value={toInput(m.end_at)} onChange={e => set("meeting", { ...m, end_at: fromInput(e.target.value) })} /></Field>
          <Field label="Venue" className="full"><input className="in" value={m.venue || ""} onChange={e => set("meeting", { ...m, venue: e.target.value })} /></Field>
          <Field label="Agenda (one per line)" className="full"><textarea className="in" rows={3} value={(m.agenda || []).join("\n")} onChange={e => set("meeting", { ...m, agenda: e.target.value.split("\n") })} onBlur={() => set("meeting", { ...m, agenda: (m.agenda || []).map(s => s.trim()).filter(Boolean) })} /></Field>
        </div>}
      </div>
      <div className="card" style={{ padding: 12 }}>
        <div className="row between"><b>Deadlines & actions</b>
          <button className="btn sm" onClick={() => set("tasks", [...tasks, { kind: "deadline", doc_type: "", title: "", owner: "", due_at: null }])}><Plus size={14} />Add</button></div>
        {tasks.length === 0 && <div className="faint" style={{ marginTop: 8 }}>None</div>}
        {tasks.map((t, i) => {
          const up = v => set("tasks", tasks.map((y, j) => (j === i ? { ...y, ...v } : y)));
          return (
            <div key={i} className="form-grid" style={{ marginTop: 10, paddingTop: 10, borderTop: i ? "1px solid var(--line-2)" : 0 }}>
              <Field label="Title" className="full"><input className="in" value={t.title} onChange={e => up({ title: e.target.value })} /></Field>
              <Field label="Due"><input className="in" type="datetime-local" value={toInput(t.due_at)} onChange={e => up({ due_at: fromInput(e.target.value) })} /></Field>
              <Field label="Owner"><select className="in" value={t.owner || ""} onChange={e => up({ owner: e.target.value })}>
                <option value="">Me</option>{departments.map(d => <option key={d.id} value={d.name}>{d.name}</option>)}
                {t.owner && !departments.some(d => d.name === t.owner) && <option value={t.owner}>{t.owner}</option>}</select></Field>
              <Field label="Type"><select className="in" value={t.kind} onChange={e => up({ kind: e.target.value })}><option value="deadline">Deadline</option><option value="action">Action</option><option value="document">Document</option></select></Field>
              <div className="row" style={{ alignItems: "flex-end" }}><button className="btn ghost sm danger" onClick={() => set("tasks", tasks.filter((_, j) => j !== i))}><Trash2 size={14} />Remove</button></div>
            </div>);
        })}
      </div>
      {direction === "out" && <div className="card" style={{ padding: 12 }}>
        <div className="row between"><b>Input request to departments</b>
          {ir ? <button className="btn ghost sm" onClick={() => set("input_request", null)}><Trash2 size={14} />Remove</button>
            : <button className="btn sm" onClick={() => set("input_request", { title: x.title || "", departments: [], due_at: null, direction: "out" })}><Plus size={14} />Add</button>}</div>
        {ir && <div className="form-grid" style={{ marginTop: 10 }}>
          <Field label="Title" className="full"><input className="in" value={ir.title} onChange={e => set("input_request", { ...ir, title: e.target.value })} /></Field>
          <Field label="Due"><input className="in" type="datetime-local" value={toInput(ir.due_at)} onChange={e => set("input_request", { ...ir, due_at: fromInput(e.target.value) })} /></Field>
          <div className="full row wrap">{departments.map(d => (
            <label key={d.id} className="check"><input type="checkbox" checked={ir.departments.includes(d.name)}
              onChange={e => set("input_request", { ...ir, departments: e.target.checked ? [...ir.departments, d.name] : ir.departments.filter(n => n !== d.name) })} />{d.name}</label>))}</div>
        </div>}
      </div>}
    </div>
  );
}

function RecordLinks({ email }) {
  const nav = useNavigate();
  const r = email.records || {};
  const links = email.links || [];
  const label = { created: "Created", updated: "Updated", cancelled: "Cancelled", rescheduled: "Rescheduled", mom_received: "MoM received", completed: "Completed" };
  if (!links.length) return <div className="faint">No records yet.</div>;
  return (
    <div className="col" style={{ gap: 6 }}>
      {links.map((l, i) => {
        const to = l.type === "meeting" ? `/meetings?open=${l.id}` : l.type === "task" ? `/tasks?open=${l.id}` : `/inputs?open=${l.id}`;
        const rec = (l.type === "meeting" ? r.meetings : l.type === "task" ? r.tasks : r.inputs)?.find(x => x.id === l.id);
        const act = l.action.startsWith("received:") ? `Inputs received from ${l.action.slice(9)}` : label[l.action] || l.action;
        return (
          <button key={i} className="btn" style={{ justifyContent: "flex-start", height: "auto", padding: "8px 12px", textAlign: "left" }} onClick={() => nav(to)}>
            <Badge tone={l.type === "meeting" ? "tone-brand" : l.type === "task" ? "tone-warn" : "tone-violet"}>{l.type === "input" ? "Input" : l.type === "task" ? "Task" : "Meeting"} {l.type[0].toUpperCase()}-{l.id}</Badge>
            <span className="grow clip">{act}{rec ? ` · ${rec.title}` : ""}</span>
          </button>);
      })}
    </div>
  );
}

function EmailDrawer({ id, onClose }) {
  const { can } = useAuth();
  const { data: e, error, reload } = useData(`/emails/${id}`);
  const { data: depts } = useData("/departments");
  const [edit, setEdit] = useState(null);
  const [run, busy] = useAction();
  if (!e) return <Drawer title="E-mail" onClose={onClose}><Loading error={error} retry={reload} /></Drawer>;
  const ex = e.extraction || {};
  const startEdit = () => setEdit({ category: e.category, title: ex.title, meeting: ex.meeting || null, tasks: ex.tasks || [], input_request: ex.input_request || null });
  const approve = () => run(async () => {
    const x = edit || { category: e.category, meeting: ex.meeting, tasks: ex.tasks, input_request: ex.input_request };
    const clean = { ...x, tasks: (x.tasks || []).filter(t => t.title.trim()) };
    await api(`/emails/${e.id}/approve`, { method: "POST", body: { extraction: clean } });
    setEdit(null); reload();
  }, "Saved — records created");
  const review = e.status === "review";
  const canEdit = can("manager");
  return (
    <Drawer onClose={onClose} title={e.subject || "(no subject)"}
      sub={<>{e.direction === "out" ? "To " : "From "}<b>{e.direction === "out" ? (e.to || []).map(t => t.name || t.email).join(", ") : `${e.sender_name} <${e.sender_email}>`}</b> · {fmtDT(e.received_at)}</>}
      badges={<><Badge tone={(CATEGORY[e.category] || [, "gray"])[1]}>{(CATEGORY[e.category] || [e.category])[0]}</Badge>
        {review && <Badge tone="tone-warn">Needs review</Badge>}{e.status === "ignored" && <Badge>Ignored</Badge>}
        <Confidence value={e.confidence} /><Badge tone="gray">{e.engine === "claude" ? "Claude AI" : "Local AI"}</Badge></>}
      footer={canEdit && <>
        {review && !edit && <button className="btn primary" disabled={busy} onClick={approve}><Check size={16} />Looks right — save</button>}
        {(review || (!e.links?.length && e.status !== "ignored")) && !edit && <button className="btn" onClick={startEdit}><Sparkles size={16} />Correct details</button>}
        {edit && <><button className="btn primary" disabled={busy} onClick={approve}><Check size={16} />Save corrections</button><button className="btn" onClick={() => setEdit(null)}>Cancel</button></>}
        {e.status !== "ignored" && !e.links?.length && <button className="btn ghost" disabled={busy} onClick={() => run(async () => { await api(`/emails/${e.id}/ignore`, { method: "POST" }); reload(); }, "Marked as not important")}><Ban size={16} />Not important</button>}
        {!e.links?.length && <button className="btn ghost" disabled={busy} onClick={() => run(async () => { await api(`/emails/${e.id}/reprocess`, { method: "POST" }); setEdit(null); reload(); }, "Analysed again")}><RotateCcw size={16} />Analyse again</button>}
      </>}>
      {ex.engine_note && <div className="badge tone-warn" style={{ marginBottom: 10 }}>{ex.engine_note}</div>}
      {ex.ignored_reason && <div className="muted" style={{ marginBottom: 10 }}>Skipped automatically: {ex.ignored_reason}.</div>}
      {edit ? <ExtractionEditor value={edit} onChange={setEdit} departments={depts || []} direction={e.direction} /> : <>
        <div className="section" style={{ marginTop: 0 }}><h3>What ORBIT understood</h3>
          {review && <p className="muted" style={{ marginTop: 0 }}>ORBIT was not fully sure. Check the details below, then save — or correct them first.</p>}
          <dl className="kv">
            {ex.meeting && <><dt>Meeting</dt><dd><b>{fmtDT(ex.meeting.start_at)}</b>{ex.meeting.end_at ? ` – ${new Date(ex.meeting.end_at).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}` : ""}{ex.meeting.time_known === false ? <Badge tone="tone-warn">time not stated</Badge> : null}</dd>
              {ex.meeting.venue && <><dt>Venue</dt><dd>{ex.meeting.venue}</dd></>}
              {ex.meeting.agenda?.length > 0 && <><dt>Agenda</dt><dd><ol style={{ margin: 0, paddingLeft: 18 }}>{ex.meeting.agenda.map((a, i) => <li key={i}>{a}</li>)}</ol></dd></>}
              {ex.meeting.participants?.length > 0 && <><dt>Participants</dt><dd>{ex.meeting.participants.map(p => p.name || p.email).join(", ")}</dd></>}</>}
            {(ex.tasks || []).map((t, i) => <Fragment key={i}><dt>{t.kind === "document" ? t.doc_type || "Document" : t.kind === "action" ? "Action" : "Deadline"}</dt>
              <dd>{t.title}<div className="li-sub">{t.owner ? `${t.owner} · ` : ""}{t.due_at ? `due ${fmtDT(t.due_at)}` : "no due date"}</div></dd></Fragment>)}
            {ex.input_request && <><dt>Input request</dt><dd>{ex.input_request.direction === "out" ? `Sent to ${ex.input_request.departments.join(", ") || "—"}` : "Inputs requested from you"}{ex.input_request.due_at ? ` · due ${fmtDT(ex.input_request.due_at)}` : ""}</dd></>}
            {ex.status_change && <><dt>Change</dt><dd><Badge tone="tone-warn">{ex.status_change === "cancelled" ? "Meeting cancelled" : "Rescheduled"}</Badge></dd></>}
            {ex.departments?.length > 0 && <><dt>Departments</dt><dd>{ex.departments.join(", ")}</dd></>}
            {ex.signals?.mom && <><dt>Signal</dt><dd>Minutes of meeting attached</dd></>}
            {ex.signals?.input_provided && <><dt>Signal</dt><dd>Inputs provided</dd></>}
            {!ex.meeting && !(ex.tasks || []).length && !ex.input_request && !ex.status_change && <><dt>Result</dt><dd className="muted">Nothing to track</dd></>}
          </dl>
        </div>
        <div className="section"><h3>Records</h3><RecordLinks email={e} /></div>
        <div className="section"><div className="row between" style={{ marginBottom: 8 }}><h3 style={{ margin: 0 }}>E-mail</h3><Legend /></div>
          <Highlighted email={e} />
          {e.attachments?.length > 0 && <div className="row wrap" style={{ marginTop: 8 }}>{e.attachments.map(a => <Badge key={a}><Paperclip size={12} />{a}</Badge>)}</div>}
          {(e.cc || []).length > 0 && <div className="li-sub" style={{ marginTop: 6 }}>Cc: {e.cc.map(c => c.name || c.email).join(", ")}</div>}
        </div>
      </>}
    </Drawer>
  );
}

const SAMPLE = `Dear Sir,

A meeting to review the progress of the Satellite Ground Segment will be held on Thursday at 11:00 AM in Committee Room 1.

Agenda:
1. Status of antenna installation
2. Budget utilisation

Finance Department is requested to share the expenditure statement by Wednesday COB.

Regards,
Director PMO`;

function SimulateModal({ onClose, onDone }) {
  const [f, setF] = useState({ subject: "Progress Review Meeting — Ground Segment", body: SAMPLE, sender_name: "Director PMO", sender_email: "director.pmo@agency.example", attachments: [], outgoing: false });
  const [run, busy] = useAction();
  const set = (k, v) => setF(x => ({ ...x, [k]: v }));
  return (
    <Modal wide title="Test with an e-mail" onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={busy || !f.subject.trim()} onClick={() => run(async () => { const e = await api("/emails/simulate", { method: "POST", body: f }); onDone(e.id); }, "E-mail processed")}><Sparkles size={16} />Process e-mail</button></>}>
      <p className="muted" style={{ marginTop: 0 }}>Paste any e-mail. It goes through the same AI pipeline as mail from Outlook.</p>
      <div className="form-grid">
        <Field label="From (name)"><input className="in" value={f.sender_name} onChange={e => set("sender_name", e.target.value)} disabled={f.outgoing} /></Field>
        <Field label="From (e-mail)"><input className="in" value={f.sender_email} onChange={e => set("sender_email", e.target.value)} disabled={f.outgoing} /></Field>
        <Field label="Subject" className="full"><input className="in" value={f.subject} onChange={e => set("subject", e.target.value)} /></Field>
        <Field label="Body" className="full"><textarea className="in" rows={12} value={f.body} onChange={e => set("body", e.target.value)} /></Field>
        <Field label="Attachments" className="full" hint="Type a file name and press Enter"><TagInput value={f.attachments} onChange={v => set("attachments", v)} placeholder="e.g. MoM.pdf" /></Field>
        <label className="check full"><input type="checkbox" checked={f.outgoing} onChange={e => set("outgoing", e.target.checked)} />I sent this e-mail (outgoing)</label>
      </div>
    </Modal>
  );
}

export default function Inbox() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const tab = params.get("f") || "";
  const [q, setQ] = useState("");
  const [sim, setSim] = useState(false);
  const query = tab === "review" || tab === "ignored" ? `status=${tab}` : tab ? `category=${tab}` : "";
  const { data, error, reload } = useData(`/emails?${query}&q=${encodeURIComponent(q)}&size=200`);
  const open = params.get("open");
  const setOpen = id => { const p = new URLSearchParams(params); if (id) p.set("open", id); else p.delete("open"); setParams(p, { replace: !id }); };
  const counts = data?.counts || {};
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>AI Inbox</h1><p>Every e-mail ORBIT has read, what it understood, and the records it created.</p></div>
        {can("manager") && <button className="btn" onClick={() => setSim(true)}><FlaskConical size={16} />Test with an e-mail</button>}
      </div>
      <Tabs tabs={TABS.map(t => ({ ...t, n: t.id === "review" ? counts.review || 0 : undefined }))} value={tab}
        onChange={v => { const p = new URLSearchParams(); if (v) p.set("f", v); setParams(p); }} />
      <div className="toolbar"><input className="in" style={{ maxWidth: 320 }} placeholder="Filter by subject, sender or text" value={q} onChange={e => setQ(e.target.value)} />
        <span className="muted right">{data ? `${data.total} e-mail${data.total === 1 ? "" : "s"}` : ""}</span></div>
      <div className="card">
        {!data ? <Loading error={error} retry={reload} /> : data.items.length === 0 ? <Empty icon={Mail}>{tab === "review" ? "Nothing waiting for review" : "No e-mails"}</Empty> :
          <div className="tbl-wrap"><table className="t"><thead><tr><th style={{ width: 30 }} /><th>E-mail</th><th className="hide-sm">Type</th><th className="hide-sm">AI</th><th>Received</th></tr></thead>
            <tbody>{data.items.map(e => (
              <tr key={e.id} className="click" onClick={() => setOpen(e.id)}>
                <td title={e.direction === "out" ? "Sent by me" : "Received"}>{e.direction === "out" ? <ArrowUpRight size={16} className="muted" /> : <ArrowDownLeft size={16} className="faint" />}</td>
                <td style={{ maxWidth: 520 }}><div className="row"><b className="clip">{e.subject || "(no subject)"}</b>{e.attachments.length > 0 && <Paperclip size={13} className="faint" />}{e.status === "review" && <Badge tone="tone-warn">Review</Badge>}</div>
                  <div className="li-sub clip">{e.sender_name || e.sender_email} — {e.snippet}</div></td>
                <td className="hide-sm"><Badge tone={(CATEGORY[e.category] || [, "gray"])[1]}>{(CATEGORY[e.category] || [e.category])[0]}</Badge>
                  {e.links.length > 0 && <span className="faint" style={{ fontSize: 12, marginLeft: 6 }}>{e.links.length} record{e.links.length > 1 ? "s" : ""}</span>}</td>
                <td className="hide-sm"><Confidence value={e.confidence} /></td>
                <td className="nowrap muted">{fmtDT(e.received_at)}</td>
              </tr>))}</tbody></table></div>}
      </div>
      {open && <EmailDrawer key={open} id={open} onClose={() => setOpen(null)} />}
      {sim && <SimulateModal onClose={() => setSim(false)} onDone={id => { setSim(false); setOpen(id); reload(); }} />}
    </>
  );
}
