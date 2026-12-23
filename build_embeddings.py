import pandas as pd
import pickle
import numpy as np
from sentence_transformers import SentenceTransformer

# Load movies
movies = pd.read_pickle("artifacts/movies.pkl")

model = SentenceTransformer('all-MiniLM-L6-v2')

# Create text for each movie
def build_text(row):
    return str(row['title'])

texts = movies.apply(build_text, axis=1).tolist()

# Generate embeddings
embeddings = model.encode(texts, show_progress_bar=True)

# Save updated embeddings
with open("artifacts/embeddings.pkl", "wb") as f:
    pickle.dump(np.array(embeddings), f)

print("✅ Embeddings rebuilt successfully!")