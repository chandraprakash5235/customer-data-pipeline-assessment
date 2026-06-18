# Customer Data Pipeline

A small data pipeline made of three Docker services: a Flask mock API serving
customer records from a JSON file, a FastAPI service that ingests that data
into PostgreSQL (using `dlt` for extraction and an explicit upsert for the
load step), and PostgreSQL itself for storage.

```
Flask (mock-server, :5000)  --JSON-->  FastAPI (pipeline-service, :8000)  --upsert-->  PostgreSQL (:5432)
                                                  |
                                                  +--> GET endpoints read back from Postgres
```

## Project structure

```
project-root/
├── docker-compose.yml
├── README.md
├── mock-server/
│   ├── app.py              # Flask app: /api/customers, /api/customers/{id}, /api/health
│   ├── generate_data.py     # one-off script used to produce data/customers.json
│   ├── data/customers.json  # 25 mock customer records
│   ├── Dockerfile
│   └── requirements.txt
└── pipeline-service/
    ├── main.py               # FastAPI app: /api/ingest, /api/customers, /api/customers/{id}
    ├── database.py           # SQLAlchemy engine/session setup
    ├── models/customer.py    # SQLAlchemy Customer model
    ├── services/ingestion.py # dlt-based extraction + Postgres upsert logic
    ├── Dockerfile
    └── requirements.txt
```

## Running it

Prerequisites: Docker Desktop running, `docker-compose` available.

```bash
docker-compose up -d --build
```

This starts Postgres, the Flask mock server, and the FastAPI pipeline
service. The pipeline service waits for Postgres's healthcheck before
starting, and creates the `customers` table automatically on startup.

### Test the Flask mock server

```bash
curl http://localhost:5000/api/health
curl "http://localhost:5000/api/customers?page=1&limit=5"
curl http://localhost:5000/api/customers/CUST0001
```

### Run ingestion

```bash
curl -X POST http://localhost:8000/api/ingest
```

This fetches every page of customer data from Flask and upserts it into
the `customers` table in Postgres. It's safe to call repeatedly — running
it twice in a row does not create duplicate rows (this is verified during
development against a real Postgres instance).

### Read ingested data back

```bash
curl "http://localhost:8000/api/customers?page=1&limit=5"
curl http://localhost:8000/api/customers/CUST0001
```

A request for a customer ID that doesn't exist returns a 404 with a JSON
error body, from both services.

## Design decisions worth knowing about

**Why dlt is used the way it is.** The assessment calls for `dlt` as the
ingestion library, and for upserting into a specific, fixed schema (the
`customers` table with exact column types). Those two requirements pull in
slightly different directions: dlt's typical Postgres destination
(`write_disposition="merge"`) is designed to fully own the tables it writes
to — it adds its own bookkeeping columns (`_dlt_load_id`, `_dlt_id`) and
manages schema migrations itself. That's a great fit when dlt owns the whole
dataset, but here the same `customers` table also needs to be read back
through plain SQLAlchemy models with the exact schema specified in the brief.

To satisfy both requirements honestly, `services/ingestion.py` uses dlt for
the part it's genuinely good at — `@dlt.resource`-based extraction that
walks Flask's pagination via a generator — and then performs the actual
database write as an explicit `INSERT ... ON CONFLICT (customer_id) DO
UPDATE` against the SQLAlchemy-defined table. This guarantees the table in
Postgres matches the spec exactly (no extra dlt metadata columns, correct
`NUMERIC`/`DATE`/`TIMESTAMP` types) and that the upsert semantics are exactly
"insert if new, update if exists." If a pure dlt-owned pipeline (letting dlt
fully manage the destination table and schema) is what's actually wanted
instead, that's a fairly small change to `run_ingestion()` — happy to adjust
if that's the preference.

**Pagination walking.** The ingestion resource doesn't assume a fixed page
count; it reads the `total` field from Flask's response and keeps fetching
pages until it has collected that many records, so it stays correct even if
the customer count changes.

**Data file regeneration.** `mock-server/generate_data.py` is the script
originally used to produce `data/customers.json` (using `Faker`, seeded for
reproducibility). It isn't run by the Flask app or in Docker — it's kept
purely so the dataset's origin is documented and reproducible, in case more
or different mock data is ever needed.

**Validation performed during development.** Without a Docker daemon
available in the development sandbox, the full flow (Flask → FastAPI →
Postgres) was validated by running Postgres, Flask, and FastAPI directly as
local processes with the same connection string and environment variables
docker-compose uses. All endpoints, pagination, the 404 cases, and upsert
idempotency (running `/api/ingest` twice produces no duplicate rows) were
confirmed working this way. The Docker build itself (Dockerfiles,
docker-compose.yml) was written carefully against this validated logic but
has not been run through an actual `docker-compose up`, so it's worth a
careful first run on your end.

## Known limitation / things to double check

- `pipeline-service` depends on `mock-server` only for `condition:
  service_started` (not a health check), since Flask in this assessment
  doesn't expose a separate readiness probe beyond `/api/health`. In
  practice this has been fine because the ingestion endpoint is invoked
  manually after `docker-compose up`, by which point Flask is already
  serving requests — but if you wire up automatic ingestion-on-startup,
  add a short retry/backoff loop around the first ingest call.
