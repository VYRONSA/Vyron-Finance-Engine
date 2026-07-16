"""Generic Excel reader shared by all import types."""

from typing import List

import pandas as pd
from openpyxl import load_workbook


class ExcelImporter:
    @staticmethod
    def list_worksheets(filepath: str) -> List[str]:
        workbook = load_workbook(filepath, read_only=True, data_only=True)
        try:
            return workbook.sheetnames
        finally:
            workbook.close()

    @staticmethod
    def read_worksheet(filepath: str, sheet_name: str = None) -> pd.DataFrame:
        if sheet_name is None:
            sheet_name = ExcelImporter.list_worksheets(filepath)[0]

        header_row = ExcelImporter._detect_header_row(filepath, sheet_name)
        dataframe = pd.read_excel(
            filepath, sheet_name=sheet_name, header=header_row, engine="openpyxl"
        )
        dataframe = dataframe.dropna(axis=1, how="all")
        dataframe.columns = [str(column).strip() for column in dataframe.columns]
        dataframe = dataframe.loc[:, ~dataframe.columns.str.startswith("Unnamed")]
        return dataframe.reset_index(drop=True)

    @staticmethod
    def _detect_header_row(filepath: str, sheet_name: str, max_scan: int = 10) -> int:
        """Find the row most likely to contain column headers.

        Scans the first few rows and picks the one with the most non-empty
        text cells, so a title row or blank lead-in row above the real
        header doesn't get treated as the header.
        """
        workbook = load_workbook(filepath, read_only=True, data_only=True)
        try:
            worksheet = workbook[sheet_name]
            best_row = 0
            best_score = -1
            for index, row in enumerate(
                worksheet.iter_rows(min_row=1, max_row=max_scan, values_only=True)
            ):
                score = sum(1 for cell in row if isinstance(cell, str) and cell.strip())
                if score > best_score:
                    best_score = score
                    best_row = index
            return best_row
        finally:
            workbook.close()
