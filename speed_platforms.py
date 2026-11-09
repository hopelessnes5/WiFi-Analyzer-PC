"""Fetch current 2ip.io speed test platforms from its public speed page.

The page embeds IP2.platforms and IP2.mapMarkers as JSON-compatible arrays.
Only the 2ipcore.com WSS measurement endpoints are accepted; a failed fetch
falls back to a previously validated cached list or bundled offline seeds.
No cookies, IP address or full HTML are persisted.
"""
import datetime
import json
from pathlib import Path
import re
import threading
import time
import urllib.request

SPEED_PAGE = 'https://2ip.io/ru/speed/'
TTL = 30 * 60
MAX_PAGE = 2_000_000
ALLOWED_WS = re.compile(r'^wss://server-(\d+)\.2ipcore\.com:(8001|8002)/ws$', re.I)


def _json_array(page, key):
    match = re.search(r'\b' + re.escape(key) + r'\s*:\s*(\[)', page)
    if not match:
        raise ValueError('2ip.io не опубликовал поле ' + key)
    data, _ = json.JSONDecoder().raw_decode(page[match.start(1):])
    if not isinstance(data, list):
        raise ValueError('Некорректный формат ' + key)
    return data


def validate(items):
    result, seen = [], set()
    for record in items[:600] if isinstance(items, list) else []:
        if not isinstance(record, dict):
            continue
        id_ = str(record.get('id', ''))
        url = record.get('url')
        if not id_.isdigit() or not isinstance(url, str):
            continue
        match = ALLOWED_WS.fullmatch(url)
        if not match or match.group(1) != id_ or id_ in seen:
            continue
        seen.add(id_)
        result.append({'id': id_, 'url': url, 'city': str(record.get('city') or 'Город не указан')[:90],
                       'name': str(record.get('name') or '2ip.io')[:90]})
    return result


def parse_page(html):
    platforms = _json_array(html, 'platforms')
    markers = _json_array(html, 'mapMarkers')
    cities = {str(m.get('cityId')): str(m.get('name') or '')[:90]
              for m in markers if isinstance(m, dict) and m.get('cityId')}
    items = [{'id': p.get('id'), 'url': p.get('url'),
              'city': cities.get(str(p.get('cityId')), 'Город не указан'),
              'name': p.get('adTitle') or '2ip.io'}
             for p in platforms if isinstance(p, dict)]
    good = validate(items)
    if len(good) < 3:
        raise ValueError('На странице 2ip.io недостаточно допустимых площадок')
    return good


class SpeedPlatforms:
    def __init__(self, bundled_file, cache_file, fetch=None, clock=None):
        self.bundled_file = Path(bundled_file)
        self.cache_file = Path(cache_file)
        self.fetch = fetch or self._fetch
        self.clock = clock or time.time
        self.lock = threading.Lock()
        self.live = None
        self.last_attempt = 0
        self.last_success = 0
        self.error = None

    @staticmethod
    def _fetch():
        req = urllib.request.Request(SPEED_PAGE, headers={
            'User-Agent': 'Mozilla/5.0 (compatible; WiFiAnalyzerPC/1.8; local user agent)',
            'Accept': 'text/html', 'Accept-Language': 'ru,en;q=0.8'})
        with urllib.request.urlopen(req, timeout=8) as response:
            if response.geturl().split('?')[0] != SPEED_PAGE:
                raise ValueError('Неожиданное перенаправление сайта 2ip.io')
            body = response.read(MAX_PAGE + 1)
            if len(body) > MAX_PAGE:
                raise ValueError('Страница 2ip.io превышает допустимый размер')
            return body.decode('utf-8', 'replace')

    def _disk(self):
        try:
            value = json.loads(self.cache_file.read_text(encoding='utf-8'))
            servers = validate(value.get('servers'))
            if servers:
                return servers, value.get('updated_at')
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return None, None

    def get(self, force=False):
        with self.lock:
            now = self.clock()
            if self.live is not None and not force and now - self.last_attempt < TTL:
                return self._result(self.live, 'live', self.last_success)
            if self.live is None and not force and self.last_attempt and now - self.last_attempt < 90:
                cached, ts = self._disk()
                return self._result(cached or self._bundled(), 'cache' if cached else 'fallback', ts)
            self.last_attempt = now
            try:
                servers = parse_page(self.fetch())
                self.live = servers
                self.last_success = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat()
                self.error = None
                try:
                    self.cache_file.parent.mkdir(exist_ok=True, parents=True)
                    temp = self.cache_file.with_suffix('.tmp')
                    temp.write_text(json.dumps({'updated_at': self.last_success, 'servers': servers}, ensure_ascii=False), encoding='utf-8')
                    temp.replace(self.cache_file)
                except OSError:
                    pass
                return self._result(servers, 'live', self.last_success)
            except Exception as exc:
                self.error = str(exc)[:160]
                cached, ts = self._disk()
                return self._result(cached or self._bundled(), 'cache' if cached else 'fallback', ts)

    def _bundled(self):
        try:
            return validate(json.loads(self.bundled_file.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            return []

    def _result(self, servers, source, updated_at):
        return {'servers': servers, 'source': source, 'updated_at': updated_at,
                'count': len(servers), 'error': self.error, 'ttl_seconds': TTL}
