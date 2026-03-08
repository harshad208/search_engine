# app/main.py

from fastapi import FastAPI
from app.db.database import Base, engine
from app.api.routes import router

# Create all tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Search Engine", version="1.0.0")
app.include_router(router, prefix="/api/v1")