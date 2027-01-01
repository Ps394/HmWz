# Arbeitsauftrag: HmWz-Datenbank um Modulbeiträge erweitern

## Zweck

HmWz stellt Engine, Sessions, Basismodelle, Migrationstechnik und gemeinsame
Discord-Persistenz bereit. Fachmodelle, Repositories und Migrationsbeiträge
liegen in den Modulen.

## Voraussetzungen

- Tasks 00 und 01 sind abgeschlossen.
- Bestehender Alembic-Stand und Produktionskompatibilität sind gesichert.

## Auftrag

1. Einen `DatabaseContribution`-Vertrag definieren.
2. Der Beitrag registriert:
   - SQLAlchemy-Modelle,
   - Metadaten,
   - Modul-Migrationsquellen,
   - erforderliche andere Module,
   - optionale Schema-Vorausprüfungen.
3. `db/models/core.py` auf HmWz-eigene gemeinsame Modelle begrenzen oder
   ebenfalls in klar benannte Modulpakete aufteilen.
4. `db/models/__init__.py` darf keine statische Liste aller Fachmodelle exportieren.
5. `alembic/env.py` muss aktive Modulmetadata statt fest importierter
   Erweiterungsmodelle zusammenführen.
6. Bestehende Migrationen unverändert erhalten. Neue Modelle müssen vom
   bisherigen Tabellennamen und Schema kompatibel bleiben.
7. QS-, WZ-, Account-, Donation- und Registrierungsmodelle ihrem jeweiligen
   Modul zuordnen.
8. Repositories importieren Modelle direkt aus ihrem Modul.
9. Legacy-Erkennung und Migrationstechniken von Hades-Star-Tabellennamen
   trennen. Fachspezifische Legacy-Migrationen werden durch den jeweiligen
   Beitrag bereitgestellt.
10. HmWz behält eine Engine und Session-Factory. Module erhalten keine eigene
    Datenbankinstanz.

## Migrationsvorgabe

Für den ersten Umstieg darf die Anwendung weiterhin eine gemeinsame
Alembic-Revisionskette verwenden. Die Modelle und Migrationsquellen müssen
jedoch über Descriptoren registrierbar sein.

Historische Revisionen dürfen nicht gelöscht oder auf die neue Verzeichnis-
struktur umgeschrieben werden, wenn dadurch die Upgrade-Kompatibilität verloren
geht.

## Typische Betroffene Pfade

- `src/hmwz/db/**`
- `alembic/env.py`
- `alembic/versions/**`
- Repositories in `src/hmwz/client/**` und `src/hmwz/modules/**`
- `test/test_database_schema.py`
- `test/test_repositories.py`
- `test/test_postgres_db.py`

## Randbedingungen

- Keine Änderung an vorhandenen Tabellennamen ohne separaten
  Datenbank-Migrationsauftrag.
- Keine Schleifen- oder Wildcardimporte von Modellen im Core.
- Keine Fremdschlüssel oder Modelle werden bei deaktivierter Erweiterung
  fälschlich erzeugt.
- SQLite und PostgreSQL bleiben unterstützt.
- Bestehende Daten müssen in der bisherigen Datenbank unverändert nutzbar
  bleiben.

## Akzeptanzkriterien

- HmWz-Metadaten enthalten nur HmWz-eigene Tabellen.
- Module können Modelle und Migrationsquellen über den Descriptor beitragen.
- Hades-Star-Modelle werden nicht automatisch durch Import von `hmwz.db.models`
  geladen.
- Eine frische Datenbank mit HmWz allein wird erfolgreich migriert.
- Eine frische Datenbank mit aktiver `hs`-Erweiterung enthält die bisherigen
  Fachtabellen.
- Bestehende Datenbanken upgraden ohne Datenverlust.
- `hatch run alembic heads` zeigt den dokumentierten Migrationsstand.

## Validierung

- Fokussierte Datenbanktests.
- `hatch run alembic heads`.
- Frisches SQLite-Upgrade.
- Wiederholbarer SQLite-Upgrade.
- Bestehende PostgreSQL-Tests.
- Architekturtest: `hmwz.db` importiert keine `hs`-Pakete.

## Nicht Bestandteil

Die finale Weitergabe des Datenbankkontexts an Modulinstanzen erfolgt in
Task 06.
