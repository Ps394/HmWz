from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "f3b8c1d4e5a6_move_rush_donations_to_qs.py"
)


def _run_migration(connection, name: str) -> None:
    migration = runpy.run_path(str(MIGRATION_PATH))
    with Operations.context(MigrationContext.configure(connection)):
        migration[name]()


def _create_source_schema(connection) -> None:
    connection.execute(
        text(
            """
            CREATE TABLE hs_donation_channels (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                message INTEGER,
                ranking_message INTEGER,
                summary_message INTEGER,
                title TEXT NOT NULL DEFAULT 'Donations',
                description TEXT NOT NULL DEFAULT '',
                goal_hours INTEGER,
                recent_limit INTEGER NOT NULL DEFAULT 20,
                show_ranking INTEGER NOT NULL DEFAULT 0,
                rush_start_at TEXT,
                current_cycle INTEGER NOT NULL DEFAULT 1,
                timezone TEXT NOT NULL DEFAULT 'UTC',
                show_donations INTEGER NOT NULL DEFAULT 1,
                donations_enabled INTEGER NOT NULL DEFAULT 1,
                export_channel INTEGER,
                target_at TEXT,
                ranking_channel INTEGER,
                PRIMARY KEY (guild, channel)
            )
            """
        )
    )
    connection.execute(
        text(
            """
            CREATE TABLE hs_donation_channel_types (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                name TEXT NOT NULL,
                kind TEXT NOT NULL,
                unit TEXT NOT NULL,
                input_mode TEXT NOT NULL,
                choices TEXT NOT NULL DEFAULT '[]',
                time_reductions TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY (guild, channel)
            )
            """
        )
    )
    connection.execute(
        text(
            """
            CREATE TABLE hs_donations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                member INTEGER NOT NULL,
                member_name TEXT NOT NULL,
                member_display_name TEXT NOT NULL DEFAULT '',
                type_name TEXT NOT NULL,
                amount TEXT NOT NULL,
                unit TEXT NOT NULL,
                time_reduction TEXT,
                cycle INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
    )


def _insert_channel(connection, channel: int, kind: str) -> None:
    connection.execute(
        text(
            """
            INSERT INTO hs_donation_channels
                (guild, channel, title, description, rush_start_at, timezone, target_at)
            VALUES
                (1, :channel, 'title-' || :channel, 'description', '2027-01-01T00:00:00+00:00',
                 'UTC', '2027-01-11T00:00:00+00:00')
            """
        ),
        {"channel": channel},
    )
    connection.execute(
        text(
            """
            INSERT INTO hs_donation_channel_types
                (guild, channel, name, kind, unit, input_mode, choices,
                 time_reductions)
            VALUES
                (1, :channel, 'stored type', :kind, 'unit',
                 'free', '[]', '[\"1h\", \"8h\", \"24h\"]')
            """
        ),
        {"channel": channel, "kind": kind},
    )
    connection.execute(
        text(
            """
            INSERT INTO hs_donations
                (id, guild, channel, member, member_name, member_display_name,
                 type_name, amount, unit, time_reduction, cycle)
            VALUES
                (:id, 1, :channel, 10, 'member', '', 'stored type',
                 '28', 'unit', :reduction, 1)
            """
        ),
        {
            "id": channel,
            "channel": channel,
            "reduction": "1h" if kind == "time_reduction" else None,
        },
    )


@pytest.mark.parametrize("channels", [(), ((10, "time_reduction"),)])
def test_qs_rush_migration_supports_empty_and_pure_rush_data(
    channels: tuple[tuple[int, str], ...],
) -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        for channel, kind in channels:
            _insert_channel(connection, channel, kind)

        _run_migration(connection, "upgrade")

        count = connection.scalar(text("SELECT count(*) FROM hs_qs_donations"))
        assert count == len(channels)
        assert {
            table
            for table in (
                "hs_qs_donation_channels",
                "hs_qs_donation_types",
                "hs_qs_donations",
            )
        } <= set(inspect(connection).get_table_names())
    engine.dispose()


def test_qs_rush_migration_selects_persisted_type_and_is_reversible() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "time_reduction")
        _insert_channel(connection, 20, "simple")

        _run_migration(connection, "upgrade")

        assert connection.scalars(
            text("SELECT channel FROM hs_qs_donation_channels ORDER BY channel")
        ).all() == [10]
        assert connection.scalars(
            text("SELECT channel FROM hs_qs_donations ORDER BY channel")
        ).all() == [10]
        connection.execute(
            text(
                "UPDATE hs_qs_donation_channels "
                "SET title = 'updated in qs' WHERE channel = 10"
            )
        )

        _run_migration(connection, "downgrade")

        assert (
            connection.scalar(
                text("SELECT title FROM hs_donation_channels WHERE channel = 10")
            )
            == "updated in qs"
        )
        assert (
            connection.scalar(
                text("SELECT count(*) FROM hs_donations WHERE channel = 20")
            )
            == 1
        )
        assert not {
            "hs_qs_donation_channels",
            "hs_qs_donation_types",
            "hs_qs_donations",
        } & set(inspect(connection).get_table_names())
    engine.dispose()


def test_qs_rush_downgrade_rejects_a_type_ownership_conflict() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "time_reduction")
        _run_migration(connection, "upgrade")
        connection.execute(
            text(
                "UPDATE hs_donation_channel_types SET kind = 'simple' "
                "WHERE channel = 10"
            )
        )

        with pytest.raises(RuntimeError, match="another donation type"):
            _run_migration(connection, "downgrade")
    engine.dispose()


def test_qs_rush_downgrade_rejects_an_entry_identity_conflict() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "time_reduction")
        _run_migration(connection, "upgrade")
        connection.execute(
            text("UPDATE hs_donations SET channel = 99 WHERE channel = 10")
        )

        with pytest.raises(RuntimeError, match="different record"):
            _run_migration(connection, "downgrade")
    engine.dispose()
