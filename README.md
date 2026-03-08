# Search Engine

A minimal information retrieval engine built with Python, FastAPI, PostgreSQL, and SQLAlchemy.
Implements the full BM25 search pipeline from document ingestion to ranked results.

---

## Tech Stack

| Layer | Technology |
|---|---|
| API | FastAPI |
| ORM | SQLAlchemy 2.x |
| Database | PostgreSQL |
| Migrations | Alembic |
| Ranking | BM25 |
| Runtime | Python 3.13 |
| Server | Uvicorn |
| Package Manager | uv |
| API Client | Bruno |

---

## Project Structure

```
search_engine/
├── app/
│   ├── api/
│   │   ├── routes.py           # POST /documents, GET /search
│   │   └── schemas.py          # Pydantic request/response models
│   ├── core/
│   │   └── engine.py           # Full search pipeline (11 functions)
│   ├── db/
│   │   └── database.py         # PostgreSQL connection + session
│   ├── models/
│   │   └── models.py           # Document + InvertedIndex ORM models
│   └── main.py                 # FastAPI app entry point
├── alembic/
│   ├── versions/
│   │   └── 0001_initial_schema.py
│   ├── env.py
│   └── script.py.mako
├── bruno/
│   ├── bruno.json
│   ├── environments/
│   │   └── local.bru
│   ├── documents/
│   │   ├── ingest_document.bru
│   │   └── ingest_document_2.bru
│   └── search/
│       ├── search_bm25.bru
│       ├── search_no_match.bru
│       └── search_empty_query.bru
├── tests/
│   └── test_pipeline.py
├── .env.example
├── .gitignore
├── .python-version
├── alembic.ini
├── pyproject.toml
├── uv.lock
└── README.md
```

---

## Search Pipeline

```
1. create_document       →  store raw document + token length
2. tokenize              →  lowercase, strip punctuation, split
3. build_index           →  term → (doc_id, frequency) postings
4. corpus_stats          →  N, df(t), avg_doc_length
5. parse_query           →  apply same tokenization as indexing
6. fetch_postings        →  retrieve matching postings from index
7. bm25_score            →  compute relevance score per term
8. rank_documents        →  aggregate + sort by score descending
9. search                →  orchestrate full pipeline, return top-k
```

---

## Local Setup

### 1. Install uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Verify:
```bash
uv --version
```

### 2. Clone the repository

```bash
git clone <repo-url>
cd search_engine
```

### 3. Install dependencies

```bash
# installs all runtime + dev dependencies, creates .venv automatically
uv sync --dev
```

### 4. Configure environment

```bash
cp .env.example .env
# edit .env with your PostgreSQL credentials
```

`.env` structure:
```
POSTGRES_USER=search_user
POSTGRES_PASSWORD=yourpassword
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=search_engine_db
```

### 5. Create PostgreSQL database and user

Run in DBeaver or psql connected to the `postgres` database:

```sql
CREATE USER search_user WITH PASSWORD 'yourpassword' LOGIN;

CREATE DATABASE search_engine_db
WITH OWNER = search_user
ENCODING = 'UTF8'
TEMPLATE = template0;
```

Then connect to `search_engine_db` and run:

```sql
ALTER SCHEMA public OWNER TO search_user;
GRANT ALL ON SCHEMA public TO search_user;
GRANT ALL PRIVILEGES ON DATABASE search_engine_db TO search_user;
```

### 6. Run migrations

```bash
uv run alembic upgrade head
```

Expected output:
```
INFO  [alembic.runtime.migration] Running upgrade  -> 0001, initial_schema
```

### 7. Start the server

```bash
uv run uvicorn app.main:app --reload
```

Server runs at `http://localhost:8000`
Interactive docs at `http://localhost:8000/docs`

---

## API Endpoints

### POST `/api/v1/documents`

Ingest a document into the search index.

**Request:**
```json
{
  "title": "Introduction to Information Retrieval",
  "content": "Information retrieval is the process of obtaining relevant resources from a collection."
}
```

**Response `201`:**
```json
{
  "id": 1,
  "title": "Introduction to Information Retrieval",
  "length": 47
}
```

---

### GET `/api/v1/search`

Query the index and return BM25-ranked results.

**Request:**
```
GET /api/v1/search?q=BM25+ranking&top_k=5
```

**Response `200`:**
```json
{
  "query": "BM25 ranking",
  "results": [
    {
      "id": 2,
      "title": "BM25 Ranking Algorithm",
      "score": 1.8734
    },
    {
      "id": 1,
      "title": "Introduction to Information Retrieval",
      "score": 0.9213
    }
  ]
}
```

**Parameters:**

| Param | Type | Default | Description |
|---|---|---|---|
| `q` | string | required | Search query |
| `top_k` | integer | 10 | Max results to return |

---

## Bruno API Collection

All requests are in the `bruno/` folder. Import by opening the folder in Bruno.

### Setup

1. Open Bruno app
2. Click **Open Collection**
3. Select the `bruno/` folder (not a file inside it)
4. Top-right dropdown → select **local** environment
5. Run requests in order

### Request sequence

```
documents/ingest_document.bru       →  POST first document
documents/ingest_document_2.bru     →  POST second document
search/search_bm25.bru              →  GET ranked results
search/search_no_match.bru          →  GET empty results
search/search_empty_query.bru       →  GET 400 error
```

---

## Alembic Migration Commands

```bash
# apply all migrations
uv run alembic upgrade head

# roll back one step
uv run alembic downgrade -1

# roll back everything
uv run alembic downgrade base

# create new migration after model changes
uv run alembic revision --autogenerate -m "description"

# check current applied revision
uv run alembic current

# view full migration history
uv run alembic history
```

---

## Running Tests

```bash
uv run pytest tests/ -v
```

Tests use an in-memory SQLite database — no PostgreSQL required for the test suite.

---

## Dependency Management — uv

```bash
# add a new runtime dependency
uv add httpx

# add a dev-only dependency
uv add --dev black

# remove a dependency
uv remove httpx

# sync after pulling changes from git
uv sync --dev

# upgrade a specific package
uv add fastapi --upgrade

# show installed packages
uv pip list
```

### What to commit vs ignore

Always commit:
```
pyproject.toml    ← dependency definitions
uv.lock           ← exact pinned versions for reproducible builds
```

Never commit:
```
.venv/            ← regenerated via uv sync
.env              ← contains credentials
```

---

## Known Performance Bottlenecks

| Area | Issue | Fix |
|---|---|---|
| Performance | `get_document_frequency()` runs per query term | Materialize df into a `corpus_stats` table |
| Performance | `rank_documents()` fetches each doc individually | Batch fetch with `WHERE id IN (...)` |
| Scalability | SQLite used in tests, not production parity | Use `pytest-postgresql` for integration tests |
| Architecture | Indexing is synchronous on ingest | Move to background task queue (Celery / ARQ) |