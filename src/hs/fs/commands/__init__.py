from discord.app_commands import Group, checks, locale_str

from hmwz.i18n import CommandLocalizations

from . import reset, setup, snapshot
from .setup.remove import remove

__all__ = ["FsGroup"]


@checks.bot_has_permissions(
    view_channel=True,
    send_messages=True,
    read_message_history=True,
    embed_links=True,
)
class FsGroup(Group):
    """Commands for donation entry and channel setup."""

    def __init__(self) -> None:
        super().__init__(
            name="fs",
            description=locale_str(
                CommandLocalizations.get("en", {}).get(
                    "group.description.fs.group",
                    "Configure Credit donations and manage donation data",
                ),
                key="group.description.fs.group",
            ),
        )
        self.add_command(setup.setup)
        self.add_command(remove)
        self.add_command(reset.reset)
        self.add_command(snapshot.snapshot)
