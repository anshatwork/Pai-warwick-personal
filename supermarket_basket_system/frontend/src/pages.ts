export const PAGES = [
  { id: "overview", label: "Overview" },
  { id: "basket-lab", label: "Basket Lab" },
  { id: "insights", label: "Insights" },
  { id: "data", label: "Data" },
] as const;

export type PageId = (typeof PAGES)[number]["id"];
