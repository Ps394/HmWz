# Arbeitsauftrag: Gemeinsames Donation-Modul ablösen

Bei der Bearbeitung ist der Skill `task-knowledge-management` anzuwenden.
Vor Änderungen sind das vorhandene Projektwissen und die aktiven
Architekturregeln zu berücksichtigen.

## Zweck

Nach der fachlichen Trennung von Rush und Credit besitzt Hades Star kein
gemeinsames Donation-Modul mehr. QS verwaltet Rush, FS verwaltet Credit.
Veraltete Verträge, Commands, Datenmodelle, Beiträge und Imports werden
vollständig entfernt.

## Voraussetzungen

Dieser Task darf erst beginnen, wenn beide Folgetasks abgeschlossen sind:

- [HsQs-RushDonation.md](HsQs-RushDonation.md)
- [HsFs-CreditDonation.md](HsFs-CreditDonation.md)

Die QS-Eruption-Reorganisation aus
[HsQs-Eruption-Reorganisation.md](HsQs-Eruption-Reorganisation.md) muss
ebenfalls abgeschlossen sein.

## Ausgangslage

- `hs.donation` besitzt derzeit den gemeinsamen `DonationModule`.
- Die `/hs donation ...`-Commands registrieren Setup, Removal, Reset und
  Snapshot für Credit und Rush.
- Der Hs-Descriptor enthält `donation_types`, Donation-I18n,
  Donation-Emojis und eine gemeinsame Datenbankmetadatenbasis.
- `hs.donation` koppelt Credit- und Rush-spezifische Pfade über gemeinsame
  Views, Confirmation-Logik und Persistenz.

## Auftrag

1. `DonationModule` aus `HadesStarModule.submodules` entfernen.
2. Die gemeinsame Donation-Command-Gruppe aus `src/hs/commands.py` und aus
   der sichtbaren `/hs`-Command-Hierarchie entfernen.
3. QS und FS als alleinige Besitzer ihrer jeweiligen Commands, Konfiguration,
   Daten, Snapshots, Emojis und Übersetzungen registrieren.
4. `donation_types` und andere verbleibende Donation-Beiträge aus dem
   Hs-Descriptor entfernen oder den nun zuständigen QS-/FS-Beitrag ersetzen.
5. Produktive Imports von `hs.donation` vollständig entfernen. Gemeinsame
   Logik in den fachlich zuständigen Modulen halten oder über einen neutralen
   Infrastrukturvertrag von HmWz bereitstellen, nicht als neues generisches
   Donation-Fachmodul.
6. Gemeinsame Tabellen und verbliebene Nachrichtenreferenzen nach QS und FS
   migrieren. Alle Datensätze müssen vor dem Entfernen der alten Modelle
   eindeutig zugeordnet sein.
7. Alte Persistenzmodelle, Repositories, I18n-Kataloge, Views und Commands
   entfernen, sobald die Migrationsrevision aktiv verwendet und durch Tests
   abgedeckt ist. Historische Alembic-Revisionen bleiben als notwendiger
   Teil der Migrationskette erhalten.
8. Dokumentation, Command-Übersichten, Konfigurationsreferenzen und Tests an
   die neuen Pfade `/hs qs ...` und `/hs fs ...` anpassen. Alte Commands
   dürfen nicht unbemerkt parallel registriert bleiben.
9. Die Command- und Modulauflösung der Hs-Erweiterung so testen, dass genau
   QS, FS und die übrigen Hs-Submodule aktiv sind. Deaktiviertes `hs` darf
   keine ihrer Fachbeiträge laden.

## Migration

- Vor der Destruktionsphase Datentyp, Anzahl und Zuordnung aller alten
  Donation-Datensätze protokollieren.
- Die Migration muss unbekannte oder inkonsistente Donation-Typen
  verständlich ablehnen. Sie darf keinen unbekannten Datensatz still löschen.
- Die reversiblen Schritte müssen die Daten aus QS und FS in den vorherigen
  gemeinsamen Zustand zurückführen können, sofern keine neuen, typfremden
  Datensätze existieren.
- Alle betroffenen Tabellen-, Index- und Spaltennamen folgen `snake_case`
  und tragen das zuständige `hs_qs_`- beziehungsweise `hs_fs_`-Präfix.
- Migrationen dürfen bestehende Revisionen nicht nachträglich verändern.

## Akzeptanzkriterien

- Es gibt kein produktives `hs.donation`-Paket mehr.
- Rush und Credit sind weder im gleichen Modul noch im gleichen
  Command-Bereich zusammengefasst.
- `/hs qs ...` verwaltet Eruption und Rush.
- `/hs fs ...` verwaltet Credit-Spenden.
- Der Hs-Descriptor referenziert keine alten Donation-Beiträge.
- Alle ehemaligen Donation-Daten sind den zuständigen Modulen ohne Verlust
  zugeordnet.
- Keine verwaisten alten Tabellen- oder I18n-Schlüssel werden von aktiver
  Laufzeitlogik verwendet.
- Bei deaktiviertem `hs` werden keine QS-, FS- oder alten Donation-Beiträge
  geladen.

## Validierung

- Architekturtests auf verbotene `hs.donation`-Imports und auf die
  aktivierten Beiträge erweitern.
- Vollständigen Command-Tree mit und ohne `hs` prüfen.
- Database-, I18n-, Emoji-, Snapshot- und Lifecycle-Tests ausführen.
- Upgrade, Wiederholungsprüfung, Downgrade und erneuten Upgrade mit alten
  Credit-, Rush- und gemischten Donation-Daten auf SQLite testen.
- Den entsprechenden PostgreSQL-Migrationspfad in einer sauberen und einer
  bestehenden Datenbank prüfen.
- `hatch run alembic heads`, relevante Pytest-Suites, Ruff und Typprüfung
  ausführen.

## Bezug

Dieser Task ist der abschließende Ablöseschritt. Die funktionalen
Implementierungen und Migrationen werden in den beiden vorher genannten
Teilaufträgen vorbereitet.

## Umsetzungsstand

- `DonationModule` und die `/hs donation`-Gruppe sind entfernt.
- Rush gehört zu `QsModule`; Credit gehört zu `FsModule`.
- Der Descriptor besitzt nur QS- und FS-Commands, I18n-, Emoji- und
  Datenbankbeiträge. `hs.donation` ist kein Produktivpaket mehr.
- `g4c9d2e6f7a8` entfernt die gemeinsamen Tabellen erst nach erfolgreicher
  Zuordnung und kann QS/FS beim Downgrade wieder zusammenführen.
