# Arbeitsauftrag: Leeres `hm_models`-Paket entfernen

## Zweck

Das leere, ungenutzte Paket `src/hmwz/hm_models` wird entfernt, damit keine
unklare zweite Modellschicht fortbesteht.

## Voraussetzungen

- Task 05 ist abgeschlossen oder die neue Modellzuordnung ist festgelegt.

## Auftrag

1. Alle Referenzen auf `hmwz.hm_models` suchen.
2. Das Paket `src/hmwz/hm_models` vollständig löschen.
3. Packaging- oder Werkzeugkonfigurationen prüfen, falls sie das Paket explizit
   nennen.
4. Sicherstellen, dass Fachmodelle weiterhin in ihren jeweiligen Modulen liegen.
5. Keine neue Sammelschicht oder Ersatzdatei für `hm_models` anlegen.

## Betroffene Pfade

- `src/hmwz/hm_models/**`
- Referenzen im Repository

## Randbedingungen

- Keine Modelle aus anderen Paketen in `hm_models` verschieben.
- Keine fachfremden Umbenennungen.
- Die Aufgabe bleibt ein reiner Bereinigungsauftrag.

## Akzeptanzkriterien

- `src/hmwz/hm_models` existiert nicht mehr.
- Es gibt keine Imports oder Konfigurationsverweise auf `hmwz.hm_models`.
- Build, Import und relevante Tests funktionieren weiterhin.

## Validierung

- Repository-Suche nach `hmwz.hm_models` und `hm_models`.
- Python-Build oder Importprüfung des Pakets.
- Die für die aktuelle Änderung relevante Testsuite.

## Kontrollergebnis

Stand: 2027-01-01

**Status: abgeschlossen.**

- `src/hmwz/hm_models` existiert nicht mehr. Die Löschung des früheren
  `__init__.py` ist im Arbeitsbaum sichtbar.
- Es gibt keine produktiven Imports, Packaging- oder Werkzeugkonfigurationen
  für `hmwz.hm_models`.
- Der Architekturtest enthält den Begriff ausschließlich als
  Kontrollbedingung. Dokumentationsverweise beschreiben die erfolgte
  Entfernung.
- Fachmodelle liegen nun in den jeweiligen Modulen unter
  `modules/<modul>/models` und sind durch eigene `persistence.py`-Dateien
  beziehungsweise entsprechende Modellsourcen gekapselt.
- `import hmwz` ist erfolgreich.
- `hmwz.hm_models` ist über `importlib.util.find_spec` nicht auffindbar.

Ausgeführte Prüfung:

```text
hatch run pytest -o addopts='' -q \
  test/test_hmwz_architecture.py::test_hm_models_package_and_references_are_removed
```

Ergebnis: `1 passed`. Zwei vorhandene Deprecation-Warnungen zu
`asyncio.WindowsSelectorEventLoopPolicy` und der pytest-asyncio-Konfiguration
betreffen Task 08 nicht.

Die vollständige Testsuite wurde für diese Kontrollprüfung nicht ausgeführt.
