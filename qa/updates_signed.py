"""Exercise the real signed package, without running it or modifying the user's installation."""
from contextlib import contextmanager
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diagnostics
import library_upgrade
import release_feed as feed
import updater
import vault
import win_signing


class Body:
    status = 200

    def __init__(self, stream, size):
        self.reader = stream
        self.headers = {'Content-Length': str(size)}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.reader.close()

    def read1(self, size):
        return self.reader.read1(size)


def open_local(staged):
    raw = (staged / feed.MANIFEST).read_bytes()
    release = feed.parse_manifest(raw, diagnostics.VERSION)
    ver = release['version']
    asset = staged / release['asset']
    api = dict(tag_name='v' + ver, prerelease=False, draft=False, assets=[
        dict(name=name, browser_download_url=feed.asset_url(ver, name), state='uploaded',
             size=n, digest='sha256:' + sha)
        for name, n, sha in [(feed.MANIFEST, len(raw), hashlib.sha256(raw).hexdigest()),
                             (asset.name, release['size'], release['sha256'])]])
    response = feed.canonical(api)

    def open_stream(url, *_args, **_kwargs):
        if url == feed.API:
            return Body(io.BytesIO(response), len(response))
        if url == feed.asset_url(ver, feed.MANIFEST):
            return Body(io.BytesIO(raw), len(raw))
        if url == feed.asset_url(ver, asset.name):
            return Body(asset.open('rb'), release['size'])
        raise AssertionError('Unexpected network request')
    return open_stream


@contextmanager
def offline(staged, install_dir):
    # Emulate only the network, install location and a lower client version.
    # File I/O, signature checks, Windows dependency detection and database checks stay real.
    local = open_local(staged)
    with patch.object(feed, 'open_stream', side_effect=local), \
            patch.object(diagnostics, 'VERSION', '2.6.0'), \
            patch.object(updater, 'target_folder', return_value=install_dir):
        yield


def rejected(fn, message):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError(message)


def run(staged):
    raw = (staged / feed.MANIFEST).read_bytes()
    entry = feed.parse_manifest(raw, diagnostics.VERSION)
    source = staged / entry['asset']
    with win_signing.read_lock(source):
        updater.verify_package(source, entry)
    rejected(lambda: win_signing.verify_executable(source, '2.6.0'), 'accepted wrong PE version')
    for field in ('notes', 'channel', 'sha256', 'version'):
        doc = json.loads(raw)
        doc['release'][field] = 'changed'
        rejected(lambda: feed.parse_manifest(feed.canonical(doc), diagnostics.VERSION), 'accepted changed field')
    doc = json.loads(raw)
    doc['signature'] = 'AAAA' + doc['signature'][4:]
    rejected(lambda: feed.parse_manifest(feed.canonical(doc), diagnostics.VERSION), 'accepted wrong signature')
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        lib = vault.Library(vault.create(root))
        try:
            events = []
            u = updater.Updater(root, lambda title, x, total: events.append((x, total)))
            with offline(staged, root):
                result = u.run('checkUpdate', lib)
                assert result['kind'] == 'compatible' and result['latest'] == entry['version']
                assert u.run('downloadUpdate', lib)['verified']
                assert (entry['size'], entry['size']) in events
                previous = u.path
                assert u.run('checkUpdate', lib)['verified'] and previous == u.path
                ticket = u.run('installUpdate', lib)
                assert len(list((lib.root / library_upgrade.BACKUPS).glob('*.sqlite3'))) == 1
                with patch.object(updater.subprocess, 'Popen') as launch:
                    updater.launch(ticket)
                    launch.assert_called_once()
                    assert launch.call_args.kwargs['shell'] is False
                with u.path.open('r+b') as f:
                    f.seek(100000)
                    byte = f.read(1)
                    f.seek(100000)
                    f.write(bytes([byte[0] ^ 1]))
                rejected(lambda: win_signing.verify_executable(u.path, entry['version']), 'accepted PE tampering')
                with patch.object(updater.subprocess, 'Popen') as launch:
                    rejected(lambda: updater.launch(ticket), 'accepted changed file at launch')
                    launch.assert_not_called()
                assert not u.run('checkUpdate', lib).get('verified') and u.path is None
                u.discard()
                assert not list(u.cache.iterdir())
        finally:
            lib.close()
    print('PASS real signatures, manifest, version, full download, snapshot, launch checks and tamper rejection')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
