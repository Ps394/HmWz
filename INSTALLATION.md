# Installation

Diese Anleitung beschreibt Voraussetzungen, Discord-Einrichtung, Installation
und Start von HmWz. Die Befehlsreferenz steht in der
[COMMANDS.md](COMMANDS.md). Funktionen und Projektinformationen findest du in
der [README.md](README.md).

## Voraussetzungen

- Python **3.13 oder neuer**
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
   Server passen. Du kannst sie in `configuration.json` unter
   `hmwz.moderator_roles` anpassen.

## Automatische Installation

Führe die Befehle im Projektverzeichnis aus. Die Skripte richten die virtuelle
Umgebung und Abhängigkeiten ein, fragen optional den Bot-Token ab und können
einen automatischen Start einrichten.

Unter WSL muss das Repository in einem nativen Linux-Dateisystem liegen,
beispielsweise unter `~/HmWz`. Pfade wie `/mnt/c/HmWz` oder `/mnt/d/HmWz`
werden bewusst abgelehnt, weil `pip` dort auf DrvFS nicht zuverlässig mit
Linux-Dateirechten und atomaren Ersetzungsvorgängen arbeiten kann.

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

Für die komplette Linux-Produktionsinstallation werden zusätzlich angeboten:

| Schritt | Linux (Bash) |
| --- | --- |
| PostgreSQL, Rollen und geschützte Env-Dateien | `bash scripts/linux/install_postgresql.bash` |
| SQLite-Daten nach PostgreSQL übernehmen | `bash scripts/linux/migrate_database.bash` |
| Django, Gunicorn und Apache | `bash scripts/linux/install_dashboard.bash` |

`install.bash` fragt auf einem interaktiven Terminal nach PostgreSQL, bestehender
SQLite-Migration und dem Dashboard. Für eine nicht-interaktive Installation
können die Schritte explizit aktiviert werden:

```bash
HMWZ_INSTALL_POSTGRESQL=1 \
HMWZ_MIGRATE_SQLITE=1 \
HMWZ_INSTALL_DASHBOARD=1 \
bash scripts/linux/install.bash
```

Die Installationsskripte erzeugen sichere Datenbankpasswörter, wenn keine
passenden Umgebungsvariablen angegeben wurden. Zugangsdaten werden in
`/etc/hmwz/bot.env` beziehungsweise `/etc/hmwz/dashboard.env` mit Modus `0600`
gespeichert. Die privilegierte Schema-URL liegt separat in
`/etc/hmwz/migration.env` und wird nicht an Gunicorn übergeben. Die
Bot-Serviceinstallation bindet die benötigte Env-Datei automatisch ein.
Die Umstellung auf PostgreSQL erfolgt erst nach erfolgreicher SQLite-Migration
über `HMWZ_DATABASE_BACKEND=postgresql` in `/etc/hmwz/bot.env`. Dadurch bleibt
`configuration.json` versionierbar und auf Servern ohne Migration unverändert.
Der Installer deaktiviert die Apache-Standardsite automatisch. Dadurch wird
vermieden, dass `localhost` weiterhin die Begrüßungsseite statt des Dashboards
liefert. Für eine bewusst zusätzlich betriebene Apache-Anwendung kann
`HMWZ_APACHE_DISABLE_DEFAULT=0` gesetzt werden. Die eigentliche
Dashboard-Authentifizierung läuft immer über Django. Für HTTPS müssen
`DJANGO_CSRF_TRUSTED_ORIGINS` und
`DJANGO_COOKIE_SECURE=1` gesetzt werden. Wenn die Migration-Env nach einer
ersten erfolgreichen Installation entfernt wurde, kann ein reines Deployment
mit `HMWZ_SKIP_DJANGO_MIGRATIONS=1` erneut ausgeführt werden.

Mehrere Botinstanzen werden über `HMWZ_INSTANCE` voneinander getrennt. Die
Produktionsinstanz verwendet die Namen `hmwz`, `hmwz_bot`,
`hmwz.service` und Port `8000`. Eine Testinstanz wird beispielsweise so
installiert:

