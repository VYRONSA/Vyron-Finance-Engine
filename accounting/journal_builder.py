"""Builds a JournalDraft (header + balanced lines) for a transaction.

For the 8 fixed transaction-driven types (Sales Invoice, Customer Receipt,
...) the lines come from posting_rules.py's templates. For Opening Balance
and Manual Journal — which have no fixed template — the caller supplies
`lines` directly. Nothing here is persisted; that's journal_engine.py's job.
"""

from dataclasses import dataclass, field
from typing import List, Optional

from accounting import posting_rules


@dataclass
class JournalLineDraft:
    account_code: str
    debit: float = 0.0
    credit: float = 0.0
    description: str = ""


@dataclass
class JournalDraft:
    journal_type: str
    journal_date: str
    description: str = ""
    reference: Optional[str] = None
    source_type: Optional[str] = None
    source_id: Optional[int] = None
    lines: List[JournalLineDraft] = field(default_factory=list)


def build(
    journal_type: str,
    journal_date: str,
    description: str = "",
    reference: str = None,
    source_type: str = None,
    source_id: int = None,
    lines: List[dict] = None,
    **kwargs,
) -> JournalDraft:
    if journal_type in posting_rules.TEMPLATED_TYPES:
        raw_lines = posting_rules.build_lines(journal_type, description=description, **kwargs)
    else:
        if not lines:
            raise ValueError(f"{journal_type!r} requires explicit lines (no fixed posting template)")
        raw_lines = lines

    journal_lines = [
        JournalLineDraft(
            account_code=line["account_code"],
            debit=line.get("debit", 0) or 0,
            credit=line.get("credit", 0) or 0,
            description=line.get("description", description),
        )
        for line in raw_lines
    ]

    return JournalDraft(
        journal_type=journal_type,
        journal_date=journal_date,
        description=description,
        reference=reference,
        source_type=source_type,
        source_id=source_id,
        lines=journal_lines,
    )
