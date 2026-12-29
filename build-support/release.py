"""Build a stable GitHub Release pair from a signed setup and its signed payload."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diagnostics
import fileops
import library_upgrade
import media_groups
import release_feed as feed
import vault
import win_signing as signing


def sign(data):
    # Open only the pinned current-user certificate. The private key never leaves Windows.
    import clr
    system = signing.dotnet()
    clr.AddReference('System.Core')
    crypto = system.Security.Cryptography
    x509 = crypto.X509Certificates
    store = x509.X509Store(x509.StoreName.My, x509.StoreLocation.CurrentUser)
    store.Open(x509.OpenFlags.OpenExistingOnly | x509.OpenFlags.ReadOnly)
    try:
        for cert in store.Certificates:
            if hashlib.sha256(bytes(cert.RawData)).hexdigest() != signing.PIN:
                continue
            signing.validate_publisher(cert)
            key = x509.RSACertificateExtensions.GetRSAPrivateKey(cert)
            if key is None:
                break
            try:
                signed = key.SignData(system.Array[system.Byte](data), crypto.HashAlgorithmName.SHA256,
                                      crypto.RSASignaturePadding.Pkcs1)
                return bytes(cert.RawData), bytes(signed)
            finally:
                key.Dispose()
    finally:
        store.Close()
    raise RuntimeError('Pinned signing key missing from CurrentUser/My.')


def digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        while block := stream.read(1024 * 1024):
            value.update(block)
    return value.hexdigest()


def build(root, target, notes):
    ver = diagnostics.VERSION
    payload = root / 'dist' / '立传'
    source = root / ('立传_' + ver + '_x64-setup.exe')
    signing.verify_executable(payload / '立传.exe', ver, setup=False)
    target.mkdir(parents=True, exist_ok=True)
    installer, manifest = target / feed.file_name(ver), target / feed.MANIFEST
    if installer.exists() or manifest.exists():
        raise FileExistsError('Use an empty release staging directory.')
    with signing.read_lock(source):
        signing.verify_executable(source, ver)
        shutil.copyfile(source, installer)
        sha = digest(source)
    with signing.read_lock(installer):
        if digest(installer) != sha:
            raise ValueError('Installer copy differs from input.')
        signing.verify_executable(installer, ver)
        entry = dict(schema=1, product='LiChuan', version=ver, channel=feed.CHANNEL,
                     os='windows', arch='x64', asset=installer.name, size=installer.stat().st_size,
                     sha256=sha, installedSize=sum(p.stat().st_size for p in payload.rglob('*') if p.is_file()),
                     minBuild=14393, minNet=528040, minWebView=1,
                     database=dict(formats=[vault.FORMAT, fileops.CUSTOM_FORMAT, media_groups.FORMAT],
                                   readFrom=0, readTo=library_upgrade.CURRENT, target=library_upgrade.CURRENT),
                     notes=[line.strip() for line in notes.read_text('utf-8-sig').splitlines() if line.strip()])
        der, signed = sign(feed.canonical(entry))
        output = {'release': entry, 'signature': base64.b64encode(signed).decode('ascii'),
                  'certificate': base64.b64encode(der).decode('ascii')}
        data = (json.dumps(output, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        if feed.parse_manifest(data, ver) != entry:
            raise RuntimeError('Failed to verify signed manifest.')
        manifest.write_bytes(data)
        print('Verified signed release', ver, 'SHA-256', sha)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    verify = commands.add_parser('verify')
    verify.add_argument('path', type=Path)
    verify.add_argument('version')
    verify.add_argument('kind', choices=['app', 'setup'])
    pair = commands.add_parser('stage')
    for name in ('root', 'target', 'notes'):
        pair.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.command == 'verify':
        signing.verify_executable(args.path.resolve(), args.version, setup=args.kind == 'setup')
    else:
        build(args.root.resolve(), args.target.resolve(), args.notes.resolve())
