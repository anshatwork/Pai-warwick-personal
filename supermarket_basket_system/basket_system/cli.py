"""One-shot command-line commands (presentation layer), built with argparse [R33].

    python main.py summary
    python main.py records --member 1000 --month 7 --save
    python main.py also-bought "whole milk" -k 5

Every command calls the same ``BasketApplication`` methods as the menu in
``ui_cli.py``, so both front ends show the same results and neither contains
SQL or algorithm code [R4]. Running with no command opens the menu.

Exit codes: 0 success, 1 a handled error (bad value, unknown record, missing
file, empty database), 2 a usage error reported by argparse itself.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pandas as pd

from .app import BasketApplication
from .auth import AuthService, normalise_email
from .config import AppConfig
from .data_cleaner import DataCleaner
from .data_fixes import DataFixService
from .deals import DealEngine, prepare_deal
from .mailer import mailer_from_env
from .placement import LayoutAdvisor
from .repository import DealRepository, RecordNotFoundError, UserRepository
from .structures import RANKINGS
from .ui_cli import UserInterface

EXIT_OK, EXIT_ERROR = 0, 1
Printer = Callable[[str], None]


def _iso_date(text: str) -> str:
    """argparse type: rejects anything that is not YYYY-MM-DD with a usage error."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid date {text!r}, expected YYYY-MM-DD") from None


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be a whole number >= 1")
    return value


