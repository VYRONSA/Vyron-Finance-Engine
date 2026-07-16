"""Confidence scoring policy shared by every matching profile.

Rule functions in rules.py assign the raw confidence score for a candidate;
this module only holds the policy built on top of that score — what counts
as auto-matchable, how it's labelled for display, and summary statistics.
"""

from typing import Iterable, Optional

AUTO_MATCH_THRESHOLD = 97   # Levels 1-3: committed automatically, no review needed
MANUAL_REVIEW_THRESHOLD = 90  # below this, flagged for manual review in the UI


def is_auto_match(confidence: int) -> bool:
    return confidence >= AUTO_MATCH_THRESHOLD


def confidence_label(confidence: int) -> str:
    if confidence >= AUTO_MATCH_THRESHOLD:
        return "Auto Match"
    if confidence >= MANUAL_REVIEW_THRESHOLD:
        return "Suggested"
    return "Manual Review"


def average_confidence(confidences: Iterable[Optional[float]]) -> float:
    values = [c for c in confidences if c is not None]
    return round(sum(values) / len(values), 1) if values else 0.0
