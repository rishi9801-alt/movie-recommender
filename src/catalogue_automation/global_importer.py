
from pathlib import Path
from datetime import datetime
import argparse
import json
import shutil

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]

CATALOGUE = ROOT / "data/global_catalogue.csv"
STAGING = ROOT / "data/staging/external_movies_staging.csv"
BACKUP_DIR = ROOT / "data/backups"
REPORT_DIR = ROOT / "data/import_reports"

KEYS = ["media_type", "tmdb_id"]

COLUMNS = [
    "tmdb_id",
    "media_type",
    "title",
    "original_title",
    "overview",
    "original_language",
    "origin_country",
    "genre_ids",
    "release_date",
    "year",
    "vote_average",
    "vote_count",
    "popularity",
    "poster_path",
    "backdrop_path",
]


def load_csv(path):
    if not path.exists():
        raise FileNotFoundError(path)

    return pd.read_csv(path, dtype=str).fillna("")


def validate(df, name):
    missing = set(COLUMNS) - set(df.columns)

    if missing:
        raise ValueError(
            f"{name} is missing columns: {sorted(missing)}"
        )

    df = df[COLUMNS].copy()

    df["tmdb_id"] = df["tmdb_id"].str.strip()
    df["media_type"] = df["media_type"].str.strip().str.lower()

    invalid = (
        ~df["tmdb_id"].str.fullmatch(r"\d+", na=False)
        | ~df["media_type"].isin(["movie", "tv"])
        | df["title"].str.strip().eq("")
    )

    if invalid.any():
        raise ValueError(
            f"{name} contains {int(invalid.sum())} invalid records."
        )

    duplicates = df.duplicated(KEYS)

    if duplicates.any():
        raise ValueError(
            f"{name} contains {int(duplicates.sum())} duplicate identities."
        )

    return df


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--input",
        type=Path,
        default=STAGING,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply approved additions to the main catalogue.",
    )

    args = parser.parse_args()

    print("Loading catalogue...")
    existing = validate(load_csv(CATALOGUE), "Catalogue")

    print("Loading staging records...")
    incoming = validate(load_csv(args.input), "Staging")

    existing_keys = set(
        zip(existing["media_type"], existing["tmdb_id"])
    )

    incoming_keys = list(
        zip(incoming["media_type"], incoming["tmdb_id"])
    )

    new_mask = [
        key not in existing_keys
        for key in incoming_keys
    ]

    new_records = incoming.loc[new_mask].copy()

    already_present = len(incoming) - len(new_records)

    print("\nIMPORT PREVIEW")
    print("------------------------------")
    print(f"Existing records: {len(existing):,}")
    print(f"Incoming records: {len(incoming):,}")
    print(f"New records:      {len(new_records):,}")
    print(f"Already present:  {already_present:,}")
    print(f"Final total:      {len(existing) + len(new_records):,}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    report = {
        "timestamp": timestamp,
        "existing_records": len(existing),
        "incoming_records": len(incoming),
        "new_records": len(new_records),
        "already_present": already_present,
        "applied": False,
    }

    if not args.apply:
        report["mode"] = "dry_run"
        print("\nDry-run only. Catalogue unchanged.")

    else:
        if new_records.empty:
            print("\nNothing new to import.")

        else:
            BACKUP_DIR.mkdir(parents=True, exist_ok=True)

            backup = BACKUP_DIR / (
                f"global_catalogue_{timestamp}.csv"
            )

            shutil.copy2(CATALOGUE, backup)

            updated = pd.concat(
                [existing, new_records],
                ignore_index=True,
            )

            # Final uniqueness check.
            if updated.duplicated(KEYS).any():
                raise ValueError("Duplicate identities detected.")

            temp = CATALOGUE.with_suffix(".tmp")

            updated.to_csv(
                temp,
                index=False,
                encoding="utf-8-sig",
            )

            temp.replace(CATALOGUE)

            report["applied"] = True
            report["mode"] = "apply"
            report["backup"] = str(backup)

            print(f"\nImported {len(new_records):,} records.")
            print(f"Backup: {backup}")

    report_path = REPORT_DIR / f"import_{timestamp}.json"

    report_path.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8",
    )

    print(f"\nReport: {report_path}")


if __name__ == "__main__":
    main()
