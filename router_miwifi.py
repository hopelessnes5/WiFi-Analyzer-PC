"""Read-only Xiaomi/Redmi MiWiFi LuCI router client, stdlib only.

Credentials are used for one login attempt and never persisted. Session stok
is held in RAM only. Only RFC1918 IPv4 literal targets are accepted, with no
proxy and no HTTP redirect. Routes are an allowlist (no reboot/set commands).
"""
import hashlib
import ipaddress
import json
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request


class RouterError(ValueError):
    pass


def private_router_ip(value, local_ip=None):
    try:
        ip = ipaddress.ip_address(str(value).strip())
        if not isinstance(ip, ipaddress.IPv4Address) or not any(ip in net for net in (ipaddress.ip_network('10.0.0.0/8'), ipaddress.ip_network('172.16.0.0/12'), ipaddress.ip_network('192.168.0.0/16'))):
            raise ValueError()
        # Prevent requests to unrelated private networks from the local browser.
        if local_ip:
            local = ipaddress.ip_address(str(local_ip))
            if ip not in ipaddress.ip_network(f'{local}/24', strict=False):
                raise RouterError('IP роутера должен находиться в локальной /24 подсети выбранного адаптера.')
        return str(ip)
    except (ValueError, TypeError) as exc:
        if isinstance(exc, RouterError): raise
        raise RouterError('Укажите IPv4-адрес роутера в частной локальной сети.') from exc


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RouterError('Роутер перенаправляет запрос; авторизация отменена.')


def nonce_for(device_id, now=None, number=None):
    if not device_id or not re.fullmatch(r'[a-zA-Z0-9:_-]{4,80}', device_id):
        raise RouterError('Не удалось определить идентификатор устройства с страницы входа.')
    return f"0_{device_id}_{int(now if now is not None else time.time())}_{number if number is not None else secrets.randbelow(10000)}"


def password_proof(password, key, nonce, mode='sha1'):
    if mode not in ('sha1', 'sha256'): raise RouterError('Неподдерживаемая схема входа роутера.')
    digest = getattr(hashlib, mode)
    inner = digest((password + key).encode('utf-8')).hexdigest()
    return digest((nonce + inner).encode('utf-8')).hexdigest()


def parse_login_page(html):
    # Read the public hash key, deviceId and encryption mode from the *current*
    # login page. Never hardcode a token captured in another session.
    km = re.search(r'\bkey\s*:\s*[\'\"]([a-zA-Z0-9]{16,128})[\'\"]', html)
    dm = re.search(r'\b(?:deviceId|device_id)\s*(?:=|:)\s*[\'\"]([a-zA-Z0-9:_-]{4,80})[\'\"]', html)
    em = re.search(r'\bnewEncryptMode\s*(?:=|:)\s*[\'\"]?([01])', html)
    if not km or not dm:
        raise RouterError('Страница MiWiFi не содержит key/deviceId. Возможно, используется другая прошивка или страница входа.')
    if not em:
        em = re.search(r'\bnewEncryptMode\s*(?:=|:)\s*parseInt\s*\(\s*[\"\']?([01])', html)
    return km.group(1), dm.group(1), 'sha256' if em and em.group(1) == '1' else 'sha1'


