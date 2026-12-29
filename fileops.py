"""Managed file changes. The library lock serializes writers; SQLite stores the undo intent."""
from pathlib import Path
import os, re, unicodedata
import vault as v

CUSTOM_FORMAT='LiChuan_2.5'
INVALID=re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]')
RESERVED=re.compile(r'(CON|PRN|AUX|NUL|CLOCK\$|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])$',re.I)
def valid_stem(stem):
    v.must(isinstance(stem,str) and stem.strip() and stem==stem.strip() and not stem.endswith('.'),
           '请输入文件名，首尾不能有空格，末尾不能有句点。')
    v.must(not INVALID.search(stem) and not RESERVED.fullmatch(stem.split('.')[0].rstrip()),
           '名称包含 Windows 不支持的字符或保留名称，请换一个。')
    v.must(len(stem.encode('utf-16-le'))<=240,'名称过长，请缩短到 120 个字符以内。')
    return stem

def check_content(path,a,progress=None):
    v.must(path.is_file(),'原件缺失，请先检查素材库。')
    with path.open('rb') as f:
        v.must(v.transfer(f,None,progress)==(a['sha'],a['size']),'文件已被替换或损坏，操作已停止。请先检查原件。')

def recover(lib):
    """An uncommitted move is undone only if its paths and file content still match the intent."""
    pending=v.meta(lib.db,'fileMove')
    if not pending:return
    h=pending['sha']
    a=lib.assets[h]
    b=v.check_asset(dict(a,name=pending['name'],rel=pending['rel'],renamed=True))
    src=lib.path(h)
    dst=v.checked_path(lib.root,b['rel'])
    v.must('number' in a and src.parent==dst.parent and v.ext(a['name'])==v.ext(b['name']))
    if not src.exists() or str(src).casefold()==str(dst).casefold():
        check_content(dst,a)
        dst.rename(src)
    else:
        check_content(src,a)
    with lib.db:lib.db.execute("DELETE FROM meta WHERE key='fileMove'")

def rename(lib,h,stem):
    a=lib.assets.get(h)
    v.must(a and not a.get('trashedAt'),'请先恢复素材再重命名。')
    v.must(not v.meta(lib.db,'fileMove'),'上一次操作未完成，请先重新打开库以恢复。')
    src=lib.path(h)
    v.must(src.is_file(),'原件缺失，请先检查素材库。')
    v.must(isinstance(stem,str))
    stem=valid_stem(unicodedata.normalize('NFC',stem))
    legacy='number' not in a
    b=v.allocate(a,lib.root,v.now(),v.numbering(lib.assets.values())) if legacy else dict(a)
    b.update(renamed=True,name=stem+Path(b['rel']).suffix)
    b['rel']=v.stored_name(b)
    v.check_asset(b)
    if a['name']==b['name'] and a['rel']==b['rel']:return a
    dst=v.checked_path(lib.root,b['rel'])
    v.must(len(str(dst).encode('utf-16-le'))<520,'完整路径过长，请缩短名称。')
    key=b['rel'].casefold()
    conflict='同一目录已有这个文件名，请换一个名称。'
    v.must(not any(x['sha']!=h and x['rel'].casefold()==key for x in lib.assets.values()),conflict)
    samepath=a['rel'].casefold()==key
    v.must(not dst.exists() or (samepath and src.samefile(dst)),conflict)
    progress=v.Progress(lib.emit,'正在核对原件',a['size'])
    # Very old files may still belong to a separate pre-2.1 database. Privatize the copy.
    if legacy:
        v.space(lib.root,a['size'])
        dst.parent.mkdir(parents=True,exist_ok=True)
        part=dst.parent/('.import-'+v.uid()+'.tmp')
        try:
            with src.open('rb') as old,part.open('xb') as out:
                v.must(v.transfer(old,out,progress)==(h,a['size']),'旧版原件已改变，无法改名。')
            part.rename(dst)
        finally:part.unlink(missing_ok=True)
    else:
        before=src.stat()
        check_content(src,a,progress)
        with lib.db:v.store_meta(lib.db,'fileMove',dict(sha=h,rel=b['rel'],name=b['name']))
    moved=False
    lib.unresolved=not legacy
    try:
        if not legacy and a['rel']!=b['rel']:
            after=src.stat()
            v.must(os.path.samestat(before,after) and before.st_mtime_ns==after.st_mtime_ns and before.st_size==after.st_size,
                   '文件正在变化，请稍后再试。')
            src.rename(dst)  # Windows rename refuses to overwrite an existing destination.
            moved=True
        with lib.db:
            cur=lib.db.execute('UPDATE assets SET body=? WHERE sha=?',(v.enc(b),h))
            v.must(cur.rowcount==1)
            # Only update related works. Keep schedules, titles and edit timestamps unchanged.
            for wid,body in lib.db.execute('SELECT id,body FROM works WHERE instr(body,?)>0',(h,)).fetchall():
                work=v.json.loads(body)
                for f in work['files']:
                    if f['sha']==h:f['name']=b['name']
                lib.db.execute('UPDATE works SET body=? WHERE id=?',(v.enc(work),wid))
            lib.db.execute("DELETE FROM meta WHERE key='fileMove'")
            # Never downgrade a library that already uses a later schema (e.g. groups).
            lib.db.execute("UPDATE meta SET value=? WHERE key='format' AND value=?",(CUSTOM_FORMAT,v.FORMAT))
    except Exception:
        if legacy:
            check_content(dst,a)
            dst.unlink()
        else:
            if moved:dst.rename(src)
            with lib.db:lib.db.execute("DELETE FROM meta WHERE key='fileMove'")
        lib.unresolved=False
        raise
    lib.unresolved=False
    lib.custom_names=True
    lib.assets[h]=b
    if legacy:v.thumb(lib.root,b)
    return b


