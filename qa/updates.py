"""Offline regression suite for update decisions, download failures and SQLite transitions."""
import hashlib
import io
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib import error, request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import library_upgrade as migration
import release_feed as feed
import updater as up
import vault
import win_signing

SAMPLE = b'plain file used only by tests'
VER = '2.7.1'


def release():
    return dict(schema=1, product='LiChuan', version=VER, channel='stable', os='windows', arch='x64',
                asset=feed.file_name(VER), size=len(SAMPLE), installedSize=200, minBuild=14393,
                minNet=528040, minWebView=1, sha256=hashlib.sha256(SAMPLE).hexdigest(), notes=['修复已知问题。'],
                database=dict(formats=[vault.FORMAT], readFrom=0, readTo=1, target=1))


def fixture():
    return dict(version='2.7.0', os='windows', major=10, build=22000, arch='x64',
                channel='stable', net=528040, web=120)


class Response(io.BytesIO):
    status = 200

    def __init__(self, content, size=None):
        super().__init__(content)
        self.headers = {} if size is None else {'Content-Length': str(size)}


class TestFeed(unittest.TestCase):
    def setUp(self):
        self.stop = threading.Event()

    def test_version_order(self):
        for target, kind in [('2.7.0', 'current'), ('2.6.99', 'current'), ('2.7.1', 'patch'),
                             ('2.10.0', 'compatible'), ('3.0.0', 'major')]:
            self.assertEqual(feed.change('2.7.0', target), kind)

    def test_invalid_version(self):
        for s in ['2', '2.5.0.0', '3.0.0-rc1', '3.0.0\n', '2/1/0', '01.1.0', '65536.0.0', None, True]:
            with self.assertRaises(ValueError):
                feed.version(s)

    def test_stable_only_and_bad_response(self):
        for obj in [dict(prerelease=True), dict(draft=True), dict(tag_name='v2.8.0-beta'), dict(assets={})]:
            doc = dict(tag_name='v2.8.0', assets=[], prerelease=False, draft=False)
            doc.update(obj)
            with patch.object(feed, 'transfer', return_value=feed.canonical(doc)), self.assertRaises(ValueError):
                feed.discover(self.stop)
        for raw in [b'{}{}', b'[1]', b'{"tag_name":1,"tag_name":2}', b'{"a":NaN}']:
            with self.assertRaises(ValueError):
                feed.json_object(raw)

    def test_rate_limit_and_fallback(self):
        with patch.object(feed, 'transfer', side_effect=error.HTTPError(feed.API, 403, 'rate', {}, None)), \
                patch.object(feed, 'open_stream', side_effect=feed.LatestTag('2.7.0')) as op:
            self.assertEqual(feed.read_release(self.stop, '2.7.0'), ('2.7.0', None))
            op.assert_called_once_with(feed.SITE + '/latest', 12, head=True)

    def test_invalid_redirects(self):
        redirect = feed.OnlyGitHub()
        req = request.Request(feed.asset_url(VER, feed.MANIFEST))
        for url in ['http://github.com/', 'https://example.com/', 'https://github.com@invalid.test/',
                    'file://localhost/t', 'https://release-assets.githubusercontent.com:8080/',
                    'https://github.com/another/repo', 'https://release-assets.githubusercontent.com.attacker.test/']:
            with self.assertRaises(ValueError):
                redirect.redirect_request(req, None, 302, 'redirect', {}, url)
        url = 'https://release-assets.githubusercontent.com/asset'
        self.assertEqual(redirect.redirect_request(req, None, 302, 'r', {}, url).full_url, url)

    def test_release_api_envelope(self):
        r = release()
        body = b'Example manifest bytes'
        items = [dict(name=name, browser_download_url=feed.asset_url(VER, name), state='uploaded',
                      size=len(raw), digest='sha256:' + hashlib.sha256(raw).hexdigest())
                 for name, raw in [(feed.MANIFEST, body), (r['asset'], SAMPLE)]]
        with patch.object(feed, 'discover', return_value=(VER, items)), \
                patch.object(feed, 'transfer', return_value=body), patch.object(feed, 'parse_manifest', return_value=r):
            self.assertEqual(feed.read_release(self.stop, '2.7.0')[1], r)
            items[1]['digest'] = 'sha256:' + '0' * 64
            with self.assertRaises(ValueError):
                feed.read_release(self.stop, '2.7.0')
            items.pop()
            with self.assertRaises(ValueError):
                feed.read_release(self.stop, '2.7.0')

    def test_reject_wrong_asset_and_duplicates(self):
        fake = dict(name=feed.MANIFEST, size=100, browser_download_url='https://example.com/file', state='uploaded')
        for items in [[fake], [fake, fake], [], None]:
            if items is None:
                self.assertIsNone(feed.asset(items, VER, feed.MANIFEST))
            else:
                with self.assertRaises(ValueError):
                    feed.asset(items, VER, feed.MANIFEST)

    def test_invalid_manifest_metadata(self):
        def read(entry):
            data = feed.canonical(dict(release=entry, certificate='none', signature='none'))
            return feed.parse_manifest(data, VER)
        with patch.object(feed, 'check_manifest'):
            self.assertEqual(read(release()), release())
            for k, val in [('asset', 'file.exe'), ('arch', 'arm64'), ('channel', 'beta'), ('os', 'any'),
                           ('version', '2.7.2'), ('schema', True), ('sha256', 'a' * 32), ('notes', []),
                           ('size', feed.MAX_SIZE+1), ('size', True), ('database', {}), ('command', 'x')]:
                with self.subTest(field=k), self.assertRaises(ValueError):
                    read(dict(release(), **{k: val}))

    def test_unpinned_signer_denied(self):
        with self.assertRaises(ValueError):
            win_signing.check_manifest(b'data', 'dGVzdA==', 'ZGF0YQ==')
        with self.assertRaises(ValueError):
            feed.parse_manifest(b'{}', VER)

    def test_response_bounds_and_cancel(self):
        for response in [Response(SAMPLE * 2), Response(SAMPLE, len(SAMPLE)-1), Response(SAMPLE[:3], len(SAMPLE))]:
            with patch.object(feed, 'open_stream', return_value=response), self.assertRaises(ValueError):
                feed.transfer(feed.API, self.stop, len(SAMPLE), stream=io.BytesIO())
        self.stop.set()
        with patch.object(feed, 'open_stream') as network, self.assertRaises(feed.Cancelled):
            feed.transfer(feed.API, self.stop, 100)
        network.assert_not_called()

    def test_timeout_and_network_errors(self):
        for failure in (TimeoutError(), error.URLError('offline'), error.HTTPError(feed.API, 404, 'x', {}, None)):
            with self.assertRaises(ValueError):
                feed.network(lambda: (_ for _ in ()).throw(failure))

    def test_environment_mismatch(self):
        up.compatible(fixture(), release())
        for field, value in [('os', 'linux'), ('arch', 'arm64'), ('major', 6), ('build', 14000),
                             ('channel', 'beta'), ('net', 527000), ('web', 0)]:
            with self.assertRaises(ValueError):
                up.compatible(dict(fixture(), **{field: value}), release())


