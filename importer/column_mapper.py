"""Alias-based header mapping engine.

Maps arbitrary spreadsheet column headers (varying by accounting system —
Xero, Sage, QuickBooks, ...) onto the canonical field names used internally,
by normalizing header text and matching against a per-field alias list.
Importers never hardcode column positions.
"""

import re
from typing import Dict, List, Tuple

COLUMN_ALIASES: Dict[str, List[str]] = {
    "invoice_number": [
        "invoice number", "invoice no", "invoice", "inv number", "inv no",
        "inv num", "invoice num", "invoice ref", "invoice reference",
    ],
    "credit_note_number": [
        "credit note number", "credit note no", "credit note", "cn number",
        "cn no", "credit ref", "credit reference", "creditnote",
    ],
    "customer": [
        "customer", "customer name", "client", "client name", "account name",
        "contact", "contact name", "customer/contact",
    ],
    "supplier": [
        "supplier", "supplier name", "vendor", "vendor name", "payee",
    ],
    "amount": [
        "amount", "value", "line amount", "gross amount", "net amount",
    ],
    "date": [
        "date", "invoice date", "transaction date", "trans date", "txn date",
    ],
    "due_date": [
        "due date", "payment due", "due", "date due",
    ],
    "reference": [
        "reference", "ref", "payment reference", "transaction reference",
        "your ref",
    ],
    "description": [
        "description", "narrative", "details", "particulars", "memo",
    ],
    "vat": [
        "vat", "vat amount", "sales tax",
    ],
    "tax": [
        "tax", "tax amount",
    ],
    "total": [
        "total", "total amount", "gross total", "invoice total",
    ],
    "outstanding": [
        "outstanding", "balance outstanding", "amount due", "amount outstanding",
    ],
    "status": [
        "status", "invoice status", "payment status",
    ],
    "transaction_type": [
        "type", "transaction type", "dr/cr", "debit/credit", "dr cr",
    ],
    "balance": [
        "balance", "running balance", "account balance",
    ],
    "bank_account": [
        "bank account", "account", "account number", "account no",
        "account name", "bank account number",
    ],
}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def map_headers(
    headers: List[str],
    required_fields: List[str],
    optional_fields: List[str] = None,
) -> Tuple[Dict[str, str], List[str]]:
    """Match raw spreadsheet headers to canonical field names.

    Returns (mapping, missing_required) where mapping is
    {raw_header: canonical_field} for every header that could be matched,
    and missing_required lists any required_fields with no matching header.
    """
    optional_fields = optional_fields or []
    canonical_fields = list(required_fields) + list(optional_fields)

    normalized_lookup = {}
    for field in canonical_fields:
        aliases = COLUMN_ALIASES.get(field, []) + [field]
        for alias in aliases:
            normalized_lookup[_normalize(alias)] = field

    mapping: Dict[str, str] = {}
    matched_fields = set()
    for header in headers:
        field = normalized_lookup.get(_normalize(header))
        if field and field not in matched_fields:
            mapping[header] = field
            matched_fields.add(field)

    missing_required = [f for f in required_fields if f not in matched_fields]
    return mapping, missing_required
