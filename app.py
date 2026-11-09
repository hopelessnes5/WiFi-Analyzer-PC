#!/usr/bin/env python3
"""WiFi Analyzer PC: local-only web service, Python standard library only.
Run: python app.py --port 8765
"""
import argparse
import concurrent.futures
import csv
import ipaddress
import json
import locale
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import native_wifi
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)
LOCK = threading.Lock()
APP_VERSION = '1.1.0'
PLATFORM = 'windows' if sys.platform.startswith('win') else 'macos' if sys.platform == 'darwin' else 'linux'
MAC_RE = re.compile(r'(?i)\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b')
IP_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')


def command(args, timeout=12):
    try:
        kw = {'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE, 'timeout': timeout, 'stdin': subprocess.DEVNULL}
        if PLATFORM == 'windows':
            kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        p = subprocess.run(args, **kw)
        if isinstance(p.stdout, bytes):
            candidates = ('utf-8-sig', locale.getpreferredencoding(False), 'cp866', 'cp1251', 'cp850', 'cp437', 'cp1252')
            texts = [p.stdout.decode(enc, 'replace') for enc in dict.fromkeys(candidates) if enc]
            def quality(s):
                return -s.count('\ufffd') * 30 + len(re.findall(r'[А-Яа-яЁёäöüÄÖÜß]', s)) + len(re.findall(r'(?i)ssid|bssid|signal|канал|каналы|сигнал|gateway|gateway|шлюз|канал|kanal', s)) * 8
            out = max(texts, key=quality, default='')
        else:
            out = p.stdout or ''
        return out, p.returncode
    except (OSError, subprocess.TimeoutExpired):
        return '', 1


def dbm_from_percent(signal):
    return round(-100 + max(0, min(100, signal)) * .5, 1)


def freq_from_channel(ch, band=None):
    if not ch:
        return None
    ch = int(ch)
    if band == '6 GHz':
        return 5950 + ch * 5
    if 1 <= ch <= 14:
        return 2484 if ch == 14 else 2407 + 5 * ch
    if 30 <= ch <= 196:
        return 5000 + 5 * ch
    return None


def band_for(freq, channel=0):
    try:
        f = int(freq or 0)
        if f >= 5925:
            return '6 GHz'
        if f >= 4900:
            return '5 GHz'
        if f >= 2300:
            return '2.4 GHz'
    except (ValueError, TypeError):
        pass
    return '2.4 GHz' if channel and channel <= 14 else '5 GHz' if channel else None


def normalize_network(ssid, bssid, signal=None, channel=None, freq=None, security='', active=False, width=None, radio=None, estimated=False, band_hint=None):
    try:
        channel = int(channel) if channel else None
    except (ValueError, TypeError):
        channel = None
    try:
        freq = int(re.search(r'\d+', str(freq)).group()) if freq else None
    except (AttributeError, ValueError):
        freq = None
    if freq is None:
        freq = freq_from_channel(channel, band_hint)
    try:
        strength = float(signal) if signal is not None else None
    except (ValueError, TypeError):
        strength = None
    if strength is not None and strength >= 0:
        strength, estimated = dbm_from_percent(strength), True
    if strength is not None:
        strength = round(max(-110, min(-10, strength)), 1)
    bssid = (bssid or '').upper().replace('-', ':')
    ssid = (ssid or '').strip() or '(скрытая сеть)'
    return {'ssid': ssid, 'bssid': bssid, 'dbm': strength, 'channel': channel,
            'frequency': freq, 'band': band_for(freq, channel) or band_hint, 'security': security or 'Неизвестно',
            'connected': bool(active), 'width': width, 'radio': radio, 'estimated': estimated}


def windows_scan():
    raw, rc = command(['netsh', 'wlan', 'show', 'networks', 'mode=bssid'], timeout=18)
    if rc or not raw:
        return [], 'Windows не предоставила список сетей. Проверьте, включён ли Wi-Fi.'
    networks, ssid, sec, radio, bssid, signal, channel, band_hint = [], None, '', '', None, None, None, None
    def commit():
        if bssid:
            networks.append(normalize_network(ssid, bssid, signal, channel, security=sec, radio=radio, estimated=True, band_hint=band_hint))
    for line in raw.splitlines():
        line = line.strip()
        m = re.match(r'(?i)^SSID\s+\d+\s*:\s*(.*)$', line)
        if m:
            commit(); ssid, sec, radio, bssid, signal, channel, band_hint = m.group(1).strip(), '', '', None, None, None, None
            continue
        m = re.match(r'(?i)^BSSID\s+\d+\s*:\s*([0-9a-f:-]{17})', line)
        if m:
            commit(); bssid, signal, channel, radio, band_hint = m.group(1), None, None, '', None
            continue
        if ':' not in line:
            continue
        k, value = line.split(':', 1)
        key = k.strip().lower(); value = value.strip()
        if any(x in key for x in ('authentication', 'аутентификац', 'проверка подлинности', 'authentifizierung', 'autenticación', 'authentification')):
            sec = value
        elif any(x in key for x in ('signal', 'сигнал', 'señal')):
            hit = re.search(r'\d+', value)
            signal = int(hit.group()) if hit else None
        elif any(x in key for x in ('channel', 'канал', 'kanal', 'canal')):
            hit = re.search(r'\d+', value)
            channel = int(hit.group()) if hit else None
        elif any(x in key for x in ('band', 'диапазон', 'frequenzband')):
            if '6' in value: band_hint = '6 GHz'
            elif '5' in value: band_hint = '5 GHz'
            elif '2.4' in value or '2,4' in value: band_hint = '2.4 GHz'
        elif any(x in key for x in ('radio type', 'радиотип', 'тип радиомодуля', 'funktyp', 'radio')):
            radio = value
    commit()
    return networks, None if networks else 'Сети не обнаружены. Проверьте доступ к беспроводному адаптеру.'


def split_nmcli(line):
    items = []; buff = []; escaped = False
    for ch in line:
        if escaped:
            buff.append(ch); escaped = False
        elif ch == '\\':
            escaped = True
        elif ch == ':':
            items.append(''.join(buff)); buff = []
        else:
            buff.append(ch)
    items.append(''.join(buff))
    return items


def linux_scan():
    if not shutil.which('nmcli'):
        return [], 'Не найден NetworkManager (nmcli). Установите nmcli или используйте Windows.'
    raw, rc = command(['nmcli', '-t', '-f', 'IN-USE,SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY', 'dev', 'wifi', 'list', '--rescan', 'yes'], timeout=20)
    if rc:
        raw, rc = command(['nmcli', '-t', '-f', 'IN-USE,SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY', 'dev', 'wifi', 'list'], timeout=10)
    if rc:
        return [], 'Не удалось сканировать Wi-Fi через nmcli. Проверьте адаптер, службы и разрешения.'
    nets = []
    for line in raw.splitlines():
        vals = split_nmcli(line)
        if len(vals) < 7:
            continue
        active, ssid, bssid, chan, freq, signal = vals[:6]
        security = ':'.join(vals[6:])
        if not MAC_RE.fullmatch(bssid):
            continue
        nets.append(normalize_network(ssid, bssid, int(signal) if signal.isdigit() else None, chan, freq, security, active == '*', estimated=True))
    return nets, None if nets else 'Поблизости не найдены Wi-Fi-сети.'


def mac_scan():
    airport = '/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport'
    if not os.path.isfile(airport):
        return [], 'macOS не предоставляет утилиту airport. Для полного сканирования нужен совместимый адаптер или другой системный метод.'
    raw, rc = command([airport, '-s'], timeout=16)
    if rc:
        return [], 'macOS не разрешила сканирование Wi-Fi через airport.'
    nets = []
    for line in raw.splitlines()[1:]:
        m = re.search(r'(?P<ssid>.*?)\s+(?P<mac>(?:[0-9a-f]{2}:){5}[0-9a-f]{2})\s+(?P<rssi>-\d+)\s+(?P<channel>\d+)', line, re.I)
        if not m:
            continue
        tail = line[m.end():].strip()
        nets.append(normalize_network(m.group('ssid'), m.group('mac'), m.group('rssi'), m.group('channel'), security=tail, estimated=False))
    return nets, None if nets else 'Не удалось получить список точек доступа.'


def get_scan():
    fn = {'windows': windows_scan, 'linux': linux_scan, 'macos': mac_scan}[PLATFORM]
    networks, error = fn()
    if PLATFORM == 'windows':
        # Native WLAN provides true BSS RSSI where the adapter permits it.
        native = native_wifi.read_bss()
        existing = {n['bssid']: n for n in networks}
        for item in native:
            bssid = item['bssid']
            if bssid in existing:
                existing[bssid].update({k: item[k] for k in ('dbm','estimated','frequency','channel')})
                existing[bssid]['band'] = band_for(item['frequency'],item['channel'])
            else:
                networks.append(normalize_network(item['ssid'], bssid, item['dbm'],
                                                item['channel'], item['frequency'],
                                                estimated=False))
        if networks: error = None
    # Some adapters return multiple records of the same BSSID.
    seen = {}
    for n in networks:
        if n['bssid'] and (n['bssid'] not in seen or (n['dbm'] or -120) > (seen[n['bssid']]['dbm'] or -120)):
            seen[n['bssid']] = n
    return sorted(seen.values(), key=lambda a: a['dbm'] if a['dbm'] is not None else -110, reverse=True), error


def local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('1.1.1.1', 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return None


def gateway():
    if PLATFORM == 'linux':
        out, _ = command(['ip', '-4', 'route', 'show', 'default'])
        m = re.search(r'\bvia\s+(' + IP_RE.pattern + r')', out)
        return m.group(1) if m else None
    if PLATFORM == 'macos':
        out, _ = command(['route', '-n', 'get', 'default'])
        m = re.search(r'gateway:\s*(' + IP_RE.pattern + ')', out)
        return m.group(1) if m else None
    out, _ = command(['route', 'print', '-4', '0.0.0.0'])
    for line in out.splitlines():
        # Destination netmask gateway interface metric
        m = re.search(r'^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(' + IP_RE.pattern + r')\s+', line)
        if m and m.group(1) != '0.0.0.0':
            return m.group(1)
    return None


def details(networks):
    connected = next((n.copy() for n in networks if n['connected']), None)
    result = {'connected': connected, 'ip': local_ip(), 'gateway': gateway(), 'interface': None,
              'link_tx_mbps': None, 'link_rx_mbps': None}
    if PLATFORM == 'windows':
        raw, _ = command(['netsh', 'wlan', 'show', 'interfaces'])
        ssid = None; bssid = None; channel = None; strength = None
        for line in raw.splitlines():
            if ':' not in line:
                continue
            k, v = line.split(':', 1); k = k.strip().lower(); v = v.strip()
            if re.match(r'^ssid$', k): ssid = v
            elif re.match(r'^bssid$', k): bssid = v
            elif any(s in k for s in ('channel', 'канал', 'kanal')):
                m = re.search(r'\d+', v)
                if m: channel = int(m.group())
            elif any(s in k for s in ('signal', 'сигнал')):
                m = re.search(r'\d+', v)
                if m: strength = int(m.group())
            elif any(s in k for s in ('receive rate', 'скорость приема', 'empfangsrate')):
                try: result['link_rx_mbps'] = float(v.replace(',', '.').split()[0])
                except (ValueError, IndexError): pass
            elif any(s in k for s in ('transmit rate', 'скорость передачи', 'übertragungsrate')):
                try: result['link_tx_mbps'] = float(v.replace(',', '.').split()[0])
                except (ValueError, IndexError): pass
            elif k in ('name', 'имя', 'название', 'name der schnittstelle') and not result['interface']:
                result['interface'] = v
        if bssid:
            connected = next((n for n in networks if n['bssid'].lower() == bssid.lower().replace('-', ':')), None)
            result['connected'] = connected.copy() if connected else normalize_network(ssid, bssid, strength, channel, active=True, estimated=True)
            result['connected']['connected'] = True
    elif PLATFORM == 'linux':
        raw, _ = command(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE', 'dev', 'status'])
        for line in raw.splitlines():
            vals = split_nmcli(line)
            if len(vals) >= 3 and vals[1] == 'wifi' and vals[2].startswith('connected'):
                result['interface'] = vals[0]; break
        if result['interface'] and shutil.which('iw'):
            raw, _ = command(['iw', 'dev', result['interface'], 'link'])
            for key, attr in [('tx bitrate', 'link_tx_mbps'), ('rx bitrate', 'link_rx_mbps')]:
                m = re.search(re.escape(key) + r':\s*(\d+(?:\.\d+)?)', raw)
                if m: result[attr] = float(m.group(1))
            m = re.search(r'signal:\s*(-?\d+(?:\.\d+)?)', raw)
            if m and result['connected']:
                result['connected']['dbm'] = float(m.group(1)); result['connected']['estimated'] = False
    else:
        # The connected AP is not always marked in 'airport -s'.
        raw, _ = command(['/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport', '-I'])
        b = re.search(r'(?m)^\s*BSSID:\s*([0-9a-f:]{17})', raw, re.I)
        if b:
            result['connected'] = next((n.copy() for n in networks if n['bssid'].lower() == b.group(1).lower()), None)
            if result['connected']: result['connected']['connected'] = True
    return result


def channel_scores(networks, connected=None):
    active_bssid = (connected or {}).get('bssid')
    bands = {'2.4 GHz': [1, 6, 11], '5 GHz': [36, 40, 44, 48, 52, 56, 60, 64, 100, 104, 108, 112, 116, 120, 124, 128, 132, 136, 140, 144, 149, 153, 157, 161, 165],
             '6 GHz': list(range(1, 234, 4))}
    result = {}
    for band, channels in bands.items():
        candidates = []
        relevant = [n for n in networks if n['band'] == band and n['channel'] and n['bssid'] != active_bssid]
        for ch in channels:
            penalty = 0
            for n in relevant:
                d = abs(ch - n['channel'])
                if band == '2.4 GHz':
                    overlap = max(0, 1 - d / 5.0)
                else:
                    overlap = max(0, 1 - d / max(4, (n.get('width') or 20) / 5))
                strength = (max(-100, min(-25, n['dbm'] or -95)) + 100) / 75.0
                penalty += overlap * (0.4 + strength * 1.6)
            score = max(0, min(100, round(100 / (1 + penalty * .31))))
            candidates.append({'channel': ch, 'score': score, 'interference': round(penalty, 2),
                               'neighbors': sum(1 for n in relevant if abs(ch - n['channel']) <= (4 if band == '2.4 GHz' else 0))})
        result[band] = sorted(candidates, key=lambda x: (-x['score'], x['channel']))
    return result


def snapshot():
    started = time.monotonic()
    nets, error = get_scan()
    info = details(nets)
    return {'timestamp': datetime.now(timezone.utc).isoformat(), 'platform': PLATFORM, 'version': APP_VERSION,
            'networks': nets, 'info': info, 'channel_scores': channel_scores(nets, info['connected']),
            'scan_ms': round((time.monotonic() - started) * 1000), 'error': error}



# Full AP enumeration is slow and may be throttled by the adapter/OS. Never
# run it on the HTTP request thread. Clients receive the latest completed scan.
class ScanCache:
    def __init__(self, interval=4):
        self.interval = max(2, min(60, int(interval)))
        self.lock = threading.Lock()
        self.latest = None
        self.completed_at = 0
        self.scanning = False
        self.wake = threading.Event()
        self.stop = threading.Event()
        self.thread = None

    def start(self):
        if self.thread is None:
            self.wake.clear()
            self.thread = threading.Thread(target=self._run, name='wifi-scanner', daemon=True)
            self.thread.start()

    def configure(self, seconds):
        with self.lock: self.interval = max(2, min(60, int(seconds)))
        self.wake.set()

    def request_refresh(self):
        self.wake.set()

    def get(self):
        with self.lock:
            latest = self.latest.copy() if self.latest is not None else {
                'timestamp': None, 'platform': PLATFORM, 'version': APP_VERSION,
                'networks': [], 'info': {'connected': None}, 'channel_scores': {},
                'scan_ms': 0, 'error': None}
            latest['scan_in_progress'] = self.scanning or self.latest is None
            latest['refresh_seconds'] = self.interval
            latest['age_seconds'] = (max(0, round(time.time() - self.completed_at, 2))
                                     if self.latest is not None else None)
            return latest

    def _run(self):
        self.completed_at = 0
        while not self.stop.is_set():
            with self.lock: self.scanning = True
            try:
                fresh = snapshot()
            except Exception as exc:
                fresh = {'timestamp': datetime.now(timezone.utc).isoformat(),
                         'platform': PLATFORM, 'version': APP_VERSION, 'networks': [],
                         'info': {'connected': None}, 'channel_scores': {},
                         'error': str(exc), 'scan_ms': 0}
            with self.lock:
                # Keep last successful scan if a transient call fails.
                if fresh['networks'] or self.latest is None:
                    self.latest = fresh
                elif fresh.get('error'):
                    self.latest = {**self.latest, 'error': fresh['error']}
                self.completed_at = time.time()
                self.scanning = False
                delay = self.interval
            self.wake.wait(delay)
            self.wake.clear()


SCAN_CACHE = ScanCache()


def live_signal():
    # Fast read of connected Wi-Fi AP only; never claims a fresh full scan.
    value = {'timestamp': datetime.now(timezone.utc).isoformat(),
             'connected': None, 'estimated': PLATFORM == 'windows'}
    if PLATFORM == 'windows':
        raw, rc = command(['netsh', 'wlan', 'show', 'interfaces'], timeout=5)
        if rc: return value
        found = {}
        for line in raw.splitlines():
            if ':' not in line: continue
            key, content = (v.strip() for v in line.split(':', 1))
            key = key.lower()
            if key == 'ssid': found['ssid'] = content
            elif key == 'bssid' and MAC_RE.fullmatch(content): found['bssid'] = content.upper().replace('-', ':')
            elif any(t in key for t in ('signal', 'сигнал', 'señal')):
                m = re.search(r'(\d+)\s*%', content)
                if m: found['dbm'] = dbm_from_percent(int(m.group(1)))
            elif any(t in key for t in ('channel', 'канал', 'kanal', 'canal')):
                m = re.search(r'\d+', content)
                if m: found['channel'] = int(m.group())
        if found.get('bssid'):
            value['connected'] = found
        bss = native_wifi.read_bss()
        if bss:
            value['network_updates'] = bss
            match = next((n for n in bss if n['bssid'] == found.get('bssid')), None)
            if match and value['connected']:
                value['connected'].update({'dbm': match['dbm'], 'channel': match['channel']})
                value['estimated'] = False
    elif PLATFORM == 'linux' and shutil.which('iw'):
        raw, rc = command(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE', 'dev', 'status'], timeout=4)
        iface = next((v[0] for line in raw.splitlines() if len(v := split_nmcli(line)) >= 3 and v[1] == 'wifi' and v[2].startswith('connected')), None)
        if iface:
            link, rc = command(['iw', 'dev', iface, 'link'], timeout=3)
            b = re.search(r'Connected to\s+(' + MAC_RE.pattern + ')', link, re.I)
            d = re.search(r'signal:\s*(-?\d+(?:\.\d+)?)', link)
            if b and d: value['connected'] = {'bssid': b.group(1).upper(), 'dbm': float(d.group(1))}
            value['estimated'] = False
    elif PLATFORM == 'macos':
        airport = '/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport'
        if os.path.isfile(airport):
            raw, rc = command([airport, '-I'], timeout=4)
            b = re.search(r'(?mi)^\s*BSSID:\s*(' + MAC_RE.pattern + ')', raw)
            d = re.search(r'(?mi)^\s*agrCtlRSSI:\s*(-?\d+)', raw)
            if b and d: value['connected'] = {'bssid': b.group(1).upper(), 'dbm': float(d.group(1))}
            value['estimated'] = False
    return value


def arp_entries():
    args = ['arp', '-a'] if PLATFORM != 'linux' else ['ip', '-4', 'neigh', 'show']
    raw, rc = command(args)
    if rc and PLATFORM == 'linux':
        raw, rc = command(['arp', '-an'])
    entries = {}
    for line in raw.splitlines():
        ips = IP_RE.findall(line); macs = MAC_RE.findall(line)
        if not ips or not macs: continue
        ip, mac = ips[0], macs[0].upper().replace('-', ':')
        try:
            if ipaddress.ip_address(ip).is_multicast or mac == 'FF:FF:FF:FF:FF:FF': continue
        except ValueError: continue
        entries[ip] = {'ip': ip, 'mac': mac, 'hostname': None, 'type': 'Устройство'}
    return entries


def scan_devices(active=False):
    info_ip = local_ip()
    if active:
        try:
            address = ipaddress.ip_address(info_ip)
            if not address.is_private:
                raise ValueError('Сканирование доступно только в частной локальной сети.')
            net = ipaddress.ip_network(f'{info_ip}/24', strict=False)
        except (ValueError, TypeError):
            raise ValueError('Не удалось определить частную IPv4-подсеть компьютера.')
        targets = [str(ip) for ip in net.hosts() if str(ip) != info_ip]
        def probe(ip):
            if PLATFORM == 'windows':
                command(['ping', '-n', '1', '-w', '450', ip], timeout=1.5)
            else:
                command(['ping', '-c', '1', '-W', '1', ip], timeout=2)
        with concurrent.futures.ThreadPoolExecutor(max_workers=48) as pool:
            list(pool.map(probe, targets))
    devices = arp_entries()
    gw = gateway()
    try:
        subnet = ipaddress.ip_network(f'{info_ip}/24', strict=False) if info_ip else None
    except ValueError:
        subnet = None
    filtered = []
    for dev in devices.values():
        if subnet and ipaddress.ip_address(dev['ip']) not in subnet:
            continue
        if dev['ip'] == gw: dev['type'] = 'Роутер'
        if dev['ip'] == info_ip: dev['type'] = 'Этот компьютер'
        filtered.append(dev)
    if info_ip and info_ip not in devices:
        filtered.append({'ip': info_ip, 'mac': None, 'hostname': socket.gethostname(), 'type': 'Этот компьютер'})
    filtered.sort(key=lambda d: tuple(int(s) for s in d['ip'].split('.')))
    return {'devices': filtered, 'scanned': bool(active), 'timestamp': datetime.now(timezone.utc).isoformat(), 'gateway': gw, 'local_ip': info_ip}


def ping_host(host, timeout=3):
    if not host: return {'ok': False, 'detail': 'Адрес не определён'}
    args = ['ping', '-n', '1', '-w', str(int(timeout * 1000)), host] if PLATFORM == 'windows' else ['ping', '-c', '1', '-W', str(int(timeout)), host]
    start = time.perf_counter()
    out, code = command(args, timeout=timeout + 2)
    return {'ok': code == 0, 'detail': f'{(time.perf_counter() - start) * 1000:.0f} мс (включая запуск команды)' if code == 0 else 'Нет ответа на ICMP'}


def diagnostics():
    tests = []
    def add(name, ok, detail): tests.append({'name': name, 'ok': bool(ok), 'detail': detail})
    ip, gw = local_ip(), gateway()
    add('IPv4-адрес', bool(ip), ip or 'Адрес не назначен')
    if gw:
        p = ping_host(gw, 2)
        add('Доступность маршрутизатора', p['ok'], f'{gw} · {p["detail"]}')
    else: add('Шлюз по умолчанию', False, 'Не найден')
    t0 = time.perf_counter()
    try:
        addr = socket.getaddrinfo('example.com', 443, type=socket.SOCK_STREAM)[0][4][0]
        add('DNS', True, f'example.com → {addr} · {(time.perf_counter()-t0)*1000:.0f} мс')
    except OSError as e:
        add('DNS', False, str(e)[:100])
    try:
        t0 = time.perf_counter()
        with socket.create_connection(('1.1.1.1', 443), timeout=4): pass
        add('Интернет (TCP)', True, f'1.1.1.1:443 · {(time.perf_counter()-t0)*1000:.0f} мс')
    except OSError as e:
        add('Интернет (TCP)', False, str(e)[:100])
    try:
        t0 = time.perf_counter()
        with urllib.request.urlopen(urllib.request.Request('https://example.com', headers={'User-Agent': 'WiFiAnalyzerPC/1.0'}), timeout=6) as r:
            r.read(500)
        add('HTTPS', True, f'Успешный HTTPS-запрос · {(time.perf_counter()-t0)*1000:.0f} мс')
    except (OSError, ValueError) as e:
        add('HTTPS', False, str(e)[:100])
    return {'tests': tests, 'timestamp': datetime.now(timezone.utc).isoformat()}


def speed_test():
    # Small, bounded real download/upload transfers. Cloudflare service can be unavailable on restricted networks.
    ping_ms = None; download = None; upload = None; warnings = []
    t0 = time.perf_counter()
    try:
        with socket.create_connection(('speed.cloudflare.com', 443), timeout=6): pass
        ping_ms = round((time.perf_counter()-t0)*1000, 1)
    except OSError as e:
        warnings.append('Не удалось измерить задержку: ' + str(e)[:100])
    try:
        url = 'https://speed.cloudflare.com/__down?bytes=6000000'
        req = urllib.request.Request(url, headers={'User-Agent': 'WiFiAnalyzerPC/1.0', 'Cache-Control': 'no-cache'})
        size = 0; t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=18) as r:
            while True:
                data = r.read(65536)
                if not data: break
                size += len(data)
        elapsed = time.perf_counter() - t0
        if size > 50000 and elapsed > 0: download = round(size*8/elapsed/1e6, 2)
        else: warnings.append('Недостаточно данных для измерения загрузки.')
    except (OSError, ValueError) as e:
        warnings.append('Загрузка: ' + str(e)[:120])
    try:
        data = os.urandom(1000000)
        req = urllib.request.Request('https://speed.cloudflare.com/__up', data=data, method='POST',
                                    headers={'Content-Type': 'application/octet-stream', 'User-Agent': 'WiFiAnalyzerPC/1.0'})
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=18) as r: r.read(1024)
        elapsed = time.perf_counter() - t0
        if elapsed > 0: upload = round(len(data)*8/elapsed/1e6, 2)
    except (OSError, ValueError) as e:
        warnings.append('Отдача: ' + str(e)[:120])
    entry = {'ping_ms': ping_ms, 'download_mbps': download, 'upload_mbps': upload,
             'timestamp': datetime.now(timezone.utc).isoformat(), 'warnings': warnings,
             'note': 'Оценка по ограниченной передаче данных, не эталонное измерение.'}
    if ping_ms is not None or download is not None or upload is not None:
        with LOCK:
            old = read_json(DATA / 'speed_history.json', [])
            write_json(DATA / 'speed_history.json', ([entry] + old)[:50])
    return entry


def read_json(file, default):
    try:
        return json.loads(Path(file).read_text('utf-8'))
    except (OSError, ValueError):
        return default


def write_json(file, payload):
    tmp = Path(str(file) + '.tmp')
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(file)


class Handler(BaseHTTPRequestHandler):
    def trusted_request(self):
        host = self.headers.get('Host', '')
        permitted_hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if host not in permitted_hosts:
            self.send(403, {'error': 'Доступ разрешён только через локальный адрес 127.0.0.1.'})
            return False
        origin = self.headers.get('Origin')
        if origin and origin not in {f'http://{h}' for h in permitted_hosts}:
            self.send(403, {'error': 'Внешние сайты не могут вызывать локальный API.'})
            return False
        return True

    server_version = 'WiFiAnalyzerPC/1.1'
    def log_message(self, fmt, *args):
        if not (self.path.startswith('/api/snapshot') or self.path.startswith('/api/live')):
            print('[HTTP]', fmt % args)

    def send(self, status, value, content_type='application/json; charset=utf-8'):
        body = json.dumps(value, ensure_ascii=False, default=str).encode('utf-8') if isinstance(value, (dict, list)) else value
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.trusted_request(): return
        path = urllib.parse.urlsplit(self.path).path
        try:
            if path == '/api/snapshot': return self.send(200, SCAN_CACHE.get())
            if path == '/api/live': return self.send(200, live_signal())
            if path == '/api/devices': return self.send(200, scan_devices())
            if path == '/api/speed/history': return self.send(200, read_json(DATA / 'speed_history.json', []))
            if path == '/api/settings': return self.send(200, read_json(DATA / 'settings.json', {'aliases': {}, 'refresh_seconds': 4, 'min_signal': -100, 'hidden': True}))
            if path == '/api/health': return self.send(200, {'ok': True, 'platform': PLATFORM, 'version': APP_VERSION})
            files = {'/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/styles.css': 'styles.css', '/original.css': 'original.css'}
            if path in files:
                filename = WEB / files[path]
                if not filename.is_file(): return self.send(404, {'error': 'Файл не найден'})
                content_type = ('text/html' if filename.suffix == '.html' else 'text/javascript' if filename.suffix == '.js' else 'text/css') + '; charset=utf-8'
                return self.send(200, filename.read_bytes(), content_type)
            return self.send(404, {'error': 'Неизвестный маршрут'})
        except Exception as exc:
            return self.send(500, {'error': str(exc)})

    def do_POST(self):
        if not self.trusted_request(): return
        path = urllib.parse.urlsplit(self.path).path
        # No network-wide listener; routes are reachable only from localhost.
        try:
            if path == '/api/snapshot/refresh':
                SCAN_CACHE.request_refresh()
                return self.send(200, {'queued': True})
            if path == '/api/devices/scan': return self.send(200, scan_devices(active=True))
            if path == '/api/diagnostics': return self.send(200, diagnostics())
            if path == '/api/speed/run': return self.send(200, speed_test())
            if path == '/api/settings':
                length = int(self.headers.get('Content-Length', '0'))
                if length > 100000: return self.send(413, {'error': 'Размер данных превышен'})
                obj = json.loads(self.rfile.read(length))
                if not isinstance(obj, dict): return self.send(400, {'error': 'Ожидается объект'})
                aliases = obj.get('aliases', {})
                if not isinstance(aliases, dict) or len(aliases) > 300:
                    return self.send(400, {'error': 'Неверный формат псевдонимов'})
                data = {'aliases': {str(k)[:100]: str(v)[:100] for k, v in aliases.items()},
                        'refresh_seconds': max(2, min(60, int(obj.get('refresh_seconds', 4)))),
                        'min_signal': max(-100, min(-30, int(obj.get('min_signal', -100)))),
                        'hidden': bool(obj.get('hidden', True))}
                with LOCK: write_json(DATA / 'settings.json', data)
                SCAN_CACHE.configure(data['refresh_seconds'])
                return self.send(200, data)
            return self.send(404, {'error': 'Неизвестный маршрут'})
        except ValueError as exc: return self.send(400, {'error': str(exc)})
        except Exception as exc: return self.send(500, {'error': str(exc)})


def main():
    parser = argparse.ArgumentParser(description='WiFi Analyzer PC — локальная веб-версия анализатора Wi-Fi')
    parser.add_argument('--port', type=int, default=8765, help='Локальный порт, по умолчанию 8765')
    parser.add_argument('--no-browser', action='store_true', help='Не открывать браузер автоматически')
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    except OSError as exc:
        print(f'Не удалось запустить сервер: {exc}', file=sys.stderr)
        raise SystemExit(1)
    SCAN_CACHE.configure(read_json(DATA / 'settings.json', {}).get('refresh_seconds', 4))
    SCAN_CACHE.start()
    url = f'http://127.0.0.1:{args.port}'
    print(f'WiFi Analyzer PC {APP_VERSION} · {PLATFORM}')
    print(f'Откройте {url} (Ctrl+C для выхода). Доступ только с этого компьютера.')
    if not args.no_browser:
        threading.Timer(.65, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever(poll_interval=.3)
    except KeyboardInterrupt:
        print('\nСервер остановлен.')
    finally:
        SCAN_CACHE.stop.set()
        SCAN_CACHE.wake.set()
        server.server_close()


if __name__ == '__main__':
    main()
