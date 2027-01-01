# Arbeitsauftrag: Hades-Star-Erweiterung eigenständig abgrenzen

## Zweck

HmWz stellt das allgemeine Bot-Grundgerüst bereit. Die Hades-Star-Erweiterung
`hs` bündelt die Funktionen für Hades Star einschließlich `registration` und
`donation`. Die Erweiterung soll fachlich und im Quellcode vom Grundgerüst
getrennt sein.

## Ausgangslage

- HmWz besitzt mit `ModuleDescriptor`, `ModuleRegistry` und dem expliziten
  Bootstrap bereits einen Erweiterungsvertrag.
- `hs` liegt derzeit unter `src/hmwz/modules/hs`. Sein Descriptor steht
  zusammen mit den anderen gebündelten Deskriptoren in
  `src/hmwz/modules/bundled.py`.
- `registration` und `donation` liegen daneben und haben eigene aktivierbare
  Deskriptoren. `hs` hängt gegenwärtig von `registration` ab.
- Die Guild-Komposition von `hs` umfasst Account, QS und WZ. `registration`
  und `donation` werden separat instanziiert. Donation enthält unter anderem
  Credit- und Rush-Logik.
- Der Standardstart in `src/hmwz/__main__.py` wählt die gebündelten
  Deskriptoren aus. Das aktuelle Wheel enthält nur `src/hmwz`.

Die vorhandene Trennung der Laufzeitverträge ist eine gute Grundlage. Der
Paketpfad allein macht `hs` aber noch nicht unabhängig vom HmWz-Paket.

## Zielarchitektur

- `hs` besitzt Account, QS, WZ, Registration und Donation einschließlich
  ihrer fachlichen Beiträge. Die interne Aufteilung in Submodule bleibt
  erhalten.
- Die Erweiterung definiert ihren eigenen Descriptor und übergibt ihn beim
  Anwendungsstart ausdrücklich an den bestehenden HmWz-Vertrag.
- HmWz kennt in seinen Kernmechanismen weder konkrete Hades-Star-Module noch
  deren Beiträge. Die konkrete Auswahl gebündelter Erweiterungen gehört in
  einen getrennten Composition Root der Anwendung, nicht in die Registry.
- Ein eigenständiges Top-Level-Paket `src/hs` wird empfohlen. HmWz und `hs`
  können zunächst im selben Repository und derselben Distribution bleiben.
  Separate Distributionen oder automatische Plugin-Discovery sind für die
  Trennung nicht erforderlich.
- `hs` ist nach außen über den bestehenden Schlüssel `hs` aktivierbar.
  Die interne Komposition muss die bisherigen Guild-Module und deren
  Lifecycle, Modulauflösung und Abhängigkeiten funktionsfähig erhalten.

## Auftrag

1. Die Paket- und Bootstrap-Grenze festlegen und `hs` einschließlich
   `registration` und `donation` in die Erweiterung überführen. HmWz darf
   weiterhin neutrale, tatsächlich allgemein benötigte Dienste und Verträge
   bereitstellen. Keine generische Donation-Infrastruktur allein auf Vorrat
   beibehalten oder neu einführen.
2. Den Hades-Star-Descriptor und alle zugehörigen Beiträge der Erweiterung
   zuordnen: Commands, Konfiguration, I18n, API, Emojis und Assets,
   Datenbankmodelle und Migrationsquellen, Snapshots sowie Donation-Typen.
3. Die Anwendung außerhalb der HmWz-Kernmechanismen explizit zusammensetzen.
   Den bestehenden Startweg und das installierte Paket berücksichtigen. Keine
   implizite Registrierung durch Paketimport einführen.
4. Die bisher getrennten Guild-Instanzen so integrieren, dass Suche nach
   Modultypen, Account-Zugriff, Event-Verteilung, Initialisierung und
   Ressourcenfreigabe weiterhin funktionieren. Abhängigkeiten und ihre
   Reihenfolge ausdrücklich behandeln.
5. Bestehende Konfigurationen mit den Schlüsseln `registration`, `donation`
   und `hs` untersuchen. Für bisher unterstützte Kombinationen einen
   dokumentierten Migrationspfad festlegen und testen. Mehrdeutige oder nicht
   mehr unterstützte Kombinationen müssen mit einer verständlichen Meldung
   erkannt werden, statt Funktionen stillschweigend zu aktivieren oder
   abzuschalten.
6. Importpfade, Paketmetadaten, Startbefehle, Tests und Dokumentation an die
   neue Struktur anpassen. Bestehende Tabellen, Daten, Alembic-Revisionen,
   Command-Namen, Konfigurationswerte und sichtbare Funktionen erhalten.
   Notwendige Kompatibilitätswege und ihren späteren Abbau dokumentieren.

## Akzeptanzkriterien

- `registration` und `donation` gehören fachlich und im Code zur Erweiterung
  `hs`. Ihre bisherigen Funktionen sind bei aktivierter Erweiterung verfügbar.
- HmWz kann ohne `hs` und mit einer künstlichen anderen Erweiterung
  zusammengesetzt werden. Deaktiviertes `hs` lädt keine seiner Fachmodule oder
  Beiträge, einschließlich Registration und Donation.
- Der Descriptor und die Importreferenzen der Hades-Star-Beiträge liegen bei
  `hs`. Der Composition Root darf die konkret gebündelte Erweiterung kennen,
  die HmWz-Kernmechanismen dürfen das nicht.
- Die bisherige Registrierung, Account-Verknüpfung, Spendenverwaltung, QS- und
  WZ-Funktionalität und deren Guild-Lifecycle bleiben erhalten.
- Bestehende Konfigurationen und Datenbanken werden gemäß dem dokumentierten
  Migrationspfad ohne stillen Funktions- oder Datenverlust behandelt.
- Der bestehende Startweg funktioniert auch nach dem Installieren des
  erstellten Wheels. Das Wheel enthält alle für die gebündelte Anwendung
  benötigten Pakete und Ressourcen.

## Validierung

- Architektur- und Bootstrap-Tests mit leerer Erweiterungsliste, künstlicher
  Erweiterung und aktiviertem beziehungsweise deaktiviertem `hs`.
- Tests für Commands, Modulauflösung und Lifecycle aller fünf Submodule sowie
  für ihre I18n-, API-, Emoji-, Konfigurations-, DB- und Snapshot-Beiträge.
- Migrationstests für bestehende Aktivierungskombinationen und Konfigurationen
  sowie vorhandene Datenbanken. Frische Datenbank und erneutes Upgrade prüfen.
- Wheel bauen und in einer isolierten Umgebung Installation, Paketressourcen
  und dokumentierten Startweg prüfen.
- Relevante bestehende Tests, Linter und Typprüfung ausführen. Nicht
  durchgeführte Prüfungen und verbleibende Kompatibilität dokumentieren.

## Bezug

Dieser Auftrag entwickelt
[07-hadesstar-extension.md](Core/07-hadesstar-extension.md) weiter. Anders als
dort gehören Registration und Donation vollständig zur Hades-Star-Erweiterung.
Die bisherige Festlegung auf `src/hmwz/modules/hs` ist damit nicht mehr das
Ziel dieser Weiterentwicklung. Die Zusammenfassung der Hs-Slash-Commands unter
`/hs` ist in [HadesStar-Commandgruppe.md](HadesStar-Commandgruppe.md) als
separater Folgetask beschrieben.
