import pickle
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.feature_extraction.text import TfidfVectorizer

from src.preprocess import preprocess
from src.metadata import (
    normalize_genres,
    normalize_keywords,
    normalize_cast,
    normalize_directors,
)


ROOT = Path(__file__).resolve().parent.parent
MODEL_PATH = ROOT / "artifacts" / "recommender_v2.pkl"

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


def build_feature_matrix(movies, normalizer, field):
    records = movies[field].apply(normalizer).tolist()

    if field == "keywords":
        documents = [" ".join(record) for record in records]

        encoder = TfidfVectorizer(
            ngram_range=(1, 2),
            min_df=2,
            max_df=0.85,
            sublinear_tf=True,
            stop_words="english",
        )
        matrix = encoder.fit_transform(documents)
        return matrix, encoder, records

    encoder = MultiLabelBinarizer(sparse_output=True)
    matrix = encoder.fit_transform(records)
    return matrix, encoder, records


def train_model_v2():
    print("Loading movie dataset...")

    movies = preprocess().reset_index(drop=True)

    if movies.empty:
        raise ValueError("Movie dataset is empty.")

    print("Movies:", len(movies))

    print("\nBuilding genre features...")
    genre_matrix, genre_encoder, genres = build_feature_matrix(
        movies, normalize_genres, "genres"
    )

    print("Genre matrix:", genre_matrix.shape)

    print("\nBuilding keyword features...")
    keyword_matrix, keyword_encoder, keywords = build_feature_matrix(
        movies, normalize_keywords, "keywords"
    )

    print("Keyword matrix:", keyword_matrix.shape)

    print("\nBuilding cast features...")
    cast_matrix, cast_encoder, cast = build_feature_matrix(
        movies, normalize_cast, "cast"
    )

    print("Cast matrix:", cast_matrix.shape)

    print("\nBuilding director features...")
    director_matrix, director_encoder, directors = build_feature_matrix(
        movies, normalize_directors, "directors"
    )

    print("Director matrix:", director_matrix.shape)

    print("\nLoading story embedding model...")
    encoder = SentenceTransformer(EMBEDDING_MODEL)

    semantic_texts = []

    for title, overview, genre_value, keyword_value in zip(
        movies["title"],
        movies["overview"],
        movies["genres"],
        movies["keywords"],
    ):
        genres = normalize_genres(genre_value)
        keywords = normalize_keywords(keyword_value)

        parts = [
            f"Movie title: {title}",
            f"Genres: {', '.join(genres)}",
            f"Story: {overview}",
            f"Themes and keywords: {', '.join(keywords)}",
        ]

        semantic_texts.append(". ".join(parts))

    print("\nGenerating story embeddings...")

    story_embeddings = encoder.encode(
    semantic_texts,
        batch_size=64,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    story_embeddings = np.asarray(
        story_embeddings,
        dtype=np.float32,
    )

    print("Story embeddings:", story_embeddings.shape)

    bundle = {
        "version": 2,
        "movies": movies,
        "story_embeddings": story_embeddings,
        "genre_matrix": genre_matrix,
        "keyword_matrix": keyword_matrix,
        "cast_matrix": cast_matrix,
        "director_matrix": director_matrix,
        "genre_encoder": genre_encoder,
        "keyword_encoder": keyword_encoder,
        "cast_encoder": cast_encoder,
        "director_encoder": director_encoder,
        "embedding_model": EMBEDDING_MODEL,
    }

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("\nSaving experimental model...")

    with open(MODEL_PATH, "wb") as file:
        pickle.dump(
            bundle,
            file,
            protocol=pickle.HIGHEST_PROTOCOL,
        )

    print("\nExperimental model built successfully!")
    print("Movies:", len(movies))
    print("Story embeddings:", story_embeddings.shape)
    print("Genre features:", genre_matrix.shape)
    print("Keyword features:", keyword_matrix.shape)
    print("Cast features:", cast_matrix.shape)
    print("Director features:", director_matrix.shape)
    print("Saved to:", MODEL_PATH)

    return bundle


if __name__ == "__main__":
    train_model_v2()
