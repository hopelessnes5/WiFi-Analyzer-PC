"""2ip.io speed-server catalogue: live-page refresh with offline snapshot import.

The public speed page contains its catalogue in IP2.platforms/mapMarkers.
No official stable list endpoint is assumed. HTML/ZIP imports are parsed in memory;
page cookies, visitor IP and API keys are never saved.
"""
import datetime
import io
import socket
import ssl
import urllib.error
import json
from pathlib import Path
import re
import threading
import time
import urllib.request
import zipfile

SPEED_PAGE = 'https://2ip.io/ru/speed/'
TTL = 30 * 60
MAX_PAGE = 2_000_000
MAX_UPLOAD = 4_000_000
SERVER_WS = re.compile(r'^wss://server-(\d+)\.2ipcore\.com:(\d{2,5})/ws$', re.I)
# Two partner-hosted measurement endpoints are explicitly listed in the supplied
# Nov 2026 snapshot; do not allow arbitrary hostname/port uploads.
PARTNER_WS = {'520': 'wss://speedtest-2ip.kovrov.net:8001/ws',
              '695': 'wss://2ip.nadym.tv:8001/ws'}


def _json_array(page, key):
    match = re.search(r'\b' + re.escape(key) + r'\s*:\s*(\[)', page)
    if not match:
        raise ValueError('2ip.io не опубликовал поле ' + key)
    data, _ = json.JSONDecoder().raw_decode(page[match.start(1):])
    if not isinstance(data, list):
        raise ValueError('Некорректный формат ' + key)
    return data


def safe_server(id_, url):
    if not id_.isdigit() or not isinstance(url,str): return False
    m=SERVER_WS.fullmatch(url)
    if m:
        port = int(m.group(2))
        return m.group(1)==id_ and 1024 <= port <= 65535
    return PARTNER_WS.get(id_) == url


def validate(items):
    result,seen=[],set()
    if not isinstance(items,list): return result
    for record in items[:600]:
        if not isinstance(record,dict): continue
        id_=str(record.get('id',''))
        url=record.get('url')
        if not safe_server(id_,url) or id_ in seen: continue
        seen.add(id_)
        result.append({'id':id_,'url':url,
                       'city':str(record.get('city') or 'Город не указан')[:90],
                       'name':str(record.get('name') or '2ip.io')[:90]})
    return result


def parse_page(html):
    platforms=_json_array(html,'platforms')
    markers=_json_array(html,'mapMarkers')
    cities={str(m.get('cityId')):str(m.get('name') or '')[:90]
            for m in markers if isinstance(m,dict) and m.get('cityId')}
    items=[{'id':p.get('id'),'url':p.get('url'),
            'city':cities.get(str(p.get('cityId')),'Город не указан'),
            'name':p.get('adTitle') or '2ip.io'}
           for p in platforms if isinstance(p,dict)]
    good=validate(items)
    if len(good)<3: raise ValueError('На странице 2ip.io недостаточно допустимых площадок')
    return good


def parse_import(raw, filename):
    """Consume raw saved HTML or Chrome's 'Webpage, complete' ZIP (no extraction)."""
    if not isinstance(raw,bytes) or len(raw)>MAX_UPLOAD or not raw:
        raise ValueError('Файл должен быть непустым, размером не более 4 МБ')
    if filename.lower().endswith('.zip'):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                candidates=[i for i in archive.infolist() if not i.is_dir()
                    and i.filename.lower().endswith(('.html','.htm')) and i.file_size<=MAX_PAGE]
                if not candidates: raise ValueError('В ZIP нет HTML-копии страницы 2ip.io')
                # Identify the page by its content, never extract archive paths.
                for entry in candidates[:20]:
                    with archive.open(entry) as stream:
                        data=stream.read(MAX_PAGE+1)
                    if len(data)>MAX_PAGE: continue
                    text=data.decode('utf-8','replace')
                    if 'IP2' in text and 'platforms:' in text and 'mapMarkers:' in text:
                        return parse_page(text)
                raise ValueError('В ZIP не найдена HTML-страница с каталогом площадок')
        except (zipfile.BadZipFile, RuntimeError) as exc:
            raise ValueError('Повреждённый ZIP-архив') from exc
    if filename.lower().endswith(('.html','.htm')):
        if len(raw)>MAX_PAGE: raise ValueError('HTML больше допустимого размера (2 МБ)')
        return parse_page(raw.decode('utf-8','replace'))
    raise ValueError('Поддерживаются HTML-страницы и ZIP-копии сайта 2ip.io')


