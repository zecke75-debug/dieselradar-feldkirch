"""DieselRadar Feldkirch: same-origin web server and upstream proxy, Python stdlib only."""
import csv
import io
import json
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DB = ROOT / 'dieselradar.sqlite3'
LAT, LON = 47.237, 9.598
PORT = int(os.environ.get('PORT', '8080'))
UPSTREAM = os.environ.get('ECONTROL_URL', 'https://api.e-control.at/sprit/1.0/api/search/gas-stations/by-address')
HISTORY_URL = os.environ.get('HISTORY_CSV_URL', 'https://spritpreisverlauf.at/daten/spritpreise-oesterreich-taeglich.csv')
CACHE_SECONDS = 600
lock = threading.Lock()
cache = {}


def distance(lat, lon):
    a, b, c, d = map(math.radians, (LAT, LON, lat, lon))
    x = math.sin((c-a)/2)**2 + math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 12742 * math.asin(min(1, math.sqrt(x)))


def get(url):
    req = Request(url, headers={'User-Agent': 'DieselRadar-Feldkirch/2.1 (personal price dashboard)', 'Accept': 'application/json,text/csv,*/*'})
    with urlopen(req, timeout=18) as res:
        data = res.read(8_000_001)
        if len(data) > 8_000_000:
            raise ValueError('Upstream response too large')
        return data


def cached(key, fn):
    with lock:
        old = cache.get(key)
        if old and time.time()-old[0] < CACHE_SECONDS:
            return old[1]
    data = fn()
    with lock:
        cache[key] = (time.time(), data)
    return data


def extract_price(station):
    for p in station.get('prices') or []:
        if str(p.get('fuelType', '')).upper() == 'DIE' or 'diesel' in str(p.get('label', '')).lower():
            try:
                n = float(p['amount'])
                if 0.5 <= n <= 5:
                    return n
            except (TypeError, ValueError, KeyError):
                pass
    return None


def stations():
    url = UPSTREAM + '?' + urlencode({'latitude': LAT, 'longitude': LON, 'fuelType': 'DIE', 'includeClosed': 'false'})
    raw = json.loads(get(url))
    if not isinstance(raw, list):
        raise ValueError('Unexpected E-Control response format')
    output = []
    for s in raw:
        loc = s.get('location') or {}
        try:
            lat, lon = float(loc['latitude']), float(loc['longitude'])
            d = distance(lat, lon)
        except (KeyError, TypeError, ValueError):
            continue
        if d > 15:
            continue
        output.append({'name': str(s.get('name') or 'Tankstelle'), 'address': str(loc.get('address') or ''),
                       'city': str(loc.get('city') or ''), 'distance': round(d, 2),
                       'price': extract_price(s), 'open': s.get('open'), 'latitude': lat, 'longitude': lon})
    with sqlite3.connect(DB) as con:
        con.executemany('INSERT INTO snapshots (timestamp, name, latitude, longitude, price) VALUES (?,?,?,?,?)',
                        [(datetime.now(timezone.utc).isoformat(), s['name'], s['latitude'], s['longitude'], s['price'])
                         for s in output if s['price'] is not None])
    return {'stations': output, 'updated_at': datetime.now(timezone.utc).isoformat(), 'source': 'E-Control'}


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, kind='application/json; charset=utf-8'):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        route = urlsplit(self.path)
        try:
            if route.path in ('/', '/index.html'):
                return self.respond(200, (ROOT/'index.html').read_bytes(), 'text/html; charset=utf-8')
            if route.path in ('/manifest.webmanifest', '/sw.js', '/icon-192.png', '/icon-512.png'):
                kinds = {'/manifest.webmanifest':'application/manifest+json', '/sw.js':'application/javascript; charset=utf-8', '/icon-192.png':'image/png', '/icon-512.png':'image/png'}
                return self.respond(200, (ROOT/route.path.lstrip('/')).read_bytes(), kinds[route.path])
            if route.path == '/api/health':
                return self.respond(200, json.dumps({'status': 'ok'}))
            if route.path == '/api/stations':
                params = parse_qs(route.query)
                try:
                    radius = float(params.get('radius', ['15'])[0])
                except ValueError:
                    return self.respond(400, json.dumps({'error': 'Invalid radius'}))
                if not math.isfinite(radius) or not 1 <= radius <= 15:
                    return self.respond(400, json.dumps({'error': 'Radius must be 1..15 km'}))
                data = cached('stations', stations)
                filtered = {**data, 'stations': [s for s in data['stations'] if s['distance'] <= radius]}
                return self.respond(200, json.dumps(filtered, ensure_ascii=False))
            if route.path == '/api/history':
                data = cached('history', lambda: get(HISTORY_URL))
                return self.respond(200, data, 'text/csv; charset=utf-8')
            if route.path == '/api/snapshots':
                with sqlite3.connect(DB) as con:
                    rows = con.execute('SELECT timestamp,name,latitude,longitude,price FROM snapshots ORDER BY timestamp DESC LIMIT 500').fetchall()
                return self.respond(200, json.dumps([dict(zip(('timestamp','name','latitude','longitude','price'), r)) for r in rows], ensure_ascii=False))
            self.respond(404, json.dumps({'error': 'Not found'}))
        except (HTTPError, URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            self.respond(502, json.dumps({'error': 'Upstream unavailable', 'detail': str(exc)}, ensure_ascii=False))
        except Exception as exc:
            print('Internal error:', repr(exc), flush=True)
            self.respond(500, json.dumps({'error': 'Internal server error'}))


def init_db():
    with sqlite3.connect(DB) as con:
        con.execute('CREATE TABLE IF NOT EXISTS snapshots (timestamp TEXT NOT NULL, name TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, price REAL NOT NULL)')
        con.execute('CREATE INDEX IF NOT EXISTS idx_snapshots_time ON snapshots(timestamp)')


if __name__ == '__main__':
    init_db()
    print(f'DieselRadar: http://localhost:{PORT}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