class TestUpdate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.u = up.Updater(self.root, lambda *x: None)
        self.u.release = release()

    def test_denied_and_low_space(self):
        with patch.object(up.tempfile, 'NamedTemporaryFile', side_effect=PermissionError()), self.assertRaises(ValueError):
            up.require_space([(self.root, 0, '测试')])
        free = shutil.disk_usage(self.root)._replace(free=150)
        with patch.object(up.shutil, 'disk_usage', return_value=free), self.assertRaises(ValueError):
            up.require_space([(self.root, 100, '1'), (self.root, 100, '2')])

    def test_downgrade_blocked(self):
        with patch.object(up, 'system', return_value=fixture()), self.assertRaises(ValueError):
            up.preflight(dict(release(), version='2.6.1'), self.root, None)

    def test_cancel_mid_download(self):
        class StopResponse(Response):
            def read1(response, limit):
                self.u.stop.set()
                return super(StopResponse, response).read1(limit)
        with patch.object(up, 'preflight'), patch.object(feed, 'open_stream', return_value=StopResponse(SAMPLE)), \
                self.assertRaises(feed.Cancelled):
            self.u.download(None)
        self.assertEqual(list(self.u.cache.iterdir()), [])

    def test_bad_digest_cleaned(self):
        with patch.object(up, 'preflight'), patch.object(feed, 'open_stream', return_value=Response(b'x'*len(SAMPLE))), \
                self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.u.download(None)
        self.assertIsNone(self.u.path)
        self.assertEqual(list(self.u.cache.iterdir()), [])

    def test_unverified_setup_refused(self):
        with patch.object(up, 'preflight'), patch.object(feed, 'open_stream', return_value=Response(SAMPLE)), \
                self.assertRaises(ValueError):
            self.u.download(None)
        self.assertEqual(list(self.u.cache.iterdir()), [])

    def test_revalidation_before_launch(self):
        path = self.root / release()['asset']
        path.write_bytes(b'?' * len(SAMPLE))
        with patch.object(up.subprocess, 'Popen') as run:
            with self.assertRaises(ValueError):
                up.launch((path, release()))
            run.assert_not_called()

    def test_exclusive_updates(self):
        with self.u.gate, self.assertRaises(ValueError):
            self.u.run('downloadUpdate', None)
        with self.assertRaises(ValueError):
            self.u.run('installUpdate', None)

    def test_no_install_before_check(self):
        self.u.discard()
        with self.assertRaises(ValueError):
            self.u.run('downloadUpdate', None)
        with self.assertRaises(ValueError):
            self.u.run('installUpdate', None)

    def test_cache_retains_unrelated_files(self):
        self.u.cache.mkdir()
        folder = self.u.cache / 'lc-update-99999999'
        folder.mkdir()
        unrelated = folder / 'personal.txt'
        unrelated.write_text('keep')
        p = folder / release()['asset']
        p.write_bytes(SAMPLE)
        for target in (p, folder):
            os.utime(target, (1, 1))
        up.cleanup(self.u.cache)
        self.assertFalse(p.exists())
        self.assertTrue(unrelated.exists())


