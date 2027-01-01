# Bot-Commands

Alle Befehle sind Discord-Slash-Commands. Die meisten Einrichtungspanels und
Ergebnisnachrichten sind nur für die aufrufende Person sichtbar. Commands mit
dem Hinweis **Moderation** erfordern standardmäßig eine der Rollen
**Offiziere** oder **Moderator**. Die Namen können in `configuration.json`
unter `hmwz.moderator_roles` angepasst werden. Bot-Berechtigungen und
Kanalberechtigungen sind zusätzlich erforderlich.

Alle Hades-Star-Befehle sind unter `/hs` gebündelt. Die folgenden Pfade zeigen
die vollständige Aufrufstruktur. HmWz-Core-Commands bleiben auf Top-Level.

Registrierungen und Spenden werden je Kanal eingerichtet. Prüfe vor
Änderungs-, Reset- und Entfernen-Befehlen, dass du dich im richtigen Kanal
befindest.

## Erforderliche Discord-Berechtigungen

Die folgenden Rechte werden der **Bot-Rolle** zugewiesen. Erteile nur die
Rechte, die zu den tatsächlich verwendeten Modulen und Befehlen passen, und
prüfe zusätzlich die kanalbezogenen Überschreibungen. Discord prüft Rechte im
Zielkanal. Deshalb können fehlende Kanalrechte trotz Serverberechtigung einen
Befehl verhindern.

| Bereich | Erforderliche Bot-Berechtigungen |
| --- | --- |
| Antworten und Übersichten | **View Channels**, **Send Messages**, **Embed Links** |
| Registrierungen (`/hs registration`) | **Manage Roles**, **Manage Channels**, **View Channels**, **Send Messages**, **Read Message History**, **Attach Files**, **Embed Links** |
| WZ-Verwaltung (`/hs wz`) | **Manage Roles**, **Manage Channels**, **View Channels**, **Send Messages**, **Read Message History**, **Attach Files**, **Embed Links** |
| Qs (`/hs qs`) | **View Channels**, **Send Messages**, **Embed Links**, **Read Message History**, **Create Public Threads**, **Send Messages in Threads**, **Manage Threads** |
| Credit-Spenden (`/hs fs`) | **View Channels**, **Send Messages**, **Read Message History**, **Embed Links** |
| Nachrichtenbereinigung (`/purge`, `/hs wz reset-channels`) | Zusätzlich **Manage Messages** |
| Rollen zurücksetzen (`/hs wz reset-roles`) | Zusätzlich **Manage Roles** |
| Registrierung als CSV exportieren (`/hs registration csv`) | **Attach Files** |
| Entfernen von Credit-Spenden (`/hs fs remove`) | Zusätzlich **Manage Messages** |
| Qs entfernen oder zurücksetzen (`/hs qs remove`, `/hs qs reset`) | Zusätzlich **Manage Messages** und **Manage Threads** |

Die Gruppen `/hs registration` und `/hs wz` prüfen das jeweilige gemeinsame Rechtebündel
für ihre Commands. Daher benötigen diese Gruppen auch Rechte, die nur einzelne
Funktionen wie Rollenänderungen, Kanalverwaltung oder Dateianhänge verwenden.
Für `/about-bot`, `/help`, `/hs account` und `/set-timezone` ist kein eigenes
Bot-Berechtigungsbündel hinterlegt. Der Bot muss im jeweiligen Kontext
Interaktionsantworten senden können.

### Rechte der ausführenden Moderatoren

Einrichtung und Moderation erfordern standardmäßig eine Serverrolle, deren Name
in `configuration.json` unter `hmwz.moderator_roles` aufgeführt ist (standardmäßig
**Offiziere** oder **Moderator**). Zusätzlich wird bei `/hs qs remove` und
`/hs qs reset` die Discord-Berechtigung **Manage Messages** von der aufrufenden
Person geprüft. Bei allen anderen in dieser Anleitung als moderationsgeschützt
gekennzeichneten Commands genügt laut Command-Check die konfigurierte Rolle.
Die Bot-Berechtigungen gelten unabhängig davon.

