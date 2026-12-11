import { useEffect } from "react";
import { useAuth } from "./auth";
import TopBar from "./components/TopBar";
import BasketLab from "./pages/BasketLab";
import ChooseMember from "./pages/ChooseMember";
import Data from "./pages/Data";
import Deals from "./pages/Deals";
import Insights from "./pages/Insights";
import Landing from "./pages/Landing";
import Layout from "./pages/Layout";
import Login from "./pages/Login";
import Manage from "./pages/Manage";
import MyDeals from "./pages/MyDeals";
import Overview from "./pages/Overview";
import { homeFor, navigate, pagesFor, useRoute } from "./router";
import "./styles/layout.css";
import "./styles/components.css";

export default function App() {
  const { page, params } = useRoute();
  const auth = useAuth();
  const role = auth.status === "signed-in" ? auth.user.role : null;
  // A page the role cannot use (e.g. a customer following a dashboard link) goes to that role's home page.
  // Signed in already? The log-in and sign-up pages forward to the role's home page too.
  const allowed =
    role !== null &&
    (page === "home" || (page === "member" && role === "customer") || pagesFor(role).some((p) => p.id === page));

  useEffect(() => {
    // Signing up as a shopper (email or Google) always continues to the member-number page;
    // logging in goes to the role's home page.
    if (role && !allowed) navigate(page === "signup" && role === "customer" ? "member" : homeFor(role));
  }, [role, allowed, page]);

  if (page === "home") return <Landing />;
  if (auth.status === "loading") return <p className="muted" style={{ padding: 24 }}>Checking your sign-in…</p>;
  if (auth.status === "signed-out") return <Login mode={page === "signup" ? "signup" : "signin"} />;
  if (!allowed) return null;
  if (auth.user.role === "customer" && (auth.user.member_id === null || page === "member")) return <ChooseMember />;

  return (
    <div className="shell">
      <TopBar current={page} />
      <main className="content">
        {page === "me" ? (
          <MyDeals />
        ) : page === "overview" ? (
          <Overview />
        ) : page === "lab" ? (
          <BasketLab item={params.get("item")} />
        ) : page === "insights" ? (
          <Insights />
        ) : page === "deals" ? (
          <Deals />
        ) : page === "layout" ? (
          <Layout />
        ) : page === "manage" ? (
          <Manage tab={params.get("tab")} />
        ) : (
          <Data member={params.get("member")} />
        )}
      </main>
    </div>
  );
}
