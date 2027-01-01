---
name: hmwz-qs-overview
description: Regeln für die QS-Übersicht zerstörter Basen im HmDcBot, insbesondere Phasengruppierung, FIFO-Sortierung und Discord-Embed-Grenzen.
---

# HmWz QS-Übersicht

## Zweck

Bei Änderungen an der Hauptübersicht der zerstörten QS-Basen die bestehende
Darstellung, Nummerierung und Seitentrennung konsistent halten.

## Kontext

- Die Embed-Erzeugung liegt in `src/hs/qs/overview.py`.
- Übersetzungen für Einträge und Überschriften liegen in
  `src/hs/qs/i18n/runtime/de.json` und `src/hs/qs/i18n/runtime/en.json`.
- Eine Meldung enthält die Phase in `BaseReport.phase_index` und den
  FIFO-Zeitpunkt in `BaseReport.created_at`.

## Vorgehensweise

1. Meldungen nach `phase_index` aufsteigend sortieren.
2. Innerhalb einer Phase nach `created_at` aufsteigend sortieren.
3. Jede vorhandene Phase mit einer Überschrift vor ihrer ersten Meldung
   darstellen.
4. Die Nummerierung über alle Phasen und Seiten hinweg fortlaufend vergeben.
5. Die Überschrift der Phase nach einem Seitenumbruch erneut ausgeben.

## Technische Regeln

- Den bestehenden Titel `qs.event.bases_title` nicht ändern.
- Die Phase nicht zusätzlich an jede Account-Zeile anhängen.
- Keine Discord-Limits überschreiten. Die Basenübersicht begrenzt derzeit die
  Beschreibung jedes Embeds auf 3000 Zeichen.
- Sortier- und Anzeigeentscheidungen in der Embed-Erzeugung halten. Der
  Repository-Vertrag muss dafür nicht verändert werden.
- Leere Phasen nicht in die Basenübersicht aufnehmen.

## Bekannte Fehlerquellen

- Eine vorherige Eingabereihenfolge darf nicht als Sortierung vorausgesetzt
  werden. Das Repository kann Datensätze bereits für andere Anwendungsfälle
  anders aufbereiten.
- Eine Phasenüberschrift darf an einem Seitenanfang nicht fehlen.
- Beim Testen der Nummerierung dürfen Phasenüberschriften nicht als Einträge
  gezählt werden.

## Validierung

Im aktuellen Checkout gibt es keine dedizierte QS-Übersichtstestsuite.
Verhaltensänderungen an Sortierung oder Seitenteilung benötigen fokussierte
Tests für:

- aufsteigende Phasenfolge
- FIFO-Reihenfolge innerhalb einer Phase
- fortlaufende Nummerierung
- unveränderten Übersichtstitel
- fehlende Phasenangabe an einzelnen Account-Zeilen
- Phasenüberschrift nach einem Seitenumbruch
- Discord-Längenlimits

Der bestehende Architekturtest prüft Paketgrenzen und aktive Beiträge, nicht
die Sortierung oder Darstellung der QS-Übersicht:

```powershell
hatch run pytest -o addopts='' -q test/test_hmwz_architecture.py
```

## Offene Punkte

- Fokussierte Verhaltenstests für die QS-Basenübersicht fehlen im aktuellen
  Checkout.
