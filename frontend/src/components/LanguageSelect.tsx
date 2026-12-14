import { LANGUAGES, LANGUAGE_NAMES, normalizeLanguage, setLanguage, useTranslation } from "../i18n.ts";
import "./LanguageSelect.css";

/**
 * Interface language picker. A native select, so keyboard, screen-reader and
 * touch behaviour come from the platform; each option is named in its own
 * language so a reader can find theirs without reading the current one.
 */
export default function LanguageSelect() {
  const { t, requested } = useTranslation();
  return (
    <select
      className="ghost-button language-select"
      value={requested}
      aria-label={t("language.label")}
      onChange={(event) => {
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
  );
}
