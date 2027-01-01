# Arbeitsauftrag: Rush-Spenden in QS integrieren

Bei der Bearbeitung ist der Skill `task-knowledge-management` anzuwenden.
Vor Änderungen sind das vorhandene Projektwissen und die aktiven
Architekturregeln zu berücksichtigen.

## Zweck

Die Rush-Spende gehört fachlich zu QS, weil sie unmittelbar mit dem Verlauf
der Eruption und dem Zeitfortschritt zusammenhängt. Sie wird aus dem
generischen Donation-Modul gelöst und als QS-Domain unter `qs/donation`
integriert.

## Voraussetzung

[HsQs-Eruption-Reorganisation.md](HsQs-Eruption-Reorganisation.md) muss
abgeschlossen sein. Die bestehenden QS-Commands müssen bereits den
`eruption`-Bereich bilden.

## Ausgangslage

- Rush-spezifische Preisberechnung, Setup, Validierung, Views und
  Dienstlogik liegen unter `src/hs/donation/type/rush`.
- Gemeinsame Donation-Komponenten verbinden Rush- und Credit-Spenden.
- Rush-Zeitfenster und Zielwerte liegen derzeit in Donation-Konfigurationen.
- QS besitzt bereits Eruptionsstart und Phaseninformation als eigenständige
  Zustände.
- Das bestehende Donation-Setup wählt Rush oder Credit als Typ. Diese
  gemeinsame Typauswahl wird nach der Trennung nicht mehr benötigt.

## Zielarchitektur

- QS besitzt eine eigene Donation-Funktion für Rush.
- Rush-spezifische Commands liegen unter `src/hs/qs/commands/donation`.
- Der Eruption-Code bleibt fachlich von Donation-Code getrennt, auch wenn
  beide Funktionen über QS zusammengesetzt werden.
- Preisberechnung und Zeitfortschritt dürfen nicht in zwei Modulen
  gegeneinanderlaufende Zustände erzeugen.
- Rush-Konfiguration und Eruption-Konfiguration haben einen gemeinsamen
  Einstieg und ein zusammengeführtes Konfigurationspanel.

## Auftrag

1. Rush-spezifische Models, Repositories, Services, Views, Preisberechnung,
   Validierung, Overview-Logik und Commands aus `hs.donation.type.rush` nach
   QS übertragen.
2. Die Rush-Domain unter `src/hs/qs` so strukturieren, dass sie von der
   Eruption implementiert werden kann, ohne QS und das allgemeine
   HmWz-Grundgerüst mit Credit-Logik zu koppeln.
3. Rush-Commands im Bereich `qs/commands/donation` ablegen und durch
   `QsGroup` zusammen mit den Eruption-Commands registrieren.
4. Die QS-Konfiguration zu einem gemeinsamen Panel für Eruption und
   Rush-Spende umbauen. Das Panel ist der einzige administrative Einstieg
   für beide zusammenhängenden Bereiche.
5. Beim gemeinsamen Panel eine bearbeitbare Eruption-Konfiguration und eine
   bearbeitbare Rush-Konfiguration vorsehen. Die Detailausgestaltung der
   Komponenten, Auswahlfelder und Zustandsübergänge bleibt einem späteren
   UI-Task vorbehalten.
6. Zeitliche Werte, Preisstände und Zyklen so anbinden, dass Eruption und
   Rush dieselbe fachliche Zeitbasis verwenden. Es darf keine zweite,
   unbemerkte Quelle für Start, Ziel oder bereits beschleunigte Zeit entstehen.
7. Gemeinsam genutzte Buttons, Übersichten und Bestätigungen an QS
   übertragen. Vorhandene Rush-Texte nach `qs.*` und die Command-Texte nach
   dem QS-Präfix umstellen. Deutsche und englische Kataloge vollständig
   parallel halten.
8. Rush-Daten aus dem gemeinsamen Donation-Speicher in QS-eigene,
   `hs_qs_*`-benannte Strukturen überführen. Die konkrete Tabellenteilung muss
   im Migrationsentwurf eindeutig dokumentiert werden. Bestehende Rush-
   Historien, Konfigurationen und Nachrichtenreferenzen dürfen nicht verloren
   gehen.
