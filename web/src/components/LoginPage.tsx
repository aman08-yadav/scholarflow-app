import { useState } from "react";
import { login, registerAccount, type Session } from "../lib/api";

export default function LoginPage({ onSession }: { onSession: (session: Session) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const session =
        mode === "login"
          ? await login(username, password)
          : await registerAccount(username, password, displayName);
      onSession(session);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "The sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-5 py-10">
      <header>
        <h1 className="font-display text-2xl tracking-tight">ScholarFlow</h1>
        <p className="mt-1 text-sm text-ink-soft">
          Two roles. An applicant sends the documents. An admin reads the application and decides.
        </p>
      </header>

      <form
        className="flex flex-col gap-3 rounded-xl border border-rule bg-paper-raised p-5"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <div className="flex overflow-hidden rounded border border-rule text-sm">
          <button
            type="button"
            data-testid="login-tab-login"
            className={`flex-1 px-3 py-2 ${mode === "login" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => setMode("login")}
          >
            Log in
          </button>
          <button
            type="button"
            data-testid="login-tab-register"
            className={`flex-1 px-3 py-2 ${mode === "register" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`}
            onClick={() => setMode("register")}
          >
            Create an applicant account
          </button>
        </div>

        <label className="flex flex-col gap-1 text-sm">
          <span className="text-xs uppercase tracking-wide text-ink-faint">Username</span>
          <input
            data-testid="login-username"
            className="rounded border border-rule bg-paper px-2 py-1.5"
            value={username}
            autoComplete="username"
            onChange={(event) => setUsername(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-xs uppercase tracking-wide text-ink-faint">Password</span>
          <input
            data-testid="login-password"
            type="password"
            className="rounded border border-rule bg-paper px-2 py-1.5"
            value={password}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {mode === "register" && (
          <label className="flex flex-col gap-1 text-sm">
            <span className="text-xs uppercase tracking-wide text-ink-faint">Your name</span>
            <input
              data-testid="login-display-name"
              className="rounded border border-rule bg-paper px-2 py-1.5"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
            />
          </label>
        )}

        <button
          type="submit"
          data-testid="login-submit"
          disabled={busy}
          className="rounded-md bg-ink px-4 py-2 text-sm font-medium text-paper-raised disabled:opacity-50"
        >
          {busy ? "Please wait…" : mode === "login" ? "Log in" : "Create account"}
        </button>

        {error && (
          <p role="alert" data-testid="login-error" className="text-sm text-vermilion">
            {error}
          </p>
        )}
      </form>

      <p className="text-xs text-ink-soft">
        Demo accounts: <span className="font-mono">admin / admin-demo-pass</span> for the admin role,{" "}
        <span className="font-mono">aman / aman-demo-pass</span> for the applicant role. Change these
        before real use: set <span className="font-mono">SF_ADMIN_PASSWORD</span> and{" "}
        <span className="font-mono">SF_DEMO_PASSWORD</span> before the first start.
      </p>
    </div>
  );
}
