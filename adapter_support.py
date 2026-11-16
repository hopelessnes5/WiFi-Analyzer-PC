"""Adapter inventory, per-adapter IPv4/gateway and offline IEEE OUI lookup.
No external MAC lookup: addresses stay on the user's computer.
"""
from functools import lru_cache
from pathlib import Path
import ipaddress
import json
import re
import sys
import threading
import time
import native_wifi

ROOT = Path(__file__).resolve().parent
PLATFORM = 'windows' if sys.platform.startswith('win') else 'macos' if sys.platform == 'darwin' else 'linux'
CACHE_LOCK = threading.RLock()
WIN_CACHE = {'time': 0.0, 'entries': []}


def valid_ipv4(value):
    try:
        obj = ipaddress.IPv4Address(str(value))
        return str(obj) if not obj.is_unspecified and not obj.is_multicast and not obj.is_loopback else None
    except (ValueError, TypeError):
        return None


def normalize_guid(value):
    return str(value or '').strip().strip('{}').lower()


def ps_inventory(command):
    # OS-independent property names; no dependence on localized netsh output.
    script = ("$ErrorActionPreference='SilentlyContinue'; "
              "@(Get-NetAdapter -IncludeHidden | ForEach-Object { "
              "$p=Get-NetIPConfiguration -InterfaceIndex $_.ifIndex; "
              "[pscustomobject]@{id=$_.InterfaceGuid.ToString();name=$_.Name;"
              "description=$_.InterfaceDescription;status=[string]$_.Status;"
               "virtual=[bool]$_.Virtual;"
              "ip=(@($p.IPv4Address|Select-Object -First 1 -ExpandProperty IPv4Address)[0]);"
              "gateway=(@($p.IPv4DefaultGateway|Select-Object -First 1 -ExpandProperty NextHop)[0])} "
              "}) | ConvertTo-Json -Compress -Depth 3")
    raw, code = command(['powershell.exe','-NoProfile','-NonInteractive','-Command',script], timeout=12)
    if code or not raw.strip():
        return []
    try:
        parsed = json.loads(raw.strip().lstrip('\ufeff'))
        values = parsed if isinstance(parsed, list) else [parsed]
        return [{**v, 'id': normalize_guid(v.get('id')), 'ip': valid_ipv4(v.get('ip')),
                 'gateway': valid_ipv4(v.get('gateway'))} for v in values if isinstance(v, dict)]
    except (ValueError, TypeError):
        return []


def windows_inventory(command):
    now = time.monotonic()
    with CACHE_LOCK:
        if now - WIN_CACHE['time'] < 20:
            return list(WIN_CACHE['entries'])
        entries = ps_inventory(command)
        # Avoid repeated costly PowerShell launches if it is missing.
        WIN_CACHE['entries'] = entries
        WIN_CACHE['time'] = time.monotonic()
        return list(entries)


def _adapter_kind(details):
    text = ' '.join(str(details.get(k) or '') for k in ('name', 'description', 'interface_name')).lower()
    if any(x in text for x in ('wi-fi', 'wifi', 'wireless', '802.11', 'wlan', 'беспровод')):
        return 'wifi'
    if any(x in text for x in ('ethernet', 'gigabit', 'fast ethernet', 'lan', 'realtek', 'intel(r) ethernet', 'ethernet controller')):
        return 'ethernet'
    return 'other'