9. Das bestehende Verhalten von Rush-Spenden, Preisangeboten,
   Bestätigungen, Ranking, Export, Reset und Cycle-Wechsel erhalten. Nur
   fachlicher Owner, Paketpfade und der Konfigurationseinstieg ändern sich.

## Migration

- Die Datenmigration erfolgt über eine neue, reversible Alembic-Revision.
- Auswahl und Zuordnung bestehender Datensätze richten sich nach dem
  persistierten Donation-Typ für Rush, nicht nach Anzeigenamen oder
  Translationstexten.
- PostgreSQL und SQLite sind zu berücksichtigen. Die Migration darf weder bei
  leerer noch bei gemischter Credit- und Rush-Historie Daten still
  verwerfen.
- Bis [HsDonation-Ablösen.md](HsDonation-Ablösen.md) abgeschlossen ist, darf
  die gemeinsame Ablösungsgrenze zeitlich weiter existieren. Danach muss kein
  produktiver Import mehr auf `hs.donation.type.rush` verweisen.

## Akzeptanzkriterien

- Rush ist als QS-Funktion implementiert und über `QsModule` verfügbar.
- Rush-Commands liegen unter `src/hs/qs/commands/donation`.
- Der alte Credit-/Rush-Typumschalter ist aus dem QS-Einstieg entfernt.
- Eruption und Rush werden über ein gemeinsames Konfigurationspanel
  administriert.
- Eruption und Rush verwenden eine konsistente Zeit- und Zyklenbasis.
- Bestehende Rush-Konfigurationen und Historien sind nach dem Upgrade
  vorhanden und funktionieren.
- QS besitzt die Rush-I18n-Kataloge eigenständig. Credit-Schlüssel gehören
  nicht zum QS-Katalog.
- Es gibt keine funktionale Abhängigkeit von `hs.donation` innerhalb der
  neuen QS-Rush-Implementierung.

## Validierung

- Verhaltenstests für Preis, zeitliche Verfügbarkeit, Bestätigung, Reset,
  Export und wiederholte Refreshs ergänzen.
- Migrationsfälle für leere, reine Rush- und gemischte Donation-Daten testen.
- Das gemeinsame Config-Panel gegen versehentliche Rücksetzung der jeweils
  anderen Konfiguration testen.
- Command-Tree, I18n-Abdeckung, Datenbankbeiträge und Architekturgrenzen
  sowie relevante bestehende Tests ausführen.
- `hatch run alembic heads` und Upgrade-Test auf SQLite ausführen. Der
  PostgreSQL-Migrationspfad ist explizit zu prüfen.

## Offene Punkte

Die genaue visuelle Ausgestaltung und die einzelnen Interaktionsschritte des
gemeinsamen Config-Panels werden in einem späteren Task spezifiziert. Die
fachliche Trennung, der gemeinsame Einstieg und die gemeinsame Zeitbasis sind
bereits Teil dieses Auftrags.

## Umsetzungsstand

- QS besitzt eigene Rush-Modelle, Repository-, Snapshot-, Service-, UI- und
  Command-Pfade.
- `/hs qs setup` ist der gemeinsame Einstieg für Eruption und Rush; der
  Eruptionsstart ist das Rush-Ziel.
- Die Migration `f3b8c1d4e5a6` kopiert ausschließlich persistierte
  `time_reduction`-Kanäle in `hs_qs_donation_*` und ist reversibel.
- Das alte gemeinsame Modul lehnt produktive Rush-Zugriffe mit einem Hinweis
  auf `/hs qs` ab. Credit bleibt bis zu dessen Folgetask verfügbar.
- Fokussierte Tests decken Command-Tree, I18n-Parität, Preislogik,
  Quote-Validierung, Reset/Export, leere, reine und gemischte Migrationen sowie
  Konfliktfälle beim Downgrade ab.
