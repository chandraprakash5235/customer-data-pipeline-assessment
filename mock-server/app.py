"""
Flask Mock Customer Data Server
---------------------------------
Serves customer records from a static JSON file with pagination.

Endpoints:
    GET /api/customers          -> paginated list of customers
    GET /api/customers/<id>     -> single customer by customer_id
    GET /api/health              -> health check
"""
import json
import os
from flask import Flask, jsonify, request

app = Flask(__name__)

DATA_FILE = os.path.join(os.path.dirname(__file__), "data", "customers.json")


def load_customers():
    """Load customer records fresh from the JSON file on every call.

    Reading from disk on each request (rather than caching at import time)
    keeps the mock server simple and means the JSON file is always the
    single source of truth - useful if someone edits it while the
    container is running.
    """
    with open(DATA_FILE, "r") as f:
        return json.load(f)


def parse_pagination_params():
    """Parse and validate page/limit query params, with sane defaults
    and guardrails against bad input (negative numbers, non-integers)."""
    try:
        page = int(request.args.get("page", 1))
    except (TypeError, ValueError):
        page = 1

    try:
        limit = int(request.args.get("limit", 10))
    except (TypeError, ValueError):
        limit = 10

    if page < 1:
        page = 1
    if limit < 1:
        limit = 10
    if limit > 100:
        limit = 100  # avoid someone requesting the entire dataset in one shot

    return page, limit


@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "healthy", "service": "mock-server"}), 200


@app.route("/api/customers", methods=["GET"])
def get_customers():
    customers = load_customers()
    total = len(customers)

    page, limit = parse_pagination_params()

    start = (page - 1) * limit
    end = start + limit
    page_items = customers[start:end]

    return (
        jsonify(
            {
                "data": page_items,
                "total": total,
                "page": page,
                "limit": limit,
            }
        ),
        200,
    )


@app.route("/api/customers/<customer_id>", methods=["GET"])
def get_customer(customer_id):
    customers = load_customers()
    customer = next(
        (c for c in customers if c.get("customer_id") == customer_id), None
    )

    if customer is None:
        return (
            jsonify({"error": "Customer not found", "customer_id": customer_id}),
            404,
        )

    return jsonify(customer), 200


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "Resource not found"}), 404


@app.errorhandler(500)
def server_error(_error):
    return jsonify({"error": "Internal server error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
