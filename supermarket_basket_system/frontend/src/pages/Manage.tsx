import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { RejectedRow, Role, User } from "../api/types";
import { useUser } from "../auth";
import ErrorNotice from "../components/ErrorNotice";
import { useApi } from "../hooks/useApi";
import { href } from "../router";
import "../styles/account.css";
import "../styles/data.css";

const TABS = [
  { id: "people", label: "People" },
  { id: "data", label: "Fix data" },
  { id: "audit", label: "Audit log" },
] as const;
type Tab = (typeof TABS)[number]["id"];

/** Manager tools: add and disable staff, repair malformed data, read who changed what. */
export default function Manage({ tab }: { tab: string | null }) {
  const current: Tab = TABS.some((t) => t.id === tab) ? (tab as Tab) : "people";
  return (
    <div className="stack">
      <header>
        <h1 className="page-title">Manage</h1>
        <nav className="manage-tabs" aria-label="Manager tools">
          {TABS.map((t) => (
            <a
              key={t.id}
              href={href("manage", { tab: t.id })}
              className="btn btn-ghost btn-small"
              aria-current={t.id === current ? "page" : undefined}
            >
              {t.label}
            </a>
          ))}
        </nav>
      </header>
      {current === "people" ? <People /> : current === "data" ? <FixData /> : <Audit />}
    </div>
  );
}

