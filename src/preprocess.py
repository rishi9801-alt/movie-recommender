
"""Load, clean, and combine movie datasets for CineMatch."""

from pathlib import Path
import ast
import json
import re

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

MOVIES_PATH = ROOT / "data" / "movies.csv"
CREDITS_PATH = ROOT / "data" / "credits.csv"
CATALOGUE_PATH = ROOT / "data" / "tmdb_catalogue_wikidata_enriched.csv"
CREDIT_ENRICHMENT_PATH = ROOT / "data" / "credit_enrichment.csv"

def parse_data(value):
    """Convert JSON/Python-style strings into Python objects."""
    if isinstance(value, (list, dict)):
        return value

    if not isinstance(value, str) or not value.strip():
        return []

    try:
        return json.loads(value)
    except (json.JSONDecodeError, TypeError):
        try:
            return ast.literal_eval(value)
        except (ValueError, SyntaxError):
            return []


def extract_names(value):
    """Extract names from TMDB genre, keyword, or cast data."""
    items = parse_data(value)

    if not isinstance(items, list):
        return ""

    names = []

    for item in items:
        if isinstance(item, dict):
            name = item.get("name")
            if name:
                names.append(str(name))

        elif isinstance(item, str):
            names.append(item)

    return " ".join(names)


def extract_cast(value, limit=10):
    """Extract the top cast members."""
    items = parse_data(value)

    if not isinstance(items, list):
        return ""

    names = []

    for person in items[:limit]:
        if isinstance(person, dict):
            name = person.get("name")
            if name:
                names.append(str(name))

    return ", ".join(names)


def extract_directors(value):
    """Extract directors from crew information."""
    items = parse_data(value)

    if not isinstance(items, list):
        return ""

    names = [
        str(person.get("name"))
        for person in items
        if isinstance(person, dict)
        and person.get("job") == "Director"
        and person.get("name")
    ]

    return ", ".join(names)


def normalize_id(value):
    """Normalize IDs for safe dataset merging."""
    if pd.isna(value):
        return ""

    value = str(value).strip()

    if value.endswith(".0"):
        value = value[:-2]

    return value


def normalize_title(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).casefold())


def clean_text(value):
    if pd.isna(value):
        return ""

    return str(value).strip()


def prepare_original_movies():
    """Process the original movies and credits datasets."""

    if not MOVIES_PATH.exists():
        raise FileNotFoundError(f"Missing dataset: {MOVIES_PATH}")

    if not CREDITS_PATH.exists():
        raise FileNotFoundError(f"Missing dataset: {CREDITS_PATH}")

    movies = pd.read_csv(MOVIES_PATH)
    credits = pd.read_csv(CREDITS_PATH)

    movie_id_col = (
        "movie_id" if "movie_id" in movies.columns
        else "id" if "id" in movies.columns
        else None
    )

    if movie_id_col is None:
        raise ValueError("movies.csv must contain an 'id' or 'movie_id' column.")

    if "movie_id" not in credits.columns:
        raise ValueError("credits.csv must contain a 'movie_id' column.")

    movies["movie_id"] = movies[movie_id_col].apply(normalize_id)
    credits["movie_id"] = credits["movie_id"].apply(normalize_id)

    credits = credits.drop(columns=["title"], errors="ignore")

    movies = movies.merge(
        credits[["movie_id", "cast", "crew"]],
        on="movie_id",
        how="left",
    )

    if "title" not in movies.columns:
        raise ValueError("movies.csv must contain a 'title' column.")

    for column in [
        "overview",
        "genres",
        "keywords",
        "original_language",
        "release_date",
        "vote_average",
        "poster_path",
        "cast",
        "crew",
    ]:
        if column not in movies.columns:
            movies[column] = ""

    movies["genres"] = movies["genres"].apply(extract_names)
    movies["keywords"] = movies["keywords"].apply(extract_names)
    movies["cast"] = movies["cast"].apply(extract_cast)
    movies["directors"] = movies["crew"].apply(extract_directors)

    movies["title"] = movies["title"].apply(clean_text)

    for column in [
        "overview",
        "original_language",
        "release_date",
        "poster_path",
    ]:
        movies[column] = movies[column].apply(clean_text)

    movies["vote_average"] = pd.to_numeric(
        movies["vote_average"], errors="coerce"
    ).fillna(0)

    return movies[
        [
            "movie_id",
            "title",
            "overview",
            "genres",
            "keywords",
            "original_language",
            "release_date",
            "vote_average",
            "poster_path",
            "cast",
            "directors",
        ]
    ]


def load_credit_enrichment():
    """Load verified supplementary cast and director metadata."""

    if not CREDIT_ENRICHMENT_PATH.exists():
        print("Optional credit enrichment file not found.")
        return pd.DataFrame()

    enrichment = pd.read_csv(
        CREDIT_ENRICHMENT_PATH,
        dtype=str,
        keep_default_na=False,
    )

    required = {"movie_id", "cast", "directors"}

    if not required.issubset(enrichment.columns):
        raise ValueError(
            "Credit enrichment file is missing required columns."
        )

    enrichment["movie_id"] = enrichment["movie_id"].apply(normalize_id)

    enrichment = enrichment.drop_duplicates(
        subset=["movie_id"],
        keep="first",
    )

    return enrichment[
        ["movie_id", "cast", "directors"]
    ]

