import { useEffect, useId, useState } from "react";
import { api } from "../api/client";
import type { MemberOption } from "../api/types";

type Props = {
  value: string;
  onChange: (value: string) => void;
  label: string;
  /** Hide numbers a real account already holds (for claiming a number). */
  onlyFree?: boolean;
};

/** A box for a member number that suggests real ones from the data as you type
 *  ("1808 · 4 baskets"). The suggestions come from a demo-only API route: when it
 *  is off the box is just a number field, which is how it behaves on a real server. */
export default function MemberPicker({ value, onChange, label, onlyFree = false }: Props) {
  const listId = useId();
  const [options, setOptions] = useState<MemberOption[]>([]);

  useEffect(() => {
    let cancelled = false;
    // Wait for a pause in typing so each keystroke does not make a request.
    const timer = setTimeout(() => {
      api.members(value.trim(), 30, onlyFree).then(
        (rows) => !cancelled && setOptions(rows),
        () => !cancelled && setOptions([]),
      );
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [value, onlyFree]);

  return (
    <label className="field">
      <span>{label}</span>
      <input
        type="text"
        inputMode="numeric"
        pattern="\d+"
        required
        list={listId}
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, ""))}
        placeholder={options.length ? "Type or pick, e.g. " + options[0].member_id : "Member number"}
        autoComplete="off"
      />
      <datalist id={listId}>
        {options.map((m) => (
          <option key={m.member_id} value={m.member_id}>
            {m.member_id} · {m.baskets} {m.baskets === 1 ? "basket" : "baskets"}
            {m.taken ? " · in use" : ""}
          </option>
        ))}
      </datalist>
      {options.length > 0 && (
        <small className="muted">
          {options.length === 30 ? "First 30 matches shown; keep typing to narrow." : `${options.length} match${options.length === 1 ? "" : "es"}.`}
        </small>
      )}
    </label>
  );
}
