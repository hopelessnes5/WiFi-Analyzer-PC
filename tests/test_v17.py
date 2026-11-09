"""v1.7: native RF scan, secure router login, read-only MiWiFi endpoints."""
import hashlib
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import native_wifi
import router_miwifi as r


class NativeWiFiTests(unittest.TestCase):
    def test_windows_snapshot_uses_real_driver_confirmation(self):
        bss=[{'ssid':'Home','bssid':'12:34:56:78:9A:BC','frequency':5180,'channel':36,'dbm':-45.0}]
        with patch.object(app,'PLATFORM','windows'),patch.object(app.native_wifi,'active_scan',return_value={
            'networks':bss,'status':'completed','driver_scan_completed':True,'error':None}), \
             patch.object(app,'details',return_value={'connected':None}):
            data=app.snapshot('adapter-1')
        self.assertEqual(data['scan_source'],'native-wifi')
        self.assertTrue(data['driver_scan_completed'])
        self.assertEqual(data['networks'][0]['bssid'],bss[0]['bssid'])
        self.assertFalse(data['networks'][0]['estimated'])

    def test_failed_scan_does_not_claim_new_results(self):
        with patch.object(app,'PLATFORM','windows'),patch.object(app.native_wifi,'active_scan',return_value={
            'networks':[],'status':'timeout','driver_scan_completed':False,'error':'timeout'}), \
             patch.object(app,'details',return_value={'connected':None}):
            data=app.snapshot('adapter-1')
        self.assertEqual(data['scan_status'],'timeout')
        self.assertFalse(data['driver_scan_completed'])
        self.assertIn('timeout',data['error'])

    def test_rsn_and_wpa_security_from_beacon_ies(self):
        self.assertEqual(native_wifi.security_from_ies(0, b''), 'Открытая')
        self.assertEqual(native_wifi.security_from_ies(0x10, b'\x30\x04\x01\x00\x00\x00'), 'WPA2 / RSN')
        self.assertEqual(native_wifi.security_from_ies(0x10, b'\x30\x04\x00\x0f\xac\x08'), 'WPA3 / RSN')
        self.assertEqual(native_wifi.security_from_ies(0x10, b'\xdd\x04\x00\x50\xf2\x01'), 'WPA')
        self.assertEqual(native_wifi.security_from_ies(0x10, b''), 'WEP / защита неизвестна')

    def test_native_connection_struct(self):
        self.assertGreaterEqual(native_wifi.WLAN_CONNECTION_ATTRIBUTES.wlanAssociationAttributes.offset, 500)
        self.assertTrue(callable(native_wifi.active_scan))
        self.assertTrue(callable(native_wifi.current_connection))


class RouterSecurityTests(unittest.TestCase):
    def test_private_ip_only(self):
        self.assertEqual(r.private_router_ip('192.168.31.1','192.168.31.20'),'192.168.31.1')
        for bad in ('127.0.0.1','8.8.8.8','169.254.1.1','0.0.0.0','192.168.32.1','localhost','::1'):
            with self.subTest(bad=bad):
                with self.assertRaises(r.RouterError): r.private_router_ip(bad,'192.168.31.20')

    def test_hash_modes(self):
        key, device, mode=r.parse_login_page('''var Encrypt = {key: 'ab1234567890cd1234'}; var deviceId = 'aa:bb:cc:dd:ee:ff'; var newEncryptMode = 1;''')
        nonce=r.nonce_for(device,now=100,number=12)
        self.assertEqual(nonce,'0_aa:bb:cc:dd:ee:ff_100_12')
        expected=hashlib.sha256((nonce+hashlib.sha256(('test'+key).encode()).hexdigest()).encode()).hexdigest()
        self.assertEqual(r.password_proof('test',key,nonce,mode),expected)
        self.assertEqual(r.password_proof('test',key,nonce,'sha1'), hashlib.sha1((nonce+hashlib.sha1(('test'+key).encode()).hexdigest()).encode()).hexdigest())

    def test_mock_login_and_no_token_leak_in_status(self):
        client=r.RouterSession()
        calls=[]
        def http(ip,path,data=None,expected='json'):
            calls.append((path,data))
            if expected=='html':return "var Encrypt = {key: '0123456789abcdef0123456789abcdef'}; var deviceId = 'aa:bb:cc:dd:ee:ff';"
            return {'code':0,'token':'abcdef0123456789abcdef0123456789'}
        with patch.object(client,'_http',side_effect=http):
            st=client.login('192.168.31.1','123secure','192.168.31.20')
        self.assertTrue(st['connected'])
        self.assertEqual(st['ip'],'192.168.31.1')
        self.assertNotIn('password',str(st).lower())
        self.assertNotIn('abcdef0123456789abcdef0123456789',str(st))
        self.assertEqual(calls[1][1]['username'],'admin')
        self.assertNotEqual(calls[1][1]['password'],'123secure')
        self.assertIsNone(client.logout()['ip'])

    def test_read_only_api_allowlist(self):
        session=r.RouterSession();session.ip='192.168.31.1';session.token='abc0123'
        with self.assertRaises(r.RouterError):session.api('xqsystem/reboot')
        with patch.object(session,'_http',return_value={'code':0,'list':[]}) as f:
            self.assertEqual(session.api('xqnetwork/wifi_list')['list'],[])
            self.assertIn(';stok=abc0123/api/xqnetwork/wifi_list',f.call_args.args[1])

    def test_parse_wifi_list_real_rssi_vs_percent(self):
        result=r.parse_wifi_scan({'list':[
            {'ssid':'Home','bssid':'00:11:22:33:44:55','band':'5g','channel':'36','rssi':-58},
            {'ssid':'Quality','bssid':'00:11:22:33:44:56','band':'2g','channel':6,'signal':85}]})
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]['dbm'],-58)
        self.assertEqual(result[1]['dbm'],None)
        self.assertEqual(result[1]['band'],'2.4 GHz')

    def test_parse_client_mesh(self):
        d=r.parse_clients({'list':[{'mac':'9c:9d:7e:44:f7:9a','name':'Mesh AP','isap':8,'online':1,
                                    'ip':[{'ip':'192.168.31.97'}]}]})
        self.assertEqual(d[0]['type'],'Mesh-узел')
        self.assertEqual(d[0]['ip'],'192.168.31.97')
        self.assertTrue(d[0]['online'])

    def test_topology_recursive_extract(self):
        nodes=r.parse_mesh_topology({'code':0,'graph':{'mac':'00:11:22:33:44:55','name':'Root','mode':4,
                'children':[{'mac':'9C:9D:7E:44:F7:9A','name':'Mesh','mode':8}]}})
        self.assertEqual(len(nodes),1)
        self.assertEqual(nodes[0]['name'],'Mesh')

    def test_frontend_has_no_token_persistence(self):
        web=Path(__file__).resolve().parents[1]/'web'
        js=(web/'app.js').read_text('utf-8')
        html=(web/'index.html').read_text('utf-8')
        self.assertIn('miwifi-password',js)
        self.assertIn("input.value=''",js)
        self.assertIn("data-action=\"router-wifi-scan\"",html)
        self.assertNotIn('<iframe',html)


if __name__=='__main__':unittest.main()