```bash
HMWZ_INSTANCE=test \
HMWZ_INSTALL_POSTGRESQL=1 \
HMWZ_MIGRATE_SQLITE=1 \
HMWZ_INSTALL_DASHBOARD=1 \
bash scripts/linux/install.bash
```

Dadurch werden automatisch unter anderem folgende getrennte Ressourcen erzeugt:

```text
hmwz_test
hmwz_test_bot
hmwz_test_migrate
hmwz_test_dashboard
test-bot.service
test-dashboard.service
/etc/hmwz/test/
/var/www/hmwz-test/static/
```

Der Dashboard-Backend-Port wird für Nicht-Produktionsinstanzen stabil aus dem
Instanznamen berechnet und kann mit `HMWZ_DASHBOARD_PORT` überschrieben werden.
Die SQLite-Quelldatei kann pro Instanz mit `HMWZ_SQLITE_DATABASE` festgelegt
werden. Service-Name und Discord-Token werden unter
`~/.config/hmwz/<instanz>/` getrennt. Verwende für einen Testbot einen eigenen
Projekt-Checkout und Discord-Token. Produktions- und Testinstanz dürfen niemals
dieselbe Datenbank verwenden.

Bestehende Konfigurationen unter `~/.config/hsbot/` und ein bereits
installierter `discordbot.service` werden weiterhin erkannt. Neue
Installationen verwenden ausschließlich die HmWz-Bezeichnungen.

Der Dashboard-Installer übernimmt außerdem die Apache-Konfiguration. Extern
wird immer Port 80 verwendet. Der interne Gunicorn-Port bleibt ausschließlich
an `127.0.0.1` gebunden. Deshalb erscheint in der öffentlichen Adresse kein
Port.

Die Hostnamen werden beim Prompt ohne Protokoll und Port angegeben. Mehrere
Hostnamen werden durch Kommas getrennt:

```text
dashboard.local,localhost,127.0.0.1
```

Bei HTTPS werden vertrauenswürdige Origins mit Protokoll angegeben:

```text
https://dashboard.example
```

Das Installationsskript normalisiert URL-Eingaben und ergänzt lokale
HTTP-Origins automatisch. Nach der Installation wird geprüft,
ob PostgreSQL erreichbar ist, beide systemd-Dienste aktiv sind, Gunicorn direkt
antwortet, Apache den Request ohne zusätzlichen Port weiterleitet und das
Bot-Log lesbar ist. Fehlende Teile brechen die Installation mit einer konkreten
Meldung ab.

Der Verifikationslauf kann später separat wiederholt werden:

```bash
HMWZ_INSTANCE=production \
bash scripts/linux/verify_installation.bash
```

Für eine Testinstanz:

```bash
HMWZ_INSTANCE=test \
bash scripts/linux/verify_installation.bash
```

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
py -3.13 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HMWZ_BOT_TOKEN = "DEIN_DISCORD_BOT_TOKEN"
.\venv\Scripts\python.exe src\bot.py
```

**Linux:**

```bash
python3 -m venv venv
./venv/bin/python -m pip install -r requirements.txt
export HMWZ_BOT_TOKEN="DEIN_DISCORD_BOT_TOKEN"
./venv/bin/python src/bot.py
```

Alternativ kannst du das Paket installieren und den Konsolenbefehl verwenden:

```bash
python -m pip install .
hmwz
```

Der Token wird zuerst aus der Umgebungsvariable `HMWZ_BOT_TOKEN` gelesen.
`WZ_BOT_TOKEN` wird ausschließlich als Legacy-Kompatibilität für bestehende
Installationen unterstützt. Als
Alternative unterstützen die Installationsskripte die Windows-Registry des
aktuellen Benutzers und unter Linux die Datei `~/.config/hmwz/config`. Setze
Umgebungsvariablen für einen dauerhaft laufenden Dienst in dessen eigener
Umgebung.

Der bisherige Schlüssel `HsBot` wird für bestehende Installationen weiterhin
unterstützt. Neue Tokens werden unter dem HmWz-Schlüssel gespeichert.

## Konfiguration und Laufzeitdaten

Die Laufzeitkonfiguration liegt in `configuration.json` im Projektstamm. Fehlt
die Datei, versucht die Anwendung beim Start eine Datei mit Standardwerten zu
erzeugen. Ändere die Konfiguration möglichst bei gestopptem Bot. Wichtige
Einstellungen sind:

- `hmwz.moderator_roles`: Rollennamen, die Moderations- und Einrichtungskommandos
  verwenden dürfen.
- `hmwz.database.url`: SQLAlchemy-URL. Standard ist
  `sqlite+aiosqlite:///data/data.db`; für PostgreSQL z. B.
  `postgresql+psycopg://USER:PASSWORT@HOST:5432/hmwz`.
