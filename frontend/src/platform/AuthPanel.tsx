import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { api, post, setToken } from "./api";
import { ErrorBox } from "./ui";

type Mode = "login" | "register" | "reset" | "reset-confirm";

export default function AuthPanel({ onAuthenticated }: { onAuthenticated: () => void }) {
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [institution, setInstitution] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const linkHandled = useRef(false);

  useEffect(() => {
    if (linkHandled.current) return;
    linkHandled.current = true;
    const hash = window.location.hash;
    const queryIndex = hash.indexOf("?");
    const params = new URLSearchParams(queryIndex >= 0 ? hash.slice(queryIndex + 1) : "");
    const token = params.get("token") || "";
    if (!token) {
      if (hash.includes("invitation")) {
        setNotice("Log in or create an account to accept the project invitation.");
      }
      return;
    }
    if (hash.includes("verify-email")) {
      post<{ message: string }>("/api/v1/auth/verify-email/", { token })
        .then((result) => {
          setNotice(result.message);
          setMode("login");
          window.location.hash = "#workspace";
        })
        .catch(setError);
    } else if (hash.includes("reset-password")) {
      setResetToken(token);
      setMode("reset-confirm");
    }
  }, []);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice("");
    try {
      if (mode === "reset") {
        const result = await post<{ message: string }>("/api/v1/auth/password-reset/", {
          email,
        });
        setNotice(result.message);
        return;
      }
      if (mode === "reset-confirm") {
        const result = await post<{ message: string }>("/api/v1/auth/password-reset/confirm/", {
          token: resetToken,
          password,
        });
        setNotice(result.message);
        setMode("login");
        setPassword("");
        window.location.hash = "#workspace";
        return;
      }
      if (mode === "register") {
        const result = await api<{
          token: string | null;
          email_verification_required: boolean;
          message: string;
        }>("/api/v1/auth/register/", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            display_name: displayName,
            institution,
          }),
        });
        if (result.token) {
          setToken(result.token);
          onAuthenticated();
        } else {
          setNotice(result.message);
          setMode("login");
        }
        return;
      }
      const result = await post<{ token: string }>("/api/v1/auth/login/", {
        email,
        password,
      });
      setToken(result.token);
      onAuthenticated();
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rp-auth-shell">
      <div className="rp-auth-aside">
        <a href="#home" className="rp-brand">
          <span className="rp-brand-mark">R</span>
          <span>Recommendica</span>
        </a>
        <h1>Your complete research workspace.</h1>
        <p>
          Discover literature, build an evidence library, run a systematic review, analyse data,
          write manuscripts and prepare publication — in one connected research project.
        </p>
        <ul>
          <li>Evidence-linked AI research runs with page-level citations</li>
          <li>Multi-provider discovery with preserved provenance</li>
          <li>Systematic review screening, extraction and PRISMA reporting</li>
          <li>Private projects, token authentication and audit trails</li>
        </ul>
        <a className="rp-text-link" href="#search">
          Continue to anonymous paper search →
        </a>
      </div>

      <div className="rp-auth-card">
        {mode !== "reset-confirm" && (
        <div className="rp-auth-tabs">
          <button
            type="button"
            className={mode === "login" ? "is-active" : ""}
            onClick={() => {
              setMode("login");
              setError(null);
            }}
          >
            Log in
          </button>
          <button
            type="button"
            className={mode === "register" ? "is-active" : ""}
            onClick={() => {
              setMode("register");
              setError(null);
            }}
          >
            Create account
          </button>
        </div>
        )}

        <form onSubmit={submit} className="rp-form">
          {mode === "register" && (
            <>
              <label className="rp-field">
                <span className="rp-field-label">Display name</span>
                <input
                  value={displayName}
                  onChange={(event) => setDisplayName(event.target.value)}
                  placeholder="Ada Lovelace"
                  autoComplete="name"
                />
              </label>
              <label className="rp-field">
                <span className="rp-field-label">Institution (optional)</span>
                <input
                  value={institution}
                  onChange={(event) => setInstitution(event.target.value)}
                  placeholder="University or laboratory"
                  autoComplete="organization"
                />
              </label>
            </>
          )}
          <label className="rp-field">
            <span className="rp-field-label">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="email"
              placeholder="you@university.edu"
            />
          </label>
          {mode !== "reset" && (
            <label className="rp-field">
              <span className="rp-field-label">Password</span>
              <input
                type="password"
                required
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                autoComplete={mode === "register" ? "new-password" : "current-password"}
                placeholder="At least 8 characters"
              />
            </label>
          )}

          {error !== null && <ErrorBox error={error} />}
          {notice && (
            <div className="rp-notice" role="status">
              {notice}
            </div>
          )}

          <button type="submit" className="rp-button rp-button-primary" disabled={busy}>
            {busy
              ? "Working…"
              : mode === "login"
                ? "Log in"
                : mode === "register"
                  ? "Create research account"
                  : mode === "reset-confirm"
                    ? "Set new password"
                    : "Send reset link"}
          </button>

          {mode === "reset-confirm" ? (
            <button type="button" className="rp-text-link" onClick={() => setMode("login")}>
              Back to log in
            </button>
          ) : mode === "login" ? (
            <button type="button" className="rp-text-link" onClick={() => setMode("reset")}>
              Forgot your password?
            </button>
          ) : mode === "reset" ? (
            <button type="button" className="rp-text-link" onClick={() => setMode("login")}>
              Back to log in
            </button>
          ) : null}
        </form>

        <p className="rp-auth-note">
          Private by default. Your projects are isolated; collaborators only see what you share.
        </p>
      </div>
    </div>
  );
}