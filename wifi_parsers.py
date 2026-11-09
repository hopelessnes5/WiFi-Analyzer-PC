"""Pure parsers for Wi-Fi scan output."""

import re
import adapter_support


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


def parse_windows_interfaces(raw):
    blocks, current = [], None
    for line in raw.splitlines():
        if ':' not in line:
            continue
        key, val = (v.strip() for v in line.split(':', 1))
        key = key.lower()
        if key in ('name', 'имя', 'название', 'name der schnittstelle'):
            if current: blocks.append(current)
            current = {'name': val}
        else:
            if current is None and key in ('ssid', 'bssid'):
                current = {}
            if current is None: continue
            if key == 'guid': current['guid'] = adapter_support.normalize_guid(val)
            elif key == 'ssid': current['ssid'] = val
            elif key == 'bssid': current['bssid'] = val.upper().replace('-', ':')
            elif any(t in key for t in ('channel','канал','kanal')):
                m = re.search(r'\d+',val)
                if m: current['channel'] = int(m.group())
            elif any(t in key for t in ('signal','сигнал','señal')):
                m = re.search(r'\d+',val)
                if m: current['signal'] = int(m.group())
            elif any(t in key for t in ('receive rate','скорость приема','empfangsrate')):
                m = re.search(r'\d+(?:[,.]\d+)?',val)
                if m: current['rx'] = float(m.group().replace(',','.'))
            elif any(t in key for t in ('transmit rate','скорость передачи','übertragungsrate')):
                m = re.search(r'\d+(?:[,.]\d+)?',val)
                if m: current['tx'] = float(m.group().replace(',','.'))
    if current: blocks.append(current)
    return blocks