def _month(text: str) -> int:
    value = int(text)
    if not 1 <= value <= 12:
        raise argparse.ArgumentTypeError("month must be from 1 to 12")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="main.py", description="Supermarket Basket Analytics System")
    parser.add_argument("--config", type=Path,
                        help="settings file (default: $BASKET_CONFIG, else config.ini)")
    parser.add_argument("--csv", type=Path, help="CSV to import instead of the one in config.ini")
    parser.add_argument("--demo", action="store_true", help="same as the 'demo' command")
    sub = parser.add_subparsers(dest="command", metavar="command")

    def command(name: str, help_text: str, table: bool = False) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text, description=help_text)
        if table:
            p.add_argument("--save", action="store_true", help="also write the result to a CSV in export_dir")
        return p

    command("menu", "open the interactive menu (the default)")
    command("demo", "import the CSV and run every feature once")
    command("import", "load or refresh the database from the CSV (replaces all edits)")
    command("summary", "headline statistics", table=True)

    p = command("records", "cleaned basket lines, optionally filtered", table=True)
    p.add_argument("--member", type=int)
    p.add_argument("--item", help="item name contains this text")
    p.add_argument("--from", dest="start", type=_iso_date, metavar="YYYY-MM-DD")
    p.add_argument("--to", dest="end", type=_iso_date, metavar="YYYY-MM-DD")
    p.add_argument("--month", type=_month, help="1-12, any year")
    p.add_argument("--year", type=int)
    p.add_argument("--min-size", type=_positive, help="smallest basket size")
    p.add_argument("--max-size", type=_positive, help="largest basket size")
    p.add_argument("--limit", type=int, default=25, help="rows to show; 0 shows all (default 25)")

    p = command("sql", "run a read-only SELECT query", table=True)
    p.add_argument("query")
    p = command("explain", "show SQLite's query plan for a SELECT (which indexes it uses)", table=True)
    p.add_argument("query")
    p = command("member", "one member's visits, baskets and most bought items", table=True)
    p.add_argument("member_id", type=_positive)

    p = command("report", "an analytics report", table=True)
    p.add_argument("name", choices=["top-items", "least-items", "members", "monthly", "daily",
                                    "basket-sizes", "repeat"])
    p.add_argument("-k", type=_positive, help="rows for top-n reports (default top_k)")

    p = command("also-bought", "items bought with ITEM, strongest association first (graph)", table=True)
    p.add_argument("item")
    p.add_argument("-k", type=_positive)
    p.add_argument("--by", choices=RANKINGS, default="excess",
                   help="ranking (default excess: shared baskets above chance)")
    p = command("recommend", "items to suggest for a basket (graph)", table=True)
    p.add_argument("items", nargs="+")
    p.add_argument("-k", type=_positive)
    p.add_argument("--by", choices=RANKINGS, default="excess")
    p = command("pairs", "top-k co-purchased pairs (graph + heap)", table=True)
    p.add_argument("-k", type=_positive)
    p.add_argument("--min-support", type=_positive)
    p.add_argument("--by", choices=[r for r in RANKINGS if r != "confidence"], default="count",
                   help="count = most common (default); excess or lift = strongest association")
    p = command("associations", "how many pairs are bought together more often than chance", table=True)
    p.add_argument("--min-support", type=_positive)
    p = command("itemsets", "frequent itemsets (Apriori)", table=True)
    p.add_argument("-k", type=_positive)
    p.add_argument("--min-support", type=_positive)
    p.add_argument("--max-size", type=_positive)
    p = command("check-pair", "are two items often bought together?")
    p.add_argument("item_a")
    p.add_argument("item_b")
    p.add_argument("--min-support", type=_positive)
    p = command("related", "items reachable from ITEM over above-chance links (BFS)", table=True)
    p.add_argument("item")
    p.add_argument("--depth", type=_positive, default=2)
    p.add_argument("--min-weight", type=_positive, help="fewest shared baskets per link (default related_min_weight)")
    p.add_argument("--all-edges", action="store_true", help="also follow pairs that are below chance")
    p = command("hubs", "items with the most distinct partners (degree)", table=True)
    p.add_argument("-k", type=_positive)
    p = command("clusters", "groups of connected items (DFS)", table=True)
    p.add_argument("--min-weight", type=_positive, required=True)
    p.add_argument("--above-chance", action="store_true", help="only join items with lift > 1")
    command("graph-stats", "size and density of the co-occurrence graph", table=True)

    p = command("charts", "save every chart as PNG")
    p.add_argument("--focus", help="centre the network chart on this item")
    p = command("export", "write the full report")
    p.add_argument("format", choices=["excel", "csv"])

    p = command("add", "add an item to a member's basket on a date")
    p.add_argument("member", type=_positive)
    p.add_argument("date", type=_iso_date)
    p.add_argument("item")
    p.add_argument("--quantity", type=_positive, default=1)
    p = command("set-quantity", "change the quantity of an item in a basket")
    p.add_argument("transaction", type=int)
    p.add_argument("item")
    p.add_argument("quantity", type=_positive)
    p = command("rename", "rename an item everywhere")
    p.add_argument("old")
    p.add_argument("new")
    p = command("move", "change the date of a basket")
    p.add_argument("transaction", type=int)
    p.add_argument("date", type=_iso_date)
    p = command("remove-item", "delete one item from a basket")
    p.add_argument("transaction", type=int)
    p.add_argument("item")
    p = command("delete-basket", "delete a whole basket")
    p.add_argument("transaction", type=int)
    p.add_argument("--yes", action="store_true", help="required: confirms the deletion")
    p = command("basket", "show one basket", table=True)
    p.add_argument("transaction", type=int)

    p = command("user", "manage sign-in accounts (see docs/ROLES_LOGIN_DEALS.md)")
    users = p.add_subparsers(dest="user_command", metavar="action", required=True)
    u = users.add_parser("add", help="create an account")
    u.add_argument("email")
    u.add_argument("--role", choices=["customer", "staff", "manager"], default="staff")
    u.add_argument("--member", type=_positive, help="member number (customers)")
    users.add_parser("list", help="list accounts")
    users.add_parser("seed-customers", help="give every member a member<ID>@example.com account")
    u = users.add_parser("token", help="print a session token for an account (for scripts)")
    u.add_argument("email")
    u = users.add_parser("set", help="change an account's role, email or member, or disable it")
    u.add_argument("email")
    u.add_argument("--role", choices=["customer", "staff", "manager"])
    u.add_argument("--new-email")
    u.add_argument("--member", type=_positive, help="link this member number")
    u.add_argument("--unlink", action="store_true", help="remove the member number")
    u.add_argument("--disable", action="store_true")
    u.add_argument("--enable", action="store_true")
    u = users.add_parser("member", help="a customer claims member N, or joins as a new member if N is left out")
    u.add_argument("email")
    u.add_argument("member", type=_positive, nargs="?")

    p = command("audit", "who changed what, newest first")
    p.add_argument("-k", type=_positive, default=50, help="entries to show (default 50)")

    # ---- fixing malformed data (docs/ROLES_LOGIN_DEALS.md section 3)
    p = command("issues", "rows the last import rejected", table=True)
    p.add_argument("--status", choices=["open", "fixed", "discarded"], default="open")
    p = command("fix-row", "add a rejected row with corrected values")
    p.add_argument("row", type=int)
    p.add_argument("member", type=_positive)
    p.add_argument("date", type=_iso_date)
    p.add_argument("item")
    p.add_argument("--quantity", type=_positive, default=1)
    p = command("discard-row", "mark a rejected row as discarded")
    p.add_argument("row", type=int)
    p = command("similar-items", "item names that look like duplicates", table=True)
    p.add_argument("--min-similarity", type=float, default=0.85)
    p = command("merge", "move every line of SOURCE onto TARGET and delete SOURCE")
    p.add_argument("source")
    p.add_argument("target")
    p.add_argument("--yes", action="store_true", help="required: confirms the merge")

    # ---- deals (section 4)
    p = command("deals", "suggest, publish and manage deals")
    deals = p.add_subparsers(dest="deals_command", metavar="action", required=True)
    d = deals.add_parser("suggest", help="deal suggestions from the graph")
    d.add_argument("--kind", choices=["bundle", "slow_mover", "winback"], default="bundle")
    d.add_argument("-k", type=_positive, default=10)
    d = deals.add_parser("list", help="published deals")
    d.add_argument("--status", choices=["active", "paused", "ended"], default="active")
    d = deals.add_parser("publish", help="publish a deal")
    d.add_argument("kind", choices=["bundle", "slow_mover", "winback"])
    d.add_argument("target", help="the discounted item")
    d.add_argument("--trigger", help="the item that unlocks it (bundle, slow_mover)")
    d.add_argument("--discount", type=_positive, required=True, help="percent off, 1-90")
    d.add_argument("--title")
    d = deals.add_parser("set", help="pause, end or resume a deal, or change its discount")
    d.add_argument("deal", type=int)
    d.add_argument("--status", choices=["active", "paused", "ended"])
    d.add_argument("--discount", type=_positive)
    d = deals.add_parser("for-member", help="live deals ranked for one member")
    d.add_argument("member", type=_positive)
    d.add_argument("-k", type=_positive, default=5)

    # ---- store layout (section 5)
    p = command("layout", "which items to shelve together: zones, pairs and anchors")
    p.add_argument("--min-co", type=_positive, default=20, help="fewest shared baskets (default 20)")
    p.add_argument("--min-lift", type=float, default=1.1)
    p.add_argument("--zone-size", type=int, default=6, help="most items in a zone (default 6)")
    p.add_argument("-k", type=_positive, default=10, help="pairs to show")
    return parser


