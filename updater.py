"""Manual, stable-channel updates. All paths, URLs, commands and checks are native-side."""
import ctypes
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import winreg

import diagnostics
import library_upgrade as db_upgrade
import release_feed as feed
from win_signing import read_lock, require, verify_executable

MIB = 1024 ** 2
APP_KEY = r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\LiChuan.0D76970D-301B-4D9A-BA98-287F80896EFA_is1'
NET_KEY = r'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full'
WEB_KEY = r'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}'
CACHE_PREFIX = 'lc-update-'


def reg(key, field, *, user=False):
    base = winreg.HKEY_CURRENT_USER if user else winreg.HKEY_LOCAL_MACHINE
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            with winreg.OpenKey(base, key, 0, winreg.KEY_READ | view) as opened:
                value = winreg.QueryValueEx(opened, field)[0]
                if value:
                    return value
        except OSError:
            pass
    return None


def system():
    data = (ctypes.c_ushort * 32)()
    ctypes.windll.kernel32.GetNativeSystemInfo(ctypes.byref(data))
    arch = {9: 'x64', 12: 'arm64', 0: 'x86'}.get(data[0], 'unknown')
    windows = sys.getwindowsversion()
    build = windows.build
    net = reg(NET_KEY, 'Release')
    web = 0
    for user in (False, True):
        pv = str(reg(WEB_KEY, 'pv', user=user))
        if re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,7}){1,3}', pv):
            web = max(web, int(pv.split('.')[0]))
    return dict(version=diagnostics.VERSION, os='windows', major=windows.major, arch=arch,
                channel=feed.CHANNEL, build=build, net=net if type(net) is int else 0, web=web)


def target_folder():
    value = reg(APP_KEY, 'InstallLocation', user=True)
    if isinstance(value, str) and value.strip() and Path(value).is_absolute() and Path(value).is_dir():
        return Path(value).resolve()
    return Path(os.environ['LOCALAPPDATA']).resolve() / 'Programs' / '立传'


def compatible(env, release):
    require(env['os'] == release['os'] and env['major'] >= 10 and env['build'] >= release['minBuild'],
            f"此更新需要 Windows 10 内部版本 {release['minBuild']} 或更高版本。")
    require(env['arch'] == release['arch'] == 'x64', '此安装包只支持 x64 架构。')
    require(env['channel'] == release['channel'] == feed.CHANNEL, '更新渠道不匹配。')
    require(env['net'] >= release['minNet'], '请先安装或修复新版所需的 .NET Framework。')
    require(env['web'] >= release['minWebView'], '请先安装或修复新版所需的 Microsoft Edge WebView2。')