Für Rollenverwaltung muss die Bot-Rolle in der Server-Rollenhierarchie oberhalb
der Rollen stehen, die der Bot zuweisen oder entfernen soll. Eine Rolle kann
keine gleichrangigen oder höher stehenden Rollen verwalten.

## Allgemeine Commands

### `/help`

Zeigt privat eine kurze Beschreibung von HmWz und den Core-Commands an.
Commands aktivierter Erweiterungen sind nicht enthalten.

### `/about-bot`

Zeigt Informationen und einen Projektlink an.

| Parameter | Typ | Standard | Beschreibung |
| --- | --- | --- | --- |
| `ephemeral` | Ja/Nein | `true` | Wenn aktiviert, ist die Antwort nur für dich sichtbar. |

### `/purge`

Löscht passende Nachrichten im aktuellen Textkanal oder Thread. Der Bot benötigt
**Manage Messages**. Eine Moderatorrolle ist erforderlich.

| Parameter | Typ | Standard | Beschreibung |
| --- | --- | --- | --- |
| `limit` | Zahl | `500` | Maximale Anzahl aktueller Nachrichten, die geprüft werden. |
| `ignore_bots` | Ja/Nein | `true` | Überspringt Nachrichten von Bots. |
| `ignore_pinned` | Ja/Nein | `true` | Überspringt angepinnte Nachrichten. |
| `ephemeral` | Ja/Nein | `true` | Zeigt die Ergebnisnachricht nur dir. |

### `/roles-export-members`

Öffnet ein privates Auswahlpanel zum Exportieren von Discord-Mitgliedern anhand
ausgewählter Rollen. Der Export wird als CSV-Datei bereitgestellt.
Moderatorrolle erforderlich. Der Bot benötigt **Attach Files**.

### `/set-timezone`

Setzt die gemeinsame IANA-Zeitzone des Servers. Die Zeitzone wird für lokale
Datums- und Uhrzeiteingaben der Module verwendet. Die Auswahl bietet
Autocomplete, zum Beispiel `Europe/Berlin`. Moderatorrolle erforderlich.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `timezone` | Text | IANA-Zeitzonenkennung, beispielsweise `Europe/Berlin`. |

## Spielkonten

Spielkonten sind pro Server eindeutig einem Discord-Mitglied zugeordnet. Die
Konten werden für Registrierungsbefehle verwendet.

### `/hs account account-import`

Importiert Spielkonten aus einer JSON-Datei für den aktuellen Server.
Moderatorrolle und aktivierter Server Members Intent sind erforderlich.
Die Datei darf höchstens 2 MiB groß sein und enthält eine Liste von Objekten
mit `discord_username` und `players`. Discord-Benutzernamen werden eindeutig
aufgelöst; fehlende oder mehrdeutige Benutzer und fremd vergebene Spielkonten
werden übersprungen und in einem privaten Bericht aufgeführt. Bestehende
Verknüpfungen bleiben unverändert. Der Import kann wiederholt werden.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `file` | Anhang | JSON-Datei mit den zu importierenden Spielkonten. |

### `/hs account account-add`

Verknüpft einen Ingame-Account mit deinem Discord-Mitglied. Ein Account darf
serverweit nur einmal verknüpft werden. Die Eingabe muss zwischen 1 und 100
Zeichen lang sein.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `account` | Text | Name des Ingame-Accounts. |

### `/hs account account-remove`

Hebt die Verknüpfung des gewählten eigenen Accounts auf. Zu diesem Account
gehörende Registrierungen und nicht anderweitig benötigte Rollen werden ebenfalls
entfernt. Der Parameter bietet Autocomplete mit deinen verknüpften Accounts.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `account` | Text | Einer deiner verknüpften Ingame-Accounts. |