class RouterSession:
    def __init__(self):
        self.ip = None
        self.token = None
        self.connected_at = None
        self.lock = threading.RLock()
        self.scan_lock = threading.Lock()
        self.transport = urllib.request.build_opener(NoRedirect(), urllib.request.ProxyHandler({}))

    def status(self):
        with self.lock:
            return {'connected': bool(self.ip and self.token), 'ip': self.ip,
                    'vendor': 'Xiaomi / Redmi (MiWiFi)' if self.ip else None,
                    'connected_at': self.connected_at}

    def logout(self):
        with self.lock:
            self.ip = self.token = self.connected_at = None
        return self.status()

    def _http(self, ip, path, data=None, expected='json', timeout=6):
        url = 'http://' + ip + path
        headers = {'User-Agent': 'WiFiAnalyzerPC/1.7.1', 'Accept': 'application/json, text/html'}
        if data is not None:
            data = urllib.parse.urlencode(data).encode('utf-8')
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        req = urllib.request.Request(url, data=data, headers=headers)
        try:
            with self.transport.open(req, timeout=timeout) as resp:
                body = resp.read(2 * 1024 * 1024 + 1)
                if len(body) > 2 * 1024 * 1024: raise RouterError('Ответ роутера слишком большой.')
                content = body.decode('utf-8', 'replace')
        except urllib.error.HTTPError as exc:
            raise RouterError('Роутер вернул HTTP ' + str(exc.code) + ' (маршрут может отсутствовать в этой прошивке)') from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if isinstance(exc, TimeoutError) or 'timed out' in str(exc).lower():
                raise RouterError('Время ожидания ответа роутера истекло (' + str(timeout) + ' с на операцию). Во время сканирования Wi-Fi радиомодуль может быть занят Mesh или обслуживанием клиентов.') from exc
            raise RouterError('Роутер не ответил: ' + type(exc).__name__) from exc
        if expected == 'html': return content
        try: obj = json.loads(content)
        except ValueError as exc: raise RouterError('Роутер вернул не JSON; возможно, сеанс истёк.') from exc
        if not isinstance(obj, dict): raise RouterError('Неизвестный формат ответа роутера.')
        return obj

    def login(self, ip, password, local_ip=None):
        ip = private_router_ip(ip, local_ip)
        if not isinstance(password, str) or not password or len(password) > 256:
            raise RouterError('Введите пароль администратора роутера.')
        # Fetch a fresh login page; no credentials are copied from the saved HTML.
        html = self._http(ip, '/cgi-bin/luci/web', expected='html')
        key, device_id, mode = parse_login_page(html)
        nonce = nonce_for(device_id)
        proof = password_proof(password, key, nonce, mode)
        result = self._http(ip, '/cgi-bin/luci/api/xqsystem/login', {
            'username': 'admin', 'password': proof, 'nonce': nonce, 'logtype': '2'})
        if result.get('code') != 0 or not re.fullmatch(r'[a-zA-Z0-9]{8,128}', str(result.get('token', ''))):
            raise RouterError('Вход отклонён: проверьте пароль администратора и совместимость прошивки MiWiFi.')
        with self.lock:
            self.ip, self.token = ip, result['token']
            self.connected_at = time.strftime('%Y-%m-%dT%H:%M:%S%z')
        return self.status()

    def api(self, route):
        allowed = {'misystem/devicelist', 'misystem/topo_graph', 'misystem/newstatus',
                   'xqnetwork/wifi_list', 'xqnetwork/wifi_detail_all'}
        if route not in allowed: raise RouterError('Маршрут запрещён (только чтение).')
        with self.lock:
            if not self.ip or not self.token: raise RouterError('Сначала авторизуйтесь на роутере.')
            ip, token = self.ip, self.token
        # Never hold the session lock across an active 30 s radio scan: status,
        # adapter selection and logout must remain responsive.
        timeout = 30 if route == 'xqnetwork/wifi_list' else 6
        def request():
            return self._http(ip, '/cgi-bin/luci/;stok=' + token + '/api/' + route, timeout=timeout)
        if route == 'xqnetwork/wifi_list':
            # The RA67 scan issues multiple serial radio operations. Serialize
            # scans to avoid running two simultaneous APCLI scans on the router.
            with self.scan_lock:
                data = request()
        else:
            data = request()
        if data.get('code') not in (None, 0, '0'):
            code = data.get('code')
            if code in (401, 403, '401', '403'):
                with self.lock:
                    # A failed older request must not clear a newer login.
                    if self.ip == ip and self.token == token: self.logout()
                raise RouterError('Сессия роутера завершилась. Выполните вход повторно.')
            raise RouterError('API роутера не поддерживает запрос: ' + str(code))
        return data


