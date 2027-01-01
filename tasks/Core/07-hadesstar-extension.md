# Arbeitsauftrag: Hades-Star-Funktionen als `hs`-Erweiterung abschließen

> Weiterentwicklung: [HadesStar-Erweiterung.md](../HadesStar-Erweiterung.md)
> ordnet Registration und Donation vollständig `hs` zu und beschreibt eine
> eigenständige Paketgrenze. Diese Ziele ersetzen die abweichenden Festlegungen
> dieses ursprünglichen Auftrags.

## Zweck

Alle spielspezifischen Funktionen werden als Hades-Star-Erweiterung unter
`src/hmwz/modules/hs` geführt. HmWz stellt dafür lediglich die
Erweiterungsmechanismen bereit.

## Voraussetzungen

- Tasks 00 bis 06 sind abgeschlossen.
- HmWz kann Beiträge ohne feste Erweiterungsimporte laden.

## Auftrag

1. Einen Descriptor für die Erweiterung `hs` erstellen.
2. `account`, `qs` und `wz` als Beiträge beziehungsweise Submodule dieser
   Erweiterung deklarieren.
3. Die Hades-Star-Konfiguration aus der HmWz-Konfiguration in `hs` verschieben.
4. Die vorbereiteten Hades-Star-Übersetzungen über den `hs`-Descriptor
   registrieren.
5. Die vorbereiteten QS-API-Router über den `hs`-Descriptor registrieren.
6. Die vorbereiteten QS-, WZ- und Account-Datenbankbeiträge über den
   `hs`-Descriptor registrieren.
7. Die vorbereiteten QS-, Account- und WZ-Emoji-Packs über den
   `hs`-Descriptor registrieren.
8. Hades-Star-Snapshot-Processor durch die Erweiterung registrieren.
9. Die direkte Abhängigkeit des allgemeinen Registrierungsmoduls auf
   `hs.account` durch einen HmWz-`AccountProvider`-Vertrag ersetzen.
10. `hs` stellt den Account-Provider bei Aktivierung bereit. Ohne `hs` muss
    das Registrierungsmodul die Abhängigkeit kontrolliert erkennen.
11. Hades-Star-spezifische Credit-, Crystal- und Rush-Logik als fachliche
    Beitragsdefinitionen modellieren. Eine allgemein nutzbare
    Donation-Infrastruktur darf in HmWz verbleiben.
12. Bestehende Command-Namen, Slash-Command-Gruppen und Benutzeroberflächen
    nach außen kompatibel halten.

## Typische Betroffene Pfade

- `src/hmwz/modules/hs/**`
- `src/hmwz/modules/registration/**`
- `src/hmwz/modules/donation/**`
- `src/hmwz/api/**`
- `src/hmwz/emojis/**`
- `src/hmwz/db/models/**`
- `configuration.json`
- relevante I18n-Kataloge
- QS-, WZ-, Account-, Registrierungs- und Donation-Tests

## Randbedingungen

- `hs` darf HmWz-Verträge importieren.
- HmWz darf keine `hs.*`-Module importieren.
- Direkte Abhängigkeiten zwischen HmWz-Modulen und `hs`-Implementierungen sind
  über Capability-Protokolle zu ersetzen.
- Bestehende Daten und Discord-Command-Namen bleiben kompatibel.
- Das interne Paket darf zunächst `hs` heißen. Eine Umbenennung in `hadesstar`
  ist kein Bestandteil dieses Tasks.

## Akzeptanzkriterien

- Hades-Star-Funktionen sind über genau einen aktivierbaren Descriptor
  erreichbar.
- Deaktiviertes `hs` lädt keine QS-, WZ-, Account-, Emoji-, API- oder
  I18n-Beiträge.
- Aktiviertes `hs` stellt alle bestehenden Funktionen wieder bereit.
- HmWz-Coredateien importieren keine `hs.*`-Implementierung.
- Registrierungen erhalten Accounts nur über einen Capability-Vertrag.
- Spenden bleiben als generische Infrastruktur nutzbar; Hades-Star-spezifische
  Währungen werden als Beitrag geliefert.

## Validierung

- Alle Account-, QS-, WZ-, Registrierungs- und Donation-Tests.
- Start mit deaktivierter Erweiterung `hs`.
- Start mit aktivierter Erweiterung `hs`.
- API-, Emoji-, I18n- und DB-Prüfungen mit und ohne `hs`.
- Prüfung auf verbleibende direkte `hs.*`-Imports außerhalb des Erweiterungs-
  pakets.
