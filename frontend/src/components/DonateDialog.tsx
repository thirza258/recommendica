import { FormEvent, useEffect, useRef, useState } from "react";
import { initializePaddle, type Paddle } from "@paddle/paddle-js";
import { DonationCheckout, DonationSettings } from "../interface";
import { CrossIcon, HeartIcon, SpinnerIcon } from "./Icons";
import { LANGUAGE_TAGS, useTranslation } from "../i18n.ts";

/**
 * Paddle.js is a CDN-loaded singleton, so the instance is memoised at module
 * scope: initialising twice loads the script twice and the second overlay can
 * open against a stale environment.  The token is part of the key so a config
 * change (sandbox → live) still re-initialises.
 */
let paddleInstance: Promise<Paddle | undefined> | null = null;
let paddleKey = "";

/**
 * The event callback belongs to the *instance*, not to a render, so the live
 * handler is kept here and swapped by the mounted dialog. Without this a
 * remount would silently keep talking to the first dialog's state setters.
 */
let checkoutEventHandler: ((eventName: string) => void) | null = null;

function loadPaddle(settings: {
  client_token: string;
  environment: "sandbox" | "production";
}) {
  const key = `${settings.environment}:${settings.client_token}`;
  if (!paddleInstance || paddleKey !== key) {
    paddleKey = key;
    paddleInstance = initializePaddle({
      token: settings.client_token,
      environment: settings.environment,
      eventCallback: (event) => checkoutEventHandler?.(String(event.name ?? "")),
    });
  }
  return paddleInstance;
}

/** Pull a readable message out of a DRF error body. */
function errorMessage(payload: unknown, fallback: string): string {
  if (payload && typeof payload === "object") {
    const body = payload as Record<string, unknown>;
    if (typeof body.error === "string") return body.error;
    // Field errors arrive as { amount: ["The minimum donation is 1."] }.
    for (const value of Object.values(body)) {
      if (typeof value === "string") return value;
      if (Array.isArray(value) && typeof value[0] === "string") return value[0];
    }
  }
  return fallback;
}

type Phase = "form" | "submitting" | "thanks";

interface DonateDialogProps {
  settings: DonationSettings;
  onClose: () => void;
}

/**
 * Pay-what-you-want donation dialog.
 *
 * The amount is never charged from here: the server creates the Paddle
 * transaction and this only opens the overlay for it, so the browser cannot
 * name its own price.  Paddle collects the email, address and payment details
 * — this form deliberately asks for none of them.
 */
