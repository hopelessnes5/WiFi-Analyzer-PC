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
import tempfile
import os
from pathlib import Path
import re
import secrets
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
import adapter_support
import router_miwifi
import router_discovery
import mi_home_db
import twoip_location
import settings_service
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent
WEB = ROOT / 'web'
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)
LOCK = threading.Lock()
APP_VERSION = '2.0.0'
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


from wifi_core import dbm_from_percent, freq_from_channel, band_for, normalize_network, channel_scores

def wifi_adapters():
    return adapter_support.list_adapters(command)


def adapter_by_id(adapter_id):
    if not adapter_id:
        return None
    return next((a for a in wifi_adapters() if str(a.get('id', '')).lower() == str(adapter_id).lower()), None)


def is_wifi_adapter(adapter_id):
    if not adapter_id or adapter_id == ROUTER_SOURCE_ID:
        return False if adapter_id == ROUTER_SOURCE_ID else True
    adapter = adapter_by_id(adapter_id)
    if not adapter:
        return True
    return adapter.get('kind', 'wifi') == 'wifi'


ROUTER_SOURCE_ID = 'router:miwifi'

def wifi_sources():
    sources = wifi_adapters()
    session = ROUTER_SESSION.status()
    sources.append({'id': ROUTER_SOURCE_ID, 'name': 'Xiaomi / Redmi MiWiFi — сканирование роутером',
                    'interface_name': session.get('ip') or 'Авторизация в разделе «Роутер»',
                    'kind': 'router', 'state': 'connected' if session.get('connected') else 'disconnected'})
    return sources

def selected_adapter(adapter_id=None):
    adapters = wifi_adapters()
    if adapter_id:
        return next((a for a in adapters if a['id'].lower() == adapter_id.lower()), None)
    connected = [a for a in adapters if a.get('state') == 'connected']
    if connected:
        # A Wi-Fi adapter may report "connected" while only holding a 169.254.x.x
        # APIPA address; prefer the interface that has a real default gateway.
        routed = [a for a in connected if a.get('gateway')]
        if routed:
            wifi = [a for a in routed if a.get('kind') == 'wifi']
            return wifi[0] if wifi else routed[0]
        return connected[0]
    return adapters[0] if adapters else None


def adapter_addresses(adapter_id=None):
    if adapter_id == ROUTER_SOURCE_ID:
        adapter_id = None  # Use PC network routing for ping/login, not virtual RF source.
    adapter = selected_adapter(adapter_id)
    if adapter:
        result = adapter_support.interface_addresses(adapter['id'], command)
        return {'ip': result['ip'], 'gateway': result['gateway'], 'interface': adapter['name'],
                'adapter_id': adapter['id']}
    return {'ip': None if adapter_id else local_ip(),
            'gateway': None if adapter_id else gateway(), 'interface': None, 'adapter_id': adapter_id}


SCAN_META = threading.local()


def windows_scan(adapter_id=None):
    """Active Native Wi-Fi RF scan; netsh is never used for Wi-Fi enumeration."""
    result = native_wifi.active_scan(adapter_id, timeout=5)
    error = result.get('error')
    if error:
        if adapter_id:
            adapter = adapter_by_id(adapter_id) or {}
            label = adapter.get('interface_name') or adapter.get('name') or str(adapter_id)
            error = error.replace(str(adapter_id), str(label), 1)
        error = re.sub(r'WlanScan код (\d+)',
                       lambda m: 'WlanScan код 0x%08X' % int(m.group(1)), error)
        error = ('Драйвер Wi-Fi не смог выполнить сканирование: ' + error +
                 '. Если подключение организовано через LAN, выберите источник '
                 '«Xiaomi / Redmi MiWiFi» в списке адаптеров для сканирования эфира.')
    SCAN_META.last = {k: result.get(k) for k in ('status', 'driver_scan_completed', 'error')}
    nets = []
    for item in result['networks']:
        net = normalize_network(item['ssid'], item['bssid'], item['dbm'], item['channel'],
                                item['frequency'], security=item.get('security',''), estimated=False)
        net['adapter_id'] = item.get('adapter_id')
        nets.append(net)
    return nets, error


from wifi_parsers import parse_windows_interfaces, split_nmcli


def linux_scan(adapter_id=None):
    if not shutil.which('nmcli'):
        return [], 'Не найден NetworkManager (nmcli). Установите nmcli или используйте Windows.'
    args = ['nmcli', '-t', '-f', 'IN-USE,SSID,BSSID,CHAN,FREQ,SIGNAL,SECURITY', 'dev', 'wifi', 'list']
    if adapter_id: args.extend(['ifname', adapter_id])
    raw, rc = command(args + ['--rescan', 'yes'], timeout=20)
    if rc:
        raw, rc = command(args, timeout=10)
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


def mac_scan(adapter_id=None):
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


def get_scan(adapter_id=None):
    fn = {'windows': windows_scan, 'linux': linux_scan, 'macos': mac_scan}[PLATFORM]
    networks, error = fn(adapter_id) if adapter_id else fn()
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

def local_addresses():
    """IPv4 addresses this PC can be reached at from the LAN."""
    found = set()
    primary = local_ip()
    if primary: found.add(primary)
    try:
        found.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    for adapter in wifi_adapters():
        if adapter.get('ip'): found.add(adapter['ip'])
    return {ip for ip in found if ip}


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


ROUTER_CACHE_LOCK = threading.Lock()
ROUTER_CACHE = {}


def router_identity(gateway_ip, connected):
    bssid = (connected or {}).get('bssid')
    cache_key = (gateway_ip, bssid)
    with ROUTER_CACHE_LOCK:
        cached = ROUTER_CACHE.get(cache_key)
        if cached and time.monotonic() - cached[0] < 45:
            return cached[1].copy()
    records = arp_entries() if gateway_ip else {}
    gwmac = records.get(gateway_ip, {}).get('mac') if gateway_ip else None
    if gateway_ip and not gwmac:
        ping_host(gateway_ip, timeout=0.8)  # Refresh ARP entry. ICMP response is not required.
        gwmac = arp_entries().get(gateway_ip, {}).get('mac')
    gwvendor = adapter_support.vendor_from_mac(gwmac)
    apvendor = adapter_support.vendor_from_mac(bssid)
    data = {'gateway_mac': gwmac, 'gateway_vendor': gwvendor,
            'ap_vendor': apvendor, 'router_vendor': gwvendor or apvendor,
            'vendor_source': 'MAC шлюза' if gwvendor else ('BSSID Wi-Fi' if apvendor else None)}
    with ROUTER_CACHE_LOCK:
        if len(ROUTER_CACHE) > 12: ROUTER_CACHE.clear()
        ROUTER_CACHE[cache_key] = (time.monotonic(), data)
    return data.copy()