def parse_clients(payload):
    # MiWiFi devicelist contains list of clients; ip is an ARRAY of address records.
    results = []
    items = payload.get('list') or payload.get('devices') or []
    if not isinstance(items, list): raise RouterError('Неизвестный формат списка клиентов роутера.')
    for item in items[:1024]:
        if not isinstance(item, dict): continue
        mac = str(item.get('mac') or '').upper().replace('-', ':')
        if not re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}', mac): continue
        ip_value = item.get('ip')
        ip_addr = None
        if isinstance(ip_value, list):
            ip_addr = next((v.get('ip') for v in ip_value if isinstance(v, dict) and v.get('ip')), None)
        elif isinstance(ip_value, str): ip_addr = ip_value
        results.append({'mac':mac, 'ip':ip_addr, 'name':str(item.get('name') or item.get('oname') or '')[:90],
                        'online': bool(item.get('online', 0)), 'type':'Mesh-узел' if item.get('isap') == 1 else 'Клиент роутера',
                        'parent_mac':item.get('parent'), 'source':'router'})
    return results


def parse_wifi_scan(payload):
    entries = payload.get('list')
    if not isinstance(entries, list):
        raise RouterError('Роутер не предоставил список соседних Wi-Fi сетей (wifi_list).')
    networks = []
    for item in entries[:1500]:
        if not isinstance(item, dict): continue
        bssid = str(item.get('bssid') or item.get('mac') or '').upper().replace('-', ':')
        if not re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}', bssid): continue
        band = str(item.get('band') or '')
        channel = item.get('channel')
        try: channel = int(channel)
        except (ValueError, TypeError): channel = None
        raw_signal = item.get('rssi', item.get('signal'))
        try: rssi = float(raw_signal)
        except (ValueError, TypeError): rssi = None
        # Some firmwares report a signal-quality percentage, which is *not* RSSI.
        if rssi is not None and rssi >= 0: rssi = None
        networks.append({'ssid':str(item.get('ssid') or '(скрытая сеть)')[:100],
                         'bssid':bssid, 'channel':channel,
                         'band':'2.4 GHz' if band.lower() in ('2g','2.4g','2.4ghz') else '5 GHz' if band.lower() in ('5g','5ghz') else '6 GHz' if band.lower() in ('6g','6ghz') else None,
                         'dbm':rssi, 'security':str(item.get('encryption') or '—')[:60], 'source':'router'})
    return networks


def parse_router_radios(payload):
    info = payload.get('info') or []
    if not isinstance(info, list): return []
    return [{'ssid':x.get('ssid'), 'channel':(x.get('channelInfo') or {}).get('channel'),
             'bandwidth':(x.get('channelInfo') or {}).get('bandwidth'),
             'ifname':x.get('ifname'), 'status':x.get('status')}
            for x in info if isinstance(x, dict)]


def parse_mesh_topology(payload):
    """Extract named nodes from variable MiWiFi topo_graph formats (read-only)."""
    nodes, seen = [], set()
    def walk(obj, depth=0):
        if depth > 12 or len(nodes) >= 256:
            return
        if isinstance(obj, dict):
            mac = str(obj.get('mac') or obj.get('bssid') or '').upper().replace('-', ':')
            if re.fullmatch(r'(?:[0-9A-F]{2}:){5}[0-9A-F]{2}', mac) and mac not in seen:
                seen.add(mac)
                nodes.append({'mac': mac, 'name': str(obj.get('name') or obj.get('model') or obj.get('oname') or '')[:90],
                              'ip': obj.get('ip') if isinstance(obj.get('ip'), str) else None,
                              'model': str(obj.get('model') or '')[:80],
                              'parent': obj.get('parent') or obj.get('parent_mac')})
            for child in obj.values():
                if isinstance(child, (dict, list)): walk(child, depth+1)
        elif isinstance(obj, list):
            for child in obj[:500]: walk(child, depth+1)
    walk(payload)
    return nodes
