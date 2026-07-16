"""Matching rule cascade (Levels 1-7) and the shared domain types they
operate on. Written against generic "receipt" and "open invoice" concepts
(not "customer" specifically) so Phase 4 supplier matching can drive the
exact same rules through a different MatchingProfile — see
matching/matching_engine.py and matching/customer_matcher.py.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Tuple

from rapidfuzz import fuzz

EPSILON = 0.005
AMOUNT_TOLERANCE = 1.00              # Level 3 — rounding-difference tolerance
LEVEL4_AMOUNT_TOLERANCE_PERCENT = 0.02  # Level 4 — "similar amount"; spec gives no
                                         # fixed figure for this level, only an exact
                                         # tolerance for Level 3, so a 2% band (wider
                                         # than Level 3, still tight) is used to cover
                                         # bank fees/rounding on otherwise-matching payments
DATE_TOLERANCE_DAYS = 5              # Level 4 — "similar date"
NAME_SIMILARITY_THRESHOLD = 80       # minimum score to treat a party name as identified


@dataclass
class Receipt:
    id: int
    transaction_date: str
    description: str
    amount: float


@dataclass
class OpenInvoice:
    id: int
    party_id: int
    party_name: str
    number: str
    invoice_date: str
    amount: float
    outstanding: float


@dataclass
class MatchCandidate:
    rule: str
    confidence: int
    invoices: List[OpenInvoice] = field(default_factory=list)
    allocations: List[float] = field(default_factory=list)
    notes: str = ""
    party_id: Optional[int] = None
    party_name: Optional[str] = None


# -- helpers ------------------------------------------------------------------

def normalize_text(text: str) -> str:
    return "".join(ch for ch in str(text).lower() if ch.isalnum() or ch.isspace()).strip()


def invoice_number_in_description(number: str, description: str) -> bool:
    normalized_number = normalize_text(number).replace(" ", "")
    normalized_description = normalize_text(description).replace(" ", "")
    return bool(normalized_number) and normalized_number in normalized_description


def days_between(date_a: str, date_b: str) -> int:
    a = datetime.fromisoformat(str(date_a)).date()
    b = datetime.fromisoformat(str(date_b)).date()
    return abs((a - b).days)


def name_similarity(name: str, description: str) -> float:
    return fuzz.partial_ratio(normalize_text(name), normalize_text(description))


def identify_party(description: str, parties: List[Tuple[int, str]]) -> Optional[Tuple[int, str]]:
    """Best-scoring party whose name plausibly appears in the given text.

    Takes a plain description (not a Receipt) so it can be reused both by
    the matching cascade and by bank_classifier.py for pre-match tagging.
    """
    best = None
    best_score = 0.0
    for party_id, name in parties:
        score = name_similarity(name, description)
        if score > best_score:
            best_score = score
            best = (party_id, name)
    if best and best_score >= NAME_SIMILARITY_THRESHOLD:
        return best
    return None


def fifo_allocate(receipt: Receipt, invoices: List[OpenInvoice]):
    """Allocate the receipt across invoices oldest-first until it's exhausted."""
    remaining = receipt.amount
    touched: List[OpenInvoice] = []
    allocations: List[float] = []
    for invoice in sorted(invoices, key=lambda i: i.invoice_date or ""):
        if remaining <= EPSILON:
            break
        take = min(remaining, invoice.outstanding)
        if take <= EPSILON:
            continue
        touched.append(invoice)
        allocations.append(take)
        remaining -= take
    return touched, allocations, remaining


# -- rule functions -------------------------------------------------------------

def match_invoice_number(receipt: Receipt, invoices: List[OpenInvoice]) -> Optional[MatchCandidate]:
    """LEVEL 1 — exact invoice number match, confidence 100."""
    for invoice in sorted(invoices, key=lambda i: -len(i.number or "")):
        if invoice.outstanding <= EPSILON:
            continue
        if invoice_number_in_description(invoice.number, receipt.description):
            return MatchCandidate(
                rule="invoice_number_match",
                confidence=100,
                invoices=[invoice],
                allocations=[min(receipt.amount, invoice.outstanding)],
                notes=f"Invoice number {invoice.number} found in bank description",
                party_id=invoice.party_id,
                party_name=invoice.party_name,
            )
    return None


