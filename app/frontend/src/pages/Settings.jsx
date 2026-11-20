import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Bot, Building2, FileSpreadsheet, FolderOpen, Mail, Pencil, Plug, Plus, RefreshCw, Server, Trash2, X } from "lucide-react";
import { api, fmtDT, useAction, useAuth, useData } from "../lib";
import { Badge, Card, Confirm, Empty, Field, Loading, Modal, Tabs, TagInput, Toggle } from "../ui";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function minsLabel(m) {
  if (m % 1440 === 0) return `${m / 1440} day${m / 1440 > 1 ? "s" : ""}`;
  if (m % 60 === 0) return `${m / 60} hour${m / 60 > 1 ? "s" : ""}`;
  return `${m} min`;
}

function OffsetEditor({ value = [], onChange, disabled }) {
  const [n, setN] = useState(1);
  const [unit, setUnit] = useState(1440);
  const add = () => {
    const v = Math.round(Number(n) * unit);
    if (v > 0 && !value.includes(v) && value.length < 6) onChange([...value, v].sort((a, b) => b - a));
  };
  return (
    <div className="row wrap">
      {value.map(v => <span key={v} className="badge tone-brand" style={{ fontSize: 12.5 }}>{minsLabel(v)} before
        {!disabled && <button aria-label="Remove" onClick={() => onChange(value.filter(x => x !== v))} style={{ border: 0, background: "none", color: "inherit", cursor: "pointer", padding: 0, display: "flex" }}><X size={12} /></button>}</span>)}
      {value.length === 0 && <span className="faint">No reminders</span>}
      {!disabled && <span className="row" style={{ gap: 4 }}>
        <input className="in" type="number" min="1" style={{ width: 70, height: 30 }} value={n} onChange={e => setN(e.target.value)} aria-label="Amount" />
        <select className="in" style={{ width: 92, height: 30, padding: "2px 6px" }} value={unit} onChange={e => setUnit(Number(e.target.value))} aria-label="Unit">
          <option value={1}>min</option><option value={60}>hours</option><option value={1440}>days</option></select>
        <button className="btn sm" onClick={add} disabled={value.length >= 6}><Plus size={14} />Add</button></span>}
    </div>
  );
}

function SourceCard({ id, icon: Icon, title, text, value, onPick, disabled }) {
  return (
    <button type="button" disabled={disabled} className="card kpi" onClick={() => onPick(id)}
      style={{ borderColor: value === id ? "var(--brand)" : undefined, boxShadow: value === id ? "0 0 0 3px color-mix(in srgb, var(--brand) 20%, transparent)" : undefined, opacity: disabled ? .55 : 1 }}>
      <div className="row"><span className="k-ic tone-brand"><Icon size={16} /></span><b>{title}</b>{value === id && <Badge tone="tone-ok">In use</Badge>}</div>
      <span className="muted" style={{ fontSize: 12.5, lineHeight: 1.45 }}>{text}</span>
    </button>
  );
}

