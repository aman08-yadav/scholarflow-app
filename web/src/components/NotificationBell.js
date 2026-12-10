import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useRef, useState } from "react";
import { fetchNotifications, markAllNotificationsRead, markNotificationRead, } from "../lib/api";
export default function NotificationBell({ onOpenApplication }) {
    const [items, setItems] = useState([]);
    const [unread, setUnread] = useState(0);
    const [open, setOpen] = useState(false);
    const [error, setError] = useState(null);
    const boxRef = useRef(null);
    async function load() {
        try {
            const data = await fetchNotifications();
            setItems(data.notifications);
            setUnread(data.unread);
            setError(null);
        }
        catch (cause) {
            setError(cause instanceof Error ? cause.message : "notifications could not be read");
        }
    }
    useEffect(() => {
        void load();
        // A short poll keeps the badge honest without a message service.
        const timer = window.setInterval(() => void load(), 15_000);
        return () => window.clearInterval(timer);
    }, []);
    useEffect(() => {
        if (!open)
            return;
        function close(event) {
            if (boxRef.current && !boxRef.current.contains(event.target))
                setOpen(false);
        }
        document.addEventListener("mousedown", close);
        return () => document.removeEventListener("mousedown", close);
    }, [open]);
    async function openPanel() {
        setOpen((current) => !current);
        await load();
    }
    async function readOne(item) {
        if (!item.read) {
            try {
                await markNotificationRead(item.id);
            }
            catch {
                // The list still shows the item; the badge corrects itself on the next poll.
            }
            void load();
        }
        onOpenApplication?.();
        setOpen(false);
    }
    return (_jsxs("div", { className: "relative", ref: boxRef, children: [_jsxs("button", { type: "button", "data-testid": "notification-bell", className: "relative rounded border border-rule bg-paper-raised px-3 py-1.5 text-sm", onClick: () => void openPanel(), children: ["Notifications", _jsx("span", { "data-testid": "notification-count", className: `ml-2 inline-flex min-w-5 justify-center rounded-full px-1.5 text-xs ${unread > 0 ? "bg-vermilion text-paper-raised" : "bg-paper text-ink-faint"}`, children: unread })] }), open && (_jsxs("div", { className: "absolute right-0 z-20 mt-2 w-80 rounded-xl border border-rule bg-paper-raised p-3 shadow-lg", children: [_jsxs("div", { className: "flex items-center justify-between", children: [_jsx("span", { className: "text-xs uppercase tracking-wide text-ink-faint", children: "Your notifications" }), unread > 0 && (_jsx("button", { type: "button", className: "text-xs underline", onClick: () => void markAllNotificationsRead().then(load), children: "mark all read" }))] }), error && _jsx("p", { className: "mt-2 text-xs text-vermilion", children: error }), items.length === 0 && _jsx("p", { className: "mt-2 text-sm text-ink-soft", children: "Nothing yet." }), _jsx("ul", { className: "mt-2 max-h-80 divide-y divide-rule overflow-auto", children: items.map((item) => (_jsx("li", { children: _jsxs("button", { type: "button", "data-testid": "notification-item", className: "block w-full py-2 text-left", onClick: () => void readOne(item), children: [_jsxs("span", { className: `block text-sm ${item.read ? "text-ink-soft" : "font-medium"}`, children: [item.read ? "" : "● ", item.title] }), _jsx("span", { className: "mt-0.5 block text-xs text-ink-soft", children: item.body }), _jsx("span", { className: "mt-0.5 block text-xs text-ink-faint", children: new Date(item.created_at * 1000).toLocaleString() })] }) }, item.id))) })] }))] }));
}
