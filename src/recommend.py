
"""Generate movie recommendations using CineMatch's hybrid model."""

import difflib
import re

import numpy as np
import pandas as pd
MOOD_PROFILES = {
    "Feel-good": {
        "genres": ["Comedy", "Family", "Animation", "Music"],
        "terms": [
            "friendship", "happy", "heartwarming", "holiday",
            "christmas", "family", "fun", "feel good",
            "celebration", "comedy",
        ],
    },
    "Mind-bending": {
        "genres": ["Science Fiction", "Mystery", "Thriller"],
        "terms": [
            "time travel", "parallel universe", "reality",
            "dream", "memory", "identity", "conspiracy",
            "psychological", "illusion", "simulation",
        ],
    },
    "Dark and intense": {
        "genres": ["Crime", "Horror", "Thriller", "War"],
        "terms": [
            "murder", "revenge", "serial killer", "violence",
            "dark", "survival", "betrayal", "corruption",
            "terror", "psychopath",
        ],
    },
    "Action-packed": {
        "genres": ["Action", "Adventure", "Thriller"],
        "terms": [
            "fight", "battle", "mission", "assassin",
            "superhero", "chase", "rescue", "warrior",
            "explosion", "revenge",
        ],
    },
    "Romantic": {
        "genres": ["Romance"],
        "terms": [
            "love", "relationship", "romance", "couple",
            "marriage", "dating", "lover", "heartbreak",
            "passion", "wedding",
        ],
    },
    "Inspirational": {
        "genres": ["Drama", "Documentary", "Family"],
        "terms": [
            "overcoming", "dream", "courage", "determination",
            "struggle", "achievement", "inspiring",
            "champion", "success", "true story",
        ],
    },
}

def normalize_title(title):
    """Normalize a movie title for matching."""
    return re.sub(r"[^a-z0-9]+", "", str(title).lower())


def recommend(movie_title, bundle, n_recommendations=8):
    """Return movies most similar to the selected movie."""

    movies = bundle["movies"].reset_index(drop=True)
    tfidf_similarity = bundle["similarity"]
    embeddings = bundle["semantic_embeddings"]

    if movies.empty:
        raise ValueError("The movie dataset is empty.")

    if len(movies) != len(tfidf_similarity):
        raise ValueError("TF-IDF similarity matrix does not match movie data.")

    if len(movies) != len(embeddings):
        raise ValueError("Semantic embeddings do not match movie data.")

    titles = movies["title"].fillna("").astype(str).tolist()
    normalized_query = normalize_title(movie_title)

    exact_matches = [
        i for i, title in enumerate(titles)
        if normalize_title(title) == normalized_query
    ]

    if exact_matches:
        movie_index = exact_matches[0]
    else:
        normalized_titles = [normalize_title(title) for title in titles]
        matches = difflib.get_close_matches(
            normalized_query,
            normalized_titles,
            n=1,
            cutoff=0.65,
        )

        if not matches:
            raise ValueError(f"Movie not found: {movie_title}")

        movie_index = normalized_titles.index(matches[0])

    query_embedding = embeddings[movie_index]
    semantic_scores = embeddings @ query_embedding

    tfidf_scores = tfidf_similarity[movie_index]

    combined_scores = (
        0.45 * tfidf_scores +
        0.55 * semantic_scores
    )

    combined_scores[movie_index] = -1

    ranked_indices = np.argsort(combined_scores)[::-1]

    results = []
    seen_titles = set()

    for index in ranked_indices:
        if len(results) >= n_recommendations:
            break

        title = titles[index].strip()
        normalized = normalize_title(title)

        if not normalized or normalized in seen_titles:
            continue

        seen_titles.add(normalized)

        movie = movies.iloc[index].to_dict()
        movie["similarity_score"] = round(
            float(combined_scores[index]), 6
        )

        results.append(movie)

    return pd.DataFrame(results)


