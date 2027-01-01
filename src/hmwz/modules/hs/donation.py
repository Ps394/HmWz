"""Hades Star donation type contributions."""

from hmwz.modules.donation.contracts import DonationTypeContribution

CREDIT_DONATION = DonationTypeContribution(
    key="credit",
    kind="simple",
    name_key="donation.type.credit.name",
    unit_key="donation.type.credit.unit",
    emoji_symbol="credit",
    workflow="credit",
)

CRYSTAL_DONATION = DonationTypeContribution(
    key="crystal",
    kind="time_reduction",
    name_key="donation.type.rush.name",
    unit_key="donation.type.rush.unit",
    emoji_symbol="crystal",
    workflow="rush",
)
