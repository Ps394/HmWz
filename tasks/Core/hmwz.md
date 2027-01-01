# Arbeitsauftrag: HmWz-Grundgerüst modularisieren

Bei der Bearbeitung ist `task-knowledge-management` anzuwenden. Das in diesem
Auftrag beschriebene Ziel wird nicht als ein einzelner, großer Refaktorierungs-
auftrag umgesetzt. Die eigenständigen Folgetasks stehen in diesem Ordner.

## Ziel

**HmWz ist das Botgrundgerüst.** Erweiterungen ergänzen HmWz mit weiteren
Funktionen. Die bestehende Erweiterung `hs` beziehungsweise die
Hades-Star-Erweiterung stellt ausschließlich spielspezifische Funktionen bereit.

Die zulässige Abhängigkeitsrichtung lautet:

```text
Hades-Star-Erweiterung -> HmWz-Grundgerüst
```

Das HmWz-Grundgerüst darf keine Hades-Star-Fachbegriffe oder Klassen aus `hs`
kennen. Eine Erweiterung darf HmWz-Dienste verwenden, aber HmWz importiert keine
konkrete Erweiterung innerhalb seiner Kernmechanismen.

## Erweiterungsprinzip

I18n dient als Vorbild:

- I18n stellt Loader, Registry und Translator bereit.
- Ein Modul oder eine Erweiterung liefert eigene Kataloge.
- HmWz aggregiert die aktivierten Beiträge.
- Doppelte Schlüssel oder widersprüchliche Beiträge werden abgewiesen.

Dasselbe Prinzip gilt künftig für:

- Konfiguration,
- API,
- Emojis und Assets,
- Datenbankmodelle und Migrationen,
- Commands,
- Snapshot-Processor.

HmWz enthält die technischen Mechanismen. Die Erweiterungen enthalten ihre
fachlichen Beiträge.

## Terminologie

- **HmWz-Grundgerüst:** Discord-Lifecycle, Modulverwaltung, I18n, technische
  API-, Emoji-, Snapshot-, UI- und DB-Infrastruktur.
- **HmWz-Funktion:** ein allgemeines Modul, das vollständig Teil von HmWz ist.
- **Hades-Star-Erweiterung:** das bestehende Paket `hs` mit Account-, WZ- und
  QS-Funktionen sowie weiteren spielspezifischen Beiträgen.
- **Erweiterungsbeitrag:** deklarative Fachkomponente, die über einen
  Erweiterungsvertrag in HmWz registriert wird.

Das Paket `hm_models` wird entfernt. Fachmodelle gehören in ihr Modul.

## Aufgabenplan

| Reihenfolge | Task | Abhängigkeit | Parallel möglich |
| --- | --- | --- | --- |
| 1 | [00-hmwz-extension-contract.md](00-hmwz-extension-contract.md) | Keine | Nein |
| 2 | [01-hmwz-configuration.md](01-hmwz-configuration.md) | Task 00 | Ja, mit Task 02 |
| 2 | [02-hmwz-i18n-contributions.md](02-hmwz-i18n-contributions.md) | Task 00 | Ja, mit Task 01 |
| 3 | [03-hmwz-api-contributions.md](03-hmwz-api-contributions.md) | Tasks 00 und 01 | Ja |
| 3 | [04-hmwz-emoji-contributions.md](04-hmwz-emoji-contributions.md) | Tasks 00 und 01 | Ja |
| 3 | [05-hmwz-database-contributions.md](05-hmwz-database-contributions.md) | Tasks 00 und 01 | Ja |
| 4 | [06-hmwz-client-composition.md](06-hmwz-client-composition.md) | Tasks 00 bis 05 | Nein |
| 5 | [07-hadesstar-extension.md](07-hadesstar-extension.md) | Tasks 00 bis 06 | Nein |
| 6 | [08-remove-hm-models.md](08-remove-hm-models.md) | Task 05 | Ja, nach Task 05 |
| 7 | [09-hmwz-architecture-validation.md](09-hmwz-architecture-validation.md) | Alle vorherigen Tasks | Nein |

## Kontrollierter Projektstatus

Stand: 2027-01-01. Der Status unterscheidet vorhandene Implementierung von
vollständig geprüften Akzeptanzkriterien.

