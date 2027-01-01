---
name: hmwz-extension-contract
description: Regeln für HmWz-Moduldeskriptoren, Beitragsschlüssel, Abhängigkeiten und den expliziten Modul-Bootstrap.
---

# HmWz-Erweiterungsvertrag

## Zweck

Bei Änderungen an der Modulkomposition `ModuleDescriptor`, `ModuleRegistry` und
den explizit aktivierten Modulen konsistent verwenden.

## Kontext

- Der Vertrag liegt in `src/hmwz/modules/protocols.py`.
- Registrierung, Kollisionserkennung und Bootstrap liegen in
  `src/hmwz/modules/registry.py`.
- `src/hmwz/modules/manager.py` erzeugt Guild-Instanzen ausschließlich aus
  aktivierten Deskriptoren.
- `src/hmwz/modules/bundled.py` enthält ausschließlich den HmWz-Core-Descriptor.
- `src/bot.py` ist der Application-Composition-Root und wählt gebündelte
  Erweiterungen ausdrücklich aus.
- `src/hs/descriptor.py` besitzt den lazy aufgebauten Hades-Star-Descriptor.

## Technische Regeln

- Fachmodule registrieren sich nicht durch Decorator oder Paketimport.
- Bootstrap-Code übergibt aktivierte Deskriptoren explizit an
  `bootstrap_modules`.
- Modulschlüssel, Anzeigename, Version und Abhängigkeiten sind Teil des
  Deskriptors.
- Jeder Beitragsbereich ist optional: Commands, Konfiguration, I18n, API,
  Emojis, DB-Modelle, DB-Migrationen, Snapshot-Provider und Snapshot-Processor.
- Beitragsschlüssel sind innerhalb derselben Beitragsfläche eindeutig.
- Konfigurationsbeiträge verwenden `ConfigurationContribution` mit einem
  `ConfigurationSchema` oder einer lazy `module:attribute`-Referenz. Das Schema
  enthält Defaults und optionale Validierung.
- Aktivierte Erweiterungskonfiguration wird ausschließlich unter dem
  Namenraum `extensions.<contribution-key>` aufgelöst. Legacy-Pfade werden im
  Beitrag deklariert und nur beim Start der zugehörigen Erweiterung zugeordnet.
- Unbekannte Felder, doppelte Konfigurationsnamensräume und Konfigurationen
  deaktivierter Module führen zu einem kontrollierten `ConfigurationError`.
- `hmwz.configuration` enthält ausschließlich neutrale HmWz-Defaults und darf
  keine fachlichen Erweiterungsdefaults kennen.
- Fehlende Abhängigkeiten und Zyklen werden vor dem Clientstart als
  `ModuleConfigurationError` gemeldet.
- Lazy Modulreferenzen verwenden `module:attribute`; Fachpakete werden erst
  beim Erzeugen einer Guild-Instanz importiert.
- I18n-Kataloge werden als `Contribution[I18nCatalog]` mit einem eindeutigen
  Namespace im Descriptor deklariert.
- `bootstrap_modules` prüft I18n-Sprachabdeckung, Namespaces, Schlüssel und
  Katalogkollisionen vollständig, bevor die Registry und globale Kataloge
  atomar erweitert werden.
- `de` und `en` sind für jeden aktiven Command- und Runtime-Katalog vollständig
  erforderlich; zusätzliche Sprachen müssen innerhalb des Beitrags ebenfalls
  dieselben Schlüssel enthalten.
- Modulpakete registrieren Kataloge nicht mehr als Import-Seiteneffekt.
- Der Client erhält eine Registry über Dependency Injection; leere Registries
  sind gültig.
- Emoji-Beiträge verwenden `EmojiPack` und `EmojiSymbol`: Modulbesitzer,
  stabiler Symbolname, Fallback, Aliasse, optionale Assetdatei und Refresh-Regel.
- Emoji-Packs werden im Descriptor als lazy `module:attribute`-Referenz
  deklariert und erst für aktivierte Module aufgelöst.
- `prepare_emoji_contributions` validiert aktive Packs vor dem Clientstart und
  weist doppelte Packs, Symbol-/Aliasnamen, Fallbacks und Discord-Assetnamen
  ab. Der Uploader liest ausschließlich Assets der aktiven Emoji-Registry.
- API-Beiträge werden als `ApiRouterContribution` in `descriptor.api`
  deklariert. Sie enthalten einen Router oder eine lazy
  `module:attribute`-Routerfactory, Prefix, Tags, Berechtigungen und optional
  zusätzliche FastAPI-Abhängigkeiten.
- `ApiRouterRegistry` registriert ausschließlich Beiträge aktivierter
  Deskriptoren, verweigert unbekannte Beitragstypen und doppelte Prefixe und
  meldet ungültige lazy Routerreferenzen beim App-Start.
- `hmwz.api.app` enthält nur FastAPI-Infrastruktur, Authentifizierung und
  `/health`; fachliche Router wie QS liegen in ihrem Hades-Star-Modul.
