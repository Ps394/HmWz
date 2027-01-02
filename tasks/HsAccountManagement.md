# Arbeitsauftrag: Hs-Accountverwaltung konsolidieren und verifizieren

## Zweck

Die Accountbefehle der Hades-Star-Erweiterung sollen in einem durchgängigen
Manage-Panel gebündelt werden. Zusätzlich sollen Ingame-Accounts über einen
eingehenden Red-Star-Snapshot verifiziert und danach anhand ihrer Player-ID
weitergeführt werden.

## Ausgangslage

- `/account manage` verwaltet Accounts bereits teilweise.
- Die separaten Commands `account-list`, `account-add` und `account-remove`
  duplizieren Funktionen des Manage-Panels.
- Der Import ist mit `account-import` als separater Moderator-Command
  vorhanden und verarbeitet die Datei bisher ohne Vorschau sofort.
- `hs_accounts` speichert den Spielernamen in `account_name` und die optionale
  Hades-Star-Player-ID in `account`.
- Eine vorhandene `account`- beziehungsweise Player-ID ist die eindeutige
  Markierung eines verifizierten Accounts. Eine zusätzliche
  Verifikationsspalte ist nicht erforderlich.
- Eingehende Snapshots werden über konfigurierte Lesekanäle validiert und an
  fachliche Processor verteilt.

## Ziel

### Command-Struktur

- `account-list`, `account-add` und `account-remove` werden vollständig
  entfernt. Ihre Funktion bleibt ausschließlich über `/account manage`
  erreichbar.
- `account-import` bleibt ein separater Moderator-Command, wird aber zu
  `import` umbenannt.
- Der resultierende Command-Pfad ist bei der bestehenden Hs-Gruppierung
  `/hs account manage` beziehungsweise `/hs account import`.
- Alte Command-Namen erhalten keine Übergangsaliasse.

### Manage-Panel

Das private, benutzereigene Manage-Panel bietet:

- Accounts hinzufügen
- Accounts bearbeiten
- Accounts entfernen
- Main-Account festlegen
- unverifizierten Account verifizieren

Für jeden Account zeigt das Panel Spielernamen und Verifikationsstatus an.
Verifizierte Accounts tragen eine eindeutige Kennzeichnung.

Beim Bearbeiten kann der Nutzer ausschließlich einen eigenen, noch nicht
verifizierten Account auswählen. Eine Bearbeitung darf den Spielernamen ändern,
nicht aber die Player-ID erzeugen oder überschreiben. Hauptaccount und
Entfernen bleiben auch für verifizierte Accounts möglich.

Die Prüfung von Eigentümer und Bearbeitbarkeit erfolgt bei jedem Schreibzugriff
erneut. Die Auswahl im UI darf nicht als alleinige Sicherheitsgrenze dienen.

### Import

Der Command `/hs account import` bleibt auf Mitglieder mit einer der
konfigurierten Moderationsrollen beschränkt.

Die Importdatei wird:

1. als JSON gelesen und vollständig validiert,
2. gegen die aktuellen Discord-Mitglieder und Accounts ausgewertet,
3. als Vorschau ohne Schreibzugriff angezeigt,
4. erst nach einer ausdrücklichen Bestätigung übernommen.

Die Vorschau unterscheidet mindestens:

- hinzuzufügende Zuordnungen
- bereits passende Zuordnungen
- Konflikte mit anderen Besitzern
- nicht eindeutig aufgelöste Discord-Mitglieder

Ungültige JSON-Dokumente oder Einträge brechen die Vorschau vollständig ab.
Bereits bestätigte oder bereits bestehende Zuordnungen erscheinen als
übersprungene beziehungsweise vorhandene Einträge.

Erst nach `Übernehmen` werden gültige Änderungen gespeichert. Vorschau und
Bestätigung gehören zur selben Moderatoraktion und müssen Ablauf- und
Dateigrößenbegrenzungen verwenden. Fehler führen zu einer verständlichen
Meldung und keinem stillen Teilimport, soweit dies technisch atomar möglich ist.

