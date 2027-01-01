---
name: database-account-structures
description: Regeln für snake_case-Datenbankstrukturen, Alembic-Migrationen und die kanonischen Member- und Account-Felder im HmDcBot.
---

# Datenbankstrukturen und Accounts

## Zweck

Bei Änderungen an Datenbanktabellen, Spalten, SQLAlchemy-Modellen oder
Alembic-Migrationen die bestehende Namenskonvention konsistent halten.

## Kontext

- HmWz-eigene SQLAlchemy-Modelle liegen in `src/hmwz/db/models/core.py`.
- Fachmodelle liegen bei ihren Modulen unter `src/hs` und werden über
  `DatabaseContribution` des Erweiterungsdeskriptors eingebunden.
- Alembic-Migrationen liegen in `alembic/versions/`.
- PostgreSQL ist der bevorzugte Produktionsstand.
- SQLite wird für Entwicklung und schnelle Tests verwendet.
- Alte SQL-Legacy-Migrationsmuster sind obsolet und werden nicht erweitert.

## Vorgehensweise

1. SQLAlchemy-Tabellen und Spalten als snake_case definieren.
2. Bestehende Datenbanken ausschließlich über eine Alembic-Revision ändern.
3. Tabellen mit `op.rename_table` umbenennen.
4. Spalten mit `op.alter_column` umbenennen.
5. Indizes mit datenbankspezifischem SQL umbenennen.
6. ORM-Repositories auf die neuen Python-Attribute und physischen Namen prüfen.
7. Änderungen mit PostgreSQL- und SQLite-Tests verifizieren.
8. Fachmodelle über einen `DatabaseContribution` des Moduldeskriptors
   beitragen; `hmwz.db.models` enthält ausschließlich HmWz-eigene Modelle.
9. Aktive Modulmetadata in Alembic zu einer Arbeitsmetadata zusammenführen,
   ohne `Base.metadata` des HmWz-Cores zu verändern.

## Technische Regeln

- Tabellen- und Spaltennamen verwenden snake_case.
- Alle Hades-Star-eigenen Tabellen tragen das Präfix `hs_`, einschließlich
  Accounts, Donation und Registration. HmWz-Core-Tabellen bleiben neutral.
- Discord-Benutzer werden kanonisch geführt:
  - `member`: Discord-Benutzer-ID
  - `member_name`: Discord-Benutzername
  - `member_display_name`: Discord-Anzeigename
- Ingame-Accounts werden kanonisch geführt:
  - `account`: Account-ID
  - `account_name`: Accountname
- Die Account-ID darf derzeit nicht als fachliche Verifikation verwendet werden.
- `account_name` und nicht `account` enthält den primären Accountnamen.
- Neue Migrationen müssen wiederholbar und reversibel sein.
- Alembic-Funktionen dürfen nur verwendet werden, wenn die installierte
  Alembic-Version sie tatsächlich bereitstellt.
- Indizes werden nicht über eine nicht vorhandene Hilfsoperation umbenannt.
  PostgreSQL verwendet dafür `ALTER INDEX`.
- Fremdschlüssel auf Tabellen anderer Metadaten müssen die tatsächliche
  SQLAlchemy-Spalte referenzieren, etwa `ForeignKey(Server.__table__.c.guild)`.
  Die für Alembic zusammengeführte Metadata ersetzt nicht die ORM-Metadata.

## Bekannte Fehlerquellen

- Eine Umbenennung von `account` in `account_name` kann versehentlich die
  neue Account-ID mit dem Accountnamen verwechseln.
- Bestehende ORM-Referenzen können weiter auf entfernte Attribute wie
  `game_account`, `display_name`, `member_id` oder `account_id` zeigen.
- Alte Repository-Migrationen dürfen nicht mit neuen Alembic-Migrationen
  vermischt werden.
- PostgreSQL-Indexnamen müssen nach einer Umbenennung geprüft werden.
- SQLite-Tests dürfen Legacy-Namen nicht als neue Sollstruktur voraussetzen.
- Fachpakete dürfen beim Import ihrer Deskriptoren keine Lifecycle-Klassen oder
  ORM-Modelle laden; Beiträge verwenden dafür lazy `module:attribute`-Referenzen.
- Legacy-Tabellennamen werden vom fachlichen Modulbeitrag geliefert. Die
  generische Datenbanklaufzeit enthält keine Hades-Star-Tabellennamen.
- Umbenennungen von `game_accounts`, Donation- und Registration-Tabellen müssen
  über eine neue Alembic-Revision erfolgen. Bestehende Revisionen werden nicht
  rückwirkend geändert.

## Validierung

Vor Abschluss prüfen:

- `hatch run alembic heads` zeigt genau einen Head.
- Die Datenbanktests bestehen für snake_case-Schemas.
- Die Hs-Metadata enthält `hs_accounts`, `hs_donation_*` und
  `hs_registration_*`, nicht mehr die alten unpräfigierten Namen.
- Die Alembic-Revision ist auf SQLite wiederholbar.
- PostgreSQL-Indexumbenennungen verwenden gültige SQL-Anweisungen.
- Keine Produktivquelle enthält noch erforderliche PascalCase-Bezüge.
- `hmwz.db.models` exportiert keine Fachmodelle.
- Repositories importieren ORM-Klassen direkt aus ihrem Modul.
- Deaktivierte Fachbeiträge erscheinen nicht in der aggregierten Metadata.
- ORM-Schreibzugriffe auf modulübergreifende Fremdschlüssel funktionieren und
  die Datenbank weist ungültige Referenzen weiterhin ab.

Fokussierter Lauf:

```powershell
hatch run pytest -o addopts='' -q test/test_database_contributions.py test/test_account_schema_startup.py test/test_hs_table_renames.py
```

## Offene Punkte

- Die aktuelle Account-ID wird in einem späteren Verifikationstask verwendet.
- Im aktuellen Checkout gibt es keine dedizierte Suite für frische und
  wiederholte Alembic-Upgrades oder PostgreSQL-Migrationen. Diese Prüfungen
  müssen separat erfolgen, bevor die Migrationsakzeptanz als vollständig
  verifiziert gilt.