def _known(app: BasketApplication, *items: str) -> list[str]:
    """Normalise names like the cleaner did and fail on unknown ones, so 'no such
    product' is an error rather than an empty table (same rule as the API)."""
    names = [DataCleaner.normalise_item(i) for i in items]
    missing = [n for n in names if n not in app.algorithms.graph]
    if missing:
        raise RecordNotFoundError(f"Unknown item(s): {', '.join(missing)}")
    return names


def _table(app: BasketApplication, args: argparse.Namespace) -> pd.DataFrame | None:
    """Commands that produce a table. Returns None if the command is not one of them."""
    an, alg, repo, cfg = app.analytics, app.algorithms, app.repo, app.config
    k = getattr(args, "k", None) or cfg.top_k
    support = getattr(args, "min_support", None)
    reports = {"top-items": lambda: an.most_frequent_items(k), "least-items": lambda: an.least_frequent_items(k),
               "members": lambda: an.most_active_members(k), "monthly": lambda: an.activity("month"),
               "daily": lambda: an.activity("day"), "basket-sizes": an.basket_size_distribution,
               "repeat": lambda: an.repeat_purchase_rate(k)}
    tables = {
        "summary": an.overview,
        "records": lambda: repo.filter_lines(
            member_id=args.member, item=args.item, start=args.start, end=args.end, month=args.month,
            year=args.year, min_size=args.min_size, max_size=args.max_size, limit=args.limit or None),
        "sql": lambda: repo.run_select(args.query),
        "explain": lambda: repo.explain(args.query),
        "member": lambda: repo.member_profile(args.member_id),
        "report": lambda: reports[args.name](),
        "also-bought": lambda: alg.also_bought(_known(app, args.item)[0], k, args.by),
        "recommend": lambda: alg.recommend(_known(app, *args.items), k, args.by),
        "pairs": lambda: alg.top_pairs(k, support or cfg.min_pair_support, args.by),
        "associations": lambda: alg.association_summary(support or cfg.min_pair_support),
        "itemsets": lambda: alg.frequent_itemsets(support or cfg.min_itemset_support,
                                                  args.max_size or cfg.max_itemset_size, k),
        "related": lambda: alg.related_items_bfs(_known(app, args.item)[0], args.depth,
                                                 args.min_weight or cfg.related_min_weight, not args.all_edges),
        "hubs": lambda: alg.hub_items(k),
        "clusters": lambda: alg.product_clusters(args.min_weight, args.above_chance),
        "graph-stats": alg.graph_stats,
        "basket": lambda: repo.get_basket(args.transaction),
    }
    run = tables.get(args.command)
    return None if run is None else run()


