from pathlib import Path

from hmwz.token_storage import Token


def test_linux_token_uses_hmwz_storage(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config_dir = tmp_path / ".config" / "hmwz"
    config_dir.mkdir(parents=True)
    (config_dir / "config").write_text("WZ_BOT_TOKEN=new-token\n")

    assert Token().get_linux_token() == "new-token"


def test_linux_token_supports_legacy_hsbot_storage(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    config_dir = tmp_path / ".config" / "hsbot"
    config_dir.mkdir(parents=True)
    (config_dir / "config").write_text("WZ_BOT_TOKEN=legacy-token\n")

    assert Token().get_linux_token() == "legacy-token"


def test_linux_token_prefers_hmwz_storage(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    for key, token in (("hmwz", "new-token"), ("hsbot", "legacy-token")):
        config_dir = tmp_path / ".config" / key
        config_dir.mkdir(parents=True)
        (config_dir / "config").write_text(f"WZ_BOT_TOKEN={token}\n")

    assert Token().get_linux_token() == "new-token"
