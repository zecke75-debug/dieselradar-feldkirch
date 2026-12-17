# DieselRadar Feldkirch: Web-App + Datenschnittstelle

## Starten

Python 3.9+ erforderlich. Keine zusätzlichen Python-Pakete nötig.

```bash
python server.py
```

Danach `http://localhost:8080` im Browser öffnen. Für Nutzung am Handy muss der Server im lokalen Netzwerk erreichbar sein oder auf einem HTTPS-Webhosting laufen.

## Endpunkte

- `GET /api/health`: Serverstatus
- `GET /api/stations?radius=15`: E-Control-Dieselpreise für Feldkirch + 15 km (Luftlinie)
- `GET /api/history`: historische CSV von Spritpreisverlauf.at
- `GET /api/snapshots`: letzte 500 lokal archivierte Einzelstationspreise

## Daten und Einschränkungen

- Offizielle E-Control API: https://api.e-control.at/sprit/1.0/api-docs?group=public-api
- Historische Quelle: https://spritpreisverlauf.at/de/methodik (CC BY 4.0, Datenbasis E-Control)
- Die historischen CSV-Daten sind Tageswerte für Vorarlberg, nicht für Feldkirch allein.
- Die E-Control-Suche liefert nicht unbedingt alle Tankstellen und nicht für alle Stationen Preise.
- Die Anwendung verwendet einen 10-Minuten-Cache. Snapshots werden bei erfolgreichen Liveabrufen in SQLite gespeichert. Für kontinuierliche historische Einzelstationsdaten muss der Server regelmäßig abgerufen werden (z. B. per Cron-Aufruf von `/api/stations`).
- Die Upstream-Adressen sind per `ECONTROL_URL` und `HISTORY_CSV_URL` konfigurierbar. Die tatsächliche Erreichbarkeit und das API-Antwortschema müssen auf dem Zielserver geprüft werden.
- Bei CORS-Problemen übernimmt der lokale Server den Abruf, statt dass der Browser direkt auf fremde Domains zugreift.
- Nur für private Nutzung vorgesehen; vor öffentlicher Bereitstellung Rate-Limits, Zugriffsschutz und Nutzungsbedingungen der Datenanbieter prüfen.

## Beispiel: täglicher Abruf (Linux cron)

`0 7,12,18 * * * curl -fsS http://localhost:8080/api/stations?radius=15 >/dev/null`

Das ist kein Ersatz für eine professionelle Zeitreihen-Datenbank und keine Garantie für einen Preisabruf.

## Als Handy-App installieren (PWA)

1. Den Server auf einer **HTTPS-Adresse** veröffentlichen. Für einen Test auf demselben Computer ist `http://localhost:8080` ausreichend; für ein anderes Handy im WLAN reicht unverschlüsseltes HTTP in der Regel nicht für die PWA-Installation.
2. **Android (Chrome/Edge):** Seite öffnen und „App installieren“ wählen, alternativ Browsermenü → „Zum Startbildschirm hinzufügen“.
3. **iPhone (Safari):** Seite öffnen → Teilen → „Zum Home-Bildschirm“ → „Hinzufügen“.
4. Die installierte App startet ohne Browserleiste. Die Oberfläche wird für Offline-Nutzung zwischengespeichert. Livepreise und aktuelle Prognosedaten erfordern Internetzugriff.

Die Installation ist vorbereitet, aber die Veröffentlichung auf einem HTTPS-Server ist nicht Bestandteil des Pakets.

## Kostenlos auf Render veröffentlichen

1. Erstelle ein GitHub-Konto (falls nötig) und ein neues Repository, z. B. `dieselradar-feldkirch`.
2. Lade die Dateien **aus diesem Ordner** ins Wurzelverzeichnis des Repositories hoch: `server.py`, `index.html`, `manifest.webmanifest`, `sw.js`, beide Icons und `render.yaml`. Keine SQLite-Datenbank hochladen.
3. Melde dich auf https://dashboard.render.com/ an und wähle **New → Blueprint**. Verbinde dein GitHub-Repository und bestätige den kostenlosen Service aus `render.yaml`.
4. Nach erfolgreichem Deployment zeigt Render die **tatsächliche HTTPS-Adresse** deiner App an. Sie endet typischerweise auf `.onrender.com`; der konkrete Name wird erst bei der Bereitstellung vergeben.
5. Öffne diese Adresse auf dem iPhone in Safari → Teilen → Zum Home-Bildschirm → Hinzufügen.
6. Prüfe auf der Seite, ob Livepreise und historische Daten tatsächlich geladen werden. Die Upstream-Datenquellen konnten in der Entwicklungsumgebung nicht live getestet werden.

**Grenzen:** Der kostenlose Render-Webservice schläft nach 15 Minuten Inaktivität und kann beim Aufwachen etwa eine Minute benötigen. Die lokale SQLite-Datenbank ist auf dem kostenlosen Hosting nicht dauerhaft gespeichert. Für dauerhafte Preisarchive ist eine externe Datenbank erforderlich.
