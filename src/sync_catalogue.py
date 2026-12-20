"""Fetch a starter catalogue from TMDB for Hindi, Tamil, Telugu, Malayalam, Kannada and English films.
Run from project root: python -m src.sync_catalogue
"""
from __future__ import annotations
import os, time
from pathlib import Path
import pandas as pd
import requests
from .tmdb_config import get_token, BASE

LANGUAGES = {"hi":"Hindi / Bollywood","ta":"South Indian","te":"South Indian","ml":"South Indian","kn":"South Indian","en":"Hollywood / English"}
OUT = Path(__file__).resolve().parents[1] / "data" / "tmdb_catalogue.csv"


def main(pages_per_language=4):
    token=get_token()
    if not token:
        raise SystemExit("TMDB token missing. Add TMDB_READ_ACCESS_TOKEN to .streamlit/secrets.toml or environment.")
    headers={"Authorization":f"Bearer {token}","accept":"application/json"}
    rows=[]
    for lang, group in LANGUAGES.items():
        for page in range(1, pages_per_language+1):
            params={"with_original_language":lang,"sort_by":"popularity.desc","include_adult":"false","page":page,"language":"en-US"}
            r=requests.get(f"{BASE}/discover/movie",headers=headers,params=params,timeout=30)
            r.raise_for_status()
            for m in r.json().get("results",[]):
                rows.append({"movie_id":m.get("id"),"title":m.get("title") or m.get("original_title"),"overview":m.get("overview") or "",
                    "genres":"[]","keywords":"[]","original_language":lang,"release_date":m.get("release_date") or "",
                    "vote_average":m.get("vote_average"),"poster_path":m.get("poster_path") or "",
                    "spoken_languages":"","region_group":group})
            time.sleep(0.15)
    df=pd.DataFrame(rows).drop_duplicates(subset="movie_id")
    OUT.parent.mkdir(parents=True,exist_ok=True)
    df.to_csv(OUT,index=False)
    print(f"Saved {len(df):,} TMDB catalogue records to {OUT}")
    print("Note: language here means original language; it does not certify Hindi dubbing availability.")

if __name__ == "__main__": main()