def match_customer_exact_amount(receipt: Receipt, invoices: List[OpenInvoice]) -> Optional[MatchCandidate]:
    """LEVEL 2 — customer identified + exact amount match, confidence 99."""
    for invoice in invoices:
        if abs(invoice.outstanding - receipt.amount) <= EPSILON:
            return MatchCandidate(
                rule="customer_exact_amount",
                confidence=99,
                invoices=[invoice],
                allocations=[invoice.outstanding],
                notes=f"Amount matches invoice {invoice.number} exactly",
            )
    return None


def match_customer_tolerance(receipt: Receipt, invoices: List[OpenInvoice]) -> Optional[MatchCandidate]:
    """LEVEL 3 — customer identified + amount within tolerance, confidence 97."""
    for invoice in invoices:
        diff = abs(invoice.outstanding - receipt.amount)
        if EPSILON < diff <= AMOUNT_TOLERANCE:
            return MatchCandidate(
                rule="customer_amount_tolerance",
                confidence=97,
                invoices=[invoice],
                allocations=[min(receipt.amount, invoice.outstanding)],
                notes=f"Amount within tolerance of invoice {invoice.number} (diff {diff:.2f})",
            )
    return None


def match_customer_amount_date(receipt: Receipt, invoices: List[OpenInvoice]) -> Optional[MatchCandidate]:
    """LEVEL 4 — customer identified + similar amount + similar date, confidence 95."""
    best_invoice = None
    best_score = None
    for invoice in invoices:
        amount_diff = abs(invoice.outstanding - receipt.amount)
        allowed = max(AMOUNT_TOLERANCE, invoice.outstanding * LEVEL4_AMOUNT_TOLERANCE_PERCENT)
        if amount_diff > allowed:
            continue
        try:
            day_diff = days_between(invoice.invoice_date, receipt.transaction_date)
        except (ValueError, TypeError):
            continue
        if day_diff > DATE_TOLERANCE_DAYS:
            continue
        score = (amount_diff, day_diff)
        if best_score is None or score < best_score:
            best_score = score
            best_invoice = invoice
    if best_invoice:
        return MatchCandidate(
            rule="customer_amount_date_similarity",
            confidence=95,
            invoices=[best_invoice],
            allocations=[min(receipt.amount, best_invoice.outstanding)],
            notes=f"Similar amount and date to invoice {best_invoice.number}",
        )
    return None


def match_multi_invoice(receipt: Receipt, invoices: List[OpenInvoice]) -> Optional[MatchCandidate]:
    """LEVEL 5 — receipt exactly settles several oldest invoices, confidence 95."""
    if len(invoices) < 2:
        return None
    touched, allocations, remaining = fifo_allocate(receipt, invoices)
    if len(touched) >= 2 and remaining <= EPSILON:
        return MatchCandidate(
            rule="multi_invoice_allocation",
            confidence=95,
            invoices=touched,
            allocations=allocations,
            notes=f"Receipt fully allocated across {len(touched)} oldest invoices",
        )
    return None


def match_partial_payment(receipt: Receipt, invoices: List[OpenInvoice]) -> Optional[MatchCandidate]:
    """LEVEL 6 — receipt doesn't cleanly settle any invoice(s); apply it
    oldest-first anyway and leave the remaining balance outstanding.
    Confidence 90 (customer identified, but nothing else lined up cleanly).
    """
    if not invoices:
        return None
    touched, allocations, remaining = fifo_allocate(receipt, invoices)
    if not touched:
        return None
    note = (
        f"Receipt allocated across {len(touched)} oldest invoice(s); balance remains outstanding"
        if remaining > EPSILON
        else f"Receipt settles {len(touched)} oldest invoice(s)"
    )
    return MatchCandidate(
        rule="partial_payment",
        confidence=90,
        invoices=touched,
        allocations=allocations,
        notes=note,
    )


def match_advance_payment(receipt: Receipt, party: Optional[Tuple[int, str]]) -> Optional[MatchCandidate]:
    """LEVEL 7 — customer identified but has no open invoices at all;
    record the receipt as a deposit. Confidence 90.
    """
    if not party:
        return None
    party_id, party_name = party
    return MatchCandidate(
        rule="advance_payment",
        confidence=90,
        invoices=[],
        allocations=[receipt.amount],
        notes=f"No open invoices for {party_name}; recorded as a deposit",
        party_id=party_id,
        party_name=party_name,
    )
