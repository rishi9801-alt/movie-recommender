
"""Train the CineMatch hybrid movie recommendation model."""

from pathlib import Path
import pickle

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sentence_transformers import SentenceTransformer

from src.preprocess import preprocess

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = ROOT / "artifacts"
MODEL_PATH = ARTIFACTS_DIR / "recommender.pkl"

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

FIELD_WEIGHTS = {
    "genres": 0.15,
    "overview": 0.30,
    "keywords": 0.25,
    "cast": 0.20,
    "directors": 0.10,
}


def build_movie_text(movies):
    """Create weighted text features for each movie."""

    combined = []

    for _, movie in movies.iterrows():
        parts = []

        for field, weight in FIELD_WEIGHTS.items():
            value = str(movie.get(field, "") or "").strip()

            if value:
                repetitions = max(1, round(weight * 20))
                parts.extend([value] * repetitions)

        combined.append(" ".join(parts))

    return combined

MOOD_PROMPTS = {
    "Feel-good": (
        "An uplifting, cheerful and heartwarming movie about friendship, "
        "family bonds, kindness, humour, enjoyable adventures, celebrations "
        "and positive life experiences. The story leaves the audience feeling "
        "happy, hopeful, relaxed or emotionally satisfied."
    ),
    "Mind-bending": (
        "A thought-provoking psychological or science fiction mystery "
        "involving reality distortion, alternate realities, time loops, "
        "simulation, dreams, memory manipulation, identity confusion, "
        "unexpected revelations and complex plot twists."
    ),
    "Dark and intense": (
        "A dark, disturbing and suspenseful story involving crime, murder, "
        "revenge, psychological tension, manipulation, betrayal, violence, "
        "survival, dangerous characters, moral conflict or deeply unsettling "
        "situations."
    ),
    "Action-packed": (
        "A high-energy action adventure featuring intense fights, combat, "
        "chases, dangerous missions, assassinations, rescue operations, "
        "explosions, battles, survival challenges, stunts and thrilling "
        "physical confrontations."
    ),
    "Romantic": (
        "A love-focused story exploring romantic relationships, emotional "
        "connection, attraction, dating, marriage, heartbreak, commitment, "
        "passion, relationship conflicts and the challenges of being in love."
    ),
    "Inspirational": (
        "A motivating story about overcoming adversity, pursuing ambitious "
        "goals, personal growth, courage, perseverance, determination, "
        "self-belief, extraordinary achievement, resilience and triumph "
        "against difficult circumstances."
    ),
}



def train_model():
    """Train and save the hybrid recommendation model."""

    print("Loading and preprocessing movie data...")

    movies = preprocess()

    if movies.empty:
        raise ValueError("No movie records available for training.")

    print(f"Training on {len(movies):,} movies.")

    movie_texts = build_movie_text(movies)

    print("\nTraining TF-IDF vectorizer...")

    vectorizer = TfidfVectorizer(
        stop_words="english",
        max_features=20000,
        ngram_range=(1, 2),
        min_df=1,
    )

    tfidf_matrix = vectorizer.fit_transform(movie_texts)

    print("TF-IDF shape:", tfidf_matrix.shape)

    print("\nLoading semantic embedding model...")

    encoder = SentenceTransformer(EMBEDDING_MODEL)

    semantic_texts = [
        " ".join(
            str(movie.get(field, "") or "")
            for field in [
                "title",
                "genres",
                "overview",
                "keywords",
                "cast",
                "directors",
            ]
        )
        for movie in movies.to_dict("records")
    ]

    print("\nGenerating semantic embeddings...")

    embeddings = encoder.encode(
        semantic_texts,
        batch_size=64,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    embeddings = np.asarray(embeddings, dtype=np.float32)

    print("Embedding shape:", embeddings.shape)

    print("\nGenerating semantic mood embeddings...")

    mood_names = list(MOOD_PROMPTS.keys())
    mood_texts = [MOOD_PROMPTS[mood] for mood in mood_names]

    mood_embeddings = encoder.encode(
        mood_texts,
        batch_size=6,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )

    mood_embeddings = np.asarray(
        mood_embeddings,
        dtype=np.float32,
    )

    print("Mood embedding shape:", mood_embeddings.shape)


    print("\nCalculating TF-IDF similarity...")

    tfidf_similarity = cosine_similarity(
        tfidf_matrix,
        dense_output=True,
    ).astype(np.float32)

    print("Similarity matrix shape:", tfidf_similarity.shape)

    bundle = {
        "movies": movies,
        "vectorizer": vectorizer,
        "tfidf_matrix": tfidf_matrix,
        "similarity": tfidf_similarity,
        "semantic_embeddings": embeddings,
        "mood_embeddings": mood_embeddings,
        "mood_names": mood_names,
        "embedding_model": EMBEDDING_MODEL,
        "field_weights": FIELD_WEIGHTS,
    }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    print("\nSaving trained model...")

    with open(MODEL_PATH, "wb") as file:
        pickle.dump(
            bundle,
            file,
            protocol=pickle.HIGHEST_PROTOCOL,
        )

    print("\nCineMatch model trained successfully!")
    print("Total movies:", len(movies))
    print("Model saved:", MODEL_PATH)

    return bundle


if __name__ == "__main__":
    train_model()
