"""v1.8: virtual router source and live 2ip.io server directory."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import speed_platforms


def page_fixture(ids=(780, 1176, 1488)):
    platforms = [{'id': str(n), 'cityId': str(n+7),
                  'url': f'wss://server-{n}.2ipcore.com:8002/ws',
                  'adTitle': f'Host {n}'} for n in ids]
    markers = [{'cityId': str(n+7), 'name': f'Город {n}'} for n in ids]
    return 'window.IP2={platforms: '+json.dumps(platforms)+', mapMarkers: '+json.dumps(markers)+'};'


class LiveServerTests(unittest.TestCase):
    def test_extracts_live_city_name_and_host_from_embedded_json(self):
        items = speed_platforms.parse_page(page_fixture())
        self.assertEqual(len(items), 3)
        self.assertEqual(items[0]['city'], 'Город 780')
        self.assertEqual(items[1]['url'], 'wss://server-1176.2ipcore.com:8002/ws')

    def test_rejects_wrong_host_host_id_and_duplicate(self):
        input_ = [{'id':'24','url':'wss://bad.example.com:8002/ws'},
                  {'id':'25','url':'wss://server-26.2ipcore.com:8002/ws'},
                  {'id':'25','url':'wss://server-25.2ipcore.com:8002/ws'},
                  {'id':'25','url':'wss://server-25.2ipcore.com:8002/ws'}]
        self.assertEqual([p['id'] for p in speed_platforms.validate(input_)],['25'])

    def test_cache_refresh_and_fallback_without_inventing_servers(self):
        with tempfile.TemporaryDirectory() as d:
            bundled=Path(d)/'seeds.json'; cache=Path(d)/'cache.json'; now=[10_000]
            bundled.write_text(json.dumps([{'id':'100','url':'wss://server-100.2ipcore.com:8002/ws','city':'Seed'}]))
            calls=[0]
            def get():
                calls[0]+=1
                if calls[0]>1: raise TimeoutError('network unavailable')
                return page_fixture()
            listing=speed_platforms.SpeedPlatforms(bundled,cache,fetch=get,clock=lambda:now[0])
            r=listing.get()
            self.assertEqual((r['source'],r['count']),('live',3))
            now[0]+=20
            self.assertEqual(listing.get()['source'],'live')
            self.assertEqual(calls[0],1)
            now[0]+=speed_platforms.TTL
            r=listing.get()
            self.assertEqual((r['source'],r['count']),('cache',3))
            self.assertIn('network unavailable', r['error'])
            self.assertEqual(len(json.loads(cache.read_text())['servers']),3)
            self.assertNotIn('192.168',cache.read_text())

    def test_starts_with_bundled_fallback_if_network_fails(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/'seeds.json';b.write_text(json.dumps([{'id':'100','url':'wss://server-100.2ipcore.com:8002/ws'}]))
            svc=speed_platforms.SpeedPlatforms(b,Path(d)/'none.json',fetch=lambda: (_ for _ in ()).throw(OSError('offline')))
            data=svc.get()
            self.assertEqual((data['source'],data['count']),('snapshot',1))
            self.assertEqual(data['servers'][0]['id'],'100')


class RouterSourceTests(unittest.TestCase):
    def test_router_source_is_listed_even_when_disconnected(self):
        with patch.object(app,'wifi_adapters',return_value=[]),patch.object(app.ROUTER_SESSION,'status',return_value={'connected':False,'ip':None}):
            sources=app.wifi_sources()
            self.assertEqual(len(sources),1)
            self.assertEqual(sources[0]['id'],app.ROUTER_SOURCE_ID)
            self.assertEqual(sources[0]['state'],'disconnected')

    def test_router_snapshot_normalizes_and_preserves_real_rssi(self):
        fake={'networks':[{'ssid':'MyMesh','bssid':'9C:9D:7E:44:F7:9A','channel':36,'dbm':-62,'band':'5 GHz','security':'WPA2'},
                          {'ssid':'Hidden','bssid':'10:20:30:40:50:60','channel':6,'dbm':None,'band':'2.4 GHz'}],
              'timestamp':'2026-11-07T13:30:00+00:00'}
        with patch.object(app.ROUTER_SESSION,'status',return_value={'connected':True,'ip':'192.168.31.1'}), patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.20'}):
            snap=app.router_snapshot(fake)
        self.assertEqual(snap['scan_source'],'router-miwifi')
        self.assertEqual(snap['info']['connected'],None)
        self.assertEqual(snap['networks'][0]['dbm'],-62)
        self.assertEqual(snap['networks'][0]['frequency'],5180)
        self.assertIsNone(snap['networks'][1]['dbm'])
        self.assertEqual(snap['networks'][1]['band'],'2.4 GHz')
        self.assertTrue(snap['driver_scan_completed'])

    def test_router_source_gets_client_list_not_pc_arp(self):
        with patch.object(app.SCAN_CACHE,'adapter_id',app.ROUTER_SOURCE_ID),\
             patch.object(app,'router_read_devices',return_value={'devices':[{'name':'Mesh','mac':'9C:9D:7E:44:F7:9A'}],'source':'router'}),\
             patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.7'}),\
             patch.object(app.ROUTER_SESSION,'status',return_value={'ip':'192.168.31.1'}):
            data=app.scan_devices(active=True)
            self.assertEqual(data['source'],'router')
            self.assertEqual(len(data['devices']),1)
            self.assertEqual(data['gateway'],'192.168.31.1')

    def test_fast_live_read_does_not_trigger_new_router_scan(self):
        with patch.object(app.ROUTER_SESSION,'api',side_effect=AssertionError('unexpected radio scan')):
            data=app.live_signal(app.ROUTER_SOURCE_ID)
            self.assertEqual(data['network_updates'],[])
            self.assertIsNone(data['connected'])

    def test_router_manual_scan_publishes_to_shared_cache(self):
        cache=app.ScanCache()
        cache.set_adapter(app.ROUTER_SOURCE_ID)
        payload={'networks':[{'ssid':'Mesh','bssid':'9C:9D:7E:44:F7:9A','channel':36,'dbm':-70,'band':'5 GHz'}],
                 'timestamp':'2026-11-07T13:45:00+00:00'}
        with patch.object(app.ROUTER_SESSION,'status',return_value={'connected':True,'ip':'192.168.31.1'}),\
             patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.10'}):
            cache.accept_router_scan(payload)
        self.assertEqual(cache.get()['networks'][0]['ssid'],'Mesh')
        self.assertEqual(cache.get()['scan_source'],'router-miwifi')
        cache.set_adapter(None)
        self.assertEqual(cache.get()['networks'],[])


if __name__ == '__main__': unittest.main()
