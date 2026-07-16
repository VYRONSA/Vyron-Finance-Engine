"""Journal validation. A journal that fails any of these checks must never
be persisted — reject it, don't save a partial or unbalanced journal.
"""

from datetime import datetime
from typing import Dict, List

EPSILON = 0.005


def validate_journal(journal_date: str, lines: List[Dict], valid_account_codes) -> List[str]:
    """Return a list of validation error strings; empty means the journal is valid."""
    errors = []

    if not lines:
        errors.append("Journal must have at least one line")
        return errors

    if len(lines) < 2:
        errors.append("Journal must have at least two lines (double entry)")

    total_debit = sum(line.get("debit", 0) or 0 for line in lines)
    total_credit = sum(line.get("credit", 0) or 0 for line in lines)
    if abs(total_debit - total_credit) > EPSILON:
        errors.append(f"Journal is not balanced: total debits {total_debit:.2f} != total credits {total_credit:.2f}")

    try:
        datetime.fromisoformat(str(journal_date))
    except (ValueError, TypeError):
        errors.append(f"Invalid posting date: {journal_date!r}")

    for index, line in enumerate(lines, start=1):
        debit = line.get("debit", 0) or 0
        credit = line.get("credit", 0) or 0

        if debit < 0 or credit < 0:
            errors.append(f"Line {index}: amounts cannot be negative")
        if debit > EPSILON and credit > EPSILON:
            errors.append(f"Line {index}: cannot have both a debit and a credit")
        if debit <= EPSILON and credit <= EPSILON:
            errors.append(f"Line {index}: amount must be greater than 0")

        # VAT lines follow the exact same rules as any other line (valid
        # account, positive amount, one side only) — there's no separate
        # VAT-specific numeric rule since VAT amounts are supplied
        # pre-calculated by the caller, not derived here.
        account_code = line.get("account_code")
        if not account_code:
            errors.append(f"Line {index}: missing account code")
        elif account_code not in valid_account_codes:
            errors.append(f"Line {index}: account code {account_code!r} does not exist")

    return errors
