# HmWz

**HmWz** ist ein modularer Discord-Bot für WZ-Anmeldungen, Qs-Planung und
Spendenübersichten im Spiel **Hadestar**. Er stellt interaktive Übersichten
bereit, verwaltet Rollen und speichert Einstellungen sowie Daten serverbezogen
in einer SQLite-Datenbank.

![Beispiel einer Registrierungsübersicht](assets/registration.png)

## Funktionen

- **Registrierungen:** Mehrere Anmeldungen pro Server und Kanal, mit
  konfigurierbaren Rollen sowie An- und Abmeldung über Discord.
- **Spielkonten:** Verknüpfe Ingame-Accounts mit deinem Discord-Mitglied und
  verwalte Registrierungen pro Account.
- **WZ-Verwaltung:** Verwalte WZ-Rollen und Bereinigungskanäle unabhängig von
  den Registrierungen.
- **Qs-Planung:** Richte Eruptionen mit mehreren Phasen ein. Mitglieder können
  sich anmelden und zerstörte Basen melden. Benachrichtigungen sind
  konfigurierbar. Eine optionale FastAPI-Schnittstelle nimmt authentifizierte
  Basenmeldungen von anderen Bots an.
- **Spendenübersichten:** Erfasse Credit-/Ressourcenspenden oder Rush-Spenden
  mit Bestätigung, Historie und optionalem Ziel.
- **Exporte und Werkzeuge:** Exportiere Registrierungen und die gesamte
  Spendenhistorie.
  Moderationsbefehle helfen bei Kanalbereinigung und Serverzeitzone.
- **Lokalisierung und Monitoring:** Slash-Commands unterstützen deutsche und
  englische Lokalisierungen. Optionales Monitoring protokolliert
  Ressourcen-Schwellwertüberschreitungen.

## Dokumentation

- [Installation und Konfiguration](INSTALLATION.md)
- [Slash-Commands und Parameter](COMMANDS.md)
- [API für externe Bots](INSTALLATION.md#api-für-andere-bots)

## Projektstruktur

```text
assets/                         Beispielbilder und Vorlagen
scripts/
  linux/                        Linux-Installation und systemd-Steuerung
  win/                          Windows-Installation und Aufgabenplaner
src/
  bot.py                        Einstiegspunkt
  hmwz/
    client/                     Discord-Client, Commands und Monitoring
    i18n/                       Übersetzungen und Command-Lokalisierungen
    modules/
      donation/                 Spendenübersichten, Historie und Exporte
      registration/             Registrierungen, Rollen und Exporte
      hs/
        account/                Account-Kommandos und Account-Datenzugriff
        qs/                     Qs-Planung und Basenmeldungen
        wz/                     WZ-Kanal- und Rollenverwaltung
    ui/                         Gemeinsame Discord-Dialoge und Komponenten
test/                           Unit- und Integrationstests
configuration.json              Laufzeitkonfiguration
requirements.txt                Laufzeitabhängigkeiten
pyproject.toml                  Paket-, Hatch-, Lint- und Testkonfiguration
```

## Erweiterungsarchitektur

HmWz ist das neutrale Botgrundgerüst. Module und Erweiterungen liefern ihre
Fachbeiträge über `ModuleDescriptor` und `ModuleRegistry`: Commands,
Konfiguration, I18n, API-Router, Emojis, Datenbankmodelle und Snapshot-Prozessoren.
Deaktivierte Beiträge werden nicht geladen oder in Registry, API, Emoji-,
Datenbank- oder Command-Struktur aufgenommen.

Die Hades-Star-Erweiterung wird ausschließlich über den Descriptor-Schlüssel
`hs` aktiviert. Eine leere Erweiterungsliste startet HmWz mit dem Kern-Descriptor
und ohne spielspezifische Modelle, API-Routen oder Emojis. Das Paket
`hmwz.hm_models` existiert nicht mehr; Fachmodelle liegen in ihren Modulen.

Der Produktions-Migrationsstand wird über Alembic verwaltet. Aktive
Datenbankbeiträge ergänzen die HmWz-Core-Metadata, während Migrationen mit der
gemeinsamen Alembic-Revision kompatibel bleiben.

## Mitwirken

Die Entwicklungsumgebung und die Tests sind in der
[Installationsanleitung](INSTALLATION.md#entwicklungsumgebung-und-tests)
beschrieben.

## Lizenz

Dieses Projekt steht unter der MIT-Lizenz. Siehe [`LICENSE`](LICENSE).