function DonateDialog({ settings, onClose }: DonateDialogProps) {
  const { t, language } = useTranslation();
  const [amount, setAmount] = useState(settings.presets[0] ?? "5");
  const [currency, setCurrency] = useState(settings.currency);
  const [message, setMessage] = useState("");
  const [phase, setPhase] = useState<Phase>("form");
  const [error, setError] = useState("");

  const amountRef = useRef<HTMLInputElement>(null);
  // Focus came from a button that stays mounted behind the dialog; returning
  // focus there on close is what keeps keyboard navigation from restarting.
  const openerRef = useRef<Element | null>(null);

  useEffect(() => {
    openerRef.current = document.activeElement;
    amountRef.current?.focus();
    amountRef.current?.select();
    return () => {
      (openerRef.current as HTMLElement | null)?.focus?.();
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  // The overlay reports its own outcome; the webhook is what actually records
  // the donation, so this only drives what the visitor sees.
  useEffect(() => {
    checkoutEventHandler = (eventName: string) => {
      if (eventName === "checkout.completed") setPhase("thanks");
      if (eventName === "checkout.closed") setPhase("form");
    };
    return () => {
      checkoutEventHandler = null;
    };
  }, []);

  const min = Number(settings.min_amount);
  const max = Number(settings.max_amount);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError("");

    const parsed = Number(amount);
    if (!Number.isFinite(parsed) || parsed <= 0) {
      setError(t("donate.error_enter_amount"));
      return;
    }
    if (parsed < min || parsed > max) {
      setError(t("donate.error_range", { min, max, currency }));
      return;
    }

    setPhase("submitting");
    try {
      const response = await fetch("/api/v1/donate/checkout/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ amount, currency, message: message.trim() }),
      });

      const payload = await response.json().catch(() => null);
      if (!response.ok) {
        throw new Error(
          errorMessage(payload, t("donate.error_checkout_status", { status: response.status }))
        );
      }

      const checkout = payload as DonationCheckout;
      const paddle = await loadPaddle(checkout);
      if (paddle) {
        paddle.Checkout.open({ transactionId: checkout.transaction_id });
        setPhase("form");
        return;
      }

      // Paddle.js could not load — a hosted link is the only remaining route,
      // and Paddle only fills it in for accounts that have one configured.
      if (checkout.checkout_url) {
        window.open(checkout.checkout_url, "_blank", "noopener,noreferrer");
        setPhase("form");
        return;
      }
      throw new Error(t("donate.error_window"));
    } catch (err) {
      setPhase("form");
      setError(err instanceof Error ? err.message : t("donate.error_checkout"));
    }
  };

  return (
    <div
      className="donate-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="donate-dialog"
        // Translated even over English-only views, so it names its own language.
        lang={LANGUAGE_TAGS[language]}
        role="dialog"
        aria-modal="true"
        aria-labelledby="donate-title"
      >
        <button
          type="button"
          className="donate-close"
          onClick={onClose}
          aria-label={t("donate.close_label")}
        >
          <CrossIcon size={18} />
        </button>

        {phase === "thanks" ? (
          <div className="donate-thanks">
            <HeartIcon size={32} className="donate-thanks-icon" />
            <h2 id="donate-title" className="donate-title">
              {t("donate.thanks.title")}
            </h2>
            <p className="donate-lede">{t("donate.thanks.lede")}</p>
            <button type="button" className="primary-button" onClick={onClose}>
              {t("donate.thanks.back")}
            </button>
          </div>
        ) : (
          <form onSubmit={submit}>
            <h2 id="donate-title" className="donate-title">
              <HeartIcon size={20} />
              <span>{t("donate.title")}</span>
            </h2>
            <p className="donate-lede">{t("donate.lede")}</p>

            <fieldset className="donate-amounts" disabled={phase === "submitting"}>
              <legend className="donate-label">{t("donate.amount_label")}</legend>
              {settings.presets.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  className={`donate-preset${amount === preset ? " is-selected" : ""}`}
                  onClick={() => setAmount(preset)}
                  aria-pressed={amount === preset}
                >
                  {preset} {currency}
                </button>
              ))}
            </fieldset>

            <div className="donate-row">
              <div className="donate-field">
                <label className="donate-label" htmlFor="donate-amount">
                  {t("donate.own_amount")}
                </label>
                <input
                  id="donate-amount"
                  ref={amountRef}
                  className="donate-input"
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                  disabled={phase === "submitting"}
                  aria-describedby="donate-bounds"
                />
                <p className="donate-hint" id="donate-bounds">
                  {t("donate.range_text", {
                    min: settings.min_amount,
                    max: settings.max_amount,
                    currency,
                  })}
                </p>
              </div>

              {settings.currencies.length > 1 && (
                <div className="donate-field donate-field-currency">
                  <label className="donate-label" htmlFor="donate-currency">
                    {t("donate.currency_label")}
                  </label>
                  <select
                    id="donate-currency"
                    className="donate-input"
                    value={currency}
                    onChange={(event) => setCurrency(event.target.value)}
                    disabled={phase === "submitting"}
                  >
                    {settings.currencies.map((code) => (
                      <option key={code} value={code}>
                        {code}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>

            <div className="donate-field">
              <label className="donate-label" htmlFor="donate-message">
                {t("donate.note_label")}
              </label>
              <input
                id="donate-message"
                className="donate-input"
                type="text"
                maxLength={280}
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder={t("donate.note_placeholder")}
                disabled={phase === "submitting"}
              />
            </div>

            {error && (
              <p className="donate-error" role="alert">
                {error}
              </p>
            )}

            <div className="donate-actions">
              <button
                type="submit"
                className="primary-button"
                disabled={phase === "submitting"}
              >
                {phase === "submitting" && (
                  <SpinnerIcon size={16} className="button-spinner" />
                )}
                <span>
                  {phase === "submitting" ? t("donate.opening_checkout") : t("donate.continue_payment")}
                </span>
              </button>
              <button type="button" className="ghost-button" onClick={onClose}>
                {t("donate.not_now")}
              </button>
            </div>

            <p className="donate-foot">
              {t("donate.footnote")}
              {settings.environment === "sandbox" && ` ${t("donate.sandbox_note")}`}
            </p>
          </form>
        )}
      </div>
    </div>
  );
}

export default DonateDialog;
