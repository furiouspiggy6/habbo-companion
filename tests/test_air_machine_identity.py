"""Per-account AIR identity: manifest rewrite, backup, license and verdict.

Mirrors the direct Classic launch contract in test_direct_classic_launch.py:
stdlib only, no network, and every write reversible.
"""
import importlib.util
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import air_machine_identity as identity


ROOT = Path(__file__).resolve().parents[1]
# Shape of a real Habbo.com ticket: the avatar id is the trailing digit run.
TICKET = 'hhus.b6fa0b5a-268a-46a6-988d-3a684b45067c-92779355.V4'
AVATAR = '92779355'
APP_ID = identity.DEFAULT_APP_ID + '.' + AVATAR

MANIFEST = """<?xml version="1.0" encoding="utf-8"?>
<application xmlns="http://ns.adobe.com/air/application/51.5">
  <id>com.sulake.habboair</id>
  <filename>Habbo</filename>
  <name>Habbo</name>
  <versionLabel>1.0</versionLabel>
  <initialWindow>
    <content>HabboAir.swf</content>
    <title>Habbo</title>
    <visible>true</visible>
  </initialWindow>
  <encryptedLocalStorage>
    <storageMode>file</storageMode>
  </encryptedLocalStorage>
</application>
"""


def build_bundle(root, *, license_text=None, manifest=MANIFEST, title='Habbo'):
    """A minimal client install: Habbo.exe plus a real AIR descriptor."""
    root = Path(root)
    air = root / 'META-INF' / 'AIR'
    air.mkdir(parents=True, exist_ok=True)
    body = manifest.replace('<title>Habbo</title>', f'<title>{title}</title>', 1)
    (air / 'application.xml').write_text(body, encoding='utf-8')
    if license_text is not None:
        (air / 'license.txt').write_text(license_text, encoding='utf-8')
    (root / 'Habbo.exe').write_bytes(b'not-really-an-executable')
    return root / 'Habbo.exe'


def _verdict_kernel(waited, code=5):
    """Stands in for kernel32 so the verdict is tested without a client."""
    kernel = SimpleNamespace(
        OpenProcess=lambda access, inherit, pid: 4321,
        WaitForSingleObject=lambda handle, timeout: waited,
        GetExitCodeProcess=lambda handle, pointer: pointer.__setattr__(
            'value', code) or 1,
        CloseHandle=lambda handle: 1,
    )
    return SimpleNamespace(
        windll=SimpleNamespace(kernel32=kernel),
        POINTER=lambda value: None,
        byref=lambda value: value,
    )


class FakeDword:
    """Stands in for ctypes.wintypes.DWORD on non-Windows CI hosts."""
    value = 0


FAKE_WINTYPES = SimpleNamespace(HANDLE=1, DWORD=FakeDword, BOOL=1)


class AvatarIdTests(unittest.TestCase):
    def test_trailing_digits_of_a_real_ticket(self):
        self.assertEqual(identity.avatar_id_from_ticket(TICKET), AVATAR)

    def test_last_hyphen_wins_like_the_reference_implementation(self):
        # Greedy: 'abc-123-456' -> '456', not '123'.
        self.assertEqual(identity.avatar_id_from_ticket('abc-123-456'), '456')

    def test_digits_without_a_ticket_suffix(self):
        self.assertEqual(identity.avatar_id_from_ticket('hhus.abcdef-42'), '42')

    def test_ticket_without_digits_is_stable_per_seed(self):
        first = identity.avatar_id_from_ticket('hhus.abcdef.V4', 'account-1')
        again = identity.avatar_id_from_ticket('hhus.other.V4', 'account-1')
        other = identity.avatar_id_from_ticket('hhus.abcdef.V4', 'account-2')
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)
        self.assertTrue(first.isalnum())

    def test_digits_beat_the_fallback_seed(self):
        with_digits = identity.avatar_id_from_ticket(TICKET, 'account-1')
        self.assertEqual(with_digits, AVATAR)

    def test_missing_ticket_is_still_usable(self):
        value = identity.avatar_id_from_ticket(None)
        self.assertTrue(value.isalnum())
        self.assertEqual(value, identity.avatar_id_from_ticket(None))

    def test_id_is_capped_and_clean(self):
        cleaned = identity._sanitise(' a b<c>' * 40)
        self.assertLessEqual(len(cleaned), identity.AVATAR_ID_MAX)
        self.assertNotIn(' ', cleaned)


class ManifestRewriteTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='air-identity-'))
        self.addCleanup(shutil.rmtree, self.root, True)

    def write_bundle(self, **kwargs):
        self.exe = build_bundle(self.root, **kwargs)
        return self.exe

    def test_dev_license_rewrites_only_id_and_title(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n')
        report = identity.prepare_identity(exe, TICKET, settle=0)
        self.assertTrue(report.ok, report.message)
        self.assertEqual(report.app_id, APP_ID)
        xml = (self.root / 'META-INF' / 'AIR' / 'application.xml').read_text(
            encoding='utf-8')
        self.assertIn(f'<id>{APP_ID}</id>', xml)
        # Everything else must survive byte for byte.
        self.assertIn('<name>Habbo</name>', xml)
        self.assertIn('<filename>Habbo</filename>', xml)
        self.assertIn('<content>HabboAir.swf</content>', xml)
        self.assertIn('<storageMode>file</storageMode>', xml)
        self.assertIn('air/application/51.5', xml)

    def test_title_is_normalised_to_habbo(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n', title='AirPlus')
        identity.prepare_identity(exe, TICKET, settle=0)
        xml = (self.root / 'META-INF' / 'AIR' / 'application.xml').read_text(
            encoding='utf-8')
        self.assertIn('<title>Habbo</title>', xml)

    def test_pristine_backup_then_byte_exact_restore(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n')
        live = self.root / 'META-INF' / 'AIR' / 'application.xml'
        shipped = live.read_bytes()
        identity.prepare_identity(exe, TICKET, settle=0)
        self.assertNotEqual(live.read_bytes(), shipped)
        restored, unparked = identity.restore_bundle(exe)
        self.assertTrue(restored)
        self.assertFalse(unparked)
        self.assertEqual(live.read_bytes(), shipped)

    def test_backup_never_captures_a_stale_avatar_id(self):
        # A manifest left dirty by an earlier launch must not become the
        # pristine snapshot, or every account would inherit that avatar id.
        dirty = MANIFEST.replace('<id>com.sulake.habboair</id>',
                                 '<id>com.sulake.habboair.111</id>')
        exe = self.write_bundle(license_text='DevID=abcdef\n', manifest=dirty)
        identity.prepare_identity(exe, TICKET, settle=0)
        backup = (self.root / 'META-INF' / 'AIR' /
                  identity.PRISTINE_NAME).read_text(encoding='utf-8')
        self.assertIn('<id>com.sulake.habboair</id>', backup)
        self.assertNotIn('92779355', backup)
        live = (self.root / 'META-INF' / 'AIR' / 'application.xml').read_text(
            encoding='utf-8')
        self.assertIn(f'<id>{APP_ID}</id>', live)

    def test_each_account_gets_its_own_id(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n')
        first = identity.prepare_identity(exe, TICKET, 'account-1', settle=0)
        second = identity.prepare_identity(
            exe, 'hhus.aaa-bbb-92779356.V4', 'account-2', settle=0)
        self.assertEqual(first.app_id, APP_ID)
        self.assertEqual(second.app_id,
                         identity.DEFAULT_APP_ID + '.92779356')
        live = (self.root / 'META-INF' / 'AIR' / 'application.xml').read_text(
            encoding='utf-8')
        self.assertIn('.92779356', live)
        self.assertNotIn('92779355', live)

    def test_relaunching_one_account_keeps_one_identity(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n')
        first = identity.prepare_identity(exe, TICKET, 'account-1', settle=0)
        second = identity.prepare_identity(exe, TICKET, 'account-1', settle=0)
        self.assertEqual(first.app_id, second.app_id)
        backups = list((self.root / 'META-INF' / 'AIR').glob('application*.xml'))
        self.assertEqual(
            len([p for p in backups if p.name == identity.PRISTINE_NAME]), 1)

    def test_app_bound_license_skips_without_the_fallback(self):
        exe = self.write_bundle(license_text='LIC3f4cc9f83ea1e63f\n')
        live = self.root / 'META-INF' / 'AIR' / 'application.xml'
        shipped = live.read_bytes()
        report = identity.prepare_identity(exe, TICKET, license_fallback=False,
                                          settle=0)
        self.assertFalse(report.ok)
        self.assertIn('license', report.message)
        self.assertEqual(live.read_bytes(), shipped)

    def test_app_bound_license_is_parked_with_the_fallback(self):
        exe = self.write_bundle(license_text='LIC3f4cc9f83ea1e63f\n')
        air = self.root / 'META-INF' / 'AIR'
        report = identity.prepare_identity(exe, TICKET, settle=0)
        self.assertTrue(report.ok, report.message)
        self.assertTrue(report.parked_license)
        self.assertFalse((air / identity.LICENSE_NAME).exists())
        self.assertTrue((air / identity.PARKED_LICENSE_NAME).exists())
        restored, unparked = identity.restore_bundle(exe, restore_license=True)
        self.assertTrue(restored)
        self.assertTrue(unparked)
        self.assertEqual(
            (air / identity.LICENSE_NAME).read_text(encoding='utf-8'),
            'LIC3f4cc9f83ea1e63f\n')
        self.assertFalse((air / identity.PARKED_LICENSE_NAME).exists())

    def test_parked_license_is_never_overwritten(self):
        exe = self.write_bundle(license_text='LIC3f4cc9f83ea1e63f\n')
        air = self.root / 'META-INF' / 'AIR'
        identity.prepare_identity(exe, TICKET, settle=0)
        parked = (air / identity.PARKED_LICENSE_NAME).read_bytes()
        # A second pass must find the license parked, not park a second copy.
        again = identity.prepare_identity(exe, TICKET, settle=0)
        self.assertTrue(again.ok, again.message)
        self.assertFalse(again.parked_license)
        self.assertEqual((air / identity.PARKED_LICENSE_NAME).read_bytes(), parked)

    def test_no_license_file_needs_no_parking(self):
        exe = self.write_bundle()
        report = identity.prepare_identity(exe, TICKET, settle=0)
        self.assertTrue(report.ok, report.message)
        self.assertFalse(report.parked_license)
        self.assertFalse(
            (self.root / 'META-INF' / 'AIR' / identity.PARKED_LICENSE_NAME).exists())

    def test_license_states(self):
        exe = self.write_bundle(license_text='LICabc\n')
        air = self.root / 'META-INF' / 'AIR'
        self.assertEqual(identity.license_state(self.root), 'app')
        self.assertFalse(identity.license_allows_rewrite(self.root))
        (air / identity.LICENSE_NAME).write_text('DevID=abc\n', encoding='utf-8')
        self.assertEqual(identity.license_state(self.root), 'dev')
        self.assertTrue(identity.license_allows_rewrite(self.root))
        (air / identity.LICENSE_NAME).unlink()
        self.assertEqual(identity.license_state(self.root), 'missing')
        (air / identity.PARKED_LICENSE_NAME).write_text('LICabc\n', encoding='utf-8')
        self.assertEqual(identity.license_state(self.root), 'parked')
        self.assertTrue(identity.license_allows_rewrite(self.root))

    def test_missing_manifest_is_reported_not_raised(self):
        empty = self.root / 'empty'
        empty.mkdir()
        report = identity.prepare_identity(empty / 'Habbo.exe', TICKET, settle=0)
        self.assertFalse(report.ok)
        self.assertIn('application.xml', report.message)

    def test_bad_executable_argument_is_reported_not_raised(self):
        report = identity.prepare_identity(42, TICKET, settle=0)
        self.assertFalse(report.ok)
        self.assertFalse(identity.restore_bundle(42)[0])

    def test_no_stray_temporary_or_lock_files(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n')
        identity.prepare_identity(exe, TICKET, settle=0)
        air = self.root / 'META-INF' / 'AIR'
        leftovers = [p.name for p in air.iterdir()
                     if p.suffix == '.tmp' or p.name == identity.LOCK_NAME]
        self.assertEqual(leftovers, [])

    def test_current_app_id_follows_the_manifest(self):
        exe = self.write_bundle(license_text='DevID=abcdef\n')
        self.assertEqual(identity.current_app_id(self.root),
                         identity.DEFAULT_APP_ID)
        identity.prepare_identity(exe, TICKET, settle=0)
        self.assertEqual(identity.current_app_id(self.root), APP_ID)


class SpawnVerdictTests(unittest.TestCase):
    def test_missing_or_invalid_pid_is_unknown(self):
        for pid in (None, 0, -3, '42', True):
            with self.subTest(pid=pid):
                self.assertEqual(identity.process_verdict(pid).state, 'unknown')

    def test_non_windows_is_unknown(self):
        fake = _verdict_kernel(0)
        with (mock.patch.object(identity, 'ctypes', fake),
              mock.patch.object(identity, 'os', SimpleNamespace(name='posix'))):
            self.assertEqual(identity.process_verdict(4242).state, 'unknown')

    def test_alive_process_accepted_the_identity(self):
        fake = _verdict_kernel(258)  # WAIT_TIMEOUT
        with (mock.patch.object(identity, 'ctypes', fake),
              mock.patch.object(identity, 'wintypes', FAKE_WINTYPES),
              mock.patch.object(identity, 'os', SimpleNamespace(name='nt'))):
            verdict = identity.process_verdict(4242)
        self.assertEqual(verdict.state, 'alive')
        self.assertFalse(verdict.refused)

    def test_exited_process_reports_the_air_exit_code(self):
        fake = _verdict_kernel(0, 5)
        with (mock.patch.object(identity, 'ctypes', fake),
              mock.patch.object(identity, 'wintypes', FAKE_WINTYPES),
              mock.patch.object(identity, 'os', SimpleNamespace(name='nt'))):
            verdict = identity.process_verdict(4242)
        self.assertTrue(verdict.refused)
        self.assertEqual(verdict.code, 5)


def load_build_release():
    spec = importlib.util.spec_from_file_location(
        'companion_build_release', ROOT / 'scripts' / 'build_release.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PackagingTests(unittest.TestCase):
    def test_module_is_bundled_into_the_update_package(self):
        module = load_build_release()
        self.assertIn('air_machine_identity.py', module.BUNDLED_FILES)

    def test_release_bundle_embeds_the_module_and_compiles(self):
        # bundled_application() also compiles the result, so a broken
        # standalone import or a duplicated module header fails here.
        text = load_build_release().bundled_application(ROOT).decode('utf-8')
        self.assertIn('Bundled source: air_machine_identity.py', text)
        self.assertIn('def prepare_identity(', text)
        self.assertIn('def process_verdict(', text)
        self.assertNotIn('from air_machine_identity import', text)

    def test_installer_ships_the_new_module(self):
        installer = (ROOT / 'Install_Habbo_Companion.py').read_text(
            encoding='utf-8')
        self.assertIn('air_machine_identity.py', installer)


class ClientManagerContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / 'Habbo_Companion.pyw').read_text(encoding='utf-8')
        cls.manager = (ROOT / 'client_manager.py').read_text(encoding='utf-8')

    def test_companion_imports_the_module_standalone(self):
        # build_release._remove_local_imports requires a bare top-level import,
        # and bundled modules must never import a sibling module themselves.
        self.assertIn('from air_machine_identity import (DEFAULT_APP_ID, '
                      'prepare_identity,\n', self.app)
        self.assertNotIn('from air_machine_identity import', self.manager)

    def test_companion_passes_the_identity_helpers_to_the_manager(self):
        self.assertIn('air_identity=(prepare_identity,process_verdict,'
                      'restore_bundle)', self.app)

    def test_launch_isolates_before_spawning(self):
        launch = self.manager.split('def cm_launch(', 1)[1].split(
            '\ndef cm_listener_ports(', 1)[0]
        self.assertIn('report=prepare(exe,secret)', launch)
        self.assertIn('cm_subprocess.Popen(args', launch)
        self.assertLess(launch.index('report=prepare(exe,secret)'),
                        launch.index('cm_subprocess.Popen(args'))

    def test_refused_identity_restores_the_bundle(self):
        launch = self.manager.split('def cm_launch(', 1)[1].split(
            '\ndef cm_listener_ports(', 1)[0]
        self.assertIn('outcome.refused', launch)
        self.assertIn('restore(exe)', launch)

    def test_manager_exposes_both_toggles_and_persists_them(self):
        self.assertIn("machine_id_isolation", self.manager)
        self.assertIn("machine_id_isolation_license_fallback", self.manager)
        self.assertIn("Per-account machine ID per Classic AIR launch", self.manager)
        self.assertIn("park its app-bound AIR license", self.manager)

    def test_feed_follows_the_isolated_account_folder(self):
        finder = self.app.split('    def _find_feed(', 1)[1].split(
            '    def _poll_feed(', 1)[0]
        self.assertIn('self._isolated_feed_candidates()', finder)
        candidates = self.app.split(
            '    def _isolated_feed_candidates(', 1)[1].split(
            '    def _bind_feed_to_identity(', 1)[0]
        self.assertIn('DEFAULT_APP_ID', candidates)
        self.assertIn('FEED_NAME', candidates)


if __name__ == '__main__':
    unittest.main()
