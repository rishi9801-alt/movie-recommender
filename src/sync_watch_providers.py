
import argparse
import sqlite3
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from src.tmdb_config import tmdb_get
import time

ROOT = Path(__file__).resolve().parent.parent
MOVIES_FILE = ROOT / "data" / "movies.csv"
DB_FILE = ROOT / "data" / "watch_providers.db"


def connect_db():
    conn = sqlite3.connect(DB_FILE, timeout=60)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")

    conn.execute("""
        CREATE TABLE IF NOT EXISTS sync_status (
            movie_id INTEGER PRIMARY KEY,
            title TEXT,
            status TEXT,
            last_checked TEXT,
            error TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS providers (
            movie_id INTEGER,
            movie_title TEXT,
            country_code TEXT,
            provider_id INTEGER,
            provider_name TEXT,
            logo_path TEXT,
            availability_type TEXT,
            display_priority INTEGER,
            link TEXT,
            PRIMARY KEY (
                movie_id,
                country_code,
                provider_id,
                availability_type
            )
        )
    """)

    conn.commit()
    return conn


def fetch_movie(movie_id, title):
    max_attempts = 6

    for attempt in range(max_attempts):
        try:
            data = tmdb_get(
                f"movie/{movie_id}/watch/providers"
            )

            countries = data.get("results", {})
            rows = []

            for country_code, country_data in countries.items():
                link = country_data.get("link", "")

                for category in (
                    "flatrate", "free", "ads", "rent", "buy"
                ):
                    for provider in country_data.get(category, []):
                        rows.append((
                            movie_id,
                            title,
                            country_code,
                            provider.get("provider_id"),
                            provider.get("provider_name"),
                            provider.get("logo_path"),
                            category,
                            provider.get("display_priority"),
                            link,
                        ))

            return movie_id, title, len(countries), rows

        except Exception as exc:
            message = str(exc).lower()

            if "too many requests" not in message:
                raise

            if attempt == max_attempts - 1:
                raise

            wait = min(5 * (2 ** attempt), 60)

            print(
                f"RATE LIMITED: {title} | "
                f"Retrying in {wait}s "
                f"({attempt + 1}/{max_attempts})",
                flush=True
            )

            time.sleep(wait)


def save_success(conn, result):
    movie_id, title, country_count, rows = result

    with conn:
        conn.execute(
            "DELETE FROM providers WHERE movie_id = ?",
            (movie_id,)
        )

        conn.executemany("""
            INSERT OR REPLACE INTO providers VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
        """, rows)

        conn.execute("""
            INSERT OR REPLACE INTO sync_status
            (movie_id, title, status, last_checked, error)
            VALUES (?, ?, 'success', datetime('now'), NULL)
        """, (movie_id, title))

    return country_count, len(rows)


def save_failure(conn, movie_id, title, error):
    with conn:
        conn.execute("""
            INSERT OR REPLACE INTO sync_status
            (movie_id, title, status, last_checked, error)
            VALUES (?, ?, 'failed', datetime('now'), ?)
        """, (movie_id, title, str(error)[:1000]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()

    if not 1 <= args.workers <= 500:
        raise ValueError("Workers must be between 1 and 500.")

    movies = pd.read_csv(MOVIES_FILE)
    movies = movies.dropna(subset=["id", "title"])
    movies["id"] = pd.to_numeric(movies["id"], errors="coerce")
    movies = movies.dropna(subset=["id"])
    movies["id"] = movies["id"].astype(int)
    movies = movies.drop_duplicates(subset=["id"])

    if args.limit > 0:
        movies = movies.head(args.limit)

    conn = connect_db()

    completed = {
        row[0]
        for row in conn.execute(
            "SELECT movie_id FROM sync_status WHERE status='success'"
        )
    }

    pending = [
        (int(movie.id), str(movie.title))
        for movie in movies.itertuples(index=False)
        if args.refresh or int(movie.id) not in completed
    ]

    total = len(pending)
    success = 0
    failed = 0
    provider_records = 0

    print(f"\nTotal catalogue: {len(movies)}")
    print(f"Already completed: {len(completed)}")
    print(f"Remaining: {total}")
    print(f"Parallel workers: {args.workers}")
    print("\nStarting parallel synchronization...\n")

    executor = ThreadPoolExecutor(max_workers=args.workers)
    futures = {
        executor.submit(fetch_movie, movie_id, title): (movie_id, title)
        for movie_id, title in pending
    }

    try:
        for future in as_completed(futures):
            movie_id, title = futures[future]

            try:
                result = future.result()
                countries, count = save_success(conn, result)

                success += 1
                provider_records += count

                print(
                    f"[{success + failed}/{total}] OK: {title} | "
                    f"{countries} countries | {count} providers",
                    flush=True
                )

            except Exception as exc:
                failed += 1
                save_failure(conn, movie_id, title, exc)

                print(
                    f"[{success + failed}/{total}] FAILED: "
                    f"{title} | {exc}",
                    flush=True
                )

    except KeyboardInterrupt:
        print("\nStopping safely. Completed results are saved.")
        for future in futures:
            future.cancel()

    finally:
        executor.shutdown(wait=False, cancel_futures=True)
        conn.close()

    print("\n========== SYNC SUMMARY ==========")
    print("Successful:", success)
    print("Failed:", failed)
    print("Provider records:", provider_records)
    print("Database:", DB_FILE)


if __name__ == "__main__":
    main()
