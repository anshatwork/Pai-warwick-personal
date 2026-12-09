import { useState } from "react";
import Sidebar from "./components/Sidebar";
import TopBar from "./components/TopBar";
import Overview from "./pages/Overview";
import { PAGES, type PageId } from "./pages";
import "./styles/layout.css";
import "./styles/components.css";

export default function App() {
  const [page, setPage] = useState<PageId>("overview");
  const title = PAGES.find((p) => p.id === page)!.label;

  return (
    <div className="app">
      <Sidebar current={page} onSelect={setPage} />
      <div className="main">
        <TopBar title={title} />
        <main className="content">
          {page === "overview" ? <Overview /> : <p className="placeholder">{title} coming soon.</p>}
        </main>
      </div>
    </div>
  );
}
