# Roles, login, data fixes and deals: design

This extends the basket system from a single open dashboard into a tool three kinds of people use.

**Which part of the brief each piece serves** (see ASSIGNMENT_GUIDE.md section 5):

| Piece | Brief section |
|---|---|
| Quarantine of rejected rows, near-duplicate item names, merge | §2 cleaning (inconsistent names, missing values) and §3 CRUD |
| Audit log of every edit | §7 extension: logging |
| Roles, OTP / Google login, server-side permission checks | §7 extension: input validation and security of the CRUD layer |
| Deals from lift and confidence | §4 analytics ("also bought") and §5 (built on the co-occurrence graph); the "AI-ready" angle |

The brief says money is out of scope (no prices in the data), so deals are percentages and their value is measured in
baskets, never revenue.

## 1. Roles

| Role | Who | Can do |
|---|---|---|
| `customer` | A shopper, linked to a `member_id` from the dataset | See their own baskets, their personalised deals and suggestions. Nothing else. |
| `staff` | Shop-floor staff | Everything read-only in the dashboard (Overview, Basket Lab, Insights, Records); record a sale (add a basket item); see the live deals. |
| `manager` | Store manager | Everything staff can, plus: add / disable staff, fix malformed data (edit, move, delete, rename, merge items, repair rejected CSV rows), reload the CSV, generate and publish deals, read the audit log. |

Rules are checked on the server by one dependency (`require_role`), never only by hiding buttons in the frontend.
Roles are ordered (`customer < staff < manager`), so "staff or above" is one comparison.

**Bootstrapping the first manager:** emails in `BASKET_MANAGER_EMAILS` (comma-separated) become managers the first
time they sign in. A shell user can also run `python main.py user add EMAIL --role manager`.

## 2. Login

Two ways in, both ending in the same opaque session token (`Authorization: Bearer ...`):

1. **Email one-time code (OTP).** `POST /api/auth/otp/request {email}` sends a 6-digit code; `POST /api/auth/otp/verify
   {email, code}` returns a session.
   * Codes are stored only as a salted SHA-256 hash, expire after 10 minutes, allow 5 wrong attempts, and a new request
     replaces the old code. Comparison uses `hmac.compare_digest`.
   * The request route always answers `202` whether or not the email is known, so it cannot be used to discover
     which emails have accounts. It is rate limited per email (one code per 30 s).
   * Mail goes through SMTP (`BASKET_SMTP_HOST`, `_PORT`, `_USER`, `_PASSWORD`, `_FROM`, STARTTLS). With no SMTP host set,
     a *console mailer* writes the code to the server log, so the app works on a laptop with no mail server.
2. **Google sign-in.** The frontend uses Google Identity Services to get an ID token and posts it to
   `POST /api/auth/google {id_token}`. The server checks it with Google's `tokeninfo` endpoint: audience must equal
   `BASKET_GOOGLE_CLIENT_ID`, `email_verified` must be true, and the token must not be expired. Disabled (404) when no
   client id is configured.

**Sessions** are random 32-byte tokens; only their SHA-256 hash is stored, so a leaked database does not leak live
sessions. They expire after 7 days (`BASKET_SESSION_DAYS`) and `POST /api/auth/logout` revokes one.

**How accounts are linked.** The verified email address (lower-cased) is the only identity. An emailed code and Google
sign-in with the same address reach the same account; Google must report the address as verified. A disabled account
cannot sign in. Staff and manager accounts are created by a manager (or the bootstrap list), never by signing up.

**Log in vs sign up.** Both the emailed code and Google take a `mode`. *Log in* refuses an email with no account (404,
"sign up first") and keeps the code valid so the same code can be used to sign up; *sign up* creates a customer, or
just logs in if the account exists. The role always comes from the stored account (or `BASKET_MANAGER_EMAILS`) through one
shared function, so codes and Google can never disagree about who is a manager.

**Demo sign-in** (`BASKET_MOCK_LOGIN=1` only): `mock-manager@example.com`, `mock-staff@example.com`, or the customer
account for any existing member number, created on first use and audited as `MOCK_SIGN_IN`.

**Choosing a member number.** Every shopper sign-up (new or existing account) lands on the member page. An account with
a number can keep it or switch (one transaction, so a taken number keeps the old link). Otherwise the shopper can either:

