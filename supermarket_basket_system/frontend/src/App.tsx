import TopBar from "./components/TopBar";
import Overview from "./pages/Overview";
import { PAGES, useRoute } from "./router";
import "./styles/layout.css";
import "./styles/components.css";

export default function App() {
  const { page } = useRoute();
  const label = PAGES.find((p) => p.id === page)?.label ?? "Overview";

  return (
    <div className="shell">
      <TopBar current={page} />
      <main className="content">
        {page === "overview" || page === "home" ? <Overview /> : <p className="placeholder">{label} is next.</p>}
      </main>
    </div>
  );
}
