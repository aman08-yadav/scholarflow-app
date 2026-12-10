import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useState } from "react";
import { login, registerAccount } from "../lib/api";
export default function LoginPage({ onSession }) {
    const [mode, setMode] = useState("login");
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [displayName, setDisplayName] = useState("");
    const [error, setError] = useState(null);
    const [busy, setBusy] = useState(false);
    async function submit() {
        setBusy(true);
        setError(null);
        try {
            const session = mode === "login"
                ? await login(username, password)
                : await registerAccount(username, password, displayName);
            onSession(session);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "The sign in failed.");
        }
        finally {
            setBusy(false);
        }
    }
    return (_jsxs("div", { className: "mx-auto flex min-h-dvh max-w-md flex-col justify-center gap-6 px-5 py-10", children: [_jsxs("header", { children: [_jsx("h1", { className: "font-display text-2xl tracking-tight", children: "ScholarFlow" }), _jsx("p", { className: "mt-1 text-sm text-ink-soft", children: "Two roles. An applicant sends the documents. An admin reads the application and decides." })] }), _jsxs("form", { className: "flex flex-col gap-3 rounded-xl border border-rule bg-paper-raised p-5", onSubmit: (event) => {
                    event.preventDefault();
                    void submit();
                }, children: [_jsxs("div", { className: "flex overflow-hidden rounded border border-rule text-sm", children: [_jsx("button", { type: "button", "data-testid": "login-tab-login", className: `flex-1 px-3 py-2 ${mode === "login" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => setMode("login"), children: "Log in" }), _jsx("button", { type: "button", "data-testid": "login-tab-register", className: `flex-1 px-3 py-2 ${mode === "register" ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => setMode("register"), children: "Create an applicant account" })] }), _jsxs("label", { className: "flex flex-col gap-1 text-sm", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Username" }), _jsx("input", { "data-testid": "login-username", className: "rounded border border-rule bg-paper px-2 py-1.5", value: username, autoComplete: "username", onChange: (event) => setUsername(event.target.value) })] }), _jsxs("label", { className: "flex flex-col gap-1 text-sm", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Password" }), _jsx("input", { "data-testid": "login-password", type: "password", className: "rounded border border-rule bg-paper px-2 py-1.5", value: password, autoComplete: mode === "login" ? "current-password" : "new-password", onChange: (event) => setPassword(event.target.value) })] }), mode === "register" && (_jsxs("label", { className: "flex flex-col gap-1 text-sm", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Your name" }), _jsx("input", { "data-testid": "login-display-name", className: "rounded border border-rule bg-paper px-2 py-1.5", value: displayName, onChange: (event) => setDisplayName(event.target.value) })] })), _jsx("button", { type: "submit", "data-testid": "login-submit", disabled: busy, className: "rounded-md bg-ink px-4 py-2 text-sm font-medium text-paper-raised disabled:opacity-50", children: busy ? "Please wait…" : mode === "login" ? "Log in" : "Create account" }), error && (_jsx("p", { role: "alert", "data-testid": "login-error", className: "text-sm text-vermilion", children: error }))] }), _jsxs("p", { className: "text-xs text-ink-soft", children: ["Demo accounts: ", _jsx("span", { className: "font-mono", children: "admin / admin-demo-pass" }), " for the admin role,", " ", _jsx("span", { className: "font-mono", children: "aman / aman-demo-pass" }), " for the applicant role. Change these before real use: set ", _jsx("span", { className: "font-mono", children: "SF_ADMIN_PASSWORD" }), " and", " ", _jsx("span", { className: "font-mono", children: "SF_DEMO_PASSWORD" }), " before the first start."] })] }));
}
