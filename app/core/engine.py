# app/core/engine.py
# Full search pipeline: ingest → index → rank → return.
# Each function maps to exactly one pipeline stage.

import re
import math
from collections import Counter
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.models import Document, InvertedIndex


# ─────────────────────────────────────────────────────────────
# STAGE 1 — Document Storage
# Persist raw document and pre-compute token length.
# Length stored here so ranking never needs to re-tokenize.
# ─────────────────────────────────────────────────────────────
def create_document(db: Session, title: str, content: str) -> Document:
    tokens = tokenize(content)
    doc = Document(title=title, content=content, length=len(tokens))
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


# ─────────────────────────────────────────────────────────────
# STAGE 2 — Tokenization
# Lowercase + strip non-alphanumeric + whitespace split.
# No stemming/lemmatization here — add as a separate filter stage
# if relevance tuning requires it.
# ─────────────────────────────────────────────────────────────
def tokenize(text: str) -> list[str]:
    text   = text.lower()
    text   = re.sub(r"[^a-z0-9\s]", "", text)
    tokens = text.split()
    return tokens


# ─────────────────────────────────────────────────────────────
# STAGE 3 — Index Building
# Build term → (doc_id, freq) postings for a single document.
# Called immediately after create_document.
# Performance: bulk insert via db.add_all avoids per-row commits.
# ─────────────────────────────────────────────────────────────
def build_index_for_document(db: Session, document: Document) -> None:
    tokens      = tokenize(document.content)
    term_counts = Counter(tokens)

    rows = [
        InvertedIndex(term=term, document_id=document.id, frequency=freq)
        for term, freq in term_counts.items()
    ]
    db.add_all(rows)
    db.commit()


# ─────────────────────────────────────────────────────────────
# STAGE 4a — Corpus Statistics: Total Documents (N)
# N is required for IDF computation in BM25.
# Performance: COUNT(*) is O(1) on indexed PK in SQLite/Postgres.
# ─────────────────────────────────────────────────────────────
def get_total_documents(db: Session) -> int:
    return db.query(func.count(Document.id)).scalar()


# ─────────────────────────────────────────────────────────────
# STAGE 4b — Corpus Statistics: Document Frequency (df)
# df(t) = number of documents containing term t.
# Performance: computed per-term per-query. For high-QPS systems,
# cache df values in Redis or a separate stats table.
# ─────────────────────────────────────────────────────────────
def get_document_frequency(db: Session, term: str) -> int:
    return (
        db.query(func.count(InvertedIndex.document_id))
        .filter(InvertedIndex.term == term)
        .scalar()
    )


# ─────────────────────────────────────────────────────────────
# STAGE 4c — Corpus Statistics: Average Document Length
# avg_dl is a corpus-level constant used in BM25 length normalization.
# Performance: AVG(length) scans all rows. Materialize this value
# in a stats table and update incrementally on document ingest.
# ─────────────────────────────────────────────────────────────
def get_average_document_length(db: Session) -> float:
    result = db.query(func.avg(Document.length)).scalar()
    return float(result) if result else 0.0


# ─────────────────────────────────────────────────────────────
# STAGE 5 — Query Parsing
# Apply identical tokenization pipeline as indexing.
# Ensures query terms match index terms exactly.
# ─────────────────────────────────────────────────────────────
def parse_query(query: str) -> list[str]:
    return tokenize(query)


# ─────────────────────────────────────────────────────────────
# STAGE 6 — Fetch Postings
# Retrieve all (doc_id, freq) pairs for a set of query terms.
# Returns dict: {term: [(doc_id, freq), ...]}
# Only scans rows where term IN query_terms — no full index scan.
# ─────────────────────────────────────────────────────────────
def fetch_postings(db: Session, terms: list[str]) -> dict[str, list[tuple[int, int]]]:
    rows = (
        db.query(InvertedIndex)
        .filter(InvertedIndex.term.in_(terms))
        .all()
    )

    postings: dict[str, list[tuple[int, int]]] = {t: [] for t in terms}
    for row in rows:
        postings[row.term].append((row.document_id, row.frequency))

    return postings


# ─────────────────────────────────────────────────────────────
# STAGE 7 — BM25 Scoring
# Stateless scoring function — all statistics passed as args.
# k1 controls term frequency saturation. b controls length normalization.
# Default values (k1=1.5, b=0.75) are standard Elasticsearch defaults.
# ─────────────────────────────────────────────────────────────
def bm25_score(
    tf: int,
    df: int,
    N: int,
    doc_len: int,
    avg_doc_len: float,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    if N == 0 or avg_doc_len == 0:
        return 0.0

    idf = math.log((N - df + 0.5) / (df + 0.5) + 1)

    numerator   = tf * (k1 + 1)
    denominator = tf + k1 * (1 - b + b * (doc_len / avg_doc_len))

    return idf * (numerator / denominator)


# ─────────────────────────────────────────────────────────────
# STAGE 8 — Rank Documents
# Aggregate per-term BM25 scores across all matching documents.
# Scores are summed (additive model) — standard for multi-term queries.
# Returns: sorted list of (doc_id, score) descending.
# ─────────────────────────────────────────────────────────────
def rank_documents(
    db: Session,
    postings: dict[str, list[tuple[int, int]]],
    N: int,
    avg_doc_len: float,
) -> list[tuple[int, float]]:

    scores: dict[int, float] = {}

    for term, posting_list in postings.items():
        df = get_document_frequency(db, term)

        for doc_id, tf in posting_list:
            doc = db.query(Document).filter(Document.id == doc_id).first()
            if doc is None:
                continue

            score = bm25_score(
                tf=tf,
                df=df,
                N=N,
                doc_len=doc.length,
                avg_doc_len=avg_doc_len,
            )
            scores[doc_id] = scores.get(doc_id, 0.0) + score

    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


# ─────────────────────────────────────────────────────────────
# STAGE 9 — Search (Pipeline Orchestrator)
# Coordinates all stages. Single entry point for query execution.
# top_k limits result set before doc hydration.
# ─────────────────────────────────────────────────────────────
def search(db: Session, query: str, top_k: int = 10) -> list[dict]:
    terms       = parse_query(query)
    postings    = fetch_postings(db, terms)
    N           = get_total_documents(db)
    avg_doc_len = get_average_document_length(db)

    ranked = rank_documents(db, postings, N, avg_doc_len)[:top_k]

    results = []
    for doc_id, score in ranked:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc:
            results.append({
                "id":    doc.id,
                "title": doc.title,
                "score": round(score, 4),
            })

    return results