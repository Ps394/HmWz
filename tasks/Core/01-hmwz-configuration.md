# Arbeitsauftrag: HmWz- und Erweiterungskonfiguration trennen

## Zweck

HmWz besitzt eine eigene Kernkonfiguration. Erweiterungen bringen ihre
Defaults, Schlüssel, Validierung und Fachkonfiguration selbst mit.

## Voraussetzungen

- Task 00 ist abgeschlossen.
- Der Erweiterungsvertrag kann Konfigurationsbeiträge aufnehmen.

## Auftrag

1. Die aktuelle Konfiguration in HmWz-Kern und Erweiterungsbeiträge aufteilen.
2. HmWz verwaltet ausschließlich Grundkonfiguration, darunter:
   - Discord-Botstart,
   - Datenbank- und Laufzeitverbindung,
   - Monitoring,
   - optionale Infrastruktur wie API,
   - aktivierte Erweiterungen.
3. `hs`, `qs`, `wz` und andere spielspezifische Defaults aus
   `src/hmwz/configuration.py` entfernen.
4. Den Konfigurationsbeitrag des aktiven Moduls über seinen Descriptor laden.
5. Erweiterungskonfigurationen unter einem eindeutigen Namespace halten.
6. Ein gemeinsames Schema- und Validierungsmodell definieren, ohne Fachfelder im
   HmWz-Kern zu kennen.
7. Eine Übergangskompatibilität für bestehende `configuration.json`-Dateien
   vorsehen. Veraltete Schlüssel dürfen gelesen, müssen aber dem entsprechenden
   Erweiterungsnamespace zugeordnet werden.
8. Umgebungsvariablen für neue HmWz-Funktionen neutral benennen. Bestehende
   HMWZ-Namen bleiben kompatibel.
9. Dokumentieren, dass `WZ_BOT_TOKEN` als Legacy-Kompatibilität behandelt wird,
   sofern weiterhin unterstützt.

## Typische Betroffene Pfade

- `src/hmwz/configuration.py`
- neue HmWz-Konfigurationsverträge
- `configuration.json`
- Tests der Konfiguration
- Installations- und Servicekonfiguration

## Randbedingungen

- HmWz-Defaults dürfen keine Hades-Star-Semantik enthalten.
- Eine Erweiterung darf Kernfelder nicht stillschweigend überschreiben.
- Fehlende oder fehlerhafte Erweiterungskonfiguration muss als verständlicher
  Startfehler behandelt werden.
- Bestehende Produktionskonfigurationen dürfen nicht abrupt unbrauchbar werden.
- Konfiguration darf keine Erweiterung nur über Python-Import erkennen.

## Akzeptanzkriterien

- `configuration.py` enthält keine `hs.qs`-, `hs.wz`- oder QS-Fachdefaults.
- HmWz startet mit leerer Erweiterungsliste.
- Aktivierte Erweiterungen können Defaults und Validierung registrieren.
- Die aufgelöste Runtime-Konfiguration besitzt getrennte HmWz- und
  Erweiterungsnamespaces.
- Doppelte oder unbekannte Erweiterungsfelder werden kontrolliert gemeldet.
- Legacy-Konfiguration wird durch Tests abgedeckt.

## Validierung

- Konfigurationstests für HmWz allein, eine Test-Erweiterung und Legacy-HS-Werte.
- Starttest ohne aktivierte Erweiterung.
- Prüfung aller Installationsskripte auf fälschlich erwartete Fachkonfiguration.

## Nicht Bestandteil

Die detaillierte Verlagerung der Hades-Star-Werte erfolgt mit Task 07. Die
Clientkomposition liest die fertige Konfiguration erst in Task 06.
