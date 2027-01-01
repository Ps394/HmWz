# Arbeitsauftrag: FS-Submodul für Credit-Spenden

Bei der Bearbeitung ist der Skill `task-knowledge-management` anzuwenden.
Vor Änderungen sind das vorhandene Projektwissen und die aktiven
Architekturregeln zu berücksichtigen.

## Zweck

Credit-Spenden werden aus dem bisherigen generischen Donation-Modul gelöst
und als eigenständiges Hades-Star-Submodul `fs` geführt. `fs` wird der einzige
fachliche Besitzer der Credit-Spenden.

## Ausgangslage

- Credit-Setup, Views, Validierung und Verbuchung liegen unter
  `src/hs/donation/type/credit`.
- Kanalübersicht, Repository, Snapshot und Lifecycle werden derzeit mit der
  Rush-Funktion in `DonationModule` geteilt.
- `hs` registriert Credit und Rush als Donation-Typen und stellt dafür eine
  gemeinsame Command-Gruppe `donation` bereit.
- Die bestehende Datenstruktur verwendet `hs_donation_*`-Tabellen.

## Zielarchitektur

Das neue Submodul liegt unter `src/hs/fs` und besitzt:

- eigene Modul- und Lifecycle-Instanz
- eigene Commands für Setup, Removal, Reset und Snapshot
- eigene Credit-Modelle, Repositories, Services und Views
- eigene I18n-Kataloge unter `fs/i18n`
- eigene Datenbankmodelle mit `hs_fs_*`-Tabellen
- einen eigenen Command-Beitrag unter `/hs`
- eigene Tests und Snapshot-Verantwortung

Der Name `fs` bleibt der technische Modulschlüssel. Die sichtbaren Texte
sollen die fachliche Bedeutung der Credit-Spende erklären.

## Auftrag

1. `src/hs/fs` mit den für ein Hs-Submodul erforderlichen Paketgrenzen
   anlegen.
2. Credit-spezifische Services, Setup, Validierung, Views, Verbuchung,
   Overview, Reset und Snapshot aus `hs.donation.type.credit` und den
   gemeinsam benutzten Donation-Komponenten übernehmen.
3. Einen `FsModule` in `HadesStarModule` komponieren und als unabhängig
   aufrufbares Guild-Submodul registrieren.
4. Eine FS-Command-Gruppe für Hades-Star einführen. Nach Abschluss von
   [HsDonation-Ablösen.md](HsDonation-Ablösen.md) ist die bisherige Gruppe
   `donation` nicht mehr vorhanden.
5. Die Credit-Konfiguration vereinfachen. Eine Auswahl zwischen Credit und
   Rush entfällt, weil FS ausschließlich Credit-Spenden verwaltet.
6. Die bisher vorhandenen Einstellungen, Rundenzustände, Ranking-Optionen,
   Nachrichtenreferenzen, Exportkanäle und Snapshots für Credit-Daten
   erhalten.
7. Credit-Texte in FS-eigene Kataloge mit den Präfixen `fs.*`,
   `command.<bereich>.fs.*` und passenden Gruppen- oder Parameterschlüsseln
   überführen. Deutsch und Englisch müssen dieselben Schlüssel enthalten.
8. Die Daten des Credit-Typs über eine neue Alembic-Revision in
   `hs_fs_*`-Tabellen migrieren. Tabelle- und Spaltennamen verwenden
   snake_case. Auswahl und Zuordnung erfolgen über den persistierten Typ, nie
   über lokalisierten Text.
9. Den Descriptor, DatabaseContribution und bei Bedarf Snapshot-,
   Emoji- oder Konfigurationsbeiträge auf FS umstellen. Lazy
   `module:attribute`-Referenzen verwenden und Imports beim Descriptor-Import
   vermeiden.

## Migration

- Bestehende Credit-Kanäle, Historien, Zyklen und Nachrichtenreferenzen
  vollständig und ohne Duplikate migrieren.
- Die Migration muss reversible sein und leere sowie gemischte Donation-Daten
  korrekt behandeln.
- SQLite und PostgreSQL verwenden dieselbe fachliche Datenzuordnung. Nur
  datenbankspezifisch notwendige SQL-Operationen dürfen abweichen.
- Bis zur gemeinsamen Ablösung kann `hs.donation` temporär für den
  Migrationsübergang existieren. Neue Credit-Funktionen dürfen dann nicht
  mehr dort implementiert werden.

## Akzeptanzkriterien

- `src/hs/fs` ist ein eigenständiges Hs-Submodul mit einem eigenen
  `FsModule`.
- Credit-Spenden werden ausschließlich durch FS verwaltet.
- Credit-Commands sind unter der Hs-Erweiterung erreichbar.
- Es gibt keinen Aufruf zu Rush- oder Eruption-Logik aus FS.
- Bestehende Credit-Daten, Konfigurationen, Zyklen und Snapshots sind nach dem
  Upgrade unverändert nutzbar.
- FS besitzt eigene Runtime- und Command-I18n-Kataloge in Deutsch und
  Englisch.
- Die FS-Datenbankbeiträge enthalten ausschließlich `hs_fs_*`-Tabellen.

## Validierung

- Modulkomposition und Lifecycle von FS mit aktivierter und deaktivierter
  `hs`-Erweiterung testen.
- Credit-Setup, Verbuchung, Bestätigung, Ranking, Reset, Removal und Snapshot
  durch fokussierte Verhaltenstests abdecken.
- Reine Credit-, reine Rush- und gemischte Bestandsdaten migrieren und prüfen.
- Command-Tree, I18n-Kollisionen, Datenbankbeiträge, Alembic-Head und
  wiederholten SQLite-Upgrade prüfen.
- Relevante Architekturtests, Ruff und Typprüfung ausführen. Den
  PostgreSQL-Migrationspfad separat verifizieren.

## Bezug

Dieser Task wird unabhängig von der QS-Neustrukturierung umgesetzt. Nach
Abschluss müssen Rush und Credit gemeinsam durch
[HsDonation-Ablösen.md](HsDonation-Ablösen.md) aus dem alten Donation-Modul
entfernt werden.

## Umsetzungsstand

- `src/hs/fs` besitzt den unabhängigen `FsModule`, `/hs fs`-Commands,
  Credit-Services, Views, Snapshots, eigene Emojis und I18n-Kataloge.
- Credit ist QS/Rush-frei; das Setup besitzt keinen Typumschalter.
- Die Migration `g4c9d2e6f7a8` überführt `simple`-Daten nach `hs_fs_*`.
- Der gemeinsame `hs.donation`-Produktivcode wird durch
  [HsDonation-Ablösen.md](HsDonation-Ablösen.md) entfernt.