def require_space(dirs):
    """Coalesce requirements that share a volume, including the download and TEMP."""
    totals = {}
    for path, amount, label in dirs:
        path = path.resolve()
        while not path.exists() and path.parent != path:
            path = path.parent
        require(path.is_dir(), label + '不可用，请检查目录。')
        try:
            # Probe creation and deletion with a brand-new uniquely named file.
            with tempfile.NamedTemporaryFile(prefix='.lichuan-probe-', dir=path):
                pass
        except OSError:
            raise ValueError(label + '不可写，请检查文件夹权限。') from None
        key = os.stat(path).st_dev
        parent, total, labels = totals.get(key, (path, 0, []))
        totals[key] = (parent, total + amount, labels + [label])
    for path, amount, labels in totals.values():
        if shutil.disk_usage(path).free < amount:
            raise ValueError('、'.join(labels) + '所在磁盘空间不足，请至少留出 ' +
                             str((amount + MIB - 1) // MIB) + ' MB。')


def preflight(release, cache, lib, *, downloaded=False):
    env = system()
    require(feed.change(env['version'], release['version']) != 'current', '仅支持安装比当前版本新的发行包。')
    compatible(env, release)
    db = db_upgrade.compatible(lib, release['database'], integrity=downloaded)
    target = target_folder()
    dirs = [(cache, 0 if downloaded else release['size'], '下载目录'),
            (target, release['installedSize'] + 64 * MIB, '安装目录'),
            (Path(tempfile.gettempdir()), 64 * MIB, '临时目录')]
    if lib:
        dirs.append((lib.root, db['bytes'] + db_upgrade.HEADROOM, '素材库'))
        require(target.resolve() != lib.root.resolve(), '安装位置与素材库重叠，请先检查安装目录。')
    require_space(dirs)
    return db


def verify_package(path, release, stop=None):
    """The caller holds read_lock for this entire operation."""
    require(path.name == feed.file_name(release['version']) and
            path.stat().st_size == release['size'], '安装包名称或大小不匹配。')
    h = hashlib.sha256()
    with path.open('rb') as source:
        while block := source.read(MIB):
            if stop:
                feed.check_stop(stop)
            h.update(block)
    require(h.hexdigest() == release['sha256'], '安装包 SHA-256 校验失败，文件可能损坏。')
    verify_executable(path, release['version'])


def launch(ticket):
    """Called only after the library, WebView and the app mutex have closed."""
    path, release = ticket
    with read_lock(path):
        verify_package(path, release)
        subprocess.Popen([str(path)], executable=str(path), shell=False, cwd=str(path.parent),
                         close_fds=True)


def remove_own_package(path):
    """Only remove a package generated by this updater, never recurse into a directory."""
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
        path.parent.rmdir()
    except OSError:
        pass


def cleanup(cache):
    if not cache.is_dir() or cache.resolve() != cache:
        return
    try:
        cutoff = time.time() - 86400
        for folder in cache.glob(CACHE_PREFIX + '*'):
            if (not re.fullmatch(r'lc-update-[0-9a-z_]{8}', folder.name) or
                    folder.resolve() != folder or not folder.is_dir() or
                    folder.stat().st_mtime > cutoff):
                continue
            for path in folder.iterdir():
                if (re.fullmatch(r'LiChuan_[0-9.]{5,17}_x64-setup\.exe(?:\.part)?', path.name)
                        and path.resolve() == path and path.is_file() and path.stat().st_mtime <= cutoff):
                    remove_own_package(path)
    except OSError:
        pass


class Updater:
    def __init__(self, pref, progress):
        self.cache = Path(pref).resolve() / 'Updates'
        self.progress = progress
        self.stop = threading.Event()
        self.gate = threading.Lock()
        self.release = self.path = None

    def cancel(self):
        self.stop.set()

    def discard(self):
        remove_own_package(self.path)
        self.path = self.release = None

    def check(self, lib):
        cleanup(self.cache)
        env = system()
        ver, release = feed.network(feed.read_release, self.stop, env['version'])
        feed.check_stop(self.stop)
        result = dict(client=env, latest=ver, kind=feed.change(env['version'], ver))
        if release:
            compatible(env, release)
            db = db_upgrade.compatible(lib, release['database'])
            if self.path and release == self.release:
                try:
                    with read_lock(self.path):
                        verify_package(self.path, release, self.stop)
                except feed.Cancelled:
                    raise
                except (OSError, ValueError):
                    self.discard()
                else:
                    result['verified'] = True
            else:
                self.discard()
            self.release = release
            result.update(notes=release['notes'], size=release['size'], sha256=release['sha256'], db=db)
        else:
            self.discard()
        return result

    def download(self, lib):
        r = self.release
        require(r is not None and not self.path, '请重新检查更新。')
        require(self.cache.resolve() == self.cache, '下载目录已被重定向，请检查用户目录。')
        self.cache.mkdir(exist_ok=True)
        preflight(r, self.cache, lib)
        folder = Path(tempfile.mkdtemp(dir=self.cache, prefix=CACHE_PREFIX))
        path = folder / r['asset']
        partial = path.with_suffix('.exe.part')
        try:
            with partial.open('xb') as stream:
                digest = feed.network(feed.transfer, feed.asset_url(r['version'], r['asset']),
                                      self.stop, r['size'], stream=stream, progress=self.progress)
                stream.flush()
                os.fsync(stream.fileno())
            require(digest == r['sha256'], '安装包 SHA-256 校验失败，已丢弃下载文件。')
            feed.check_stop(self.stop)
            self.progress('正在核验安装包版本和 cube 数字签名', 0, 0)
            partial.rename(path)
            with read_lock(path):
                verify_package(path, r, self.stop)
            feed.check_stop(self.stop)
            self.path = path
            return dict(verified=True, version=r['version'], sha256=digest)
        finally:
            if self.path is None:
                remove_own_package(partial)
                remove_own_package(path)

    def prepare(self, lib):
        path, r = self.path, self.release
        require(r and path, '安装包尚未校验，请重新下载。')
        with read_lock(path):
            verify_package(path, r)
            preflight(r, self.cache, lib, downloaded=True)
            if lib:
                self.progress('正在备份素材库数据库', 0, 0)
                db_upgrade.snapshot(lib.db, lib.root, r['version'])
        return path, r

    def run(self, op, lib):
        require(self.gate.acquire(blocking=False), '更新操作正在进行中。')
        try:
            if op == 'checkUpdate':
                return self.check(lib)
            if op == 'downloadUpdate':
                return self.download(lib)
            if op == 'installUpdate':
                return self.prepare(lib)
            raise ValueError('未知的更新操作。')
        finally:
            self.gate.release()
