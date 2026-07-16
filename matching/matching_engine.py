"""Generic matching engine.

Given a MatchingProfile describing which tables/columns/direction a
matching type uses, this runs the Level 1-7 rule cascade from rules.py
against every currently-unmatched bank transaction. It has no knowledge of
"customer" or "supplier" — that distinction lives entirely in the profile
passed in, so Phase 4 supplier matching reuses this unchanged.
"""

from dataclasses import dataclass
from typing import List, Optional, Tuple

from database.database import Database
from matching.bank_classifier import BankClassifier
from matching.rules import (
    EPSILON,
    MatchCandidate,
    OpenInvoice,
    Receipt,
    identify_party,
    match_advance_payment,
    match_customer_amount_date,
    match_customer_exact_amount,
    match_customer_tolerance,
    match_invoice_number,
    match_multi_invoice,
    match_partial_payment,
)


@dataclass
class MatchingProfile:
    name: str                  # 'customer' | 'supplier'
    source_type: str           # allocations.source_type for invoice allocations
    deposit_source_type: str   # allocations.source_type for advance-payment deposits
    party_table: str           # 'customers' | 'suppliers'
    party_fk: str              # FK column on the invoice table, e.g. 'customer_id'
    invoice_table: str         # 'customer_invoices' | 'supplier_invoices'
    number_field: str          # 'invoice_number'
    direction: str             # 'in' (receipts) or 'out' (payments) — which cash-flow
                                # direction this profile draws candidate transactions from


@dataclass
class MatchResult:
    receipt: Receipt
    candidate: Optional[MatchCandidate]

    @property
    def confidence(self) -> int:
        return self.candidate.confidence if self.candidate else 0

    @property
    def rule(self) -> str:
        return self.candidate.rule if self.candidate else "unmatched"


class MatchingEngine:
    def __init__(self, profile: MatchingProfile, db: Database = None):
        self.profile = profile
        self.db = db or Database()

    # -- data access ------------------------------------------------------

    def _fetch_receipts(self, connection) -> List[Receipt]:
        # Eligibility is direction-based (amount sign), not the stored
        # classification: classification is informational tagging only
        # (bank charge/salary/transfer/etc. vs customer/supplier) and must
        # not gate what matching considers — Level 1 invoice-number matches
        # in particular don't require the party name to appear at all, so a
        # transaction misclassified as e.g. "Transfer" by keyword collision
        # must still be reachable here.
        rows = connection.execute(
            "SELECT id, transaction_date, description, amount FROM bank_transactions WHERE status = 'unmatched'"
        ).fetchall()
        wanted = "receipt" if self.profile.direction == "in" else "payment"
        return [
            Receipt(row["id"], row["transaction_date"], row["description"] or "", abs(row["amount"]))
            for row in rows
            if BankClassifier.classify_direction(row["amount"]) == wanted
        ]

    def _fetch_open_invoices(self, connection) -> List[OpenInvoice]:
        query = f"""
            SELECT inv.id AS id, p.id AS party_id, p.name AS party_name,
                   inv.{self.profile.number_field} AS number, inv.invoice_date AS invoice_date,
                   inv.amount AS amount,
                   inv.amount - IFNULL((
                       SELECT SUM(a.allocated_amount) FROM allocations a
                       WHERE a.source_type = ? AND a.source_id = inv.id
                   ), 0) AS outstanding
            FROM {self.profile.invoice_table} inv
            JOIN {self.profile.party_table} p ON p.id = inv.{self.profile.party_fk}
        """
        rows = connection.execute(query, (self.profile.source_type,)).fetchall()
        invoices = [
            OpenInvoice(row["id"], row["party_id"], row["party_name"], row["number"],
                        row["invoice_date"], row["amount"], row["outstanding"])
            for row in rows
        ]
        return [invoice for invoice in invoices if invoice.outstanding > EPSILON]

    def _fetch_parties(self, connection) -> List[Tuple[int, str]]:
        rows = connection.execute(f"SELECT id, name FROM {self.profile.party_table}").fetchall()
        return [(row["id"], row["name"]) for row in rows]

    def list_parties(self) -> List[Tuple[int, str]]:
        with self.db.connection() as connection:
            return self._fetch_parties(connection)

    def get_open_invoices_for_party(self, party_id: int) -> List[OpenInvoice]:
        with self.db.connection() as connection:
            invoices = self._fetch_open_invoices(connection)
        return [invoice for invoice in invoices if invoice.party_id == party_id]

    # -- matching -----------------------------------------------------------

    def find_best_match(
        self, receipt: Receipt, invoices: List[OpenInvoice], parties: List[Tuple[int, str]]
    ) -> Optional[MatchCandidate]:
        candidate = match_invoice_number(receipt, invoices)
        if candidate:
            return candidate

        party = identify_party(receipt.description, parties)
        if not party:
            return None  # Level 8 — unknown receipt

        party_invoices = [invoice for invoice in invoices if invoice.party_id == party[0]]

        for rule_fn in (
            match_customer_exact_amount,
            match_customer_tolerance,
            match_customer_amount_date,
            match_multi_invoice,
        ):
            candidate = rule_fn(receipt, party_invoices)
            if candidate:
                candidate.party_id, candidate.party_name = party
                return candidate

        candidate = match_partial_payment(receipt, party_invoices)
        if candidate:
            candidate.party_id, candidate.party_name = party
            return candidate

        return match_advance_payment(receipt, party)

    def run(self) -> List[MatchResult]:
        BankClassifier.classify_unclassified(self.db)

        with self.db.connection() as connection:
            receipts = self._fetch_receipts(connection)
            invoices = self._fetch_open_invoices(connection)
            parties = self._fetch_parties(connection)

        return [
            MatchResult(receipt=receipt, candidate=self.find_best_match(receipt, invoices, parties))
            for receipt in receipts
        ]
