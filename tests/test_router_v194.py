"""v1.9.4: direct Mesh diagnosis, bounded API commands, privacy and UI regressions."""
import json
import io
import sys
import urllib.error
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import router_miwifi as rm
import router_discovery as rd
import app

NODE='9C:9D:7E:44:F7:9A'
CLIENT='E4:AA:EC:CF:5F:EC'

class RouterDiscoveryTests(unittest.TestCase):
    def test_subnet_and_private_only(self):
        self.assertEqual(rd.lan_target('192.168.31.97','192.168.31.44'),'192.168.31.97')
        for addr in ('127.0.0.1','8.8.8.8','192.168.32.97','localhost','::1','169.254.1.1'):
            with self.subTest(addr=addr),self.assertRaises(rm.RouterError):
                rd.lan_target(addr,'192.168.31.44')
        with self.assertRaises(rm.RouterError): rd.lan_target('192.168.31.97',None)

    def test_udp_reply_is_unverified_and_ignores_untrusted_sender(self):
        row=rd.parse_discovery_reply(b'192.168.31.97:RM1800:MiMesh:1','192.168.31.97','192.168.31.44')
        self.assertEqual(row['router_type'],'RM1800')
        self.assertIn('не аутентифицированы',row['note'])
        self.assertIsNone(rd.parse_discovery_reply(b'192.168.31.97:RM1800', '8.8.8.8', '192.168.31.44'))
        self.assertIsNone(rd.parse_discovery_reply(b'192.168.33.99:RM1800', '192.168.31.97', '192.168.31.44'))
        self.assertIsNone(rd.parse_discovery_reply(b'danger', '192.168.31.97', '192.168.31.44'))

    def test_init_info_redacts_secrets(self):
        d=rd.summarize_init_info(json.dumps({'code':0,'hardware':'RM1800','inited':1,
            'stok':'SHOULD_NOT_SHOW','password':'secret','key':'VERYSECRET','device_id':'an-id'}))
        self.assertTrue(d['api']);self.assertEqual(d['fields']['hardware'],'RM1800')
        self.assertNotIn('secret',str(d).lower())
        self.assertNotIn('SHOULD_NOT_SHOW',str(d))
        self.assertEqual(rd.summarize_init_info('<html><body>login</body></html>')['format'],'html')

    def test_http_probe_refuses_out_of_subnet_before_request(self):
        with patch.object(rd.urllib.request,'build_opener') as op:
            with self.assertRaises(rm.RouterError): rd.http_probe('192.168.32.2','192.168.31.44')
            op.assert_not_called()

    def test_unusual_tcp_port_warns_about_interception(self):
        class Connection:
            def __enter__(self):return self
            def __exit__(self,*args):pass
        with patch.object(rd.socket,'create_connection',return_value=Connection()) as connect:
            result=rd.tcp_probe('192.168.31.97')
        self.assertTrue(result['unusual_ports_open'])
        self.assertEqual(connect.call_count,7)

    def test_https_diagnostics_explicitly_unverified(self):
        class Response:
            status=200
            headers={'Content-Type':'application/json'}
            def read(self,n):return b'{"code":0,"inited":1,"token":"NO"}'
            def __enter__(self):return self
            def __exit__(self,*a):pass
        class Opener:
            def open(self,*a,**kw):return Response()
        with patch.object(rd.urllib.request,'build_opener',return_value=Opener()), \
             patch.object(rd,'tcp_probe',return_value={'results':[], 'unusual_ports_open':False}):
            result=rd.http_probe('192.168.31.97','192.168.31.33')
        self.assertEqual(len(result['results']),4)
        self.assertTrue(result['results'][2]['tls_verified'] is False)
        self.assertTrue(result['results'][0]['api'])
        self.assertNotIn('NO',str(result))


