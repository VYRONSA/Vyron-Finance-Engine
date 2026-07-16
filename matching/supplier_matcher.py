"""Supplier payment matching — binds SUPPLIER_PROFILE to the exact same
generic matching engine used by customer_matcher.py via PartyMatcher.
No matching logic lives in this file, and none is duplicated from
customer_matcher.py — only the profile configuration differs.
"""

from matching.allocation_engine import PartyMatcher
from matching.matching_engine import MatchingProfile

SUPPLIER_PROFILE = MatchingProfile(
    name="supplier",
    source_type="supplier_invoice",
    deposit_source_type="supplier_deposit",
    party_table="suppliers",
    party_fk="supplier_id",
    invoice_table="supplier_invoices",
    number_field="invoice_number",
    direction="out",
)


class SupplierMatcher(PartyMatcher):
    profile = SUPPLIER_PROFILE
