# -*- coding: utf-8 -*-
r"""Per-account AIR identity for direct Classic launches.

AIR derives its application storage directory (``%APPDATA%\<application id>``)
and its encrypted local store from the ``<id>`` inside the bundle's
``META-INF/AIR/application.xml``. The Habbo client keeps the machine id it
generated in there, so one application id per account gives one machine id per
account, and lets several clients run side by side.

Rewriting the id is what HabboLauncher's ``SetFlashApplicationId`` does: the
official ``Habbo.exe`` is then launched with the patched manifest. Nothing
else in the bundle is touched — no SWF, no runtime, no patch.

Local only: no network, no downloader, no external service. Every write is
reversible, so a plain launcher keeps finding the bundle it expects.
"""
from __future__ import annotations

import ctypes
try:  # Windows-only types; elsewhere the spawn verdict degrades to 'unknown'.
    from ctypes import wintypes
except (ImportError, ValueError):  # pragma: no cover - non-Windows hosts
    wintypes = None
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import tempfile
import threading
import time


__all__ = [
    'AIRIdentityError',
    'DEFAULT_APP_ID',
    'IdentityReport',
    'SpawnVerdict',
    'avatar_id_from_ticket',
    'client_dir_for',
    'current_app_id',
    'license_state',
    'prepare_identity',
    'process_verdict',
    'restore_bundle',
]

# The shipped AIR application id. Isolated accounts get DEFAULT_APP_ID + '.' +
# avatar id, which is the folder AIR creates under %APPDATA%.
DEFAULT_APP_ID = 'com.sulake.habboair'
MANIFEST_DIR = 'META-INF/AIR'
LIVE_MANIFEST = 'application.xml'
PRISTINE_NAME = 'application.original.xml'
LOCK_NAME = 'application.xml.lock'
LICENSE_NAME = 'license.txt'
PARKED_LICENSE_NAME = 'license.appbound.txt'

# AIR refuses a rewritten id it cannot validate and exits silently with code 5,
# so the launch must be watched for a while before we trust it.
VERIFICATION_TIMEOUT_MS = 2500
PRE_LAUNCH_SETTLE = 1.0
LOCK_STALE_SECONDS = 120.0
LOCK_WAIT_SECONDS = 10.0
LOCK_POLL_SECONDS = 0.05
AVATAR_ID_MAX = 64

# Reads the application id the manifest currently declares.
_ID_TAG = re.compile(r'<id>([^<]*)</id>', re.IGNORECASE)
_FORBIDDEN_ID_CHARS = re.compile(r'[^A-Za-z0-9._-]')

_PROCESS_LOCK = threading.Lock()


class AIRIdentityError(Exception):
    """Raised only when the bundle's manifest cannot be read or written."""


@dataclass(frozen=True)
class IdentityReport:
    """Outcome of one ``prepare_identity`` call. Never carries the ticket."""
    ok: bool
    app_id: str | None
    changed: bool
    parked_license: bool
    message: str


@dataclass(frozen=True)
class SpawnVerdict:
    """Whether the spawned client survived long enough to prove acceptance.

    ``state`` is ``'alive'``, ``'exited'`` or ``'unknown'`` (no usable handle,
    a non-Windows host, or a missing pid).
    """
    state: str
    code: int | None = None

    @property
    def refused(self) -> bool:
        return self.state == 'exited'


# ---------------------------------------------------------------- paths

def client_dir_for(executable) -> Path:
    """The AIR install directory that owns an executable."""
    if not isinstance(executable, (Path, str)):
        raise ValueError('Expected a path to a local Habbo.exe')
    return Path(executable).expanduser().parent


def air_dir(client_dir) -> Path:
    return client_dir.joinpath(MANIFEST_DIR)


def live_manifest(client_dir) -> Path:
    return air_dir(client_dir) / LIVE_MANIFEST


def pristine_manifest(client_dir) -> Path:
    return air_dir(client_dir) / PRISTINE_NAME


def license_path(client_dir) -> Path:
    return air_dir(client_dir) / LICENSE_NAME


def parked_license_path(client_dir) -> Path:
    return air_dir(client_dir) / PARKED_LICENSE_NAME


def lock_path(client_dir) -> Path:
    return air_dir(client_dir) / LOCK_NAME


