from __future__ import annotations

import runpy
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, create_mock_engine, inspect, text

QS_MIGRATION = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "f3b8c1d4e5a6_move_rush_donations_to_qs.py"
)
FS_MIGRATION = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "g4c9d2e6f7a8_move_credit_donations_to_fs.py"
)


def _run(connection, path: Path, name: str) -> None:
    migration = runpy.run_path(str(path))
    with Operations.context(MigrationContext.configure(connection)):
        migration[name]()


def _create_source_schema(connection) -> None:
    connection.execute(
        text(
            """
            CREATE TABLE hs_donation_channels (
                guild INTEGER NOT NULL, channel INTEGER NOT NULL,
                message INTEGER, ranking_message INTEGER, summary_message INTEGER,
                title TEXT NOT NULL DEFAULT 'Donations',
                description TEXT NOT NULL DEFAULT '', goal_hours INTEGER,
                recent_limit INTEGER NOT NULL DEFAULT 20,
                show_ranking INTEGER NOT NULL DEFAULT 0,
                rush_start_at TEXT, current_cycle INTEGER NOT NULL DEFAULT 1,
                timezone TEXT NOT NULL DEFAULT 'UTC',
                show_donations INTEGER NOT NULL DEFAULT 1,
                donations_enabled INTEGER NOT NULL DEFAULT 1,
                export_channel INTEGER, target_at TEXT, ranking_channel INTEGER,
                PRIMARY KEY (guild, channel)
            )
            """
        )
    )
    connection.execute(
        text(
            """
            CREATE TABLE hs_donation_channel_types (
                guild INTEGER NOT NULL, channel INTEGER NOT NULL,
                name TEXT NOT NULL, kind TEXT NOT NULL, unit TEXT NOT NULL,
                input_mode TEXT NOT NULL, choices TEXT NOT NULL DEFAULT '[]',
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
                guild INTEGER NOT NULL, channel INTEGER NOT NULL,
                member INTEGER NOT NULL, member_name TEXT NOT NULL,
                member_display_name TEXT NOT NULL DEFAULT '',
                type_name TEXT NOT NULL, amount TEXT NOT NULL, unit TEXT NOT NULL,
                time_reduction TEXT, cycle INTEGER NOT NULL DEFAULT 1,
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
                (guild, channel, title, rush_start_at, target_at)
            VALUES (1, :channel, :title, '2027-01-01T00:00:00+00:00',
                    '2027-01-10T00:00:00+00:00')
            """
        ),
        {"channel": channel, "title": f"title-{channel}"},
    )
    connection.execute(
        text(
            """
            INSERT INTO hs_donation_channel_types
                (guild, channel, name, kind, unit, input_mode, choices,
                 time_reductions)
            VALUES (1, :channel, :name, :kind, 'credits', 'free', '[]',
                    '[\"1h\", \"8h\", \"24h\"]')
            """
        ),
        {
            "channel": channel,
            "name": "stored name",
            "kind": kind,
        },
    )
    connection.execute(
        text(
            """
            INSERT INTO hs_donations
                (id, guild, channel, member, member_name, type_name, amount,
                 unit, time_reduction, cycle)
            VALUES (:id, 1, :channel, 10, 'member', 'stored name', '28',
                    'credits', :reduction, 1)
            """
        ),
        {
            "id": channel,
            "channel": channel,
            "reduction": "1h" if kind == "time_reduction" else None,
        },
    )


@pytest.mark.parametrize(
    "channels",
    [
        (),
        ((10, "simple"),),
        ((20, "time_reduction"),),
        ((10, "simple"), (20, "time_reduction")),
    ],
)
def test_credit_and_rush_migrate_to_separate_owners(
    channels: tuple[tuple[int, str], ...],
) -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        for channel, kind in channels:
            _insert_channel(connection, channel, kind)

        _run(connection, QS_MIGRATION, "upgrade")
        _run(connection, FS_MIGRATION, "upgrade")

        table_names = set(inspect(connection).get_table_names())
        assert (
            not {
                "hs_donation_channels",
                "hs_donation_channel_types",
                "hs_donations",
            }
            & table_names
        )
        fs_channels = set(
            connection.scalars(text("SELECT channel FROM hs_fs_channels")).all()
        )
        qs_channels = set(
            connection.scalars(
                text("SELECT channel FROM hs_qs_donation_channels")
            ).all()
        )
        assert fs_channels == {
            channel for channel, kind in channels if kind == "simple"
        }
        assert qs_channels == {
            channel for channel, kind in channels if kind == "time_reduction"
        }
    engine.dispose()


