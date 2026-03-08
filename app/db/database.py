# app/db/database.py
# PostgreSQL connection via SQLAlchemy 2.x.
# Connection parameters loaded from environment — no hardcoded credentials.
# Connection pool tuned for FastAPI's async workload under uvicorn workers.

import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv()

# ─────────────────────────────────────────────────────────────
# BUILD CONNECTION URL FROM ENV
# Keeps credentials out of source code.
# In production, inject these via Docker secrets / K8s env vars.
# ─────────────────────────────────────────────────────────────
POSTGRES_USER     = os.getenv("POSTGRES_USER", "search_user")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "yourpassword")
POSTGRES_HOST     = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT     = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_DB       = os.getenv("POSTGRES_DB", "search_engine_db")

DATABASE_URL = (
    f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
)

# ─────────────────────────────────────────────────────────────
# ENGINE
# pool_size     — persistent connections kept alive per worker process
# max_overflow  — extra connections allowed beyond pool_size under burst load
# pool_timeout  — seconds to wait for a free connection before raising
# pool_pre_ping — validates connection before checkout; handles stale sockets
# ─────────────────────────────────────────────────────────────
engine = create_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    pool_pre_ping=True,
    echo=False,  # set True to log all SQL — dev only, never prod
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


# ─────────────────────────────────────────────────────────────
# DEPENDENCY INJECTION
# Used in FastAPI route handlers via Depends(get_db).
# Guarantees session is closed even if handler raises.
# ─────────────────────────────────────────────────────────────
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()