"""Apply supabase/migrations/*.sql to your Supabase database from the terminal.

    python -m scripts.migrate_supabase --status        # show what is applied / pending (changes nothing)
    python -m scripts.migrate_supabase                 # apply everything pending, in order
    python -m scripts.migrate_supabase --only 004 005  # apply just these (by number prefix)

Needs SUPABASE_DB_URL in backend/.env: the Postgres connection string (NOT the service-role key).
Supabase dashboard > Connect > "Session pooler" > URI. Replace [YOUR-PASSWORD] with your database password.
Every migration is written to be safe to run twice, and each file runs in its own transaction: a failure rolls that file back.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parents[1]
MIGRATIONS = BACKEND.parent / "supabase" / "migrations"
load_dotenv(BACKEND / ".env")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true", help="only show applied and pending migrations")
    ap.add_argument("--only", nargs="+", metavar="NUM", help="apply only migrations whose file name starts with these numbers")
    args = ap.parse_args(argv)

    url = os.getenv("SUPABASE_DB_URL", "").strip()
    if not url:
        print("SUPABASE_DB_URL is not set in backend/.env.\n"
              "Supabase dashboard > Connect > Session pooler > copy the URI, put your database password in place of [YOUR-PASSWORD],\n"
              "then add it to .env as:  SUPABASE_DB_URL=postgresql://postgres.xxxx:PASSWORD@aws-0-REGION.pooler.supabase.com:5432/postgres")
        return 2
    try:
        import psycopg
    except ImportError:
        print("The 'psycopg' package is missing. Run:  pip install -r requirements.txt")
        return 2

    files = sorted(MIGRATIONS.glob("*.sql"))
    if args.only:
        files = [f for f in files if any(f.name.startswith(n) for n in args.only)]
    if not files:
        print("No migration files found.")
        return 1

    try:
        conn = psycopg.connect(url, connect_timeout=15, autocommit=True)
    except Exception as exc:  # noqa: BLE001
        print(f"Could not connect: {type(exc).__name__}: {str(exc)[:300]}\n"
              "Check the password (special characters must be URL-encoded, e.g. @ becomes %40) and use the Session pooler URI,\n"
              "because the 'Direct connection' address only works over IPv6.")
        return 1

    with conn:
        conn.execute("create table if not exists schema_migrations (name text primary key, applied_at timestamptz not null default now())")
        done = {r[0] for r in conn.execute("select name from schema_migrations").fetchall()}
        pending = [f for f in files if f.name not in done]
        print(f"Applied: {', '.join(sorted(done)) or 'none recorded'}")
        print(f"To apply: {', '.join(f.name for f in pending) or 'nothing'}")
        if args.status:
            return 0
        for f in (files if args.only else pending):
            print(f"-> {f.name} ... ", end="", flush=True)
            try:
                with conn.transaction():
                    conn.execute(f.read_text(encoding="utf-8"))
                    conn.execute("insert into schema_migrations (name) values (%s) on conflict (name) do nothing", (f.name,))
                print("ok")
            except Exception as exc:  # noqa: BLE001
                print(f"FAILED\n   {type(exc).__name__}: {str(exc)[:400]}\n   This file was rolled back. Nothing after it was run.")
                return 1
        conn.execute("notify pgrst, 'reload schema'")
    print("Done. The API schema cache was refreshed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
