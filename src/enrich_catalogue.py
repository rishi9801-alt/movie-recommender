import ast
import json
import re
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]

INPUT = ROOT / "data/tmdb_catalogue.csv"
OUTPUT = ROOT / "data/tmdb_catalogue_enriched.csv"

MOVIES_METADATA = ROOT / "data/external/movies_dataset/movies_metadata.csv"
KEYWORDS_DATA = ROOT / "data/external/movies_dataset/keywords.csv"
LARGE_DATA = (
    ROOT
    / "data/external/tmdb_imdb_large.csv"
    / "TMDB%20%20IMDB%20Movies%20Dataset.csv"
)
RECENT_DATA = ROOT / "data/external/tmdb_2010_2025.csv"


def normalize_id(value):
    value = str(value).strip()

    if not value or value.lower() in {"nan", "none", "null"}:
        return ""

    if re.fullmatch(r"\d+\.0+", value):
        value = value.split(".")[0]

    return value


def is_empty(value):
    return str(value).strip() in {"", "[]", "None", "nan", "null"}


def structured_names(value):
    """Read names from JSON/Python lists of dictionaries."""
    try:
        parsed = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        try:
            parsed = ast.literal_eval(value)
        except (ValueError, SyntaxError, TypeError):
            return []

    if not isinstance(parsed, list):
        return []

    names = []

    for item in parsed:
        if isinstance(item, dict):
            name = item.get("name")
            if name:
                names.append(str(name).strip())
        elif isinstance(item, str) and item.strip():
            names.append(item.strip())

    return unique_names(names)


def delimited_names(value, separator):
    if not value or value.strip() in {"[]", "nan", "None"}:
        return []

    return unique_names(
        part.strip()
        for part in value.split(separator)
        if part.strip()
    )


def unique_names(names):
    result = []
    seen = set()

    for name in names:
        name = str(name).strip()
        key = name.casefold()

        if name and key not in seen:
            result.append(name)
            seen.add(key)

    return result


def add_record(store, movie_id, field, names):
    movie_id = normalize_id(movie_id)

    if not movie_id or not names:
        return

    store.setdefault(movie_id, {})
    existing = store[movie_id].get(field, [])
    store[movie_id][field] = unique_names(existing + names)


def load_structured_source(path, id_col, field, source_name):
    store = {}

    df = pd.read_csv(
        path,
        usecols=[id_col, field],
        dtype=str,
        keep_default_na=False,
    )

    for _, row in df.iterrows():
        names = structured_names(row[field])
        add_record(store, row[id_col], field, names)

    print(
        f"{source_name}: "
        f"{sum(field in values for values in store.values())} "
        f"IDs with {field}"
    )

    return store


def load_delimited_source(
    path, id_col, fields, separator, source_name, chunksize=None
):
    store = {}
    columns = [id_col] + list(fields)

    reader = pd.read_csv(
        path,
        usecols=columns,
        dtype=str,
        keep_default_na=False,
        chunksize=chunksize,
    )

    if chunksize is None:
        reader = [reader]

    for chunk in reader:
        for _, row in chunk.iterrows():
            for field in fields:
                names = delimited_names(row[field], separator)
                add_record(store, row[id_col], field, names)

    print(
        f"{source_name}: "
        f"{len(store)} IDs with metadata"
    )

    return store


def main():
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing input: {INPUT}")

    if OUTPUT.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT}\n"
            "Rename or move it before running this script again."
        )

    required_files = [
        MOVIES_METADATA,
        KEYWORDS_DATA,
        LARGE_DATA,
        RECENT_DATA,
    ]

    for path in required_files:
        if not path.exists():
            raise FileNotFoundError(f"Missing source dataset: {path}")

    catalogue = pd.read_csv(
        INPUT,
        dtype=str,
        keep_default_na=False,
    )

    original_ids = catalogue["movie_id"].map(normalize_id)

    if original_ids.duplicated().any():
        raise ValueError("Duplicate movie IDs found in original catalogue.")

    catalogue_ids = set(original_ids)

    print("Loading metadata sources...")

    genres_metadata = load_structured_source(
        MOVIES_METADATA,
        "id",
        "genres",
        "Movies metadata",
    )

    keywords_metadata = load_structured_source(
        KEYWORDS_DATA,
        "id",
        "keywords",
        "Keywords dataset",
    )

    large_metadata = load_delimited_source(
        LARGE_DATA,
        "id",
        ["genres", "keywords"],
        ",",
        "Large TMDB/IMDb dataset",
        chunksize=50000,
    )

    recent_metadata = load_delimited_source(
        RECENT_DATA,
        "movie_id",
        ["genres"],
        "|",
        "TMDB 2010–2025 dataset",
    )

    sources = {
        "genres": [
            ("Movies metadata", genres_metadata),
            ("Large TMDB/IMDb", large_metadata),
            ("TMDB 2010–2025", recent_metadata),
        ],
        "keywords": [
            ("Keywords dataset", keywords_metadata),
            ("Large TMDB/IMDb", large_metadata),
        ],
    }

    filled_by_source = {
        field: {name: 0 for name, _ in priority}
        for field, priority in sources.items()
    }

    for index, row in catalogue.iterrows():
        movie_id = normalize_id(row["movie_id"])

        for field, priority in sources.items():
            if not is_empty(row[field]):
                continue

            for source_name, source_data in priority:
                names = source_data.get(movie_id, {}).get(field, [])

                if names:
                    catalogue.at[index, field] = json.dumps(
                        names,
                        ensure_ascii=False,
                    )
                    filled_by_source[field][source_name] += 1
                    break

    print("\nENRICHMENT AUDIT")

    for field, contributions in filled_by_source.items():
        print(f"\n{field.upper()}")

        for source_name, count in contributions.items():
            print(f"  {source_name}: {count} movies filled")

    catalogue.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8",
    )

    # Validate the saved file.
    check = pd.read_csv(
        OUTPUT,
        dtype=str,
        keep_default_na=False,
    )

    check_ids = check["movie_id"].map(normalize_id)

    if len(check) != len(catalogue):
        raise ValueError("Validation failed: row count changed.")

    if check_ids.tolist() != original_ids.tolist():
        raise ValueError("Validation failed: movie IDs or order changed.")

    print("\nVALIDATION PASSED")
    print("Original records:", len(catalogue))

    for field in ["genres", "keywords"]:
        filled = sum(not is_empty(value) for value in check[field])
        print(f"{field}: {filled} populated | {len(check) - filled} empty")

    print("\nOutput:", OUTPUT)


if __name__ == "__main__":
    main()
