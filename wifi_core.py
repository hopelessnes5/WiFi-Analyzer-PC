"""Pure Wi-Fi normalization and channel scoring helpers."""

import re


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
