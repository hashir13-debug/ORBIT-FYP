/* GitHub Pages demo: GitHub serves files only, so the real ORBIT server (Python)
   runs inside the browser in a Web Worker (Pyodide). The dashboard's /api calls
   are answered by that worker instead of the network. */
import { useEffect, useState } from "react";

let worker = null;
let booting = null;
let seq = 0;
const pending = new Map();
const progressListeners = new Set();

function boot() {
  if (booting) return booting;
  booting = new Promise((resolve, reject) => {
    worker = new Worker(new URL("./demo-worker.js", import.meta.url));
    worker.onmessage = ({ data }) => {
      if (data.type === "progress") progressListeners.forEach(fn => fn(data));
      else if (data.type === "ready") resolve();
      else if (data.type === "boot-error") reject(new Error(data.message));
      else if (data.type === "res") {
        const p = pending.get(data.id);
        pending.delete(data.id);
        if (p) p(data);
      }
    };
    worker.onerror = e => reject(new Error(e.message || "The demo could not start"));
    worker.postMessage({ type: "boot", base: new URL(import.meta.env.BASE_URL, location.href).href });
  });
  return booting;
}

export async function demoFetch(url, opts = {}) {
  await boot();
  const body = opts.body == null ? null : new TextEncoder().encode(opts.body);
  const r = await new Promise(resolve => {
    const id = ++seq;
    pending.set(id, resolve);
    worker.postMessage({ type: "req", id, method: opts.method || "GET", path: url, headers: opts.headers || {}, body });
  });
  const noBody = r.status === 204 || r.status === 304;
  return new Response(noBody ? null : r.body, { status: r.status, headers: r.headers });
}

/** Holds the app back until the in-browser server is up, with a progress screen. */
export function DemoBoot({ children }) {
  const [state, setState] = useState({ ready: false, step: "Starting", pct: 5, error: null });
  useEffect(() => {
    const on = d => setState(s => ({ ...s, step: d.step, pct: d.pct }));
    progressListeners.add(on);
    boot().then(() => setState(s => ({ ...s, ready: true })), e => setState(s => ({ ...s, error: e.message })));
    return () => progressListeners.delete(on);
  }, []);
  if (state.ready) return children;
  return (
    <div className="demo-boot">
      <div className="demo-boot-card">
        <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" width="48" height="48" />
        <h1>ORBIT</h1>
        {state.error ? <>
          <p className="demo-boot-err">Could not start: {state.error}</p>
          <button className="btn primary" onClick={() => location.reload()}>Try again</button>
        </> : <>
          <p>{state.step}…</p>
          <div className="demo-boot-bar"><span style={{ width: `${state.pct}%` }} /></div>
          <p className="demo-boot-note">Live demo. Runs fully in your browser. First visit takes about 20 seconds.</p>
        </>}
      </div>
    </div>
  );
}
