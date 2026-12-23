
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
AUTOMATION_DIR = ROOT / "src" / "catalogue_automation"

STAGE_SCRIPT = AUTOMATION_DIR / "stage_external_movies.py"
IMPORT_SCRIPT = AUTOMATION_DIR / "global_importer.py"

CATALOGUE = ROOT / "data" / "global_catalogue.csv"
STAGING = ROOT / "data" / "staging" / "external_movies_staging.csv"
STAGE_REPORT = ROOT / "data" / "staging" / "external_movies_validation.json"

REPORT_DIR = ROOT / "data" / "automation_reports"

REQUIRED_COLUMNS = [
    "tmdb_id", "media_type", "title", "original_title",
    "overview", "original_language", "origin_country",
    "genre_ids", "release_date", "year", "vote_average",
    "vote_count", "popularity", "poster_path", "backdrop_path",
]


def run_script(script: Path, *args: str) -> None:
    if not script.exists():
        raise FileNotFoundError(f"Required script not found: {script}")

    command = [sys.executable, str(script), *args]

    print(f"\nRunning: {script.name}")
    subprocess.run(command, cwd=ROOT, check=True)


def validate_staging() -> dict:
    print("\nRunning safety checks...")

    if not STAGING.exists():
        raise FileNotFoundError("Staging catalogue was not created.")

    df = pd.read_csv(STAGING, dtype=str).fillna("")

    missing_columns = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing_columns:
        raise ValueError(f"Missing columns: {sorted(missing_columns)}")

    if df.empty:
        return {
            "records": 0,
            "safe": True,
            "message": "No new records to import.",
        }

    invalid_ids = ~df["tmdb_id"].str.fullmatch(r"\d+", na=False)
    invalid_types = ~df["media_type"].isin(["movie", "tv"])
    missing_titles = df["title"].str.strip().eq("")
    duplicate_ids = df.duplicated(["media_type", "tmdb_id"])

    missing_dates = df["release_date"].str.strip().eq("")
    missing_languages = df["original_language"].str.strip().eq("")

    checks = {
        "records": len(df),
        "invalid_ids": int(invalid_ids.sum()),
        "invalid_media_types": int(invalid_types.sum()),
        "missing_titles": int(missing_titles.sum()),
        "duplicate_records": int(duplicate_ids.sum()),
        "missing_release_dates": int(missing_dates.sum()),
        "missing_languages": int(missing_languages.sum()),
    }

    # Hard safety gates: these must all pass.
    failures = {
        key: value
        for key, value in checks.items()
        if key in {
            "invalid_ids",
            "invalid_media_types",
            "missing_titles",
            "duplicate_records",
        }
        and value > 0
    }

    # Missing dates are allowed, but excessive missing data is not.
    if checks["missing_release_dates"] / len(df) > 0.10:
        failures["missing_release_dates_percentage"] = (
            round(checks["missing_release_dates"] / len(df) * 100, 2)
        )

    if failures:
        raise ValueError(
            "SAFETY CHECK FAILED. Import cancelled:\n"
            + json.dumps(failures, indent=4)
        )

    existing = pd.read_csv(
        CATALOGUE,
        usecols=["tmdb_id", "media_type"],
        dtype=str,
    ).fillna("")

    existing_keys = set(
        zip(existing["media_type"].str.lower(), existing["tmdb_id"])
    )

    incoming_keys = list(
        zip(df["media_type"].str.lower(), df["tmdb_id"])
    )

    already_present = sum(key in existing_keys for key in incoming_keys)

    checks["already_in_catalogue"] = already_present
    checks["new_records"] = len(df) - already_present
    checks["safe"] = True

    print(json.dumps(checks, indent=4))
    return checks


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    started = datetime.now()
    print("=" * 55)
    print("CINEMATCH AI CATALOGUE ENGINE")
    print("=" * 55)

    result = {
        "started_at": started.isoformat(),
        "status": "started",
    }

    try:
        # 1. Discover and prepare external catalogue records.
        run_script(STAGE_SCRIPT)

        # 2. Validate every staged record.
        checks = validate_staging()
        result["safety_checks"] = checks

        if checks["records"] == 0 or checks["new_records"] == 0:
            result["status"] = "completed_no_new_records"
            print("\nNo new records. Catalogue unchanged.")
        else:
            # 3. Run importer's own independent dry-run validation.
            run_script(IMPORT_SCRIPT)

            # 4. Import only after all safety checks pass.
            # The importer creates a backup before modifying the catalogue.
            run_script(IMPORT_SCRIPT, "--apply")

            result["status"] = "completed"
            print("\nCatalogue import completed.")

    except Exception as exc:
        result["status"] = "stopped_safety_check_or_error"
        result["error"] = str(exc)
        print(f"\nENGINE STOPPED: {exc}")

    result["finished_at"] = datetime.now().isoformat()

    report_path = REPORT_DIR / (
        f"engine_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    report_path.write_text(
        json.dumps(result, indent=4),
        encoding="utf-8",
    )

    print(f"\nEngine report: {report_path}")
    print(f"Final status: {result['status']}")

    if result["status"] == "stopped_safety_check_or_error":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
