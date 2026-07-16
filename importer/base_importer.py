"""Shared import framework: validation, column mapping, duplicate detection,
error collection, transaction handling, and per-import logging.

Concrete importers (bank, customer invoice, ...) only need to implement
validate_row(), is_duplicate() and insert_row() — everything else about the
Excel-to-SQLite pipeline lives here so it stays consistent across accounting
systems (Xero today, Sage/QuickBooks later) without touching this engine.
"""

import logging
import re
import time
import warnings
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

import settings
from database.database import Database
from importer.column_mapper import map_headers
from importer.excel_importer import ExcelImporter


def parse_amount(value) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = text.replace(",", "")
    text = re.sub(r"[^\d.\-]", "", text)
    if text in ("", "-", ".", "-."):
        return None
    try:
        return float(text)
    except ValueError:
        return None


_EXCEL_EPOCH = datetime(1899, 12, 30)  # corrects for Excel's historical 1900 leap-year bug

# Tried in this order for text dates. yyyy-MM-dd is unambiguous and checked
# first. dd/MM/yyyy is the South African default, so it's tried before
# MM/dd/yyyy — an ambiguous value like "03/04/2026" (both components <= 12)
# is therefore read as 3 April, per the SA convention. MM/dd/yyyy is only
# reached when the dd/MM reading is impossible (e.g. "12/25/2026", where
# "25" can't be a month), which correctly recovers genuinely US-formatted
# dates without guessing on the ambiguous ones.
_DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
    "%m/%d/%Y", "%m-%d-%Y", "%m.%d.%Y",
]


