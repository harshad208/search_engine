# tests/test_pipeline.py
# Validates the full pipeline end-to-end against an in-memory SQLite DB.

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.models.models import Document, InvertedIndex
from app.core.engine import (
    create_document,
    tokenize,
    build_index_for_document,
    get_total_documents,
    get_document_frequency,
    get_average_document_length,
    parse_query,
    fetch_postings,
    bm25_score,
    rank_documents,
    search,
)

# ── Fixtures ──────────────────────────────────────────────────

@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    yield session
    session.close()


# ── Stage 2: Tokenize ─────────────────────────────────────────

def test_tokenize_lowercases_and_strips():
    tokens = tokenize("Hello, World! BM25 is great.")
    assert tokens == ["hello", "world", "bm25", "is", "great"]


# ── Stage 1+3: Ingest ─────────────────────────────────────────

def test_create_document_sets_length(db):
    doc = create_document(db, "Test", "the quick brown fox")
    assert doc.length == 4


def test_build_index_creates_postings(db):
    doc = create_document(db, "Test", "cat cat dog")
    build_index_for_document(db, doc)

    cat_rows = db.query(InvertedIndex).filter(InvertedIndex.term == "cat").all()
    assert len(cat_rows) == 1
    assert cat_rows[0].frequency == 2


# ── Stage 4: Corpus Stats ─────────────────────────────────────

def test_get_total_documents(db):
    create_document(db, "A", "foo bar")
    create_document(db, "B", "baz qux")
    assert get_total_documents(db) == 2


def test_get_document_frequency(db):
    d1 = create_document(db, "D1", "cat sat on mat")
    d2 = create_document(db, "D2", "cat in the hat")
    build_index_for_document(db, d1)
    build_index_for_document(db, d2)
    assert get_document_frequency(db, "cat") == 2
    assert get_document_frequency(db, "sat") == 1


def test_get_average_document_length(db):
    create_document(db, "A", "one two three")    # length 3
    create_document(db, "B", "one two three four five")  # length 5
    avg = get_average_document_length(db)
    assert avg == 4.0


# ── Stage 5: Query Parsing ────────────────────────────────────

def test_parse_query_normalizes():
    assert parse_query("Quick Brown FOX") == ["quick", "brown", "fox"]


# ── Stage 6: Fetch Postings ───────────────────────────────────

def test_fetch_postings_returns_correct_structure(db):
    doc = create_document(db, "D", "python search engine")
    build_index_for_document(db, doc)
    postings = fetch_postings(db, ["python", "search"])
    assert len(postings["python"]) == 1
    assert postings["python"][0][1] == 1  # frequency


# ── Stage 7: BM25 Score ───────────────────────────────────────

def test_bm25_score_higher_tf_scores_higher():
    score_low  = bm25_score(tf=1, df=1, N=10, doc_len=10, avg_doc_len=10)
    score_high = bm25_score(tf=5, df=1, N=10, doc_len=10, avg_doc_len=10)
    assert score_high > score_low


def test_bm25_score_zero_corpus():
    assert bm25_score(tf=1, df=1, N=0, doc_len=5, avg_doc_len=0) == 0.0


# ── Stage 9: Full Search ──────────────────────────────────────

def test_search_returns_ranked_results(db):
    d1 = create_document(db, "Python Guide", "python is a great language python python")
    d2 = create_document(db, "Java Guide", "java is also a language")
    build_index_for_document(db, d1)
    build_index_for_document(db, d2)

    results = search(db, "python", top_k=5)
    assert len(results) > 0
    assert results[0]["title"] == "Python Guide"


def test_search_empty_match(db):
    doc = create_document(db, "Doc", "unrelated content here")
    build_index_for_document(db, doc)
    results = search(db, "zzznomatch")
    assert results == []