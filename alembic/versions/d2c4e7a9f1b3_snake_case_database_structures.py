"""Normalize database structures to snake_case.

Revision ID: d2c4e7a9f1b3
Revises: b47d91f2a6c3
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "d2c4e7a9f1b3"
down_revision: str | None = "b47d91f2a6c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


TABLE_RENAMES = (
    ("hswzroles", "hs_wz_roles"),
    ("hswzchannels", "hs_wz_channels"),
    ("gameaccounts", "game_accounts"),
    ("hsqsevents", "hs_qs_events"),
    ("hsqsphases", "hs_qs_phases"),
    ("hsqsmembers", "hs_qs_members"),
    ("hsqsbases", "hs_qs_bases"),
    ("hsqsboosts", "hs_qs_boosts"),
)

COLUMN_RENAMES = {
    "module_overviews": (("overviewid", "overview_id"),),
    "registration_settings": (("showlockemojis", "show_lock_emojis"),),
    "registration_members": (
        ("alias", "account_name"),
        ("memberusername", "member_name"),
        ("memberdisplayname", "member_display_name"),
        ("rolename", "role_name"),
    ),
    "registration_snapshot_messages": (
        ("sourcechannel", "source_channel"),
        ("destinationchannel", "destination_channel"),
    ),
    "snapshot_routes": (
        ("modulekey", "module_key"),
        ("sourcechannel", "source_channel"),
    ),
    "hs_qs_events": (
        ("basesmessage", "bases_message"),
        ("eruptionstart", "eruption_start"),
        ("startnotified", "start_notified"),
        ("endnotified", "end_notified"),
        ("pingstart", "ping_start"),
        ("pingend", "ping_end"),
        ("pinggoal", "ping_goal"),
        ("pingphasestart", "ping_phase_start"),
        ("hswebhookactive", "hs_webhook_active"),
        ("hscorporationname", "hs_corporation_name"),
        ("missionenabled", "mission_enabled"),
        ("missionthread", "mission_thread"),
        ("iceplanetboostenabled", "ice_planet_boost_enabled"),
        ("iceplanetboostthread", "ice_planet_boost_thread"),
        ("iceplanetboostmessage", "ice_planet_boost_message"),
    ),
    "hs_qs_phases": (
        ("startsat", "starts_at"),
        ("membersmessage", "members_message"),
        ("durationhours", "duration_hours"),
        ("goalnotified", "goal_notified"),
        ("startnotified", "start_notified"),
    ),
    "hs_qs_members": (
        ("gameaccount", "account_name"),
        ("createdat", "created_at"),
    ),
    "hs_qs_bases": (
        ("reportkey", "report_key"),
        ("account", "account_name"),
        ("displayname", "member_display_name"),
        ("createdat", "created_at"),
    ),
    "hs_qs_boosts": (
        ("eventkey", "event_key"),
        ("playername", "account_name"),
        ("createdat", "created_at"),
    ),
    "donation_channels": (
        ("rankingmessage", "ranking_message"),
        ("summarymessage", "summary_message"),
        ("goalhours", "goal_hours"),
        ("recentlimit", "recent_limit"),
        ("showranking", "show_ranking"),
        ("rushstartat", "rush_start_at"),
        ("currentcycle", "current_cycle"),
        ("showdonations", "show_donations"),
        ("donationsenabled", "donations_enabled"),
        ("exportchannel", "export_channel"),
        ("targetat", "target_at"),
        ("rankingchannel", "ranking_channel"),
    ),
    "donation_channel_types": (
        ("inputmode", "input_mode"),
        ("timereductions", "time_reductions"),
    ),
    "donations": (
        ("membername", "member_name"),
        ("typename", "type_name"),
        ("timereduction", "time_reduction"),
        ("createdat", "created_at"),
    ),
}


def _table_names() -> dict[str, str]:
    names = sa.inspect(op.get_bind()).get_table_names()
    return {name.casefold(): name for name in names}


def _columns(table_name: str) -> dict[str, str]:
    columns = sa.inspect(op.get_bind()).get_columns(table_name)
    return {column["name"].casefold(): column["name"] for column in columns}


def upgrade() -> None:
    table_names = _table_names()
    for old_name, new_name in TABLE_RENAMES:
        actual = table_names.get(old_name)
        if actual is not None and actual.casefold() != new_name:
            op.rename_table(actual, new_name)
            table_names.pop(old_name, None)
            table_names[new_name] = new_name

    table_names = _table_names()
    game_accounts = table_names.get("game_accounts")
    if game_accounts is not None:
        columns = _columns(game_accounts)
        if "member_id" in columns:
            op.alter_column(game_accounts, columns["member_id"], new_column_name="member")
            columns["member"] = "member"
            columns.pop("member_id", None)
        if "account" in columns:
            op.alter_column(
                game_accounts,
                columns["account"],
                new_column_name="account_name",
            )
            columns["account_name"] = "account_name"
            columns.pop("account", None)
        columns = _columns(game_accounts)
        if "account_id" in columns:
            op.alter_column(
                game_accounts,
                columns["account_id"],
                new_column_name="account",
            )
        columns = _columns(game_accounts)
        if "ismain" in columns:
            op.alter_column(
                game_accounts,
                columns["ismain"],
                new_column_name="is_main",
            )
        if "member_display_name" not in _columns(game_accounts):
            op.add_column(
                game_accounts,
                sa.Column(
                    "member_display_name",
                    sa.Text(),
                    server_default="",
                    nullable=False,
                ),
            )
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        index_names = {index["name"] for index in inspector.get_indexes(game_accounts)}
        if "uq_gameaccounts_guild_account_id" in index_names:
            op.execute(
                sa.text(
                    'ALTER INDEX "uq_gameaccounts_guild_account_id" '
                    'RENAME TO "uq_game_accounts_guild_account"'
                )
            )
        if "gameaccounts_guild_account_key" in index_names:
            op.execute(
                sa.text(
                    'ALTER INDEX "gameaccounts_guild_account_key" '
                    'RENAME TO "uq_game_accounts_guild_account_name"'
                )
            )

    donations = table_names.get("donations")
    if donations is not None and "member_display_name" not in _columns(donations):
        op.add_column(
            donations,
            sa.Column(
                "member_display_name",
                sa.Text(),
                server_default="",
                nullable=False,
            ),
        )

    table_names = _table_names()
    for table_name, renames in COLUMN_RENAMES.items():
        actual = table_names.get(table_name)
        if actual is None:
            continue
        columns = _columns(actual)
        for old_name, new_name in renames:
            if old_name in columns:
                op.alter_column(
                    actual,
                    columns[old_name],
                    new_column_name=new_name,
                )


def downgrade() -> None:
    table_names = _table_names()
    for table_name, renames in reversed(tuple(COLUMN_RENAMES.items())):
        actual = table_names.get(table_name)
        if actual is None:
            continue
        columns = _columns(actual)
        for old_name, new_name in reversed(renames):
            if new_name in columns:
                op.alter_column(
                    actual,
                    columns[new_name],
                    new_column_name=old_name,
                )

    game_accounts = table_names.get("game_accounts")
    if game_accounts is not None:
        index_names = {
            index["name"]
            for index in sa.inspect(op.get_bind()).get_indexes(game_accounts)
        }
        if "uq_game_accounts_guild_account" in index_names:
            op.execute(
                sa.text(
                    'ALTER INDEX "uq_game_accounts_guild_account" '
                    'RENAME TO "uq_gameaccounts_guild_account_id"'
                )
            )
        if "uq_game_accounts_guild_account_name" in index_names:
            op.execute(
                sa.text(
                    'ALTER INDEX "uq_game_accounts_guild_account_name" '
                    'RENAME TO "gameaccounts_guild_account_key"'
                )
            )
        if "member_display_name" in _columns(game_accounts):
            op.drop_column(game_accounts, "member_display_name")
        columns = _columns(game_accounts)
        if "is_main" in columns:
            op.alter_column(
                game_accounts,
                columns["is_main"],
                new_column_name="isMain",
            )
        columns = _columns(game_accounts)
        if "account" in columns:
            op.alter_column(
                game_accounts,
                columns["account"],
                new_column_name="account_id",
            )
        columns = _columns(game_accounts)
        if "account_name" in columns:
            op.alter_column(
                game_accounts,
                columns["account_name"],
                new_column_name="account",
            )
        columns = _columns(game_accounts)
        if "member" in columns:
            op.alter_column(
                game_accounts,
                columns["member"],
                new_column_name="member_id",
            )

    donations = table_names.get("donations")
    if donations is not None and "member_display_name" in _columns(donations):
        op.drop_column(donations, "member_display_name")

    table_names = _table_names()
    for old_name, new_name in reversed(TABLE_RENAMES):
        actual = table_names.get(new_name)
        if actual is not None:
            op.rename_table(actual, old_name)
