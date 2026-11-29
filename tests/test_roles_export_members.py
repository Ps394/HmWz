from types import SimpleNamespace

from hmwz.client.commands.roles_export_members import build_roles_export_csv


def test_roles_export_csv_contains_member_names_and_role_matrix() -> None:
    role_a = SimpleNamespace(id=10, name="Alpha")
    role_b = SimpleNamespace(id=20, name="Beta")
    members = [
        SimpleNamespace(
            id=1,
            bot=False,
            name="alice",
            display_name="Alice",
            roles=[role_a, role_b],
        ),
        SimpleNamespace(
            id=2,
            bot=False,
            name="bob",
            display_name="Bob",
            roles=[role_b],
        ),
        SimpleNamespace(
            id=3,
            bot=True,
            name="bot",
            display_name="Bot",
            roles=[role_a],
        ),
        SimpleNamespace(
            id=4,
            bot=False,
            name="charlie",
            display_name="Charlie",
            roles=[],
        ),
    ]

    csv_content = build_roles_export_csv(members, [role_b, role_a])

    assert csv_content == (
        "Discord_User;Member_Anzeigename;Anzahl;Alpha;Beta\n"
        "alice;Alice;2;1;1\n"
        "bob;Bob;1;0;1\n"
    )