def details(networks, adapter_id=None):
    connected = next((n.copy() for n in networks if n['connected']), None)
    addr = adapter_addresses(adapter_id)
    effective_id = adapter_id or addr.get('adapter_id')
    result = {'connected': connected, 'ip': addr['ip'], 'gateway': addr['gateway'],
              'interface': addr['interface'], 'adapter_id': addr.get('adapter_id'),
              'link_tx_mbps': None, 'link_rx_mbps': None}
    if effective_id and not is_wifi_adapter(effective_id):
        result.update(router_identity(result['gateway'], result['connected']))
        return result
    if PLATFORM == 'windows':
        link = native_wifi.current_connection(effective_id)
        if link:
            result['link_rx_mbps'] = link.get('link_rx_mbps')
            result['link_tx_mbps'] = link.get('link_tx_mbps')
            match = next((n for n in networks if n['bssid'].lower() == link['bssid'].lower()), None)
            current = match.copy() if match else normalize_network(link['ssid'], link['bssid'],
                link.get('dbm', dbm_from_percent(link['signal_percent'])), None, estimated='dbm' not in link)
            if 'dbm' in link: current['dbm'] = link['dbm']; current['estimated'] = False
            current['connected'] = True
            result['connected'] = current
        else:
            result['connected'] = None
    elif PLATFORM == 'linux':
        iface = addr['interface']
        if iface and shutil.which('iw'):
            raw, _ = command(['iw', 'dev', iface, 'link'],timeout=4)
            b = re.search(r'Connected to\s+(' + MAC_RE.pattern + ')',raw,re.I)
            if b:
                match = next((n for n in networks if n['bssid'].lower()==b.group(1).lower()), None)
                if match: result['connected'] = match.copy(); result['connected']['connected'] = True
            for key, field in [('tx bitrate','link_tx_mbps'),('rx bitrate','link_rx_mbps')]:
                m = re.search(re.escape(key)+r':\s*(\d+(?:\.\d+)?)',raw)
                if m: result[field] = float(m.group(1))
            m = re.search(r'signal:\s*(-?\d+(?:\.\d+)?)',raw)
            if m and result['connected']:
                result['connected']['dbm'] = float(m.group(1)); result['connected']['estimated'] = False
    elif PLATFORM == 'macos':
        airport = '/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport'
        raw, _ = command([airport, '-I'],timeout=5) if os.path.isfile(airport) else ('',1)
        b = re.search(r'(?mi)^\s*BSSID:\s*(' + MAC_RE.pattern + ')',raw)
        if b:
            match = next((n for n in networks if n['bssid'].lower()==b.group(1).lower()),None)
            if match: result['connected'] = match.copy(); result['connected']['connected'] = True
    result.update(router_identity(result['gateway'], result['connected']))
    return result


def router_snapshot(result=None):
    """One active router radio scan, normalized to the same shape as Native Wi-Fi."""
    started = time.monotonic()
    status = ROUTER_SESSION.status()
    if not status.get('connected'):
        return {'timestamp': datetime.now(timezone.utc).isoformat(), 'platform': PLATFORM,
                'version': APP_VERSION, 'networks': [], 'info': {'connected': None,
                'interface': 'Роутер MiWiFi'}, 'channel_scores': {}, 'scan_ms': 0,
                'scan_source': 'router-miwifi', 'scan_status': 'unauthorized',
                'driver_scan_completed': False, 'error': 'Для сканирования войдите в разделе «Роутер».',
                'adapter_id': ROUTER_SOURCE_ID}
    result = result if result is not None else router_scan_wifi()
    addresses = adapter_addresses(None)
    nets = []
    for entry in result['networks']:
        net = normalize_network(entry['ssid'], entry['bssid'], entry.get('dbm'),
                                entry.get('channel'), security=entry.get('security', ''),
                                band_hint=entry.get('band'), estimated=False)
        net['source'] = 'router-miwifi'
        net['adapter_id'] = ROUTER_SOURCE_ID
        nets.append(net)
    info = {'connected': None, 'ip': addresses.get('ip'), 'gateway': status.get('ip'),
            'interface': 'MiWiFi · ' + str(status.get('ip')), 'adapter_id': ROUTER_SOURCE_ID,
            'router_vendor': 'Xiaomi / Redmi', 'link_tx_mbps': None, 'link_rx_mbps': None}
    return {'timestamp': result['timestamp'], 'platform': PLATFORM, 'version': APP_VERSION,
            'networks': nets, 'info': info, 'channel_scores': channel_scores(nets),
            'scan_source': 'router-miwifi', 'scan_status': 'completed',
            'driver_scan_completed': True, 'scan_ms': round((time.monotonic()-started)*1000),
            'error': None, 'adapter_id': ROUTER_SOURCE_ID}


def wired_snapshot(adapter, info, started, message=None, status='not_applicable'):
    if message is None:
        name = (adapter.get('name') or adapter.get('interface_name') or 'LAN')
        message = ('Сканирование Wi‑Fi недоступно для проводного (LAN) адаптера «' + name + '». '
                   + ('Роутер Xiaomi / Redmi подключён — выберите источник «Xiaomi / Redmi MiWiFi» в списке адаптеров, чтобы сканировать эфир через него. '
                      if ROUTER_SESSION.status().get('connected') else
                      'Для сканирования Wi‑Fi войдите в раздел «Роутер» и выберите источник «Xiaomi / Redmi MiWiFi» в списке адаптеров. ')
                   + 'Показаны сведения о сетевом подключении; диагностика и устройства доступны.')
    return {'timestamp': datetime.now(timezone.utc).isoformat(), 'platform': PLATFORM, 'version': APP_VERSION,
            'networks': [], 'info': info, 'channel_scores': {},
            'scan_source': 'wired', 'scan_status': status,
            'driver_scan_completed': False,
            'scan_ms': round((time.monotonic() - started) * 1000), 'error': message}


