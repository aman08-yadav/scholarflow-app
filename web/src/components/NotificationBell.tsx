import { useEffect, useRef, useState } from "react";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  type Notification,
} from "../lib/api";

export default function NotificationBell({ onOpenApplication }: { onOpenApplication?: () => void }) {
  const [items, setItems] = useState<Notification[]>([]);
  const [unread, setUnread] = useState(0);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  async function load() {
    try {
      const data = await fetchNotifications();
      setItems(data.notifications);
      setUnread(data.unread);
      setError(null);
    } catch (cause) {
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
    if (!open) return;
    function close(event: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  async function openPanel() {
    setOpen((current) => !current);
    await load();
  }

  async function readOne(item: Notification) {
    if (!item.read) {
      try {
        await markNotificationRead(item.id);
      } catch {
        // The list still shows the item; the badge corrects itself on the next poll.
      }
      void load();
    }
    onOpenApplication?.();
    setOpen(false);
  }

  return (
    <div className="relative" ref={boxRef}>
      <button
        type="button"
        data-testid="notification-bell"
        className="relative rounded border border-rule bg-paper-raised px-3 py-1.5 text-sm"
        onClick={() => void openPanel()}
      >
        Notifications
        <span
          data-testid="notification-count"
          className={`ml-2 inline-flex min-w-5 justify-center rounded-full px-1.5 text-xs ${
            unread > 0 ? "bg-vermilion text-paper-raised" : "bg-paper text-ink-faint"
          }`}
        >
          {unread}
        </span>
      </button>

      {open && (
        <div className="absolute right-0 z-20 mt-2 w-80 rounded-xl border border-rule bg-paper-raised p-3 shadow-lg">
          <div className="flex items-center justify-between">
            <span className="text-xs uppercase tracking-wide text-ink-faint">Your notifications</span>
            {unread > 0 && (
              <button
                type="button"
                className="text-xs underline"
                onClick={() => void markAllNotificationsRead().then(load)}
              >
                mark all read
              </button>
            )}
          </div>
          {error && <p className="mt-2 text-xs text-vermilion">{error}</p>}
          {items.length === 0 && <p className="mt-2 text-sm text-ink-soft">Nothing yet.</p>}
          <ul className="mt-2 max-h-80 divide-y divide-rule overflow-auto">
            {items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  data-testid="notification-item"
                  className="block w-full py-2 text-left"
                  onClick={() => void readOne(item)}
                >
                  <span className={`block text-sm ${item.read ? "text-ink-soft" : "font-medium"}`}>
                    {item.read ? "" : "● "}
                    {item.title}
                  </span>
                  <span className="mt-0.5 block text-xs text-ink-soft">{item.body}</span>
                  <span className="mt-0.5 block text-xs text-ink-faint">
                    {new Date(item.created_at * 1000).toLocaleString()}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
