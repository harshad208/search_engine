# app/models/models.py
# Two tables: documents and inverted index entries.
# doc_length is stored at write time to avoid recomputation during ranking.

from sqlalchemy import Column, Integer, String, Float, ForeignKey, Index
from app.db.database import Base


class Document(Base):
    __tablename__ = "documents"

    id      = Column(Integer, primary_key=True, index=True)
    title   = Column(String, nullable=False)
    content = Column(String, nullable=False)
    length  = Column(Integer, nullable=False)  # token count


class InvertedIndex(Base):
    __tablename__ = "inverted_index"

    id          = Column(Integer, primary_key=True, index=True)
    term        = Column(String, nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    frequency   = Column(Integer, nullable=False)

    __table_args__ = (
        Index("ix_term_docid", "term", "document_id"),
    )