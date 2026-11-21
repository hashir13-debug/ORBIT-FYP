import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

try { document.documentElement.dataset.theme = localStorage.getItem("orbit-theme") || "light"; } catch { /* ignore */ }

class Boundary extends React.Component {
  constructor(p) { super(p); this.state = { err: null }; }
  static getDerivedStateFromError(err) { return { err }; }
  render() {
    if (this.state.err) {
      return (
        <div style={{ padding: 40, fontFamily: "Segoe UI, sans-serif" }}>
          <h2>Something went wrong on this screen.</h2>
          <p style={{ color: "#5d6b82" }}>{String(this.state.err.message || this.state.err)}</p>
          <button onClick={() => location.reload()} style={{ padding: "8px 14px" }}>Reload</button>
        </div>
      );
    }
    return this.props.children;
  }
}

const root = createRoot(document.getElementById("root"));
if (import.meta.env.VITE_WEB_DEMO) {
  import("./webdemo").then(({ DemoBoot }) => root.render(<Boundary><DemoBoot><App /></DemoBoot></Boundary>));
} else {
  root.render(<Boundary><App /></Boundary>);
}
