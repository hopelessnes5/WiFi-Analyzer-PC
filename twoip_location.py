"""Geolocate the machine's public egress IP via the documented 2ip.io API.

The API token stays on the local Python server; it never appears in HTML/JS or
in responses. The static, saved speed-server catalogue has GPS coordinates.
"""
import json
import math
import os
from pathlib import Path
import threading
import time
from urllib import request, parse, error

API_URL = "https://api.2ip.io/"
TTL_SECONDS = 10 * 60


def validate_catalog(items):
    result=[]
    for item in items:
        if not isinstance(item,dict):continue
        try:
            lat=float(item['lat']);lon=float(item['lon'])
        except (KeyError,TypeError,ValueError):continue
        if not (math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180):continue
        if not isinstance(item.get('id'),str) or not isinstance(item.get('url'),str):continue
        result.append(dict(item,lat=lat,lon=lon))
    return result


def haversine(a,b,c,d):
    """Geographic great-circle distance in kilometers."""
    phi1,phi2=math.radians(float(a)),math.radians(float(c))
    dp=math.radians(float(c)-float(a)); dl=math.radians(float(d)-float(b))
    v=math.sin(dp/2)**2+math.cos(phi1)*math.cos(phi2)*math.sin(dl/2)**2
    return 6371.0088*2*math.asin(math.sqrt(min(1,max(0,v))))


def parse_location(value):
    if not isinstance(value,dict):raise ValueError('Сервис вернул неверный формат JSON')
    try:lat=float(value['lat']);lon=float(value['lon'])
    except (ValueError,TypeError,KeyError):raise ValueError('API 2ip.io не вернул координаты lat/lon') from None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180):
        raise ValueError('API 2ip.io вернул недопустимые координаты')
    return {'ip':str(value.get('ip') or '')[:48], 'city':str(value.get('city') or '')[:100],
            'country':str(value.get('country') or '')[:100], 'code':str(value.get('code') or '')[:3],
            'lat':lat,'lon':lon}


class GeoLocator:
    def __init__(self, static_file, token_file, fetcher=None, clock=None):
        self.static_file=Path(static_file)
        self.token_file=Path(token_file)
        self.fetcher=fetcher or self._fetch
        self.clock=clock or time.monotonic
        self.lock=threading.RLock()
        self.location=None
        self.checked_at=None
        self.last_token=None
        self.servers=validate_catalog(json.loads(self.static_file.read_text(encoding='utf-8')))

    def catalog(self):
        return {'servers':self.servers, 'source':'snapshot', 'count':len(self.servers),
                'message':'Локальный каталог. Онлайн-обновлений нет.'}

    def token(self):
        """Return the configured token, preferring the process environment."""
        from_env=os.environ.get('TWOIP_API_TOKEN','').strip()
        if from_env:return from_env
        try:return self.token_file.read_text(encoding='utf-8').strip()
        except OSError:return ''

    @staticmethod
    def _fetch(token):
        url=API_URL+'?'+parse.urlencode({'token':token})
        rq=request.Request(url,headers={'Accept':'application/json','User-Agent':'WiFiAnalyzerPC/1.9.1'})
        with request.urlopen(rq,timeout=8) as response:
            if not 200<=response.status<300:raise RuntimeError('Ответ API: HTTP '+str(response.status))
            data=response.read(16001)
        if len(data)>16000:raise ValueError('Слишком большой ответ API геолокации')
        return json.loads(data.decode('utf-8'))

    def nearest(self,refresh=False):
        with self.lock:
            key=self.token()
            if not key:raise RuntimeError('Токен 2ip API не настроен (data/2ip_api_token.txt или TWOIP_API_TOKEN)')
            now=self.clock()
            refreshed = refresh or not self.location or key!=self.last_token or self.checked_at is None or now-self.checked_at>TTL_SECONDS
            if refreshed:
                try:
                    raw=self.fetcher(key)
                    self.location=parse_location(raw)
                    self.checked_at=self.clock()
                    self.last_token=key
                except error.HTTPError as exc:
                    raise RuntimeError('2ip API вернул HTTP '+str(exc.code)) from None
                except error.URLError as exc:
                    raise RuntimeError('Не удалось обратиться к 2ip API: ошибка сети/DNS/TLS') from None
                except TimeoutError:
                    raise RuntimeError('2ip API не ответил за 8 секунд') from None
                except json.JSONDecodeError:
                    raise RuntimeError('2ip API вернул некорректный JSON') from None
            loc=self.location
            ranked=sorted(({'id':s['id'],'distance_km':round(haversine(loc['lat'],loc['lon'],s['lat'],s['lon']),1)}
                           for s in self.servers),key=lambda x:x['distance_km'])
            if not ranked:raise RuntimeError('Локальный каталог серверов пуст')
            return {'location':dict(loc),'nearest_id':ranked[0]['id'],'ranked':ranked,
                    'source':'2ip-api','cached':not refreshed,
                    'method':'geo-distance','note':'Ближайший географически; минимальная задержка не гарантируется'}
