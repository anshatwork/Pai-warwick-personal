type Props = {
  title: string;
};

export default function TopBar({ title }: Props) {
  return (
    <header className="topbar">
      <h1 className="topbar-title">{title}</h1>
      <label className="search">
        <span className="visually-hidden">Search items</span>
        <input type="search" placeholder="Search items…" />
      </label>
    </header>
  );
}
