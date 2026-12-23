
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "data" / "global_catalogue.csv"
DEFAULT_DB = ROOT / "data" / "cinematch_global_search.db"


def clean_text(value):
    if value is None:
        return ""

    if isinstance(value, float) and pd.isna(value):
        return ""

    if isinstance(value, (list, tuple)):
        return " ".join(clean_text(x) for x in value)

    if isinstance(value, dict):
        return " ".join(clean_text(x) for x in value.values())

    text = str(value).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, (list, dict)):
            return clean_text(parsed)
    except (ValueError, TypeError):
        pass

    return text


def safe_float(value):
    try:
        return float(value) if pd.notna(value) else 0.0
    except (ValueError, TypeError):
        return 0.0


def connect(db_path=DEFAULT_DB):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def build_index(csv_path=DEFAULT_CSV, db_path=DEFAULT_DB):
    df = pd.read_csv(csv_path)
    conn = connect(db_path)

    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")

        # This is a derived search database, so rebuild it safely.
        conn.execute("DROP TABLE IF EXISTS movie_fts")
        conn.execute("DROP TABLE IF EXISTS movies")

        conn.execute("""
            CREATE TABLE movies (
                id INTEGER PRIMARY KEY,
                external_id TEXT UNIQUE,
                tmdb_id TEXT,
                media_type TEXT,
                title TEXT,
                original_title TEXT,
                release_date TEXT,
                year TEXT,
                language TEXT,
                origin_country TEXT,
                genres TEXT,
                keywords TEXT,
                overview TEXT,
                popularity REAL,
                rating REAL,
                poster TEXT,
                backdrop TEXT
            )
        """)

        rows = []

        for _, item in df.iterrows():
            title = clean_text(item.get("title"))
            original = clean_text(item.get("original_title"))

            if not title:
                title = original

            if not title:
                continue

            tmdb_id = clean_text(item.get("tmdb_id"))
            media_type = clean_text(item.get("media_type")).lower()

            if not tmdb_id or media_type not in ("movie", "tv"):
                continue

            external_id = f"{media_type}:{tmdb_id}"

            release_date = clean_text(item.get("release_date"))
            year = clean_text(item.get("year"))

            if not year and len(release_date) >= 4:
                year = release_date[:4]

            rows.append((
                external_id,
                tmdb_id,
                media_type,
                title,
                original,
                release_date,
                year,
                clean_text(item.get("original_language")),
                clean_text(item.get("origin_country")),
                clean_text(item.get("genre_ids")),
                "",
                clean_text(item.get("overview")),
                safe_float(item.get("popularity")),
                safe_float(item.get("vote_average")),
                clean_text(item.get("poster_path")),
                clean_text(item.get("backdrop_path")),
            ))

        conn.executemany("""
            INSERT INTO movies (
                external_id, tmdb_id, media_type, title,
                original_title, release_date, year, language,
                origin_country, genres, keywords, overview,
                popularity, rating, poster, backdrop
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, rows)

        conn.execute("""
            CREATE VIRTUAL TABLE movie_fts USING fts5(
                title,
                original_title,
                genres,
                overview,
                tokenize='unicode61 remove_diacritics 2'
            )
        """)

        conn.execute("""
            INSERT INTO movie_fts(
                rowid, title, original_title, genres, overview
            )
            SELECT id, title, original_title, genres, overview
            FROM movies
        """)

        conn.execute(
            "INSERT INTO movie_fts(movie_fts) VALUES('optimize')"
        )

        conn.commit()

        total = conn.execute(
            "SELECT COUNT(*) FROM movies"
        ).fetchone()[0]

        media = conn.execute("""
            SELECT media_type, COUNT(*) AS total
            FROM movies
            GROUP BY media_type
        """).fetchall()

        return {
            "indexed_records": total,
            "media_types": {r["media_type"]: r["total"] for r in media},
            "database": str(db_path),
            "status": "success",
        }

    finally:
        conn.close()


def make_fts_query(query, operator="AND"):
    tokens = re.findall(r"[\w]+", query.lower(), flags=re.UNICODE)

    if not tokens:
        return ""

    return f" {operator} ".join(
        '"' + token.replace('"', '""') + '"*'
        for token in tokens
    )


def search_movies(query, limit=20, db_path=DEFAULT_DB):
    query = str(query or "").strip()

    if not query:
        return []

    conn = connect(db_path)

    try:
        fts_query = make_fts_query(query, "AND")

        if not fts_query:
            return []

        sql = """
            SELECT
                m.external_id,
                m.tmdb_id,
                m.media_type,
                m.title,
                m.original_title,
                m.year,
                m.release_date,
                m.language,
                m.origin_country,
                m.genres,
                m.overview,
                m.popularity,
                m.rating,
                m.poster,
                m.backdrop
            FROM movie_fts
            JOIN movies m ON m.id = movie_fts.rowid
            WHERE movie_fts MATCH ?
            ORDER BY
                CASE
                    WHEN lower(m.title) = lower(?) THEN 0
                    WHEN lower(m.original_title) = lower(?) THEN 1
                    ELSE 2
                END,
                m.popularity DESC
            LIMIT ?
        """

        # Search titles and original titles first.
        title_query = (
            f"title : ({fts_query}) OR "
            f"original_title : ({fts_query})"
        )

        results = conn.execute(
            sql, (title_query, query, query, limit)
        ).fetchall()

        # Try OR matching for partial title searches.
        if not results and " " in query:
            broad_query = make_fts_query(query, "OR")
            title_query = (
                f"title : ({broad_query}) OR "
                f"original_title : ({broad_query})"
            )

            results = conn.execute(
                sql, (title_query, query, query, limit)
            ).fetchall()

        return [dict(row) for row in results]

    finally:
        conn.close()


def get_catalogue_stats(db_path=DEFAULT_DB):
    conn = connect(db_path)

    try:
        total = conn.execute(
            "SELECT COUNT(*) FROM movies"
        ).fetchone()[0]

        languages = conn.execute("""
            SELECT COUNT(DISTINCT language)
            FROM movies
            WHERE language != ''
        """).fetchone()[0]

        media = conn.execute("""
            SELECT media_type, COUNT(*) AS total
            FROM movies
            GROUP BY media_type
        """).fetchall()

        return {
            "movies": total,
            "total": total,
            "languages": languages,
            "media_types": {
                r["media_type"]: r["total"] for r in media
            },
        }

    finally:
        conn.close()
