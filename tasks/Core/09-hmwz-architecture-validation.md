# Arbeitsauftrag: HmWz-Erweiterungsarchitektur validieren

## Zweck

Die abgeschlossenen Teilaufgaben werden als Gesamtsystem geprüft. Das Ergebnis
muss beweisen, dass HmWz das Grundgerüst ist und `hs` eine echte Erweiterung.

## Voraussetzungen

- Tasks 00 bis 08 sind abgeschlossen.
- Vorhandene funktionale Tests sind unverändert oder bewusst aktualisiert.

## Auftrag

1. Architekturtests einführen, die Importgrenzen automatisch prüfen.
2. Sicherstellen, dass HmWz-Infrastruktur keine konkreten `hs`-Importe besitzt.
3. Einen Starttest ohne aktivierte Erweiterung erstellen.
4. Einen Starttest mit nur einem künstlichen Testmodul erstellen.
5. Einen Starttest mit aktivierter `hs`-Erweiterung erstellen.
6. Beiträge für I18n, API, Emojis, DB, Commands, Konfiguration und Snapshots
   jeweils mit deaktiviertem und aktiviertem Modul prüfen.
7. Kollisionen von Modulschlüsseln, API-Prefixen, I18n-Schlüsseln und
   Emoji-Namen testen.
8. Frische und bestehende SQLite- sowie PostgreSQL-Migrationen validieren.
9. Verifizieren, dass `hm_models` entfernt ist.
10. Dokumentation und Projekt-Skills an die endgültige Architektur anpassen.

## Verbote für die Architektur

Folgende Fälle müssen durch Tests fehlschlagen:

- `hmwz.client` importiert `hs.*`.
- `hmwz.api` importiert QS- oder andere Fachklassen.
- `hmwz.db` importiert Fachmodelle aus Modulen.
- `hmwz.emojis` enthält QS-, Credit- oder Crystal-Definitionen.
- I18n registriert Modulkataloge beim reinen Paketimport.
- Ein deaktiviertes Modul wird dennoch durch Migration, API, Command oder Asset
  geladen.

## Akzeptanzkriterien

- HmWz ist mit leerer Erweiterungsliste startfähig.
- `hs` ist über den HmWz-Erweiterungsvertrag aktivierbar.
- API, DB, Emojis und I18n folgen demselben Beitragsprinzip.
- Konfiguration von HmWz und `hs` ist getrennt.
- Fachmodelle liegen bei ihren Modulen.
- Bestehende Nutzerfunktionen bleiben unter den bisherigen Command-Namen
  verfügbar.
- Bestehende Datenbanken können ohne Datenverlust migriert werden.
- Dokumentierte Importregeln werden automatisiert geprüft.

## Validierung

- Vollständige relevante pytest-Suite.
- `hatch run lint`.
- `hatch run typecheck`.
- `hatch run format-check`.
- `hatch run alembic heads`.
- SQLite-Frischinstallation und wiederholtes Upgrade.
- PostgreSQL-Migrationssuite, soweit im Projektumfeld verfügbar.
- Architekturtests für die verbotenen Imports.

## Abschlussdokumentation

Dokumentieren:

- die endgültige Erweiterungs-API,
- die Aktivierung und Deaktivierung von `hs`,
- die Verteilung von Konfiguration, API, Emojis, DB und I18n,
- die Migrationsstrategie,
- bekannte verbleibende Einschränkungen,
- nicht durchgeführte Prüfungen.
