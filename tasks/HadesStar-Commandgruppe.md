# Arbeitsauftrag: Hades-Star-Commands unter `/hs` bündeln

## Zweck

Alle Slash-Commands der Hades-Star-Erweiterung sollen unter einer gemeinsamen
Top-Level-Gruppe erreichbar sein. Das macht die Zugehörigkeit zur Erweiterung
sichtbar und hält den globalen Command-Namensraum übersichtlich.

## Ausgangslage

- Der `hs`-Descriptor liegt in `src/hs/descriptor.py`.
- Er registriert die Gruppen `account`, `donation`, `qs`, `registration` und
  `wz` derzeit separat. Sie erscheinen deshalb als eigenständige
  Top-Level-Slash-Commands.
- HmWz setzt aktive Command-Beiträge in `hmwz.client.composition` zusammen und
  registriert sie im Client.
- Diese fünf Gruppen enthalten derzeit direkte Slash-Commands als Kinder.
  `setup` ist jeweils ein Slash-Command, keine verschachtelte Gruppe. Im
  aktuellen Hs-Command-Aufbau gibt es keine Untergruppen unter diesen Gruppen.

## Auftrag

1. Eine Top-Level-Gruppe mit dem Slash-Command-Namen `hs` erstellen und als
   einzigen Hs-Command-Beitrag im `hs`-Descriptor registrieren.
2. `account`, `donation`, `qs`, `registration` und `wz` als Untergruppen unter
   `/hs` verfügbar machen. Die Zuordnung soll bei der Hs-Erweiterung liegen.
   HmWz darf keine Hs-spezifischen Command-Namen oder Gruppen kennen.
3. Vor der Umsetzung alle vorhandenen Command-Pfade erfassen und gegen
   Discords Regeln für Gruppen und Untercommands validieren. Die bestehende
   Struktur benötigt nach Einfügen von `/hs` nur `/hs <gruppe> <command>`.
   Falls künftig oder durch die Implementierung tiefer verschachtelte Gruppen
   hinzukommen, müssen sie innerhalb der Discord-Grenzen bleiben. Vorhandene
   Command-Namen, Argumente, Berechtigungen, Checks, Autocomplete,
   Beschreibungen und Lokalisierungen soweit möglich erhalten.
4. Die bisherige Pfadänderung von eigenständigen Top-Level-Gruppen zu
   `/hs ...` dokumentieren. Eine unbemerkte doppelte Registrierung unter alten
   und neuen Pfaden ist zu vermeiden.
5. HmWz-Core-Commands bleiben unverändert auf Top-Level. Die Aktivierung von
   `hs` steuert weiterhin, ob die Gruppe `/hs` registriert wird.

## Akzeptanzkriterien

- `/hs` ist der einzige Top-Level-Slash-Command, den die Hs-Erweiterung
  beisteuert.
- Alle bisherigen Hs-Funktionen aus Account, Donation, QS, Registration und WZ
  sind unter `/hs` verfügbar.
- Kein resultierender Command-Pfad überschreitet Discords zulässige
  Gruppenverschachtelung. Alle finalen Pfade sind dokumentiert und durch Tests
  abgedeckt.
- Die bestehende Funktionalität, Argumente, Checks, Berechtigungen,
  Autocomplete und Lokalisierungen bleiben erhalten, soweit Discords
  Command-Struktur dies zulässt.
- Bei deaktiviertem `hs` wird kein `/hs`-Command registriert. Die HmWz-Core-
  Commands und Commands anderer Module bleiben davon unberührt.
- Es gibt keine doppelten Top-Level- oder Subcommand-Namen in der aktiven
  Command-Tree-Komposition.

## Validierung

- Tests prüfen den Command-Tree mit und ohne aktiviertes `hs`.
- Tests prüfen die vollständigen Command-Pfade aller bisherigen Hs-Funktionen
  und stellen sicher, dass kein Beitrag verloren geht oder doppelt registriert
  wird.
- Die resultierende Gruppe wird mit Discords Command-Modell validiert,
  einschließlich der erlaubten Gruppenverschachtelung.
- Relevante Command-, I18n- und Extension-Tests sowie Linter und Typprüfung
  ausführen.
- Die Dokumentation der verschobenen Slash-Command-Pfade aktualisieren.

## Bezug

Dieser Task ergänzt
[HadesStar-Erweiterung.md](HadesStar-Erweiterung.md). Er setzt deren Paket- und
Descriptor-Grenze voraus und ändert ausschließlich die Command-Komposition und
die daraus folgenden Slash-Command-Pfade.
