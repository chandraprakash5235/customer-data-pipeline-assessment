"""
SQLAlchemy ORM model for the `customers` table.

Mirrors the schema specified in the assessment:
    customer_id      VARCHAR(50)   PRIMARY KEY
    first_name       VARCHAR(100)  NOT NULL
    last_name        VARCHAR(100)  NOT NULL
    email            VARCHAR(255)  NOT NULL
    phone            VARCHAR(20)
    address          TEXT
    date_of_birth    DATE
    account_balance  DECIMAL(15,2)
    created_at       TIMESTAMP
"""
from sqlalchemy import Column, String, Text, Date, DateTime, Numeric
from database import Base


class Customer(Base):
    __tablename__ = "customers"

    customer_id = Column(String(50), primary_key=True)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=False)
    phone = Column(String(20), nullable=True)
    address = Column(Text, nullable=True)
    date_of_birth = Column(Date, nullable=True)
    account_balance = Column(Numeric(15, 2), nullable=True)
    created_at = Column(DateTime, nullable=True)

    def to_dict(self):
        """Serialize to a plain dict for JSON responses."""
        return {
            "customer_id": self.customer_id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "email": self.email,
            "phone": self.phone,
            "address": self.address,
            "date_of_birth": self.date_of_birth.isoformat() if self.date_of_birth else None,
            "account_balance": float(self.account_balance) if self.account_balance is not None else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
