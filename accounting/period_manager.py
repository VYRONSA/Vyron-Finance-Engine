"""Financial year / period calculation for GL postings.

A financial year is identified by the calendar year it ENDS in, starting
from FINANCIAL_YEAR_START_MONTH (default March, matching the South African
tax year — change this one constant for a different jurisdiction). A
financial period is the 1-based month number counting from that start
month, so period 1 is always the first month of the financial year.
"""

from datetime import date, datetime

FINANCIAL_YEAR_START_MONTH = 3  # 1=January ... 12=December


def _as_date(value) -> date:
    if isinstance(value, date):
        return value
    return datetime.fromisoformat(str(value)).date()


def get_financial_year(date_value) -> str:
    parsed = _as_date(date_value)
    end_year = parsed.year + 1 if parsed.month >= FINANCIAL_YEAR_START_MONTH else parsed.year
    return f"FY{end_year}"


def get_financial_period(date_value) -> int:
    parsed = _as_date(date_value)
    return (parsed.month - FINANCIAL_YEAR_START_MONTH) % 12 + 1


def get_period_label(date_value) -> str:
    return f"P{get_financial_period(date_value):02d}"
