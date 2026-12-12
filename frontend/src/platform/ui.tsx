import type { ReactNode } from "react";

export function Panel({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rp-panel ${className}`}>
      {(title || actions) && (
        <header className="rp-panel-head">
          <div>
            {title && <h2>{title}</h2>}
            {subtitle && <p>{subtitle}</p>}
          </div>
          {actions && <div className="rp-panel-actions">{actions}</div>}
        </header>
      )}
      <div className="rp-panel-body">{children}</div>
    </section>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rp-stat">
      <span className="rp-stat-label">{label}</span>
      <span className="rp-stat-value">{value}</span>
      {hint && <span className="rp-stat-hint">{hint}</span>}
    </div>
  );
}

export function Badge({ tone = "neutral", children }: { tone?: string; children: ReactNode }) {
  return <span className={`rp-badge rp-badge-${tone}`}>{children}</span>;
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="rp-empty">
      <strong>{title}</strong>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof Error ? error.message : String(error);
  return (
    <div className="rp-error" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="rp-button rp-button-small" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="rp-loading" role="status">
      <span className="rp-spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function Tabs({
  tabs,
  active,
  onChange,
}: {
  tabs: Array<{ id: string; label: string; count?: number }>;
  active: string;
  onChange: (id: string) => void;
}) {
  return (
    <div className="rp-tabs" role="tablist">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          type="button"
          role="tab"
          aria-selected={active === tab.id}
          className={`rp-tab ${active === tab.id ? "is-active" : ""}`}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
          {typeof tab.count === "number" && <span className="rp-tab-count">{tab.count}</span>}
        </button>
      ))}
    </div>
  );
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="rp-field">
      <span className="rp-field-label">{label}</span>
      {children}
      {hint && <span className="rp-field-hint">{hint}</span>}
    </label>
  );
}

export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div className="rp-modal-backdrop" role="presentation" onClick={onClose}>
      <div
        className={`rp-modal ${wide ? "rp-modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(event) => event.stopPropagation()}
      >
        <header>
          <h2>{title}</h2>
          <button type="button" className="rp-icon-button" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>
        <div className="rp-modal-body">{children}</div>
      </div>
    </div>
  );
}

export function statusTone(status: string): string {
  if (["completed", "supported", "ready", "include", "published", "succeeded"].includes(status)) {
    return "success";
  }
  if (["failed", "contradicted", "exclude", "error", "rejected"].includes(status)) return "danger";
  if (["running", "queued", "pending", "processing", "extracting", "embedding"].includes(status)) {
    return "warn";
  }
  return "neutral";
}