import difflib
import pickle
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity


ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "artifacts" / "recommender_v2.pkl"

WEIGHTS = {
    "story": 0.55,
    "genre": 0.15,
    "keyword": 0.15,
    "cast": 0.10,
    "director": 0.05,
}

DIVERSITY_WEIGHT = 0.15


def normalize_title(title):
    return re.sub(r"[^a-z0-9]+", "", str(title).lower())


def load_model():
    with open(MODEL_PATH, "rb") as file:
        return pickle.load(file)

def get_feature_names(bundle, field, index):
    matrix = bundle[f"{field}_matrix"]
    encoder = bundle[f"{field}_encoder"]
    feature_indices = matrix.getrow(index).indices

    if field == "keyword":
        features = encoder.get_feature_names_out()
    else:
        features = encoder.classes_

    return {
        str(features[i])
        for i in feature_indices
    }

def get_similarity_scores(bundle, movie_index):
    scores = {}

    story = bundle["story_embeddings"]
    query_embedding = story[movie_index]

    scores["story"] = np.clip(
        story @ query_embedding, 0, 1
    )

    for field in ["genre", "keyword", "cast", "director"]:
        matrix = bundle[f"{field}_matrix"]

        scores[field] = cosine_similarity(
            matrix[movie_index],
            matrix,
        ).ravel()

    return scores


def combine_scores(scores):
    combined = np.zeros_like(scores["story"], dtype=np.float32)

    for field, weight in WEIGHTS.items():
        combined += weight * scores[field]

    return combined


def calculate_redundancy(bundle, candidates):
    """Measure similarity between candidate recommendations."""

    redundancy = np.zeros(
        (len(candidates), len(candidates)),
        dtype=np.float32,
    )

    story = bundle["story_embeddings"][candidates]

    redundancy += WEIGHTS["story"] * np.clip(
        story @ story.T, 0, 1
    )

    for field in ["genre", "keyword", "cast", "director"]:
        matrix = bundle[f"{field}_matrix"][candidates]

        redundancy += WEIGHTS[field] * cosine_similarity(matrix)

    return redundancy


def diversify_results(bundle, ranked_indices, relevance, n_recommendations):
    """Use Maximal Marginal Relevance for diverse results."""

    pool_size = min(
        len(ranked_indices),
        max(n_recommendations * 8, 40),
    )

    candidates = ranked_indices[:pool_size]

    if len(candidates) <= n_recommendations:
        return candidates[:n_recommendations]

    redundancy = calculate_redundancy(bundle, candidates)

    selected = []
    remaining = list(range(len(candidates)))

    while remaining and len(selected) < n_recommendations:
        best_position = None
        best_score = -float("inf")

        for position in remaining:
            relevance_score = relevance[candidates[position]]

            if selected:
                max_redundancy = max(
                    redundancy[position, chosen]
                    for chosen in selected
                )
            else:
                max_redundancy = 0.0

            mmr_score = (
                (1 - DIVERSITY_WEIGHT) * relevance_score
                - DIVERSITY_WEIGHT * max_redundancy
            )

            if mmr_score > best_score:
                best_score = mmr_score
                best_position = position

        selected.append(best_position)
        remaining.remove(best_position)

    return candidates[selected]


def explain_recommendation(bundle, query_index, result_index):
    reasons = []

    for field, label in [
        ("genre", "Shared genres"),
        ("keyword", "Shared themes"),
        ("cast", "Shared actors"),
        ("director", "Same director"),
    ]:
        query_features = get_feature_names(
            bundle, field, query_index
        )

        result_features = get_feature_names(
            bundle, field, result_index
        )

        shared = sorted(query_features & result_features)

        if shared:
            reasons.append(
                f"{label}: {', '.join(shared[:4])}"
            )

    if not reasons:
        reasons.append("Similar story and plot")

    return " | ".join(reasons)


def recommend(movie_title, bundle=None, n_recommendations=8):
    """Recommend movies using independent similarity signals."""

    if bundle is None:
        bundle = load_model()

    movies = bundle["movies"].reset_index(drop=True)

    if movies.empty:
        raise ValueError("The movie dataset is empty.")

    if bundle.get("version") != 2:
        raise ValueError("Unsupported experimental model version.")

    required = [
        "story_embeddings",
        "genre_matrix",
        "keyword_matrix",
        "cast_matrix",
        "director_matrix",
    ]

    for key in required:
        if bundle[key].shape[0] != len(movies):
            raise ValueError(f"{key} does not match movie data.")

    titles = movies["title"].fillna("").astype(str).tolist()
    normalized_query = normalize_title(movie_title)

    exact_matches = [
        i for i, title in enumerate(titles)
        if normalize_title(title) == normalized_query
    ]

    if exact_matches:
        movie_index = exact_matches[0]
    else:
        normalized_titles = [
            normalize_title(title) for title in titles
        ]

        matches = difflib.get_close_matches(
            normalized_query,
            normalized_titles,
            n=1,
            cutoff=0.65,
        )

        if not matches:
            raise ValueError(f"Movie not found: {movie_title}")

        movie_index = normalized_titles.index(matches[0])

    scores = get_similarity_scores(bundle, movie_index)
    combined_scores = combine_scores(scores)

    combined_scores[movie_index] = -1

    ranked_indices = np.argsort(combined_scores)[::-1]

    selected_indices = diversify_results(
        bundle,
        ranked_indices,
        combined_scores,
        n_recommendations,
    )

    results = []
    seen_titles = set()

    for index in selected_indices:
        title = titles[index].strip()
        normalized = normalize_title(title)

        if not normalized or normalized in seen_titles:
            continue

        seen_titles.add(normalized)

        movie = movies.iloc[index].to_dict()

        movie["similarity_score"] = round(
            float(combined_scores[index]), 6
        )

        for field in WEIGHTS:
            movie[f"{field}_score"] = round(
                float(scores[field][index]), 4
            )

        movie["recommendation_reason"] = explain_recommendation(
            bundle, movie_index, index
        )

        results.append(movie)

        if len(results) >= n_recommendations:
            break

    return pd.DataFrame(results)


if __name__ == "__main__":
    bundle = load_model()

    test_movies = [
        "Interstellar",
        "The Dark Knight",
        "Titanic",
        "The Conjuring",
        "3 Idiots",
    ]

    for title in test_movies:
        print(f"\n{'=' * 65}")
        print("QUERY:", title)
        print("=" * 65)

        recommendations = recommend(title, bundle)

        for _, movie in recommendations.iterrows():
            print(
                f"{movie['similarity_score']:.3f} | "
                f"{movie['title']}"
            )

            print(
                f"  Story: {movie['story_score']:.3f} | "
                f"Genre: {movie['genre_score']:.3f} | "
                f"Keywords: {movie['keyword_score']:.3f} | "
                f"Cast: {movie['cast_score']:.3f} | "
                f"Director: {movie['director_score']:.3f}"
            )

            print("  Why:", movie["recommendation_reason"])

