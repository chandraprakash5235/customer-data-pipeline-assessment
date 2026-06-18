"""
Ingestion service.

Responsible for:
    1. Fetching ALL customer records from the Flask mock server,
       transparently walking pagination until exhausted. This part uses
       the `dlt` library's resource/extract primitives, which give us
       a clean generator-based interface for paginated REST sources.
    2. Upserting those records into PostgreSQL.

Why dlt is used the way it is below:
    dlt's `destination.postgres` + write_disposition="merge" pipeline is
    designed to fully own its destination tables (it adds bookkeeping
    columns like `_dlt_load_id` / `_dlt_id` and manages its own schema
    by default). That's great when dlt owns the whole dataset, but this
    assessment specifies an exact `customers` table schema that must
    also be read by plain SQLAlchemy in main.py. To guarantee the table
    matches that schema exactly (no extra columns, correct types) the
    extract step uses dlt's @dlt.resource pagination pattern, while the
    load step performs an explicit INSERT ... ON CONFLICT (customer_id)
    DO UPDATE against the existing SQLAlchemy-defined `customers` table.
    This keeps dlt genuinely in the pipeline for the extract/paginate
    concern, while keeping the persisted schema exactly as specified.
"""
import os
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterator, List

import dlt
import httpx
from sqlalchemy.dialects.postgresql import insert as pg_insert

from database import SessionLocal
from models.customer import Customer

FLASK_BASE_URL = os.getenv("FLASK_BASE_URL", "http://mock-server:5000")
INGEST_PAGE_LIMIT = int(os.getenv("INGEST_PAGE_LIMIT", "10"))


class IngestionError(Exception):
    """Raised when fetching from the upstream Flask service fails."""


@dlt.resource(name="customers_raw")
def customers_paginated_resource() -> Iterator[Dict[str, Any]]:
    """dlt resource that walks Flask's pagination and yields raw
    customer records one at a time.

    Uses the `total` field returned by Flask to know when to stop,
    rather than assuming a fixed number of pages up front.
    """
    page = 1

    with httpx.Client(timeout=10.0) as client:
        while True:
            url = f"{FLASK_BASE_URL}/api/customers"
            params = {"page": page, "limit": INGEST_PAGE_LIMIT}

            try:
                response = client.get(url, params=params)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise IngestionError(
                    f"Failed to fetch page {page} from Flask service: {exc}"
                ) from exc

            payload = response.json()
            batch = payload.get("data", [])
            total = payload.get("total", 0)

            for record in batch:
                yield record

            fetched_so_far = (page - 1) * INGEST_PAGE_LIMIT + len(batch)
            if not batch or fetched_so_far >= total:
                break

            page += 1


def fetch_all_customers() -> List[Dict[str, Any]]:
    """Materialize the dlt extract resource into a plain list.

    Kept as a separate function (rather than consuming the generator
    inline) so the extract step is easy to unit test independently of
    the database load step.
    """
    return list(customers_paginated_resource())


def _coerce_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize a raw JSON customer record's types before loading.

    Flask serializes dates and decimals as plain strings/numbers; here we
    coerce them to native Python types so they land in Postgres as
    proper DATE / NUMERIC / TIMESTAMP values rather than text.
    """
    record = dict(raw)

    dob = record.get("date_of_birth")
    if dob:
        try:
            record["date_of_birth"] = datetime.strptime(dob, "%Y-%m-%d").date()
        except (ValueError, TypeError):
            record["date_of_birth"] = None
    else:
        record["date_of_birth"] = None

    created = record.get("created_at")
    if created:
        try:
            record["created_at"] = datetime.fromisoformat(created)
        except (ValueError, TypeError):
            record["created_at"] = None
    else:
        record["created_at"] = None

    balance = record.get("account_balance")
    if balance is not None:
        try:
            record["account_balance"] = Decimal(str(balance))
        except (InvalidOperation, TypeError):
            record["account_balance"] = None

    return record


def upsert_customers(records: List[Dict[str, Any]]) -> int:
    """Upsert a batch of customer records into Postgres.

    Uses Postgres's native ON CONFLICT (customer_id) DO UPDATE, which is
    a single round-trip, atomic upsert - inserting new customer_ids and
    updating every column for ones that already exist.
    """
    if not records:
        return 0

    coerced = [_coerce_record(r) for r in records]

    db = SessionLocal()
    try:
        stmt = pg_insert(Customer).values(coerced)
        update_columns = {
            col.name: getattr(stmt.excluded, col.name)
            for col in Customer.__table__.columns
            if col.name != "customer_id"
        }
        stmt = stmt.on_conflict_do_update(
            index_elements=["customer_id"],
            set_=update_columns,
        )
        db.execute(stmt)
        db.commit()
        return len(coerced)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def run_ingestion() -> Dict[str, Any]:
    """Fetch all customers from Flask and upsert them into Postgres.

    Returns a summary dict suitable for the /api/ingest response.
    """
    records = fetch_all_customers()
    processed = upsert_customers(records)

    return {
        "status": "success",
        "records_processed": processed,
    }