class SpeedPlatforms:
    """Server directory with readable, persistent diagnostics for each online attempt."""
    def __init__(self, bundled_file, cache_file, fetch=None, clock=None, log_file=None):
        self.bundled_file = Path(bundled_file)
        self.cache_file = Path(cache_file)
        self.log_file = Path(log_file) if log_file else self.cache_file.with_name('speed_servers.log')
        self.fetch = fetch or self._fetch
        self.clock = clock or time.time
        self.lock = threading.Lock()
        self.live = None
        self.live_source = 'live'
        self.last_attempt = 0
        self.last_success = None
        self.error = None
        self.last_diagnostic = None
        self._http_info = {}

    def _fetch(self):
        req = urllib.request.Request(SPEED_PAGE, headers={
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.9,en;q=0.8'})
        with urllib.request.urlopen(req, timeout=10) as response:
            self._http_info['http_status'] = response.getcode()
            self._http_info['proxy_configured'] = bool(urllib.request.getproxies().get('https'))
            self._http_info['content_type'] = response.headers.get('Content-Type', '')[:100]
            self._http_info['redirected'] = response.geturl().split('?')[0] != SPEED_PAGE
            if self._http_info['redirected']:
                raise ValueError('Сайт 2ip.io перенаправил запрос на другую страницу')
            data = response.read(MAX_PAGE + 1)
            self._http_info['bytes_received'] = len(data)
            if len(data) > MAX_PAGE:
                raise ValueError('Страница 2ip.io превышает 2 МБ')
            return data.decode('utf-8', 'replace')

    def _disk(self):
        try:
            value = json.loads(self.cache_file.read_text(encoding='utf-8'))
            servers = validate(value.get('servers'))
            if servers:
                source = value.get('source')
                return servers, value.get('updated_at'), source if source in ('import', 'live') else 'cache'
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        return None, None, None

    def _bundled(self):
        try:
            return validate(json.loads(self.bundled_file.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            return []

    @staticmethod
    def _stamp(ts):
        return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()

    @staticmethod
    def _classify(exc, stage):
        message = str(exc)
        reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
        cause_text = str(reason)
        # Only diagnostic text from our fixed 2ip.io fetch is stored. Still redact
        # potential credentials embedded in proxy errors before saving or returning.
        scrub = lambda text: re.sub(r'(?i)(password|token|stok|api[_-]?key|key)\s*[:=]\s*[^\s,;]+', r'\1=[REDACTED]',
                         re.sub(r'(https?://)[^\s/@]+@', r'\1[REDACTED]@', text))[:250]
        if isinstance(exc, urllib.error.HTTPError):
            code = 'HTTP_ERROR'
            hint = 'Сайт вернул HTTP ' + str(exc.code) + '. Возможны блокировка автоматических запросов или временный сбой 2ip.io.'
        elif isinstance(reason, (socket.gaierror,)) or any(x in cause_text.lower() for x in ('getaddrinfo', 'name resolution', 'name or service not known', 'no such host', 'dns failure')):
            code = 'DNS_ERROR'
            hint = 'Windows/Python не смог разрешить имя 2ip.io. Проверьте DNS и настройки прокси.'
        elif isinstance(reason, (ssl.SSLError, ssl.SSLCertVerificationError)) or any(x in cause_text.lower() for x in ('certificate_verify_failed', 'ssl:', 'tls:')):
            code = 'TLS_ERROR'
            hint = 'Ошибка HTTPS/TLS. Проверьте системные сертификаты, время ПК и антивирусный HTTPS-фильтр.'
        elif isinstance(reason, (TimeoutError, socket.timeout)) or any(x in cause_text.lower() for x in ('timed out', 'timeout')):
            code = 'TIMEOUT'
            hint = 'Запрос не завершился за 10 секунд. Возможны проблемы соединения, прокси или блокировка 2ip.io.'
        elif stage == 'parse':
            code = 'PARSE_ERROR'
            hint = 'Сайт ответил, но HTML не содержит ожидаемый каталог IP2.platforms/mapMarkers: возможно изменилась разметка или получена страница проверки.'
        elif isinstance(exc, ValueError):
            code = 'RESPONSE_ERROR'
            hint = 'Ответ сайта не прошёл проверку (редирект, размер или формат).'
        elif isinstance(exc, (OSError, urllib.error.URLError)):
            code = 'NETWORK_ERROR'
            hint = 'Ошибка транспортного соединения. Проверьте доступ Python к HTTPS и настройки прокси/фаервола.'
        else:
            code = 'UNKNOWN_ERROR'
            hint = 'Неожиданная ошибка. Сохраните диагностический журнал для анализа.'
        return code, type(exc).__name__, scrub(message), hint

    def _record(self, entry):
        self.last_diagnostic = entry
        if entry.get('operation') == 'online-refresh':
            print('[2ip] {timestamp} {status} {stage} {code} {message}'.format(
                timestamp=entry.get('timestamp', ''), status=entry.get('status', ''),
                stage=entry.get('stage', ''), code=entry.get('error_code', ''),
                message=entry.get('error_message', '')), flush=True)
        try:
            self.log_file.parent.mkdir(parents=True, exist_ok=True)
            # Keep the log small. Rotation is not security-critical; failures do not
            # interfere with the current server list or its fallback.
            if self.log_file.exists() and self.log_file.stat().st_size > 240_000:
                self.log_file.replace(self.log_file.with_suffix('.log.1'))
            with self.log_file.open('a', encoding='utf-8') as file:
                file.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + '\n')
        except OSError:
            pass

    def diagnostics(self):
        with self.lock:
            records = []
            try:
                # Never serve arbitrary files or unbounded logs from the localhost API.
                for raw in self.log_file.read_text(encoding='utf-8').splitlines()[-30:]:
                    try:
                        obj = json.loads(raw)
                        if isinstance(obj, dict): records.append(obj)
                    except ValueError:
                        continue
            except OSError:
                pass
            return {'log_file': 'data/speed_servers.log', 'entries': records,
                    'last_attempt': self.last_diagnostic, 'count': len(records)}

    def _result(self, servers, source, updated_at):
        return {'servers': servers, 'source': source, 'updated_at': updated_at,
                'count': len(servers), 'error': self.error, 'ttl_seconds': TTL,
                'diagnostic': self.last_diagnostic, 'log_file': 'data/speed_servers.log'}

    def _save(self, servers, source, when):
        try:
            self.cache_file.parent.mkdir(exist_ok=True, parents=True)
            tmp = self.cache_file.with_suffix('.tmp')
            tmp.write_text(json.dumps({'updated_at': when, 'source': source,
                                       'servers': servers}, ensure_ascii=False), encoding='utf-8')
            tmp.replace(self.cache_file)
        except OSError:
            pass

    def import_file(self, raw, filename):
        # Parse before acquiring the main lock, never replace good data on failure.
        started = time.monotonic()
        try:
            servers = parse_import(raw, filename)
        except (ValueError, OSError) as exc:
            code, kind, message, hint = self._classify(exc, 'parse')
            with self.lock:
                self._record({'timestamp': self._stamp(self.clock()), 'operation': 'import',
                              'status': 'failed', 'stage': 'parse', 'error_code': code,
                              'exception_type': kind, 'error_message': message, 'hint': hint,
                              'duration_ms': round((time.monotonic() - started)*1000)})
            raise
        with self.lock:
            now = self.clock()
            stamp = self._stamp(now)
            self.live = servers
            self.live_source = 'import'
            self.last_attempt = now
            self.last_success = stamp
            self.error = None
            self._save(servers, 'import', stamp)
            self._record({'timestamp': stamp, 'operation': 'import', 'status': 'success',
                          'stage': 'complete', 'server_count': len(servers),
                          'duration_ms': round((time.monotonic()-started)*1000)})
            return self._result(servers, 'import', stamp)

    def get(self, force=False):
        with self.lock:
            now = self.clock()
            if self.live is not None and not force and now-self.last_attempt < TTL:
                return self._result(self.live, self.live_source, self.last_success)
            if self.live is None and not force and self.last_attempt and now-self.last_attempt < 90:
                cached, ts, src = self._disk()
                return self._result(cached or self._bundled(), src if cached else 'snapshot', ts)
            self.last_attempt = now
            started = time.monotonic()
            stage = 'fetch'
            self._http_info = {'proxy_configured': bool(urllib.request.getproxies().get('https'))}
            entry = {'timestamp': self._stamp(now), 'operation': 'online-refresh',
                     'endpoint': SPEED_PAGE, 'method': 'GET'}
            try:
                page = self.fetch()
                stage = 'parse'
                servers = parse_page(page)
                self.live = servers
                self.live_source = 'live'
                self.last_success = self._stamp(now)
                self.error = None
                self._save(servers, 'live', self.last_success)
                self._record({**entry, **self._http_info, 'status': 'success',
                              'stage': 'complete', 'server_count': len(servers),
                              'duration_ms': round((time.monotonic() - started)*1000)})
                return self._result(servers, 'live', self.last_success)
            except Exception as exc:
                code, kind, message, hint = self._classify(exc, stage)
                if isinstance(exc, urllib.error.HTTPError):
                    self._http_info['http_status'] = exc.code
                self.error = message
                cached, ts, src = self._disk()
                fallback = ('import' if src == 'import' else 'cache') if cached else 'snapshot'
                servers = cached or self._bundled()
                self._record({**entry, **self._http_info, 'status': 'failed',
                              'stage': stage, 'error_code': code, 'exception_type': kind,
                              'error_message': message, 'hint': hint,
                              'duration_ms': round((time.monotonic() - started)*1000),
                              'fallback_source': fallback, 'fallback_servers': len(servers)})
                return self._result(servers, fallback, ts)
