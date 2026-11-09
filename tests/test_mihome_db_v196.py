import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import unittest
import zipfile
from unittest import mock
from http.server import ThreadingHTTPServer
from http.client import HTTPConnection

import app
import mi_home_db
import router_miwifi

CAMERA = 'isa.camera.hlc8a'
MAC = 'E4:AA:EC:CF:5F:EC'


def build_fixture(path):
    conn = sqlite3.connect(path)
    conn.executescript('''
        CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        CREATE TABLE devices(model TEXT PRIMARY KEY, name TEXT, name_region TEXT,
                             category_name TEXT, in_product_catalog INTEGER);
        CREATE TABLE device_catalog(region TEXT,model TEXT,name TEXT,category_name TEXT);
        INSERT INTO metadata VALUES ('source_apk','Mi_Home_11.9.705.apk');
        INSERT INTO devices VALUES ('isa.camera.hlc8a','Камера Xiaomi CW400','ru-ru','Camera',1);
        INSERT INTO devices VALUES ('xiaomi.router.rm1800','Xiaomi AX1800','cn-zh_cn','路由网关',1);
        INSERT INTO devices VALUES ('unsupported.device.abc','Device from non-product source','','',0);
        INSERT INTO device_catalog VALUES ('ru-ru','isa.camera.hlc8a','Камера Xiaomi CW400','Camera');
    ''')
    conn.close()


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / 'fixture.sqlite'
        build_fixture(self.source)
        self.catalog = mi_home_db.MiHomeCatalog(self.root / 'data')

    def tearDown(self):
        self.tmp.cleanup()

    def attach(self):
        return self.catalog.import_file(self.source)

    def test_disabled_when_no_file(self):
        s=self.catalog.status()
        self.assertFalse(s['active'])
        self.assertFalse(s['installed'])
        self.assertIsNone(self.catalog.get(CAMERA))

    def test_import_search_and_exact_model(self):
        s=self.attach()
        self.assertTrue(s['active'])
        self.assertEqual(s['records'],3)
        self.assertEqual(self.catalog.get(CAMERA)['region'],'ru-ru')
        self.assertEqual(self.catalog.search('CW400')[0]['model'],CAMERA)
        self.assertIsNone(self.catalog.get('isa.camera.notknown'))
        self.assertIsNone(self.catalog.get('unsupported.device.abc'))

    def test_search_escapes_wildcards_and_limited(self):
        self.attach()
        # Search requires >=2 characters; both '%' and '_' must be literals.
        self.assertEqual(self.catalog.search('%_',limit=10), [])
        with self.assertRaises(mi_home_db.CatalogError):self.catalog.search('a')

    def test_zip_import(self):
        archive=self.root/'models.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.write(self.source,'Mi_Home_11.9.705_devices.sqlite')
            z.writestr('README.md','metadata')
        self.assertTrue(self.catalog.import_file(archive)['active'])
        self.assertTrue(self.catalog.db_path.exists())

    def test_wrong_sqlite_rejected_without_destroying_existing(self):
        self.attach()
        wrong=self.root/'bad.sqlite';wrong.write_bytes(b'not-sqlite'+b'\0'*7000)
        with self.assertRaises(mi_home_db.CatalogError):self.catalog.import_file(wrong)
        self.assertEqual(self.catalog.get(CAMERA)['model'],CAMERA)

    def test_wrong_sqlite_schema_rejected(self):
        bad=self.root/'wrong.sqlite'; c=sqlite3.connect(bad)
        c.execute('CREATE TABLE whatever(value TEXT)');c.commit();c.close()
        with self.assertRaises(mi_home_db.CatalogError):self.catalog.import_file(bad)

    def test_enable_disable_persistent(self):
        self.attach()
        self.assertFalse(self.catalog.set_enabled(False)['active'])
        self.assertIsNone(self.catalog.get(CAMERA))
        self.assertFalse(mi_home_db.MiHomeCatalog(self.root/'data').active())
        self.assertTrue(self.catalog.set_enabled(True)['active'])

    def test_link_and_unlink_persistent(self):
        self.attach()
        self.assertEqual(self.catalog.link(MAC,CAMERA)['linked'],True)
        self.assertEqual(mi_home_db.MiHomeCatalog(self.root/'data').linked_model(MAC),CAMERA)
        self.catalog.unlink(MAC)
        self.assertIsNone(self.catalog.linked_model(MAC))

    def test_cannot_link_unknown_model_or_invalid_mac(self):
        self.attach()
        with self.assertRaises(mi_home_db.CatalogError):self.catalog.link(MAC,'bad.unknown.device')
        with self.assertRaises(mi_home_db.CatalogError):self.catalog.link('bad',CAMERA)

    def test_exact_miot_model_from_router(self):
        self.attach()
        d={'ip':'192.168.31.80','mac':'AA:BB:CC:DD:EE:FF','type':'Клиент роутера','miot_model':CAMERA}
        with mock.patch.object(app,'MIHOME_CATALOG',self.catalog):
            found=app.identify_lan_device(d)
        self.assertEqual(found['catalog_model_id'],CAMERA)
        self.assertEqual(found['type'],'IP-камера')
        self.assertEqual(found['catalog_match_source'],'Идентификатор модели MiWiFi')

    def test_oui_never_maps_to_specific_model(self):
        self.attach()
        d={'ip':'192.168.31.80','mac':'E4:AA:EC:01:23:45','type':'Клиент роутера'}
        with mock.patch.object(app,'MIHOME_CATALOG',self.catalog):
            found=app.identify_lan_device(d)
        self.assertNotIn('catalog_model_id',found)

    def test_manual_link_and_owner_confirmed_preserved(self):
        self.attach()
        self.catalog.link(MAC,CAMERA)
        with mock.patch.object(app,'MIHOME_CATALOG',self.catalog):
            found=app.identify_lan_device({'mac':MAC,'ip':'192.168.31.225','type':'Клиент роутера'})
        self.assertEqual(found['type'],'IP-камера')
        self.assertEqual(found['catalog_model_id'],CAMERA)
        self.assertEqual(found['classification_confidence'],'user-confirmed')

    def test_mesh_role_kept(self):
        self.attach()
        self.catalog.link('AA:BB:CC:DD:EE:FF',CAMERA)
        with mock.patch.object(app,'MIHOME_CATALOG',self.catalog):
            found=app.identify_lan_device({'mac':'AA:BB:CC:DD:EE:FF','type':'Mesh-узел'})
        self.assertEqual(found['type'],'Mesh-узел')

    def test_router_clients_model_identifier_field(self):
        r=router_miwifi.parse_clients({'list':[{'mac':MAC,'ip':[{'ip':'192.168.31.225'}],
                                                  'model':CAMERA}]})
        self.assertEqual(r[0]['miot_model'],CAMERA)

    def test_attachment_does_not_modify_oui_file(self):
        file=Path(app.ROOT)/'oui_mac.txt'
        original=file.read_bytes()
        self.attach()
        self.assertEqual(file.read_bytes(),original)


