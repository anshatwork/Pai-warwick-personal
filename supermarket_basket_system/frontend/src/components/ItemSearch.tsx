import { useEffect, useId, useState } from "react";
import { api } from "../api/client";
import { navigate } from "../router";

type Props = {
  className?: string;
  placeholder?: string;
  /** Called with the chosen item. Defaults to opening it in the Basket Lab. */
  onPick?: (item: string) => void;
};

/** Item name box with suggestions from GET /api/items/search. */
export default function ItemSearch({ className, placeholder = "Find an item, e.g. whole milk", onPick }: Props) {
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<string[]>([]);
  const [active, setActive] = useState(-1);
  const listId = useId();

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setOptions([]);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      api.searchItems(q, 8).then(
        (found) => !cancelled && (setOptions(found), setActive(-1)),
        () => !cancelled && setOptions([]),
      );
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query]);

  const pick = (item: string) => {
    setQuery("");
    setOptions([]);
    (onPick ?? ((i: string) => navigate("lab", { item: i })))(item);
  };

  return (
    <div className={`item-search ${className ?? ""}`}>
      <label className="visually-hidden" htmlFor={`${listId}-input`}>
        Find an item
      </label>
      <input
        id={`${listId}-input`}
        type="search"
        role="combobox"
        aria-expanded={options.length > 0}
        aria-controls={listId}
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        autoComplete="off"
        placeholder={placeholder}
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(a + 1, options.length - 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(a - 1, 0));
          } else if (e.key === "Enter" && options.length) {
            e.preventDefault();
            pick(options[Math.max(active, 0)]);
          } else if (e.key === "Escape") {
            setOptions([]);
          }
        }}
      />
      {options.length > 0 && (
        <ul className="search-options" id={listId} role="listbox">
          {options.map((item, i) => (
            <li
              key={item}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(item);
              }}
            >
              {item}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