- FastAPI und Uvicorn werden nur für die aktivierte API geladen bzw. gestartet.
- `Client` registriert Commands ausschließlich aus den aktiven Descriptoren.
  Die HmWz-eigenen Commands werden über einen separaten Core-Descriptor durch
  denselben Mechanismus beigesteuert.
- Erweiterungsinterne Command-Domänen dürfen Beiträge vorbereiten, aber nicht
  beim Import selbst registrieren. Innerhalb von QS liefern
  `commands/eruption` und `commands/donation` getrennte Command-Tupel;
  `QsGroup` ist die einzige Stelle, die diese Tupel unter `/hs qs` mit
  `add_command` zusammensetzt. Dadurch bleibt die Discord-Gruppentiefe
  unverändert und spätere Rush-Commands entstehen ohne zweite Command-Quelle.
- QS-interne Unterdomänen werden als Kinddienste des `QsModule` zusammengesetzt.
  Der QS-Rush-Dienst besitzt eigene `hs_qs_donation_*`-Modelle, Repository,
  UI, Snapshots und Commands; produktive QS-Quellen dürfen nicht von
  `hs.donation` abhängen.
- Die QS-Eruption ist die kanonische Zeitquelle für Rush-Zielzeitpunkte.
  `/hs qs setup` darf Rush erst nach einer Eruptionskonfiguration öffnen;
  Legacy-Rushdaten verwenden ihr migriertes Ziel nur als Übergangsfallback.
- Credit-Spenden gehören ausschließlich zum `hs.fs`-Submodul. FS besitzt
  eigene `/hs fs`-Commands, `hs_fs_*`-Modelle, I18n, Emojis und Snapshots.
  Das frühere gemeinsame `hs.donation`-Paket darf produktiv weder importiert
  noch im Descriptor oder in `HadesStarModule.submodules` registriert werden.
- Guild-Module erhalten ihre gemeinsamen Dienste über `ApplicationContext`;
  Datenbankzugriffe erfolgen über `context.database`, nie über private
  Clientattribute.
- Optionale Dienste werden nur nach erfolgreicher Konfiguration geladen und
  dürfen bei deaktivierter API, deaktivierten Emoji-Packs oder deaktiviertem
  Monitoring nicht starten.
- Snapshot-Processor werden guildbezogen aus `snapshot_processors` aufgelöst
  und erst mit der passenden Modulinstanz an den `SnapshotService` gebunden.
  Doppelte Modul-/Payload-Zuordnungen werden abgewiesen.
- Die Hades-Star-Erweiterung liegt als eigenständiges Top-Level-Paket unter
  `src/hs` und wird ausschließlich über den Descriptor-Schlüssel `hs`
  aktiviert.
- Account, QS, WZ, Registration und Donation sind fachliche Submodule dieser
  Erweiterung; HmWz enthält dafür keine eigenständigen Moduldeskriptoren.
- `hs` ist über `CompositeModuleProtocol` eine neutrale Guild-Komposition.
  Der HmWz-Manager löst konkrete Submodultypen rekursiv auf, ohne `hs` zu
  importieren.
- HmWz-Coreservices erhalten spielbezogene Accounts nur über den
  `AccountProvider`-Capability-Vertrag. Deaktiviertes `hs` darf keinen
  Account-Repositorytyp oder `hs.*`-Implementierungsimport laden.
- Die frühere Standardkonfiguration `registration + donation + hs` wird im
  Application-Composition-Root zu `hs` migriert. Teilkombinationen werden
  verständlich abgewiesen, weil ihre Funktionalität nicht eindeutig erhalten
  werden kann.
- Hatch-Wheels müssen `hmwz`, `hs` und das Top-Level-Modul `bot.py` sowie die
  Paketressourcen enthalten.

## Validierung

```powershell
hatch run pytest -o addopts='' -q test/test_extension_contract.py
hatch run pytest -o addopts='' -q test/test_i18n_contributions.py
hatch run pytest -o addopts='' -q test/test_configuration_contributions.py
hatch run pytest -o addopts='' -q test/test_api_contributions.py
hatch run pytest -o addopts='' -q test/test_emoji_contributions.py
hatch run pytest -o addopts='' -q test/test_client_composition.py
hatch run pytest -o addopts='' -q test/test_hmwz_architecture.py
hatch run ruff check src/hmwz/modules test/test_extension_contract.py
```

Zusätzlich muss die Architekturprüfung sicherstellen, dass Registry- und
Managercode keine konkreten `hs.*`-Klassen importiert.
Die Architekturtests in `test/test_hmwz_architecture.py` prüfen verbotene
Core-zu-`hs`-Imports, deaktivierte Fachbeiträge, künstliche Testmodule,
die Top-Level-Paketgrenze und die Entfernung des leeren `hmwz.hm_models`-Pakets.
Die Command-Komposition muss zusätzlich prüfen, dass die vollständigen
QS-Pfade genau einmal vorhanden sind und weiterhin unter `/hs qs` liegen.

## Offene Punkte

Eine spätere Aufteilung in eine separate Distribution ist nicht Bestandteil
der aktuellen Paketgrenze.
