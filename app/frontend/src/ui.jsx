import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Inbox, Loader2, X } from "lucide-react";

export function Badge({ tone = "gray", children, title }) {
  return <span className={`badge ${tone}`} title={title}>{children}</span>;
}

export function StateBadge({ map, value }) {
  const [label, tone] = map[value] || [value, "gray"];
  return <Badge tone={tone}>{label}</Badge>;
}

export function Card({ title, icon, actions, children, className = "", bodyClass = "card-b" }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <div className="card-h">
          {icon}
          {title && <h2>{title}</h2>}
          <div className="right row">{actions}</div>
        </div>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  );
}

export function Empty({ icon: Icon = Inbox, children = "Nothing here yet" }) {
  return <div className="empty"><Icon size={28} /><div>{children}</div></div>;
}

export function Spinner({ size = 18 }) {
  return <Loader2 size={size} className="spin" style={{ animation: "spin 1s linear infinite" }} />;
}

export function Loading({ error, retry }) {
  if (error) {
    return (
      <div className="empty">
        <AlertTriangle size={28} />
        <div>{error.message}</div>
        {retry && <button className="btn sm" style={{ marginTop: 10 }} onClick={retry}>Try again</button>}
      </div>
    );
  }
  return <div className="empty"><Spinner size={24} /></div>;
}

function useEsc(onClose) {
  useEffect(() => {
    const f = e => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [onClose]);
}

export function Drawer({ title, sub, onClose, children, footer, badges }) {
  useEsc(onClose);
  const ref = useRef(null);
  useEffect(() => { ref.current?.focus(); }, []);
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={typeof title === "string" ? title : "Details"} tabIndex={-1} ref={ref}>
        <div className="drawer-h">
          <div className="grow">
            {badges && <div className="row wrap" style={{ marginBottom: 6 }}>{badges}</div>}
            <h2 style={{ fontSize: 18 }}>{title}</h2>
            {sub && <div className="muted" style={{ marginTop: 4, fontSize: 13 }}>{sub}</div>}
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>
        <div className="drawer-b">{children}</div>
        {footer && <div className="drawer-f">{footer}</div>}
      </aside>
    </>
  );
}

export function Modal({ title, onClose, children, footer, wide }) {
  useEsc(onClose);
  return (
    <>
      <div className="scrim" onClick={onClose} />
      <div className={`modal ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-h"><h2 className="grow" style={{ fontSize: 17 }}>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close"><X size={18} /></button></div>
        <div className="modal-b">{children}</div>
        {footer && <div className="modal-f">{footer}</div>}
      </div>
    </>
  );
}

/** A real confirmation box (not a browser alert). */
export function Confirm({ title, children, confirmLabel = "Confirm", danger, onConfirm, onClose, busy }) {
  return (
    <Modal title={title} onClose={onClose} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className={`btn ${danger ? "danger solid" : "primary"}`} disabled={busy} onClick={onConfirm}>{busy ? <Spinner size={15} /> : null}{confirmLabel}</button>
    </>}>
      <div className="muted" style={{ lineHeight: 1.55 }}>{children}</div>
    </Modal>
  );
}

export function Toggle({ checked, onChange, label, id }) {
  return (
    <label className="check" htmlFor={id}>
      <span className="toggle"><input id={id} type="checkbox" checked={!!checked} onChange={e => onChange(e.target.checked)} /><span /></span>
      {label}
    </label>
  );
}

export function Field({ label, hint, children, className = "" }) {
  return <label className={`f ${className}`}>{label}{children}{hint && <span className="hint">{hint}</span>}</label>;
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map(t => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? "on" : ""} onClick={() => onChange(t.id)}>
          {t.label}{t.n !== undefined && t.n !== null && <span className="n">{t.n}</span>}
        </button>
      ))}
    </div>
  );
}

export function Confidence({ value }) {
  const pct = Math.round((value || 0) * 100);
  const color = pct >= 80 ? "var(--ok)" : pct >= 60 ? "var(--warn)" : "var(--bad)";
  return <span className="conf" title="How sure the AI is"><span className="bar"><i style={{ width: `${pct}%`, background: color }} /></span>{pct}%</span>;
}

/** Tag input for lists of words / e-mails. */
export function TagInput({ value = [], onChange, placeholder }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim().replace(/,$/, "");
    if (v && !value.includes(v)) onChange([...value, v]);
    setDraft("");
  };
  return (
    <div className="in row wrap" style={{ gap: 6, padding: 6, minHeight: 38 }}>
      {value.map(v => (
        <span key={v} className="badge gray" style={{ fontSize: 12.5 }}>{v}
          <button type="button" aria-label={`Remove ${v}`} onClick={() => onChange(value.filter(x => x !== v))}
            style={{ border: 0, background: "none", cursor: "pointer", color: "inherit", padding: 0, display: "flex" }}><X size={12} /></button>
        </span>
      ))}
      <input value={draft} placeholder={value.length ? "" : placeholder} onChange={e => setDraft(e.target.value)}
        onKeyDown={e => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } else if (e.key === "Backspace" && !draft && value.length) onChange(value.slice(0, -1)); }}
        onBlur={add} style={{ border: 0, outline: 0, flex: 1, minWidth: 120, background: "transparent", padding: "2px 4px" }} />
    </div>
  );
}