def snapshot(adapter_id=None):
    if adapter_id == ROUTER_SOURCE_ID:
        return router_snapshot()
    started = time.monotonic()
    if adapter_id:
        effective = adapter_by_id(adapter_id)
    else:
        adapters = wifi_adapters()
        if adapters and not any(a.get('kind') == 'wifi' for a in adapters):
            effective = selected_adapter(None)
        else:
            effective = None
    effective_id = (effective or {}).get('id') or adapter_id
    if effective_id and not is_wifi_adapter(effective_id):
        return wired_snapshot(adapter_by_id(effective_id) or {},
                              details([], effective_id), started)

    nets, error = get_scan(adapter_id) if adapter_id else get_scan()
    # On a machine with a healthy LAN route, a broken Wi-Fi radio must not
    # mask the working connection with a raw driver error. Keep retrying the
    # radio each cycle, but publish the LAN view until a scan succeeds.
    if error and not adapter_id:
        addr = adapter_addresses(None)
        routed_id = addr.get('adapter_id')
        if addr.get('gateway') and routed_id and not is_wifi_adapter(routed_id):
            adapter = adapter_by_id(routed_id) or {}
            name = adapter.get('name') or adapter.get('interface_name') or 'LAN'
            return wired_snapshot(adapter, details([], routed_id), started,
                                  message='Сканирование Wi-Fi этим адаптером недоступно. Используются данные проводного подключения «' + name + '». '
                                          + ('Выберите источник «Xiaomi / Redmi MiWiFi», чтобы сканировать эфир через роутер. '
                                             if ROUTER_SESSION.status().get('connected') else
                                             'Для сканирования эфира войдите в раздел «Роутер» и выберите источник «Xiaomi / Redmi MiWiFi».'),
                                  status='lan_fallback')
    info = details(nets, adapter_id)
    scan_meta = getattr(SCAN_META, 'last', {}) if PLATFORM == 'windows' else {}
    return {'timestamp': datetime.now(timezone.utc).isoformat(), 'platform': PLATFORM, 'version': APP_VERSION,
            'networks': nets, 'info': info, 'channel_scores': channel_scores(nets, info['connected']),
            'scan_source': 'native-wifi' if PLATFORM == 'windows' else PLATFORM,
            'scan_status': scan_meta.get('status', 'completed'),
            'driver_scan_completed': scan_meta.get('driver_scan_completed', PLATFORM != 'windows'),
            'scan_ms': round((time.monotonic() - started) * 1000), 'error': error}



# Full AP enumeration is slow and may be throttled by the adapter/OS. Never
# run it on the HTTP request thread. Clients receive the latest completed scan.
class ScanCache:
    def __init__(self, interval=4):
        self.interval = max(2, min(60, int(interval)))
        self.adapter_id = None
        self.generation = 0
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

    def set_adapter(self, adapter_id):
        with self.lock:
            if adapter_id == self.adapter_id: return
            self.adapter_id = adapter_id
            self.generation += 1
            self.latest = None
            self.completed_at = 0
        self.wake.set()

    def request_refresh(self):
        self.wake.set()

    def accept_router_scan(self, payload):
        """Publish scan initiated from MiWiFi panel into the shared graphs."""
        with self.lock:
            if self.adapter_id != ROUTER_SOURCE_ID: return
            generation = self.generation
        fresh = router_snapshot(payload)
        with self.lock:
            if self.adapter_id == ROUTER_SOURCE_ID and self.generation == generation:
                self.latest = fresh
                self.completed_at = time.time()


    def get(self):
        with self.lock:
            latest = self.latest.copy() if self.latest is not None else {
                'timestamp': None, 'platform': PLATFORM, 'version': APP_VERSION,
                'networks': [], 'info': {'connected': None}, 'channel_scores': {},
                'scan_ms': 0, 'scan_source': 'router-miwifi' if self.adapter_id == ROUTER_SOURCE_ID else ('native-wifi' if PLATFORM == 'windows' else PLATFORM),
                'scan_status': 'waiting', 'driver_scan_completed': False, 'error': None}
            latest['adapter_id'] = self.adapter_id
            latest['scan_in_progress'] = self.scanning or self.latest is None
            latest['refresh_seconds'] = self.interval
            latest['age_seconds'] = (max(0, round(time.time() - self.completed_at, 2))
                                     if self.latest is not None and self.completed_at else None)
            return latest

    def _run(self):
        self.completed_at = 0
        while not self.stop.is_set():
            with self.lock:
                self.scanning = True
                adapter_id = self.adapter_id
                generation = self.generation
            try:
                fresh = snapshot(adapter_id) if adapter_id else snapshot()
            except Exception as exc:
                fresh = {'timestamp': datetime.now(timezone.utc).isoformat(),
                         'platform': PLATFORM, 'version': APP_VERSION, 'networks': [],
                         'info': {'connected': None}, 'channel_scores': {},
                         'error': str(exc), 'scan_ms': 0, 'scan_source': 'router-miwifi' if adapter_id == ROUTER_SOURCE_ID else 'native-wifi',
                         'scan_status': 'error', 'driver_scan_completed': False}
            with self.lock:
                if generation != self.generation:
                    self.scanning = False
                    continue
                # Keep last successful scan if a transient call fails.
                if fresh.get('driver_scan_completed', True) or self.latest is None:
                    self.latest = fresh
                    if fresh.get('driver_scan_completed', True): self.completed_at = time.time()
                elif fresh.get('error'):
                    self.latest = {**self.latest, 'error': fresh['error'],
                                   'scan_status': fresh.get('scan_status'),
                                   'driver_scan_completed': False}
                # Preserve timestamp of last confirmed scan on failure.
                self.scanning = False
                delay = max(self.interval, 25) if adapter_id == ROUTER_SOURCE_ID else self.interval
            self.wake.wait(delay)
            self.wake.clear()


SCAN_CACHE = ScanCache()


