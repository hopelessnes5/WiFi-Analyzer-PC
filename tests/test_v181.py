"""Regression tests for snapshot refresh and safe import."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import speed_platforms


def sample_html():
    ps=[{'id':'897','url':'wss://server-897.2ipcore.com:8380/ws','cityId':'406','adTitle':'Local ISP'},
        {'id':'520','url':'wss://speedtest-2ip.kovrov.net:8001/ws','cityId':'12','adTitle':'Kovrov'},
        {'id':'695','url':'wss://2ip.nadym.tv:8001/ws','cityId':'13','adTitle':'Nadym'},
        {'id':'899','url':'wss://server-899.2ipcore.com:9002/ws','cityId':'407','adTitle':'Remote'}]
    markers=[{'cityId':str(i),'name':'Город '+str(i)} for i in (406,12,13,407)]
    return 'window.IP2={platforms: '+json.dumps(ps)+', mapMarkers: '+json.dumps(markers)+'};'


class SnapshotTests(unittest.TestCase):
    def test_expanded_ports_and_partner_hosts(self):
        servers=speed_platforms.parse_page(sample_html())
        self.assertEqual(len(servers),4)
        self.assertIn(':8380/ws',servers[0]['url'])
        self.assertEqual(servers[1]['city'],'Город 12')

    def test_unknown_hosts_and_invalid_ports_rejected(self):
        v=speed_platforms.validate([
            {'id':'1','url':'wss://server-1.2ipcore.com:9002/ws'},
            {'id':'3','url':'wss://server-3.2ipcore.com:1/ws'},
            {'id':'520','url':'wss://private.example.com:8001/ws'},
            {'id':'4','url':'ws://server-4.2ipcore.com:8002/ws'},
            {'id':'5','url':'wss://server-51.2ipcore.com:8002/ws'}])
        self.assertEqual([x['id'] for x in v],['1'])

    def test_zip_snapshot_works_without_extraction(self):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as z:
            z.writestr('Скорость интернет соединения.html',sample_html())
            z.writestr('../../do-not-extract.txt','hidden')
        self.assertEqual(len(speed_platforms.parse_import(stream.getvalue(),'2ip.zip')),4)

    def test_import_rejects_bad_payload_without_changing_saved_list(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/'seed.json';c=Path(d)/'cache.json'
            b.write_text('[]')
            svc=speed_platforms.SpeedPlatforms(b,c,fetch=lambda: (_ for _ in ()).throw(OSError('Offline')),clock=lambda:3000)
            good=svc.import_file(sample_html().encode(),'2ip.html')
            self.assertEqual((good['source'],good['count']),('import',4))
            self.assertEqual(svc.get()['source'],'import')
            self.assertNotIn('window.IP2',c.read_text())
            with self.assertRaises(ValueError): svc.import_file(b'not a web page','2ip.html')
            self.assertEqual(len(json.loads(c.read_text())['servers']),4)

    def test_import_persists_and_survives_live_failure(self):
        with tempfile.TemporaryDirectory() as d:
            b=Path(d)/'seed.json';c=Path(d)/'cache.json';b.write_text('[]')
            now=[1000]
            svc=speed_platforms.SpeedPlatforms(b,c,fetch=lambda: (_ for _ in ()).throw(OSError('DNS failure')),clock=lambda:now[0])
            svc.import_file(sample_html().encode(),'2ip.html')
            now[0]+=speed_platforms.TTL+1
            r=svc.get()
            self.assertEqual((r['source'],r['count']),('import',4))
            self.assertIn('DNS failure',r['error'])
            svc2=speed_platforms.SpeedPlatforms(b,c,fetch=lambda: (_ for _ in ()).throw(OSError('offline')))
            self.assertEqual((svc2.get()['source'],svc2.get()['count']),('import',4))

    def test_bundled_current_snapshot(self):
        current=Path(__file__).resolve().parents[1]/'web/2ip-servers.json'
        servers=speed_platforms.validate(json.loads(current.read_text(encoding='utf-8')))
        self.assertEqual(len(servers),227)
        self.assertEqual(len(set(x['id'] for x in servers)),227)

if __name__=='__main__':unittest.main()
