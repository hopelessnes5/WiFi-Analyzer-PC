"""v1.6: local device identity and user-provided 2ip WebSocket client contract."""
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import adapter_support

ROOT=Path(__file__).resolve().parents[1]
class KnownRouterTests(unittest.TestCase):
    def test_mesh_ax1800_from_saved_redmi_html(self):
        d=app.identify_lan_device({'ip':'192.168.31.97','mac':'9c:9d:7e:44:f7:9a','type':'Устройство'},'192.168.31.1')
        self.assertEqual(d['name'],'MiWiFi-AX1800')
        self.assertEqual(d['type'],'Mesh-узел')
        self.assertIn('Xiaomi',d['vendor'])

    def test_oui_unknown_stays_device(self):
        d=app.identify_lan_device({'ip':'192.168.1.8','mac':'00:00:0C:11:22:33','type':'Устройство'},'192.168.1.1')
        self.assertEqual(d['vendor'],'Cisco Systems')
        self.assertEqual(d['type'],'Устройство')

    def test_gateway_stays_router(self):
        d=app.identify_lan_device({'ip':'192.168.1.1','mac':'00:00:0C:11:22:33','type':'Устройство'},'192.168.1.1')
        self.assertEqual(d['type'],'Роутер')

    def test_scan_devices_includes_vendor_and_known_name(self):
        arp={'192.168.31.97':{'ip':'192.168.31.97','mac':'9C:9D:7E:44:F7:9A','hostname':None,'type':'Устройство'}}
        with patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.20','gateway':'192.168.31.1'}),patch.object(app,'arp_entries',return_value=arp):
            devices=app.scan_devices()
        mesh=[d for d in devices['devices'] if d['ip']=='192.168.31.97'][0]
        self.assertEqual(mesh['name'],'MiWiFi-AX1800')
        self.assertEqual(mesh['type'],'Mesh-узел')

class UiAndSpeedTests(unittest.TestCase):
    def test_non_stretched_chart_works_for_empty_band(self):
        js=(ROOT/'web/app.js').read_text('utf-8')
        css=(ROOT/'web/material.css').read_text('utf-8')
        self.assertIn('Нет сетей в диапазоне',js)
        self.assertIn('preserveAspectRatio="xMidYMid meet"',js)
        self.assertIn('width:100%;height:100%',css)
    def test_real_protocol_not_iframe(self):
        js=(ROOT/'web/app.js').read_text('utf-8')
        html=(ROOT/'web/index.html').read_text('utf-8')
        self.assertIn("'PING '+Date.now()",js)
        self.assertIn("'DOWNLOAD '+sampleSize",js)
        self.assertIn('speedUploadPacket',js)
        self.assertNotIn('<iframe',html)
        self.assertIn('Остановить',js)

if __name__=='__main__':unittest.main()
