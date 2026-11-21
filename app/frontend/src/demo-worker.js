/* Web Worker for the GitHub Pages demo: boots Pyodide, installs ORBIT's
   dependencies from wheels shipped with the site, starts the real FastAPI app
   and answers /api requests. Data is kept in IndexedDB for the day. */
/* global importScripts, loadPyodide */
importScripts("https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.js");

const NATIVE = ["pydantic", "sqlalchemy", "python-dateutil", "bcrypt", "sqlite3", "micropip", "tzdata", "anyio", "sniffio"];

let py = null;
let app = null;
let ready = null;
let chain = Promise.resolve();

const progress = (step, pct) => postMessage({ type: "progress", step, pct });
const syncfs = populate => new Promise((res, rej) => py.FS.syncfs(populate, e => (e ? rej(e) : res())));

async function boot(base) {
  progress("Loading Python", 10);
  py = await loadPyodide();
  progress("Loading libraries", 35);
  await py.loadPackage(NATIVE, { messageCallback: () => {} });
  progress("Installing ORBIT", 65);
  const { wheels } = await (await fetch(`${base}demo-files/manifest.json`, { cache: "no-cache" })).json();
  await py.pyimport("micropip").install(wheels.map(w => `${base}demo-files/${w}`), { deps: false });

  // Keep the demo database between page reloads (same browser, same day).
  py.FS.mkdirTree("/data");
  py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
  await syncfs(true);
  const today = new Date().toISOString().slice(0, 10);
  const stamp = "/data/.day";
  const old = py.FS.analyzePath(stamp).exists ? py.FS.readFile(stamp, { encoding: "utf8" }) : "";
  if (old !== today) {  // fresh sample mailbox each day so dates stay current
    for (const f of py.FS.readdir("/data")) if (f !== "." && f !== "..") py.FS.unlink(`/data/${f}`);
    py.FS.writeFile(stamp, today);
  }

  progress("Starting server", 85);
  const zip = await (await fetch(`${base}demo-files/orbit.zip`, { cache: "no-cache" })).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/orbit_src" });
  py.runPython("import os, sys\nos.environ['ORBIT_DATA_DIR'] = '/data'\nsys.path.insert(0, '/orbit_src')");
  app = py.pyimport("orbit_web");
  await app.startup();
  await syncfs(false);
  progress("Ready", 100);
}

async function handle({ id, method, path, headers, body }) {
  let status = 500, hdrs = [], out = new Uint8Array();
  try {
    const r = await app.handle(method, path, py.toPy(headers), body);
    const [s, h, b] = r.toJs({ create_proxies: false });
    r.destroy();
    status = s; hdrs = h; out = b instanceof Uint8Array ? b : new Uint8Array(b);
    if (method !== "GET") await syncfs(false);
  } catch (e) {
    out = new TextEncoder().encode(JSON.stringify({ detail: `Demo server error: ${String(e.message || e).slice(-300)}` }));
    hdrs = [["content-type", "application/json"]];
  }
  postMessage({ type: "res", id, status, headers: hdrs, body: out.buffer }, [out.buffer]);
}

onmessage = ({ data }) => {
  if (data.type === "boot") {
    ready = boot(data.base).then(
      () => postMessage({ type: "ready" }),
      e => postMessage({ type: "boot-error", message: String(e.message || e).slice(-300) }),
    );
  } else if (data.type === "req") {
    // One request at a time, like the desktop server's write lock.
    chain = chain.then(() => ready).then(() => handle(data));
  }
};
