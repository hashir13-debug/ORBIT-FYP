import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Bell, CheckCircle2, CheckSquare, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { KIND, OUT_STATE, TASK_STATE, api, fmtDT, fromInput, parse, relative, toInput, useAction, useAuth, useData } from "../lib";
import { Badge, Confirm, Drawer, Empty, Field, Loading, Modal, StateBadge } from "../ui";

const FILTERS = [
  { id: "open", label: "Open" }, { id: "overdue", label: "Overdue" }, { id: "week", label: "Due in 7 days" },
  { id: "done", label: "Done" }, { id: "all", label: "All" },
];

function TaskForm({ task, onClose, onSaved }) {
  const isNew = !task?.id;
  const { data: depts } = useData("/departments");
  const [f, setF] = useState(() => ({
    title: task?.title || "", kind: task?.kind || "deadline", doc_type: task?.doc_type || "", details: task?.details || "",
    department: task?.department || "", owner_name: task?.owner_name || "", owner_email: task?.owner_email || "",
    due_at: task?.due_at || null, priority: task?.priority || "normal",
  }));
  const [err, setErr] = useState("");
  const [run, busy] = useAction();
  const set = (k, v) => setF(x => ({ ...x, [k]: v }));
  const save = () => {
    if (!f.title.trim()) return setErr("Title is required");
    if (f.owner_email && !f.owner_email.includes("@")) return setErr("Owner e-mail is not valid");
    setErr("");
    return run(async () => onSaved(await api(isNew ? "/tasks" : `/tasks/${task.id}`, { method: isNew ? "POST" : "PATCH", body: f })), isNew ? "Added" : "Saved");
  };
  return (
    <Modal wide title={isNew ? "New deadline / action" : "Edit"} onClose={onClose} footer={<>
      {err && <span className="err" style={{ marginRight: "auto" }}>{err}</span>}
      <button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy} onClick={save}>Save</button></>}>
      <div className="form-grid">
        <Field label="Title" className="full"><input className="in" autoFocus value={f.title} onChange={e => set("title", e.target.value)} /></Field>
        <Field label="Type"><select className="in" value={f.kind} onChange={e => set("kind", e.target.value)}><option value="deadline">Deadline</option><option value="action">Action</option><option value="document">Document</option></select></Field>
        {f.kind === "document" ? <Field label="Document"><select className="in" value={f.doc_type} onChange={e => set("doc_type", e.target.value)}>
          <option value="">—</option>{["MoM", "Report", "Presentation", "Brief", "Plan"].map(d => <option key={d}>{d}</option>)}</select></Field>
          : <Field label="Priority"><select className="in" value={f.priority} onChange={e => set("priority", e.target.value)}><option value="high">High</option><option value="normal">Normal</option><option value="low">Low</option></select></Field>}
        <Field label="Due"><input className="in" type="datetime-local" value={toInput(f.due_at)} onChange={e => set("due_at", fromInput(e.target.value))} /></Field>
        <Field label="Responsible" hint="Reminders go to the department's e-mail">
          <select className="in" value={f.department} onChange={e => { const d = (depts || []).find(x => x.name === e.target.value); setF(x => ({ ...x, department: e.target.value, owner_name: d ? d.name : "", owner_email: d ? d.email : "" })); }}>
            <option value="">Me</option>{(depts || []).map(d => <option key={d.id} value={d.name}>{d.name}</option>)}</select></Field>
        <Field label="Details" className="full"><textarea className="in" rows={3} value={f.details} onChange={e => set("details", e.target.value)} /></Field>
      </div>
    </Modal>
  );
}

