import { PAGES, href, type PageId } from "../router";
import ItemSearch from "./ItemSearch";

type Props = { current: PageId };

export default function TopBar({ current }: Props) {
  return (
    <header className="topbar">
      <a className="wordmark" href={href("home")}>
        Basket
      </a>
      <nav className="tabs" aria-label="Main">
        {PAGES.map((page) => (
          <a key={page.id} className="tab" href={href(page.id)} aria-current={page.id === current ? "page" : undefined}>
            {page.label}
          </a>
        ))}
      </nav>
      <ItemSearch className="topbar-search" />
    </header>
  );
}
