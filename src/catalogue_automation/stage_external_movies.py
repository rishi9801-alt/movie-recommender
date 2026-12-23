
from pathlib import Path
import json

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]

SOURCE = (
    ROOT
    / "data/external/tmdb_imdb_large.csv"
    / "TMDB%20%20IMDB%20Movies%20Dataset.csv"
)

CATALOGUE = ROOT / "data/global_catalogue.csv"
STAGING_DIR = ROOT / "data/staging"

OUTPUT = STAGING_DIR / "external_movies_staging.csv"
REPORT = STAGING_DIR / "external_movies_validation.json"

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


def clean(value):
    if pd.isna(value):
        return ""
    return str(value).strip()


def metadata_score(row):
    fields = [
        "title",
        "original_title",
        "overview",
        "original_language",
        "release_date",
        "poster_path",
        "backdrop_path",
        "genres",
        "keywords",
        "directors",
        "cast",
    ]
    return sum(bool(clean(row.get(field, ""))) for field in fields)


def main():
    STAGING_DIR.mkdir(parents=True, exist_ok=True)

    print("Loading external dataset...")

    df = pd.read_csv(SOURCE, dtype=str, low_memory=False).fillna("")

    required = {"id", "title", "tconst"}
    missing = required - set(df.columns)

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    df["id"] = df["id"].str.strip()
    df["title"] = df["title"].str.strip()

    df = df[
        df["id"].str.fullmatch(r"\d+", na=False)
        & df["title"].ne("")
    ].copy()

    source_rows = len(df)

    # Keep the most complete row for each TMDB movie ID.
    df["_score"] = df.apply(metadata_score, axis=1)

    df = df.sort_values(
        ["_score", "release_date", "vote_count"],
        ascending=[False, False, False],
        kind="stable",
    )

    duplicate_ids = int(df.duplicated("id").sum())
    df = df.drop_duplicates("id", keep="first").copy()

    # Load existing movie IDs only.
    existing = pd.read_csv(
        CATALOGUE,
        usecols=["tmdb_id", "media_type"],
        dtype=str,
    ).fillna("")

    existing_movie_ids = set(
        existing.loc[
            existing["media_type"].str.lower().eq("movie"),
            "tmdb_id",
        ].str.strip()
    )

    before_existing_filter = len(df)

    df = df[~df["id"].isin(existing_movie_ids)].copy()

    existing_skipped = before_existing_filter - len(df)

    # Convert to the production catalogue schema.
    staged = pd.DataFrame()

    staged["tmdb_id"] = df["id"]
    staged["media_type"] = "movie"
    staged["title"] = df["title"]
    staged["original_title"] = df.get("original_title", df["title"])
    staged["overview"] = df.get("overview", "")
    staged["original_language"] = df.get("original_language", "")

    # Keep genre_ids empty: source genres are names, not TMDB genre IDs.
    staged["origin_country"] = ""
    staged["genre_ids"] = ""
    staged["release_date"] = df.get("release_date", "")

    dates = pd.to_datetime(
        staged["release_date"],
        errors="coerce",
    )

    staged["year"] = dates.dt.year.astype("Int64").astype(str)
    staged["year"] = staged["year"].replace("<NA>", "")

    staged["vote_average"] = df.get("vote_average", "")
    staged["vote_count"] = df.get("vote_count", "")
    staged["popularity"] = df.get("popularity", "")
    staged["poster_path"] = df.get("poster_path", "")
    staged["backdrop_path"] = df.get("backdrop_path", "")

    staged = staged[COLUMNS]

    # Final integrity checks.
    invalid_ids = int(
        (~staged["tmdb_id"].str.fullmatch(r"\d+", na=False)).sum()
    )

    duplicate_staged_ids = int(staged["tmdb_id"].duplicated().sum())

    report = {
        "source": str(SOURCE.relative_to(ROOT)),
        "source_rows": source_rows,
        "unique_external_movie_ids": int(len(df) + existing_skipped),
        "duplicate_source_rows_removed": duplicate_ids,
        "already_in_existing_movie_catalogue": existing_skipped,
        "staged_new_movies": len(staged),
        "missing_release_dates": int(staged["release_date"].eq("").sum()),
        "missing_overviews": int(staged["overview"].eq("").sum()),
        "missing_posters": int(staged["poster_path"].eq("").sum()),
        "duplicate_staged_ids": duplicate_staged_ids,
        "invalid_ids": invalid_ids,
        "production_catalogue_modified": False,
    }

    staged.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    REPORT.write_text(
        json.dumps(report, indent=4),
        encoding="utf-8",
    )

    print("\nSTAGING COMPLETE")
    print(json.dumps(report, indent=4))
    print(f"\nStaging CSV: {OUTPUT}")
    print(f"Validation report: {REPORT}")
if __name__ == "__main__":
    main()