function TaskDrawer({ id, onClose }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: task, error, reload } = useData(`/tasks/${id}`);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [run, busy] = useAction();
  if (!task) return <Drawer title="Deadline" onClose={onClose}><Loading error={error} retry={reload} /></Drawer>;
  const patch = (body, msg) => run(async () => { await api(`/tasks/${task.id}`, { method: "PATCH", body }); reload(); }, msg);
  const mgr = can("manager");
  const history = task.outbox || [];
  return (
    <Drawer onClose={onClose} title={task.title}
      sub={task.due_at ? <>Due {fmtDT(task.due_at, { year: true })} · <b>{relative(task.due_at)}</b></> : "No due date"}
      badges={<><Badge tone="gray">{task.ref}</Badge><StateBadge map={TASK_STATE} value={task.state} /><Badge tone="gray">{task.kind === "document" ? task.doc_type || "Document" : KIND[task.kind]}</Badge>
        {task.priority === "high" && <Badge tone="tone-bad">High priority</Badge>}</>}
      footer={mgr && <>
        {task.status === "open" ? <button className="btn primary" disabled={busy} onClick={() => patch({ status: "done" }, "Marked as done")}><CheckCircle2 size={16} />Mark done</button>
          : <button className="btn" disabled={busy} onClick={() => patch({ status: "open" }, "Re-opened")}><RotateCcw size={16} />Re-open</button>}
        {task.status === "open" && <button className="btn" disabled={busy} onClick={() => setConfirm("remind")}><Bell size={16} />Send reminder</button>}
        <button className="btn" onClick={() => setEditing(true)}><Pencil size={16} />Edit</button>
        {can("admin") && <button className="btn ghost danger" onClick={() => setConfirm("delete")}><Trash2 size={16} />Delete</button>}
      </>}>
      <dl className="kv">
        <dt>Responsible</dt><dd>{task.owner_name || "Me"}{task.owner_email ? <span className="muted"> · {task.owner_email}</span> : null}</dd>
        <dt>Due</dt><dd>{task.due_at ? fmtDT(task.due_at, { year: true }) : "—"}</dd>
        {task.completed_at && <><dt>Completed</dt><dd>{fmtDT(task.completed_at)}{task.due_at && parse(task.completed_at) <= parse(task.due_at) ? <Badge tone="tone-ok">On time</Badge> : task.due_at ? <Badge tone="tone-warn">Late</Badge> : null}
          {task.completion_email_id && <div><a href="#" onClick={e => { e.preventDefault(); nav(`/inbox?open=${task.completion_email_id}`); }}>Closed by e-mail</a></div>}</dd></>}
        <dt>Reminders</dt><dd>{task.reminders_sent} sent</dd>
        <dt>Source</dt><dd>{task.email_id ? <a href="#" onClick={e => { e.preventDefault(); nav(`/inbox?open=${task.email_id}`); }}>Open source e-mail</a> : "Added by hand"}
          {task.meeting_id && <> · <a href="#" onClick={e => { e.preventDefault(); nav(`/meetings?open=${task.meeting_id}`); }}>Related meeting</a></>}</dd>
      </dl>
      {task.details && <div className="section"><h3>From the e-mail</h3><div className="mail" style={{ maxHeight: 200 }}>{task.details}</div></div>}
      {history.length > 0 && <div className="section"><h3>Reminders & chases</h3><div className="timeline">{history.map(o =>
        <div key={o.id}><div className="faint" style={{ fontSize: 12 }}>{fmtDT(o.created_at)}</div><b>{o.subject}</b><div className="li-sub">To {o.to.join(", ")} · <StateBadge map={OUT_STATE} value={o.status} /></div></div>)}</div></div>}
      {editing && <TaskForm task={task} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />}
      {confirm === "remind" && <Confirm title="Send a reminder now?" confirmLabel="Send" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { const o = await api(`/tasks/${task.id}/remind`, { method: "POST" }); setConfirm(null); reload(); return o; }, o => o.status === "sent" ? "Reminder sent" : `Not sent: ${o.error}`)}>
        A reminder e-mail goes to <b>{task.owner_email || "you"}</b> now.</Confirm>}
      {confirm === "delete" && <Confirm title="Delete this item?" danger confirmLabel="Delete" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { await api(`/tasks/${task.id}`, { method: "DELETE" }); setConfirm(null); onClose(); }, "Deleted")}>This cannot be undone.</Confirm>}
    </Drawer>
  );
}