* **claim an existing number** that no real account holds (the unused `member<ID>@example.com` placeholder is removed), or
* **join as a new member**: the next free number is added to the `members` directory (and re-added after a CSV re-import).

**Trade-off.** The data has no emails, so nothing proves a shopper owns a number: anyone can claim an unclaimed one and
see its purchase history. Limits: one choice per account, audited, and a manager can unlink it. A real shop would require
proof (a code printed on the loyalty card, or staff approval).

### Matching emails to the dataset's members

The CSV has member numbers but no emails. `python main.py user seed-customers` gives every member a placeholder,
`member<ID>@example.com` (`example.com` is reserved by RFC 2606, so nothing sent to it reaches a real person). A manager
can also set a customer's real email (`PATCH /api/users/{id}`).

## 3. Fixing malformed data (manager)

* **Quarantine instead of silent drops.** The cleaner used to discard rows with a missing value, a bad member number or
  an unreadable date. It now also returns those rows with the reason; the import stores them in `rejected_rows`.
  The manager sees them (`GET /api/data-issues`), corrects the fields and re-submits (`POST /api/data-issues/{id}/fix`),
  which runs the same validation as the importer and adds the line to the database, or discards them.
* **Suspected duplicate item names.** `GET /api/data-issues/items` lists pairs of item names that are near-identical
  (string similarity, e.g. `yoghurt` / `yogurt`, `whole milk` / `whole  milk.`), with how many baskets use each.
  `POST /api/items/merge {source, target}` moves every basket line onto the target (adding quantities where a basket
  has both) and deletes the source name.
* **Existing edit routes** (quantity, date, delete, rename) become manager-only; adding a line stays open to staff.
* **Audit log.** Every write records who did it, what, and when (`GET /api/audit`), so manager edits are traceable.
* Quarantine survives nothing: re-importing the CSV rebuilds it from the file. Users, sessions, deals and the audit log
  are kept across re-imports.

## 4. Deals that help shoppers and the shop

The dataset has no prices or margins, so deals are expressed as a percentage off and their value is estimated from
basket behaviour, not money. Every number shown is labelled as an estimate.

Deal types the engine proposes (`GET /api/deals/suggestions`, manager):

| Type | Idea | Built from |
|---|---|---|
| `bundle` | Buy A, get B at x% off | Pairs with lift > 1 and enough shared baskets (the co-occurrence graph). |
| `slow_mover` | A rarely bought item discounted next to a popular partner | Least-bought items whose strongest partner is a hub item. |
| `winback` | A lapsed member gets money off their favourite item | Members whose last basket is long before the latest date in the data. |

**How big a discount?** The shop gains most from a deal that changes behaviour, not one that pays people for what
they already do. So the discount on B *falls* as confidence(A→B) rises (people who buy A already buy B: little need to
pay them) and *rises* with lift (the link is real, so a nudge is likely to work):

    discount = clamp(round_to_5(max_discount × (1 − confidence) × min(lift, 2) / 2), 5 %, max_discount)

**Value estimates per bundle deal:**
* *reach*: baskets that contained A but not B, i.e. the chances to make an extra sale of B;
* *shopper benefit*: the share of A-buyers who already buy B and simply save money (confidence);
* *market benefit*: reach × confidence, the extra B sales expected if the deal converts like existing behaviour.

**Personalised deals (customer).** `GET /api/me/deals` ranks the published deals for one member:
relevance = share of the member's baskets that contain the trigger item, plus a bonus when the discounted item is one
they already buy (a saving for them) or one the graph recommends from their history (a new item for the shop).
Members with no history see the deals with the widest reach.

Managers publish suggestions as live deals (`POST /api/deals`), pause or end them (`PATCH /api/deals/{id}`); staff see
the live list so they can mention deals at the till.

## 5. More ideas (not built yet)

* "Basket completion" at the till: staff type the items scanned so far and see the top recommendation plus any live deal.
* Deal performance: after a deal starts, compare the attach rate of B in baskets with A before and after.
* Seasonal deals from monthly activity (items whose share peaks in a month).
* Customer data export / delete-my-account (GDPR rights) from the customer page.
* Rate limits backed by the database (they are in memory now, so they reset on restart and are per process).
