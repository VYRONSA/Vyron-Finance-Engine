"""Bank transaction data model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class BankTransaction:
    id: Optional[int] = None
    transaction_date: Optional[str] = None
    description: Optional[str] = None
    amount: Optional[float] = None
    transaction_type: Optional[str] = None
    balance: Optional[float] = None
    status: str = "unmatched"
