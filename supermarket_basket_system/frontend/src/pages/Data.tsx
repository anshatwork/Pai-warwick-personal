import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, download, EXPORT_DATASETS, type ExportDataset } from "../api/client";
import type { ImportReport } from "../api/types";
import Basket3D from "../components/Basket3D";
import ErrorNotice from "../components/ErrorNotice";
import { useUser } from "../auth";
import { useApi } from "../hooks/useApi";
import { itemIcon } from "../itemIcons";
import { Loaded } from "./Overview";
import "../styles/basket3d.css";
import "../styles/data.css";

const fmt = new Intl.NumberFormat("en-GB");
const PAGE = 50;

type Filters = { item: string; member: string; start: string; end: string; min_size: string; max_size: string };
const EMPTY: Filters = { item: "", member: "", start: "", end: "", min_size: "", max_size: "" };

const DATASET_NAMES: Record<ExportDataset, string> = {
  items: "Most bought items",
  least_items: "Least bought items",
  members: "Most active members",
  activity: "Baskets per month",
  basket_sizes: "Basket sizes",
  top_pairs: "Top pairs",
  itemsets: "Frequent itemsets",
  hubs: "Hub items",
  repeat_rate: "Repeat-purchase rate",
};

export default function Data({ member }: { member: string | null }) {
  const user = useUser();
  const [draft, setDraft] = useState<Filters>({ ...EMPTY, member: member ?? "" });
  const [filters, setFilters] = useState<Filters>(draft);
  const [offset, setOffset] = useState(0);
  const [openBasket, setOpenBasket] = useState<number | null>(null);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const next = { ...EMPTY, member: member ?? "" };
    setDraft(next);
    setFilters(next);
    setOffset(0);
  }, [member]);

  const query = Object.fromEntries(Object.entries(filters).filter(([, v]) => v.trim() !== "").map(([k, v]) => [k === "member" ? "member_id" : k, v.trim()]));
  const records = useApi(() => api.records({ ...query, limit: PAGE, offset }), [JSON.stringify(query), offset, reload]);

  const apply = (e: FormEvent) => {
    e.preventDefault();
    setFilters(draft);
    setOffset(0);
  };

  const field = (key: keyof Filters, label: string, type = "text", extra: Record<string, string | number> = {}) => (
    <label className="field">
      <span>{label}</span>
      <input type={type} value={draft[key]} onChange={(e) => setDraft({ ...draft, [key]: e.target.value })} {...extra} />
    </label>
  );

  return (
    <div className="data">
      <header className="data-head">
        <h1 className="page-title">Records</h1>
        <p className="muted">Every line of every basket. Filter, open a basket, or download the tables behind the charts.</p>
      </header>

      <form className="filters panel" onSubmit={apply} aria-label="Filter records">
        {field("item", "Item name contains", "search", { placeholder: "e.g. milk" })}
        {field("member", "Member", "number", { min: 1 })}
        {field("start", "From", "date")}
        {field("end", "To", "date")}
        {field("min_size", "Basket size from", "number", { min: 1 })}
        {field("max_size", "to", "number", { min: 1 })}
        <div className="filter-actions">
          <button type="submit" className="btn btn-primary btn-small">
            Apply filters
          </button>
          <button
            type="button"
            className="btn btn-ghost btn-small"
            onClick={() => {
              setDraft(EMPTY);
              setFilters(EMPTY);
              setOffset(0);
            }}
          >
            Clear
          </button>
        </div>
      </form>

      <div className={`data-body ${openBasket !== null ? "with-detail" : ""}`}>
        <section className="panel">
          <Loaded state={records} what="records">
            {(page) =>
              page.total === 0 ? (
                <p className="muted">No records match these filters. Clear one and try again.</p>
              ) : (
                <>
                  <p className="records-count muted">
                    {fmt.format(page.offset + 1)}–{fmt.format(Math.min(page.offset + page.items.length, page.total))} of {fmt.format(page.total)} lines
                  </p>
                  <div className="table-scroll records-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th scope="col">Basket</th>
                          <th scope="col">Date</th>
                          <th scope="col">Member</th>
                          <th scope="col">Item</th>
                          <th scope="col" className="num">Qty</th>
                          <th scope="col" className="num">Basket size</th>
                        </tr>
                      </thead>
                      <tbody>
                        {page.items.map((r, i) => (
                          <tr key={`${r.transaction_id}-${r.item_name}-${i}`} aria-selected={r.transaction_id === openBasket}>
                            <td>
                              <button type="button" className="linklike" onClick={() => setOpenBasket(r.transaction_id)}>
                                {r.transaction_id}
                              </button>
                            </td>
                            <td>{r.purchase_date}</td>
                            <td>{r.member_id}</td>
                            <td>
                              <span aria-hidden="true">{itemIcon(r.item_name)}</span> {r.item_name}
                            </td>
                            <td className="num">{r.quantity}</td>
                            <td className="num">{r.basket_size}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <nav className="pager" aria-label="Pages">
                    <button type="button" className="btn btn-ghost btn-small" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
                      Previous
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost btn-small"
                      disabled={offset + PAGE >= page.total}
                      onClick={() => setOffset(offset + PAGE)}
                    >
                      Next
                    </button>
                  </nav>
                </>
              )
            }
          </Loaded>
        </section>

        {openBasket !== null && <BasketDetail id={openBasket} onClose={() => setOpenBasket(null)} />}
      </div>

      <div className="data-tools">
        <Downloads />
        {user.role === "manager" && <Reimport onDone={() => setReload((r) => r + 1)} />}
      </div>
    </div>
  );
}

function BasketDetail({ id, onClose }: { id: number; onClose: () => void }) {
  const basket = useApi(() => api.basket(id), [id]);
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => closeRef.current?.focus(), [id]);

  return (
    <aside className="panel basket-detail" aria-label={`Basket ${id}`} onKeyDown={(e) => e.key === "Escape" && onClose()}>
      <div className="panel-head">
        <h2 className="panel-title">Basket {id}</h2>
        <button ref={closeRef} type="button" className="btn btn-ghost btn-small" onClick={onClose}>
          Close
        </button>
      </div>
      <Loaded state={basket} what={`basket ${id}`}>
        {(lines) => (
          <>
            <p className="muted">
              Member {lines[0]?.member_id}, {lines[0]?.purchase_date}
            </p>
            <div className="detail-basket">
              <Basket3D items={lines.map((l) => l.item_name)} fillKey={id} size={220} />
            </div>
            <ul className="detail-lines">
              {lines.map((l) => (
                <li key={l.item_name}>
                  <span aria-hidden="true">{itemIcon(l.item_name)}</span>
                  <a href={`#/lab?item=${encodeURIComponent(l.item_name)}`}>{l.item_name}</a>
                  <span className="num">×{l.quantity}</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </Loaded>
    </aside>
  );
}

function Downloads() {
  const [dataset, setDataset] = useState<ExportDataset>("items");
  const [error, setError] = useState<Error | null>(null);
  // Plain links can't send the sign-in token, so files are fetched and then saved.
  const save = (url: string, name: string) => {
    setError(null);
    download(url, name).catch((e: Error) => setError(e));
  };
  return (
    <section className="panel">
      <h2 className="panel-title">Download</h2>
      <div className="download-row">
        <label className="field">
          <span>Table</span>
          <select value={dataset} onChange={(e) => setDataset(e.target.value as ExportDataset)}>
            {EXPORT_DATASETS.map((d) => (
              <option key={d} value={d}>
                {DATASET_NAMES[d]}
              </option>
            ))}
          </select>
        </label>
        <button type="button" className="btn btn-primary btn-small" onClick={() => save(api.exportCsvUrl(dataset), `${dataset}.csv`)}>
          Download CSV
        </button>
      </div>
      <p className="download-note muted">Or every table in one workbook:</p>
      <button type="button" className="btn btn-ghost btn-small" onClick={() => save(api.exportXlsxUrl(), "basket_report.xlsx")}>
        Download Excel report
      </button>
      {error && <ErrorNotice what="the download" error={error} />}
    </section>
  );
}

function Reimport({ onDone }: { onDone: () => void }) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<ImportReport | null>(null);
  const [error, setError] = useState<Error | null>(null);

  const run = async () => {
    setBusy(true);
    setError(null);
    try {
      setReport(await api.importCsv());
      setConfirming(false);
      onDone();
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel">
      <h2 className="panel-title">Reload from the CSV</h2>
      <p className="panel-note muted">Rebuilds every table from the file named in config.ini, cleaning it again.</p>
      {!confirming ? (
        <button type="button" className="btn btn-ghost btn-small" onClick={() => setConfirming(true)}>
          Reload data
        </button>
      ) : (
        <div className="confirm" role="alertdialog" aria-labelledby="reload-warning">
          <p id="reload-warning">
            <strong>This replaces all records and discards every edit</strong> made in the CLI or through the API. It can't be undone.
          </p>
          <div className="filter-actions">
            <button type="button" className="btn btn-small btn-danger" disabled={busy} onClick={run}>
              {busy ? "Reloading…" : "Discard edits and reload"}
            </button>
            <button type="button" className="btn btn-ghost btn-small" disabled={busy} onClick={() => setConfirming(false)}>
              Keep current data
            </button>
          </div>
        </div>
      )}
      {error && <ErrorNotice what="the import" error={error} />}
      {report && (
        <dl className="import-report">
          <div><dt>Rows read</dt><dd className="num">{fmt.format(report.rows_in)}</dd></div>
          <div><dt>Missing values dropped</dt><dd className="num">{fmt.format(report.missing_dropped)}</dd></div>
          <div><dt>Bad member IDs dropped</dt><dd className="num">{fmt.format(report.invalid_member_dropped)}</dd></div>
          <div><dt>Bad dates dropped</dt><dd className="num">{fmt.format(report.invalid_date_dropped)}</dd></div>
          <div><dt>Exact duplicates</dt><dd className="num">{fmt.format(report.exact_duplicate_rows)} ({report.policy})</dd></div>
          <div><dt>Rows kept</dt><dd className="num">{fmt.format(report.rows_out)}</dd></div>
          <div><dt>Baskets</dt><dd className="num">{fmt.format(report.baskets)}</dd></div>
        </dl>
      )}
    </section>
  );
}
