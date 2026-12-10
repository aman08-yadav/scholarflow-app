import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useState } from "react";
import AdminPage from "./components/AdminPage";
import EligibilityPage from "./components/EligibilityPage";
import LoginPage from "./components/LoginPage";
import MyApplications from "./components/MyApplications";
import NotificationBell from "./components/NotificationBell";
import Workbench from "./components/Workbench";
import { logout, setAuthToken } from "./lib/api";
const STORAGE_KEY = "sf-session";
function readSession() {
    try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (!raw)
            return null;
        const parsed = JSON.parse(raw);
        if (parsed?.token && (parsed?.user?.role === "applicant" || parsed?.user?.role === "admin"))
            return parsed;
    }
    catch {
        // A broken stored value is treated as no session.
    }
    return null;
}
const stored = readSession();
if (stored)
    setAuthToken(stored.token);
const NAV = {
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
    const [session, setSession] = useState(stored);
    const [view, setView] = useState(stored?.user.role === "admin" ? "queue" : "apply");
    function startSession(next) {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
        setAuthToken(next.token);
        setSession(next);
        setView(next.user.role === "admin" ? "queue" : "apply");
    }
    async function endSession() {
        try {
            await logout();
        }
        catch {
            // The local session is cleared even if the service cannot be reached.
        }
        localStorage.removeItem(STORAGE_KEY);
        setAuthToken(null);
        setSession(null);
    }
    if (!session)
        return _jsx(LoginPage, { onSession: startSession });
    const role = session.user.role;
    return (_jsxs("div", { className: "mx-auto flex min-h-dvh max-w-6xl flex-col gap-6 px-5 py-8 sm:px-8", children: [_jsxs("header", { className: "flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-4", children: [_jsxs("div", { children: [_jsx("h1", { className: "font-display text-2xl tracking-tight", children: "ScholarFlow" }), _jsx("p", { className: "text-sm text-ink-soft", children: role === "admin"
                                    ? "Read applications and record the real decision."
                                    : "Send your documents and follow the decision." })] }), _jsxs("div", { className: "flex flex-wrap items-center gap-2", children: [_jsxs("span", { "data-testid": "session-user", className: "rounded-full border border-rule bg-paper-raised px-3 py-1 text-xs", children: [session.user.display_name, " \u00B7 ", role] }), _jsx(NotificationBell, {}), _jsx("button", { type: "button", "data-testid": "logout", className: "rounded border border-rule bg-paper-raised px-3 py-1.5 text-sm", onClick: () => void endSession(), children: "Log out" })] })] }), _jsx("nav", { className: "flex overflow-hidden self-start rounded border border-rule text-sm", children: NAV[role].map((item) => (_jsx("button", { type: "button", "data-testid": item.testId, className: `px-3 py-1.5 ${view === item.view ? "bg-ink text-paper-raised" : "bg-paper-raised"}`, onClick: () => setView(item.view), children: item.label }, item.view))) }), view === "apply" && _jsx(EligibilityPage, { showAdmin: false }), view === "applications" && _jsx(MyApplications, {}), view === "queue" && _jsx(AdminPage, {}), view === "workbench" && _jsx(Workbench, {}), _jsx("footer", { className: "mt-auto border-t border-rule pt-4 text-xs text-ink-soft", children: "A likely outcome is not a decision. An admin decides every application, with a reason. Reading a page is not proof that a document is authentic." })] }));
}
