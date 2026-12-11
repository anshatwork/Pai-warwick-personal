import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { useAuth, useUser } from "../auth";
import { navigate } from "../router";
import MemberPicker from "../components/MemberPicker";
import "../styles/account.css";

/** Where every shopper sign-up lands (and a first log-in with no number): link an existing
 *  member number, create a new one, or keep the number the account already has. */
export default function ChooseMember() {
  const user = useUser();
  const { setUser, signOut } = useAuth();
  const current = user.member_id;
  const [memberId, setMemberId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const choose = (id?: number) => {
    setBusy(true);
    setError(null);
    api.chooseMember(id, current !== null).then(
      (updated) => {
        setUser(updated);
        navigate("me");
      },
      (e: Error) => {
        setError(e.message);
        setBusy(false);
      },
    );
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
        <p className="muted">Signed in as {user.email}.</p>

        {current !== null && (
          <>
            <p className="login-message">
              This account is member <strong>{current}</strong>.
            </p>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => navigate("me")}>
              Keep member {current}
            </button>
            <p className="login-or muted">or change it</p>
          </>
        )}

        <form className="login-form" onSubmit={claim}>
          <MemberPicker
            label={current === null ? "I already have a member number" : "Link a different member number"}
            value={memberId}
            onChange={setMemberId}
            onlyFree
          />
          <button type="submit" className={current === null ? "btn btn-primary" : "btn btn-ghost"} disabled={busy}>
            Link this number
          </button>
        </form>

        <p className="login-or muted">or</p>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => choose()}>
          {current === null ? "I'm new: create a member number" : "Create a new member number"}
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
