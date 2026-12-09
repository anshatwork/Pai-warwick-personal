import TopBar from "./components/TopBar";
import BasketLab from "./pages/BasketLab";
import Insights from "./pages/Insights";
import Landing from "./pages/Landing";
import Overview from "./pages/Overview";
import { PAGES, useRoute } from "./router";
import "./styles/layout.css";
import "./styles/components.css";

export default function App() {
  const { page, params } = useRoute();
  if (page === "home") return <Landing />;
  const label = PAGES.find((p) => p.id === page)?.label ?? "Overview";

  return (
    <div className="shell">
      <TopBar current={page} />
      <main className="content">
        {page === "overview" ? (
          <Overview />
        ) : page === "lab" ? (
          <BasketLab item={params.get("item")} />
        ) : page === "insights" ? (
          <Insights />
        ) : (
          <p className="placeholder">{label} is next.</p>
        )}
      </main>
    </div>
  );
}
