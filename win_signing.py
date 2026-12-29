"""Verify a publisher-pinned release manifest and Windows Authenticode signatures.

No certificate is added to the Windows trust store. For this private publisher,
the off-band DER fingerprint and the signed whole-file SHA-256 are mandatory.
"""
import base64
import binascii
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
from contextlib import contextmanager
import os
from pathlib import Path
import uuid

# SHA-256 of the public DER code-signing certificate. Never read pins from the feed.
PUBLISHER = 'cube'
PIN = '9c34a3026f17483e7578f27f36193df206d17c78f9beda169ed22a7c6136432b'
UNTRUSTED_ROOT = 0x800B0109


def require(ok, message='数字签名无效，已停止更新。'):
    if not ok:
        raise ValueError(message)


def binary(value, limit):
    require(isinstance(value, str) and 0 < len(value) <= limit)
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError('更新清单签名格式无效。') from None


def dotnet():
    # Already loaded by the desktop client. Command-line checks start it lazily.
    import clr
    clr.AddReference('System')
    import System
    return System


def validate_publisher(cert):
    sys = dotnet()
    require(hashlib.sha256(bytes(cert.RawData)).hexdigest() == PIN and
            str(cert.Subject) == 'CN=' + PUBLISHER, '签名证书与立传内置的 cube 证书不匹配。')
    now = sys.DateTime.UtcNow
    require(cert.NotBefore.ToUniversalTime() <= now <= cert.NotAfter.ToUniversalTime(),
            '签名证书已过期或尚未生效，请核对系统时间及官方发行说明。')


def check_manifest(data, certificate, signature):
    """Verify detached RSA/SHA-256 using Windows .NET, before interpreting release fields."""
    der, signed = binary(certificate, 8192), binary(signature, 2048)
    require(hashlib.sha256(der).hexdigest() == PIN, '更新清单的签名证书不匹配。')
    sys = dotnet()
    crypto = sys.Security.Cryptography
    arr = sys.Array[sys.Byte]
    try:
        cert = crypto.X509Certificates.X509Certificate2(arr(der))
        try:
            validate_publisher(cert)
            rsa = cert.PublicKey.Key
            try:
                require(rsa.VerifyData(arr(data), arr(signed), crypto.HashAlgorithmName.SHA256,
                                       crypto.RSASignaturePadding.Pkcs1),
                        '更新清单的数字签名无效，已停止下载。')
            finally:
                rsa.Dispose()
        finally:
            cert.Dispose()
    except ValueError:
        raise
    except Exception:
        raise ValueError('无法验证更新清单的数字签名。') from None


class FileInfo(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('path', wt.LPCWSTR), ('handle', wt.HANDLE), ('subject', ct.c_void_p)]


class TrustData(ct.Structure):
    _fields_ = [('size', wt.DWORD), ('policy', ct.c_void_p), ('sip', ct.c_void_p),
                ('ui', wt.DWORD), ('revocation', wt.DWORD), ('choice', wt.DWORD),
                ('file', ct.POINTER(FileInfo)), ('action', wt.DWORD), ('state', wt.HANDLE),
                ('url', wt.LPWSTR), ('flags', wt.DWORD), ('context', wt.DWORD),
                ('settings', ct.c_void_p)]


def trust_status(path):
    """GENERIC_VERIFY_V2 with UI and network retrieval disabled. Keep security prompts untouched."""
    f = FileInfo(ct.sizeof(FileInfo), str(path), None, None)
    t = TrustData()
    t.size, t.ui, t.choice, t.file = ct.sizeof(TrustData), 2, 1, ct.pointer(f)
    t.flags = 0x1000 | 0x2000  # CACHE_ONLY_URL_RETRIEVAL | DISABLE_MD2_MD4
    guid = (ct.c_ubyte * 16).from_buffer_copy(uuid.UUID('00aac56b-cd44-11d0-8cc2-00c04fc295ee').bytes_le)
    verify = ct.WinDLL('wintrust').WinVerifyTrust
    verify.argtypes = [wt.HWND, ct.c_void_p, ct.POINTER(TrustData)]
    verify.restype = wt.DWORD
    return verify(-1, ct.byref(guid), ct.byref(t))


def verify_executable(path, version, *, setup=True):
    """Validate PE identity, version, embedded publisher and Windows file-digest policy."""
    sys = dotnet()
    info = sys.Diagnostics.FileVersionInfo.GetVersionInfo(str(path))
    ver = tuple(map(int, version.split('.'))) + (0,)
    require(str(info.ProductName).strip() == '立传' and
            str(info.FileDescription).strip() == ('立传安装程序' if setup else '立传') and
            (info.FileMajorPart, info.FileMinorPart, info.FileBuildPart, info.FilePrivatePart) == ver and
            (info.ProductMajorPart, info.ProductMinorPart, info.ProductBuildPart, info.ProductPrivatePart) == ver,
            '安装包的产品或版本与发行信息不符。')
    x509 = sys.Security.Cryptography.X509Certificates
    try:
        raw = x509.X509Certificate.CreateFromSignedFile(str(path))
        try:
            cert = x509.X509Certificate2(raw)
            try:
                validate_publisher(cert)
            finally:
                cert.Dispose()
        finally:
            raw.Dispose()
    except ValueError:
        raise
    except Exception:
        raise ValueError('文件缺少有效的 cube 代码签名。') from None
    # An untrusted *root alone* is expected for this pinned self-signed publisher.
    # Never use this as a general Windows trust decision. A signed manifest digest
    # is also required for every payload before it can reach the updater launcher.
    status = trust_status(path)
    require(status in (0, UNTRUSTED_ROOT), f'安装包数字签名核验失败（{status:08X}）。')


@contextmanager
def read_lock(path):
    """Prevent replacement/deletion while verifying and creating the setup process."""
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ct.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE]
    create.restype = wt.HANDLE
    close = kernel.CloseHandle
    close.argtypes = [wt.HANDLE]
    close.restype = wt.BOOL
    handle = create(str(path), 0x80000000, 1, None, 3, 0x00200000, None)
    if handle == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    try:
        require(not os.lstat(path).st_file_attributes & 0x400 and Path(path).is_file(),
                '安装文件路径无效，请重新下载。')
        yield
    finally:
        close(handle)
