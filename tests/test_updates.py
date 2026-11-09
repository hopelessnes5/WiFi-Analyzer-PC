"""Regression tests for v1.2 adapter routing, router identity and 2ip integration."""
import re
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import adapter_support

ROOT = Path(__file__).resolve().parent.parent

class TestAdapterSelection(unittest.TestCase):
    def test_normalize_guid(self):
        self.assertEqual(adapter_support.normalize_guid('{A1BC-44F1}'), 'a1bc-44f1')

    def test_windows_netsh_uses_selected_interface(self):
        sample = '''SSID 1 : Home
 BSSID 1 : 00:00:0C:12:34:56
 Signal : 70%
 Channel : 1'''
        calls=[]
        def command(args, timeout=12):
            calls.append(args)
            return sample,0
        with patch.object(app,'command',side_effect=command), \
             patch.object(app,'selected_adapter',return_value={'id':'adapter-1','name':'Wi-Fi 2'}):
            nets, err=app.windows_scan('adapter-1')
        self.assertEqual(nets[0]['ssid'],'Home')
        self.assertIn('interface=Wi-Fi 2',calls[0])
        self.assertIsNone(err)

    def test_native_cache_filtered_by_guid(self):
        sample=[{'ssid':'One','bssid':'00:00:0C:12:34:56','dbm':-54.0,'frequency':2412,'channel':1,'estimated':False,'adapter_id':'one'}]
        with patch.object(app,'PLATFORM','windows'), \
             patch.object(app,'windows_scan',return_value=([],None)), \
             patch.object(app.native_wifi,'read_bss',return_value=sample) as mock:
            nets,_=app.get_scan('one')
        mock.assert_called_once_with('one')
        self.assertEqual(len(nets),1)
        self.assertEqual(nets[0]['adapter_id'],'one')

    def test_address_of_adapter_not_default_route(self):
        with patch.object(app,'selected_adapter',return_value={'id':'w2','name':'Wi-Fi 2'}), \
             patch.object(adapter_support,'interface_addresses',return_value={'ip':'192.168.50.8','gateway':'192.168.50.1'}), \
             patch.object(app,'local_ip',return_value='10.8.0.12'), \
             patch.object(app,'gateway',return_value='10.8.0.1'):
            result=app.adapter_addresses('w2')
        self.assertEqual(result['ip'],'192.168.50.8')
        self.assertEqual(result['gateway'],'192.168.50.1')

    def test_cache_adapter_change_discards_previous_snapshot(self):
        cache=app.ScanCache()
        cache.latest={'networks':[{'ssid':'OLD'}]}
        cache.set_adapter('new-device')
        data=cache.get()
        self.assertEqual(data['networks'],[])
        self.assertEqual(data['adapter_id'],'new-device')
        self.assertTrue(data['scan_in_progress'])

class TestRouterVendor(unittest.TestCase):
    def test_oui_from_apk_database(self):
        self.assertEqual(adapter_support.vendor_from_mac('00:00:0C:AA:BB:CC'),'Cisco Systems')
        self.assertEqual(adapter_support.vendor_from_mac('00-00-00-00-00-12'),'Xerox')
        self.assertIsNone(adapter_support.vendor_from_mac('02:00:0C:12:34:56'))
        self.assertIsNone(adapter_support.vendor_from_mac('FF:FF:FF:FF:FF:FF'))

    def test_gateway_vendor_takes_priority_over_ap_vendor(self):
        with patch.object(app,'arp_entries',return_value={'192.168.1.1':{'mac':'00:00:0C:00:11:22'}}):
            result=app.router_identity('192.168.1.1',{'bssid':'00:00:00:12:34:56'})
        self.assertEqual(result['router_vendor'],'Cisco Systems')
        self.assertEqual(result['ap_vendor'],'Xerox')
        self.assertEqual(result['vendor_source'],'MAC шлюза')

    def test_ping_uses_reply_time_not_python_process_overhead(self):
        with patch.object(app,'PLATFORM','windows'), \
             patch.object(app,'command',return_value=('Reply from 192.168.1.1: bytes=32 time=2ms TTL=64',0)):
            result=app.ping_host('192.168.1.1',1)
        self.assertEqual(result['ms'],2.0)
        self.assertTrue(result['ok'])

class TestOfficialSpeed(unittest.TestCase):
    def test_widget_and_no_cloudflare(self):
        html=(ROOT/'web/index.html').read_text('utf-8')
        js=(ROOT/'web/app.js').read_text('utf-8')
        server=(ROOT/'app.py').read_text('utf-8')
        self.assertIn('https://2ip.io/ru/speed-widget/',html)
        self.assertIn('/api/router/ping',server)
        self.assertNotIn('speed.cloudflare.com',server+js+html)
        self.assertNotIn('/api/speed/run',server+js+html)

if __name__ == '__main__':unittest.main()
