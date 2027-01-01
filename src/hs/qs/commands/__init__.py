"""Compose the QS eruption and future donation command areas."""

from discord import app_commands

from .donation import DONATION_COMMANDS
from .eruption import ERUPTION_COMMANDS

__all__ = ["QsGroup"]


@app_commands.guild_only()
@app_commands.checks.bot_has_permissions(
    view_channel=True,
    send_messages=True,
    embed_links=True,
    read_message_history=True,
    create_public_threads=True,
    send_messages_in_threads=True,
    manage_threads=True,
)
class QsGroup(app_commands.Group):
    """Expose Qs commands under the ``/hs qs`` namespace."""

    def __init__(self) -> None:
        super().__init__(
            name="qs",
            description=app_commands.locale_str(
                "Qs event commands", key="qs.event.group"
            ),
        )
        for command in (*ERUPTION_COMMANDS, *DONATION_COMMANDS):
            self.add_command(command)
