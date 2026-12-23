
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlencode

import pandas as pd
import requests

from src.tmdb_config import get_token


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

OUTPUT = DATA_DIR / "global_catalogue.csv"
CHECKPOINT = DATA_DIR / "global_catalogue_v2_checkpoint.json"

BASE = "https://api.themoviedb.org/3"
HOST = "api.themoviedb.org"

# Previously verified working alternate route.
FALLBACK_IP = "3.175.86.103"

LANGUAGES = [
    "hi", "ta", "te", "ml", "kn", "bn", "mr", "pa", "gu",
    "or", "ur", "en", "ja", "ko", "zh", "th", "id", "ms",
    "vi", "tl", "es", "fr", "de", "it", "pt", "ru", "uk",
    "pl", "nl", "sv", "da", "no", "fi", "tr", "ar", "fa",
]

COUNTRIES = [
    "IN", "US", "GB", "JP", "KR", "CN", "FR", "DE", "IT",
    "ES", "BR", "MX", "CA", "AU", "NZ", "NG", "ZA", "TR",
    "TH", "ID", "PH", "PK", "BD", "LK", "EG", "RU",
]

DECADES = [
    ("1950", "1959"), ("1960", "1969"),
    ("1970", "1979"), ("1980", "1989"),
    ("1990", "1999"), ("2000", "2009"),
    ("2010", "2019"), ("2020", "2029"),
]

COLUMNS = [
    "tmdb_id", "media_type", "title", "original_title",
    "overview", "original_language", "origin_country",
    "genre_ids", "release_date", "year", "vote_average",
    "vote_count", "popularity", "poster_path", "backdrop_path",
]


def load_checkpoint():
    if not CHECKPOINT.exists():
        return {"completed": {}}

    data = json.loads(CHECKPOINT.read_text(encoding="utf-8"))
    data.setdefault("completed", {})
    return data


def save_checkpoint(checkpoint):
    temp = CHECKPOINT.with_suffix(".tmp")
    temp.write_text(
        json.dumps(checkpoint),
        encoding="utf-8",
    )
    temp.replace(CHECKPOINT)


def load_existing_ids():
    if not OUTPUT.exists() or OUTPUT.stat().st_size == 0:
        return set()

    df = pd.read_csv(
        OUTPUT,
        usecols=["tmdb_id", "media_type"],
        dtype=str,
    ).fillna("")

    return {
        (row.media_type, row.tmdb_id)
        for row in df.itertuples()
        if row.tmdb_id and row.media_type
    }


def convert_record(item, media):
    if media == "movie":
        title = item.get("title") or ""
        original_title = item.get("original_title") or ""
        release_date = item.get("release_date") or ""
    else:
        title = item.get("name") or ""
        original_title = item.get("original_name") or ""
        release_date = item.get("first_air_date") or ""

    return {
        "tmdb_id": str(item.get("id") or ""),
        "media_type": media,
        "title": title,
        "original_title": original_title,
        "overview": item.get("overview") or "",
        "original_language": item.get("original_language") or "",
        "origin_country": json.dumps(item.get("origin_country") or []),
        "genre_ids": json.dumps(item.get("genre_ids") or []),
        "release_date": release_date,
        "year": release_date[:4] if release_date else "",
        "vote_average": item.get("vote_average") or 0,
        "vote_count": item.get("vote_count") or 0,
        "popularity": item.get("popularity") or 0,
        "poster_path": item.get("poster_path") or "",
        "backdrop_path": item.get("backdrop_path") or "",
    }


def build_streams(media_types):
    streams = []

    for media in media_types:
        base = {
            "include_adult": "false",
            "language": "en-US",
            "sort_by": "popularity.desc",
        }

        def add(label, filters):
            streams.append((
                f"{media}|{label}",
                media,
                {**base, **filters},
            ))

        for language in LANGUAGES:
            add(f"language_{language}", {
                "with_original_language": language,
            })

        for country in COUNTRIES:
            add(f"country_{country}", {
                "with_origin_country": country,
            })

        date_field = (
            "primary_release_date"
            if media == "movie"
            else "first_air_date"
        )

        for start, end in DECADES:
            add(f"decade_{start}_{end}", {
                f"{date_field}.gte": f"{start}-01-01",
                f"{date_field}.lte": f"{end}-12-31",
            })

        add("animation", {"with_genres": "16"})
        add("documentary", {"with_genres": "99"})

        add("japanese_animation", {
            "with_original_language": "ja",
            "with_origin_country": "JP",
            "with_genres": "16",
        })

    return streams


def request_tmdb(media, params, token):
    url = f"{BASE}/discover/{media}"
    headers = {
        "Authorization": f"Bearer {token}",
        "accept": "application/json",
    }

    # Try the normal route briefly.
    try:
        response = requests.get(
            url,
            headers=headers,
            params=params,
            timeout=(2, 3),
        )

        if response.status_code == 200:
            return response.json()

        if response.status_code == 429:
            raise RuntimeError("TMDB rate limit: HTTP 429")

        if response.status_code in (401, 403):
            raise RuntimeError(
                f"TMDB authentication error: HTTP {response.status_code}"
            )

        if response.status_code >= 500:
            raise RuntimeError(
                f"TMDB server error: HTTP {response.status_code}"
            )

        response.raise_for_status()
        return response.json()

    except requests.RequestException:
        pass

    # Use one known working alternate route.
    command = [
        "curl.exe",
        "-sS",
        "--connect-timeout", "4",
        "--max-time", "8",
        "--resolve", f"{HOST}:443:{FALLBACK_IP}",
        "-G",
        url,
        "-H", f"Authorization: Bearer {token}",
        "-H", "accept: application/json",
        "--write-out", "\n%{http_code}",
    ]

    for key, value in params.items():
        command.extend(["--data-urlencode", f"{key}={value}"])

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"TMDB network error: {result.stderr[-250:]}"
        )

    try:
        body, status = result.stdout.rsplit("\n", 1)
        status = int(status)
    except (ValueError, IndexError):
        raise RuntimeError("Invalid response from TMDB.")

    if status == 429:
        raise RuntimeError("TMDB rate limit: HTTP 429")

    if status != 200:
        raise RuntimeError(f"TMDB HTTP {status}: {body[:200]}")

    data = json.loads(body)

    if "status_code" in data:
        raise RuntimeError(data.get("status_message", "TMDB API error"))

    return data