def recommend_by_mood(mood, bundle, n_recommendations=8):
    """Recommend movies using semantic mood similarity and metadata."""

    if mood not in MOOD_PROFILES:
        raise ValueError(f"Unknown mood: {mood}")

    required_keys = [
        "movies",
        "semantic_embeddings",
        "mood_embeddings",
        "mood_names",
    ]

    missing_keys = [
        key for key in required_keys if key not in bundle
    ]

    if missing_keys:
        raise ValueError(
            f"Model bundle is missing required mood data: {missing_keys}"
        )

    movies = bundle["movies"].reset_index(drop=True).copy()
    movie_embeddings = np.asarray(
        bundle["semantic_embeddings"],
        dtype=np.float32,
    )
    mood_embeddings = np.asarray(
        bundle["mood_embeddings"],
        dtype=np.float32,
    )
    mood_names = bundle["mood_names"]

    if len(movies) != len(movie_embeddings):
        raise ValueError(
            "Movie data and semantic embeddings do not match."
        )

    if mood not in mood_names:
        raise ValueError(
            f"Mood embedding not found for: {mood}"
        )

    if mood_embeddings.ndim != 2:
        raise ValueError("Mood embeddings must be a 2D array.")

    if movie_embeddings.ndim != 2:
        raise ValueError("Movie embeddings must be a 2D array.")

    if movie_embeddings.shape[1] != mood_embeddings.shape[1]:
        raise ValueError(
            "Movie and mood embedding dimensions do not match."
        )

    if len(mood_names) != len(mood_embeddings):
        raise ValueError(
            "Mood names and mood embeddings do not match."
        )

    mood_index = mood_names.index(mood)

    mood_vector = mood_embeddings[mood_index]
    semantic_similarity = movie_embeddings @ mood_vector

    semantic_scores = np.clip(
        (semantic_similarity - 0.15) / 0.55,
        0.0,
        1.0,
    )

    profile = MOOD_PROFILES[mood]

    genre_patterns = [
        re.compile(
            r"(?<!\w)" + re.escape(genre) + r"(?!\w)",
            re.I,
        )
        for genre in profile["genres"]
    ]

    term_patterns = [
        re.compile(
            r"(?<!\w)" + re.escape(term) + r"(?!\w)",
            re.I,
        )
        for term in profile["terms"]
    ]

    metadata_scores = []

    for _, movie in movies.iterrows():
        genres = str(movie.get("genres", "") or "")
        keywords = str(movie.get("keywords", "") or "")
        overview = str(movie.get("overview", "") or "")

        genre_score = sum(
            bool(pattern.search(genres))
            for pattern in genre_patterns
        ) / max(len(genre_patterns), 1)

        keyword_score = sum(
            bool(pattern.search(keywords))
            for pattern in term_patterns
        ) / max(len(term_patterns), 1)

        overview_score = sum(
            bool(pattern.search(overview))
            for pattern in term_patterns
        ) / max(len(term_patterns), 1)

        metadata_score = (
            0.40 * genre_score
            + 0.30 * keyword_score
            + 0.30 * overview_score
        )

        metadata_scores.append(metadata_score)

    ratings = pd.to_numeric(
        movies["vote_average"],
        errors="coerce",
    ).fillna(0).clip(0, 10)

    quality_scores = ratings.to_numpy(dtype=np.float32) / 10.0

    movies["semantic_score"] = semantic_scores
    movies["metadata_score"] = metadata_scores
    movies["quality_score"] = quality_scores

    movies["mood_score"] = (
        0.60 * movies["semantic_score"]
        + 0.25 * movies["metadata_score"]
        + 0.15 * movies["quality_score"]
    )

    valid_movies = (
        movies["title"].fillna("").astype(str).str.strip().ne("")
        & movies["poster_path"].fillna("").astype(str).str.strip().ne("")
        & np.isfinite(movies["mood_score"])
    )

    movies = movies[valid_movies].copy()

    movies = movies.sort_values(
        ["mood_score", "vote_average"],
        ascending=[False, False],
    )

    movies["_normalized_title"] = (
        movies["title"].apply(normalize_title)
    )

    movies = movies.drop_duplicates(
        subset=["_normalized_title"],
        keep="first",
    )

    movies = movies.drop(
        columns=["_normalized_title"]
    )

    return movies.head(n_recommendations).reset_index(drop=True)
