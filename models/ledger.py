"""General Ledger transaction data model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class GLTransaction:
    id: Optional[int] = None
    journal_id: Optional[int] = None
    account_code: Optional[str] = None
    debit: float = 0.0
    credit: float = 0.0
    transaction_date: Optional[str] = None
    description: Optional[str] = None