### `/hs account account-list`

Zeigt deine verknüpften Ingame-Accounts und deinen Discord-Anzeigenamen an.
Keine Parameter.

### `/hs account manage`

Öffnet ein privates Panel, in dem du Ingame-Accounts hinzufügen, entfernen und
deinen Hauptaccount festlegen kannst. Keine Parameter.

## Registrierungen

Alle `/hs registration`-Befehle gelten für den aktuellen Kanal. Moderatorrolle
erforderlich, ausgenommen `/hs registration register` und
`/hs registration deregister`, die Mitglieder selbst verwenden. Der Bot benötigt
für die Gruppe insbesondere **Manage Roles**, **Manage Channels**, **View
Channels**, **Send Messages**, **Read Message History**, **Attach Files** und
**Embed Links**.

### `/hs registration setup`

Öffnet ein privates Einrichtungspanel ohne Slash-Parameter. Dort konfigurierst
du:

- Titel und Beschreibung der Übersicht,
- Registrierungsrollen sowie deren permanenten oder nicht permanenten Status,
- die Anzeige von Sperr-Emojis,
- optional einen Exportkanal.

Änderungen werden über das Panel gespeichert. Registrierungen können je Server
in mehreren Kanälen eingerichtet werden. Eine Rolle kann nur einer Registrierung
zugeordnet sein.

![Einrichtungspanel für eine Registrierung](assets/registration_setup.png)

### `/hs registration remove`

Öffnet eine Bestätigung, um die Einrichtung des aktuellen Kanals sowie die
zugehörigen Nachrichten und Daten zu entfernen. Keine Slash-Parameter.

### `/hs registration register`

Meldet im aktuellen Kanal einen eigenen Account für eine konfigurierte Rolle an.
Account und Rolle bieten Autocomplete. Der Account muss mit
`/hs account account-add` verknüpft sein. Alternativ kann der eigene Discord-
Anzeigename verwendet werden.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `account` | Text | Einer deiner verknüpften Accounts oder der Eintrag für deinen Anzeigenamen. |
| `role` | Text | Eine in diesem Kanal konfigurierte Registrierungsrolle. |

![Registrierungsübersicht mit Anmeldebuttons](assets/registration.png)

### `/hs registration deregister`

Meldet einen eigenen Account im aktuellen Kanal ab. Der Vorschlag für `account`
ist auf Accounts beschränkt, die dort registriert sind.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `account` | Text | Der eigene registrierte Account oder die Anzeigenamen-Registrierung. |

### `/hs registration reset`

Setzt im aktuellen Kanal die nicht permanenten Registrierungen zurück.
Moderatorrolle erforderlich.

| Parameter | Typ | Standard | Beschreibung |
| --- | --- | --- | --- |
| `ephemeral` | Ja/Nein | `false` | Zeigt das Ergebnis nur der aufrufenden Person. |
| `purge` | Ja/Nein | `false` | Bereinigt zusätzlich Registrierungsnachrichten. |

### `/hs registration snapshot`

Exportiert die Registrierungen des aktuellen Kanals als JSON in den
konfigurierten Exportkanal, ohne sie zurückzusetzen. Es gibt keine Parameter.
Moderatorrolle erforderlich.

### `/hs registration csv`

Sendet einen CSV-Export der Registrierungen des aktuellen Kanals. Der Bot
benötigt **Attach Files**. Moderatorrolle erforderlich.

| Parameter | Typ | Standard | Beschreibung |
| --- | --- | --- | --- |
| `ephemeral` | Ja/Nein | `true` | Macht die Antwort mit dem CSV-Anhang nur für dich sichtbar. |

## WZ-Verwaltung

Das `/hs wz`-Modul verwaltet seine Rollen und Bereinigungskanäle unabhängig von den
Registrierungseinstellungen. Alle Befehle erfordern die Moderatorrolle.

