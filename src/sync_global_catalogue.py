
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from src.tmdb_config import get_token, tmdb_get


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"

OUTPUT = DATA_DIR / "global_catalogue.csv"
CHECKPOINT = DATA_DIR / "global_catalogue_checkpoint.json"

MEDIA_TYPES = ["movie", "tv"]
SORT_OPTIONS = ["popularity.desc", "vote_count.desc"]

COLUMNS = [
    "tmdb_id", "media_type", "title", "original_title",
    "overview", "original_language", "origin_country",
    "genre_ids", "release_date", "year", "vote_average",
    "vote_count", "popularity", "poster_path", "backdrop_path",
]


def load_checkpoint():
    if not CHECKPOINT.exists():
        return {}
    try:
        return json.loads(CHECKPOINT.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def save_checkpoint(checkpoint):
    temp = CHECKPOINT.with_suffix(".tmp")
    temp.write_text(json.dumps(checkpoint, indent=2), encoding="utf-8")
    temp.replace(CHECKPOINT)


def load_existing_ids():
    if not OUTPUT.exists() or OUTPUT.stat().st_size == 0:
        return set()

    df = pd.read_csv(
        OUTPUT,
        usecols=["tmdb_id", "media_type"],
        dtype=str,
    )
    return set(zip(df["media_type"], df["tmdb_id"]))


def convert_record(item, media_type):
    if media_type == "movie":
        title = item.get("title") or ""
        original_title = item.get("original_title") or ""
        release_date = item.get("release_date") or ""
    else:
        title = item.get("name") or ""
        original_title = item.get("original_name") or ""
        release_date = item.get("first_air_date") or ""

    return {
        "tmdb_id": str(item.get("id") or ""),
        "media_type": media_type,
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


def fetch_page(media_type, sort_by, page):
    params = {
        "include_adult": "false",
        "include_video": "false",
        "language": "en-US",
        "sort_by": sort_by,
        "page": page,
    }

    data = tmdb_get(
        f"discover/{media_type}",
        params=params,
        timeout=12,
    )

    return page, data.get("results", []), data.get("total_pages", 0)


def import_stream(
    media_type,
    sort_by,
    max_pages,
    workers,
    existing_ids,
    checkpoint,
):
    stream_key = f"{media_type}|{sort_by}"
    completed = set(checkpoint.get(stream_key, []))

    pending = [
        page for page in range(1, max_pages + 1)
        if page not in completed
    ]

    print(f"\nStarting: {media_type} / {sort_by}")
    print(f"Remaining pages: {len(pending)}")

    imported = 0
    batch = []

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(fetch_page, media_type, sort_by, page): page
            for page in pending
        }

        for future in as_completed(futures):
            page = futures[future]

            try:
                _, records, total_pages = future.result()

                for item in records:
                    record = convert_record(item, media_type)
                    identity = (media_type, record["tmdb_id"])

                    if not record["tmdb_id"] or not record["title"]:
                        continue

                    if identity in existing_ids:
                        continue

                    existing_ids.add(identity)
                    batch.append(record)

                completed.add(page)

                print(
                    f"Page {page}: {len(records)} found | "
                    f"New records queued: {len(batch)}"
                )

            except Exception as error:
                print(f"Page {page} failed: {error}")

    if batch:
        pd.DataFrame(batch, columns=COLUMNS).to_csv(
            OUTPUT,
            mode="a",
            index=False,
            header=not OUTPUT.exists() or OUTPUT.stat().st_size == 0,
            encoding="utf-8-sig",
        )
        imported = len(batch)

    checkpoint[stream_key] = sorted(completed)
    save_checkpoint(checkpoint)

    print(f"Imported: {imported:,}")
    print(f"Completed pages: {len(completed)}")

    return imported


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--pages", type=int, default=10)
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--media", nargs="+", choices=["movie", "tv"],
                        default=MEDIA_TYPES)

    args = parser.parse_args()

    if not get_token():
        raise SystemExit("TMDB token is missing.")

    if not 1 <= args.pages <= 1000:
        raise SystemExit("Pages must be between 1 and 1000.")

    if not 1 <= args.workers <= 100:
        raise SystemExit("Workers must be between 1 and 100.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    checkpoint = load_checkpoint()
    existing_ids = load_existing_ids()

    print("=" * 55)
    print("CINEMATCH FAST GLOBAL CATALOGUE IMPORTER")
    print("=" * 55)
    print(f"Existing records: {len(existing_ids):,}")
    print(f"Workers: {args.workers}")
    print(f"Pages per stream: {args.pages}")

    total = 0

    for media_type in args.media:
        for sort_by in SORT_OPTIONS:
            total += import_stream(
                media_type,
                sort_by,
                args.pages,
                args.workers,
                existing_ids,
                checkpoint,
            )

    print("\nIMPORT FINISHED")
    print(f"New records: {total:,}")
    print(f"Total catalogue records: {len(existing_ids):,}")
    print(f"Saved to: {OUTPUT}")


if __name__ == "__main__":
    main()