| Task | Status | Kontrollbefund und offene Prüfung |
| --- | --- | --- |
| 00 | Umsetzung geprüft | Descriptor, Registry und Bootstrap sind vorhanden. Vertrags- und Architekturtests bestehen. |
| 01 | Umsetzung geprüft | Konfigurationsbeiträge sind vorhanden. Konfigurationstests bestehen. |
| 02 | Umsetzung geprüft | I18n-Beiträge sind vorhanden. I18n-Tests bestehen. |
| 03 | Umsetzung geprüft | API-Routerbeiträge sind vorhanden. API-Tests bestehen. |
| 04 | Umsetzung geprüft | Emoji-Beiträge sind vorhanden. Emoji-Tests bestehen. |
| 05 | Umsetzung vorhanden, Migrationstests offen | Datenbankbeiträge und ein Alembic-Head sind vorhanden. Frische und wiederholte SQLite-Upgrades sowie PostgreSQL-Migrationen wurden in dieser Kontrolle nicht geprüft. |
| 06 | Umsetzung geprüft | Die Clientkomposition ist descriptorbasiert. Die aktuelle Testsuite und Typprüfung bestehen. |
| 07 | Zielarchitektur umgesetzt, Paketprüfung offen | `hs` liegt als Top-Level-Paket unter `src/hs`. Tests decken die Legacy-Aktivierung und abgewiesene Teilkombinationen ab. Wheel-Build und Installation wurden nicht geprüft. Die ursprüngliche Pfadannahme in Task 07 ist durch [HadesStar-Erweiterung.md](../HadesStar-Erweiterung.md) weiterentwickelt worden. |
| 08 | Abgeschlossen | Das Kontrollergebnis und der fokussierte Architekturtest sind in [08-remove-hm-models.md](08-remove-hm-models.md) dokumentiert. |
| 09 | In Bearbeitung | Die Formatprüfung meldet 26 unformatierte Dateien. Frische und wiederholte SQLite-Upgrades, PostgreSQL-Migrationen und der installierte Wheel-Startweg sind noch offen. |

Letzte lokale Prüfungen:

- `hatch run pytest -o addopts='' -q`: 92 bestanden, 3 Warnungen.
- `hatch run lint`: bestanden.
- `hatch run typecheck`: bestanden.
- `hatch run format-check`: fehlgeschlagen, 26 Dateien würden formatiert.
- `hatch run alembic heads`: genau ein Head, `d2c4e7a9f1b3`.

Damit sind die Beitragsmechanismen und die Architekturtests im aktuellen
Checkout funktionsfähig. Der Gesamtauftrag bleibt bis zur Formatkorrektur und
den ausstehenden Datenbank- und Wheel-Prüfungen offen.

`08-remove-hm-models.md` ist bewusst klein. `hm_models` ist leer und darf
ersatzlos entfallen.

## Verbindliche Grenzen

- Es wird kein neues neutrales Paket `bot_core` eingeführt. HmWz selbst ist das
  Grundgerüst.
- `hs` bleibt zunächst der kanonische Python-Paketname für die
  Hades-Star-Erweiterung. Eine spätere öffentliche Umbenennung in `hadesstar`
  ist kein Bestandteil dieser Aufteilung.
- Der Client kennt die Erweiterungen nur über Verträge, Registries und
  Konfiguration, nicht über feste Imports von `hs.*`.
- Fachmodelle liegen im jeweiligen Modul. Zentrale `db.models`-Imports dürfen
  keine vollständige Fachmodellliste enthalten.
- HmWz- und Erweiterungskonfigurationen bleiben schema- und namensklar getrennt.
- Aktivierte Erweiterungen liefern Commands, I18n, API, Emojis, DB und
  Snapshots. Deaktivierte Erweiterungen dürfen keine Beiträge laden.

## Migrationsstrategie

Bestehende Produktionsmigrationen werden nicht rückwirkend umgeschrieben oder
gelöscht. Die Trennung der Migrationsbeiträge muss mit dem aktuellen
Alembic-Stand kompatibel bleiben.

Der erste Migrationsschritt darf eine gemeinsame Alembic-Revisionskette
beibehalten. Entscheidend ist, dass die aktive Anwendung ihre Modelle und
Migrationsquellen über Erweiterungsverträge erhält. Eine spätere Aufteilung
auf mehrere Revisionspfade erfordert einen eigenen, separaten Auftrag.

## Gemeinsame Regeln für alle Folgetasks

Jeder Agent:

- liest vor Änderungen den jeweiligen Task vollständig,
- berücksichtigt vorhandene, nicht von ihm verursachte Arbeitsbaumänderungen,
- darf keine gelöschten oder in Bearbeitung befindlichen Tests wiederherstellen
  oder überschreiben,
- vermeidet fachfremde Refaktorierungen,
- dokumentiert neue dauerhafte Erkenntnisse im passenden Projekt-Skill,
- führt die im Task genannten gezielten Tests aus,
- erhält beim Taskübergang die öffentliche Funktionalität; notwendige
  temporäre Kompatibilitätsadapter werden mit ihrer Entfernung im Folgetask
  dokumentiert,
- meldet nicht ausgeführte Prüfungen ausdrücklich.

## Gesamterfolg

Die Aufteilung ist erfolgreich, wenn HmWz mit keiner aktivierten Erweiterung
startet, die Kernmechanismen keine `hs.*`-Imports enthalten und die
Hades-Star-Funktionen nach Aktivierung von `hs` unverändert verfügbar sind.
