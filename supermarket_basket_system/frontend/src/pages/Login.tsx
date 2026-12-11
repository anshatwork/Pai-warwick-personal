import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import type { AuthConfig } from "../api/types";
import { useAuth } from "../auth";
import { href } from "../router";
import "../styles/account.css";

/** Minimal typing for Google Identity Services, loaded from Google's script tag. */
type GoogleId = {
  accounts: {
    id: {
      initialize: (opts: { client_id: string; callback: (r: { credential: string }) => void }) => void;
      renderButton: (el: HTMLElement, opts: Record<string, string | number>) => void;
    };
  };
};
declare global {
  interface Window {
    google?: GoogleId;
  }
}

function loadGoogleScript(): Promise<GoogleId> {
  if (window.google) return Promise.resolve(window.google);
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.onload = () => (window.google ? resolve(window.google) : reject(new Error("Google sign-in did not load")));
    script.onerror = () => reject(new Error("Google sign-in could not be loaded"));
    document.head.appendChild(script);
  });
}

export default function Login() {
  const { signIn } = useAuth();
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const googleButton = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.authConfig().then(setConfig, () => setConfig({ email_code: true, google_client_id: null }));
  }, []);

  useEffect(() => {
    const clientId = config?.google_client_id;
    if (!clientId || !googleButton.current) return;
    loadGoogleScript().then(
      (google) => {
        google.accounts.id.initialize({
          client_id: clientId,
          callback: ({ credential }) => {
            setError(null);
            api.google(credential).then(signIn, (e: Error) => setError(e.message));
          },
        });
        if (googleButton.current) {
          google.accounts.id.renderButton(googleButton.current, { theme: "outline", size: "large", width: 320 });
        }
      },
      (e: Error) => setError(e.message),
    );
  }, [config, signIn]);

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (e) {
      setError(e instanceof ApiError || e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const sendCode = (e: FormEvent) => {
    e.preventDefault();
    run(async () => {
      const res = await api.requestCode(email.trim());
      setMessage(`${res.message} Check ${email.trim()}.`);
      setStep("code");
    });
  };

  const verify = (e: FormEvent) => {
    e.preventDefault();
    run(async () => signIn(await api.verifyCode(email.trim(), code.trim())));
  };

  return (
    <div className="login">
      <a className="wordmark" href={href("home")}>
        Basket
      </a>
      <section className="panel login-card" aria-labelledby="login-title">
        <h1 id="login-title" className="page-title">
          Sign in
        </h1>
        <p className="muted">Shoppers see their own deals. Staff and managers see the store dashboards.</p>

        {step === "email" ? (
          <form onSubmit={sendCode} className="login-form">
            <label className="field">
              <span>Email address</span>
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? "Sending…" : "Email me a code"}
            </button>
          </form>
        ) : (
          <form onSubmit={verify} className="login-form">
            {message && <p className="login-message">{message}</p>}
            <label className="field">
              <span>6-digit code</span>
              <input
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="\d{6}"
                maxLength={6}
                required
                autoFocus
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              />
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy || code.length !== 6}>
              {busy ? "Checking…" : "Sign in"}
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-small"
              onClick={() => {
                setStep("email");
                setCode("");
                setMessage(null);
              }}
            >
              Use a different email
            </button>
          </form>
        )}

        {error && (
          <div className="notice" role="alert">
            {error}
          </div>
        )}

        {config?.google_client_id && (
          <>
            <p className="login-or muted">or</p>
            <div ref={googleButton} className="login-google" />
          </>
        )}
      </section>
    </div>
  );
}
