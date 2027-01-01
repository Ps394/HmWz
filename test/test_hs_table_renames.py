from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


TABLE_RENAMES = (
    ("game_accounts", "hs_accounts"),
    ("donation_channels", "hs_donation_channels"),
    ("donation_channel_types", "hs_donation_channel_types"),
    ("donations", "hs_donations"),
    ("registration_settings", "hs_registration_settings"),
    ("registration_roles", "hs_registration_roles"),
    ("registration_members", "hs_registration_members"),
    ("registration_messages", "hs_registration_messages"),
    ("registration_snapshot_channel", "hs_registration_snapshot_channel"),
    ("registration_snapshot_messages", "hs_registration_snapshot_messages"),
)

MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "e7f2c9a1d6b4_prefix_hades_star_tables.py"
)


def _run_migration(connection, name: str) -> None:
    migration = runpy.run_path(str(MIGRATION_PATH))
    with Operations.context(MigrationContext.configure(connection)):
        migration[name]()


def test_hs_table_migration_preserves_data_and_can_be_reversed() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        for old_name, _ in TABLE_RENAMES:
            connection.execute(
                text(
                    f'CREATE TABLE "{old_name}" '
                    "(id INTEGER PRIMARY KEY, marker TEXT NOT NULL)"
                )
            )
            connection.execute(
                text(f'INSERT INTO "{old_name}" (id, marker) VALUES (1, :marker)'),
                {"marker": f"preserved:{old_name}"},
            )

        _run_migration(connection, "upgrade")

        table_names = set(inspect(connection).get_table_names())
        assert {new_name for _, new_name in TABLE_RENAMES} <= table_names
        assert not {old_name for old_name, _ in TABLE_RENAMES} & table_names
        for old_name, new_name in TABLE_RENAMES:
            marker = connection.scalar(
                text(f'SELECT marker FROM "{new_name}" WHERE id = 1')
            )
            assert marker == f"preserved:{old_name}"

        _run_migration(connection, "downgrade")

        table_names = set(inspect(connection).get_table_names())
        assert {old_name for old_name, _ in TABLE_RENAMES} <= table_names
        assert not {new_name for _, new_name in TABLE_RENAMES} & table_names
        for old_name, _ in TABLE_RENAMES:
            marker = connection.scalar(
                text(f'SELECT marker FROM "{old_name}" WHERE id = 1')
            )
            assert marker == f"preserved:{old_name}"
    engine.dispose()


def test_hs_table_migration_rejects_ambiguous_existing_names() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE game_accounts (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE hs_accounts (id INTEGER PRIMARY KEY)"))

        with pytest.raises(RuntimeError, match="both tables exist"):
            _run_migration(connection, "upgrade")
    engine.dispose()