- `hmwz.database.backend`: Legacy-Fallback `sqlite` oder `postgresql`, wenn keine
  URL gesetzt ist.
- `hmwz.database.folder` und `hmwz.database.filename`: Speicherort bei Verwendung von
  SQLite. Standard ist `data/data.db`.
- `hmwz.database.url_env`: Name der Umgebungsvariable mit der Datenbank-URL.
  Standard ist `HMWZ_DATABASE_URL`. `DB_URL` hat Vorrang, falls gesetzt.
- `hmwz.database.manage_schema`: Erlaubt dem Bot beim Start Schemaerstellung und
  -migration. Versionierte Schemaänderungen werden mit `alembic upgrade head`
  eingespielt.

Eine leere Datenbank wird beim Bot-Start automatisch bis auf den aktuellen
Alembic-Stand initialisiert. Bereits vorhandene Anwendungstabellen werden dabei
nicht blind gestampt oder überschrieben. Nach der einmaligen Prüfung und Sicherung
einer Alt-Datenbank kann deren Migrationsstand mit
`alembic stamp 9337f8696815` gesetzt werden; danach erfolgt jedes weitere
Deployment mit `alembic upgrade head` vor dem Bot-Start.
- `hmwz.monitoring`: Messintervall und Warnschwellen für CPU, Arbeitsspeicher,
  Datenträger und Temperatur.
- `hmwz.api`: Aktivierung, lokale Bind-Adresse, Port und Name der Umgebungsvariable
  für das Bearer-Token der Bot-API.
- `hmwz.extensions`: Aktivierte Modulschlüssel. Hades Star wird als eine
  Erweiterung mit dem Schlüssel `hs` aktiviert; Registration, Donation,
  Account, QS und WZ werden dadurch gemeinsam geladen. Eine neu erzeugte
  Konfiguration startet ohne aktivierte Erweiterungen.
- `extensions.<modul>`: Fachkonfiguration des jeweiligen Erweiterungsmoduls.
  Das mitgelieferte Beispiel verwendet `extensions.hs.qs` und
  `extensions.hs.wz`. Deaktivierte Erweiterungen werden nicht geladen.

Die frühere Standardaktivierung `["registration", "donation", "hs"]` wird beim
Start in `["hs"]` überführt. Teilkombinationen oder andere Mischformen werden
nicht automatisch ergänzt oder reduziert, da dadurch Fachfunktionen still
aktiviert oder deaktiviert würden. Der Start meldet diese Konfiguration
verständlich als nicht unterstützten Legacy-Zustand; ersetze sie ausdrücklich
durch `["hs"]` oder entferne den Eintrag vollständig, um die Erweiterung zu
deaktivieren.

