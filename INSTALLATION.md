# Installation

Diese Anleitung beschreibt Voraussetzungen, Discord-Einrichtung, Installation
und Start von HmWz. Die Befehlsreferenz steht in der
[COMMANDS.md](COMMANDS.md). Funktionen und Projektinformationen findest du in
der [README.md](README.md).

## Voraussetzungen

- Python **3.12 oder neuer**
- Eine Discord-Application mit Bot sowie ein Server, auf dem du den Bot
  installieren darfst
- Für die automatischen Installationsskripte: PowerShell unter Windows oder
  Bash unter Linux

## Discord-Bot einrichten

1. Erstelle im [Discord Developer Portal](https://discord.com/developers/applications)
   eine Application und darin einen Bot. Behandle den Bot-Token wie ein Passwort.
2. Aktiviere unter **Bot → Privileged Gateway Intents** den **Server Members
   Intent** und den **Message Content Intent**. Der Bot verwendet außerdem den
   `guilds`-Intent.
3. Erstelle unter **OAuth2 → URL Generator** eine Einladungs-URL mit den Scopes
   `bot` und `applications.commands`, und lade den Bot auf deinen Server ein.
4. Gewähre die für deine Funktionen erforderlichen Rechte. Typischerweise sind
   das **View Channels**, **Send Messages**, **Embed Links**, **Read Message
   History**, **Manage Roles**, **Manage Messages**, **Manage Channels** und
   **Attach Files**. Für Qs werden zusätzlich unter anderem
   **Create Public Threads**, **Send Messages in Threads** und **Manage Threads**
   benötigt. Kanalberechtigungen können Serverrechte einschränken.
5. Setze die Bot-Rolle in der Server-Rollenliste oberhalb der Rollen, die der
   Bot vergeben oder entfernen soll. Discord erlaubt keine Verwaltung
   gleichrangiger oder höherer Rollen.
6. Moderator- und Einrichtungskommandos prüfen standardmäßig auf die Rollen
   **Offiziere** oder **Moderator**. Die Namen müssen zu den Rollen auf deinem
   Server passen. Du kannst sie in `configuration.json` unter `moderator_roles`
   anpassen.

## Automatische Installation

Führe die Befehle im Projektverzeichnis aus. Die Skripte richten die virtuelle
Umgebung und Abhängigkeiten ein, fragen optional den Bot-Token ab und können
einen automatischen Start einrichten.

**Windows (PowerShell):**

```powershell
.\scripts\win\install.ps1
```

**Linux:**

```bash
bash scripts/linux/install.bash
```

Die Schritte können auch einzeln ausgeführt werden:

| Schritt | Windows (PowerShell) | Linux (Bash) |
| --- | --- | --- |
| Virtuelle Umgebung | `.\scripts\win\create_venv.ps1` | `bash scripts/linux/create_venv.bash` |
| Abhängigkeiten installieren | `.\scripts\win\install_dependencies.ps1` | `bash scripts/linux/install_dependencies.bash` |
| Token speichern | `.\scripts\win\configure_token.ps1` | `bash scripts/linux/configure_token.bash` |
| Automatischen Start einrichten | `.\scripts\win\install_service.ps1` | `bash scripts/linux/install_service.bash` |

Unter Windows registriert das Installationsskript eine
Aufgabenplaner-Aufgabe für den aktuellen Benutzer, die bei dessen Anmeldung
startet. Unter Linux wird ein systemd-Dienst eingerichtet und gestartet. Dafür
werden `systemd` und `sudo` benötigt. Führe das Linux-Installationsskript als
Bot-Benutzer und nicht als `root` aus. Skripte zum manuellen Starten und Stoppen
liegen in `scripts/win/` beziehungsweise `scripts/linux/`.

Prüfe Skripte, bevor du sie ausführst. Lokal gespeicherte Tokens sind vertraulich
zu behandeln. Wenn ein Token veröffentlicht wurde, erneuere ihn im Developer
Portal.

## Manuelle Installation

**Windows (PowerShell):**

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
$env:WZ_BOT_TOKEN = "DEIN_DISCORD_BOT_TOKEN"
.\venv\Scripts\python.exe src\bot.py
```

**Linux:**

```bash
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
export WZ_BOT_TOKEN="DEIN_DISCORD_BOT_TOKEN"
./venv/bin/python src/bot.py
```

Alternativ kannst du das Paket installieren und den Konsolenbefehl verwenden:

```bash
python -m pip install .
hmwz
```

Der Token wird zuerst aus der Umgebungsvariable `WZ_BOT_TOKEN` gelesen. Als
Alternative unterstützen die Installationsskripte die Windows-Registry des
aktuellen Benutzers und unter Linux die Datei `~/.config/hsbot/config`. Setze
Umgebungsvariablen für einen dauerhaft laufenden Dienst in dessen eigener
Umgebung.

## Konfiguration und Laufzeitdaten

Die Laufzeitkonfiguration liegt in `configuration.json` im Projektstamm. Fehlt
die Datei, versucht die Anwendung beim Start eine Datei mit Standardwerten zu
erzeugen. Ändere die Konfiguration möglichst bei gestopptem Bot. Wichtige
Einstellungen sind:

- `moderator_roles`: Rollennamen, die Moderations- und Einrichtungskommandos
  verwenden dürfen.
- `database.backend`: `sqlite` oder `postgresql`.
- `database.folder` und `database.filename`: Speicherort bei Verwendung von
  SQLite. Standard ist `data/data.db`.
- `database.url_env`: Name der Umgebungsvariable mit der PostgreSQL-URL.
  Standard ist `HMWZ_DATABASE_URL`.
- `database.manage_schema`: Erlaubt dem Bot beim Start Schemaerstellung und
  -migration. Auf Produktion wird nach dem Import `false` verwendet.
- `monitoring`: Messintervall und Warnschwellen für CPU, Arbeitsspeicher,
  Datenträger und Temperatur.
- `hs.wz`: Standardwerte der WZ-Registrierung, einschließlich maximaler und
  minimaler Rollenanzahl, Titel und Beschreibung.

Konfiguration, Datenbank und Logdatei werden relativ zum aktuellen
Arbeitsverzeichnis gespeichert. Starte den Bot daher im Projektverzeichnis und
stelle bei Diensten sicher, dass deren Arbeitsverzeichnis stimmt. Die Datenbank
enthält Servereinstellungen, Rollen- und Kanalzuordnungen, Anmeldungen und
Spenden. Sichere vor Updates sowohl `configuration.json` als auch die
Datenbank. Logs und Datenbank können Discord-IDs und Nutzungsdaten enthalten.
schütze Zugriffsrechte, Backups und Speicherorte entsprechend und veröffentliche
diese Dateien nicht.

## Umstellung von SQLite auf PostgreSQL

PostgreSQL-Zugangsdaten gehören nicht in `configuration.json`. Lege auf der
Produktionsmaschine eine Umgebungsvariable für den Bot-Dienst an:

```bash
HMWZ_DATABASE_URL='postgresql://hmwz_bot:PASSWORT@127.0.0.1:5432/hmwz'
```

Setze anschließend in `configuration.json`:

```json
"database": {
    "backend": "postgresql",
    "url_env": "HMWZ_DATABASE_URL",
    "manage_schema": false
}
```

Das Migrationsskript verlangt eine leere Zieldatenbank. Es kopiert Tabellen in
Fremdschlüssel-Reihenfolge, installiert die für `COLLATE NOCASE` benötigte
PostgreSQL-Extension `citext`, setzt Identity-Sequenzen neu und prüft nach dem
Import die Zeilenanzahlen:

```bash
sudo systemctl stop discordbot.service
cp data/data.db data/data.db.pre-postgresql
export HMWZ_DATABASE_URL='postgresql://hmwz_migrate:PASSWORT@127.0.0.1:5432/hmwz'
./venv/bin/python scripts/migrate_sqlite_to_postgres.py \
  --source data/data.db
sudo systemctl start discordbot.service
```

Die verwendete Migrationsrolle benötigt nur während dieses Vorgangs das Recht,
`citext` sowie die Tabellen anzulegen. Binde PostgreSQL nicht öffentlich ein.
Für Tailnet-Zugriff sind PostgreSQL-Konfiguration, Firewall und `pg_hba.conf`
auf bekannte Hosts und eigene Benutzerrollen zu begrenzen. Die URL darf nicht
im Repository oder in Logausgaben gespeichert werden.

Der Einstiegspunkt schreibt `bot.log` im Projektverzeichnis. Nach dem Start
meldet der Bot seine Slash-Commands global bei Discord an. Neue Commands können
einige Zeit brauchen, bis sie in Discord erscheinen.

## Entwicklungsumgebung und Tests

Voraussetzung ist Python **3.12 oder neuer**. Installiere die Projektabhängigkeiten
für die Entwicklung einschließlich Hatch:

```bash
python -m pip install -e ".[dev,monitoring]"
```

Führe die Tests mit folgendem Befehl aus:

```bash
hatch run test
```

Für die vollständigen Prüfungen (Linting, Formatkontrolle, Typprüfung und Tests):

```bash
hatch run check
```

Einzelne Prüfungen lassen sich mit `hatch run lint`, `hatch run format-check`
und `hatch run typecheck` starten. `hatch run format` formatiert den Quellcode
und die Tests.

## Django-Dashboard

Das Dashboard liegt in `dashboard/` und verwendet dieselbe PostgreSQL-Datenbank
wie der Bot. Bestehende Bot-Tabellen sind in Django als `managed = False`
abgebildet. Das Dashboard führt daher keine Schemaänderungen an Bot-Tabellen
durch; nur seine Authentifizierungs-, Sitzungs- und Audit-Tabellen werden über
Django-Migrationen verwaltet.

Für lokale Entwicklung:

```bash
export DJANGO_DEBUG=1
./venv/bin/python dashboard/manage.py migrate
./venv/bin/python dashboard/manage.py createsuperuser
./venv/bin/python dashboard/manage.py runserver
```

Ohne PostgreSQL-URL verwendet der lokale Entwicklungsmodus
`dashboard/dashboard-dev.sqlite3`. Die Bot-Tabellen sind dann nicht verfügbar.
Verwende für eine echte Verbindung:

```bash
export DJANGO_DATABASE_URL='postgresql://hmwz_dashboard:PASSWORT@127.0.0.1:5432/hmwz'
export DJANGO_SECRET_KEY='ZUFÄLLIGER_LANGER_WERT'
export DJANGO_ALLOWED_HOSTS='dashboard.tailnet-name'
```

Rolle und Verbindung für das Dashboard vorbereiten:

```bash
sudo -u postgres psql hmwz
```

```sql
CREATE ROLE hmwz_dashboard LOGIN PASSWORD 'SICHERES_DASHBOARD_PASSWORT';
GRANT CONNECT ON DATABASE hmwz TO hmwz_dashboard;
GRANT USAGE ON SCHEMA public TO hmwz_dashboard;
\q
```

Migrationen werden mit einer Schema-Rolle ausgeführt. In der Produktionssession
wird dafür vorübergehend deren URL verwendet:

```bash
export DJANGO_DATABASE_URL='postgresql://hmwz_migrate:PASSWORT@127.0.0.1:5432/hmwz'
./venv/bin/python dashboard/manage.py migrate
```

Nach den Migrationen erhält die Dashboard-Laufzeitrolle Zugriff auf Botdaten und
Django-Tabellen:

```sql
GRANT SELECT, INSERT, UPDATE, DELETE
ON ALL TABLES IN SCHEMA public TO hmwz_dashboard;
GRANT USAGE, SELECT, UPDATE
ON ALL SEQUENCES IN SCHEMA public TO hmwz_dashboard;

ALTER DEFAULT PRIVILEGES FOR ROLE hmwz_migrate IN SCHEMA public
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO hmwz_dashboard;
ALTER DEFAULT PRIVILEGES FOR ROLE hmwz_migrate IN SCHEMA public
GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO hmwz_dashboard;
```

Anwendungsadministrator anlegen:

```bash
export DJANGO_DATABASE_URL='postgresql://hmwz_dashboard:PASSWORT@127.0.0.1:5432/hmwz'
./venv/bin/python dashboard/manage.py createsuperuser
```

Anschließend wird Gunicorn auf `127.0.0.1` oder einem Unix-Socket betrieben
und Apache nur als Reverse Proxy davor konfiguriert. Der Webprozess erhält
ausschließlich die URL der Laufzeitrolle `hmwz_dashboard`. Serviceaktionen
werden als feste systemd-Befehle und mit dem Django-Recht
`operations.can_control_bot_service` geschützt; die Aktionen werden in einem
unveränderlichen Audit-Log festgehalten.