"""Delete tickets (and everything attached to them) from the database in .env: Supabase if configured, otherwise SQLite.

    python -m scripts.clear_tickets                 # DRY RUN: only shows what would be deleted
    python -m scripts.clear_tickets --yes           # delete ALL tickets
    python -m scripts.clear_tickets --demo --yes    # delete only the sample tickets made by seed_demo

Users, role requests and the knowledge base are never touched. Jira issues and sent emails are NOT removed (they live outside this database).
"""
from __future__ import annotations

import argparse
import sys

from app.db.repo import SQLiteRepository, get_repo

# Child tables first, tickets last. (table, column that points at the ticket)
CHILDREN = [("ticket_comments", "ticket_id"), ("ticket_feedback", "ticket_id"), ("user_notifications", "ticket_id"),
            ("notifications", "ticket_id"), ("escalations", "ticket_id"), ("ticket_responses", "ticket_id"),
            ("agent_runs", "ticket_id"), ("activity_logs", "ticket_id"), ("jira_tickets", "ticket_id"), ("inbound_emails", "ticket_id")]


def _ids(repo, demo_only: bool) -> list[str]:
    where = {"source": "demo"} if demo_only else None
    return [t["ticket_id"] for t in repo.list("tickets", where, limit=100000)]


def _delete(repo, table: str, column: str, ids: list[str]) -> int:
    if not ids:
        return 0
    if isinstance(repo, SQLiteRepository):
        n = 0
        with repo._lock:
            for i in range(0, len(ids), 500):
                chunk = ids[i:i + 500]
                n += repo._conn.execute(f"DELETE FROM {table} WHERE {column} IN ({','.join('?' * len(chunk))})", chunk).rowcount
            repo._conn.commit()
        return n
    n = 0
    for i in range(0, len(ids), 200):
        n += len(repo._sb.table(table).delete().in_(column, ids[i:i + 200]).execute().data or [])
    return n


def _count(repo, table: str, column: str, ids: list[str]) -> int:
    if not ids:
        return 0
    if isinstance(repo, SQLiteRepository):
        with repo._lock:
            return sum(repo._conn.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IN ({','.join('?' * len(ids[i:i + 500]))})", ids[i:i + 500]).fetchone()[0]
                       for i in range(0, len(ids), 500))
    return sum(repo._sb.table(table).select("*", count="exact").in_(column, ids[i:i + 200]).limit(1).execute().count or 0 for i in range(0, len(ids), 200))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="really delete (without it nothing is changed)")
    ap.add_argument("--demo", action="store_true", help="only the sample tickets made by seed_demo")
    args = ap.parse_args(argv)

    repo = get_repo()
    ids = _ids(repo, args.demo)
    print(f"Database: {repo.backend}")
    print(f"Tickets {'(sample data only) ' if args.demo else ''}found: {len(ids)}")
    if not ids:
        return 0
    for table, col in CHILDREN:
        print(f"  {table}: {_count(repo, table, col, ids)} rows")
    if not args.yes:
        print("\nDry run, nothing deleted. Add --yes to delete.")
        return 0
    for table, col in CHILDREN:
        print(f"deleted {_delete(repo, table, col, ids):>5} from {table}")
    print(f"deleted {_delete(repo, 'tickets', 'ticket_id', ids):>5} from tickets")
    print("Done. Users and the knowledge base were not touched. Jira issues are still in Jira.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