Konfiguration, Datenbank und Logdatei werden relativ zum aktuellen
Arbeitsverzeichnis gespeichert. Starte den Bot daher im Projektverzeichnis und
stelle bei Diensten sicher, dass deren Arbeitsverzeichnis stimmt. Die Datenbank
enthält Servereinstellungen, Rollen- und Kanalzuordnungen, Anmeldungen und
Spenden. Sichere vor Updates sowohl `configuration.json` als auch die
Datenbank. Logs und Datenbank können Discord-IDs und Nutzungsdaten enthalten.
Schütze Zugriffsrechte, Backups und Speicherorte entsprechend und veröffentliche
diese Dateien nicht.

## API für andere Bots

Die API ist standardmäßig deaktiviert und bindet sich bei Aktivierung nur an
`127.0.0.1`. Das Bot-Setup legt `HMWZ_API_TOKEN` mit dem Platzhalter
`HmWz-Token` an. Unter Linux liegt der Eintrag in der instanzspezifischen
Token-Konfiguration, unter Windows in `HKEY_CURRENT_USER\Software\HmWz`.
Vor dem Aktivieren der API muss der Platzhalter durch ein starkes, zufälliges
Token ersetzt werden:

```ini
HMWZ_API_TOKEN=EIN_LANGES_ZUFÄLLIGES_TOKEN
```

Aktiviere anschließend die Schnittstelle in `configuration.json`:

```json
"hmwz": {
    "api": {
        "enabled": true,
        "host": "127.0.0.1",
        "port": 8765,
        "token_env": "HMWZ_API_TOKEN"
    }
}
```

Jeder QS-Endpunkt verlangt `Authorization: Bearer ...`. Der Token gehört
ausschließlich in die Umgebung des aufrufenden und empfangenden Bots. Die
OpenAPI-Dokumentation liegt unter `/docs`, der Betriebsstatus unter `/health`.

Aktive und in Wartung befindliche Events kann ein Bot so ermitteln:

```text
GET /api/v1/qs/guilds/{guild_id}/events
```

Eine Basenmeldung wird kanal- und phasenbezogen erfasst:

```text
POST /api/v1/qs/guilds/{guild_id}/channels/{channel_id}/base-reports

{
    "phase_index": 1,
    "discord_user": 123456789012345678,
    "game_account": "VerknüpfterSpielaccount"
}
```

Wurde das Dashboard mit dem Linux-Installer eingerichtet, leitet Apache
`/api/` an den lokalen FastAPI-Port weiter. Lokal ist die Schnittstelle dann
ohne Portangabe unter `http://localhost/api/` erreichbar. Der interne
FastAPI-Port bleibt standardmäßig `8765` und muss nicht öffentlich sein.

Alle drei Felder sind Pflicht. `discord_user` enthält die Discord-Nutzer-ID.
Bei einem gesetzten `game_account` muss dieser Account dem Nutzer in diesem
Server zugeordnet sein. Ist `game_account` leer, wird wie in der
Discord-Basenmeldung der aktuelle Anzeigename des Nutzers verwendet. Bei allen
Formen gelten dieselben Regeln wie im Discord:
fünf Phasen, gestartete Phase, höchstens 40 Meldungen pro Event sowie höchstens
eine Meldung pro Account oder Mitglied. Erfolgreiche Meldungen aktualisieren die
QS-Übersichten und lösen konfigurierte Ziel-Benachrichtigungen aus.

Bei einer öffentlichen Bereitstellung muss die API hinter einem HTTPS-Reverse-
Proxy mit Netzwerk- und Zugriffsbeschränkungen betrieben werden. Ersetze
`127.0.0.1` nicht ohne zusätzlichen Schutz durch eine öffentliche
Bind-Adresse.

## Umstellung von SQLite auf PostgreSQL

PostgreSQL-Zugangsdaten gehören nicht in `configuration.json`. Lege auf der
Produktionsmaschine eine Umgebungsvariable für den Bot-Dienst an:

```bash
HMWZ_DATABASE_URL='postgresql+psycopg://hmwz_bot:PASSWORT@127.0.0.1:5432/hmwz'
```

Setze anschließend in der Env-Datei des Bot-Dienstes:

