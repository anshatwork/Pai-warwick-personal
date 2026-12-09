import { ApiError } from "../api/client";

/** States what failed and what to do next. 409 means no data has been imported. */
export default function ErrorNotice({ what, error }: { what: string; error: Error }) {
  const empty = error instanceof ApiError && error.status === 409;
  const unreachable = error instanceof ApiError && error.status >= 500 && !error.requestId;
  return (
    <div className="notice" role="alert">
      <strong>Couldn't load {what}.</strong>{" "}
      {empty
        ? "The database is empty. Import the CSV from the Data page first."
        : unreachable
          ? "The API isn't answering. Start it on port 8000, then reload."
          : error.message}
      {error instanceof ApiError && error.requestId && <span className="muted"> (request {error.requestId})</span>}
    </div>
  );
}
