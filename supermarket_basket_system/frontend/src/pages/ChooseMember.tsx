import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAuth, useUser } from "../auth";
import "../styles/account.css";

/** First sign-in for a shopper: link an existing member number, or join as a new member. Asked once. */
export default function ChooseMember() {
  const user = useUser();
  const { setUser, signOut } = useAuth();
  const [memberId, setMemberId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const choose = (id?: number) => {
    setBusy(true);
    setError(null);
    api.chooseMember(id).then(setUser, (e: Error) => {
      setError(e.message);
      setBusy(false);
    });
  };

  const claim = (e: FormEvent) => {
    e.preventDefault();
    choose(Number(memberId));
  };

  return (
    <div className="login">
      <section className="panel login-card" aria-labelledby="member-title">
        <h1 id="member-title" className="page-title">
          Your membership
        </h1>
        <p className="muted">Signed in as {user.email}. This is asked once.</p>

        <form className="login-form" onSubmit={claim}>
          <label className="field">
            <span>I already have a member number</span>
            <input type="number" min={1} required value={memberId} onChange={(e) => setMemberId(e.target.value)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            Link this number
          </button>
        </form>

        <p className="login-or muted">or</p>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => choose()}>
          I'm new: create a member number
        </button>

        {error && (
          <div className="notice" role="alert">
            {error}
          </div>
        )}
        <button type="button" className="btn btn-ghost btn-small" onClick={() => signOut()}>
          Sign out
        </button>
      </section>
    </div>
  );
}
