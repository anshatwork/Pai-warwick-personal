import { PAGES, type PageId } from "../pages";

type Props = {
  current: PageId;
  onSelect: (id: PageId) => void;
};

export default function Sidebar({ current, onSelect }: Props) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true">🧺</span>
        <span className="brand-name">Basket</span>
      </div>
      <nav className="nav" aria-label="Main">
        {PAGES.map((page) => (
          <button
            key={page.id}
            type="button"
            className="nav-item"
            aria-current={page.id === current ? "page" : undefined}
            onClick={() => onSelect(page.id)}
          >
            {page.label}
          </button>
        ))}
      </nav>
    </aside>
  );
}
