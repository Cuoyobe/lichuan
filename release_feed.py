"""Read public stable releases from the single, built-in GitHub repository.

The GitHub response is discovery metadata. Only a publisher-signed manifest
can select a package, its compatibility policy and the expected file digest.
"""
import hashlib
import http.client
import json
import re
import socket
import ssl
import time
from urllib import error, parse, request

import diagnostics
from win_signing import check_manifest, require

REPO = 'Cuoyobe/lichuan'
API = 'https://api.github.com/repos/' + REPO + '/releases/latest'
SITE = 'https://github.com/' + REPO + '/releases'
MANIFEST = 'LiChuan-update.json'
CHANNEL = 'stable'
MAX_SIZE = 1024 ** 3
CDN = {'release-assets.githubusercontent.com', 'objects.githubusercontent.com',
       'github-releases.githubusercontent.com'}
VER = re.compile(r'(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}')
DIGEST = re.compile(r'[0-9a-f]{64}')
BAD = 'GitHub 的发行信息不完整或版本不正确，请稍后重试。'
INVALID = '更新清单格式错误或与发行版本不匹配。'
OFFLINE = '暂时无法连接 GitHub，请检查网络后重试。'


def version(text):
    require(isinstance(text, str) and VER.fullmatch(text), '无效的稳定版版本号。')
    value = tuple(map(int, text.split('.')))
    require(max(value) <= 65535, '版本号超出支持范围。')
    return value


def change(current, target):
    a, b = version(current), version(target)
    if b <= a:
        return 'current'
    return 'major' if b[0] != a[0] else 'compatible' if b[1] != a[1] else 'patch'


def file_name(ver):
    version(ver)
    return f'LiChuan_{ver}_x64-setup.exe'


def asset_url(ver, name):
    require(name in (file_name(ver), MANIFEST), INVALID)
    return f'{SITE}/download/v{ver}/{name}'


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode('utf-8')


def json_object(raw):
    def single(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), BAD)
        return obj

    try:
        obj = json.loads(raw.decode('utf-8'), object_pairs_hook=single,
                         parse_constant=lambda _: require(False, BAD))
        require(isinstance(obj, dict), BAD)
        return obj
    except (ValueError, RecursionError, UnicodeError):
        raise ValueError(BAD) from None


def parse_manifest(raw, expected):
    require(0 < len(raw) <= 65536, INVALID)
    doc = json_object(raw)
    require(set(doc) == {'release', 'signature', 'certificate'} and
            isinstance(doc['release'], dict), INVALID)
    r = doc['release']
    check_manifest(canonical(r), doc['certificate'], doc['signature'])
    fields = {'schema', 'product', 'version', 'channel', 'os', 'arch', 'asset', 'sha256', 'size',
              'installedSize', 'minBuild', 'minNet', 'minWebView', 'database', 'notes'}
    require(set(r) == fields and r['product'] == 'LiChuan' and r['schema'] == 1 and
            r['channel'] == CHANNEL and r['os'] == 'windows' and r['arch'] == 'x64' and
            r['version'] == expected and r['asset'] == file_name(expected), INVALID)
    require(isinstance(r['sha256'], str) and DIGEST.fullmatch(r['sha256']), INVALID)
    require(all(type(r[k]) is int for k in ('size', 'installedSize', 'minBuild', 'minNet',
                                             'minWebView', 'schema')) and
            0 < r['size'] <= MAX_SIZE and 0 < r['installedSize'] <= MAX_SIZE * 4 and
            14393 <= r['minBuild'] <= 999999 and 528040 <= r['minNet'] <= 9999999 and
            1 <= r['minWebView'] <= 9999, INVALID)
    db = r['database']
    require(isinstance(db, dict) and set(db) == {'formats', 'readFrom', 'readTo', 'target'} and
            all(type(db[k]) is int for k in ('readFrom', 'readTo', 'target')) and
            0 <= db['readFrom'] <= db['readTo'] <= db['target'] < 10000 and
            isinstance(db['formats'], list) and 0 < len(db['formats']) <= 20 and
            all(isinstance(s, str) and re.fullmatch(r'LiChuan_[0-9.]{1,15}', s)
                for s in db['formats']), INVALID)
    require(isinstance(r['notes'], list) and 1 <= len(r['notes']) <= 10 and
            all(isinstance(n, str) and 0 < len(n.strip()) <= 220 and
                not re.search(r'[\x00-\x1f\u202a-\u202e\u2066-\u2069]', n) for n in r['notes']), INVALID)
    return r


class Cancelled(ValueError):
    pass


def check_stop(event):
    if event.is_set():
        raise Cancelled('已取消更新，当前版本和素材库没有变化。')


class LatestTag(Exception):
    """Capture GitHub's /latest redirect without parsing any HTML."""