### `/hs wz setup`

Öffnet ein privates Panel, in dem WZ-Rollen und zusätzliche
Bereinigungskanäle hinzugefügt oder entfernt werden. Keine Parameter.

![WZ-Servereinstellungen](assets/wz_setup.png)

### `/hs wz reset-channels`

Zeigt die konfigurierten Bereinigungskanäle zur Bestätigung an. Im Dialog können
Ausnahmen gewählt werden. Angepinnte Nachrichten werden standardmäßig
geschont. Erfordert **Manage Messages**. Keine Parameter.

![Bestätigungsdialog zum Bereinigen der WZ-Kanäle](assets/wz_reset_channels.png)

### `/hs wz reset-roles`

Zeigt die konfigurierten WZ-Rollen zur Bestätigung an. Im Dialog können Rollen
als Ausnahmen festgelegt werden. Erfordert **Manage Roles**. Keine Parameter.

![Bestätigungsdialog zum Zurücksetzen der WZ-Rollen](assets/wz_reset_roles.png)

## Qs-Planung

Qs-Einrichtung und Qs-Daten sind kanalbezogen und unabhängig von Registrierungen
und WZ-Rollen. Die Moderatorrolle ist für die aufgeführten `/hs qs`-Commands
erforderlich. Der Bot benötigt **View Channel**, **Send Messages**, **Embed
Links**, **Read Message History**, **Create Public Threads**, **Send Messages in
Threads** und **Manage Threads**.

### `/hs qs setup`

Öffnet zunächst eine Auswahl zwischen **Eruption** und **Rush-Spende**. Der
Eruptionsbereich konfiguriert:

- die Qs-Rolle für den Kanal,
- den Startzeitpunkt der 24-stündigen Eruption,
- vier oder fünf Phasen mit Startstunde (0–23) und Dauer (1–3 Stunden),
- Benachrichtigungen für Eruptionsstart/-ende, Phasenziel und Teilnehmer beim
  Phasenstart.

Datums- und Uhrzeiteingaben verwenden die Server-Zeitzone aus
`/set-timezone`. Das Setup bearbeitet den bestehenden Termin. Es löscht keine
Anmeldungen oder Basenmeldungen.

Der Rush-Bereich konfiguriert Titel, Beschreibung, Anzeige, Ranking,
JSON-Export und den Start der Beschleunigung. Der Eruptionsstart des aktuellen
QS-Kanals ist dabei das verbindliche Ziel der Rush-Spende; die
Rush-Konfiguration legt keinen zweiten Zielzeitpunkt an. Deshalb muss die
Eruption vor einer neuen Rush-Konfiguration eingerichtet sein.

![Qs-Setup mit Eruptionszeit, Phasen und Ping-Einstellungen](assets/qs_setup.png)

![Auswahl der Qs-Rolle](assets/qs_setup_role.png)

![Eingabe des Eruptionsstarts](assets/qs_setup_insert_start.png)

![Auswahl der Phasenanzahl und Phasendauer](assets/qs_setup_insert_phase.png)

### `/hs qs remove`

Zeigt nach Bestätigung die Entfernung des Qs-Tools für den aktuellen Kanal an.
Entfernt Qs-Übersichten, Phasenthreads und Qs-Daten, aber nicht den Hauptkanal,
die ausgewählte Rolle oder fremde Nachrichten. Eine Moderatorrolle ist
erforderlich. Außerdem benötigen sowohl Moderator als auch Bot
**Manage Messages**. Der Bot braucht zusätzlich **Manage Threads**. Keine
Parameter.

### `/hs qs reset`

Öffnet das Setup für einen neuen Eruptionszeitplan. Die abschließende Bestätigung
löscht alle Nachrichten im Hauptkanal und in den zugehörigen Qs-Threads,
einschließlich angepinnter und fremder Nachrichten. Anmeldungen, Basenmeldungen
und Ping-Markierungen werden zurückgesetzt. Rolle und Ping-Einstellungen
bleiben erhalten. Erfordert **Manage Messages** bei Moderator und Bot sowie
**Manage Threads** beim Bot. Keine Parameter.