def prepare_catalogue():
    """Load additional catalogue movies without unsafe ID merging."""

    if not CATALOGUE_PATH.exists():
        print("Optional TMDB catalogue not found.")
        return pd.DataFrame()

    catalogue = pd.read_csv(
        CATALOGUE_PATH,
        dtype=str,
        keep_default_na=False,
    )

    required = {"title", "poster_path"}

    if not required.issubset(catalogue.columns):
        print("TMDB catalogue is missing required columns.")
        return pd.DataFrame()

    defaults = {
        "movie_id": "",
        "overview": "",
        "genres": "",
        "keywords": "",
        "original_language": "",
        "release_date": "",
        "vote_average": "0",
        "poster_path": "",
    }

    for column, default in defaults.items():
        if column not in catalogue.columns:
            catalogue[column] = default

    catalogue["cast"] = ""
    catalogue["directors"] = ""

    catalogue["title"] = catalogue["title"].apply(clean_text)

    for column in [
        "overview",
        "genres",
        "keywords",
        "original_language",
        "release_date",
        "poster_path",
    ]:
        catalogue[column] = catalogue[column].apply(clean_text)

    catalogue["vote_average"] = pd.to_numeric(
        catalogue["vote_average"], errors="coerce"
    ).fillna(0)

    return catalogue[
        [
            "movie_id",
            "title",
            "overview",
            "genres",
            "keywords",
            "original_language",
            "release_date",
            "vote_average",
            "poster_path",
            "cast",
            "directors",
        ]
    ]


def preprocess():
    """Build the final CineMatch movie dataset."""

    original = prepare_original_movies()
    catalogue = prepare_catalogue()
    enrichment = load_credit_enrichment()

    if not enrichment.empty:
        enrichment_by_id = enrichment.set_index("movie_id")

        for dataframe in [original, catalogue]:
            dataframe["movie_id"] = dataframe["movie_id"].apply(normalize_id)

            for column in ["cast", "directors"]:
                missing = dataframe[column].fillna("").str.strip().eq("")

                supplementary = dataframe["movie_id"].map(
                    enrichment_by_id[column]
                ).fillna("")

                dataframe.loc[missing, column] = supplementary[missing]

        print(
            "Credit enrichment applied:",
            len(enrichment),
            "verified records"
        )

    if not catalogue.empty:
        catalogue["movie_id"] = catalogue["movie_id"].apply(normalize_id)

        original_ids = set(original["movie_id"]) - {""}

        matched_catalogue = (
            catalogue[
                catalogue["movie_id"].isin(original_ids)
            ]
            .drop_duplicates(subset=["movie_id"], keep="first")
            .set_index("movie_id")
        )

        catalogue_genres = original["movie_id"].map(
            matched_catalogue["genres"]
        ).fillna("")

        missing_genres = original["genres"].fillna("").str.strip().eq("")

        original.loc[missing_genres, "genres"] = (
            catalogue_genres[missing_genres]
        )

        catalogue_keywords = original["movie_id"].map(
            matched_catalogue["keywords"]
        ).fillna("")

        valid_keyword_arrays = catalogue_keywords.apply(
            lambda value: len(parse_data(value)) > 0
        )

        original.loc[valid_keyword_arrays, "keywords"] = (
            catalogue_keywords[valid_keyword_arrays]
        )

        catalogue_by_id = matched_catalogue["poster_path"]

        missing_poster = original["poster_path"].fillna("").str.strip().eq("")

        original.loc[missing_poster, "poster_path"] = (
            original.loc[missing_poster, "movie_id"]
            .map(catalogue_by_id)
            .fillna("")
        )

        extra = catalogue[
            ~catalogue["movie_id"].isin(original_ids)
        ].copy()

        original_keys = set(
            zip(
                original["title"].apply(normalize_title),
                original["release_date"].apply(lambda x: str(x)[:4]),
            )
        )

        catalogue_keys = list(
            zip(
                extra["title"].apply(normalize_title),
                extra["release_date"].apply(lambda x: str(x)[:4]),
            )
        )

        extra = extra[
            [key not in original_keys for key in catalogue_keys]
        ].copy()

        movies = pd.concat([original, extra], ignore_index=True)

    else:
        movies = original.copy()

    movies = movies[
        movies["title"].str.strip().ne("")
    ].copy()

    movies["_normalized_title"] = movies["title"].apply(normalize_title)
    movies["_year"] = movies["release_date"].astype(str).str[:4]

    movies = movies.drop_duplicates(
        subset=["_normalized_title", "_year"],
        keep="first",
    )

    movies = movies.drop(
        columns=["_normalized_title", "_year"]
    ).reset_index(drop=True)

    print(f"Prepared {len(movies):,} movies")
    print(
        "Available posters:",
        movies["poster_path"].fillna("").str.startswith("/").sum(),
    )
    print(
        "Empty genres:",
        movies["genres"].fillna("").str.strip().eq("").sum(),
    )
    print(
        "Empty overviews:",
        movies["overview"].fillna("").str.strip().eq("").sum(),
    )
    print(
        "Duplicate movie IDs:",
        movies.loc[
            movies["movie_id"].ne(""), "movie_id"
        ].duplicated().sum(),
    )

    return movies

if __name__ == "__main__":
    df = preprocess()
    print("\nSample movies:")
    print(df[["title", "genres", "release_date"]].head(5).to_string(index=False))