# ---------------------------------------------------------------- manifest text

def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding='utf-8')
    except OSError:
        return None


def _atomic_write(path: Path, text: str) -> None:
    """Write beside the target and replace it in one step.

    AIR reads the manifest the moment ``Habbo.exe`` starts, so a half-written
    descriptor is a failed launch, not a recoverable warning.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        'w', encoding='utf-8', dir=str(path.parent),
        prefix=path.name + '.', suffix='.tmp', delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def _replace_first_element(xml: str, tag: str, value: str) -> str:
    """Replace the text of the first ``<tag>…</tag>`` only.

    Deliberately not an XML round-trip: rewriting the document through an XML
    parser reformats every byte of the manifest, which makes the pristine
    backup impossible to compare and hides the real change.
    """
    open_tag = '<' + tag + '>'
    close_tag = '</' + tag + '>'
    start = xml.find(open_tag)
    if start < 0:
        return xml
    content_start = start + len(open_tag)
    relative_end = xml[content_start:].find(close_tag)
    if relative_end < 0:
        return xml
    return (xml[:content_start] + value
            + xml[content_start + relative_end:])


def current_app_id(client_dir) -> str | None:
    """The application id the bundle currently declares, if any."""
    xml = _read_text(live_manifest(client_dir))
    if xml is None:
        return None
    match = _ID_TAG.search(xml)
    return match.group(1).strip() if match else None


def ensure_pristine_backup(client_dir) -> bool:
    """Snapshot the shipped manifest before anything rewrites it.

    Returns ``True`` when a backup was created. A manifest already rewritten by
    an earlier isolated launch is normalised back to the default id first, or
    every later account would inherit the avatar id of whoever launched first.
    """
    live = live_manifest(client_dir)
    backup = pristine_manifest(client_dir)
    xml = _read_text(live)
    if xml is None:
        raise AIRIdentityError(f'{live} is missing or unreadable')
    if backup.is_file():
        return False
    _atomic_write(backup, _replace_first_element(xml, 'id', DEFAULT_APP_ID))
    return True


def restore_manifest(client_dir) -> bool:
    """Copy the pristine manifest back, byte for byte."""
    live = live_manifest(client_dir)
    backup = pristine_manifest(client_dir)
    if not backup.is_file():
        return False
    try:
        live.write_bytes(backup.read_bytes())
    except OSError as exc:
        raise AIRIdentityError(f'{type(exc).__name__}: {exc}') from exc
    return True


# ---------------------------------------------------------------- license

def license_state(client_dir) -> str:
    """``dev``, ``app``, ``missing`` or ``parked``.

    A DevID license is keyed to the developer, so the application id may be
    rewritten freely. An opaque ``LIC…`` license is bound to one specific id and
    must be parked before the rewrite, or the isolation skipped.
    """
    source = license_path(client_dir)
    if not source.is_file():
        return 'parked' if parked_license_path(client_dir).is_file() else 'missing'
    text = _read_text(source)
    if text is None:
        # Unreadable or binary: assume it binds us to an id rather than
        # silently allowing a rewrite we cannot validate.
        return 'app'
    stripped = text.lstrip()
    if stripped.startswith('DevID='):
        return 'dev'
    if stripped.startswith('LIC'):
        return 'app'
    return 'unknown'


def license_allows_rewrite(client_dir) -> bool:
    return license_state(client_dir) in ('dev', 'missing', 'parked')


def park_license(client_dir) -> bool:
    """Move an app-bound license aside; the parked copy is never overwritten."""
    source = license_path(client_dir)
    parked = parked_license_path(client_dir)
    if not source.is_file() or parked.is_file():
        return False
    try:
        source.rename(parked)
    except OSError:
        return False
    return True


def unpark_license(client_dir) -> bool:
    """Restore a previously parked license."""
    source = license_path(client_dir)
    parked = parked_license_path(client_dir)
    if not parked.is_file():
        return False
    try:
        parked.rename(source)
    except OSError:
        return False
    return True


# ---------------------------------------------------------------- ticket id

def _stable_id(seed: str) -> str:
    """Deterministic fallback id, so one account keeps one identity.

    HabboLauncher falls back to a fresh GUID per launch, which gives an account
    a different machine id every time it logs in. Hashing the ticket keeps the
    identity stable while still separating two accounts that share no digits.
    """
    return hashlib.sha256(seed.encode('utf-8')).hexdigest()[:16]


def _sanitise(value: str) -> str:
    return _FORBIDDEN_ID_CHARS.sub('', str(value or ''))[:AVATAR_ID_MAX]


def avatar_id_from_ticket(ticket: str | None, fallback_seed: str | None = '') -> str:
    """Trailing digits of the SSO ticket: ``…-92779355.V4`` → ``92779355``.

    Greedy, like the reference implementation: the LAST hyphen followed by a run
    of digits wins, so the ``.V4`` version suffix is ignored. Tickets with no
    digits fall back to ``fallback_seed`` (normally the saved account id) and
    finally to the ticket itself, so the result is stable per account.
    """
    text = ticket if isinstance(ticket, str) else ''
    found = None
    for index, char in enumerate(text):
        if char != '-':
            continue
        rest = text[index + 1:]
        end = 0
        while end < len(rest) and rest[end].isdigit():
            end += 1
        if end:
            found = rest[:end]
    seed = fallback_seed if isinstance(fallback_seed, str) and fallback_seed.strip() else text
    return _sanitise(found or _stable_id(seed))


# ---------------------------------------------------------------- locking

def _is_stale(path: Path) -> bool:
    try:
        age = time.time() - path.stat().st_mtime
    except OSError:
        return True
    return age > LOCK_STALE_SECONDS


class _DirectoryLock:
    """Serialise manifest rewrites across processes.

    The manifest is one shared file, so two Companion instances launching
    different accounts must not interleave restore-then-rewrite. A lock left
    behind by a killed launch is reclaimed once it is stale.
    """

    def __init__(self, path: Path) -> None:
        self._path = path
        self._acquired = False

    def __enter__(self) -> _DirectoryLock:
        _PROCESS_LOCK.acquire()
        try:
            deadline = time.monotonic() + LOCK_WAIT_SECONDS
            while True:
                try:
                    self._path.parent.mkdir(parents=True, exist_ok=True)
                    handle = os.open(
                        str(self._path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
                except FileExistsError:
                    if _is_stale(self._path):
                        try:
                            self._path.unlink()
                        except OSError:
                            pass
                        continue
                    if time.monotonic() > deadline:
                        break
                    time.sleep(LOCK_POLL_SECONDS)
                    continue
                else:
                    os.close(handle)
                    self._acquired = True
                    break
        except BaseException:
            _PROCESS_LOCK.release()
            raise
        return self

    def __exit__(self, *exc) -> bool:
        if self._acquired:
            try:
                self._path.unlink()
            except OSError:
                pass
            self._acquired = False
        _PROCESS_LOCK.release()
        return False


# ---------------------------------------------------------------- public flow

def prepare_identity(executable, ticket: str | None, fallback_seed: str = '',
                     *, license_fallback: bool = True,
                     settle: float = PRE_LAUNCH_SETTLE) -> IdentityReport:
    """Point one client install at one account before it is launched.

    Restores the pristine manifest, parks an app-bound license when allowed, then
    rewrites the application id for this account. Never raises and never fatal:
    the worst case is that the account keeps the shared machine id.
    """
    try:
        client_dir = client_dir_for(executable)
    except (TypeError, ValueError) as exc:
        return IdentityReport(False, None, False, False, str(exc)[:120])
    if not client_dir.is_dir():
        return IdentityReport(
            False, None, False, False,
            f'{client_dir} is not a client directory; accounts share one machine id.')
    live = live_manifest(client_dir)
    if not live.is_file():
        return IdentityReport(
            False, None, False, False,
            'No META-INF/AIR/application.xml; accounts share one machine id.')

    with _DirectoryLock(lock_path(client_dir)):
        parked = False
        try:
            ensure_pristine_backup(client_dir)
        except (AIRIdentityError, OSError) as exc:
            return IdentityReport(
                False, None, False, False,
                f'Cannot snapshot the AIR manifest ({type(exc).__name__}); '
                'accounts share one machine id.')
        # Always start from the shipped manifest, so a stale avatar id from an
        # earlier launch can never leak into this account.
        try:
            restore_manifest(client_dir)
        except (AIRIdentityError, OSError) as exc:
            return IdentityReport(
                False, None, False, parked,
                f'Cannot restore the AIR manifest ({type(exc).__name__}); '
                'accounts share one machine id.')

        state = license_state(client_dir)
        if state == 'app':
            if not license_fallback:
                return IdentityReport(
                    False, None, False, False,
                    'App-bound AIR license; enable the license fallback to give '
                    'this account its own machine id.')
            parked = park_license(client_dir)
            if not parked:
                return IdentityReport(
                    False, None, False, False,
                    'Could not park the app-bound AIR license; accounts share '
                    'one machine id.')

        avatar = avatar_id_from_ticket(ticket, fallback_seed)
        app_id = DEFAULT_APP_ID + '.' + avatar
        try:
            xml = _read_text(live)
            if xml is None:
                raise AIRIdentityError('manifest unreadable')
            patched = _replace_first_element(xml, 'id', app_id)
            _atomic_write(live, _replace_first_element(patched, 'title', 'Habbo'))
        except (AIRIdentityError, OSError) as exc:
            restore_manifest(client_dir)
            return IdentityReport(
                False, None, False, parked,
                f'Could not rewrite the AIR manifest ({type(exc).__name__}); '
                'accounts share one machine id.')

        if settle > 0:
            # AIR reads the manifest and the SWF at startup and races the writes
            # above if the runtime is spawned immediately.
            time.sleep(settle)
        return IdentityReport(
            True, app_id, True, parked, f'Machine id isolated as {app_id}')


def restore_bundle(executable, *, restore_license: bool = False) -> tuple[bool, bool]:
    """Undo isolation: pristine manifest back, parked license restored.

    Returns ``(manifest_restored, license_restored)`` and never raises, because
    it runs after a launch and a failure there is only worth a status line.
    """
    try:
        client_dir = client_dir_for(executable)
    except (TypeError, ValueError):
        return False, False
    if not client_dir.is_dir():
        return False, False
    # Nothing to undo, so do not create a lock file for it.
    if not pristine_manifest(client_dir).is_file() and not (
            restore_license and parked_license_path(client_dir).is_file()):
        return False, False
    with _DirectoryLock(lock_path(client_dir)):
        restored = False
        try:
            restored = restore_manifest(client_dir)
        except (AIRIdentityError, OSError):
            restored = False
        unparked = unpark_license(client_dir) if restore_license else False
        return restored, unparked


# ---------------------------------------------------------------- spawn verdict

_WAIT_OBJECT_0 = 0
_SYNCHRONIZE = 0x0010_0000


def process_verdict(pid, timeout_ms: int = VERIFICATION_TIMEOUT_MS) -> SpawnVerdict:
    """Did the client accept the patched identity, or exit immediately?

    AIR exits with code 5 and no window when it refuses a bundle it considers
    modified, so a process already gone seconds after spawn means the isolated
    identity was rejected. Anything uncertain is ``unknown`` and reported as
    such rather than guessed at.
    """
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return SpawnVerdict('unknown')
    if os.name != 'nt' or wintypes is None or not hasattr(ctypes, 'windll'):
        return SpawnVerdict('unknown')
    try:
        kernel32 = ctypes.windll.kernel32
    except (AttributeError, OSError):
        return SpawnVerdict('unknown')
    try:
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.GetExitCodeProcess.restype = wintypes.DWORD
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE,
                                                ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel32.OpenProcess(_SYNCHRONIZE, False, int(pid))
        if not handle:
            return SpawnVerdict('unknown')
        try:
            waited = kernel32.WaitForSingleObject(handle, int(timeout_ms))
            if waited != _WAIT_OBJECT_0:
                return SpawnVerdict('alive')
            # Read the exit code while the handle is still open.
            code = None
            try:
                result = wintypes.DWORD()
                if kernel32.GetExitCodeProcess(handle, ctypes.byref(result)):
                    code = int(result.value)
            except (OSError, AttributeError, ValueError):
                code = None
            return SpawnVerdict('exited', code)
        finally:
            kernel32.CloseHandle(handle)
    except (OSError, AttributeError, ValueError):
        return SpawnVerdict('unknown')