class OnlyGitHub(request.HTTPRedirectHandler):
    max_redirections = 4

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old = parse.urlsplit(req.full_url)
        url = parse.urlsplit(newurl)
        require(url.scheme == 'https' and url.netloc in CDN | {'github.com'} and
                not url.fragment and not any(c in newurl for c in '\r\n\\'), '更新地址不在允许的范围内。')
        if req.full_url == SITE + '/latest':
            prefix = SITE + '/tag/v'
            require(newurl.startswith(prefix), BAD)
            tag = newurl[len(prefix):]
            version(tag)
            fp.close()
            raise LatestTag(tag)
        require((old.netloc in CDN or req.full_url.startswith(SITE + '/download/v')) and
                url.netloc in CDN, '已阻止未知的更新重定向。')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_stream(url, timeout, *, head=False):
    opener = request.build_opener(OnlyGitHub())
    headers = {'User-Agent': 'LiChuan/' + diagnostics.VERSION, 'Accept-Encoding': 'identity',
               'Accept': 'application/vnd.github+json' if url == API else '*/*'}
    req = request.Request(url, headers=headers, method='HEAD' if head else 'GET')
    return opener.open(req, timeout=timeout)


def transfer(url, event, limit, *, stream=None, progress=None):
    """Bound response size and elapsed time. Never forward private data or credentials."""
    download = stream is not None
    data = bytearray()
    sha = hashlib.sha256()
    count = 0
    check_stop(event)
    start = last = time.monotonic()
    deadline = start + (1800 if download else 45)
    with open_stream(url, 25 if download else 12) as response:
        require(response.status == 200 and response.headers.get('Content-Encoding', 'identity') == 'identity',
                '更新响应异常，请重试。')
        header = response.headers.get('Content-Length')
        if header is not None:
            require(re.fullmatch(r'[0-9]{1,12}', header) and
                    (int(header) == limit if download else 0 < int(header) <= limit),
                    '更新文件大小与发行信息不一致。')
        while True:
            check_stop(event)
            if time.monotonic() >= deadline:
                raise TimeoutError()
            part = response.read1(min(256 * 1024, limit - count + 1))
            if not part:
                break
            count += len(part)
            require(count <= limit, '更新文件超出预期大小。')
            if download:
                stream.write(part)
                sha.update(part)
                if progress and (time.monotonic() - last > .12 or count == limit):
                    progress('正在下载立传安装包', count, limit)
                    last = time.monotonic()
            else:
                data.extend(part)
        check_stop(event)
        require((header is None or count == int(header)) and (not download or count == limit),
                '下载中断或文件不完整，请重试。')
    return sha.hexdigest() if download else bytes(data)


def tag_from_page(event):
    check_stop(event)
    try:
        with open_stream(SITE + '/latest', 12, head=True):
            raise ValueError(BAD)
    except LatestTag as result:
        return result.args[0]


def discover(event):
    try:
        doc = json_object(transfer(API, event, 1024 * 1024))
    except error.HTTPError as exc:
        exc.close()
        if exc.code not in (403, 429, 500, 502, 503, 504):
            raise
        return tag_from_page(event), None
    except (error.URLError, TimeoutError, http.client.HTTPException, ConnectionError):
        return tag_from_page(event), None
    tag = doc.get('tag_name')
    require(doc.get('draft') is False and doc.get('prerelease') is False and
            isinstance(tag, str) and tag.startswith('v') and
            isinstance(doc.get('assets'), list), BAD)
    version(tag[1:])
    return tag[1:], doc['assets']


def asset(assets, ver, name):
    if assets is None:
        return None
    matches = [item for item in assets if isinstance(item, dict) and item.get('name') == name]
    require(len(matches) == 1, '发行版缺少对应的更新文件，请稍后再检查。')
    item = matches[0]
    require(item.get('state') == 'uploaded' and item.get('browser_download_url') == asset_url(ver, name)
            and type(item.get('size')) is int and item['size'] > 0, BAD)
    return item


def compare_github(item, size, sha):
    if item is None:
        return
    require(item['size'] == size and item.get('digest') in (None, 'sha256:' + sha),
            'GitHub 文件摘要或大小与发布者签名的信息不一致。')


def read_release(event, current):
    ver, assets = discover(event)
    kind = change(current, ver)
    if kind == 'current':
        return ver, None
    index = asset(assets, ver, MANIFEST)
    package = asset(assets, ver, file_name(ver))
    raw = transfer(asset_url(ver, MANIFEST), event, 65536)
    compare_github(index, len(raw), hashlib.sha256(raw).hexdigest())
    release = parse_manifest(raw, ver)
    compare_github(package, release['size'], release['sha256'])
    return ver, release


def network(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except error.HTTPError as exc:
        exc.close()
        if exc.code in (403, 429):
            raise ValueError('GitHub 暂时限制了请求，请稍后重试。') from None
        if exc.code == 404:
            raise ValueError('GitHub 上未找到完整的发行文件，请稍后重试。') from None
        raise ValueError(f'GitHub 返回了错误（HTTP {exc.code}），请稍后重试。') from None
    except (socket.timeout, TimeoutError):
        raise ValueError('连接 GitHub 超时，请稍后重试。') from None
    except (error.URLError, ssl.SSLError, ConnectionError, http.client.HTTPException, socket.gaierror):
        raise ValueError(OFFLINE) from None
