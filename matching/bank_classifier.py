"""Classifies bank transactions into descriptive categories.

This module only labels rows (persists bank_transactions.classification)
so the rest of the tool — and the matching engine — knows what kind of
movement each line is before anything gets matched. It never allocates,
posts, or creates journals; classification is pure tagging.
"""

from typing import List, Optional, Tuple

from matching.rules import identify_party

CUSTOMER_RECEIPT = "Customer Receipt"
SUPPLIER_PAYMENT = "Supplier Payment"
BANK_CHARGE = "Bank Charge"
INTEREST_RECEIVED = "Interest Received"
TRANSFER = "Transfer"
CASH_WITHDRAWAL = "Cash Withdrawal"
CASH_DEPOSIT = "Cash Deposit"
SALARY = "Salary"
LOAN = "Loan"
UNKNOWN = "Unknown"

# Checked in order, before any customer/supplier name matching, since a
# description like "XYZ SUPPLIES LOAN REPAYMENT" is more usefully tagged
# by what it actually is than by which supplier name it happens to contain.
_KEYWORD_RULES = [
    (BANK_CHARGE, ["bank charge", "service fee", "account fee", "admin fee", "monthly fee", "bank fee"]),
    (INTEREST_RECEIVED, ["interest received", "interest credit", "credit interest"]),
    (SALARY, ["salary", "payroll", "wages"]),
    (LOAN, ["loan repayment", "loan installment", "loan instalment", "loan payment", "loan interest", "loan"]),
    (CASH_WITHDRAWAL, ["atm withdrawal", "cash withdrawal", "withdrawal"]),
    (CASH_DEPOSIT, ["cash deposit", "branch deposit"]),
    (TRANSFER, ["internal transfer", "own account transfer", "transfer"]),
]


class BankClassifier:
    @staticmethod
    def classify_direction(amount) -> str:
        """Coarse cash-flow direction, used to disambiguate categories."""
        if amount is None:
            return "unknown"
        if amount > 0:
            return "receipt"
        if amount < 0:
            return "payment"
        return "zero"

    @staticmethod
    def classify(
        description: str,
        amount: float,
        customers: List[Tuple[int, str]] = None,
        suppliers: List[Tuple[int, str]] = None,
    ) -> str:
        text = (description or "").lower()

        for label, keywords in _KEYWORD_RULES:
            if any(keyword in text for keyword in keywords):
                return label

        direction = BankClassifier.classify_direction(amount)

        if direction == "receipt" and customers and identify_party(description, customers):
            return CUSTOMER_RECEIPT

        if direction == "payment" and suppliers and identify_party(description, suppliers):
            return SUPPLIER_PAYMENT

        return UNKNOWN

    @staticmethod
    def classify_unclassified(db) -> int:
        """Classify and persist every bank transaction not yet classified.
        Returns the number of rows classified.
        """
        with db.connection() as connection:
            rows = connection.execute(
                "SELECT id, description, amount FROM bank_transactions WHERE classification IS NULL"
            ).fetchall()
            if not rows:
                return 0

            customers = [(row["id"], row["name"]) for row in connection.execute("SELECT id, name FROM customers")]
            suppliers = [(row["id"], row["name"]) for row in connection.execute("SELECT id, name FROM suppliers")]

            for row in rows:
                label = BankClassifier.classify(row["description"], row["amount"], customers, suppliers)
                connection.execute(
                    "UPDATE bank_transactions SET classification = ? WHERE id = ?", (label, row["id"])
                )

        return len(rows)