```ini
HMWZ_DATABASE_URL=postgresql+psycopg://hmwz_bot:PASSWORT@127.0.0.1:5432/hmwz
HMWZ_DATABASE_MANAGE_SCHEMA=0
```

Die Werte überschreiben die versionierten JSON-Standardwerte nur für diesen
Systemdienst.

Das Migrationsskript verlangt eine leere Zieldatenbank. Es kopiert Tabellen in
Fremdschlüssel-Reihenfolge, installiert die für `COLLATE NOCASE` benötigte
PostgreSQL-Extension `citext`, setzt Identity-Sequenzen neu und prüft nach dem
Import die Zeilenanzahlen:

```bash
sudo systemctl stop hmwz.service
cp data/data.db data/data.db.pre-postgresql
export HMWZ_DATABASE_URL='postgresql+psycopg://hmwz_migrate:PASSWORT@127.0.0.1:5432/hmwz'
./venv/bin/python scripts/migrate_sqlite_to_postgres.py \
  --source data/data.db
sudo systemctl start hmwz.service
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

Voraussetzung ist Python **3.13 oder neuer**. Installiere die Projektabhängigkeiten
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

Das Dashboard liegt in `dashboard/` und verwendet eine eigene SQLite-Datenbank.
Django verwaltet Authentifizierung, Sitzungen, Auditdaten und persistente
Backupaufträge.

Für lokale Entwicklung:

```bash
export DJANGO_DEBUG=1
./venv/bin/python dashboard/manage.py migrate
./venv/bin/python dashboard/manage.py createsuperuser
./venv/bin/python dashboard/manage.py runserver
```

Ohne weitere Konfiguration verwendet das Dashboard
`dashboard/dashboard-dev.sqlite3`. Für eine separate lokale oder produktive
Dashboard-Datenbank kann optional ein eigener Pfad gesetzt werden:

```bash
export HMWZ_DASHBOARD_DATABASE='/var/lib/hmwz-dashboard/dashboard.sqlite3'
export DJANGO_SECRET_KEY='ZUFÄLLIGER_LANGER_WERT'
export DJANGO_ALLOWED_HOSTS='dashboard.tailnet-name'
```

Migrationen laufen direkt gegen diese eigene Dashboard-Datenbank. Es wird keine
PostgreSQL-Rolle für Django benötigt.

Anwendungsadministrator anlegen:

```bash
export HMWZ_DASHBOARD_DATABASE='/var/lib/hmwz-dashboard/dashboard.sqlite3'
./venv/bin/python dashboard/manage.py createsuperuser
```

Bei einer Neuinstallation erzeugt `install_dashboard.bash` automatisch einen
Dashboard-Administrator. Benutzername, E-Mail und Passwort können mit
`HMWZ_DASHBOARD_ADMIN_USER`, `HMWZ_DASHBOARD_ADMIN_EMAIL` und
`HMWZ_DASHBOARD_ADMIN_PASSWORD` vorgegeben werden. Ohne Vorgaben verwendet
eine nicht-interaktive Installation den Benutzernamen `admin` und erzeugt ein
zufälliges Passwort. Bei gleichzeitiger Adminer-Installation gelten Benutzername
und Passwort auch für den SQLite-Weblogin von Adminer. Das Passwort wird einmal
im Installer-Output angezeigt und nicht in Klartext gespeichert.

Für PostgreSQL muss im Adminer-Feld **Server** ein TCP-Host stehen, z. B.
`127.0.0.1:5432`. Der Installer setzt diesen Wert automatisch als Fallback. Ein
leeres Serverfeld verwendet sonst den Unix-Socket und führt zu
Peer-Authentifizierungsfehlern. Die Datenbank heißt standardmäßig `hmwz`.

Anschließend wird Gunicorn auf `127.0.0.1` oder einem Unix-Socket betrieben
und Apache nur als Reverse Proxy davor konfiguriert. Serviceaktionen
werden als feste systemd-Befehle und mit dem Django-Recht
`operations.can_control_bot_service` geschützt. Die Aktionen werden in einem
unveränderlichen Audit-Log festgehalten.

**Botcode Updaten** führt nach einem erfolgreichen Git-Pull die ausstehenden
Alembic-Migrationen für die Bot-Datenbank aus und veröffentlicht anschließend
die Dashboard-Assets. Der Schritt läuft auch dann, wenn Git bereits aktuell ist.
Sichere die Datenbank und stoppe den Bot vor dem Update. Starte ihn erst nach
einem erfolgreichen Update wieder. Ein Migrationsfehler wird angezeigt. Der
Git-Pull wird dabei nicht zurückgerollt.

Für PostgreSQL liest der Update-Prozess die Bot-Zugangsdaten aus
`/etc/hmwz/bot.env` und die Schema-Owner-Zugangsdaten aus
`/etc/hmwz/migration.env`, bei anderen Instanzen aus dem jeweiligen
Instanz-Unterverzeichnis. Die Dateien müssen für den Dashboard-Dienstbenutzer
lesbar sein. Bei abweichenden Pfaden können `HMWZ_DATABASE_ENV_FILE` und
`HMWZ_MIGRATION_ENV_FILE` in der Dashboard-Dienstumgebung gesetzt werden.
Die Migrations- und Bot-URL müssen auf dieselbe Datenbank zeigen. Ohne eigene
Migrations-URL verwendet Alembic die Bot-Zugangsdaten. Diese benötigen dann
Schema-Rechte. Der Dienstbenutzer erhält Zugriff auf die Migrationszugangsdaten.
Schütze den Dashboard-Zugang und die Umgebungsdateien entsprechend. Bestehende
Datenbanken ohne Alembic-Stand werden nicht automatisch gestempelt.

Führe bei bestehenden Installationen `install_dashboard.bash` erneut aus.
Der Installer setzt `HMWZ_INSTANCE` für die eindeutige Datenbankauswahl und
verlängert das Gunicorn-Timeout für die Migration. Ohne `HMWZ_INSTANCE` wird
das Update aus Sicherheitsgründen abgebrochen.

Der Installer startet zusätzlich einen systemd-Backup-Worker. Er verarbeitet
Bot- und Datenbankexporte außerhalb des Gunicorn-Webprozesses, sodass lange
PostgreSQL-Dumps oder Archivierungsläufe keinen Dashboard-Request blockieren:

```bash
./venv/bin/python dashboard/manage.py process_backups
```

Backups werden standardmäßig unter `backups/` abgelegt. Das Verzeichnis, die
Anzahl aufzubewahrender Exporte und die erforderliche freie Kapazität können
über `HMWZ_BACKUP_ROOT`, `HMWZ_BACKUP_RETENTION` und
`HMWZ_BACKUP_MIN_FREE_MIB` gesetzt werden. Der reguläre Backupinhalt enthält
weder `venv`, `.git`, Caches noch Logs; Logs stehen über einen separaten
Download im Dashboard zur Verfügung.

Optional installiert der Dashboard-Installer Adminer. Dafür wird interaktiv
gefragt oder `HMWZ_INSTALL_ADMINER=1` gesetzt. Adminer läuft nur auf
`127.0.0.1`; Apache veröffentlicht es unter `/adminer/`. Die Oberfläche
unterstützt PostgreSQL und SQLite und speichert keine Datenbank-Zugangsdaten.
PostgreSQL verwendet den jeweiligen DB-Benutzer direkt. Für SQLite prüft
Adminer zusätzlich `HMWZ_ADMINER_USERNAME` und den bei der Installation erzeugten
`HMWZ_ADMINER_PASSWORD`; im Anmeldeformular wird anschließend `SQLite 3`
gewählt und der absolute Pfad zur Bot-Datenbank angegeben. Dieser Login schützt
die Weboberfläche. Die SQLite-Datei selbst besitzt weiterhin keinen internen
Passwortschutz. Der Link im Dashboard ist nur für Django-Superuser sichtbar.
