# Arbeitsauftrag: HmWz-I18n als Erweiterungsbeitrag finalisieren

## Zweck

Die bestehende I18n-Implementierung wird als Referenzmechanismus für
Erweiterungen vervollständigt. Kataloge werden explizit über den
Erweiterungsvertrag geladen.

## Voraussetzungen

- Task 00 ist abgeschlossen.

## Auftrag

1. I18n-Beiträge Teil des Erweiterungsdescriptors machen.
2. Paketimport-Seiteneffekte durch explizite Katalogregistrierung ersetzen.
3. Die I18n-Registry darf weiterhin Command- und Runtime-Kataloge zusammenführen.
4. HmWz-Kernkataloge nur für HmWz-Kerntexte verwenden.
5. Kerntexte mit `wz.`-, `qs.`- oder `account.`-Prefix prüfen und fachlich
   verschieben oder in einen HmWz-Namespace umbenennen.
6. Namespaces pro Modul und Erweiterung validieren.
7. Doppelte Sprachschlüssel und Katalogkollisionen beim Bootstrap fehlschlagen
   lassen.
8. Sprachvollständigkeit pro aktivem Beitrag prüfen.
9. Bestehende HmWz-About-, Purge- und Fehlertexte unter einen klaren
   HmWz-Namespace bringen.

## Typische Betroffene Pfade

- `src/hmwz/i18n/**`
- `src/hmwz/client/commands/**`
- `src/hmwz/modules/**/i18n/**`
- `src/hmwz/modules/**/__init__.py`
- `test/test_i18n_loader.py`

## Randbedingungen

- Der Loader bleibt unabhängig von den konkreten Erweiterungen.
- Hades-Star-Kataloge bleiben im `hs`-Bereich.
- Fehlende Übersetzungen werden nicht stillschweigend als erfolgreich behandelt.
- Bestehende Command-Keys müssen kompatibel migriert oder in einem Schritt
  vollständig aktualisiert werden.

## Akzeptanzkriterien

- Kein Modul ruft I18n-Registrierung als Import-Seiteneffekt auf.
- Aktivierte Descriptoren laden ihre Kataloge.
- Deaktivierte Erweiterungen laden keine Kataloge.
- HmWz-Kernkataloge enthalten keine Hades-Star-Fachtexte.
- Die Namensräume von HmWz, QS, WZ und Account sind überschneidungsfrei.
- Vorhandene Deutsch- und Englischtests bleiben bestehen und werden erweitert.

## Validierung

- `hatch run pytest -o addopts='' -q test/test_i18n_loader.py`
- Tests für Descriptor-basierte Katalogladung.
- Test für doppelte Schlüssel und fehlerhafte Sprachabdeckung.

## Nicht Bestandteil

API-, Emoji- und DB-Beiträge werden separat umgesetzt.
