"""Offline regression tests: no real accounts, downloads or game connections."""
import io
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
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
        good=archive([('Habbo.exe',b'MZfixture'),('HabboAir.swf',b'FWSfixture')])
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


def fake_identity(report, verdict=None):
    """Stand-ins for the bundled app's air_machine_identity helpers."""
    calls={}
    def prepare(executable,ticket,fallback_seed='',**kwargs):
        calls['prepare']=(executable,ticket)
        return report
    def check(pid,**kwargs):
        calls['verdict']=pid
        return verdict
    def restore(executable,restore_license=False):
        calls['restore']=executable
        return True,restore_license
    return (prepare,check,restore),calls


class ClientManagerIdentityTests(unittest.TestCase):
    """cm_launch hands Classic AIR launches a per-account application id."""

    exe=Path('managed')/'Classic AIR'/'hhus'/'v1'/'Habbo.exe'

    def launch(self, report, verdict=None, identity=True, client='Classic AIR'):
        helpers,calls=fake_identity(report,verdict)
        process=SimpleNamespace(pid=4242,poll=lambda:None)
        fake_subprocess=SimpleNamespace(
            Popen=lambda *a,**k: process,DEVNULL=-3,
            CREATE_NEW_PROCESS_GROUP=0x200,DETACHED_PROCESS=0x8)
        with (patch.object(cm,'cm_os',SimpleNamespace(name='nt')),
              patch.object(cm,'cm_executable',return_value=self.exe),
              patch.object(cm,'cm_subprocess',fake_subprocess)):
            result=cm.cm_launch('managed',client,'hhus',
                                'hhus.fixture-ticket.V4',
                                identity=helpers if identity else None)
        return result,calls

    def test_accepted_identity_is_reported_and_not_restored(self):
        report=SimpleNamespace(ok=True,app_id='com.sulake.habboair.92779355',
                               message='Machine id isolated as com.sulake.habboair.92779355')
        verdict=SimpleNamespace(refused=False,code=None)
        (process,detail,app_id),calls=self.launch(report,verdict)
        self.assertEqual(app_id,'com.sulake.habboair.92779355')
        self.assertIn('Machine id isolated',detail)
        self.assertEqual(calls['prepare'],(self.exe,'fixture-ticket.V4'))
        self.assertEqual(calls['verdict'],4242)
        self.assertNotIn('restore',calls)

    def test_refused_identity_restores_the_shipped_bundle(self):
        report=SimpleNamespace(ok=True,app_id='com.sulake.habboair.92779355',
                               message='Machine id isolated')
        verdict=SimpleNamespace(refused=True,code=5)
        (process,detail,app_id),calls=self.launch(report,verdict)
        self.assertEqual(app_id,'')
        self.assertIn('rejected the isolated identity',detail)
        self.assertIn('exit 5',detail)
        self.assertEqual(calls['restore'],self.exe)

    def test_shared_identity_is_the_launch_fallback(self):
        report=SimpleNamespace(ok=False,app_id=None,
                               message='App-bound AIR license; enable the license fallback')
        (process,detail,app_id),calls=self.launch(report)
        self.assertEqual(app_id,'')
        self.assertIn('license',detail)
        self.assertNotIn('verdict',calls)
        self.assertNotIn('restore',calls)

    def test_identity_is_opt_out(self):
        (process,detail,app_id),calls=self.launch(
            SimpleNamespace(ok=True,app_id='x',message=''),identity=False)
        self.assertEqual((detail,app_id),('',''))
        self.assertEqual(calls,{})

    def test_non_air_clients_are_never_rewritten(self):
        (process,detail,app_id),calls=self.launch(
            SimpleNamespace(ok=True,app_id='x',message=''),client='Unity')
        self.assertEqual(calls,{})
        self.assertEqual(app_id,'')


if __name__=='__main__':
    unittest.main()
