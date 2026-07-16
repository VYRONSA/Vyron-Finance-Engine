"""Supplier invoice data model."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class SupplierInvoice:
    id: Optional[int] = None
    supplier_id: Optional[int] = None
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    due_date: Optional[str] = None
    amount: Optional[float] = None
    status: str = "unmatched"
