"""Commits matched candidates to the database: allocations, invoice status,
and bank transaction status. Shared by auto-matching and every manual review
action (Accept, Manual Allocation, Split Receipt) — none of them duplicate
this logic, they only build a MatchCandidate and hand it here.
"""

from dataclasses import dataclass
from datetime import date
from typing import List, Tuple

from database.database import Database
from matching.confidence_engine import AUTO_MATCH_THRESHOLD, average_confidence
from matching.matching_engine import MatchingEngine, MatchingProfile, MatchResult
from matching.rules import EPSILON, MatchCandidate, OpenInvoice, Receipt


@dataclass
class MatchSummary:
    total_receipts: int = 0
    auto_matched: int = 0
    manual_review_required: int = 0
    unmatched: int = 0
    average_confidence: float = 0.0


class AllocationEngine:
    def __init__(self, profile: MatchingProfile, db: Database = None):
        self.profile = profile
        self.db = db or Database()
        self.engine = MatchingEngine(profile, self.db)

    # -- classification (shared by preview and commit) ------------------------

    def _classify(self, results: List[MatchResult]) -> MatchSummary:
        summary = MatchSummary(total_receipts=len(results))
        confidences = []
        for result in results:
            if not result.candidate:
                summary.unmatched += 1
                continue
            confidences.append(result.candidate.confidence)
            if result.candidate.confidence >= AUTO_MATCH_THRESHOLD:
                summary.auto_matched += 1
            else:
                summary.manual_review_required += 1
        summary.average_confidence = average_confidence(confidences)
        return summary

    def preview_summary(self) -> MatchSummary:
        """Classify the current unmatched pool without committing anything."""
        return self._classify(self.engine.run())

    # -- committing -----------------------------------------------------------

    def _invoice_status(self, new_outstanding: float, invoice_amount: float) -> str:
        if new_outstanding <= EPSILON:
            return "paid"
        if new_outstanding < invoice_amount - EPSILON:
            return "partially_paid"
        return "unmatched"

    def commit_allocation(
        self, connection, receipt: Receipt, candidate: MatchCandidate,
        manual_override: bool = False, rule_override: str = None,
    ) -> None:
        rule_used = rule_override or candidate.rule
        allocation_date = date.today().isoformat()

        if candidate.invoices:
            for invoice, amount in zip(candidate.invoices, candidate.allocations):
                connection.execute(
                    """INSERT INTO allocations
                       (bank_transaction_id, source_type, source_id, allocated_amount,
                        allocation_date, match_confidence, rule_used, manual_override)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (receipt.id, self.profile.source_type, invoice.id, amount,
                     allocation_date, candidate.confidence, rule_used, int(manual_override)),
                )
                new_outstanding = invoice.outstanding - amount
                connection.execute(
                    f"UPDATE {self.profile.invoice_table} SET status = ? WHERE id = ?",
                    (self._invoice_status(new_outstanding, invoice.amount), invoice.id),
                )
        else:
            # Advance payment / deposit — no invoice to allocate against.
            total = sum(candidate.allocations) if candidate.allocations else receipt.amount
            connection.execute(
                """INSERT INTO allocations
                   (bank_transaction_id, source_type, source_id, allocated_amount,
                    allocation_date, match_confidence, rule_used, manual_override)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (receipt.id, self.profile.deposit_source_type, candidate.party_id, total,
                 allocation_date, candidate.confidence, rule_used, int(manual_override)),
            )

        allocated_total = sum(candidate.allocations) if candidate.allocations else 0
        new_status = "matched" if allocated_total >= receipt.amount - EPSILON else "partially_matched"
        connection.execute("UPDATE bank_transactions SET status = ? WHERE id = ?", (new_status, receipt.id))

    def run_auto_matching(self) -> MatchSummary:
        """Find matches for every unmatched receipt and commit the
        high-confidence ones (Levels 1-3) immediately. Lower-confidence
        candidates are left for the manual review screen.
        """
        results = self.engine.run()
        summary = self._classify(results)

        with self.db.connection() as connection:
            for result in results:
                if result.candidate and result.candidate.confidence >= AUTO_MATCH_THRESHOLD:
                    self.commit_allocation(connection, result.receipt, result.candidate, manual_override=False)

        return summary

    def get_review_queue(self) -> List[MatchResult]:
        return self.engine.run()

    # -- manual review actions -------------------------------------------------

    def accept_suggestion(self, receipt_id: int, candidate: MatchCandidate) -> None:
        receipt = self._get_receipt(receipt_id)
        with self.db.connection() as connection:
            self.commit_allocation(connection, receipt, candidate, manual_override=False)

    def manual_allocate(self, receipt_id: int, invoice_id: int, amount: float) -> None:
        receipt = self._get_receipt(receipt_id)
        invoice = self._get_invoice(invoice_id)
        candidate = MatchCandidate(
            rule="manual", confidence=100, invoices=[invoice], allocations=[amount],
            notes="Manually allocated by user", party_id=invoice.party_id, party_name=invoice.party_name,
        )
        with self.db.connection() as connection:
            self.commit_allocation(connection, receipt, candidate, manual_override=True)

    def split_receipt(self, receipt_id: int, splits: List[Tuple[int, float]]) -> None:
        receipt = self._get_receipt(receipt_id)
        invoices = [self._get_invoice(invoice_id) for invoice_id, _ in splits]
        amounts = [amount for _, amount in splits]
        candidate = MatchCandidate(
            rule="manual_split", confidence=100, invoices=invoices, allocations=amounts,
            notes="Receipt split manually across invoices by user",
        )
        with self.db.connection() as connection:
            self.commit_allocation(connection, receipt, candidate, manual_override=True)

    # -- lookups -----------------------------------------------------------------

    def _get_receipt(self, receipt_id: int) -> Receipt:
        with self.db.connection() as connection:
            row = connection.execute(
                "SELECT id, transaction_date, description, amount FROM bank_transactions WHERE id = ?",
                (receipt_id,),
            ).fetchone()
        return Receipt(row["id"], row["transaction_date"], row["description"] or "", abs(row["amount"]))

    def _get_invoice(self, invoice_id: int) -> OpenInvoice:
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
            WHERE inv.id = ?
        """
        with self.db.connection() as connection:
            row = connection.execute(query, (self.profile.source_type, invoice_id)).fetchone()
        return OpenInvoice(row["id"], row["party_id"], row["party_name"], row["number"],
                            row["invoice_date"], row["amount"], row["outstanding"])


class PartyMatcher:
    """Shared facade base for per-party matchers (CustomerMatcher,
    SupplierMatcher, ...). A subclass only sets `profile` — every operation
    is identical between customer and supplier matching, so none of it is
    ever duplicated between them.
    """

    profile: MatchingProfile = None

    def __init__(self, db: Database = None):
        self.db = db or Database()
        self.allocator = AllocationEngine(self.profile, self.db)

    def run_auto_matching(self) -> MatchSummary:
        return self.allocator.run_auto_matching()

    def preview_summary(self) -> MatchSummary:
        return self.allocator.preview_summary()

    def get_review_queue(self) -> List[MatchResult]:
        return self.allocator.get_review_queue()

    def accept_suggestion(self, receipt_id: int, candidate: MatchCandidate) -> None:
        return self.allocator.accept_suggestion(receipt_id, candidate)

    def manual_allocate(self, receipt_id: int, invoice_id: int, amount: float) -> None:
        return self.allocator.manual_allocate(receipt_id, invoice_id, amount)

    def split_receipt(self, receipt_id: int, splits: List[Tuple[int, float]]) -> None:
        return self.allocator.split_receipt(receipt_id, splits)

    def list_parties(self):
        return self.allocator.engine.list_parties()

    def get_open_invoices_for_party(self, party_id: int):
        return self.allocator.engine.get_open_invoices_for_party(party_id)
