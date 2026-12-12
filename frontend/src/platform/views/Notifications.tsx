import { useEffect, useState } from "react";
import { api, formatDateTime, post } from "../api";
import type { NotificationRecord, Page } from "../types";
import { EmptyState, ErrorBox, Panel } from "../ui";

export default function Notifications() {
  const [items, setItems] = useState<NotificationRecord[]>([]);
  const [error, setError] = useState<unknown>(null);
  const [unread, setUnread] = useState(0);

  const load = () => {
    api<Page<NotificationRecord>>("/api/v1/notifications/")
      .then((page) => {
        setItems(page.results);
        setUnread(page.results.filter((item) => !item.read_at).length);
      })
      .catch(setError);
  };
  useEffect(load, []);

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Workspace</span>
          <h1>Notifications</h1>
          <p>Saved-search alerts, collaboration events and assignments.</p>
        </div>
        <button
          type="button"
          className="rp-button"
          onClick={async () => {
            await post("/api/v1/notifications/read/", {});
            load();
          }}
        >
          Mark all read
        </button>
      </header>
      {error !== null && <ErrorBox error={error} onRetry={load} />}
      <Panel title={`Inbox (${unread} unread)`}>
        {items.length === 0 ? (
          <EmptyState title="No notifications">Alerts and collaboration events will appear here.</EmptyState>
        ) : (
          <ul className="rp-list">
            {items.map((notification) => (
              <li key={notification.id} className={notification.read_at ? "" : "rp-unread"}>
                <div>
                  <strong>{notification.title}</strong>
                  <small>
                    {notification.kind.replaceAll("_", " ")} ·{" "}
                    {formatDateTime(notification.created_at)}
                  </small>
                  {notification.body && <p className="rp-muted">{notification.body}</p>}
                </div>
                {!notification.read_at && (
                  <button
                    type="button"
                    className="rp-button rp-button-small"
                    onClick={async () => {
                      await post(`/api/v1/notifications/${notification.id}/read/`, {});
                      load();
                    }}
                  >
                    Mark read
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}