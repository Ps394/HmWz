# Arbeitsauftrag: HmWz-Client kompositorisch aufbauen

## Zweck

Der HmWz-Client nutzt die Erweiterungsverträge für Commands, Lifecycle,
API, Emojis, DB und Snapshots. Er kennt keine konkrete Hades-Star-Klasse.

## Voraussetzungen

- Tasks 00 bis 05 sind abgeschlossen.

## Auftrag

1. Feste Fachimports aus `Client.register_commands` entfernen.
2. Commands über aktivierte Descriptoren registrieren.
3. Modulinstanzen und Clientdienste über einen typisierten Anwendungskontext
   bereitstellen.
4. Den privaten Zugriff von `Module` auf `client._database` entfernen.
5. API, Emoji-Synchronisierung, Monitoring und weitere optionale Dienste nur
   nach erfolgreicher Konfiguration und Aktivierung starten.
6. HmWz-Kernmodule und Hades-Star-Erweiterung über denselben
   Kompositionsmechanismus laden.
7. Modulstatus, fehlende Abhängigkeiten und fehlgeschlagene Beiträge vor
   `on_ready` sichtbar protokollieren.
8. `register_commands`, Startup und Shutdown unabhängig von einer konkreten
   Erweiterung testen können.
9. Den Snapshot-Service über Modulbeiträge mit Processoren versorgen, statt
   HmWz-Festverdrahtungen zuzulassen.

## Typische Betroffene Pfade

- `src/hmwz/client/__init__.py`
- `src/hmwz/modules/**`
- `src/hmwz/__main__.py`
- `src/hmwz/client/snapshots/**`
- `src/hmwz/client/overview/**`
- neue Bootstrap-Komposition
- `test/test_module_manager.py`
- Client- und Snapshot-Tests

## Randbedingungen

- Der Clientcode darf keine `hs.*`, `RegistrationGroup`, `DonationGroup`,
  `QsGroup` oder `WzGroup` fest importieren.
- HmWz-Kernkomponenten dürfen über denselben Mechanismus geladen werden wie
  Erweiterungen.
- Ein Fehler beim Laden eines freiwilligen Beitrags darf nicht als
  erfolgreiche Teilinitialisierung erscheinen.
- Bestehende Guild-Events, Ressourcenverwaltung und Shutdown-Reihenfolge
  bleiben erhalten.

## Akzeptanzkriterien

- Ein HmWz-Client startet ohne Hades-Star-Erweiterung.
- Ein HmWz-Client startet mit nur einem Testdescriptor.
- Aktivierte Commands entsprechen exakt den Beiträgen.
- API, Emojis, DB-Beiträge und Snapshot-Processor werden aus Descriptoren
  geladen.
- HmWz-Coredateien besitzen keine konkreten `hs.*`-Imports.
- Bestehende Events erreichen weiter alle aktivierten Module.

## Validierung

- Module-Manager- und Client-Lifecycle-Tests.
- Snapshot-Infrastrukturtests.
- Minimalstart ohne Erweiterungen.
- Test mit deaktivierter API und deaktivierten Emoji-Packs.
