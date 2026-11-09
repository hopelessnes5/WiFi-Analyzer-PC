"""Hardware hints must not be confused with router/network roles."""
import unittest
from unittest.mock import patch
import app

MAC='E4:AA:EC:CF:5F:EC'

class CameraDetectionTests(unittest.TestCase):
    def test_user_camera_has_qualified_identity(self):
        d=app.identify_lan_device({'mac':MAC,'ip':'192.168.31.225','type':'Клиент роутера','name':''},'192.168.31.1')
        self.assertEqual(d['type'],'IP-камера')
        self.assertEqual(d['network_role'],'Клиент роутера')
        self.assertEqual(d['device_kind'],'camera')
        self.assertEqual(d['classification_confidence'],'user-confirmed')
        self.assertEqual(d['name'],'Xiaomi Outdoor Camera CW400')
        self.assertEqual(d['model'],'Xiaomi Outdoor Camera CW400')
    def test_router_name_kept_for_exact_user_mac(self):
        d=app.identify_lan_device({'mac':MAC,'ip':'192.168.31.225','type':'Клиент роутера','name':'Camera from MiWiFi'})
        self.assertEqual(d['name'],'Camera from MiWiFi')
        self.assertEqual(d['model'],'Xiaomi Outdoor Camera CW400')
    def test_same_oui_not_proof_of_model(self):
        d=app.identify_lan_device({'mac':'E4:AA:EC:01:02:03','ip':'192.168.31.33','type':'Устройство'})
        self.assertEqual(d['type'],'Возможно IP-камера')
        self.assertEqual(d['network_role'],'Устройство')
        self.assertNotIn('model',d)
    def test_name_from_router_not_overridden(self):
        d=app.identify_lan_device({'mac':'E4:AA:EC:01:02:03','ip':'192.168.31.33','type':'Клиент роутера','name':'Cam-Living'})
        self.assertEqual(d['name'],'Cam-Living')
    def test_never_reclassify_gateway_mesh_or_ap(self):
        for kind in ('Роутер','Mesh-узел','Точка доступа','Этот компьютер'):
            with self.subTest(kind=kind):
                d=app.identify_lan_device({'mac':'E4:AA:EC:01:02:03','ip':'192.168.31.33','type':kind})
                self.assertEqual(d['type'],kind)
        gateway=app.identify_lan_device({'mac':'E4:AA:EC:01:02:03','ip':'192.168.31.1','type':'Клиент роутера'},'192.168.31.1')
        self.assertEqual(gateway['type'],'Роутер')
    def test_confirmed_model_does_not_turn_gateway_or_mesh_into_camera(self):
        for typ in ('Роутер', 'Mesh-узел', 'Точка доступа', 'Этот компьютер'):
            with self.subTest(typ=typ):
                d=app.identify_lan_device({'mac':MAC,'ip':'192.168.31.225','type':typ})
                self.assertEqual(d['type'],typ)
                self.assertNotIn('device_kind',d)
        gateway=app.identify_lan_device({'mac':MAC,'ip':'192.168.31.1','type':'Клиент роутера'},'192.168.31.1')
        self.assertEqual(gateway['type'],'Роутер')
        self.assertNotIn('device_kind',gateway)

    def test_not_all_xiaomi_clients_are_cameras(self):
        d=app.identify_lan_device({'mac':'9C:9D:7E:44:F7:9A','ip':'192.168.31.97','type':'Клиент роутера'})
        self.assertEqual(d['type'],'Mesh-узел')
    def test_router_enrichment_preserves_client_controls(self):
        sample={'list':[{'mac':MAC,'name':'','online':1,'ip':[{'ip':'192.168.31.225'}]}]}
        with patch.object(app.ROUTER_SESSION,'api',return_value=sample):
            response=app.router_read_devices()
        d=response['devices'][0]
        self.assertEqual(d['type'],'IP-камера')
        self.assertEqual(d['network_role'],'Клиент роутера')
        self.assertEqual(d['ip'],'192.168.31.225')
    def test_router_management_gate_still_uses_real_client_role(self):
        sample={'list':[{'mac':MAC,'online':1,'ip':[{'ip':'192.168.31.225'}]}]}
        with patch.object(app.ROUTER_SESSION,'api',return_value=sample), \
             patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.10','gateway':'192.168.31.1'}), \
             patch.object(app.ROUTER_SESSION,'command',return_value={'accepted':True}) as cmd:
            result=app.router_command({'action':'device_wan','confirm':'CHANGE_DEVICE_INTERNET','mac':MAC,'allow':True})
        self.assertTrue(result['accepted']);cmd.assert_called_once()
    def test_frontend_has_camera_icon_and_router_client_role(self):
        from pathlib import Path
        js=(Path(__file__).resolve().parents[1]/'web/app.js').read_text('utf8')
        self.assertIn('camera_possible',js)
        self.assertIn("d.device_kind==='camera'",js)
        self.assertIn("d.network_role==='Клиент роутера'",js)
        self.assertIn('classification_note',js)

if __name__=='__main__': unittest.main()
