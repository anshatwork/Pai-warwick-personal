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
/** The member-number page: where every customer sign-up lands. Not in the tab bar. */
export const ACCOUNT_PAGES = ["member"] as const;
export type PageId =
  | (typeof PAGES)[number]["id"]
  | (typeof PUBLIC_PAGES)[number]
  | (typeof ACCOUNT_PAGES)[number];

export type Route = { page: PageId; params: URLSearchParams };

const isKnown = (path: string) =>
  PAGES.some((p) => p.id === path) || ([...PUBLIC_PAGES, ...ACCOUNT_PAGES] as readonly string[]).includes(path);

/** The page named by a hash, or null for an address that names no page (e.g. a typo like #/mez). */
const pathOf = (hash: string) => hash.replace(/^#\/?/, "").split("?")[0];

function parse(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  return { page: isKnown(path) ? (path as PageId) : "home", params: new URLSearchParams(query) };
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
      const path = pathOf(window.location.hash);
      // An address that names no page goes to the landing page, replacing it in the history
      // so the Back button does not return to the typo. (Fires hashchange again with "#/".)
      if (path !== "" && !isKnown(path)) {
        window.location.replace("#/");
        return;
      }
      setRoute(parse(window.location.hash));
      window.scrollTo(0, 0);
    };
    onChange(); // also covers a bad address typed or bookmarked before the app loaded
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
