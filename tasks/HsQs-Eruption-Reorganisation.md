# Arbeitsauftrag: QS als Eruption-Bereich strukturieren

Bei der Bearbeitung ist der Skill `task-knowledge-management` anzuwenden.
Vor Änderungen sind das vorhandene Projektwissen und die aktiven
Architekturregeln zu berücksichtigen.

## Zweck

Das bestehende QS-Modul bildet fachlich die Ereignisverwaltung für Eruptionen
ab. Diese bestehende Verantwortung soll explizit als `eruption`-Bereich
innerhalb von `qs` sichtbar werden. Damit können die Rush-Spende und die
Eruption gemeinsam unter QS entwickelt werden, ohne ihre Fachlogik zu
vermischen.

## Ausgangslage

- Die bestehende Implementierung liegt unter `src/hs/qs`.
- `QsModule` verwaltet Phasen, Meldungen, Benachrichtigungen, Signups,
  Boosts, Übersichten und Eruptionen.
- Die QS-Commands liegen direkt unter `src/hs/qs/commands`.
- Die aktuelle QS-Publication und Konfiguration beziehen sich auf die
  Eruption, obwohl diese Grenze im Paketaufbau nicht ausdrücklich benannt ist.
- Rush- und Credit-Spenden liegen derzeit gemeinsam unter
  `src/hs/donation`.

## Zielstruktur

`qs` bleibt das übergeordnete Hades-Star-Submodul. Seine Command-Quellen
werden nach Verantwortung getrennt:

```text
src/hs/qs/
  commands/
    donation/
    eruption/
```

Die bestehende QS-Funktionalität wird dabei dem Bereich `eruption` zugeordnet.
`qs/commands/__init__.py` setzt die sichtbare QS-Command-Gruppe aus den
beiden Bereichen zusammen. Der konkrete Discord-Command-Tree wird in diesem
Task nicht künstlich vertieft. Discord erlaubt unter `/hs` nur die heute
verwendete Gruppentiefe. Bevor Pfade geändert werden, ist die gültige
Verschachtelung zu prüfen.

## Auftrag

1. Die aktuellen QS-Commands in den Ordner `commands/eruption` überführen.
   Bestehende Command-Namen, Argumente, Berechtigungen, Checks und
   Lokalisierungen soweit möglich erhalten.
2. Den vorhandenen QS-Code und seine öffentlichen Dienste eindeutig als
   Eruption-Funktion kennzeichnen. Fachliche Bezeichnungen nur dort ändern,
   wo die Bedeutung dadurch klarer wird.
3. Den Bereich `commands/donation` als leeren, explizit dokumentierten
   Integrationspunkt für den Folgetask
   [HsQs-RushDonation.md](HsQs-RushDonation.md) anlegen.
4. `QsGroup` als einzige Kompositionsstelle für Eruption- und spätere
   Donation-Commands verwenden. Commands dürfen sich nicht beim Import
   nebenläufig registrieren.
5. Bestehende QS-Module, Repositories, Publikationen, APIs, Snapshots und
   Tests nicht funktional verändern. Datenbanken und Tabellen gehören nicht
   allein durch die Ordnerumstellung zu einer Migration.
6. Imports, Tests und Dokumentation an die neuen Pfade anpassen. Die aktuelle
   `/hs qs ...`-Nutzung bleibt erhalten, sofern die Discord-Validierung keine
   notwendige Anpassung zeigt.

## Akzeptanzkriterien

- Die bestehende Eruption-Funktion liegt organisatorisch unter dem
  QS-Eruption-Bereich.
- `src/hs/qs/commands/eruption` und `src/hs/qs/commands/donation` sind als
  getrennte Command-Bereiche vorhanden.
- Alle bisherigen QS-Eruption-Commands funktionieren weiterhin.
- Es gibt keine doppelte Command-Registrierung.
- QS-Daten, Übersichten, Phasen, Signups, Boosts und Benachrichtigungen
  bleiben unverändert funktionsfähig.
- Die Reorganisation führt keine unnötige Alembic-Migration ein.

## Validierung

- QS-Command-Tree und vollständige Command-Pfade testen.
- Bestehende QS-, Snapshot-, API-, I18n- und Architekturtests ausführen.
- Ruff, relevante Typprüfung und Modulimporttests ausführen.
- Prüfen, dass nach aktivierter oder deaktivierter `hs`-Erweiterung keine
  doppelten oder verlorenen QS-Commands entstehen.

## Bezug

Dieser Task ist die Voraussetzung für
[HsQs-RushDonation.md](HsQs-RushDonation.md). Die Rush-Logik wird in diesem
ersten Schritt noch nicht verschoben.
