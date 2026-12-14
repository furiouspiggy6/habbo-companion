"""Offline regression tests: no real accounts, downloads or game connections."""
import io
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import client_manager as cm


def archive(entries):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for name,value in entries:
            z.writestr(name,value)
    return buf.getvalue()


class ClientManagerTests(unittest.TestCase):
    def test_https_allowlist(self):
        self.assertTrue(cm.cm_host_allowed('https://cdn.habbo.com/client.zip'))
        self.assertTrue(cm.cm_host_allowed('https://www.habbox.game/client.zip'))
        for url in ('http://www.habbo.com/a','https://habbo.com.example.org/a',
                    'https://www.habbo.com:444/a','https://user@www.habbo.com/a',
                    'file:///tmp/a','https://127.0.0.1/a'):
            self.assertFalse(cm.cm_host_allowed(url),url)

    def test_ticket_validation_is_separate_from_existing_parser(self):
        self.assertEqual(cm.cm_ticket('hhus.fake-fixture.V4.player','Classic AIR','hhus'),
                         ('hhus','fake-fixture.V4'))
        self.assertEqual(cm.cm_ticket('habbo://hab?server=hhxp&token=fake-fixture.V4',
                                     'Habbo X','hhus'),('hhxp','fake-fixture.V4'))
        for raw in ('hhbr.fake-fixture.V4','hhus.invalid',
                    'habbo://hab?server=hhus&server=hhbr&token=fake-fixture.V4'):
            with self.assertRaises(ValueError):
                cm.cm_ticket(raw,'Classic AIR','hhus')

    def test_rejects_unsafe_archives(self):
        for path in ('../escape','/absolute','C:/file','a/../../x','NUL.txt','a.','a\\..\\b'):
            with self.subTest(path=path), tempfile.TemporaryDirectory() as tmp:
                dest=Path(tmp)/'dest'; dest.mkdir()
                with self.assertRaises(ValueError):
                    cm.cm_extract(io.BytesIO(archive([(path,b'x')])),dest)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                cm.cm_extract(io.BytesIO(archive([('A.txt',b'x'),('a.txt',b'y')])),Path(tmp))
        link=zipfile.ZipInfo('link')
        link.create_system=3
        link.external_attr=(stat.S_IFLNK|0o777)<<16
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                cm.cm_extract(io.BytesIO(archive([(link,b'../outside')])),Path(tmp))

    def test_installs_new_version_without_touching_old_and_preserves_on_failure(self):
        good=archive([('Habbo.exe',b'MZfixture'),('HabboAir.swf',b'FWSfixture'),
                      ('META-INF/AIR/application.xml',b'<application/>'),('Adobe AIR/runtime.dll',b'fixture')])
        url='https://cdn.habbo.com/client.zip'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); messages=[]
            for ver in ('v1','v2'):
                with patch.object(cm,'cm_open',return_value=io.BytesIO(good)):
                    self.assertEqual(cm.cm_install(root,'Classic AIR','hhus',messages.append,(ver,url)),ver)
            with patch.object(cm,'cm_open',return_value=io.BytesIO(archive([('missing.txt',b'x')]))):
                with self.assertRaises(ValueError):
                    cm.cm_install(root,'Classic AIR','hhus',messages.append,('v3',url))
            self.assertEqual(set(cm.cm_versions(root,'Classic AIR','hhus')),{'v1','v2'})
            self.assertFalse((root/'Classic AIR'/'hhus'/'v3').exists())
            with patch.object(cm,'cm_open',side_effect=AssertionError('must not redownload')):
                self.assertEqual(cm.cm_install(root,'Classic AIR','hhus',messages.append,('v2',url)),'v2')

    def test_client_executable_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            self.assertIsNone(cm.cm_executable(p,'Classic AIR','hhus'))
            (p/'StandaloneWindows').mkdir()
            exe=p/'StandaloneWindows'/'habbo2020-global-prod.exe'
            exe.write_bytes(b'MZfixture')
            self.assertEqual(cm.cm_executable(p,'Unity','hhus'),exe)
            origins=p/'HabboHotel-ous.exe'; origins.write_bytes(b'MZfixture')
            self.assertEqual(cm.cm_executable(p,'Origins','hhus'),origins)
            self.assertIsNone(cm.cm_executable(p,'Origins','hhde'))

    def test_metadata_parsing(self):
        data=b'{"unity-windows-version":"fixture-v1","unity-windows":"https://cdn.habbo.com/a.zip"}'
        with patch.object(cm,'cm_open',return_value=io.BytesIO(data)) as mocked:
            self.assertEqual(cm.cm_remote('Unity','hhus'),('fixture-v1','https://cdn.habbo.com/a.zip'))
            mocked.assert_called_once_with('https://www.habbo.com/gamedata/clienturls')

    def test_standalone_and_existing_routes_are_not_conflated(self):
        source=(Path(__file__).resolve().parents[1]/'Habbo_Companion.pyw').read_text(encoding='utf-8')
        self.assertIn('open_companion_client_manager(',source)
        self.assertIn('def _account_launch_selected_mode(',source)
        self.assertIn("if mode in ('clientless','clientless_gearth'):",source)
        self.assertIn('def account_request_native_air_launch(',source)


    def test_import_native_air_variants_and_repair_without_identity_changes(self):
        files=[('bundle/Habbo.exe',b'MZfixture'),
               ('bundle/HabboAir.swf',b'FWSfixture'),
               ('bundle/META-INF/AIR/application.xml',b'<application><id>original</id></application>'),
               ('bundle/Adobe AIR/runtime.dll',b'fixture')]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); package=root/'original.zip'; package.write_bytes(archive(files))
            for client in ('AirPlus','Bobba Client'):
                version=cm.cm_import_bundle(root,client,'hhus',package,lambda _:None)
                folder=root/client/'hhus'/version
                self.assertEqual(cm.cm_runtime_status(folder,client,'hhus'),[])
                self.assertEqual((folder/'META-INF/AIR/application.xml').read_bytes(),files[2][1])
                repaired=cm.cm_repair_bundle(root,client,'hhus',package,lambda _:None)
                self.assertNotEqual(repaired,version)
                self.assertTrue(folder.is_dir())
                self.assertEqual(cm.cm_runtime_status(root/client/'hhus'/repaired,client,'hhus'),[])

    def test_import_rejects_incomplete_air_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); z=p/'incomplete.zip'
            z.write_bytes(archive([('Habbo.exe',b'MZfixture'),('HabboAir.swf',b'FWSfixture')]))
            with self.assertRaises(ValueError):
                cm.cm_import_bundle(p,'AirPlus','hhus',z,lambda _:None)

    def test_swf_backup_restores_original_and_does_not_overwrite_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); swf=root/'HabboAir.swf'
            swf.write_bytes(b'FWSoriginal')
            backup=cm.cm_backup_stock(root)
            swf.write_bytes(b'FWSmodified')
            cm.cm_backup_stock(root)
            self.assertEqual(backup.read_bytes(),b'FWSoriginal')
            cm.cm_restore_stock(root)
            self.assertEqual(swf.read_bytes(),b'FWSoriginal')

    def test_origins_uses_selected_hotel_metadata(self):
        data=b'{"shockwave-windows-version":"fixture-v1","shockwave-windows":"https://cdn.habbo.es/a.zip"}'
        with patch.object(cm,'cm_open',return_value=io.BytesIO(data)) as mock:
            cm.cm_remote('Origins','hhes')
            mock.assert_called_once_with('https://origins.habbo.es/gamedata/clienturls')


if __name__=='__main__':
    unittest.main()
