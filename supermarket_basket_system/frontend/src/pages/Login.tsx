import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";
import type { AuthConfig, Role, SessionOut, SignMode } from "../api/types";
import { useAuth } from "../auth";
import MemberPicker from "../components/MemberPicker";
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

const LAST_EMAIL = "basket.lastEmail";

export default function Login({ mode }: { mode: SignMode }) {
  const { signIn: storeSession } = useAuth();
  const signIn = useCallback(
    (s: SessionOut) => {
      localStorage.setItem(LAST_EMAIL, s.user.email); // pre-fill next time
      storeSession(s);
    },
    [storeSession],
  );
  const signup = mode === "signup";
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState(() => (signup ? "" : (localStorage.getItem(LAST_EMAIL) ?? "")));
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const googleButton = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api.authConfig().then(setConfig, () => setConfig({ email_code: true, google_client_id: null, mock_login: false }));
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
            api.google(credential, mode).then(signIn, (e: Error) => setError(e.message));
          },
        });
        if (googleButton.current) {
          // Clear first: React runs this effect twice in development, and each run adds a button.
          googleButton.current.replaceChildren();
          google.accounts.id.renderButton(googleButton.current, { theme: "outline", size: "large", width: 320 });
        }
      },
      (e: Error) => setError(e.message),
    );
  }, [config, signIn, mode]);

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
    run(async () => signIn(await api.verifyCode(email.trim(), code.trim(), mode)));
  };

  return (
    <div className="login">
      <a className="wordmark" href={href("home")}>
        Basket
      </a>
      <section className="panel login-card" aria-labelledby="login-title">
        <h1 id="login-title" className="page-title">
          {signup ? "Create an account" : "Log in"}
        </h1>
        <p className="muted">
          {signup
            ? "We'll email you a code. Then pick your member number, or get a new one."
            : "Welcome back. Your role and member number are remembered."}
        </p>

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
            {error}{" "}
            {!signup && error.includes("Sign up") && <a href={href("signup")}>Sign up with this email</a>}
          </div>
        )}

        {config?.google_client_id && (
          <>
            <p className="login-or muted">or</p>
            <div ref={googleButton} className="login-google" />
          </>
        )}

        <p className="muted login-switch">
          {signup ? (
            <>
              Already have an account? <a href={href("login")}>Log in</a>
            </>
          ) : (
            <>
              New here? <a href={href("signup")}>Create an account</a>
            </>
          )}
        </p>
      </section>

      {config?.mock_login && <DemoLogin onSignIn={signIn} />}
    </div>
  );
}

/** Demo sign-in: any role, or any member number, with no email. Shown only when the server has BASKET_MOCK_LOGIN=1. */
function DemoLogin({ onSignIn }: { onSignIn: (s: SessionOut) => void }) {
  const [memberId, setMemberId] = useState("1808");
  const [error, setError] = useState<string | null>(null);
  const go = (role: Role, member?: number) => {
    setError(null);
    api.mockLogin(role, member).then(onSignIn, (e: Error) => setError(e.message));
  };
  return (
    <section className="panel login-card demo-login" aria-labelledby="demo-title">
      <h2 id="demo-title" className="panel-title">
        Demo sign-in
      </h2>
      <p className="muted">No email needed. For trying the app only; turn it off on a real server.</p>
      <div className="row-actions">
        <button type="button" className="btn btn-ghost btn-small" onClick={() => go("manager")}>
          Manager
        </button>
        <button type="button" className="btn btn-ghost btn-small" onClick={() => go("staff")}>
          Staff
        </button>
      </div>
      <form
        className="inline-form"
        onSubmit={(e) => {
          e.preventDefault();
          go("customer", Number(memberId));
        }}
      >
        <MemberPicker label="Customer: member number from the data" value={memberId} onChange={setMemberId} />
        <button type="submit" className="btn btn-ghost btn-small">
          Shop as this member
        </button>
      </form>
      {error && (
        <div className="notice" role="alert">
          {error}
        </div>
      )}
    </section>
  );
}
