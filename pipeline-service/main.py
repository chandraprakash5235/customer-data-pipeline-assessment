"""
FastAPI Data Ingestion Pipeline
---------------------------------
Ingests customer data from the Flask mock server into PostgreSQL, and
exposes read endpoints over the ingested data.

Endpoints:
    POST /api/ingest             -> fetch from Flask, upsert into Postgres
    GET  /api/customers           -> paginated list from Postgres
    GET  /api/customers/{id}      -> single customer from Postgres
    GET  /api/health              -> health check
"""
from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db, init_db
from models.customer import Customer
from services.ingestion import run_ingestion, IngestionError

app = FastAPI(title="Customer Data Ingestion Pipeline", version="1.0.0")


@app.on_event("startup")
def on_startup():
    """Ensure the customers table exists before serving any requests."""
    init_db()


@app.get("/api/health")
def health_check():
    return {"status": "healthy", "service": "pipeline-service"}


@app.post("/api/ingest")
def ingest_data():
    """Fetch all customer data from the Flask mock server (walking
    pagination automatically) and upsert it into PostgreSQL."""
    try:
        result = run_ingestion()
        return result
    except IngestionError as exc:
        raise HTTPException(
            status_code=502, detail=f"Failed to fetch data from source: {exc}"
        )
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Ingestion failed: {exc}"
        )


@app.get("/api/customers")
def get_customers(
    page: int = Query(1, ge=1),
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Return a paginated list of customers from PostgreSQL, ordered
    deterministically by customer_id so pages are stable across calls."""
    total = db.query(func.count(Customer.customer_id)).scalar()

    offset = (page - 1) * limit
    rows = (
        db.query(Customer)
        .order_by(Customer.customer_id)
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "data": [row.to_dict() for row in rows],
        "total": total,
        "page": page,
        "limit": limit,
    }


@app.get("/api/customers/{customer_id}")
def get_customer(customer_id: str, db: Session = Depends(get_db)):
    """Return a single customer by ID, or 404 if not found."""
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()

    if customer is None:
        raise HTTPException(
            status_code=404,
            detail=f"Customer '{customer_id}' not found",
        )

    return customer.to_dict()
