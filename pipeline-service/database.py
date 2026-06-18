"""
Database connection setup using SQLAlchemy.

Reads DATABASE_URL from environment (set via docker-compose), falling back
to a local default so the service is also runnable outside Docker for
quick testing.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:password@localhost:5432/customer_db",
)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a DB session and ensures it is
    closed after the request, even if an exception is raised."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Create all tables if they don't already exist. Safe to call
    repeatedly - SQLAlchemy only creates what's missing."""
    Base.metadata.create_all(bind=engine)