export default function Tasks() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const f = params.get("f") || "open";
  const [q, setQ] = useState("");
  const [adding, setAdding] = useState(false);
  const [run] = useAction();
  const [flip, setFlip] = useState({});
  const { data, error, reload } = useData(`/tasks?state=${f}&q=${encodeURIComponent(q)}`);
  const tick = async (t, done) => {
    setFlip(x => ({ ...x, [t.id]: done }));  // instant feedback
    await run(() => api(`/tasks/${t.id}`, { method: "PATCH", body: { status: done ? "done" : "open" } }), done ? "Marked as done" : "Re-opened");
    await reload();
    setFlip(x => { const y = { ...x }; delete y[t.id]; return y; });
  };
  const open = params.get("open");
  const setOpen = id => { const p = new URLSearchParams(params); if (id) p.set("open", id); else p.delete("open"); setParams(p, { replace: !id }); };
  const now = new Date();
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Deadlines & Actions</h1><p>Submissions, documents and action items — with automatic reminders before and chases after.</p></div>
        {can("manager") && <button className="btn primary" onClick={() => setAdding(true)}><Plus size={16} />New</button>}
      </div>
      <div className="toolbar">
        {FILTERS.map(x => <button key={x.id} className={`chip ${f === x.id ? "on" : ""}`} onClick={() => setParams({ f: x.id })}>{x.label}</button>)}
        <input className="in right" style={{ maxWidth: 260 }} placeholder="Search" value={q} onChange={e => setQ(e.target.value)} />
      </div>
      <div className="card">
        {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? <Empty icon={CheckSquare}>{f === "overdue" ? "Nothing is overdue" : "Nothing here"}</Empty> :
          <div className="tbl-wrap"><table className="t"><thead><tr>{can("manager") && <th style={{ width: 36 }} />}<th>Item</th><th className="hide-sm">Responsible</th><th>Due</th><th>Status</th></tr></thead>
            <tbody>{data.map(t => (
              <tr key={t.id} className="click" onClick={() => setOpen(t.id)}>
                {can("manager") && <td onClick={e => e.stopPropagation()}>
                  <input type="checkbox" aria-label="Done" checked={flip[t.id] ?? t.status === "done"} disabled={t.status === "cancelled" || t.id in flip} style={{ width: 17, height: 17, accentColor: "var(--ok)" }}
                    onChange={e => tick(t, e.target.checked)} /></td>}
                <td style={{ maxWidth: 520 }}><b className="clip" style={{ display: "block", textDecoration: t.status === "done" ? "line-through" : "none", opacity: t.status === "done" ? .6 : 1 }}>{t.title}</b>
                  <div className="li-sub">{t.kind === "document" ? t.doc_type || "Document" : KIND[t.kind]}{t.reminders_sent ? ` · ${t.reminders_sent} reminder(s)` : ""}{t.priority === "high" ? " · High priority" : ""}</div></td>
                <td className="hide-sm">{t.owner_name || "Me"}</td>
                <td className="nowrap">{t.due_at ? <>{fmtDT(t.due_at)}<div className="li-sub" style={{ color: t.state === "overdue" ? "var(--bad)" : undefined }}>{t.status === "open" ? relative(t.due_at, now) : ""}</div></> : <span className="faint">—</span>}</td>
                <td><StateBadge map={TASK_STATE} value={t.state} /></td>
              </tr>))}</tbody></table></div>}
      </div>
      {open && <TaskDrawer key={open} id={open} onClose={() => setOpen(null)} />}
      {adding && <TaskForm onClose={() => setAdding(false)} onSaved={r => { setAdding(false); reload(); setOpen(r.id); }} />}
    </>
  );
}
