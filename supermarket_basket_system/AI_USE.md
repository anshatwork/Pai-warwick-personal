# AI use log

| Date | Tool | Task | Output used | How checked | What changed |
|---|---|---|---|---|---|
| 2026-12-11 | Claude Code (Claude Opus 5.5) | Design and build tiered sign-in (customer / staff / manager), email one-time codes, Google sign-in, staff management and an audit log | `docs/ROLES_LOGIN_DEALS.md`; `basket_system/auth.py`, `mailer.py`, `google_auth.py`; `UserRepository` in `repository.py`; `api/auth.py`, `api/routers/auth.py`, `users.py`; role checks on existing routes; CLI `user` commands; tests | Full pytest suite, `ruff check .`, `scripts/smoke_test.sh` and `scripts/cli_smoke.sh` run locally | Existing API routes now need a session token; edit routes are manager-only except adding a line |
| 2026-12-11 | Claude Code (Claude Opus 5.5) | Quarantine for rows the cleaner rejects, fixing / discarding them, near-duplicate item names and item merge | `DataCleaner.rejected`, `rejected_rows` table, `DataFixService`, merge / rejected-row SQL in `repository.py`, `api/routers/data_fixes.py`, tests | pytest, ruff; ran the import and similarity check on the real dataset and read the matches | Import now stores rejected rows; managers get `/data-issues` and `/items/merge` |
