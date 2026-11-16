"""Regression tests for the Redmi AX5 mesh topology parsers."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import router_miwifi as router

NODE = '9C:9D:7E:44:F7:9A'
class MeshTests(unittest.TestCase):
    def test_graph_leafs_mode_8_without_client_macs(self):
        response={'code':0,'graph':{'mac':'AA:BB:CC:DD:EE:FF','name':'Root','mode':4,
           'leafs':[{'mac':NODE,'name':'Second router','mode':8,'ip':'192.168.31.97'},
                    {'mac':'10:11:12:13:14:15','mode':1}]}}
        found=router.parse_mesh_topology(response)
        self.assertEqual([n['mac'] for n in found],[NODE])
    def test_client_list_isap8_and_type1_not_mesh(self):
        payload={'list':[{'mac':NODE,'isap':8,'online':1,'ip':[{'ip':'192.168.31.97'}]},
                         {'mac':'10:11:12:13:14:15','isap':1}]}
        entries=router.parse_clients(payload)
        self.assertEqual(entries[0]['type'],'Mesh-узел')
        self.assertEqual(entries[1]['type'],'Точка доступа')
        self.assertEqual(router.parse_mesh_topology(payload)[0]['ip'],'192.168.31.97')
    def test_empty_graph_is_not_mesh(self):
        self.assertEqual(router.parse_mesh_topology({'code':0,'show':0,'graph':{'name':'router','mode':0}}),[])
    def test_merge_and_diagnostics_when_topology_empty(self):
        def fake_api(route):
            if route == 'misystem/topo_graph': return {'code':0,'show':0,'graph':{'name':'Root','mode':4}}
            if route == 'misystem/devicelist': return {'code':0,'list':[{'mac':NODE,'isap':8,'name':'Mesh','online':1}]}
            raise AssertionError('Fallback should not run')
        with patch.object(app.ROUTER_SESSION,'api',side_effect=fake_api): data=app.router_read_mesh()
        self.assertEqual(len(data['nodes']),1)
        self.assertEqual(data['nodes'][0]['mac'],NODE)
        self.assertEqual(len(data['diagnostics']['sources']),2)
    def test_no_mesh_reports_empty_not_disconnected(self):
        def fake_api(route):
            if route == 'xqnetwork/topo_graph': raise router.RouterError('HTTP 404')
            return {'code':0,'graph':{'mode':4,'name':'Root'}} if route == 'misystem/topo_graph' else {'code':0,'list':[]}
        with patch.object(app.ROUTER_SESSION,'api',side_effect=fake_api), \
             patch.object(app,'arp_entries',return_value={}): data=app.router_read_mesh()
        self.assertEqual(data['nodes'],[])
        self.assertIn('не подтверждает',data['diagnostics']['message'])
        self.assertEqual(len(data['diagnostics']['sources']),4)
    def test_lan_devices_fallback_is_not_a_topology_claim(self):
        def fake_api(route):
            if route == 'xqnetwork/topo_graph': raise router.RouterError('HTTP 404')
            return {'code':0,'graph':{'leafs':[]}} if route == 'misystem/topo_graph' else {'code':0,'list':[]}
        arp = {'192.168.31.97': {'ip':'192.168.31.97','mac':NODE,'type':'Устройство'},
               '192.168.31.55': {'ip':'192.168.31.55','mac':'02:03:04:05:06:07','type':'Устройство'}}
        with patch.object(app.ROUTER_SESSION,'api',side_effect=fake_api), \
             patch.object(app,'arp_entries', return_value=arp), \
             patch.object(app,'adapter_addresses', return_value={'ip':'192.168.31.45','gateway':'192.168.31.1'}):
            data=app.router_read_mesh()
        self.assertEqual(len(data['nodes']),1)
        self.assertEqual(data['nodes'][0]['mac'],NODE)
        self.assertEqual(data['nodes'][0]['api'],'local/arp')
        self.assertFalse(data['nodes'][0]['topology_confirmed'])
        self.assertIn('не подтвердил', data['diagnostics']['message'])
    def test_arp_outside_current_lan_is_ignored(self):
        def fake_api(route):
            if route=='xqnetwork/topo_graph': raise router.RouterError('HTTP 404')
            return {'code':0,'graph':{'leafs':[]}} if route=='misystem/topo_graph' else {'code':0,'list':[]}
        with patch.object(app.ROUTER_SESSION,'api',side_effect=fake_api), \
             patch.object(app,'arp_entries', return_value={'192.168.88.97':{'ip':'192.168.88.97','mac':NODE}}), \
             patch.object(app,'adapter_addresses', return_value={'ip':'192.168.31.45','gateway':'192.168.31.1'}):
            data=app.router_read_mesh()
        self.assertEqual(data['nodes'],[])

    def test_alternate_topology_used_when_empty(self):
        def fake_api(route):
            if route == 'xqnetwork/topo_graph': return {'code':0,'graph':{'leafs':[{'mac':NODE,'mode':8}]}}
            return {'code':0,'graph':{'name':'Root'}} if route == 'misystem/topo_graph' else {'code':0,'list':[]}
        with patch.object(app.ROUTER_SESSION,'api',side_effect=fake_api): data=app.router_read_mesh()
        self.assertEqual([n['mac'] for n in data['nodes']],[NODE])

if __name__ == '__main__': unittest.main()