def recover_purge(lib):
    """Undo only an uncommitted batch. Never replace a file recreated outside the app."""
    action=v.meta(lib.db,'pendingPurge')
    if not action:return
    v.must(v.UUID.fullmatch(action['id']))
    folder=v.checked_path(lib.root,'.purge-'+action['id'])
    for h in action['keys']:
        a=lib.assets[h]
        v.must(a.get('trashedAt') and 'number' in a)
        for kind,rel in (('media',a['rel']),('thumb',v.preview_rel(a))):
            temp=v.checked_path(folder,h+'.'+kind)
            if not temp.exists():continue
            dest=v.checked_path(lib.root,rel)
            v.must(not dest.exists(),'恢复时发现同名文件。已保留两个版本，请检查回收站目录。')
            if kind=='media':check_content(temp,a)
            temp.rename(dest)
    if folder.is_dir():folder.rmdir()
    with lib.db:lib.db.execute("DELETE FROM meta WHERE key='pendingPurge'")
    lib.unresolved=False

def purge(lib,changed):
    # Use a persistent undo intent instead of deleting temporary files on exception.
    keys=[h for h,a in changed.items() if 'number' in a]
    tag=v.uid()
    folder=v.checked_path(lib.root,'.purge-'+tag)
    folder.mkdir()
    moved=[]
    with lib.db:v.store_meta(lib.db,'pendingPurge',{'id':tag,'keys':keys})
    lib.unresolved=True
    try:
        for h in keys:
            a=v.check_asset(lib.assets[h])
            for kind,rel in (('media',a['rel']),('thumb',v.preview_rel(a))):
                src=v.checked_path(lib.root,rel)
                if not src.exists():continue
                v.must(src.is_file(),'素材路径无效。')
                if kind=='media':check_content(src,a)
                dest=folder/(h+'.'+kind)
                src.rename(dest)
                moved.append(dest)
        with lib.db:
            lib.db.executemany('DELETE FROM assets WHERE sha=?',[(h,) for h in changed])
            lib.db.execute("DELETE FROM meta WHERE key='pendingPurge'")
    except Exception:
        recover_purge(lib)
        raise
    lib.unresolved=False
    for h in changed:lib.assets.pop(h)
    for path in moved:path.unlink(missing_ok=True)
    folder.rmdir()
