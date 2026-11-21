import { lazy, Suspense } from "react";
import { BrowserRouter, HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, ToastProvider, useAuth } from "./lib";
import { Loading } from "./ui";
import Shell from "./Shell";
import { ChangePassword, Login } from "./pages/Login";
import Dashboard from "./pages/Dashboard";

// GitHub Pages has no server to send deep links to index.html, so the demo uses #/ URLs.
const Router = import.meta.env.VITE_WEB_DEMO ? HashRouter : BrowserRouter;

const Inbox = lazy(() => import("./pages/Inbox"));
const Meetings = lazy(() => import("./pages/Meetings"));
const Tasks = lazy(() => import("./pages/Tasks"));
const Inputs = lazy(() => import("./pages/Inputs"));
const Calendar = lazy(() => import("./pages/Calendar"));
const AlertsPage = lazy(() => import("./pages/Alerts").then(m => ({ default: m.Alerts })));
const OutboxPage = lazy(() => import("./pages/Alerts").then(m => ({ default: m.Outbox })));
const Analytics = lazy(() => import("./pages/Analytics"));
const Settings = lazy(() => import("./pages/Settings"));

function Gate() {
  const { user, can } = useAuth();
  if (user === undefined) return <Loading />;
  if (!user) return <Login />;
  if (user.must_change_password) return <ChangePassword />;
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Shell />}>
          <Route index element={<Dashboard />} />
          <Route path="inbox" element={<Inbox />} />
          <Route path="meetings" element={<Meetings />} />
          <Route path="tasks" element={<Tasks />} />
          <Route path="inputs" element={<Inputs />} />
          <Route path="calendar" element={<Calendar />} />
          <Route path="alerts" element={<AlertsPage />} />
          <Route path="outbox" element={<OutboxPage />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="settings" element={can("manager") ? <Settings /> : <Navigate to="/" replace />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <Router future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <ToastProvider>
        <AuthProvider><Gate /></AuthProvider>
      </ToastProvider>
    </Router>
  );
}
