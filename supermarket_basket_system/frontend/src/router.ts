import { useEffect, useState } from "react";

/** Hash routes, e.g. #/lab?item=whole%20milk. A hash router needs no server
 *  config, so the built files can be opened from any static host. */
export const PAGES = [
  { id: "overview", label: "Overview" },
  { id: "lab", label: "Basket Lab" },
  { id: "insights", label: "Insights" },
  { id: "data", label: "Data" },
] as const;

export type PageId = (typeof PAGES)[number]["id"] | "home";

export type Route = { page: PageId; params: URLSearchParams };

function parse(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const known = PAGES.some((p) => p.id === path);
  return { page: known ? (path as PageId) : "home", params: new URLSearchParams(query) };
}

export function href(page: PageId, params?: Record<string, string>): string {
  const qs = params ? new URLSearchParams(params).toString() : "";
  return `#/${page === "home" ? "" : page}${qs ? `?${qs}` : ""}`;
}

export function navigate(page: PageId, params?: Record<string, string>) {
  window.location.hash = href(page, params);
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const onChange = () => {
      setRoute(parse(window.location.hash));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
