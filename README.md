# CineMatch — Movie Recommender

A content-based movie recommender using CountVectorizer + cosine-neighbour search, with an optional TMDB catalogue expansion and poster enrichment.

## 1. Keep your existing data
Keep the original files at `data/movies.csv` and `data/credits.csv`. Do not delete `embeddings.pkl` or other backups until the new app has been tested; this version trains its own `artifacts/recommender.pkl`.

## 2. Install
```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# Windows CMD: .venv\Scripts\activate.bat
pip install -r requirements.txt
```

## 3. Configure TMDB (for posters + larger catalogue)
Create a TMDB account and request an API Read Access Token in account API settings. Create `.streamlit/secrets.toml` from `.streamlit/secrets.toml.example` and paste the token. Do not commit this file to GitHub. The app can still run without a token, but posters and catalogue syncing will be unavailable.

## 4. Expand catalogue (optional but recommended)
```bash
python -m src.sync_catalogue
```
This fetches a starter set of popular titles with original languages Hindi, English, Tamil, Telugu, Malayalam and Kannada into `data/tmdb_catalogue.csv`. Edit `pages_per_language` in `src/sync_catalogue.py` to fetch more pages (20 titles/page). Re-running replaces the generated TMDB CSV.

Important: this labels a film by its **original language**. It does not prove that Hindi audio dubbing exists. Do not label a Tamil/Telugu/English film as Hindi-dubbed unless you verify that audio track from a trusted provider/source.

## 5. Train and run
```bash
python -m src.model
streamlit run app/app.py
```

## 6. Push to GitHub safely
Never upload `.streamlit/secrets.toml`, your API token, `.venv`, or large generated pickle files. Keep `data/tmdb_catalogue.csv` optional; it can be regenerated.

## TMDB attribution
This product uses the TMDB API but is not endorsed or certified by TMDB. See https://developer.themoviedb.org/docs/authentication-application
