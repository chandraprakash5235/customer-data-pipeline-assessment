"""
One-off generator script used to produce data/customers.json.
Not part of the running Flask app - kept here for reproducibility only.
"""
import json
import random
from datetime import datetime, timedelta
from faker import Faker

fake = Faker()
Faker.seed(42)
random.seed(42)

NUM_CUSTOMERS = 25


def random_dob():
    start = datetime(1955, 1, 1)
    end = datetime(2003, 12, 31)
    delta = end - start
    random_days = random.randint(0, delta.days)
    return (start + timedelta(days=random_days)).strftime("%Y-%m-%d")


def random_created_at():
    start = datetime(2021, 1, 1)
    end = datetime(2025, 12, 31)
    delta = end - start
    random_days = random.randint(0, delta.days)
    dt = start + timedelta(days=random_days, seconds=random.randint(0, 86399))
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


customers = []
for i in range(1, NUM_CUSTOMERS + 1):
    first = fake.first_name()
    last = fake.last_name()
    customer = {
        "customer_id": f"CUST{i:04d}",
        "first_name": first,
        "last_name": last,
        "email": f"{first.lower()}.{last.lower()}@{fake.free_email_domain()}",
        "phone": fake.numerify("+1-###-###-####"),
        "address": fake.address().replace("\n", ", "),
        "date_of_birth": random_dob(),
        "account_balance": round(random.uniform(50.0, 50000.0), 2),
        "created_at": random_created_at(),
    }
    customers.append(customer)

with open("data/customers.json", "w") as f:
    json.dump(customers, f, indent=2)

print(f"Generated {len(customers)} customers -> data/customers.json")
