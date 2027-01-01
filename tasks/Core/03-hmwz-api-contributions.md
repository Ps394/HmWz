# Arbeitsauftrag: HmWz-API um Modul-Router erweitern

## Zweck

HmWz stellt die technische API-Infrastruktur bereit. Fachmodule und
Erweiterungen liefern ihre eigenen Router, Schemas und Fehlerabbildungen.

## Voraussetzungen

- Tasks 00 und 01 sind abgeschlossen.
- Der Erweiterungsdescriptor besitzt einen API-Beitrag.

## Auftrag

1. `hmwz.api` auf HmWz-Infrastruktur begrenzen:
   - FastAPI-App,
   - Bearer-Authentifizierung,
   - `/health`,
   - Server-Lifecycle,
   - gemeinsame HTTP-Fehlerkonvention.
2. Einen `ApiRouterContribution` oder gleichwertigen Vertrag definieren.
3. Router nur für aktivierte Module beim App-Start registrieren.
4. Optionale API-Abhängigkeiten und den API-Server nur laden, wenn API
   konfiguriert beziehungsweise ein Clientbeitrag dies verlangt.
5. QS-Routen und QS-Schemas aus `src/hmwz/api` entfernen und als
   Hades-Star-Beitrag nach `hs/qs/api` vorbereiten.
6. API-Beiträge dürfen über Abstraktionen auf Module zugreifen, ohne HmWz mit
   einer konkreten `QsModule`-Klasse zu koppeln.
7. Prefix, Tags, Berechtigungen und Abhängigkeiten des Beitrags deklarativ
   halten.
8. Gleiches Verhalten bei Authentifizierung, HTTP-Statuscodes und Fehlermodellen
   wie bisher bewahren.

## Typische Betroffene Pfade

- `src/hmwz/api/app.py`
- `src/hmwz/api/server.py`
- `src/hmwz/api/schemas.py`
- neue API-Verträge oder Registries
- `src/hmwz/modules/hs/qs/**`
- `test/test_qs_module.py`

## Randbedingungen

- `hmwz.api.app` darf weder `QsModule` noch QS-Repositoryfehler importieren.
- Die Kern-API darf keine QS-, WZ-, Registrierungs- oder Donation-Schemas
  definieren.
- API-Routen eines deaktivierten Moduls sind nicht verfügbar.
- OpenAPI darf nur aktive Router und aktive Schemas enthalten.

## Akzeptanzkriterien

- HmWz-App startet mit Authentifizierung und Health-Endpunkt ohne `hs`.
- Ein Testmodul kann einen Router als Beitrag registrieren.
- QS-Endpunkte bleiben nach Aktivierung der Hades-Star-Erweiterung erhalten.
- Die Kern-API enthält keine direkten Hades-Star-Importe.
- Unbekannte oder doppelte Router-Prefixe werden beim Start gemeldet.

## Validierung

- Bestehende QS-API-Integrationstests.
- Neuer Test für eine leere Kern-App.
- Neuer Test für einen Test-Router und deaktivierten Router.
- OpenAPI- und Authentifizierungsprüfung.

## Nicht Bestandteil

Die finale Aktivierung der API-Beiträge im Client erfolgt in Task 06.