def test_credit_migration_is_reversible_and_restores_both_domains() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "simple")
        _insert_channel(connection, 20, "time_reduction")
        _run(connection, QS_MIGRATION, "upgrade")
        _run(connection, FS_MIGRATION, "upgrade")

        connection.execute(
            text("UPDATE hs_fs_channels SET title = 'updated credit' WHERE channel=10")
        )
        connection.execute(
            text(
                "UPDATE hs_qs_donation_channels "
                "SET title = 'updated rush' WHERE channel=20"
            )
        )
        _run(connection, FS_MIGRATION, "downgrade")

        assert (
            connection.scalar(
                text("SELECT title FROM hs_donation_channels WHERE channel=10")
            )
            == "updated credit"
        )
        assert (
            connection.scalar(
                text("SELECT title FROM hs_donation_channels WHERE channel=20")
            )
            == "updated rush"
        )
        assert set(
            connection.scalars(
                text("SELECT kind FROM hs_donation_channel_types ORDER BY kind")
            ).all()
        ) == {"simple", "time_reduction"}
        assert set(
            connection.scalars(
                text("SELECT channel FROM hs_donations ORDER BY channel")
            ).all()
        ) == {10, 20}
    engine.dispose()


def test_credit_migration_rejects_unknown_persisted_type() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "unknown")

        with pytest.raises(RuntimeError, match="unknown persisted types"):
            _run(connection, FS_MIGRATION, "upgrade")
    engine.dispose()


def test_credit_downgrade_rejects_shared_channel_ownership() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "simple")
        _run(connection, QS_MIGRATION, "upgrade")
        _run(connection, FS_MIGRATION, "upgrade")
        connection.execute(
            text(
                "INSERT INTO hs_qs_donation_channels "
                "(guild, channel, title, description, current_cycle, timezone, "
                "show_donations, donations_enabled) "
                "VALUES (1, 10, 'QS', '', 1, 'UTC', 1, 1)"
            )
        )

        with pytest.raises(RuntimeError, match="same channel"):
            _run(connection, FS_MIGRATION, "downgrade")
    engine.dispose()


def test_credit_migration_can_downgrade_and_upgrade_again() -> None:
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as connection:
        _create_source_schema(connection)
        _insert_channel(connection, 10, "simple")
        _insert_channel(connection, 20, "time_reduction")
        _run(connection, QS_MIGRATION, "upgrade")
        _run(connection, FS_MIGRATION, "upgrade")

        _run(connection, FS_MIGRATION, "downgrade")
        _run(connection, FS_MIGRATION, "upgrade")

        assert connection.scalars(
            text("SELECT channel FROM hs_fs_donations")
        ).all() == [10]
        assert connection.scalars(
            text("SELECT channel FROM hs_qs_donations")
        ).all() == [20]
        assert not {
            "hs_donation_channels",
            "hs_donation_channel_types",
            "hs_donations",
        } & set(inspect(connection).get_table_names())
    engine.dispose()


def test_credit_migration_emits_valid_postgresql_ddl() -> None:
    migration = runpy.run_path(str(FS_MIGRATION))
    migration["upgrade"].__globals__["_validate_shared_types"] = lambda: None
    migration["upgrade"].__globals__["_drop_shared_donation_index"] = lambda: None
    statements: list[str] = []
    engine = create_mock_engine(
        "postgresql+psycopg://",
        lambda statement, *args, **kwargs: statements.append(
            str(statement.compile(dialect=engine.dialect))
        ),
    )
    with Operations.context(MigrationContext.configure(engine.connect())):
        migration["upgrade"]()

    rendered = "\n".join(statements)
    assert "hs_fs_channels" in rendered
    assert "hs_fs_donation_types" in rendered
    assert "hs_fs_donations" in rendered
    assert "pg_get_serial_sequence" in rendered
