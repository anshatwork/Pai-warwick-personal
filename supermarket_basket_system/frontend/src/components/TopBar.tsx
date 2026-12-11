import { useUser, useAuth } from "../auth";
import { href, pagesFor, type PageId } from "../router";
import ItemSearch from "./ItemSearch";

type Props = { current: PageId };

export default function TopBar({ current }: Props) {
  const user = useUser();
  const { signOut } = useAuth();
  return (
    <header className="topbar">
      <a className="wordmark" href={href("home")}>
        Basket
      </a>
      <nav className="tabs" aria-label="Main">
        {pagesFor(user.role).map((page) => (
          <a key={page.id} className="tab" href={href(page.id)} aria-current={page.id === current ? "page" : undefined}>
            {page.label}
          </a>
        ))}
      </nav>
      {user.role !== "customer" && <ItemSearch className="topbar-search" />}
      <div className="account" title={`Signed in as ${user.email}`}>
        <span className="account-email muted">{user.email}</span>
        <span className="role-chip">{user.role}</span>
        <button type="button" className="btn btn-ghost btn-small" onClick={() => signOut()}>
          Sign out
        </button>
      </div>
    </header>
  );
}