def _edit(app: BasketApplication, args: argparse.Namespace, out: Printer) -> bool:
    """CRUD commands. Returns False if the command is not one of them."""
    # Edits go through app, which updates the graph in place (same as the menu).
    if args.command == "add":
        tx = app.add_item(args.member, args.date, args.item, args.quantity)
        out(f"Saved in basket {tx}.")
    elif args.command == "set-quantity":
        app.update_quantity(args.transaction, args.item, args.quantity)
    elif args.command == "rename":
        app.rename_item(args.old, args.new)
    elif args.command == "move":
        app.move_basket_date(args.transaction, args.date)
    elif args.command == "remove-item":
        app.delete_item(args.transaction, args.item)
    elif args.command == "delete-basket":
        if not args.yes:
            raise ValueError("delete-basket needs --yes to confirm; it cannot be undone")
        app.delete_basket(args.transaction)
    else:
        return False
    out("Done.")
    return True


def run_demo(app: BasketApplication, csv: Path | None, out: Printer = print) -> None:
    """Runs every feature once; handy for screenshots and report evidence."""
    report = app.import_csv(csv)
    out(f"Cleaning report: {report.as_dict()}")
    out(f"\nOverview\n{app.analytics.overview().to_string(index=False)}")
    cfg = app.config
    alg = app.algorithms
    out(f"\nTop pairs by count (graph + heap)\n{alg.top_pairs(3, cfg.min_pair_support).to_string(index=False)}")
    out(f"\nStrongest associations (shared baskets above chance)\n"
        f"{alg.top_pairs(3, cfg.min_pair_support, by='excess').to_string(index=False)}")
    out(f"\nPairs above chance\n{alg.association_summary(cfg.min_pair_support).to_string(index=False)}")
    top_item = app.analytics.most_frequent_items(1)["item_name"].iloc[0]
    out(f"\nAlso bought with '{top_item}' (above chance first)\n{alg.also_bought(top_item, 5).to_string(index=False)}")
    itemsets = app.algorithms.frequent_itemsets(cfg.min_itemset_support, cfg.max_itemset_size, 5)
    out(f"\nFrequent itemsets (Apriori)\n{itemsets.to_string(index=False)}")
    out(f"\nTimings (s): { {k: round(v, 4) for k, v in app.algorithms.timings.items()} }")
    for path in app.generate_all_charts():
        out(f"chart: {path}")
    out(f"excel: {app.exporter.to_excel(app.full_report(), 'basket_report')}")


