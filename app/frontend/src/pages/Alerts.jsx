import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Bell, CheckCheck, Pencil, Send, Trash2 } from "lucide-react";
import { OUT_STATE, SEVERITY, api, fmtDT, relative, useAction, useAuth, useData } from "../lib";
import { Badge, Confirm, Empty, Field, Loading, Modal, StateBadge, TagInput } from "../ui";

const KIND_LABEL = { reminder: "Reminder", overdue: "Overdue", followup: "Follow-up", escalation: "Escalation", info: "Update", system: "System", chase: "Chase", manual: "Manual" };

function target(a) {
  if (a.ref_type === "meeting") return `/meetings?open=${a.ref_id}`;
  if (a.ref_type === "task") return `/tasks?open=${a.ref_id}`;
  if (a.ref_type === "input") return `/inputs?open=${a.ref_id}`;
  if (a.ref_type === "email") return `/inbox?open=${a.ref_id}`;
  return null;
}

export function Alerts() {
  const nav = useNavigate();
  const [unread, setUnread] = useState(false);
  const { data, error, reload } = useData(`/alerts?unread=${unread}`);
  const [run, busy] = useAction();
  const click = a => {
    if (!a.read) api(`/alerts/${a.id}/read`, { method: "POST" }).then(reload).catch(() => {});
    const to = target(a);
    if (to) nav(to);
  };
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Alerts</h1><p>Reminders, overdue warnings, follow-ups and changes detected in e-mail.</p></div>
        <button className="btn" disabled={busy} onClick={() => run(() => api("/alerts/read-all", { method: "POST" }), "All marked as read").then(reload)}><CheckCheck size={16} />Mark all read</button>
      </div>
      <div className="toolbar"><button className={`chip ${!unread ? "on" : ""}`} onClick={() => setUnread(false)}>All</button><button className={`chip ${unread ? "on" : ""}`} onClick={() => setUnread(true)}>Unread</button></div>
      <div className="card">
        {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? <Empty icon={Bell}>No alerts</Empty> :
          <div className="list" style={{ padding: "4px 16px" }}>{data.map(a => (
            <div key={a.id} className="li" onClick={() => click(a)}>
              <span className="dot" style={{ background: a.read ? "var(--line)" : `var(--${a.severity === "critical" ? "bad" : a.severity === "warning" ? "warn" : "info"})` }} />
              <div className="grow"><div className="li-title" style={{ fontWeight: a.read ? 500 : 650 }}>{a.title}</div><div className="li-sub">{a.message}</div></div>
              <Badge tone={SEVERITY[a.severity]}>{KIND_LABEL[a.kind] || a.kind}</Badge>
              <span className="when muted hide-sm" title={fmtDT(a.created_at)}>{relative(a.created_at)}</span>
            </div>))}</div>}
      </div>
    </>
  );
}

function EditDraft({ o, onClose, onSaved }) {
  const [f, setF] = useState({ to: o.to, cc: o.cc, subject: o.subject, body: o.body });
  const [run, busy] = useAction();
  return (
    <Modal wide title="Edit e-mail" onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={busy || !f.to.length} onClick={() => run(async () => onSaved(await api(`/outbox/${o.id}`, { method: "PATCH", body: f })), "Saved")}>Save</button></>}>
      <div className="col" style={{ gap: 12 }}>
        <Field label="To"><TagInput value={f.to} onChange={v => setF({ ...f, to: v })} placeholder="name@agency.example" /></Field>
        <Field label="Cc"><TagInput value={f.cc} onChange={v => setF({ ...f, cc: v })} /></Field>
        <Field label="Subject"><input className="in" value={f.subject} onChange={e => setF({ ...f, subject: e.target.value })} /></Field>
        <Field label="Message"><textarea className="in" rows={12} value={f.body} onChange={e => setF({ ...f, body: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

export function Outbox() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const f = params.get("f") || "pending";
  const { data, error, reload } = useData(`/outbox?status=${f === "all" ? "" : f}`);
  const [open, setOpen] = useState(null);
  const [edit, setEdit] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [run, busy] = useAction();
  const mgr = can("manager");
  const send = o => run(async () => { const r = await api(`/outbox/${o.id}/send`, { method: "POST" }); setConfirm(null); reload(); return r; },
    r => (r.status === "sent" ? (r.error ? `Done: ${r.error}` : "E-mail sent") : `Not sent: ${r.error}`));
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Outbox</h1><p>Follow-up e-mails written by ORBIT. Depending on Settings they wait here for your OK, or go out automatically.</p></div>
      </div>
      <div className="toolbar">{[["pending", "Waiting"], ["sent", "Sent"], ["discarded", "Discarded"], ["all", "All"]].map(([k, l]) =>
        <button key={k} className={`chip ${f === k ? "on" : ""}`} onClick={() => setParams({ f: k })}>{l}</button>)}</div>
      <div className="card">
        {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? <Empty icon={Send}>{f === "pending" ? "Nothing waiting to be sent" : "No e-mails"}</Empty> :
          <div className="list" style={{ padding: "4px 16px" }}>{data.map(o => (
            <div key={o.id} style={{ borderTop: "1px solid var(--line-2)", padding: "10px 0" }}>
              <div className="row" style={{ cursor: "pointer" }} onClick={() => setOpen(open === o.id ? null : o.id)}>
                <div className="grow"><div className="li-title clip">{o.subject}</div>
                  <div className="li-sub clip">To {o.to.join(", ")}{o.cc.length ? ` · Cc ${o.cc.join(", ")}` : ""} · {KIND_LABEL[o.kind] || o.kind} · {fmtDT(o.created_at)}</div></div>
                <StateBadge map={OUT_STATE} value={o.status} />
              </div>
              {open === o.id && <div style={{ marginTop: 10 }}>
                <div className="mail" style={{ maxHeight: 300 }}>{o.body}</div>
                {o.error && <div className="li-sub" style={{ marginTop: 6 }}>{o.error}</div>}
                {mgr && ["draft", "failed", "queued"].includes(o.status) && <div className="row wrap" style={{ marginTop: 10 }}>
                  <button className="btn primary sm" disabled={busy} onClick={() => setConfirm(o)}><Send size={14} />Send</button>
                  <button className="btn sm" onClick={() => setEdit(o)}><Pencil size={14} />Edit</button>
                  <button className="btn ghost sm danger" disabled={busy} onClick={() => run(async () => { await api(`/outbox/${o.id}/discard`, { method: "POST" }); reload(); }, "Discarded")}><Trash2 size={14} />Discard</button>
                </div>}
              </div>}
            </div>))}</div>}
      </div>
      {edit && <EditDraft o={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />}
      {confirm && <Confirm title="Send this e-mail?" confirmLabel="Send" busy={busy} onClose={() => setConfirm(null)} onConfirm={() => send(confirm)}>
        To <b>{confirm.to.join(", ")}</b>: “{confirm.subject}”</Confirm>}
    </>
  );
}
