"""Autoselection integration regressions for static 2ip catalogue (offline)."""
import json
import os
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from twoip_location import GeoLocator, haversine, parse_location, parse_fallback_location

ROOT=Path(__file__).resolve().parents[1]

class TwoIpGeoTests(unittest.TestCase):
    def make(self,temp,fetch):
        path=Path(temp)
        (path/'servers.json').write_text(json.dumps([
            {'id':'1','lat':55.75,'lon':37.62,'url':'wss://server-1.2ipcore.com:8002/ws','city':'Москва, Россия'},
            {'id':'2','lat':59.93,'lon':30.32,'url':'wss://server-2.2ipcore.com:8002/ws','city':'Санкт-Петербург, Россия'},
            {'id':'3','lat':-40,'lon':200,'url':'wss://server-3.2ipcore.com:8002/ws','city':'broken'},
        ]),encoding='utf8')
        (path/'secret.txt').write_text('test-token\n')
        return GeoLocator(path/'servers.json',path/'secret.txt',fetcher=fetch)

    def test_distance(self):
        self.assertAlmostEqual(haversine(0,0,0,0),0)
        self.assertAlmostEqual(haversine(0,0,0,1),111.195,places=2)

    def test_reject_bad_coordinates(self):
        for data in [{'lat':'nan','lon':'30'},{'lat':91,'lon':2},{'lat':'fake','lon':2},{}]:
            with self.assertRaises(ValueError): parse_location(data)

    def test_public_location_and_nearest_sorted(self):
        calls=[]
        def fetch(key):
            calls.append(key)
            return {'lat':'55.75','lon':'37.62','ip':'198.51.100.23','country':'Russia','city':'Москва','code':'RU'}
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,fetch)
            r=m.nearest()
            self.assertEqual(r['nearest_id'],'1')
            self.assertEqual([i['id'] for i in r['ranked']],['1','2'])
            self.assertEqual(r['location']['ip'],'198.51.100.23')
            self.assertNotIn('test-token',json.dumps(r))
            self.assertEqual(m.catalog()['count'],2)
            m.nearest()
            self.assertEqual(len(calls),1)
            m.nearest(refresh=True)
            self.assertEqual(len(calls),2)

    def test_fallback_location_parser(self):
        loc=parse_fallback_location({'ip':'198.51.100.7','city':'Temryuk','country':'RU','loc':'45.2689,37.3975'})
        self.assertEqual(loc['code'],'RU')
        self.assertAlmostEqual(loc['lat'],45.2689)
        self.assertAlmostEqual(loc['lon'],37.3975)
        with self.assertRaises(ValueError):parse_fallback_location({'loc':'bad'})

    def test_network_failure_uses_fallback_geo(self):
        from urllib.error import URLError
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,lambda key: (_ for _ in ()).throw(URLError('offline')))
            m.fallback_fetcher=lambda:{'ip':'198.51.100.8','city':'Moscow','country':'RU','loc':'55.75,37.62'}
            r=m.nearest()
            self.assertEqual(r['source'],'ipinfo-fallback')
            self.assertEqual(r['nearest_id'],'1')
            self.assertFalse(r.get('approximate',False))

    def test_all_geo_sources_fail_selects_locale_server(self):
        from urllib.error import URLError
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,lambda key: (_ for _ in ()).throw(URLError('offline')))
            m.fallback_fetcher=lambda: (_ for _ in ()).throw(URLError('offline'))
            r=m.nearest()
            self.assertEqual(r['source'],'locale')
            self.assertTrue(r['approximate'])
            self.assertIn(r['nearest_id'],('1','2'))

    def test_bad_api_does_not_fake_server(self):
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,lambda key:{'error':'429'})
            with self.assertRaisesRegex(ValueError,'lat/lon'):m.nearest()

    def test_missing_token_has_useful_error(self):
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,lambda _:None)
            (Path(d)/'secret.txt').unlink()
            prior=os.environ.pop('TWOIP_API_TOKEN',None)
            try:
                with self.assertRaisesRegex(RuntimeError,'не настроен'):m.nearest()
            finally:
                if prior is not None:os.environ['TWOIP_API_TOKEN']=prior

    def test_environment_token_overrides_local_file(self):
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,lambda _: {'lat':55.75,'lon':37.62})
            prior=os.environ.get('TWOIP_API_TOKEN')
            os.environ['TWOIP_API_TOKEN']=' environment-token '
            try:
                self.assertEqual(m.token(),'environment-token')
                m.nearest()
                self.assertEqual(m.last_token,'environment-token')
            finally:
                if prior is None:os.environ.pop('TWOIP_API_TOKEN',None)
                else:os.environ['TWOIP_API_TOKEN']=prior

    def test_local_token_file_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            m=self.make(d,lambda _: {'lat':55.75,'lon':37.62})
            prior=os.environ.pop('TWOIP_API_TOKEN',None)
            try:
                self.assertEqual(m.token(),'test-token')
                m.nearest()
                self.assertEqual(m.last_token,'test-token')
            finally:
                if prior is not None:os.environ['TWOIP_API_TOKEN']=prior

    def test_secret_files_are_ignored_and_example_is_blank(self):
        ignore=(ROOT/'.gitignore').read_text(encoding='utf-8')
        example=(ROOT/'.env.example').read_text(encoding='utf-8')
        self.assertIn('/data/2ip_api_token.txt',ignore)
        self.assertIn('/.env',ignore)
        self.assertRegex(example,r'(?m)^TWOIP_API_TOKEN=\s*$')

    def test_full_catalog_and_regions(self):
        all_=json.loads((ROOT/'web/2ip-servers.json').read_text(encoding='utf8'))
        self.assertEqual(len(all_),227)
        self.assertGreaterEqual(sum(s['country_code']=='RU' for s in all_),120)
        self.assertGreaterEqual(sum(s['country_code']=='BY' for s in all_),1)
        self.assertGreaterEqual(sum(s['country_code']=='KZ' for s in all_),1)
        self.assertTrue(all(-90<=s['lat']<=90 and -180<=s['lon']<=180 for s in all_))

if __name__=='__main__':unittest.main()
