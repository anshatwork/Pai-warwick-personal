import { useEffect, useState } from "react";
import type { Role } from "./api/types";

/** Hash routes, e.g. #/lab?item=whole%20milk. A hash router needs no server
 *  config, so the built files can be opened from any static host. */
export const PAGES = [
  { id: "me", label: "My deals", roles: ["customer"] },
  { id: "overview", label: "Overview", roles: ["staff", "manager"] },
  { id: "lab", label: "Basket Lab", roles: ["staff", "manager"] },
  { id: "insights", label: "Insights", roles: ["staff", "manager"] },
  { id: "data", label: "Data", roles: ["staff", "manager"] },
  { id: "deals", label: "Deals", roles: ["staff", "manager"] },
  { id: "layout", label: "Layout", roles: ["manager"] },
  { id: "manage", label: "Manage", roles: ["manager"] },
] as const satisfies readonly { id: string; label: string; roles: readonly Role[] }[];

export const pagesFor = (role: Role) => PAGES.filter((p) => (p.roles as readonly Role[]).includes(role));
export const homeFor = (role: Role): PageId => pagesFor(role)[0].id;

/** Pages anyone can open; signing in and signing up are separate. */
export const PUBLIC_PAGES = ["home", "login", "signup"] as const;
export type PageId = (typeof PAGES)[number]["id"] | (typeof PUBLIC_PAGES)[number];

export type Route = { page: PageId; params: URLSearchParams };

function parse(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const known = PAGES.some((p) => p.id === path) || (PUBLIC_PAGES as readonly string[]).includes(path);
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