class RouterCommandsTests(unittest.TestCase):
    def setUp(self):
        self.s=rm.RouterSession()
        self.s.ip='192.168.31.1';self.s.token='session123456'

    def test_http_error_response_is_closed(self):
        body=io.BytesIO(b'router error')
        response=urllib.error.HTTPError('http://192.168.31.1/api',503,'unavailable',{},body)
        with patch.object(self.s.transport,'open',side_effect=response):
            with self.assertRaisesRegex(rm.RouterError,'HTTP 503'):
                self.s._http('192.168.31.1','/cgi-bin/luci/api/test')
        self.assertTrue(body.closed)

    def test_timeout_is_bounded_and_reported(self):
        with patch.object(self.s.transport,'open',side_effect=TimeoutError('timed out')) as open_:
            with self.assertRaisesRegex(rm.RouterError,'ожидания ответа'):
                self.s._http('192.168.31.1','/cgi-bin/luci/api/test',timeout=2)
        self.assertEqual(open_.call_args.kwargs['timeout'],2)

    def test_command_only_allowlisted(self):
        with self.assertRaises(rm.RouterError):self.s.command('start_binding')
        with self.assertRaises(rm.RouterError):self.s.command('reset')
        with self.assertRaises(rm.RouterError):self.s.api('xqsystem/reboot')

    def test_router_rename_exact_query(self):
        with patch.object(self.s,'_http',return_value={'code':0}) as http:
            ret=self.s.command('rename',name='Redmi Main',locale='House')
        self.assertTrue(ret['accepted'])
        uri=http.call_args.args[1]
        self.assertIn('/api/misystem/set_router_name?name=Redmi+Main&locale=House',uri)
        self.assertNotIn('session123456',str(ret))

    def test_reboot_requires_no_params(self):
        with self.assertRaises(rm.RouterError):self.s.command('reboot',other='1')
        with patch.object(self.s,'_http',return_value={'code':0}) as http:
            ret=self.s.command('reboot')
        self.assertIn('client=web',http.call_args.args[1]);self.assertTrue(ret['accepted'])

    def test_client_internet_toggle_exact_params(self):
        with patch.object(self.s,'_http',return_value={'code':0}) as http:
            self.s.command('device_wan',mac=CLIENT,allow=False)
        self.assertIn('wan=0',http.call_args.args[1])
        self.assertIn('mac=E4%3AAA',http.call_args.args[1])
        with self.assertRaises(rm.RouterError):self.s.command('device_wan',mac=CLIENT,allow='0')
        with self.assertRaises(rm.RouterError):self.s.command('device_wan',mac='127.0.0.1',allow=True)

    def test_error_code_is_rejected(self):
        with patch.object(self.s,'_http',return_value={'code':3}):
            with self.assertRaises(rm.RouterError):self.s.command('reboot')

    def test_api_requires_local_confirm_not_just_action(self):
        with self.assertRaises(rm.RouterError):app.router_command({'action':'reboot'})
        with self.assertRaises(rm.RouterError):app.router_command({'action':'device_wan','confirm':'CHANGE_NAME'})
        with self.assertRaises(rm.RouterError):app.router_command({'action':'start_binding','confirm':'CHANGE_NAME'})

    def test_mesh_cannot_be_internet_blocked(self):
        data={'list':[{'mac':NODE,'isap':8,'online':1,'ip':[{'ip':'192.168.31.97'}]}]}
        with patch.object(app.ROUTER_SESSION,'api',return_value=data),patch.object(app.ROUTER_SESSION,'command') as command:
            with self.assertRaisesRegex(rm.RouterError,'Mesh'):
                app.router_command({'action':'device_wan','confirm':'CHANGE_DEVICE_INTERNET','mac':NODE,'allow':False})
        command.assert_not_called()

    def test_cannot_block_control_host(self):
        data={'list':[{'mac':CLIENT,'online':1,'ip':[{'ip':'192.168.31.44'}]}]}
        with patch.object(app.ROUTER_SESSION,'api',return_value=data), \
             patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.44','gateway':'192.168.31.1'}), \
             patch.object(app.ROUTER_SESSION,'command') as command:
            with self.assertRaisesRegex(rm.RouterError,'ПК'):
                app.router_command({'action':'device_wan','confirm':'CHANGE_DEVICE_INTERNET','mac':CLIENT,'allow':False})
        command.assert_not_called()

    def test_device_not_in_list_is_not_managed(self):
        with patch.object(app.ROUTER_SESSION,'api',return_value={'list':[]}),patch.object(app.ROUTER_SESSION,'command') as cmd:
            with self.assertRaises(rm.RouterError):
                app.router_command({'action':'device_wan','confirm':'CHANGE_DEVICE_INTERNET','mac':CLIENT,'allow':True})
        cmd.assert_not_called()

    def test_controlled_device_can_be_enabled(self):
        data={'list':[{'mac':CLIENT,'online':1,'ip':[{'ip':'192.168.31.93'}]}]}
        with patch.object(app.ROUTER_SESSION,'api',return_value=data), \
             patch.object(app,'adapter_addresses',return_value={'ip':'192.168.31.44','gateway':'192.168.31.1'}), \
             patch.object(app.ROUTER_SESSION,'command',return_value={'accepted':True,'action':'device_wan','router_ip':'192.168.31.1'}) as cmd:
            result=app.router_command({'action':'device_wan','confirm':'CHANGE_DEVICE_INTERNET','mac':CLIENT,'allow':True})
        self.assertTrue(result['accepted']);self.assertTrue(result['allow'])
        cmd.assert_called_once_with('device_wan',mac=CLIENT,allow=True)

    def test_router_info_never_leaks_password(self):
        def fake_api(route):
            if route=='misystem/router_info':return {'code':0,'name':'Main','hardware':{'platform':'RA67','sn':'secretSN'},'password':'p1'}
            if route=='misystem/router_name':return {'code':0,'name':'Main','locale':'Home','stok':'hidden'}
            return {'code':0,'cpu':{'load':.45},'mem':{'usage':.61},'wifi':{'passwd':'dontshow'}}
        with patch.object(app.ROUTER_SESSION,'api',side_effect=fake_api): result=app.router_info()
        self.assertNotIn('dontshow',str(result))
        self.assertNotIn('secretSN',str(result))
        self.assertNotIn('hidden',str(result))
        self.assertEqual(result['sources']['misystem/router_name']['data']['name'],'Main')

    def test_frontend_has_real_controls_and_confirmation(self):
        path=Path(__file__).resolve().parents[1]/'web'
        html=(path/'index.html').read_text('utf-8')
        js=(path/'app.js').read_text('utf-8')
        self.assertIn('data-action="router-probe"',html)
        self.assertIn('data-action="router-reboot"',html)
        self.assertIn('window.confirm(message)',js)
        self.assertIn("confirm:'CHANGE_DEVICE_INTERNET'",js)

if __name__=='__main__':unittest.main()
