# app/api/routes.py

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.api.schemas import DocumentCreate, DocumentResponse, SearchResponse
from app.core.engine import (
    create_document,
    build_index_for_document,
    search,
)

router = APIRouter()


@router.post("/documents", response_model=DocumentResponse, status_code=201)
def ingest_document(payload: DocumentCreate, db: Session = Depends(get_db)):
    """
    Pipeline stages executed:
      1. create_document  → persist + compute length
      2. build_index_for_document → tokenize + build postings
    """
    doc = create_document(db, title=payload.title, content=payload.content)
    build_index_for_document(db, doc)
    return doc


@router.get("/search", response_model=SearchResponse)
def search_documents(q: str, top_k: int = 10, db: Session = Depends(get_db)):
    """
    Pipeline stages executed:
      5. parse_query
      6. fetch_postings
      4a-4c. corpus stats
      7. bm25_score
      8. rank_documents
    """
    if not q.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    results = search(db, query=q, top_k=top_k)
    return SearchResponse(query=q, results=results)