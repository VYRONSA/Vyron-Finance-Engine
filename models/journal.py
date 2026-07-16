"""Journal and journal line data models."""

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class JournalLine:
    account_code: Optional[str] = None
    debit: float = 0.0
    credit: float = 0.0
    description: Optional[str] = None


@dataclass
class Journal:
    id: Optional[int] = None
    journal_date: Optional[str] = None
    reference: Optional[str] = None
    description: Optional[str] = None
    source_type: Optional[str] = None
    source_id: Optional[int] = None
    lines: List[JournalLine] = field(default_factory=list)