def _user(app: BasketApplication, args: argparse.Namespace, out: Printer) -> None:
    """Account commands. Whoever can run the CLI can already edit the database
    file, so these need no sign-in."""
    auth = AuthService(UserRepository(app.db), mailer_from_env())
    if args.user_command == "add":
        user = auth.add_user(args.email, args.role, member_id=args.member)
        out(f"Added {user['email']} as {user['role']} (user {user['user_id']}).")
    elif args.user_command == "list":
        rows = auth.users.list_users()
        out(pd.DataFrame(rows).to_string(index=False) if rows else "(no accounts)")
    elif args.user_command == "seed-customers":
        out(f"Created {auth.seed_customers()} customer accounts.")
    elif args.user_command == "token":
        out(auth.issue_session(args.email).token)
    else:
        user = auth.users.find_user_by_email(normalise_email(args.email))
        if user is None:
            raise RecordNotFoundError(f"No account for {args.email}")
        if args.user_command == "member":
            user = auth.choose_member(user, args.member)
            out(f"{user['email']} is member {user['member_id']}.")
            return
        if args.disable and args.enable:
            raise ValueError("Use --disable or --enable, not both")
        if args.member and args.unlink:
            raise ValueError("Use --member or --unlink, not both")
        changes = {"role": args.role, "email": normalise_email(args.new_email) if args.new_email else None,
                   "active": False if args.disable else True if args.enable else None}
        if args.member or args.unlink:
            changes["member_id"] = args.member  # None with --unlink
        auth.users.update_user(user["user_id"], **{k: v for k, v in changes.items()
                                                    if v is not None or k == "member_id"})
        if args.disable:
            auth.users.delete_sessions_for(user["user_id"])
        auth.audit(None, "UPDATE_USER", f"user_id={user['user_id']} via CLI")
        user = auth.users.get_user(user["user_id"])
        out(f"{user['email']}: role={user['role']} member={user['member_id']} active={bool(user['active'])}")


def _manage(app: BasketApplication, args: argparse.Namespace, out: Printer) -> bool:
    """Manager commands for data fixes, deals and layout. The CLI needs no
    sign-in (whoever runs it can edit the database file); its writes are
    audited with no user. Returns False if the command is not one of them."""
    repo, auth = app.repo, AuthService(UserRepository(app.db), mailer_from_env())
    deal_repo, fixes = DealRepository(app.db), DataFixService(app.repo)

    def table(rows: list[dict] | pd.DataFrame) -> None:
        df = pd.DataFrame(rows)
        out("(no rows)" if df.empty else df.to_string(index=False))
        if getattr(args, "save", False) and not df.empty:
            out(f"saved {app.exporter.to_csv(df, args.command.replace('-', '_'))}")

    if args.command == "issues":
        counts = repo.rejected_counts()
        out(f"open {counts['open']}, fixed {counts['fixed']}, discarded {counts['discarded']}")
        table(repo.rejected_rows(args.status))
    elif args.command == "fix-row":
        tx = fixes.fix_rejected(args.row, args.member, args.date, args.item, args.quantity)
        auth.audit(None, "FIX_REJECTED_ROW", f"row={args.row} -> tx={tx} via CLI")
        out(f"Added as basket {tx}.")
    elif args.command == "discard-row":
        repo.get_rejected(args.row)
        fixes.discard_rejected(args.row)
        auth.audit(None, "DISCARD_REJECTED_ROW", f"row={args.row} via CLI")
        out("Discarded.")
    elif args.command == "similar-items":
        table(fixes.similar_items(args.min_similarity))
    elif args.command == "merge":
        if not args.yes:
            raise ValueError("merge needs --yes to confirm; it cannot be undone")
        moved = repo.merge_items(args.source, args.target)
        auth.audit(None, "MERGE_ITEMS", f"{args.source!r} -> {args.target!r} lines={moved} via CLI")
        out(f"Moved {moved} basket lines.")
    elif args.command == "deals":
        _deals(app, args, out, auth, deal_repo, table)
    elif args.command == "layout":
        report = LayoutAdvisor(app.algorithms.graph).report(args.min_co, args.min_lift, args.zone_size, args.k)
        out(f"{report['candidate_links']} pairs, {len(report['zones'])} zones covering "
            f"{report['items_in_zones']} of {report['items']} items ({report['baskets']} baskets)")
        out("\nAnchors")
        table(report["anchors"])
        out("\nZones")
        table([{"zone": z["zone"], "mean_lift": z["mean_lift"], "items": ", ".join(z["items"])}
               for z in report["zones"]])
        out("\nStrongest pairs")
        table(report["pairs"])
    else:
        return False
    app.algorithms.invalidate()  # fixes and merges change baskets
    return True