function DeptForm({ dept, onClose, onSaved }) {
  const [f, setF] = useState({ name: dept?.name || "", code: dept?.code || "", head: dept?.head || "", email: dept?.email || "", aliases: dept?.aliases || [] });
  const [run, busy] = useAction();
  return (
    <Modal title={dept ? "Edit department" : "Add department"} onClose={onClose} footer={<><button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn primary" disabled={busy || f.name.trim().length < 2} onClick={() => run(async () => onSaved(await api(dept ? `/departments/${dept.id}` : "/departments", { method: dept ? "PUT" : "POST", body: f })), "Saved")}>Save</button></>}>
      <div className="form-grid">
        <Field label="Name" className="full"><input className="in" autoFocus value={f.name} onChange={e => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Short code" hint="e.g. FIN — matched in e-mail"><input className="in" value={f.code} onChange={e => setF({ ...f, code: e.target.value })} /></Field>
        <Field label="Head"><input className="in" value={f.head} onChange={e => setF({ ...f, head: e.target.value })} /></Field>
        <Field label="E-mail" hint="Reminders and chases go here" className="full"><input className="in" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} /></Field>
        <Field label="Other names" hint="Words that also mean this department" className="full"><TagInput value={f.aliases} onChange={v => setF({ ...f, aliases: v })} /></Field>
      </div>
    </Modal>
  );
}

function Departments({ admin }) {
  const { data, error, reload } = useData("/departments");
  const [edit, setEdit] = useState(null);
  const [del, setDel] = useState(null);
  const [run, busy] = useAction();
  return (
    <Card title="Departments" icon={<Building2 size={17} className="muted" />} bodyClass=""
      actions={admin && <button className="btn sm primary" onClick={() => setEdit({})}><Plus size={14} />Add</button>}>
      <p className="muted" style={{ padding: "0 16px", marginTop: 0 }}>ORBIT recognises these names in e-mail, tracks their inputs and sends their reminders.</p>
      {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? <Empty icon={Building2}>No departments yet</Empty> :
        <div className="tbl-wrap"><table className="t"><thead><tr><th>Department</th><th className="hide-sm">Head</th><th>E-mail</th><th /></tr></thead>
          <tbody>{data.map(d => <tr key={d.id}><td><b>{d.name}</b>{d.code && <span className="faint"> · {d.code}</span>}{d.aliases.length > 0 && <div className="li-sub">{d.aliases.join(", ")}</div>}</td>
            <td className="hide-sm">{d.head || "—"}</td><td>{d.email || <span style={{ color: "var(--bad)" }}>missing</span>}</td>
            <td className="nowrap" style={{ textAlign: "right" }}>{admin && <><button className="btn ghost sm" aria-label={`Edit ${d.name}`} onClick={() => setEdit(d)}><Pencil size={14} /></button>
              <button className="btn ghost sm danger" aria-label={`Delete ${d.name}`} onClick={() => setDel(d)}><Trash2 size={14} /></button></>}</td></tr>)}</tbody></table></div>}
      {edit && <DeptForm dept={edit.id ? edit : null} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); reload(); }} />}
      {del && <Confirm title={`Delete ${del.name}?`} danger confirmLabel="Delete" busy={busy} onClose={() => setDel(null)}
        onConfirm={() => run(async () => { await api(`/departments/${del.id}`, { method: "DELETE" }); setDel(null); reload(); }, "Deleted")}>
        Old records keep the name. You cannot delete a department that still has pending inputs.</Confirm>}
    </Card>
  );
}

