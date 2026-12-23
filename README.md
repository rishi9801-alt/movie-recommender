**# CineMatch â€” AI-Powered Movie Discovery \& Recommendation Platform**



CineMatch is an evolving entertainment discovery platform designed to help users discover movies and television content through AI-powered recommendations, catalogue search, poster enrichment, and streaming availability information.



The project is being upgraded from a traditional content-based movie recommender into a global entertainment discovery platform.



**## Features**



**### 1. AI Recommendation Engine V2**

\- Content-based movie recommendations.

\- TF-IDF and semantic embeddings.

\- Story, genre, keyword, cast, and director-based relevance.

\- Mood-based discovery.

\- Recommendation diversity to reduce repetitive results.



**### 2. Discover**

\- Search and explore entertainment titles.

\- Movie catalogue integration.

\- Poster and metadata enrichment.

\- Recommendation-based discovery.



**### 3. Where to Watch**

\- Streaming provider availability through TMDB.

\- Regional provider information.

\- Legal streaming discovery.

\- Additional free and public-domain content pathways.



**### 4. Admin Dashboard**

\- Catalogue management utilities.

\- Administrative application interface.

\- Support for catalogue maintenance and monitoring.



**### 5. CineMatch Global â€” Under Development**

The next development phase aims to expand CineMatch into a worldwide entertainment catalogue covering:

\- International movies and television series.

\- Anime and Asian entertainment.

\- Korean and other regional content.

\- Multiple languages and release years.

\- Popular, top-rated, trending, and recently added titles.

\- Automated catalogue ingestion and validation.



An automated AI Catalogue Engine is being developed with validation and safety checks to improve catalogue quality.



\## Technology Stack



| Component | Technology |

|---|---|

| Frontend | Streamlit |

| Backend | Python |

| Recommendation Engine | Scikit-learn, TF-IDF |

| Semantic Search | Sentence Transformers |

| Database | SQLite (existing search and provider databases); PostgreSQL planned for the global catalogue |

| Entertainment Metadata | TMDB API |

| Data Processing | Pandas, NumPy |

| Version Control | Git and GitHub |



\## Project Structure



```text

movie-recommender/

â”‚

â”œâ”€â”€ app/

â”‚   â”œâ”€â”€ app.py

â”‚   â”œâ”€â”€ admin.py

â”‚   â””â”€â”€ watch.py

â”‚

â”œâ”€â”€ artifacts/

â”‚   â””â”€â”€ recommender\_v2.pkl

â”‚

â”œâ”€â”€ data/

â”‚   â”œâ”€â”€ movies.csv

â”‚   â”œâ”€â”€ credits.csv

â”‚   â””â”€â”€ ...

â”‚

â”œâ”€â”€ src/

â”‚   â”œâ”€â”€ catalogue\_automation/

â”‚   â”œâ”€â”€ model.py

â”‚   â”œâ”€â”€ model\_v2.py

â”‚   â”œâ”€â”€ recommend.py

â”‚   â”œâ”€â”€ recommend\_v2.py

â”‚   â”œâ”€â”€ global\_search.py

â”‚   â”œâ”€â”€ search\_engine.py

â”‚   â”œâ”€â”€ tmdb.py

â”‚   â”œâ”€â”€ free\_movies.py

â”‚   â””â”€â”€ youtube.py

â”‚

â”œâ”€â”€ requirements.txt

â”œâ”€â”€ README.md

â””â”€â”€ .gitignore

```



\*Generated datasets, databases, model artifacts, and temporary files are not necessarily included in the GitHub repository.\*



**## Installation**



Clone the repository:



```bash

git clone https://github.com/rishi9801-alt/movie-recommender.git

cd movie-recommender

```



Create and activate a virtual environment:



```bash

python -m venv .venv

```



Windows PowerShell:



```powershell

.venv\\Scripts\\Activate.ps1

```



Install dependencies:



```bash

pip install -r requirements.txt

```



**## TMDB Configuration**



CineMatch uses the TMDB API for entertainment metadata, posters, and streaming-provider information.



1\. Create a TMDB account.

2\. Request an API Read Access Token.

3\. Configure the token in `.streamlit/secrets.toml`.



Example:



```toml

TMDB\_READ\_ACCESS\_TOKEN = "YOUR\_TMDB\_READ\_ACCESS\_TOKEN"

```



Never commit API tokens, credentials, or private configuration files to GitHub.



**## Run the Application**



```bash

streamlit run app/app.py

```



\*\*Note:\*\* The application also requires its relevant local datasets, dependencies, and recommendation model artifacts. These generated files may need to be obtained or created separately because they are excluded from Git.



**## Development Roadmap**



\- \[x] Initial content-based recommendation system.

\- \[x] Recommendation Engine V2.

\- \[x] TMDB metadata and poster integration.

\- \[x] Streaming-provider integration.

\- \[x] Watch and Admin application modules.

\- \[x] Global catalogue ingestion research and staging.

\- \[ ] Universal global catalogue database.

\- \[ ] Automated AI catalogue validation and ingestion.

\- \[ ] Expanded international movie and TV discovery.

\- \[ ] Automated catalogue updates and rankings.

\- \[ ] Production-ready global search infrastructure.



**## TMDB Attribution**



This product uses the TMDB API but is not endorsed or certified by TMDB.



API documentation: https://developer.themoviedb.org/docs



\---



\*\*CineMatch â€” Discover Beyond Boundaries.\*\*



Built with Python and a passion for intelligent entertainment discovery.