### Account-Verifikation

Der Nutzer kann einen eigenen, noch nicht verifizierten Account aus einem
Dropdown auswählen und die Verifikation starten. Danach weist das Panel den
Nutzer an, innerhalb von zwei Minuten einen roten Rotstern der Stufe 2, einen
RR2, im Konzern zu starten.

Ab dem Start wird für maximal 120 Sekunden auf relevante, konfigurierte
eingehende Snapshots gewartet. Für die Verifikation gültige Ereignisse haben:

- `EventType` gleich `RedStarStarted`
- `StarLevel` gleich `2`
- `DarkRedStar` gleich `false`
- eine `Players`-Liste mit `PlayerName` und `PlayerID`

Der `PlayerName` muss nach normalisierter, fallunabhängiger Prüfung exakt dem
ausgewählten `account_name` entsprechen. Ein Konzernabgleich ist für diesen
Task nicht erforderlich. Nur Snapshots aus den für die Guild konfigurierten
Lesekanälen werden ausgewertet.

Bei einem Treffer wird die `PlayerID` atomar in `hs_accounts.account`
hinterlegt. Die Player-ID darf innerhalb derselben Guild keinem zweiten Account
gehören. Ein erfolgreicher Treffer beendet den laufenden Versuch. Bestehende
Verifikationen dürfen nicht überschrieben werden.

Nach 120 Sekunden ohne gültigen Treffer wird der Versuch verworfen. Der Nutzer
erhält eine verständliche Erfolg-, Ablauf- oder Konfliktmeldung. Abgelaufene
Versuche dürfen später nicht mehr durch nachlaufende Snapshots abgeschlossen
werden.

Pro Nutzer und Guild ist höchstens ein aktiver Versuch erlaubt. Ein neuer
Versuch ersetzt keinen noch laufenden Versuch stillschweigend.

## Webhook-Verwaltung verifizierter Accounts

Verifizierte Accounts werden fachlich über eingehende Hades-Star-Snapshots
verwaltet. Der Nutzer darf `PlayerID` und den verifizierten Spielernamen nicht
selbst bearbeiten.

Für relevante Snapshots, die eine gültige `PlayerID` und einen `PlayerName`
enthalten, gilt:

1. Passende `PlayerID` in `hs_accounts` ermitteln.
2. Wenn sich der `PlayerName` geändert hat, `account_name` atomar aktualisieren.
3. Eindeutige Namenskonflikte innerhalb der Guild ohne Überschreiben melden.
4. Bei fehlender Player-ID oder unbekanntem Spieler das Snapshot normal
   weiterverarbeiten, ohne eine neue Verknüpfung zu erzeugen.

Die Synchronisierung darf bestehende Snapshot-Processor nicht doppelt
ausführen. Sie wird als neutrale, von der Hades-Star-Erweiterung beigesteuerte
Snapshot-Beobachtung modelliert, damit künftige relevante Payload-Typen nicht
erneut in QS-, WZ- oder andere Fachprocessor integriert werden müssen.

## Architektur

- Account-UI, Import und Verifikation verbleiben im Paket `src/hs/account`.
- Datenzugriff erfolgt über das Account-Repository beziehungsweise den
  vorhandenen `AccountProvider`-Vertrag.
- Neue Schreiboperationen für Umbenennen, Verifizieren und Spielernamen
  synchronisieren liegen im Account-Repository.
- Verifikationsversuche werden nicht als dauerhaftes Inventar in der Datenbank
  gespeichert. Sie sind guildbezogener, ablaufender Laufzeitzustand.
- Die Hades-Star-Komposition injiziert den Accountdienst in Snapshot-
  Beobachtung und Commands. HmWz-Coreservices erhalten keine konkreten
  Hs-Accountimporte.
- Das vorhandene `account`-Feld bleibt die Player-ID. Es wird nicht zusätzlich
  als Name oder fachfremde Kennung verwendet.
