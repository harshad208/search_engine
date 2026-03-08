# app/api/schemas.py

from pydantic import BaseModel


class DocumentCreate(BaseModel):
    title:   str
    content: str


class DocumentResponse(BaseModel):
    id:     int
    title:  str
    length: int

    model_config = {"from_attributes": True}


class SearchResult(BaseModel):
    id:    int
    title: str
    score: float


class SearchResponse(BaseModel):
    query:   str
    results: list[SearchResult]
