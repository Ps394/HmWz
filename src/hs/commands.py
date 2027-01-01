"""Top-level slash-command group for the Hades Star extension."""

from __future__ import annotations

from discord import app_commands

from hs.account.commands import AccountGroup
from hs.donation.commands import DonationGroup
from hs.qs.commands import QsGroup
from hs.registration.commands import RegistrationGroup
from hs.wz.commands import WzGroup

__all__ = ["HsCommandGroup"]


class HsCommandGroup(app_commands.Group):
    """Expose Hades Star commands under the ``/hs`` namespace."""

    def __init__(self) -> None:
        super().__init__(
            name="hs",
            description=app_commands.locale_str(
                "Hades Star extension commands",
                key="hs.group.description",
            ),
        )
        self.add_command(AccountGroup())
        self.add_command(DonationGroup())
        self.add_command(QsGroup())
        self.add_command(RegistrationGroup())
        self.add_command(WzGroup())
