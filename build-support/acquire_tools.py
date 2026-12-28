"""Optional developer helper. Run from the project source folder using py -3.10 build-support/acquire_tools.py."""
import hashlib
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
DIST='https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip'
ARCHIVE='b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
CHECK={
    'ffmpeg.exe':'ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07',
    'ffprobe.exe':'df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08',
}
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as r:
        for block in iter(lambda:r.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()
def run():
    dest=ROOT/'tools'
    dest.mkdir(exist_ok=True)
    for name,expected in CHECK.items():
        p=dest/name
        if p.exists() and digest(p)!=expected:
            raise RuntimeError(f'{name} differs from the pinned build. Move your copy aside first.')
    if all((dest/name).is_file() for name in CHECK):
        print('Verified the local FFmpeg and FFprobe executables.')
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as td:
        path=Path(td);archive=path/'ffmpeg.zip'
        print('Fetching',DIST)
        with urllib.request.urlopen(DIST,timeout=150) as response,archive.open('xb') as dst:
            shutil.copyfileobj(response,dst,1024*1024)
        if digest(archive)!=ARCHIVE:raise RuntimeError('Unexpected archive checksum.')
        with zipfile.ZipFile(archive) as z:
            for name,expected in CHECK.items():
                member=next(m for m in z.namelist() if m.endswith('/bin/'+name))
                item=path/name
                with z.open(member) as source,item.open('xb') as dst:shutil.copyfileobj(source,dst,1024*1024)
                if digest(item)!=expected:raise RuntimeError('Unexpected executable checksum.')
            for name in CHECK:
                if not (dest/name).exists():(path/name).rename(dest/name)
        print('Ready',dest)
if __name__=='__main__':run()