def _deals(app, args, out, auth, deal_repo, table) -> None:
    engine = DealEngine(app.algorithms.graph, app.repo)
    if args.deals_command == "suggest":
        table([{k: v for k, v in d.items() if k != "why"} for d in engine.suggestions(args.kind, args.k)])
    elif args.deals_command == "list":
        table(deal_repo.list_deals(args.status))
    elif args.deals_command == "publish":
        deal = prepare_deal(args.kind, args.target, args.discount, set(app.repo.item_names()),
                            args.trigger, args.title)
        deal_id = deal_repo.create_deal(deal, None, auth.now())
        auth.audit(None, "PUBLISH_DEAL", f"deal={deal_id} {deal['title']!r} via CLI")
        out(f"Published deal {deal_id}: {deal['title']}")
    elif args.deals_command == "set":
        if args.status is None and args.discount is None:
            raise ValueError("Give --status and/or --discount")
        if args.discount is not None and args.discount > 90:
            raise ValueError("Discount must be from 1 to 90 percent")
        deal_repo.update_deal(args.deal, args.status, args.discount)
        auth.audit(None, "UPDATE_DEAL", f"deal={args.deal} status={args.status} discount={args.discount} via CLI")
        deal = deal_repo.get_deal(args.deal)
        out(f"Deal {deal['deal_id']}: {deal['status']}, {deal['discount_pct']}% off")
    else:
        if not app.repo.member_item_counts(args.member)[0]:
            raise RecordNotFoundError(f"Member {args.member} has no baskets")
        table([{k: d[k] for k in ("deal_id", "title", "relevance", "reason")}
               for d in engine.for_member(args.member, deal_repo.list_deals("active"), args.k)])


def dispatch(app: BasketApplication, args: argparse.Namespace, out: Printer) -> None:
    """Runs one parsed command. Raises ValueError etc.; main() turns those into exit codes."""
    if args.command == "user":
        _user(app, args, out)
        return
    if args.command == "audit":
        rows = UserRepository(app.db).audit_entries(args.k)
        for row in rows:  # CLI changes have no signed-in user
            row["user_id"], row["email"] = row["user_id"] or "-", row["email"] or "CLI"
        out(pd.DataFrame(rows).to_string(index=False) if rows else "(no entries)")
        return
    if args.command == "import":
        for key, value in app.import_csv(args.csv).as_dict().items():
            out(f"{key:<24}{value}")
        return
    if not app.has_data():
        raise ValueError("the database is empty: run 'python main.py import' first")
    table = _table(app, args)
    if table is not None:
        out("(no rows)" if table.empty else table.to_string(index=False))
        if args.save:
            name = f"report_{args.name}" if args.command == "report" else args.command
            out(f"saved {app.exporter.to_csv(table, name.replace('-', '_'))}")
    elif args.command == "check-pair":
        support = args.min_support or app.config.min_pair_support
        item_a, item_b = _known(app, args.item_a, args.item_b)
        for key, value in app.algorithms.pair_check(item_a, item_b, support).items():
            out(f"{key:<24}{value}")
    elif args.command == "charts":
        for path in app.generate_all_charts(focus_item=args.focus):
            out(f"saved {path}")
    elif args.command == "export":
        if args.format == "excel":
            out(f"saved {app.exporter.to_excel(app.full_report(), 'basket_report')}")
        else:
            for name, df in app.full_report().items():
                out(f"saved {app.exporter.to_csv(df, name)}")
    elif not _manage(app, args, out):
        _edit(app, args, out)


def main(argv: list[str] | None = None, out: Printer = print,
         err: Printer = lambda text: print(text, file=sys.stderr)) -> int:
    """Parse ``argv`` (default: sys.argv), run the command and return the exit code."""
    args = build_parser().parse_args(argv)
    command = "demo" if args.demo else (args.command or "menu")
    args.command = command
    app = BasketApplication(AppConfig.load(args.config))
    try:
        app.logger.action(f"CLI {command}")
        if command == "demo":
            run_demo(app, args.csv, out)
        elif command == "menu":
            if args.csv:
                app.import_csv(args.csv)
            UserInterface(app).run()
        else:
            dispatch(app, args, out)
        return EXIT_OK
    except (ValueError, RecordNotFoundError, FileNotFoundError) as exc:
        app.logger.warning(f"CLI {command}: {exc}")
        err(f"error: {exc}")
        return EXIT_ERROR
    finally:
        app.close()