function Users({ demo }) {
  const { user } = useAuth();
  const { data, error, reload } = useData("/users");
  const [add, setAdd] = useState(false);
  const [reset, setReset] = useState(null);
  const [f, setF] = useState({ username: "", full_name: "", email: "", role: "manager", password: "" });
  const [pw, setPw] = useState("");
  const [run, busy] = useAction();
  return (
    <Card title="Users" bodyClass="" actions={!demo && <button className="btn sm primary" onClick={() => setAdd(true)}><Plus size={14} />Add user</button>}>
      <p className="muted" style={{ padding: "0 16px", marginTop: 0 }}><b>Admin</b>: everything. <b>Manager</b>: work with records and send follow-ups. <b>Viewer</b>: read only.{demo && " Accounts are fixed in the demo."}</p>
      {!data ? <Loading error={error} retry={reload} /> :
        <div className="tbl-wrap"><table className="t"><thead><tr><th>User</th><th>Role</th><th className="hide-sm">Last sign-in</th><th>Active</th><th /></tr></thead>
          <tbody>{data.map(u => <tr key={u.id}><td><b>{u.full_name || u.username}</b><div className="li-sub">{u.username}{u.email ? ` · ${u.email}` : ""}</div></td>
            <td><select className="in" style={{ width: 120, height: 32, padding: "4px 8px" }} disabled={demo || busy} value={u.role} aria-label={`Role of ${u.username}`}
              onChange={e => run(() => api(`/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }), "Role changed").then(reload)}>
              <option value="admin">Admin</option><option value="manager">Manager</option><option value="viewer">Viewer</option></select></td>
            <td className="hide-sm muted">{u.last_login ? fmtDT(u.last_login) : "Never"}</td>
            <td><Toggle id={`act${u.id}`} checked={u.active} onChange={v => !demo && u.id !== user.id && run(() => api(`/users/${u.id}`, { method: "PATCH", body: { active: v } }), v ? "Enabled" : "Disabled").then(reload)} /></td>
            <td>{!demo && <button className="btn ghost sm" onClick={() => { setReset(u); setPw(""); }}>Reset password</button>}</td></tr>)}</tbody></table></div>}
      {add && <Modal title="Add user" onClose={() => setAdd(false)} footer={<><button className="btn" onClick={() => setAdd(false)}>Cancel</button>
        <button className="btn primary" disabled={busy} onClick={() => run(async () => { await api("/users", { method: "POST", body: f }); setAdd(false); setF({ username: "", full_name: "", email: "", role: "manager", password: "" }); reload(); }, "User added — they must change the password at first sign-in")}>Add</button></>}>
        <div className="form-grid">
          <Field label="Username"><input className="in" value={f.username} onChange={e => setF({ ...f, username: e.target.value })} /></Field>
          <Field label="Role"><select className="in" value={f.role} onChange={e => setF({ ...f, role: e.target.value })}><option value="admin">Admin</option><option value="manager">Manager</option><option value="viewer">Viewer</option></select></Field>
          <Field label="Full name"><input className="in" value={f.full_name} onChange={e => setF({ ...f, full_name: e.target.value })} /></Field>
          <Field label="E-mail"><input className="in" value={f.email} onChange={e => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="First password" hint="8+ characters, letters and numbers" className="full"><input className="in" type="password" autoComplete="new-password" value={f.password} onChange={e => setF({ ...f, password: e.target.value })} /></Field>
        </div></Modal>}
      {reset && <Modal title={`New password for ${reset.username}`} onClose={() => setReset(null)} footer={<><button className="btn" onClick={() => setReset(null)}>Cancel</button>
        <button className="btn primary" disabled={busy || pw.length < 8} onClick={() => run(async () => { await api(`/users/${reset.id}/reset-password`, { method: "POST", body: { password: pw } }); setReset(null); }, "Password reset")}>Save</button></>}>
        <Field label="Temporary password" hint="They will be asked to change it"><input className="in" type="password" autoComplete="new-password" value={pw} onChange={e => setPw(e.target.value)} /></Field></Modal>}
    </Card>
  );
}

function Audit() {
  const { data, error, reload } = useData("/audit?limit=300");
  return (
    <Card title="Activity log" bodyClass="">
      {!data ? <Loading error={error} retry={reload} /> : data.length === 0 ? <Empty>No activity</Empty> :
        <div className="tbl-wrap" style={{ maxHeight: 560 }}><table className="t"><thead><tr><th>When</th><th>User</th><th>Action</th><th className="hide-sm">Details</th></tr></thead>
          <tbody>{data.map(a => <tr key={a.id}><td className="nowrap muted">{fmtDT(a.at)}</td><td>{a.user}</td><td className="mono">{a.action}</td>
            <td className="hide-sm" style={{ maxWidth: 420 }}><span className="clip" style={{ display: "block" }}>{a.detail}{a.ref_id ? ` (#${a.ref_id})` : ""}</span></td></tr>)}</tbody></table></div>}
    </Card>
  );
}

export default function Settings() {
  const { can, info } = useAuth();
  const admin = can("admin");
  const [params, setParams] = useSearchParams();
  const tab = params.get("t") || "general";
  const { data, error, reload } = useData("/settings");
  const { data: status, reload: reloadStatus } = useData("/status");
  const [draft, setDraft] = useState(null);
  const [run, busy] = useAction();
  const [testMsg, setTestMsg] = useState(null);
  const [resetDemo, setResetDemo] = useState(false);
  useEffect(() => { if (data && !draft) setDraft(data); }, [data]); // eslint-disable-line
  const dirty = useMemo(() => draft && data && JSON.stringify(draft) !== JSON.stringify(data), [draft, data]);
  if (!draft) return <Loading error={error} retry={reload} />;
  const set = (k, v) => setDraft(d => ({ ...d, [k]: v }));
  const setImap = (k, v) => setDraft(d => ({ ...d, imap: { ...d.imap, [k]: v } }));
  const ro = !admin;
  const save = () => run(async () => {
    const changed = Object.fromEntries(Object.entries(draft).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(data[k])));
    const r = await api("/settings", { method: "PUT", body: changed });
    setDraft(r); reload(); reloadStatus();
  }, "Settings saved");
  const demoLock = info?.demo;
  const tabs = [
    { id: "general", label: "General" }, { id: "mailbox", label: "Mailbox" }, { id: "ai", label: "AI & tracking" },
    { id: "reminders", label: "Reminders & alerts" }, { id: "excel", label: "Excel log" }, { id: "departments", label: "Departments" },
    ...(admin ? [{ id: "users", label: "Users" }, { id: "audit", label: "Activity log" }] : []),
  ];
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Settings</h1><p>{admin ? "Changes apply immediately after saving." : "Only an admin can change settings."}</p></div>
        {dirty && <><button className="btn" onClick={() => setDraft(data)}>Discard</button><button className="btn primary" disabled={busy} onClick={save}>Save changes</button></>}</div>
      <Tabs tabs={tabs} value={tab} onChange={t => { const p = new URLSearchParams(); p.set("t", t); setParams(p); }} />
      <fieldset disabled={ro} style={{ border: 0, padding: 0, margin: 0, minWidth: 0 }}>
        {tab === "general" && <Card title="Organisation">
          <div className="form-grid">
            <Field label="Organisation / office" className="full"><input className="in" value={draft.org_name} onChange={e => set("org_name", e.target.value)} /></Field>
            <Field label="Your name" hint="Used to sign follow-up e-mails"><input className="in" value={draft.my_name} onChange={e => set("my_name", e.target.value)} /></Field>
            <Field label="Your e-mail" hint="Mail from this address counts as sent by you"><input className="in" value={draft.my_email} onChange={e => set("my_email", e.target.value)} /></Field>
            <Field label="Time zone"><input className="in" value={draft.timezone} onChange={e => set("timezone", e.target.value)} /></Field>
            <Field label="Office hours"><div className="row"><input className="in" type="time" value={draft.work_start} onChange={e => set("work_start", e.target.value)} /><span>to</span><input className="in" type="time" value={draft.work_end} onChange={e => set("work_end", e.target.value)} /></div></Field>
            <Field label="Working days" className="full"><div className="row wrap">{DAYS.map((d, i) => <label key={d} className="check"><input type="checkbox" checked={draft.work_days.includes(i)} onChange={e => set("work_days", e.target.checked ? [...draft.work_days, i].sort() : draft.work_days.filter(x => x !== i))} />{d}</label>)}</div></Field>
          </div>
          {!info?.demo && admin && <div className="section"><h3>Sample data</h3>
            <p className="muted" style={{ marginTop: 0 }}>For a first look or a presentation: fill an empty ORBIT with 21 sample office e-mails.</p>
            <button type="button" className="btn" disabled={busy} onClick={() => run(() => api("/demo/load", { method: "POST" }), r => `${r.emails} sample e-mails loaded`)}>Load sample e-mails</button></div>}
          {info?.demo && admin && <div className="section"><h3>Demo</h3><button type="button" className="btn danger" onClick={() => setResetDemo(true)}><RefreshCw size={16} />Reset demo data</button></div>}
        </Card>}

        {tab === "mailbox" && <div className="col" style={{ gap: 16 }}>
          <div className="grid g-2e">
            <SourceCard id="outlook" icon={Mail} title="Microsoft Outlook 2016" value={draft.mail_source} onPick={v => set("mail_source", v)} disabled={demoLock}
              text="Reads the Outlook already open on this PC (Exchange or any account). No passwords needed. Windows only." />
            <SourceCard id="imap" icon={Server} title="IMAP / SMTP server" value={draft.mail_source} onPick={v => set("mail_source", v)} disabled={demoLock}
              text="Connects directly to the mail server. Works on any computer or in the cloud." />
            <SourceCard id="folder" icon={FolderOpen} title="Drop folder (.eml / .msg)" value={draft.mail_source} onPick={v => set("mail_source", v)} disabled={demoLock}
              text="Drag e-mails from Outlook into a folder. For PCs where IT blocks add-ins." />
            <SourceCard id="demo" icon={Plug} title="Demo mailbox" value={draft.mail_source} onPick={v => set("mail_source", v)} disabled={demoLock}
              text="Sample e-mails. Nothing is really read or sent." />
          </div>
          {demoLock && <div className="muted">The online demo always uses the demo mailbox.</div>}
          <Card title="Connection">
            <div className="form-grid">
              <Field label="Check for new mail every" hint="minutes"><input className="in" type="number" min="1" value={draft.poll_minutes} onChange={e => set("poll_minutes", Number(e.target.value))} /></Field>
              <Field label="On first sync, read the last" hint="days"><input className="in" type="number" min="1" value={draft.lookback_days} onChange={e => set("lookback_days", Number(e.target.value))} /></Field>
              {draft.mail_source === "outlook" && <><Field label="Folders" hint="Inbox, Sent Items, or sub-folders like Inbox/Projects" className="full"><TagInput value={draft.outlook_folders} onChange={v => set("outlook_folders", v)} /></Field>
                <Field label="Outlook profile" hint="Leave empty for the default profile"><input className="in" value={draft.outlook_profile} onChange={e => set("outlook_profile", e.target.value)} /></Field>
                <div className="full"><Toggle id="olauto" checked={draft.outlook_autostart} onChange={v => set("outlook_autostart", v)} label="Start Outlook if it is closed (off: wait until you open it)" /></div></>}
              {draft.mail_source === "imap" && <>
                <Field label="IMAP server"><input className="in" value={draft.imap.host} onChange={e => setImap("host", e.target.value)} placeholder="mail.agency.gov.pk" /></Field>
                <Field label="Port"><input className="in" type="number" value={draft.imap.port} onChange={e => setImap("port", Number(e.target.value))} /></Field>
                <Field label="Username"><input className="in" value={draft.imap.username} onChange={e => setImap("username", e.target.value)} /></Field>
                <Field label="Password" hint={draft.imap.password_set ? "Saved — leave empty to keep" : ""}><input className="in" type="password" autoComplete="new-password" value={draft.imap.password} onChange={e => setImap("password", e.target.value)} /></Field>
                <Field label="SMTP server (for sending)"><input className="in" value={draft.imap.smtp_host} onChange={e => setImap("smtp_host", e.target.value)} placeholder="same as IMAP if empty" /></Field>
                <Field label="SMTP port"><input className="in" type="number" value={draft.imap.smtp_port} onChange={e => setImap("smtp_port", Number(e.target.value))} /></Field>
                <Field label="Folders" className="full"><TagInput value={draft.imap.folders} onChange={v => setImap("folders", v)} /></Field>
                <div className="full"><Toggle id="ssl" checked={draft.imap.ssl} onChange={v => setImap("ssl", v)} label="Use SSL" /></div></>}
              {draft.mail_source === "folder" && <Field label="Folder" className="full"><input className="in" value={draft.folder_path} onChange={e => set("folder_path", e.target.value)} /></Field>}
            </div>
            <div className="row wrap" style={{ marginTop: 14 }}>
              <button type="button" className="btn" disabled={busy || dirty} title={dirty ? "Save first" : ""} onClick={() => run(async () => setTestMsg(await api("/mailbox/test", { method: "POST" })))}><Plug size={16} />Test connection</button>
              <button type="button" className="btn" disabled={busy || dirty} onClick={() => run(() => api("/mailbox/sync", { method: "POST" }), r => r.ok ? `${r.new} new e-mail(s)` : r.error).then(reloadStatus)}><RefreshCw size={16} />Check mail now</button>
              {testMsg && <Badge tone={testMsg.ok ? "tone-ok" : "tone-bad"}>{testMsg.message}</Badge>}
            </div>
            {status && <div className="muted" style={{ marginTop: 12, fontSize: 13 }}>Last check: {status.engine.last_sync ? fmtDT(status.engine.last_sync) : "not yet"}{status.engine.last_sync_error ? ` — ${status.engine.last_sync_error}` : ""}</div>}
          </Card>
        </div>}

        {tab === "ai" && <div className="col" style={{ gap: 16 }}>
          <Card title="AI engine" icon={<Bot size={17} className="muted" />}>
            <div className="grid g-2e">
              <SourceCard id="rules" icon={Bot} title="Local AI (offline)" value={draft.ai_engine} onPick={v => set("ai_engine", v)}
                text="Runs on this computer. No e-mail ever leaves the office. Recommended for sensitive correspondence." />
              <SourceCard id="claude" icon={Bot} title="Claude AI (cloud)" value={draft.ai_engine} onPick={v => set("ai_engine", v)} disabled={demoLock}
                text="Better with unusual wording. Sends e-mail text to Anthropic. Falls back to local AI if unreachable." />
            </div>
            {draft.ai_engine === "claude" && <div className="form-grid" style={{ marginTop: 14 }}>
              <Field label="Anthropic API key" hint={draft.claude_api_key_set ? "Saved — leave empty to keep" : ""}><input className="in" type="password" autoComplete="off" value={draft.claude_api_key} onChange={e => set("claude_api_key", e.target.value)} /></Field>
              <Field label="Model"><input className="in" value={draft.claude_model} onChange={e => set("claude_model", e.target.value)} /></Field></div>}
            <div className="section"><Field label={`Auto-accept when the AI is at least ${Math.round(draft.auto_accept_confidence * 100)}% sure`} hint="Below this, the e-mail waits in Needs review">
              <input type="range" min="0.3" max="0.95" step="0.05" value={draft.auto_accept_confidence} onChange={e => set("auto_accept_confidence", Number(e.target.value))} /></Field></div>
          </Card>
          <Card title="What to track">
            <div className="grid g-2e">
              <Toggle id="tm" checked={draft.track_meetings} onChange={v => set("track_meetings", v)} label="Meetings (date, time, venue, agenda, participants)" />
              <Toggle id="td" checked={draft.track_deadlines} onChange={v => set("track_deadlines", v)} label="Deadlines" />
              <Toggle id="ti" checked={draft.track_inputs} onChange={v => set("track_inputs", v)} label="Input requests to/from departments" />
              <Toggle id="ta" checked={draft.track_actions} onChange={v => set("track_actions", v)} label="Action items" />
              <Toggle id="tdoc" checked={draft.track_documents} onChange={v => set("track_documents", v)} label="Documents (MoM, reports, presentations)" />
            </div>
            <div className="form-grid" style={{ marginTop: 16 }}>
              <Field label="Extra meeting words" hint="Your office's own terms, e.g. huddle, sitting"><TagInput value={draft.extra_meeting_keywords} onChange={v => set("extra_meeting_keywords", v)} /></Field>
              <Field label="Extra deadline words"><TagInput value={draft.extra_deadline_keywords} onChange={v => set("extra_deadline_keywords", v)} /></Field>
              <Field label="Extra input-request words"><TagInput value={draft.extra_input_keywords} onChange={v => set("extra_input_keywords", v)} /></Field>
              <Field label="Deadline time when only a date is given"><input className="in" type="time" value={draft.default_deadline_time} onChange={e => set("default_deadline_time", e.target.value)} /></Field>
              <Field label="Skip mail from" hint="Part of a sender name/address"><TagInput value={draft.ignore_senders} onChange={v => set("ignore_senders", v)} /></Field>
              <Field label="Skip mail containing"><TagInput value={draft.ignore_keywords} onChange={v => set("ignore_keywords", v)} /></Field>
            </div>
          </Card>
        </div>}

        {tab === "reminders" && <div className="col" style={{ gap: 16 }}>
          <Card title="Reminders before">
            <div className="col" style={{ gap: 14 }}>
              <Field label="Deadlines"><OffsetEditor value={draft.deadline_reminders_min} onChange={v => set("deadline_reminders_min", v)} disabled={ro} /></Field>
              <Field label="Meetings"><OffsetEditor value={draft.meeting_reminders_min} onChange={v => set("meeting_reminders_min", v)} disabled={ro} /></Field>
              <Field label="Department inputs"><OffsetEditor value={draft.input_reminders_min} onChange={v => set("input_reminders_min", v)} disabled={ro} /></Field>
            </div>
          </Card>
          <Card title="Follow-ups after">
            <div className="form-grid">
              <Field label="Chase overdue items every" hint="hours"><input className="in" type="number" min="1" value={draft.overdue_repeat_hours} onChange={e => set("overdue_repeat_hours", Number(e.target.value))} /></Field>
              <Field label="Stop after" hint="chases"><input className="in" type="number" min="0" value={draft.max_overdue_reminders} onChange={e => set("max_overdue_reminders", Number(e.target.value))} /></Field>
              <Field label="Ask for MoM when the meeting ended" hint="hours ago"><input className="in" type="number" min="0" value={draft.mom_grace_hours} onChange={e => set("mom_grace_hours", Number(e.target.value))} /></Field>
              <Field label="Repeat MoM request every" hint="hours"><input className="in" type="number" min="1" value={draft.mom_followup_hours} onChange={e => set("mom_followup_hours", Number(e.target.value))} /></Field>
              <Field label="Stop MoM requests after"><input className="in" type="number" min="0" value={draft.max_mom_followups} onChange={e => set("max_mom_followups", Number(e.target.value))} /></Field>
              <Field label="Copy the escalation address from chase no."><input className="in" type="number" min="1" value={draft.escalate_after} onChange={e => set("escalate_after", Number(e.target.value))} /></Field>
              <Field label="Escalation address" className="full" hint="Usually your director. Leave empty to never escalate."><input className="in" value={draft.escalation_email} onChange={e => set("escalation_email", e.target.value)} /></Field>
            </div>
          </Card>
          <Card title="How follow-up e-mails go out">
            <div className="col" style={{ gap: 10 }}>
              {[["in_app", "Alerts only", "ORBIT shows alerts but never writes e-mails."], ["draft", "Draft for my OK (recommended)", "E-mails wait in the Outbox until you press Send."], ["send", "Send automatically", "E-mails go out by themselves."]].map(([v, l, d]) =>
                <label key={v} className="check" style={{ alignItems: "flex-start" }}><input type="radio" name="mode" checked={draft.email_mode === v} onChange={() => set("email_mode", v)} style={{ marginTop: 3 }} /><span><b>{l}</b><div className="muted">{d}</div></span></label>)}
              <Toggle id="wh" checked={draft.send_in_work_hours_only} onChange={v => set("send_in_work_hours_only", v)} label="Only send during office hours" />
              <Toggle id="self" checked={draft.self_reminders} onChange={v => set("self_reminders", v)} label="Also e-mail me about my own deadlines" />
            </div>
          </Card>
        </div>}

        {tab === "excel" && <Card title="Excel log" icon={<FileSpreadsheet size={17} className="muted" />}>
          <p className="muted" style={{ marginTop: 0 }}>ORBIT keeps an Excel workbook up to date with sheets for Meetings, Deadlines &amp; Actions, Input Tracking, Alerts, Sent Follow-ups and the E-mail Log.</p>
          <div className="form-grid">
            <div className="full"><Toggle id="xl" checked={draft.excel_enabled} onChange={v => set("excel_enabled", v)} label="Keep the Excel file updated automatically" /></div>
            <Field label="File location" className="full"><input className="in" value={draft.excel_path} onChange={e => set("excel_path", e.target.value)} disabled={demoLock} /></Field>
          </div>
          {status && <div className="row wrap" style={{ marginTop: 12 }}>
            {status.excel.pending ? <Badge tone="tone-warn">{status.excel.error || "Waiting to write"}</Badge> : status.excel.last_written ? <Badge tone="tone-ok">Updated {fmtDT(status.excel.last_written)}</Badge> : <Badge>Not written yet</Badge>}
            <button type="button" className="btn sm" disabled={busy} onClick={() => run(() => api("/excel/write", { method: "POST" }), r => r.pending ? r.error : "Excel file updated").then(reloadStatus)}>Write now</button>
          </div>}
        </Card>}
      </fieldset>
      {tab === "departments" && <Departments admin={admin} />}
      {tab === "users" && admin && <Users demo={info?.demo} />}
      {tab === "audit" && admin && <Audit />}
      {resetDemo && <Confirm title="Reset the demo?" danger confirmLabel="Reset" busy={busy} onClose={() => setResetDemo(false)}
        onConfirm={() => run(async () => { await api("/demo/reset", { method: "POST" }); setResetDemo(false); setDraft(null); reload(); }, "Demo data restored")}>
        All demo records go back to the original sample e-mails.</Confirm>}
    </>
  );
}
