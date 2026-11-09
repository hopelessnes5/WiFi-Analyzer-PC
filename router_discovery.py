"""Non-invasive local MiWiFi / Mesh diagnostics inferred from Mi Home APK.

Only bounded RFC1918 IPv4 hosts on the selected LAN /24 are allowed. No
credentials or stok are sent during probing. UDP 988 discovery is advisory.
"""
import ipaddress
import json
import socket
import ssl
import time
import urllib.error
import urllib.request
from router_miwifi import RouterError, private_router_ip, NoRedirect


def lan_target(target, local_ip):
    if not local_ip:
        raise RouterError('Не удалось определить IPv4-адрес локального адаптера для проверки подсети.')
    return private_router_ip(target, local_ip)


def summarize_init_info(text):
    try:
        payload = json.loads(text)
    except (ValueError, TypeError):
        return {'format': 'html' if '<html' in (text or '').lower() else 'text', 'api': False}
    if not isinstance(payload, dict):
        return {'format': 'json', 'api': False}
    # Never expose raw response: newer firmware may include auth keys, nonce,
    # Wi-Fi credentials or stok in other fields.
    keep = ('code', 'inited', 'isbind', 'bound', 'bind', 'hardware', 'model', 'routerType', 'router_type')
    safe = {}
    for key in keep:
        val = payload.get(key)
        if isinstance(val, (str, int, float, bool)) and len(str(val)) <= 64:
            safe[key] = val
    return {'format': 'json', 'api': 'code' in payload, 'fields': safe}


def tcp_probe(ip, ports=(22, 23, 80, 443, 8080, 8443, 65001), timeout=.5):
    """Bounded connect-only diagnostics, includes a nonstandard control port."""
    results = []
    for port in ports[:12]:
        try:
            with socket.create_connection((ip, port), timeout=max(.2, min(float(timeout), 1.0))):
                accessible = True
            results.append({'port':port, 'connected':accessible})
        except (OSError, TimeoutError):
            results.append({'port':port, 'connected':False})
    sentinel = next((entry for entry in results if entry['port'] == 65001), None)
    return {'results':results, 'unusual_ports_open':bool(sentinel and sentinel['connected']),
            'note':'TCP connect подтверждает лишь установление соединения; не доказывает наличие SSH/HTTP. Если открыт и 65001, возможен сетевой перехват.'}


def http_probe(target, local_ip, timeout=3):
    ip = lan_target(target, local_ip)
    timeout = max(.5, min(float(timeout), 5.0))
    paths = ('/cgi-bin/luci/api/xqsystem/init_info', '/cgi-bin/luci/web')
    results = []
    # Diagnostic-only TLS context. Never use it for authenticated commands.
    for scheme, path in ((s, p) for s in ('http', 'https') for p in paths):
        handlers = [urllib.request.ProxyHandler({}), NoRedirect()]
        if scheme == 'https':
            handlers.append(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
        opener = urllib.request.build_opener(*handlers)
        url = scheme + '://' + ip + path
        entry = {'scheme': scheme, 'path': path, 'tls_verified': False if scheme == 'https' else None}
        started = time.monotonic()
        try:
            with opener.open(urllib.request.Request(url, headers={'User-Agent':'WiFiAnalyzerPC/1.9.4', 'Accept':'application/json, text/html'}), timeout=timeout) as resp:
                body = resp.read(32769)
                entry['http_status'] = resp.status
                entry['content_type'] = resp.headers.get('Content-Type', '')[:80]
                entry['limited'] = len(body) > 32768
                if path.endswith('init_info'):
                    entry.update(summarize_init_info(body[:32768].decode('utf-8', 'replace')))
                else:
                    entry['format'] = 'html' if b'<html' in body[:32768].lower() else 'other'
                entry['result'] = 'responded'
        except urllib.error.HTTPError as exc:
            entry.update(result='http_error', http_status=exc.code)
        except (urllib.error.URLError, TimeoutError, OSError, RouterError) as exc:
            entry.update(result='network_error', error_type=type(exc).__name__,
                         detail=str(getattr(exc, 'reason', exc))[:160])
        entry['duration_ms'] = int((time.monotonic() - started) * 1000)
        results.append(entry)
    ports = tcp_probe(ip)
    return {'target':ip, 'results':results, 'tcp':ports, 'note':'HTTPS проверен без проверки сертификата; пароли и stok не передавались. HTTP 200 не доказывает работоспособность Mesh.'}


def parse_discovery_reply(data, sender_ip, local_ip):
    try:
        if len(data) > 1024: return None
        parts = data.decode('utf-8', 'replace').strip().split(':', 3)
        if len(parts) < 2: return None
        reported_ip = lan_target(parts[0], local_ip)
        source_ip = lan_target(sender_ip, local_ip)
    except (ValueError, TypeError, RouterError):
        return None
    return {'ip':reported_ip, 'sender_ip':source_ip, 'router_type':parts[1][:48],
            'extra':parts[2][:80] if len(parts) > 2 else '',
            'note':'Ответ UDP; устройство и Mesh-статус не аутентифицированы'}


def discover(local_ip, timeout=3.0):
    local = ipaddress.IPv4Address(lan_target(local_ip, local_ip))
    network = ipaddress.ip_network(f'{local}/24', strict=False)
    timeout = max(.25, min(float(timeout), 5.0))
    found = {}
    start = time.monotonic()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.bind((str(local), 0))
            sock.sendto(b'What?', (str(network.broadcast_address), 988))
            while len(found) < 32:
                left = timeout - (time.monotonic() - start)
                if left <= 0: break
                sock.settimeout(left)
                try: data, address = sock.recvfrom(2048)
                except socket.timeout: break
                parsed = parse_discovery_reply(data, address[0], str(local))
                if parsed: found[(parsed['ip'], parsed['sender_ip'])] = parsed
    except OSError as exc:
        raise RouterError('UDP-обнаружение недоступно: ' + type(exc).__name__ + ': ' + str(exc)[:120]) from exc
    return {'devices':list(found.values()), 'local_ip':str(local), 'broadcast':str(network.broadcast_address),
            'port':988, 'duration_ms':int((time.monotonic()-start)*1000),
            'note':'Используется широковещательный What? из Mi Home. Ответ может отсутствовать на уже настроенном Mesh-узле; это не означает его отключение.'}