def fetch_page(key, media, params, page, token, retries):
    request_params = {**params, "page": page}

    for attempt in range(retries + 1):
        try:
            data = request_tmdb(media, request_params, token)

            return key, media, page, data.get("results", []), None

        except Exception as error:
            message = str(error)

            if attempt >= retries:
                return key, media, page, [], message

            delay = 5 if "429" in message else 2

            print(
                f"Retry {attempt + 1}/{retries}: "
                f"{key}, page {page}; waiting {delay}s"
            )
            time.sleep(delay)

    return key, media, page, [], "Unknown error"


def save_new_rows(rows):
    if not rows:
        return

    pd.DataFrame(rows, columns=COLUMNS).to_csv(
        OUTPUT,
        mode="a",
        index=False,
        header=(
            not OUTPUT.exists()
            or OUTPUT.stat().st_size == 0
        ),
        encoding="utf-8-sig",
    )


def main():
    parser = argparse.ArgumentParser(
        description="CineMatch Global Catalogue V2 - Optimized"
    )

    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument(
        "--media",
        nargs="+",
        choices=["movie", "tv"],
        default=["movie", "tv"],
    )

    args = parser.parse_args()

    if not get_token():
        raise SystemExit("TMDB token is missing.")

    if not 1 <= args.pages <= 500:
        raise SystemExit("Pages must be between 1 and 500.")

    if not 1 <= args.workers <= 24:
        raise SystemExit("Workers must be between 1 and 24.")

    if not 1 <= args.batch_size <= 100:
        raise SystemExit("Batch size must be between 1 and 100.")

    if not 0 <= args.retries <= 3:
        raise SystemExit("Retries must be between 0 and 3.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    token = get_token()
    checkpoint = load_checkpoint()
    completed = checkpoint["completed"]
    existing_ids = load_existing_ids()

    streams = build_streams(args.media)
    tasks = []

    for key, media, params in streams:
        done = set(completed.get(key, []))

        for page in range(1, args.pages + 1):
            if page not in done:
                tasks.append((key, media, params, page))

    total_tasks = len(tasks)

    print("=" * 60)
    print("CINEMATCH GLOBAL CATALOGUE V2 - OPTIMIZED")
    print("=" * 60)
    print(f"Existing records: {len(existing_ids):,}")
    print(f"Completed pages: {sum(len(v) for v in completed.values()):,}")
    print(f"Pending requests: {total_tasks:,}")
    print(f"Workers: {args.workers}")
    print(f"Batch size: {args.batch_size}")
    print(f"Retries: {args.retries}")
    print("=" * 60)

    if not tasks:
        print("All requested pages are already completed.")
        return

    imported = 0
    failed = 0
    finished = 0

    try:
        for start in range(0, total_tasks, args.batch_size):
            batch = tasks[start:start + args.batch_size]

            print(
                f"\nStarting batch "
                f"{start // args.batch_size + 1} | "
                f"{len(batch)} requests"
            )

            with ThreadPoolExecutor(
                max_workers=args.workers
            ) as executor:

                futures = [
                    executor.submit(
                        fetch_page,
                        key, media, params, page,
                        token, args.retries,
                    )
                    for key, media, params, page in batch
                ]

                for future in as_completed(futures):
                    key, media, page, records, error = future.result()
                    finished += 1

                    if error:
                        failed += 1
                        print(
                            f"FAILED {key} | Page {page} | {error}"
                        )
                        continue

                    new_rows = []

                    for item in records:
                        record = convert_record(item, media)
                        identity = (media, record["tmdb_id"])

                        if not record["tmdb_id"] or not record["title"]:
                            continue

                        if identity in existing_ids:
                            continue

                        existing_ids.add(identity)
                        new_rows.append(record)

                    save_new_rows(new_rows)

                    # Mark a page completed only after its data is saved.
                    done = set(completed.get(key, []))
                    done.add(page)
                    completed[key] = sorted(done)
                    save_checkpoint(checkpoint)

                    imported += len(new_rows)

                    print(
                        f"OK {key} | Page {page} | "
                        f"Found {len(records)} | "
                        f"New {len(new_rows)} | "
                        f"Total {len(existing_ids):,} | "
                        f"Progress {finished}/{total_tasks}"
                    )

    except KeyboardInterrupt:
        print("\nSTOP REQUESTED.")
        print("Completed pages have already been checkpointed.")
        print("Run the same command again to resume.")

    print("\n" + "=" * 60)
    print("IMPORT SESSION FINISHED")
    print(f"New records this session: {imported:,}")
    print(f"Total catalogue records: {len(existing_ids):,}")
    print(f"Failed pages: {failed}")
    print(f"Remaining requests: {total_tasks - finished:,}")
    print(f"Saved to: {OUTPUT}")
    print("=" * 60)


if __name__ == "__main__":
    main()
