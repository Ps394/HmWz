# Arbeitsauftrag: HmWz-Erweiterungsvertrag und Modulregistrierung

## Zweck

HmWz erhält einen expliziten Vertrag, über den Module und Erweiterungen ihre
Beiträge deklarieren. Paketimport-Seiteneffekte, feste Core-Imports und eine
globale, implizite Klassenliste werden entfernt.

## Ausgangslage

Aktuell registriert `@register` Modulklassen in einer globalen Liste. I18n
registriert Kataloge beim Paketimport. Der Client importiert konkrete
Command-Gruppen namentlich.

## Voraussetzungen

Keine. Dies ist der Basistask für die weitere Aufteilung.

## Auftrag

1. Einen typisierten `ModuleDescriptor` oder gleichwertigen Erweiterungsvertrag
   einführen.
2. Den Descriptor um Beiträge für folgende Flächen ergänzen:
   - Modul-Factory und Lifecycle,
   - Commands,
   - Konfiguration,
   - I18n,
   - API,
   - Emojis,
   - Datenbankmodelle und Migrationen,
   - Snapshot-Provider und Processor.
3. Optionale Beiträge so modellieren, dass ein Modul nicht jede Fläche
   bereitstellen muss.
4. Stabilen Modulschlüssel, Anzeigenamen, Version und Abhängigkeiten definieren.
5. Eine Registry einführen, die Descriptoren statt fertiger Fachklassen verwaltet.
6. Doppelte Modulschlüssel, kollidierende Beiträge und fehlende
   Modulabhängigkeiten als Konfigurationsfehler behandeln.
7. Einen expliziten Bootstrap-Punkt vorsehen, an dem die HmWz-Anwendung
   aktivierte Descriptoren anmeldet.
8. Bestehende Module schrittweise über den Vertrag anbinden, ohne dieses Task
   mit API-, Emoji- oder DB-Fachmigrationen zu überladen.

## Typische Betroffene Pfade

- `src/hmwz/modules/protocols.py`
- `src/hmwz/modules/registry.py`
- `src/hmwz/modules/manager.py`
- `src/hmwz/modules/module.py`
- `src/hmwz/modules/__init__.py`
- betroffene Modul-`__init__.py`
- `test/test_module_manager.py`

## Randbedingungen

- Der HmWz-Kern darf keine `hs.*`-Klasse importieren.
- Keine Registrierung darf nur dadurch erfolgen, dass ein Paket importiert
  wird.
- Die bestehende guildbezogene Instanziierung bleibt erhalten.
- Bereits vorhandene Lifecycle-Protokolle dürfen erweitert, aber nicht
  unnötig ersetzt werden.
- Modulbeiträge müssen testbar sein, ohne einen Discord-Prozess zu starten.

## Akzeptanzkriterien

- Ein Descriptor kann ein Modul ohne Import-Seiteneffekt vollständig
  beschreiben.
- Die Registry akzeptiert HmWz-Module und externe Erweiterungen über denselben
  Vertrag.
- HmWz kann einen Descriptor mit nur einem Testmodul laden.
- Doppelte Modulschlüssel und Beitragsschlüssel führen zu einem sichtbaren
  Fehler.
- Modulabhängigkeiten werden vor dem Clientstart geprüft.
- Der Client muss nicht namentlich wissen, wie ein Erweiterungsmodul heißt.

## Validierung

- `hatch run pytest -o addopts='' -q test/test_module_manager.py`
- Neue Tests für Descriptorregistrierung, Kollisionen und Abhängigkeiten.
- Architekturprüfung: Registry- und Managercode importiert keine konkreten
  Fachmodule.

## Nicht Bestandteil

Die fachliche Verlagerung von API, Emoji-Assets, I18n-Katalogen oder
DB-Modellen erfolgt in den nachfolgenden Tasks. Die finale Clientverdrahtung
erfolgt in Task 06.
