import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { api, clearToken, formatDate, getToken, patch, post } from "../api";
import { useWorkspace } from "../context";
import type { Page } from "../types";
import { ErrorBox, Field, Loading, Panel } from "../ui";
import { LANGUAGES, LANGUAGE_NAMES, normalizeLanguage, setLanguage, useTranslation } from "../../i18n.ts";

type Row = Record<string, any>;

export default function Settings() {
  const { user, logout } = useWorkspace();
  const { t, requested } = useTranslation();
  const [displayName, setDisplayName] = useState(user.profile?.display_name || user.display_name);
  const [institution, setInstitution] = useState(user.profile?.institution || "");
  const [academicField, setAcademicField] = useState(user.profile?.academic_field || "");
  const [orcid, setOrcid] = useState(user.profile?.orcid_id || "");
  const [interests, setInterests] = useState((user.profile?.research_interests || []).join(", "));
  const [publicProfile, setPublicProfile] = useState(user.profile?.public_visibility || false);
  const [theme, setTheme] = useState(user.preferences?.theme || "system");
  const [citationStyle, setCitationStyle] = useState(user.preferences?.citation_style || "apa");
  // Starts from the saved preference, else the language the site is shown in.
  const [language, setLanguageChoice] = useState<string>(
    normalizeLanguage(user.preferences?.preferred_language) ?? requested,
  );
  const [llmConsent, setLlmConsent] = useState(
    Boolean(user.preferences?.default_research_settings?.external_llm_consent),
  );
  const [token, setToken] = useState("");
  const [organizations, setOrganizations] = useState<Row[]>([]);
  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ token: string | null }>("/api/v1/auth/token/")
      .then((data) => setToken(data.token || ""))
      .catch(setError);
    api<Page<Row>>("/api/v1/organizations/")
      .then((page) => setOrganizations(page.results))
      .catch(setError);
  }, []);

  const saveProfile = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setMessage("");
    try {
      await patch("/api/v1/auth/me/", {
        display_name: displayName,
        institution,
        academic_field: academicField,
        orcid_id: orcid,
        research_interests: interests.split(",").map((item) => item.trim()).filter(Boolean),
        public_visibility: publicProfile,
        theme,
        citation_style: citationStyle,
        preferred_language: language,
        default_research_settings: {
          ...(user.preferences?.default_research_settings || {}),
          external_llm_consent: llmConsent,
        },
      });
      setMessage("Profile and preferences saved.");
    } catch (caught) {
      setError(caught);
    } finally {
      setBusy(false);
    }
  };

  const rotateToken = async () => {
    setError(null);
    try {
      const result = await post<{ token: string }>("/api/v1/auth/token/", {});
      setToken(result.token);
      window.localStorage.setItem("recommendica.api_token", result.token);
      setMessage("API token rotated. Older sessions are revoked.");
    } catch (caught) {
      setError(caught);
    }
  };

  const exportData = async () => {
    try {
      const current = getToken();
      const response = await fetch("/api/v1/auth/data-export/", {
        headers: current ? { Authorization: `Token ${current}` } : {},
      });
      if (!response.ok) throw new Error("Export failed.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "recommendica-export.json";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught);
    }
  };

  const deleteAccount = async () => {
    const password = window.prompt("Enter your password to confirm account deletion:");
    if (!password) return;
    const confirm = window.prompt('Type DELETE to confirm. Shared projects transfer to another editor; solo projects and their files are removed.');
    if (confirm !== "DELETE") return;
    try {
      await post("/api/v1/auth/delete-account/", { password, confirm: "DELETE" });
      clearToken();
      window.location.hash = "#workspace";
      window.location.reload();
    } catch (caught) {
      setError(caught);
    }
  };

  return (
    <div className="rp-stack">
      <header className="rp-page-head">
        <div>
          <span className="rp-eyebrow">Administration</span>
          <h1>Settings</h1>
          <p>Research identity, preferences, API access, organisations and data controls.</p>
        </div>
      </header>

      {error !== null && <ErrorBox error={error} />}
      {message && <div className="rp-notice">{message}</div>}

      <Panel title="Research identity">
        <form className="rp-form rp-form-grid" onSubmit={saveProfile}>
          <Field label="Display name">
            <input value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
          </Field>
          <Field label="Institution">
            <input value={institution} onChange={(event) => setInstitution(event.target.value)} />
          </Field>
          <Field label="Academic field">
            <input value={academicField} onChange={(event) => setAcademicField(event.target.value)} />
          </Field>
          <Field label="ORCID iD" hint="Optional. An ORCID is an identifier, not proof of ownership of every linked record.">
            <input value={orcid} onChange={(event) => setOrcid(event.target.value)} placeholder="0000-0000-0000-0000" />
          </Field>
          <Field label="Research interests" hint="Comma separated.">
            <input value={interests} onChange={(event) => setInterests(event.target.value)} />
          </Field>
          <label className="rp-check">
            <input
              type="checkbox"
              checked={publicProfile}
              onChange={(event) => setPublicProfile(event.target.checked)}
            />
            Public research profile
          </label>
          <label className="rp-check">
            <input
              type="checkbox"
              checked={llmConsent}
              onChange={(event) => setLlmConsent(event.target.checked)}
            />
            Allow optional external LLM polish of research-run excerpts
          </label>
          <Field label={t("settings.preferred_language")}>
            <select
              value={language}
              onChange={(event) => {
                setLanguageChoice(event.target.value);
                // Shown at once, as the site's own picker does; saving stores
                // it on the account. Not applied on save: the backend default
                // is "en", which would undo a choice made on the site.
                const next = normalizeLanguage(event.target.value);
                if (next) setLanguage(next);
              }}
            >
              {LANGUAGES.map((code) => (
                <option key={code} value={code} lang={code}>
                  {LANGUAGE_NAMES[code]}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Interface theme preference">
            <select value={theme} onChange={(event) => setTheme(event.target.value)}>
              <option value="system">System</option>
              <option value="light">Light</option>
              <option value="dark">Dark</option>
            </select>
          </Field>
          <Field label="Default citation style">
            <select value={citationStyle} onChange={(event) => setCitationStyle(event.target.value)}>
              <option value="apa">APA</option>
              <option value="ieee">IEEE</option>
              <option value="acm">ACM</option>
              <option value="chicago">Chicago</option>
              <option value="bibtex">BibTeX</option>
            </select>
          </Field>
          <button type="submit" className="rp-button rp-button-primary" disabled={busy}>
            {busy ? "Saving…" : "Save changes"}
          </button>
        </form>
      </Panel>

      <Panel title="API access" subtitle="Use this token for the desktop app and scripted clients.">
        {token ? (
          <div className="rp-token">
            <code>{token}</code>
            <button type="button" className="rp-button rp-button-small" onClick={() => void rotateToken()}>
              Rotate token
            </button>
          </div>
        ) : (
          <Loading label="Loading token…" />
        )}
        <p className="rp-muted">Treat the token like a password. Rotating it signs out other API clients.</p>
      </Panel>

      <Panel title="Organisations">
        <form
          className="rp-inline-form"
          onSubmit={async (event) => {
            event.preventDefault();
            try {
              await post("/api/v1/organizations/", { name: orgName, slug: orgSlug });
              setOrgName("");
              setOrgSlug("");
              const page = await api<Page<Row>>("/api/v1/organizations/");
              setOrganizations(page.results);
            } catch (caught) {
              setError(caught);
            }
          }}
        >
          <input value={orgName} onChange={(event) => setOrgName(event.target.value)} placeholder="Organisation name" required />
          <input value={orgSlug} onChange={(event) => setOrgSlug(event.target.value)} placeholder="slug" required />
          <button type="submit" className="rp-button">
            Create organisation
          </button>
        </form>
        <ul className="rp-list">
          {organizations.map((organization) => (
            <li key={String(organization.id)}>
              <div>
                <strong>{String(organization.name)}</strong>
                <small>role: {String(organization.role || "member")}</small>
              </div>
            </li>
          ))}
        </ul>
        <p className="rp-muted">
          Organisation administrators cannot read private personal projects. Shared organisation
          projects are read-only unless a project role grants more.
        </p>
      </Panel>

      <Panel title="Data and account">
        <div className="rp-actions">
          <button type="button" className="rp-button" onClick={() => void exportData()}>
            Export my data (JSON)
          </button>
          <button type="button" className="rp-button" onClick={() => void logout()}>
            Log out
          </button>
          <button type="button" className="rp-button rp-button-danger" onClick={() => void deleteAccount()}>
            Delete account
          </button>
        </div>
        <p className="rp-muted">
          Account deletion transfers shared projects to another active editor. Solo projects,
          private files, annotations and library records are removed. Audit rows retain no personal
          payload. Signed up {formatDate(new Date(user.id ? Date.now() : Date.now()).toISOString())}.
        </p>
      </Panel>
    </div>
  );
}