- Bestehende `AccountRecord`-Verträge werden nur erweitert, wenn dies für
  Verifikation oder Synchronisierung tatsächlich erforderlich ist.
- Die I18n-Keys bleiben in den Account-Katalogen. Deutsche und englische
  Kataloge werden vollständig und mit denselben Schlüsseln aktualisiert.

## Akzeptanzkriterien

- Die Commands `account-list`, `account-add` und `account-remove` sind nicht
  mehr registriert.
- Die Command-Gruppe enthält genau `manage` und `import`; `import` ersetzt
  vollständig `account-import`.
- Alle personenbezogenen Accountaktionen funktionieren über `/hs account
  manage`.
- Import steht nur Moderatoren zur Verfügung und verändert Daten erst nach
  Vorschau und Bestätigung.
- Nur eigene, unverifizierte Accounts können bearbeitet werden.
- Verifizierte Accounts können weiterhin als Main gesetzt oder entfernt
  werden, aber Player-ID und Spielername sind für Nutzer nicht editierbar.
- Eine Verifikation akzeptiert innerhalb der gültigen 120 Sekunden genau einen
  passenden RR2-Snapshot aus einem konfigurierten Lesekanal.
- Die gefundene `PlayerID` wird atomar gespeichert. Doppelte oder bereits
  verwendete IDs werden abgewiesen.
- Abgelaufene oder konkurrierende Verifikationsversuche können keine
  nachträglichen Änderungen auslösen.
- Änderungen des `PlayerName` mit passender verifizierter `PlayerID` werden
  über eingehende Snapshots übernommen, solange kein Namenskonflikt entsteht.
- Unbekannte Snapshot-Nutzungen erzeugen keine Accounts und blockieren keine
  übrigen fachlichen Processor.
- Die Moderationsrollen werden beim Import und bei UI-Aktionen erneut geprüft.
- Deutsche und englische Command-, Panel-, Fehler- und Statusmeldungen sind
  vollständig vorhanden.

## Validierung

- Tests für die registrierte Command-Struktur und die entfernten Legacy-Namen.
- Tests für Moderatorzugriff und Owner-Prüfung bei jeder Panelaktion.
- Repositorytests für Umbenennen, Verifizieren, Namenskonflikt, doppelte
  Player-ID und Webhook-Namensänderung.
- UI-Tests für Auswahl, Bearbeitung, Mainwechsel, Löschung und
  Verifikationsstatus.
- Importtests für Vorschau, Bestätigung, Abbruch, Konflikte, mehrdeutige
  Discord-Mitglieder und ungültige Dateien.
- Snapshottests für:
  - erfolgreichen RR2-Treffer
  - abweichenden Namen
  - falschen Event-Typ oder Sternstatus
  - Snapshot außerhalb des 120-Sekunden-Fensters
  - bereits verwendete Player-ID
  - mehrere parallele Accounts
  - verspätete Verarbeitung nach dem Timeout
  - spätere Namenssynchronisierung durch passende Player-ID
- Verifikation und Namenssynchronisierung dürfen bei deaktiviertem `hs` keine
  Hs-Typen in den Core laden.
- Relevante bestehende Architektur-, DB-, I18n-, Command- und Snapshot-Tests
  sowie Linter und Typprüfung ausführen.

## Abgrenzung

- Eine vorherige Verifikation ist kein Beweis für Mitgliedschaft in einem
  bestimmten Konzern.
- Der Konzernname wird in diesem Task nicht als Verifikationskriterium
  ausgewertet.
- Andere Accountfelder als `PlayerID` und `PlayerName` werden nicht gelesen
  oder gespeichert.
- Ein normaler JSON-Import kann Accounts anlegen, aber keine Player-ID
  verifizieren.
- Ein separater Verwaltungsendpunkt oder eine Bot-Dashboard-Oberfläche ist
  nicht Bestandteil dieses Auftrags.