class TestMigration(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = vault.create(Path(tmp.name))
        self.db = vault.connect(self.root / vault.DB)
        self.addCleanup(self.db.close)
        self.db.execute('DROP INDEX by_linked_work')
        self.db.execute('PRAGMA user_version=0')

    def test_snapshot_and_idempotence(self):
        path = migration.upgrade(self.db, self.root)
        self.assertTrue(path.is_file())
        self.assertEqual(migration.revision(self.db), migration.CURRENT)
        self.assertIsNone(migration.upgrade(self.db, self.root))
        copy_db = sqlite3.connect(str(path))
        try:
            self.assertEqual(migration.revision(copy_db), 0)
            migration.check_db(copy_db)
        finally:
            copy_db.close()
        self.assertEqual(list(path.parent.iterdir()), [path])

    def test_schema_rollback(self):
        def fail(db):
            db.execute('CREATE INDEX unwanted ON snaps(object)')
            db.execute('PRAGMA user_version=1')
            raise sqlite3.DatabaseError('simulated interruption')
        with patch.object(migration, 'install_indexes', side_effect=fail), self.assertRaises(sqlite3.DatabaseError):
            migration.upgrade(self.db, self.root)
        self.assertEqual(migration.revision(self.db), 0)
        self.assertIsNone(self.db.execute("SELECT 1 FROM sqlite_master WHERE name='unwanted'").fetchone())

    def test_backup_failure_blocks_writes(self):
        with patch.object(migration, 'snapshot', side_effect=OSError()), self.assertRaises(OSError):
            migration.upgrade(self.db, self.root)
        self.assertEqual(migration.revision(self.db), 0)

    def test_future_schema_refused_before_migration(self):
        self.db.execute('PRAGMA user_version=500')
        with self.assertRaises(ValueError):
            vault.Library(self.root)
        self.assertEqual(self.db.execute('PRAGMA user_version').fetchone()[0], 500)
        self.assertFalse((self.root / migration.BACKUPS).exists())

    def test_library_policy(self):
        lib = vault.Library(self.root)
        try:
            self.assertEqual(migration.compatible(lib, release()['database'], integrity=True)['revision'], migration.CURRENT)
            for override in (dict(formats=['other']), dict(readFrom=10), dict(readTo=0)):
                with self.assertRaises(ValueError):
                    migration.compatible(lib, dict(release()['database'], **override))
            lib.unresolved = True
            with self.assertRaises(ValueError):
                migration.compatible(lib, release()['database'])
        finally:
            lib.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