def live_signal(adapter_id=None):
    if adapter_id == ROUTER_SOURCE_ID:
        return {'timestamp': datetime.now(timezone.utc).isoformat(), 'connected': None,
                'estimated': False, 'network_updates': [], 'source': 'router-miwifi'}
    if adapter_id:
        effective = adapter_by_id(adapter_id)
        effective_id = (effective or {}).get('id') or adapter_id
        if effective_id and not is_wifi_adapter(effective_id):
            return {'timestamp': datetime.now(timezone.utc).isoformat(), 'connected': None,
                    'estimated': False, 'network_updates': [], 'source': 'wired'}
    else:
        adapters = wifi_adapters()
        if adapters and not any(a.get('kind') == 'wifi' for a in adapters):
            effective = selected_adapter(None)
            effective_id = (effective or {}).get('id')
            if effective_id and not is_wifi_adapter(effective_id):
                return {'timestamp': datetime.now(timezone.utc).isoformat(), 'connected': None,
                        'estimated': False, 'network_updates': [], 'source': 'wired'}
    # Fast read of connected Wi-Fi AP only; never claims a fresh full scan.
    value = {'timestamp': datetime.now(timezone.utc).isoformat(),
             'connected': None, 'estimated': PLATFORM == 'windows'}
    if PLATFORM == 'windows':
        link = native_wifi.current_connection(adapter_id)
        if link:
            current = {'ssid':link['ssid'], 'bssid':link['bssid'],
                'dbm':link.get('dbm', dbm_from_percent(link['signal_percent']))}
            value['connected'] = current
            value['estimated'] = 'dbm' not in link
            # Per-BSSID BSS values are the most recent observations, not active RF scans.
            bss = native_wifi.read_bss(adapter_id)
            if bss:
                value['network_updates'] = bss
                match = next((n for n in bss if n['bssid'] == current['bssid']), None)
                if match: current.update({'dbm': match['dbm'], 'channel': match['channel']});value['estimated'] = False
    elif PLATFORM == 'linux' and shutil.which('iw'):
        raw, rc = command(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE', 'dev', 'status'], timeout=4)
        iface = adapter_id or next((v[0] for line in raw.splitlines() if len(v := split_nmcli(line)) >= 3 and v[1] == 'wifi' and v[2].startswith('connected')), None)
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


def identify_lan_device(dev, gateway=None):
    """Annotate a LAN device without confusing hardware identity with network role.

    Per-device matches in known_devices.json can be owner-confirmed; an OUI
    remains only a weak hint. Labels from the router are never discarded.
    """
    mac = str(dev.get('mac') or '').upper().replace('-', ':')
    identified = dict(dev)
    vendor = adapter_support.vendor_from_mac(mac)
    if vendor:
        identified['vendor'] = vendor
    if gateway and identified.get('ip') == gateway:
        identified['type'] = 'Роутер'
    hints = read_json(ROOT / 'known_devices.json', {})
    hint = hints.get(mac) if isinstance(hints, dict) else None
    role = identified.get('type')
    can_classify = role in ('Клиент роутера', 'Устройство')

    if (isinstance(hint, dict) and hint.get('type') == 'IP-камера' and
            hint.get('confidence') == 'user-confirmed' and can_classify):
        # Confirmed identity is limited to this exact MAC, not the whole OUI.
        identified['network_role'] = role
        identified['type'] = 'IP-камера'
        identified['device_kind'] = 'camera'
        identified['model'] = str(hint.get('model') or '')[:80]
        identified['classification_confidence'] = 'user-confirmed'
        identified['classification_note'] = 'Модель подтверждена владельцем для данного MAC'
    elif mac.startswith('E4:AA:EC:') and can_classify:
        identified['network_role'] = role
        identified['type'] = 'Возможно IP-камера'
        identified['device_kind'] = 'camera_possible'
        identified['classification_note'] = 'По OUI Tianjin Hualai; модель не подтверждена'
        identified['classification_confidence'] = 'low'
        if not (identified.get('name') or identified.get('hostname')):
            identified['name'] = 'Xiaomi / Hualai (возможно камера)'

    if isinstance(hint, dict):
        # Operator-defined client names and identities are stronger than catalogs.
        if not identified.get('name'):
            identified['name'] = str(hint.get('name') or '')[:80]
        identified['vendor'] = str(hint.get('vendor') or vendor or '')[:80]
        identified['source'] = str(hint.get('source') or 'Локальная база известных устройств')[:100]
        if hint.get('type') == 'Mesh-узел' and identified.get('ip') != gateway:
            identified['type'] = 'Mesh-узел'

    # Mi Home is an OPTIONAL, separate SQLite database. Xiaomi MiOT model
    # identifiers can come from the router, a manual MAC link, or a confirmed
    # local record. OUI never supplies a model ID.
    linked = MIHOME_CATALOG.linked_model(mac) if MIHOME_CATALOG.active() else None
    api_model = mi_home_db.valid_model(dev.get('miot_model'))
    confirmed = mi_home_db.valid_model(hint.get('miot_model')) if isinstance(hint, dict) else None
    model_id = linked or api_model or confirmed
    match = MIHOME_CATALOG.get(model_id) if model_id else None
    if match:
        identified['catalog_model_id'] = match['model']
        identified['catalog_name'] = match['name']
        identified['catalog_category'] = match['category']
        identified['catalog_region'] = match['region']
        identified['catalog_match_source'] = ('Ручная привязка MAC' if linked else
                                             'Идентификатор модели MiWiFi' if api_model else
                                             'Подтверждённая локальная запись')
        if not identified.get('model'):
            identified['model'] = match['name'] or match['model']
        if identified.get('type') in ('Устройство','Клиент роутера') and '.camera.' in match['model'].lower():
            identified['network_role'] = identified['type']
            identified['type'] = 'IP-камера'
            identified['device_kind'] = 'camera'
            identified['classification_confidence'] = 'exact-model-id'
            identified['classification_note'] = ('Точная модель Mi Home: ' + identified['catalog_match_source'])
        # Do NOT modify Mesh/router/AP roles. Device model != network role.
    return identified


def scan_devices(active=False):
    if SCAN_CACHE.adapter_id == ROUTER_SOURCE_ID:
        devices = router_read_devices()
        return {**devices, 'scanned': True, 'gateway': ROUTER_SESSION.status().get('ip'),
                'local_ip': adapter_addresses(None).get('ip')}
    addresses = adapter_addresses(SCAN_CACHE.adapter_id)
    info_ip = addresses['ip']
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
    gw = addresses['gateway']
    try:
        subnet = ipaddress.ip_network(f'{info_ip}/24', strict=False) if info_ip else None
    except ValueError:
        subnet = None
    filtered = []
    for dev in devices.values():
        if subnet and ipaddress.ip_address(dev['ip']) not in subnet:
            continue
        dev = identify_lan_device(dev, gw)
        if dev['ip'] == info_ip: dev['type'] = 'Этот компьютер'
        filtered.append(dev)
    if info_ip and info_ip not in devices:
        filtered.append({'ip': info_ip, 'mac': None, 'hostname': socket.gethostname(), 'type': 'Этот компьютер'})
    filtered.sort(key=lambda d: tuple(int(s) for s in d['ip'].split('.')))
    return {'devices': filtered, 'scanned': bool(active), 'timestamp': datetime.now(timezone.utc).isoformat(), 'gateway': gw, 'local_ip': info_ip}


def ping_host(host, timeout=3):
    if not host: return {'ok': False, 'detail': 'Адрес не определён'}
    args = ['ping', '-n', '1', '-w', str(int(timeout * 1000)), host] if PLATFORM == 'windows' else ['ping', '-c', '1', '-W', str(max(1, int(timeout))), host]
    start = time.perf_counter()
    out, code = command(args, timeout=timeout + 2)
    elapsed = (time.perf_counter() - start) * 1000
    # Windows and Linux native ping response: no process startup overhead.
    m = re.search(r'(?i)(?:time|время|zeit)\s*[=<]\s*(\d+(?:[,.]\d+)?)\s*(?:ms|мс)',out)
    ms = float(m.group(1).replace(',','.')) if code == 0 and m else None
    return {'ok':code == 0, 'ms':ms, 'elapsed_ms':round(elapsed,1),
            'detail': (f'{ms:g} мс' if ms is not None else f'Ответ получен (~{elapsed:.0f} мс с запуском команды)') if code == 0 else 'Нет ответа на ICMP'}


def diagnostics():
    tests = []
    def add(name, ok, detail): tests.append({'name': name, 'ok': bool(ok), 'detail': detail})
    addresses = adapter_addresses(SCAN_CACHE.adapter_id)
    ip, gw = addresses['ip'], addresses['gateway']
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


def router_ping():
    addresses = adapter_addresses(SCAN_CACHE.adapter_id)
    gw = ROUTER_SESSION.status().get('ip') if SCAN_CACHE.adapter_id == ROUTER_SOURCE_ID else addresses['gateway']
    if not gw:
        return {'ip': None, 'ok': False, 'ms': None, 'detail': 'У выбранного адаптера нет IPv4-шлюза',
                'timestamp': datetime.now(timezone.utc).isoformat()}
    result = ping_host(gw,timeout=1.25)
    return {**result, 'ip':gw, 'timestamp':datetime.now(timezone.utc).isoformat()}


read_json = settings_service.read_json
write_json = settings_service.write_json
SETTINGS = settings_service.SettingsService(DATA / 'settings.json', LOCK)



ROUTER_SESSION = router_miwifi.RouterSession()
TWOIP_GEO = twoip_location.GeoLocator(WEB / '2ip-servers.json', DATA / '2ip_api_token.txt')
MIHOME_CATALOG = mi_home_db.MiHomeCatalog(DATA)
try:
    LOCAL_DB_IMPORT = MIHOME_CATALOG.import_local_candidates()
except (mi_home_db.CatalogError, OSError) as exc:
    LOCAL_DB_IMPORT = None
    print(f'Mi Home SQLite в data/ не импортирован автоматически: {exc}', file=sys.stderr)


def router_state():
    info = ROUTER_SESSION.status()
    addresses = adapter_addresses(SCAN_CACHE.adapter_id)
    return {**info, 'suggested_ip': addresses.get('gateway'), 'local_ip': addresses.get('ip')}


def router_read_devices():
    payload = ROUTER_SESSION.api('misystem/devicelist')
    devices = router_miwifi.parse_clients(payload)
    # Names/OUI aliases from the local database are supplementary, not router claims.
    return {'devices': [identify_lan_device(d) for d in devices], 'source': 'router',
            'timestamp': datetime.now(timezone.utc).isoformat()}


def router_read_mesh():
    """Merge Mesh claims from independent router APIs, with source diagnostics.

    A successful empty topology response does not prove that the Mesh link is
    disconnected; some RA67 firmwares expose leaves in the device list instead.
    """
    nodes, sources, by_mac = [], [], {}
    success = 0
    for route in ('misystem/topo_graph', 'misystem/devicelist', 'xqnetwork/topo_graph'):
        # Avoid trying the optional cross-firmware route if already confirmed.
        if route == 'xqnetwork/topo_graph' and nodes: break
        try:
            payload = ROUTER_SESSION.api(route)
            found = router_miwifi.parse_mesh_topology(payload)
            source = router_miwifi.mesh_response_shape(payload)
            sources.append({'api': route, 'status': 'ok', 'found': len(found), **source})
            success += 1
            for node in found:
                mac = node.get('mac')
                if mac and mac in by_mac:
                    original = by_mac[mac]
                    for key in ('name', 'ip', 'model', 'parent', 'online'):
                        if not original.get(key) and node.get(key): original[key] = node[key]
                    continue
                enriched = {**node, 'api': route}
                nodes.append(enriched)
                if mac: by_mac[mac] = enriched
        except (router_miwifi.RouterError, ValueError, TimeoutError, OSError) as exc:
            sources.append({'api': route, 'status': 'error', 'message': str(exc)[:240]})
    # The regular 'Устройства' page discovers machines from the OS neighbour/
    # ARP table and identifies saved Mesh devices by MAC. Keep that evidence
    # separate from topology claims: an ARP entry can be stale and it cannot
    # prove that a Wi-Fi mesh link is currently healthy.
    if not nodes:
        try:
            addresses = adapter_addresses(None)
            local = ipaddress.ip_address(addresses['ip']) if addresses.get('ip') else None
            subnet = ipaddress.ip_network(f'{local}/24', strict=False) if local and local.is_private else None
            gateway_mac = None
            discovered = 0
            for ip, dev in arp_entries().items():
                if subnet is None or ipaddress.ip_address(ip) not in subnet:
                    continue
                device = identify_lan_device(dev, addresses.get('gateway'))
                if device.get('type') != 'Mesh-узел':
                    continue
                mac = str(device.get('mac') or '').upper()
                if not MAC_RE.fullmatch(mac) or mac in by_mac:
                    continue
                nodes.append({'mac': mac, 'name': device.get('name') or 'Mesh-устройство',
                              'ip': ip, 'model': '', 'parent': None, 'online': None,
                              'type': 'Mesh-кандидат (LAN)', 'api': 'local/arp',
                              'topology_confirmed': False})
                by_mac[mac] = nodes[-1]
                discovered += 1
            sources.append({'api': 'local/arp', 'status': 'ok', 'found': discovered,
                            'note': 'Кэш соседей ПК; не подтверждает активность Mesh'})
        except (OSError, ValueError, TypeError) as exc:
            sources.append({'api': 'local/arp', 'status': 'error', 'message': str(exc)[:160]})
    if success == 0 and not nodes:
        raise router_miwifi.RouterError('Не удалось получить Mesh-данные ни от одного API роутера. ' +
                                       '; '.join(x['api'] + ': ' + x.get('message', 'error') for x in sources)[:350])
    return {'nodes': nodes, 'source': 'router+local' if any(x.get('api') == 'local/arp' for x in nodes) else 'router',
            'diagnostics': {'sources': sources,
                            'message': ('Обнаружен известный Mesh-роутер в локальном ARP-кэше, но API роутера не подтвердил его Mesh-статус.'
                                        if nodes and all(n.get('api') == 'local/arp' for n in nodes) else
                                        'Роутер не сообщил узлы по проверенным API; это не подтверждает разрыв Mesh.' if not nodes else None)},
            'timestamp': datetime.now(timezone.utc).isoformat()}


def router_info():
    """Expose a credential-free summary of router state, never raw API data.

    newstatus/wifi_detail_all may include saved wireless passwords on some
    firmwares; none of those fields are forwarded to the browser.
    """
    sources = {}
    for route in ('misystem/router_info', 'misystem/router_name', 'misystem/status'):
        try:
            raw = ROUTER_SESSION.api(route)
            if route == 'misystem/router_name':
                data = {k: raw[k][:80] for k in ('name', 'locale')
                        if isinstance(raw.get(k), str)}
            elif route == 'misystem/router_info':
                data = {k: raw[k] for k in ('name', 'model', 'hardware', 'mac', 'platform', 'version')
                        if isinstance(raw.get(k), (str, int)) and len(str(raw[k])) <= 80}
                # Some models nest hardware but may include serial and keys: whitelist only.
                hw = raw.get('hardware')
                if isinstance(hw, dict):
                    data['hardware'] = {k: hw[k] for k in ('platform', 'version', 'mac')
                                        if isinstance(hw.get(k), str) and len(hw[k]) <= 80}
            else:
                data = {}
                for k in ('cpu', 'mem', 'wan'):
                    group = raw.get(k)
                    if isinstance(group, dict):
                        permitted = {'cpu':('load', 'core'), 'mem':('usage', 'total'), 'wan':('ip',)}[k]
                        data[k] = {x: group[x] for x in permitted if isinstance(group.get(x), (int,float,str)) and len(str(group[x])) <= 60}
            sources[route] = {'ok':True, 'data':data}
        except router_miwifi.RouterError as exc:
            sources[route] = {'ok':False, 'error':str(exc)[:200]}
    return {'sources':sources, 'source':'router', 'timestamp':datetime.now(timezone.utc).isoformat()}


def router_command(payload):
    """Explicit, validated administrative actions; no generic API passthrough."""
    action = payload.get('action')
    required_confirm = {'rename':'CHANGE_NAME', 'reboot':'REBOOT_ROUTER',
                        'device_wan':'CHANGE_DEVICE_INTERNET'}
    if action not in required_confirm or payload.get('confirm') != required_confirm[action]:
        raise router_miwifi.RouterError('Команда требует отдельного подтверждения.')
    if action == 'rename':
        name = payload.get('name')
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 24:
            raise router_miwifi.RouterError('Введите имя роутера длиной до 24 символов.')
        old = ROUTER_SESSION.api('misystem/router_name')
        locale = old.get('locale', '')
        if not isinstance(locale, str): locale = ''
        result = ROUTER_SESSION.command('rename', name=name, locale=locale)
    elif action == 'reboot':
        result = ROUTER_SESSION.command('reboot')
    else:
        mac = payload.get('mac')
        allow = payload.get('allow')
        if not isinstance(mac, str) or not MAC_RE.fullmatch(mac) or type(allow) is not bool:
            raise router_miwifi.RouterError('Некорректные MAC-адрес или режим доступа.')
        clients = router_miwifi.parse_clients(ROUTER_SESSION.api('misystem/devicelist'))
        device = next((d for d in clients if d['mac'] == mac.upper().replace('-', ':')), None)
        if not device:
            raise router_miwifi.RouterError('Устройство отсутствует в актуальном списке клиентов роутера.')
        if device.get('type') != 'Клиент роутера':
            raise router_miwifi.RouterError('Нельзя менять WAN-доступ роутеров, Mesh-узлов и точек доступа.')
        addresses = adapter_addresses(None)
        local_ip = addresses.get('ip')
        if device.get('ip') and device['ip'] in {local_ip, ROUTER_SESSION.status().get('ip'), addresses.get('gateway')}:
            raise router_miwifi.RouterError('Изменение доступа управляющего ПК или роутера запрещено.')
        if not allow and not local_ip:
            raise router_miwifi.RouterError('IP компьютера неизвестен: отключение клиента запрещено во избежание потери доступа.')
        result = ROUTER_SESSION.command('device_wan', mac=device['mac'], allow=allow)
        result['mac'] = device['mac']
        result['allow'] = allow
    return {**result, 'timestamp':datetime.now(timezone.utc).isoformat(),
            'note':'API принял команду, но фактическое завершение действия необходимо проверить отдельно.'}


def router_scan_wifi():
    payload = ROUTER_SESSION.api('xqnetwork/wifi_list')
    return {'networks': router_miwifi.parse_wifi_scan(payload), 'source': 'router',
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'note': 'Результат API роутера, не ПК. Полнота списка зависит от прошивки.'}

class Handler(BaseHTTPRequestHandler):
    # Configured in main(); LAN mode is opt-in and token-protected.
    allow_lan = False
    lan_hosts = set()
    lan_urls = []
    access_token = None

    def trusted_request(self):
        path = urllib.parse.urlsplit(self.path).path
        host = self.headers.get('Host', '')
        permitted_hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
        if Handler.allow_lan:
            permitted_hosts.update(Handler.lan_hosts)
        if host not in permitted_hosts:
            self.send(403, {'error': 'Доступ разрешён только с локального адреса или адреса этого ПК в LAN.'})
            return False
        origin = self.headers.get('Origin')
        if origin and origin not in {f'http://{h}' for h in permitted_hosts}:
            self.send(403, {'error': 'Внешние сайты не могут вызывать локальный API.'})
            return False
        local_host = host.split(':')[0].strip('[]') in ('127.0.0.1', 'localhost', '::1')
        if Handler.access_token and path.startswith('/api/') and not local_host:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            supplied = self.headers.get('X-LAN-Token') or query.get('token', [None])[0]
            if supplied != Handler.access_token:
                self.send(403, {'error': 'Недействительный токен доступа. Откройте адрес из окна запуска программы.'})
                return False
        return True

    server_version = f'WiFiAnalyzerPC/{APP_VERSION}'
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
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; worker-src 'self'; connect-src 'self' https: wss://*.2ipcore.com:* wss://speedtest-2ip.kovrov.net:8001 wss://2ip.nadym.tv:8001; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self.trusted_request(): return
        path = urllib.parse.urlsplit(self.path).path
        try:
            if path == '/api/snapshot': return self.send(200, SCAN_CACHE.get())
            if path == '/api/live': return self.send(200, live_signal(SCAN_CACHE.adapter_id))
            if path == '/api/speed/geolocation':
                refresh = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('refresh', ['0'])[0] == '1'
                try: return self.send(200, TWOIP_GEO.nearest(refresh=refresh))
                except (ValueError, RuntimeError, OSError) as exc: return self.send(503, {'error': str(exc)})
            if path == '/api/speed/servers':
                return self.send(200, TWOIP_GEO.catalog())
            if path == '/api/lan':
                return self.send(200, {'enabled': Handler.allow_lan, 'urls': Handler.lan_urls})
            if path == '/api/adapters':
                return self.send(200, {'adapters': wifi_sources(), 'selected': SCAN_CACHE.adapter_id})
            if path == '/api/devices': return self.send(200, scan_devices())
            if path == '/api/device-db/status': return self.send(200, MIHOME_CATALOG.status())
            if path == '/api/device-db/search':
                q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('q', [''])[0]
                return self.send(200, {'results': MIHOME_CATALOG.search(q)})
            if path == '/api/router/session': return self.send(200, router_state())
            if path == '/api/router/info': return self.send(200, router_info())
            if path == '/api/router/devices': return self.send(200, router_read_devices())
            if path == '/api/router/mesh':
                return self.send(200, router_read_mesh())
            if path == '/api/router/radios':
                return self.send(200, {'radios': router_miwifi.parse_router_radios(ROUTER_SESSION.api('xqnetwork/wifi_detail_all')),
                                      'source': 'router'})
            if path == '/api/settings': return self.send(200, SETTINGS.load())
            if path == '/api/health': return self.send(200, {'ok': True, 'platform': PLATFORM, 'version': APP_VERSION})
            files = {'/': 'index.html', '/index.html': 'index.html', '/app.js': 'app.js', '/qrcode.js': 'qrcode.js', '/styles.css': 'styles.css', '/original.css': 'original.css', '/material.css': 'material.css', '/speed-custom.css': 'speed-custom.css', '/router.css': 'router.css', '/2ip-servers.json': '2ip-servers.json', }
            if path in files:
                filename = WEB / files[path]
                if not filename.is_file(): return self.send(404, {'error': 'Файл не найден'})
                content_type = ('text/html' if filename.suffix == '.html' else 'text/javascript' if filename.suffix == '.js' else 'application/json' if filename.suffix == '.json' else 'text/css') + '; charset=utf-8'
                return self.send(200, filename.read_bytes(), content_type)
            return self.send(404, {'error': 'Неизвестный маршрут'})
        except mi_home_db.CatalogError as exc:
            return self.send(400, {'error': str(exc)})
        except Exception as exc:
            return self.send(500, {'error': str(exc)})

    def read_body(self, max_bytes=100000):
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError: raise ValueError('Некорректный размер запроса')
        if length < 1 or length > max_bytes: raise ValueError('Неверный размер запроса')
        obj = json.loads(self.rfile.read(length))
        if not isinstance(obj, dict): raise ValueError('Ожидается JSON-объект')
        return obj

    def do_POST(self):
        if not self.trusted_request(): return
        path = urllib.parse.urlsplit(self.path).path
        # No network-wide listener; routes are reachable only from localhost.
        try:
            if path == '/api/snapshot/refresh':
                SCAN_CACHE.request_refresh()
                return self.send(200, {'queued': True})
            if path == '/api/devices/scan': return self.send(200, scan_devices(active=True))
            if path == '/api/device-db/import':
                # Stream to a local temporary file, NOT JSON/base64 in memory.
                try: length = int(self.headers.get('Content-Length', '0'))
                except ValueError: raise ValueError('Неверная длина файла.')
                if not 4 <= length <= mi_home_db.MAX_UPLOAD:
                    return self.send(413, {'error': 'Максимальный размер загрузки: 65 МиБ.'})
                temp_path = None
                try:
                    with tempfile.NamedTemporaryFile(prefix='mihome_upload_', suffix='.dat', dir=DATA, delete=False) as out:
                        temp_path = Path(out.name)
                        remaining = length
                        while remaining:
                            chunk = self.rfile.read(min(1024 * 1024, remaining))
                            if not chunk: raise ValueError('Неполная передача файла SQLite/ZIP.')
                            out.write(chunk)
                            remaining -= len(chunk)
                    return self.send(200, MIHOME_CATALOG.import_file(temp_path))
                finally:
                    if temp_path is not None: temp_path.unlink(missing_ok=True)
            if path == '/api/device-db/enable':
                return self.send(200, MIHOME_CATALOG.set_enabled(self.read_body(max_bytes=500).get('enabled')))
            if path == '/api/device-db/link':
                obj = self.read_body(max_bytes=1000)
                return self.send(200, MIHOME_CATALOG.link(obj.get('mac'), obj.get('model')))
            if path == '/api/device-db/unlink':
                return self.send(200, MIHOME_CATALOG.unlink(self.read_body(max_bytes=500).get('mac')))
            if path == '/api/diagnostics': return self.send(200, diagnostics())
            if path == '/api/router/ping': return self.send(200, router_ping())
            if path == '/api/router/probe':
                obj = self.read_body(max_bytes=512)
                addresses = adapter_addresses(None)
                return self.send(200, router_discovery.http_probe(obj.get('ip'), addresses.get('ip')))
            if path == '/api/router/discover':
                addresses = adapter_addresses(None)
                return self.send(200, router_discovery.discover(addresses.get('ip')))
            if path == '/api/router/command':
                obj = self.read_body(max_bytes=1024)
                return self.send(200, router_command(obj))
            if path == '/api/router/logout':
                result = ROUTER_SESSION.logout()
                if SCAN_CACHE.adapter_id == ROUTER_SOURCE_ID:
                    SCAN_CACHE.set_adapter(None)
                    saved = read_json(DATA / 'settings.json', {})
                    saved['adapter_id'] = None
                    write_json(DATA / 'settings.json', saved)
                return self.send(200, result)
            if path == '/api/router/wifi/scan':
                if SCAN_CACHE.adapter_id == ROUTER_SOURCE_ID:
                    # Already driven by the shared worker; queue another scan
                    # instead of starting a competing slow APCLI scan.
                    SCAN_CACHE.request_refresh()
                    current = SCAN_CACHE.get()
                    return self.send(200, {'networks': current.get('networks', []), 'source': 'router',
                        'pending': True, 'timestamp': current.get('timestamp'),
                        'note': 'Сканирование выполняется в общем фоновом потоке.'})
                result = router_scan_wifi()
                return self.send(200, result)
            if path == '/api/router/login':
                obj = self.read_body(max_bytes=2048)
                addresses = adapter_addresses(SCAN_CACHE.adapter_id)
                ip = obj.get('ip') or addresses['gateway']
                return self.send(200, ROUTER_SESSION.login(ip, obj.get('password'), addresses['ip']))
            if path == '/api/settings':
                length = int(self.headers.get('Content-Length', '0'))
                if length > 100000: return self.send(413, {'error': 'Размер данных превышен'})
                obj = json.loads(self.rfile.read(length))
                if not isinstance(obj, dict): return self.send(400, {'error': 'Ожидается объект'})
                data = SETTINGS.save(obj, lambda candidate: any(
                    a['id'] == candidate and (a['id'] != ROUTER_SOURCE_ID or a['state'] == 'connected')
                    for a in wifi_sources()))
                SCAN_CACHE.configure(data['refresh_seconds'])
                SCAN_CACHE.set_adapter(data['adapter_id'])
                return self.send(200, data)
            return self.send(404, {'error': 'Неизвестный маршрут'})
        except ValueError as exc: return self.send(400, {'error': str(exc)})
        except Exception as exc: return self.send(500, {'error': str(exc)})


def main():
    parser = argparse.ArgumentParser(description='WiFi Analyzer PC — локальная веб-версия анализатора Wi-Fi')
    parser.add_argument('--port', type=int, default=8765, help='Локальный порт, по умолчанию 8765')
    parser.add_argument('--no-browser', action='store_true', help='Не открывать браузер автоматически')
    parser.add_argument('--lan', action='store_true', help='Слушать также на LAN-адресе (доступ с телефона/другого ПК)')
    parser.add_argument('--token', default=None, help='Токен доступа для LAN-режима (иначе генерируется случайный)')
    args = parser.parse_args()
    token = args.token or (secrets.token_urlsafe(12) if args.lan else None)
    Handler.allow_lan = bool(args.lan)
    Handler.access_token = token
    addresses = local_addresses() if args.lan else set()
    primary = local_ip()
    ordered = ([primary] if primary in addresses else []) + sorted(a for a in addresses if a != primary)
    Handler.lan_hosts = {f'{ip}:{args.port}' for ip in addresses}
    Handler.lan_urls = [f'http://{ip}:{args.port}/?token={token}' for ip in ordered] if args.lan else []
    try:
        server = ThreadingHTTPServer(('0.0.0.0' if args.lan else '127.0.0.1', args.port), Handler)
    except OSError as exc:
        print(f'Не удалось запустить сервер: {exc}', file=sys.stderr)
        raise SystemExit(1)
    saved = read_json(DATA / 'settings.json', {})
    SCAN_CACHE.configure(saved.get('refresh_seconds', 4))
    chosen = saved.get('adapter_id')
    if chosen and any(x['id'] == chosen for x in wifi_adapters()):
        SCAN_CACHE.set_adapter(chosen)
    SCAN_CACHE.start()
    url = f'http://127.0.0.1:{args.port}'
    print(f'WiFi Analyzer PC {APP_VERSION} · {PLATFORM}')
    print(f'Откройте {url} (Ctrl+C для выхода). Доступ только с этого компьютера.')
    if args.lan:
        for url in Handler.lan_urls:
            print(f'LAN-доступ: {url}')
        print('Токен обязателен. Не публикуйте ссылку: через неё доступны команды роутера.')
        print(f'Если с телефона не открывается, разрешите входящий трафик на порт {args.port} в брандмауэре Windows.')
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
