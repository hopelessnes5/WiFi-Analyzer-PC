"""v1.8.2: structured error diagnostics are visible, persistent and safe."""
import json
from pathlib import Path
import socket
import ssl
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import speed_platforms


def fixture():
    servers = [{'id': str(x), 'url':f'wss://server-{x}.2ipcore.com:8002/ws', 'cityId':str(x)} for x in (1,2,3)]
    cities = [{'cityId':str(x),'name':'Test'} for x in (1,2,3)]
    return 'window.IP2={platforms: '+json.dumps(servers)+',mapMarkers: '+json.dumps(cities)+'};'


class SpeedDiagnosticsTests(unittest.TestCase):
    def svc(self, directory, fetch):
        d=Path(directory)
        bundled=d/'bundled.json'
        bundled.write_text(json.dumps([{'id':'99','url':'wss://server-99.2ipcore.com:8002/ws'}]), encoding='utf-8')
        return speed_platforms.SpeedPlatforms(bundled, d/'cache.json', fetch=fetch)

    def test_dns_failure_visible_and_logged(self):
        with tempfile.TemporaryDirectory() as d:
            e=urllib.error.URLError(socket.gaierror(socket.EAI_NONAME, 'getaddrinfo failed'))
            svc=self.svc(d, lambda: (_ for _ in ()).throw(e))
            data=svc.get(force=True)
            self.assertEqual(data['count'], 1)
            self.assertEqual(data['source'], 'snapshot')
            diag=data['diagnostic']
            self.assertEqual(diag['status'], 'failed')
            self.assertEqual(diag['error_code'], 'DNS_ERROR')
            self.assertEqual(diag['stage'], 'fetch')
            self.assertEqual(diag['fallback_source'], 'snapshot')
            self.assertTrue((Path(d)/'speed_servers.log').exists())
            self.assertEqual(svc.diagnostics()['count'], 1)
            self.assertIn('getaddrinfo', svc.diagnostics()['entries'][0]['error_message'])

    def test_http_403_logged_as_http_not_generic_error(self):
        with tempfile.TemporaryDirectory() as d:
            err=urllib.error.HTTPError(speed_platforms.SPEED_PAGE, 403, 'Forbidden', {}, None)
            svc=self.svc(d, lambda: (_ for _ in ()).throw(err))
            data=svc.get(force=True)
            self.assertEqual(data['diagnostic']['http_status'], 403)
            self.assertEqual(data['diagnostic']['error_code'], 'HTTP_ERROR')
            self.assertIn('блокировка', data['diagnostic']['hint'])

    def test_timeout_and_tls_have_distinct_codes(self):
        with tempfile.TemporaryDirectory() as d:
            for error,expected in ((TimeoutError('timed out'), 'TIMEOUT'),
                                   (urllib.error.URLError(ssl.SSLError('CERTIFICATE_VERIFY_FAILED')), 'TLS_ERROR')):
                svc=self.svc(d, lambda e=error: (_ for _ in ()).throw(e))
                self.assertEqual(svc.get(force=True)['diagnostic']['error_code'], expected)

    def test_html_parser_failure_is_distinct_from_fetch_failure(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.svc(d, lambda:'<html><title>verify you are human</title></html>')
            d1=svc.get(force=True)['diagnostic']
            self.assertEqual(d1['stage'],'parse')
            self.assertEqual(d1['error_code'],'PARSE_ERROR')

    def test_success_removes_error_and_records_count(self):
        with tempfile.TemporaryDirectory() as d:
            attempts=[0]
            def fetch():
                attempts[0]+=1
                if attempts[0]==1:raise TimeoutError('timed out')
                return fixture()
            svc=self.svc(d, fetch)
            svc.get(force=True)
            data=svc.get(force=True)
            self.assertIsNone(data['error'])
            self.assertEqual(data['source'],'live')
            self.assertEqual(data['diagnostic']['status'],'success')
            self.assertEqual(data['diagnostic']['server_count'],3)
            self.assertEqual(svc.diagnostics()['count'],2)

    def test_log_never_contains_private_browser_fields(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.svc(d, lambda:fixture())
            svc.get(force=True)
            log=(Path(d)/'speed_servers.log').read_text('utf8')
            self.assertNotIn('window.IP2=', log)
            self.assertNotIn('mapMarkers', log)
            self.assertNotIn('cityId', log)

    def test_import_failure_creates_entry_and_does_not_erase_directory(self):
        with tempfile.TemporaryDirectory() as d:
            svc=self.svc(d, lambda:fixture())
            svc.get(force=True)
            with self.assertRaises(ValueError): svc.import_file(b'bad html','2ip.html')
            self.assertEqual(svc.diagnostics()['entries'][-1]['operation'],'import')
            self.assertEqual(svc.get()['count'],3)


if __name__=='__main__':unittest.main()
