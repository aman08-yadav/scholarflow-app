import { useState } from "react";
import AdminPage from "./components/AdminPage";
import EligibilityPage from "./components/EligibilityPage";
import LoginPage from "./components/LoginPage";
import MyApplications from "./components/MyApplications";
import NotificationBell from "./components/NotificationBell";
import Workbench from "./components/Workbench";
import { logout, setAuthToken, type Role, type Session } from "./lib/api";

const STORAGE_KEY = "sf-session";

function readSession(): Session | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Session;
    if (parsed?.token && (parsed?.user?.role === "applicant" || parsed?.user?.role === "admin")) return parsed;
  } catch {
    // A broken stored value is treated as no session.
  }
  return null;
}

const stored = readSession();
if (stored) setAuthToken(stored.token);

type View = "apply" | "applications" | "queue" | "workbench";

const NAV: Record<Role, { view: View; label: string; testId: string }[]> = {
  applicant: [
    { view: "apply", label: "Apply", testId: "nav-apply" },
    { view: "applications", label: "My applications", testId: "nav-applications" },
  ],
  admin: [
    { view: "queue", label: "Review queue", testId: "nav-queue" },
    { view: "workbench", label: "OCR workbench", testId: "nav-workbench" },
  ],
};

export default function App() {
  const [session, setSession] = useState<Session | null>(stored);
  const [view, setView] = useState<View>(stored?.user.role === "admin" ? "queue" : "apply");

  function startSession(next: Session) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    setAuthToken(next.token);
    setSession(next);
    setView(next.user.role === "admin" ? "queue" : "apply");
  }

  async function endSession() {
    try {
      await logout();
    } catch {
      // The local session is cleared even if the service cannot be reached.
    }
    localStorage.removeItem(STORAGE_KEY);
    setAuthToken(null);
    setSession(null);
  }

  if (!session) return <LoginPage onSession={startSession} />;

  const role = session.user.role;

  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col gap-6 px-5 py-8 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4">
        <div>
          <h1 className="font-display text-2xl tracking-tight">ScholarFlow</h1>
          <p className="text-sm text-ink-soft">
            {role === "admin"
              ? "Read applications and record the real decision."
              : "Send your documents and follow the decision."}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span
            data-testid="session-user"
            className="rounded-full border border-rule bg-paper-raised px-3 py-1 text-xs"
          >
            {session.user.display_name} · {role}
          </span>
          <NotificationBell />
          <button
            type="button"
            data-testid="logout"
            className="rounded border border-rule bg-paper-raised px-3 py-1.5 text-sm"
            onClick={() => void endSession()}
          >
            Log out
          </button>
        </div>
      </header>

      <nav className="flex overflow-hidden self-start rounded border border-rule text-sm">
        {NAV[role].map((item) => (
          <button
            key={item.view}
            type="button"
            data-testid={item.testId}
            className={`px-3 py-1.5 ${view === item.view ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => setView(item.view)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {view === "apply" && <EligibilityPage showAdmin={false} />}
      {view === "applications" && <MyApplications />}
      {view === "queue" && <AdminPage />}
      {view === "workbench" && <Workbench />}

      <footer className="mt-auto border-t border-rule pt-4 text-xs text-ink-soft">
        A likely outcome is not a decision. An admin decides every application, with a reason. Reading
        a page is not proof that a document is authentic.
      </footer>
    </div>
  );
}