def list_adapters(command):
    if PLATFORM == 'windows':
        native = {normalize_guid(n['id']): n for n in native_wifi.list_interfaces()}
        meta = {normalize_guid(m.get('id')): m for m in windows_inventory(command)}
        # Wi-Fi first in driver enumeration order, then physical Ethernet/LAN.
        order = list(native) + [g for g in meta if g not in native]
        result, seen = [], set()
        for guid in order:
            if not guid or guid in seen:
                continue
            details = meta.get(guid, {})
            nitem = native.get(guid, {})
            hardware = (details.get('description') or '').strip()
            interface_name = (details.get('name') or '').strip()
            native_description = (nitem.get('description') or '').strip()
            low = (hardware + ' ' + native_description + ' ' + interface_name).lower()
            # Only real network hardware: drop virtual miniports, tunnel/debug
            # interfaces, Wi-Fi Direct virtual copies and Bluetooth PAN.
            skip = details.get('virtual') or any(x in low for x in (
                'wan miniport', 'virtual', 'tunneling', '6to4', 'ip-https',
                'kernel debug', 'bluetooth', 'wi-fi direct'))
            if skip:
                continue
            seen.add(guid)
            status_raw = str(details.get('status') or nitem.get('state') or '').lower()
            state = 'connected' if ('up' in status_raw or 'connected' in status_raw) else (
                'disconnected' if status_raw else nitem.get('state', 'unknown'))
            kind = 'wifi' if guid in native else _adapter_kind({'name': interface_name, 'description': hardware})
            # Show only physical Wi-Fi or Ethernet/LAN adapters.
            if kind == 'other':
                continue
            item = {
                'id': guid,
                'name': hardware or native_description or interface_name or guid,
                'description': hardware or native_description or guid,
                'interface_name': interface_name or native_description or hardware,
                'state': state,
                'kind': kind,
                'ip': details.get('ip'),
                'gateway': details.get('gateway'),
            }
            result.append(item)
        # Fallback: if PowerShell inventory unavailable, keep native Wi-Fi list.
        if not result:
            for item in native.values():
                guid = normalize_guid(item['id'])
                result.append({**item, 'id': guid, 'name': item.get('description') or item.get('name') or guid,
                               'description': item.get('description') or guid, 'interface_name': item.get('name') or guid,
                               'kind': 'wifi', 'ip': None, 'gateway': None})
        return result
    if PLATFORM == 'linux':
        raw, _ = command(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device', 'status'], timeout=8)
        result = []
        for line in raw.splitlines():
            parts = []; curr = ''; escaped = False
            for c in line:
                if escaped: curr += c; escaped = False
                elif c == '\\': escaped = True
                elif c == ':': parts.append(curr); curr = ''
                else: curr += c
            parts.append(curr)
            if len(parts) >= 3 and parts[1] in ('wifi', 'ethernet'):
                kind = 'wifi' if parts[1] == 'wifi' else 'ethernet'
                result.append({'id':parts[0],'name':parts[0],
                               'description':parts[3] if len(parts)>3 else '',
                               'state':parts[2], 'kind': kind})
        return result
    raw, _ = command(['networksetup', '-listallhardwareports'], timeout=6)
    result, port = [], None
    for line in raw.splitlines():
        if line.startswith('Hardware Port:'): port=line.split(':', 1)[-1].strip()
        elif line.startswith('Device:') and port:
            iface=line.split(':', 1)[-1].strip()
            low = port.lower()
            if 'wi-fi' in low or 'airport' in low:
                result.append({'id':iface,'name':iface,'description':port,'state':'unknown','kind':'wifi'})
            elif 'ethernet' in low or 'lan' in low or 'thunderbolt' in low or 'usb' in low:
                result.append({'id':iface,'name':iface,'description':port,'state':'unknown','kind':'ethernet'})
    return result


def interface_addresses(adapter, command):
    if not adapter:
        return {'ip': None, 'gateway': None}
    if PLATFORM == 'windows':
        entry = next((a for a in windows_inventory(command) if normalize_guid(a['id']) == normalize_guid(adapter)), None)
        return {'ip': entry.get('ip'), 'gateway': entry.get('gateway')} if entry else {'ip':None,'gateway':None}
    if PLATFORM == 'linux':
        raw, _ = command(['ip','-4','-o','addr','show','dev',adapter],timeout=5)
        m = re.search(r'\binet\s+(\d+\.\d+\.\d+\.\d+)',raw)
        ip = valid_ipv4(m.group(1)) if m else None
        raw, _ = command(['ip','-4','route','show','default','dev',adapter],timeout=5)
        m = re.search(r'\bvia\s+(\d+\.\d+\.\d+\.\d+)',raw)
        return {'ip':ip,'gateway':valid_ipv4(m.group(1)) if m else None}
    raw, _ = command(['ipconfig','getifaddr',adapter],timeout=4)
    ip = valid_ipv4(raw.strip())
    raw, _ = command(['route','-n','get','default'],timeout=4)
    matching_iface = re.search(r'\binterface:\s*(\S+)',raw)
    g = re.search(r'\bgateway:\s*(\d+\.\d+\.\d+\.\d+)',raw)
    return {'ip':ip,'gateway':valid_ipv4(g.group(1)) if g and matching_iface and matching_iface.group(1)==adapter else None}


@lru_cache(maxsize=1)
def oui_map():
    db = {}
    try:
        with (ROOT / 'oui_mac.txt').open(encoding='utf-8') as f:
            for line in f:
                prefix, sep, vendor = line.strip().partition(' ')
                if sep and re.fullmatch(r'[0-9A-Fa-f]{6}',prefix):
                    db[prefix.upper()] = vendor.strip()
    except OSError:
        pass
    return db


def vendor_from_mac(mac):
    clean = re.sub(r'[^0-9a-fA-F]', '', str(mac or '')).upper()
    if len(clean) != 12:
        return None
    first = int(clean[:2], 16)
    if first & 1:
        return None   # multicast address
    if first & 2:
        return None   # locally administered/randomized address, OUI not reliable
    return oui_map().get(clean[:6])
