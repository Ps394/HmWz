"""Application entry point for running the bot as a package."""

from __future__ import annotations

import sys
from collections.abc import Callable

import discord
from HmLogger import get_logger, logging, setup_logging

from .client import Client
from .configuration import configure_runtime, hmwz_configuration
from .configuration_contracts import ConfigurationValues
from .modules import bootstrap_modules
from .modules.bundled import HMWZ_CORE_DESCRIPTOR
from .modules.protocols import ModuleDescriptor
from .token_storage import Token


def run(
    descriptors: tuple[ModuleDescriptor, ...],
    *,
    normalizer: Callable[[ConfigurationValues], ConfigurationValues] | None = None,
) -> None:
    """Configure and run HmWz with explicitly supplied extension descriptors."""
    setup_logging(
        log_file="bot.log", level=logging.INFO, file_logging=True, async_logging=True
    )
    logging.getLogger("discord").setLevel(logging.DEBUG)
    logging.getLogger("asyncio").setLevel(logging.INFO)
    logging.getLogger("aiosqlite").setLevel(logging.INFO)

    logger = get_logger("HmWz")
    active_descriptors = configure_runtime(
        descriptors,
        normalizer=normalizer,
    )
    bot_configuration = hmwz_configuration()["bot"]
    token_environment = str(bot_configuration["token_env"])
    token = Token(
        name=token_environment,
        fallback_names=(
            ("WZ_BOT_TOKEN",) if token_environment == "HMWZ_BOT_TOKEN" else ()
        ),
    ).get()
    if not token:
        logger.error("No bot token found!")
        logger.error(
            "Please set %s environment variable or run the install script to "
            "configure the token.",
            token_environment,
        )
        sys.exit(1)

    intents = discord.Intents.default()
    intents.guilds = True
    intents.members = True
    intents.message_content = True

    module_registry = bootstrap_modules((HMWZ_CORE_DESCRIPTOR, *active_descriptors))
    bot = Client(
        intents=intents,
        global_command_sync=True,
        module_registry=module_registry,
    )
    logger.info("Starting bot...")
    bot.run(token)
    logger.info("Bot stopped...")


if __name__ == "__main__":
    raise SystemExit(
        "Run the application entry point 'bot' so extensions can be composed."
    )