// ---- people ----------------------------------------------------------------------
function People() {
  const me = useUser();
  const [role, setRole] = useState<Role | "">("staff");
  const [reload, setReload] = useState(0);
  const users = useApi(() => api.users(role || undefined), [role, reload]);
  const [email, setEmail] = useState("");
  const [newRole, setNewRole] = useState<Role>("staff");
  const [error, setError] = useState<Error | null>(null);
  const refresh = () => setReload((r) => r + 1);

  const add = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    api.addUser({ email: email.trim(), role: newRole }).then(() => {
      setEmail("");
      refresh();
    }, (err: Error) => setError(err));
  };

  const update = (u: User, body: Partial<User>) => {
    setError(null);
    api.updateUser(u.user_id, body).then(refresh, (err: Error) => setError(err));
  };

  return (
    <>
      <section className="panel">
        <h2 className="panel-title">Add someone</h2>
        <p className="panel-note muted">They sign in with a code sent to this address, or with Google. No password to share.</p>
        <form className="inline-form" onSubmit={add}>
          <label className="field">
            <span>Email</span>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="field">
            <span>Role</span>
            <select value={newRole} onChange={(e) => setNewRole(e.target.value as Role)}>
              <option value="staff">Staff</option>
              <option value="manager">Manager</option>
              <option value="customer">Customer</option>
            </select>
          </label>
          <button type="submit" className="btn btn-primary btn-small">
            Add {newRole}
          </button>
        </form>
        {error && <ErrorNotice what="that change" error={error} />}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2 className="panel-title">Accounts</h2>
          <label className="field">
            <span>Show</span>
            <select value={role} onChange={(e) => setRole(e.target.value as Role | "")}>
              <option value="staff">Staff</option>
              <option value="manager">Managers</option>
              <option value="customer">Customers</option>
              <option value="">Everyone</option>
            </select>
          </label>
        </div>
        {users.status === "error" && <ErrorNotice what="accounts" error={users.error} />}
        {users.status === "ready" && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th scope="col">Email</th>
                  <th scope="col">Role</th>
                  <th scope="col" className="num">Member</th>
                  <th scope="col">Status</th>
                  <th scope="col">Change</th>
                </tr>
              </thead>
              <tbody>
                {users.data.slice(0, 200).map((u) => (
                  <tr key={u.user_id}>
                    <td>{u.email}</td>
                    <td>{u.role}</td>
                    <td className="num">{u.member_id ?? "—"}</td>
                    <td className={u.active ? "status-ok" : "status-off"}>{u.active ? "Active" : "Disabled"}</td>
                    <td>
                      {u.user_id !== me.user_id && (
                        <div className="row-actions">
                          <button type="button" className="btn btn-ghost btn-small" onClick={() => update(u, { active: !u.active })}>
                            {u.active ? "Disable" : "Enable"}
                          </button>
                          {u.role === "customer" && u.member_id !== null && (
                            <button type="button" className="btn btn-ghost btn-small" onClick={() => update(u, { member_id: null })}>
                              Unlink member
                            </button>
                          )}
                          {u.role === "staff" && (
                            <button type="button" className="btn btn-ghost btn-small" onClick={() => update(u, { role: "manager" })}>
                              Make manager
                            </button>
                          )}
                          {u.role === "manager" && (
                            <button type="button" className="btn btn-ghost btn-small" onClick={() => update(u, { role: "staff" })}>
                              Make staff
                            </button>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {users.data.length > 200 && <p className="muted">Showing the first 200 of {users.data.length}.</p>}
          </div>
        )}
      </section>
    </>
  );
}

// ---- data fixes --------------------------------------------------------------------
function FixData() {
  const [reload, setReload] = useState(0);
  const issues = useApi(() => api.dataIssues("open"), [reload]);
  const [threshold, setThreshold] = useState(0.85);
  const similar = useApi(() => api.similarItems(threshold), [threshold, reload]);
  const [error, setError] = useState<Error | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const refresh = () => setReload((r) => r + 1);

  const merge = (source: string, target: string) => {
    setError(null);
    api.mergeItems(source, target).then((r) => {
      setDone(`Merged "${r.source}" into "${r.target}" (${r.lines_moved} basket lines).`);
      refresh();
    }, (e: Error) => setError(e));
  };

  return (
    <>
      <section className="panel">
        <h2 className="panel-title">Rows the import rejected</h2>
        <p className="panel-note muted">
          These CSV rows had a missing value, a bad member number or a date that couldn't be read. Correct them to add them to
          the data, or discard them. Reloading the CSV brings them all back.
        </p>
        {issues.status === "error" && <ErrorNotice what="rejected rows" error={issues.error} />}
        {issues.status === "ready" && (
          <>
            <p className="muted">
              {issues.data.counts.open} open · {issues.data.counts.fixed} fixed · {issues.data.counts.discarded} discarded
            </p>
            {issues.data.rows.length === 0 ? (
              <p>Nothing to fix.</p>
            ) : (
              <ul className="plain-list">
                {issues.data.rows.map((row) => (
                  <RejectedRowForm key={row.row_id} row={row} onDone={refresh} />
                ))}
              </ul>
            )}
          </>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2 className="panel-title">Item names that look the same</h2>
          <label className="field">
            <span>Similarity at least</span>
            <select value={threshold} onChange={(e) => setThreshold(Number(e.target.value))}>
              {[0.95, 0.9, 0.85, 0.8, 0.75].map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="panel-note muted">
          Similar spelling is not proof: "bottled beer" and "bottled water" score 0.8. Merge only true duplicates. Merging moves
          every basket line onto the kept name and can't be undone.
        </p>
        {done && <p className="login-message">{done}</p>}
        {error && <ErrorNotice what="the merge" error={error} />}
        {similar.status === "error" && <ErrorNotice what="similar names" error={similar.error} />}
        {similar.status === "ready" &&
          (similar.data.length === 0 ? (
            <p>No item names this similar.</p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Names (baskets)</th>
                    <th scope="col" className="num">Similarity</th>
                    <th scope="col">Merge</th>
                  </tr>
                </thead>
                <tbody>
                  {similar.data.map((p) => (
                    <tr key={`${p.item_a}|${p.item_b}`}>
                      <td>
                        {p.item_a} ({p.baskets_a}) · {p.item_b} ({p.baskets_b})
                      </td>
                      <td className="num">{p.similarity.toFixed(2)}</td>
                      <td>
                        <div className="row-actions">
                          <button type="button" className="btn btn-ghost btn-small" onClick={() => merge(p.item_a, p.item_b)}>
                            Keep "{p.item_b}"
                          </button>
                          <button type="button" className="btn btn-ghost btn-small" onClick={() => merge(p.item_b, p.item_a)}>
                            Keep "{p.item_a}"
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
      </section>
    </>
  );
}

/** Pre-fills what can be read from the raw row, so the manager only corrects the broken field. */
function RejectedRowForm({ row, onDone }: { row: RejectedRow; onDone: () => void }) {
  const guessDate = /^(\d{2})-(\d{2})-(\d{4})$/.exec(row.date_raw);
  const [member, setMember] = useState(/^\d+$/.test(row.member_raw) ? row.member_raw : "");
  const [date, setDate] = useState(guessDate ? `${guessDate[3]}-${guessDate[2]}-${guessDate[1]}` : "");
  const [item, setItem] = useState(row.item_raw);
  const [error, setError] = useState<Error | null>(null);

  const fix = (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    api.fixRow(row.row_id, { member_id: Number(member), purchase_date: date, item: item.trim() }).then(onDone, (err: Error) =>
      setError(err),
    );
  };

  return (
    <li className="panel">
      <p>
        <strong>Line {row.line_no}:</strong> {row.reason}.{" "}
        <span className="muted">
          Was: member "{row.member_raw}", date "{row.date_raw}", item "{row.item_raw}"
        </span>
      </p>
      <form className="inline-form" onSubmit={fix}>
        <label className="field">
          <span>Member</span>
          <input type="number" min={1} required value={member} onChange={(e) => setMember(e.target.value)} />
        </label>
        <label className="field">
          <span>Date</span>
          <input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className="field">
          <span>Item</span>
          <input required value={item} onChange={(e) => setItem(e.target.value)} />
        </label>
        <button type="submit" className="btn btn-primary btn-small">
          Add corrected row
        </button>
        <button
          type="button"
          className="btn btn-ghost btn-small"
          onClick={() => api.discardRow(row.row_id).then(onDone, (err: Error) => setError(err))}
        >
          Discard
        </button>
      </form>
      {error && <ErrorNotice what="that fix" error={error} />}
    </li>
  );
}

// ---- audit ------------------------------------------------------------------------
function Audit() {
  const entries = useApi(() => api.audit(200));
  return (
    <section className="panel">
      <h2 className="panel-title">Who changed what</h2>
      {entries.status === "error" && <ErrorNotice what="the audit log" error={entries.error} />}
      {entries.status === "ready" && (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">When (UTC)</th>
                <th scope="col">Who</th>
                <th scope="col">Action</th>
                <th scope="col">Detail</th>
              </tr>
            </thead>
            <tbody>
              {entries.data.map((e) => (
                <tr key={e.audit_id}>
                  <td>{e.at.replace("T", " ")}</td>
                  <td>{e.email ?? "—"}</td>
                  <td>{e.action.toLowerCase().replace(/_/g, " ")}</td>
                  <td className="muted">{e.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
