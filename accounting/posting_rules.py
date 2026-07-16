"""Posting rule templates — one per journal type, translating a
transaction's amounts into balanced debit/credit lines against the chart
of accounts. No persistence happens here; journal_builder.py turns the
output into a JournalDraft and journal_engine.py saves it.
"""

ACCOUNT_CODES = {
    "bank": "1000",
    "debtors": "1100",
    "creditors": "2000",
    "vat_input": "2100",
    "vat_output": "2200",
    "retained_income": "3000",
    "sales": "4000",
    "sales_returns": "4100",
    "purchases": "5000",
    "bank_charges": "6100",
    "interest_received": "6200",
    "suspense": "9999",
}

SALES_INVOICE = "Sales Invoice"
CUSTOMER_CREDIT_NOTE = "Customer Credit Note"
CUSTOMER_RECEIPT = "Customer Receipt"
SUPPLIER_INVOICE = "Supplier Invoice"
SUPPLIER_CREDIT_NOTE = "Supplier Credit Note"
SUPPLIER_PAYMENT = "Supplier Payment"
BANK_CHARGES = "Bank Charges"
INTEREST_RECEIVED = "Interest Received"
OPENING_BALANCE = "Opening Balance"
MANUAL_JOURNAL = "Manual Journal"
JOURNAL_REVERSAL = "Journal Reversal"

JOURNAL_TYPES = [
    SALES_INVOICE, CUSTOMER_CREDIT_NOTE, CUSTOMER_RECEIPT,
    SUPPLIER_INVOICE, SUPPLIER_CREDIT_NOTE, SUPPLIER_PAYMENT,
    BANK_CHARGES, INTEREST_RECEIVED, OPENING_BALANCE, MANUAL_JOURNAL,
]


def sales_invoice_lines(amount, vat_amount=0.0, description=""):
    lines = [
        {"account_code": ACCOUNT_CODES["debtors"], "debit": amount + vat_amount, "credit": 0, "description": description},
        {"account_code": ACCOUNT_CODES["sales"], "debit": 0, "credit": amount, "description": description},
    ]
    if vat_amount:
        lines.append({"account_code": ACCOUNT_CODES["vat_output"], "debit": 0, "credit": vat_amount, "description": description})
    return lines


def customer_credit_note_lines(amount, vat_amount=0.0, description=""):
    lines = [{"account_code": ACCOUNT_CODES["sales_returns"], "debit": amount, "credit": 0, "description": description}]
    if vat_amount:
        lines.append({"account_code": ACCOUNT_CODES["vat_output"], "debit": vat_amount, "credit": 0, "description": description})
    lines.append({"account_code": ACCOUNT_CODES["debtors"], "debit": 0, "credit": amount + vat_amount, "description": description})
    return lines


def customer_receipt_lines(amount, description=""):
    return [
        {"account_code": ACCOUNT_CODES["bank"], "debit": amount, "credit": 0, "description": description},
        {"account_code": ACCOUNT_CODES["debtors"], "debit": 0, "credit": amount, "description": description},
    ]


def supplier_invoice_lines(amount, vat_amount=0.0, description="", expense_account_code=None):
    expense_account_code = expense_account_code or ACCOUNT_CODES["purchases"]
    lines = [{"account_code": expense_account_code, "debit": amount, "credit": 0, "description": description}]
    if vat_amount:
        lines.append({"account_code": ACCOUNT_CODES["vat_input"], "debit": vat_amount, "credit": 0, "description": description})
    lines.append({"account_code": ACCOUNT_CODES["creditors"], "debit": 0, "credit": amount + vat_amount, "description": description})
    return lines


def supplier_credit_note_lines(amount, vat_amount=0.0, description="", expense_account_code=None):
    expense_account_code = expense_account_code or ACCOUNT_CODES["purchases"]
    lines = [{"account_code": ACCOUNT_CODES["creditors"], "debit": amount + vat_amount, "credit": 0, "description": description}]
    lines.append({"account_code": expense_account_code, "debit": 0, "credit": amount, "description": description})
    if vat_amount:
        lines.append({"account_code": ACCOUNT_CODES["vat_input"], "debit": 0, "credit": vat_amount, "description": description})
    return lines


def supplier_payment_lines(amount, description=""):
    return [
        {"account_code": ACCOUNT_CODES["creditors"], "debit": amount, "credit": 0, "description": description},
        {"account_code": ACCOUNT_CODES["bank"], "debit": 0, "credit": amount, "description": description},
    ]


def bank_charges_lines(amount, description=""):
    return [
        {"account_code": ACCOUNT_CODES["bank_charges"], "debit": amount, "credit": 0, "description": description},
        {"account_code": ACCOUNT_CODES["bank"], "debit": 0, "credit": amount, "description": description},
    ]


def interest_received_lines(amount, description=""):
    return [
        {"account_code": ACCOUNT_CODES["bank"], "debit": amount, "credit": 0, "description": description},
        {"account_code": ACCOUNT_CODES["interest_received"], "debit": 0, "credit": amount, "description": description},
    ]


_BUILDERS = {
    SALES_INVOICE: sales_invoice_lines,
    CUSTOMER_CREDIT_NOTE: customer_credit_note_lines,
    CUSTOMER_RECEIPT: customer_receipt_lines,
    SUPPLIER_INVOICE: supplier_invoice_lines,
    SUPPLIER_CREDIT_NOTE: supplier_credit_note_lines,
    SUPPLIER_PAYMENT: supplier_payment_lines,
    BANK_CHARGES: bank_charges_lines,
    INTEREST_RECEIVED: interest_received_lines,
}

# Opening Balance and Manual Journal have no fixed template — the caller
# supplies lines directly (see accounting/journal_builder.py).
TEMPLATED_TYPES = set(_BUILDERS.keys())


def build_lines(journal_type, **kwargs):
    builder = _BUILDERS.get(journal_type)
    if not builder:
        raise ValueError(f"No posting rule template for journal type: {journal_type}")
    return builder(**kwargs)