def parse_date(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()

    # Excel serial date: the cell isn't formatted as a date (so openpyxl
    # hands back a plain number instead of a datetime). Restrict to a
    # plausible date-serial range (~1954-2064) so an ordinary small number
    # in a mismapped column doesn't get silently turned into a bogus date.
    if isinstance(value, (int, float)) and 20000 <= value <= 60000:
        try:
            return (_EXCEL_EPOCH + timedelta(days=float(value))).date().isoformat()
        except (OverflowError, ValueError):
            pass

    text = str(value).strip()
    if not text:
        return None

    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue

    # Last resort for formats not covered above (e.g. "15 Jan 2026").
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            parsed = pd.to_datetime(text, dayfirst=True, errors="raise")
        return parsed.date().isoformat()
    except (ValueError, TypeError):
        return None


@dataclass
class ValidationIssue:
    row_number: int
    field: str
    message: str
    severity: str = "error"


@dataclass
class ImportPreview:
    worksheet: str
    worksheets_available: List[str]
    headers: List[str]
    column_mapping: Dict[str, str]
    missing_required: List[str]
    preview_rows: List[dict]
    row_count: int
    warnings: List[str]


@dataclass
class ImportResult:
    import_type: str
    filename: str
    worksheet: str
    records_imported: int = 0
    records_skipped: int = 0
    duplicate_records: int = 0
    validation_errors: List[ValidationIssue] = field(default_factory=list)
    duration_seconds: float = 0.0
    status: str = "success"


class BaseImporter(ABC):
    import_type: str = ""
    table_name: str = ""
    required_fields: List[str] = []
    optional_fields: List[str] = []
    dedupe_field: Optional[str] = None

    def __init__(self, db: Database = None):
        self.db = db or Database()

    # -- Excel access -----------------------------------------------------

    def list_worksheets(self, filepath: str) -> List[str]:
        return ExcelImporter.list_worksheets(filepath)

    def load_worksheet(self, filepath: str, sheet_name: str = None) -> pd.DataFrame:
        return ExcelImporter.read_worksheet(filepath, sheet_name)

    def _apply_mapping(self, dataframe: pd.DataFrame, mapping: Dict[str, str]) -> pd.DataFrame:
        mapped = dataframe.rename(columns=mapping)
        keep_columns = list(mapping.values())
        return mapped[keep_columns].reset_index(drop=True)

    # -- Preview (steps 1-6) ----------------------------------------------

    def build_preview(self, filepath: str, sheet_name: str = None) -> ImportPreview:
        worksheets = self.list_worksheets(filepath)
        chosen_sheet = sheet_name or worksheets[0]
        dataframe = self.load_worksheet(filepath, chosen_sheet)
        headers = list(dataframe.columns)

        mapping, missing_required = map_headers(headers, self.required_fields, self.optional_fields)
        mapped_df = self._apply_mapping(dataframe, mapping)

        warnings = []
        unmapped_headers = [h for h in headers if h not in mapping]
        if unmapped_headers:
            warnings.append(f"Unmapped columns ignored: {', '.join(unmapped_headers)}")
        if missing_required:
            warnings.append(f"Missing required columns: {', '.join(missing_required)}")

        preview_rows = mapped_df.head(20).fillna("").to_dict("records")

        return ImportPreview(
            worksheet=chosen_sheet,
            worksheets_available=worksheets,
            headers=headers,
            column_mapping=mapping,
            missing_required=missing_required,
            preview_rows=preview_rows,
            row_count=len(dataframe),
            warnings=warnings,
        )

    # -- Validation ---------------------------------------------------------

    def _is_blank_row(self, row: pd.Series) -> bool:
        for field_name in self.required_fields:
            value = row.get(field_name)
            if value is None:
                continue
            if isinstance(value, float) and pd.isna(value):
                continue
            if str(value).strip() != "":
                return False
        return True

    def _check_in_file_duplicates(self, dataframe: pd.DataFrame, skip_rows: set) -> List[ValidationIssue]:
        issues = []
        if not self.dedupe_field or self.dedupe_field not in dataframe.columns:
            return issues

        seen = {}
        for idx, row in dataframe.iterrows():
            row_number = idx + 2
            if row_number in skip_rows:
                continue
            key = str(row.get(self.dedupe_field, "") or "").strip().lower()
            if not key:
                continue
            if key in seen:
                issues.append(ValidationIssue(
                    row_number, self.dedupe_field,
                    f"Duplicate {self.dedupe_field} in file (also row {seen[key]})",
                ))
                skip_rows.add(row_number)
            else:
                seen[key] = row_number
        return issues

    @abstractmethod
    def validate_row(self, row_number: int, row: pd.Series) -> List[ValidationIssue]:
        ...

    @abstractmethod
    def is_duplicate(self, connection, row: pd.Series) -> bool:
        ...

    @abstractmethod
    def insert_row(self, connection, row: pd.Series) -> None:
        ...

    # -- Shared reference-data lookups --------------------------------------

    @staticmethod
    def get_or_create_customer(connection, name: str) -> int:
        name = name.strip()
        existing = connection.execute(
            "SELECT id FROM customers WHERE lower(trim(name)) = lower(trim(?))", (name,)
        ).fetchone()
        if existing:
            return existing["id"]
        cursor = connection.execute("INSERT INTO customers (name) VALUES (?)", (name,))
        return cursor.lastrowid

    @staticmethod
    def get_or_create_supplier(connection, name: str) -> int:
        name = name.strip()
        existing = connection.execute(
            "SELECT id FROM suppliers WHERE lower(trim(name)) = lower(trim(?))", (name,)
        ).fetchone()
        if existing:
            return existing["id"]
        cursor = connection.execute("INSERT INTO suppliers (name) VALUES (?)", (name,))
        return cursor.lastrowid

    # -- Logging -------------------------------------------------------------

    def _create_run_logger(self, filename: str):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        log_path = settings.LOG_DIR / f"import_{self.import_type}_{timestamp}.log"
        logger = logging.getLogger(f"vyron.import.{self.import_type}.{timestamp}")
        logger.setLevel(logging.INFO)
        logger.propagate = False
        handler = logging.FileHandler(log_path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(handler)
        return logger, handler

    # -- Import history -------------------------------------------------------

    def _record_history(self, result: ImportResult) -> None:
        with self.db.connection() as connection:
            connection.execute(
                """INSERT INTO import_history
                   (import_type, filename, worksheet, import_date, records_imported,
                    records_skipped, duplicate_count, status, duration_seconds)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    result.import_type,
                    result.filename,
                    result.worksheet,
                    datetime.now().isoformat(timespec="seconds"),
                    result.records_imported,
                    result.records_skipped,
                    result.duplicate_records,
                    result.status,
                    result.duration_seconds,
                ),
            )

    # -- Import (step 7) -------------------------------------------------------

    def run_import(self, filepath: str, sheet_name: str = None) -> ImportResult:
        start = time.time()
        filename = Path(filepath).name
        run_logger, handler = self._create_run_logger(filename)
        result = ImportResult(import_type=self.import_type, filename=filename, worksheet=sheet_name or "")

        try:
            worksheets = self.list_worksheets(filepath)
            chosen_sheet = sheet_name or worksheets[0]
            result.worksheet = chosen_sheet

            dataframe = self.load_worksheet(filepath, chosen_sheet)
            run_logger.info("Rows found: %d", len(dataframe))

            mapping, missing_required = map_headers(
                list(dataframe.columns), self.required_fields, self.optional_fields
            )
            run_logger.info("Mapped columns: %s", mapping)

            if missing_required:
                run_logger.error("Missing required columns: %s", missing_required)
                result.status = "failed"
                result.validation_errors.append(ValidationIssue(
                    0, "columns", f"Missing required columns: {', '.join(missing_required)}"
                ))
                return result

            mapped_df = self._apply_mapping(dataframe, mapping)

            skip_rows = set()
            issues: List[ValidationIssue] = []

            for idx, row in mapped_df.iterrows():
                row_number = idx + 2
                if self._is_blank_row(row):
                    issues.append(ValidationIssue(row_number, "row", "Blank row", severity="warning"))
                    skip_rows.add(row_number)
                    continue
                row_issues = self.validate_row(row_number, row)
                if row_issues:
                    issues.extend(row_issues)
                    if any(i.severity == "error" for i in row_issues):
                        skip_rows.add(row_number)

            issues.extend(self._check_in_file_duplicates(mapped_df, skip_rows))
            result.validation_errors = issues

            imported = 0
            skipped = 0
            duplicates = 0

            with self.db.connection() as connection:
                for idx, row in mapped_df.iterrows():
                    row_number = idx + 2
                    if row_number in skip_rows:
                        skipped += 1
                        continue
                    if self.is_duplicate(connection, row):
                        duplicates += 1
                        skipped += 1
                        continue
                    self.insert_row(connection, row)
                    imported += 1

            result.records_imported = imported
            result.records_skipped = skipped
            result.duplicate_records = duplicates
            has_errors = any(i.severity == "error" for i in issues)
            result.status = "completed_with_errors" if has_errors else "success"

        except Exception as exc:
            run_logger.exception("Import failed")
            result.status = "failed"
            result.validation_errors.append(ValidationIssue(0, "system", str(exc)))

        finally:
            result.duration_seconds = round(time.time() - start, 3)
            run_logger.info(
                "Result: %s | imported=%d skipped=%d duplicates=%d duration=%.3fs",
                result.status, result.records_imported, result.records_skipped,
                result.duplicate_records, result.duration_seconds,
            )
            run_logger.removeHandler(handler)
            handler.close()
            self._record_history(result)

        return result
