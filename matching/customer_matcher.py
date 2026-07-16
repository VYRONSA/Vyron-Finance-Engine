"""Customer receipt matching — binds CUSTOMER_PROFILE to the generic
matching engine via PartyMatcher. No matching logic lives in this file.
"""

from matching.allocation_engine import PartyMatcher
from matching.matching_engine import MatchingProfile

CUSTOMER_PROFILE = MatchingProfile(
    name="customer",
    source_type="customer_invoice",
    deposit_source_type="customer_deposit",
    party_table="customers",
    party_fk="customer_id",
    invoice_table="customer_invoices",
    number_field="invoice_number",
    direction="in",
)


class CustomerMatcher(PartyMatcher):
    profile = CUSTOMER_PROFILE