### `/hs qs report`

Öffnet eine Bestätigung, um für ein Mitglied eine Basenmeldung hinzuzufügen.
Die Phase muss im aktuellen Kanal eingerichtet sein. Moderatorrolle
erforderlich.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `player` | Mitglied | Discord-Mitglied, für das die Meldung erfolgt. |
| `phase` | ganze Zahl, 1–5 | Nummer der konfigurierten Phase. |

### `/hs qs withdraw`

Öffnet eine Bestätigung, um die Basenmeldung eines Mitglieds im aktuellen Kanal
zurückzunehmen. Moderatorrolle erforderlich.

| Parameter | Typ | Beschreibung |
| --- | --- | --- |
| `player` | Mitglied | Discord-Mitglied, dessen Meldung zurückgenommen wird. |

Mitglieder melden sich für Phasen über die Übersicht an oder ab und melden
zerstörte Basen im jeweiligen Phasenthread. Eine Basenmeldung erfordert keine
Phasenanmeldung. Pro Spieler ist eine Meldung je Eruption möglich.

![Qs-Übersicht mit Phasen und Anmeldung](assets/qs_main_overview.png)

![Phasenthread mit Basenmeldungen](assets/qs_phase_overview.png)

### `/hs qs rush-reset`

Exportiert bei konfiguriertem Ziel die bisherige Historie und startet danach
einen neuen Rush-Zyklus. Der neue Start wird über getrennte Datums- und
Zeitfelder eingegeben. Das Ziel bleibt der Eruptionsstart des QS-Kanals.

### `/hs qs rush-remove`

Entfernt nach Bestätigung die Rush-Konfiguration, öffentlichen Nachrichten und
Rush-Historie des aktuellen Kanals. Eruptionsdaten bleiben davon getrennt.
Erfordert **Manage Messages** beim Moderator und Bot.

### `/hs qs rush-snapshot`

Exportiert die vollständige Rush-Historie aller Zyklen als JSON, ohne den
aktuellen Zyklus zurückzusetzen. Der Zielkanal wird im Rush-Setup gewählt.

## Credit-Spenden (FS)

Credit-Spenden werden ausschließlich über `/hs fs` verwaltet. Rush-Spenden
gehören zu `/hs qs`; eine gemeinsame `/hs donation`-Gruppe existiert nicht.

### `/hs fs setup`

Öffnet ein privates Setup ohne Slash-Parameter. Im Setup lassen sich Titel,
Beschreibung, Darstellung, Betragsauswahl und optional
separate Kanäle für das All-Time-Ranking und den JSON-Export festlegen. Der
Ranking-Kanal benötigt **View Channels**, **Send Messages**, **Read Message
History** und **Embed Links**. Jede Spende muss vor dem Speichern bestätigt
werden.

![Spenden-Setup mit Typ, Zeitzone, Anzeigeoptionen und Export](assets/donation_setup.png)

### `/hs fs remove`

Öffnet eine Bestätigung, um die Einrichtung, Nachrichten und Spenden des
aktuellen Kanals zu entfernen. Erfordert **Manage Messages** beim Bot. Keine
Parameter.

### `/hs fs reset`

Startet nach Bestätigung einen neuen Credit-Spendenzyklus. Ist ein
Exportkanal konfiguriert, wird vor
dem Zykluswechsel die gesamte Spendenhistorie exportiert. Schlägt dieser fehl,
wird der Reset abgebrochen. Keine Parameter.

### `/hs fs snapshot`

Exportiert die vollständige Spendenhistorie aller Zyklen des aktuellen Kanals
als JSON in den eingerichteten Exportkanal, ohne den Zyklus zurückzusetzen.
Keine Parameter.