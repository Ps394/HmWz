# Arbeitsauftrag: HmWz-Emojis um Modulpakete erweitern

## Zweck

HmWz behält Emoji-Upload, Validierung, Auflösung und Unicode-Fallback. Module
liefern ihre fachlichen Assets und Symboldefinitionen selbst.

## Voraussetzungen

- Tasks 00 und 01 sind abgeschlossen.
- Der Erweiterungsdescriptor besitzt einen Emoji-Beitrag.

## Auftrag

1. Einen `EmojiPack` oder gleichwertigen Beitrag definieren mit:
   - stabilem Symbolnamen,
   - Fallback,
   - Assetpfad,
   - Aliasnamen,
   - Refresh-Regel,
   - Besitzer beziehungsweise Modulschlüssel.
2. Den Uploader so ändern, dass er Assets aus mehreren Paketbeiträgen
   verarbeitet.
3. Im HmWz-Kern nur technische beziehungsweise HmWz-eigene UI-Symbole
   belassen.
4. QS-, Credit-, Crystal- und weitere fachliche Assets aus
   `src/hmwz/emojis/assets` entfernen und in die Module verschieben.
5. QS-spezifische Alias- und Refresh-Regeln aus `uploader.py` entfernen.
6. Kollisionen zwischen Symbol- und Assetnamen beim Aggregieren melden.
7. Deaktivierte Module dürfen weder Assets lesen noch Emoji-Namen reservieren.
8. Bestehende Resolver-Aufrufe schrittweise auf die aggregierte Registry
   umstellen.

## Typische Betroffene Pfade

- `src/hmwz/emojis/**`
- `src/hmwz/ui/messages.py`
- fachliche Aufrufer in `src/hmwz/modules/**`
- `test/test_emojis.py`

## Randbedingungen

- Der HmWz-Uploader kennt keine QS-, Credit- oder Crystal-Semantik.
- Discord-Emoji-Auflösung bleibt client- und guildbezogen.
- Ungültige Bilder, Duplikate und Uploadfehler bleiben sichtbar.
- Ein Emoji-Upload darf kein Modul durch versteckte globale Daten aktivieren.
- Credit- und Crystal-Emojis gehören zum Pack `hs.donation` der
  Hades-Star-Erweiterung. Das generische Donation-Modul registriert dieses
  Pack nicht. Lazy Referenzen müssen auf vorhandene Module zeigen.

## Akzeptanzkriterien

- Der HmWz-Kern funktioniert mit einem leeren oder generischen Emoji-Pack.
- Ein Testmodul kann Assets und Fallbacks als Beitrag registrieren.
- Hades-Star-Emojis werden nur mit aktivierter Erweiterung geladen.
- Symbol- und Assetkollisionen werden vor dem Upload erkannt.
- Bestehende Emoji-Fallbacks bleiben funktional.

## Validierung

- `hatch run pytest -o addopts='' -q test/test_emoji_contributions.py test/test_extension_contract.py`
- Den vollständigen gebündelten Bootstrap mit und ohne `hs` prüfen.
- Neue Tests für mehrere Pack-Beiträge, deaktivierte Packs und Kollisionen.
- Test ohne Fachassets im HmWz-Kernpaket.

## Nicht Bestandteil

Die finale Start- und Shutdown-Verdrahtung des Emoji-Dienstes erfolgt in
Task 06.
