type Props = {
  caption: string;
  columns: string[];
  rows: (string | number)[][];
};

/** The same numbers as the chart, for screen readers and for copying. */
export default function DataTable({ caption, columns, rows }: Props) {
  return (
    <details className="chart-table">
      <summary>Show as table</summary>
      <div className="table-scroll">
        <table>
          <caption className="visually-hidden">{caption}</caption>
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c} scope="col">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j} className={typeof cell === "number" ? "num" : undefined}>
                    {typeof cell === "number" ? cell.toLocaleString("en-GB") : cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