class CatalogHTTPTests(CatalogTests):
    # Use only one method to exercise the real local HTTP endpoint.
    def test_http_full_workflow(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),app.Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        with mock.patch.object(app,'MIHOME_CATALOG',self.catalog):
            try:
                def request(method, path, data=None, content_type='application/json'):
                    client=HTTPConnection('127.0.0.1',server.server_port,timeout=10)
                    body=data if isinstance(data,bytes) else (json.dumps(data).encode() if data is not None else None)
                    client.request(method,path,body=body,headers={'Content-Type':content_type})
                    response=client.getresponse(); status=response.status;result=json.loads(response.read());client.close()
                    return status,result
                self.assertEqual(request('GET','/api/device-db/status')[1]['installed'],False)
                result=request('POST','/api/device-db/import',self.source.read_bytes(),'application/octet-stream')
                self.assertEqual(result[0],200)
                self.assertEqual(result[1]['records'],3)
                self.assertEqual(request('GET','/api/device-db/search?q=CW400')[1]['results'][0]['model'],CAMERA)
                self.assertTrue(request('POST','/api/device-db/link',{'mac':MAC,'model':CAMERA})[1]['linked'])
                self.assertFalse(request('POST','/api/device-db/enable',{'enabled':False})[1]['active'])
                self.assertEqual(request('GET','/api/device-db/search?q=CW400')[0],400)
                self.assertTrue(request('POST','/api/device-db/enable',{'enabled':True})[1]['active'])
                self.assertFalse(request('POST','/api/device-db/unlink',{'mac':MAC})[1]['linked'])
            finally:
                server.shutdown();server.server_close();thread.join(timeout=2)


# Avoid duplicating all parent tests through unittest inheritance.
for _name in list(vars(CatalogTests)):
    if _name.startswith('test_') and _name != 'test_http_full_workflow':
        if hasattr(CatalogHTTPTests,_name):setattr(CatalogHTTPTests,_name,None)
