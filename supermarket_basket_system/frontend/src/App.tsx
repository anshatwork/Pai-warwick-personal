import TopBar from "./components/TopBar";
import BasketLab from "./pages/BasketLab";
import Data from "./pages/Data";
import Insights from "./pages/Insights";
import Landing from "./pages/Landing";
import Overview from "./pages/Overview";
import { useRoute } from "./router";
import "./styles/layout.css";
import "./styles/components.css";

export default function App() {
  const { page, params } = useRoute();
  if (page === "home") return <Landing />;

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
          <Data member={params.get("member")} />
        )}
      </main>
    </div>
  );
}
