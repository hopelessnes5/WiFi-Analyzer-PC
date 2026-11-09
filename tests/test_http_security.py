"""HTTP-level regression tests for loopback trust and opt-in GitHub Pages CORS."""
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import app


PAGES = 'https://hopelessnes5.github.io'


class TestHttpSecurity(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), app.Handler)
        self.server.allow_github_pages = False
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, path, method='GET', origin=None, headers=None, data=None):
        hdrs = dict(headers or {})
        if origin:
            hdrs['Origin'] = origin
        req = Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            response = urlopen(req, timeout=2)
        except HTTPError as exc:
            response = exc
        # Materialize everything the assertions need, then release the socket
        # before returning a lightweight response snapshot.
        result = type('HttpResult', (), {
            'status': response.status,
            'headers': response.headers,
            'body': response.read(),
        })()
        response.close()
        return result

    def test_disabled_keeps_local_only_and_rejects_preflight(self):
        self.assertEqual(self.request('/api/health').status, 200)
        denied = self.request('/api/health', origin=PAGES)
        self.assertEqual(denied.status, 403)
        self.assertNotIn('Access-Control-Allow-Origin', denied.headers)
        preflight = self.request('/api/settings', 'OPTIONS', PAGES, {
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'content-type',
        })
        self.assertEqual(preflight.status, 403)

    def test_enabled_preflight_and_json_post_allow_only_exact_origin(self):
        self.server.allow_github_pages = True
        preflight = self.request('/api/settings', 'OPTIONS', PAGES, {
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'content-type',
            'Access-Control-Request-Private-Network': 'true',
        })
        self.assertEqual(preflight.status, 204)
        self.assertEqual(preflight.headers['Access-Control-Allow-Origin'], PAGES)
        self.assertEqual(preflight.headers['Access-Control-Allow-Private-Network'], 'true')
        response = self.request('/api/snapshot/refresh', 'POST', PAGES,
                                {'Content-Type': 'application/json'}, b'{}')
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], PAGES)
        for origin in ('https://evil.example', 'https://hopelessnes5.github.io.evil.example', 'null'):
            denied = self.request('/api/health', origin=origin)
            self.assertEqual(denied.status, 403)
            bad_preflight = self.request('/api/settings', 'OPTIONS', origin, {
                'Access-Control-Request-Method': 'POST',
            })
            self.assertEqual(bad_preflight.status, 403)

    def test_enabled_binary_post_route_receives_body(self):
        self.server.allow_github_pages = True
        with patch.object(app.MIHOME_CATALOG, 'import_file', return_value={'imported': True}) as importer:
            response = self.request('/api/device-db/import', 'POST', PAGES,
                                    {'Content-Type': 'application/octet-stream'}, b'SQLi')
        self.assertEqual(response.status, 200)
        self.assertEqual(response.headers['Access-Control-Allow-Origin'], PAGES)
        importer.assert_called_once()

    def test_preflight_rejects_unapproved_headers_and_methods(self):
        self.server.allow_github_pages = True
        for method, headers in (('DELETE', ''), ('POST', 'authorization')):
            response = self.request('/api/health', 'OPTIONS', PAGES, {
                'Access-Control-Request-Method': method,
                'Access-Control-Request-Headers': headers,
            })
            self.assertEqual(response.status, 403)


if __name__ == '__main__':
    unittest.main()
