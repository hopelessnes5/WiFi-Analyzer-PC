"""Regression tests for RA67 long-running scan route."""
import unittest
from unittest.mock import patch
import router_miwifi as r

class RouterTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.client=r.RouterSession()
        self.client.ip='192.168.31.1'
        self.client.token='0123456789abcdef'

    def test_scan_uses_extended_timeout(self):
        with patch.object(self.client,'_http',return_value={'code':0,'list':[]}) as m:
            result=self.client.api('xqnetwork/wifi_list')
        self.assertEqual(result['list'],[])
        self.assertEqual(m.call_args.kwargs['timeout'],30)

    def test_regular_route_keeps_six_seconds(self):
        with patch.object(self.client,'_http',return_value={'code':0,'list':[]}) as m:
            self.client.api('misystem/devicelist')
        self.assertEqual(m.call_args.kwargs['timeout'],6)

    def test_forbidden_route_cannot_use_diagnostic_shortcut(self):
        with self.assertRaises(r.RouterError):
            self.client.api('xqnetwork/set_all_wifi')

if __name__=='__main__':unittest.main()
